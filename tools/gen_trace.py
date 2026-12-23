#!/usr/bin/env python3
"""gen_trace.py - reproducible random trace generator.

  python3 tools/gen_trace.py --seed 7 --ops 3000 > my.trace
  python3 tools/gen_trace.py --seed 7 --ops 3000 --trim > my_stretch.trace

Same --seed and options always give the same trace. Traces include a small
share of deliberate errors (bad lba, unknown or duplicate snapshot names).
"""
import argparse
import random


def build_parser():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--ops", type=int, default=2000)
    ap.add_argument("--volume", type=int, default=256, help="volume size in blocks")
    ap.add_argument("--cache", type=int, default=16, help="cache size in blocks")
    ap.add_argument("--pool", type=int, default=64, help="distinct block contents (seeds) used")
    ap.add_argument("--max-snaps", type=int, default=6, help="max live snapshots")
    ap.add_argument("--hot", type=float, default=0.8, help="share of accesses hitting the hot 10%% of lbas")
    ap.add_argument("--zero", type=float, default=0.05, help="share of writes of the all-zero block")
    ap.add_argument("--err", type=float, default=0.02, help="share of deliberate error ops")
    ap.add_argument("--snap-rate", type=float, default=0.04, help="chance per op of a SNAP (and of a DELSNAP)")
    ap.add_argument("--trim", action="store_true", help="include TRIM (stretch goal)")
    return ap


def generate(a):
    """Return the trace for parsed options `a` as a list of lines."""
    rnd = random.Random(a.seed)
    hot_n = max(1, a.volume // 10)
    live, counter = [], 0
    out = [f"CONFIG {a.volume} {a.cache}"]

    def lba():
        if rnd.random() < a.hot:
            return rnd.randrange(hot_n)
        return rnd.randrange(a.volume)

    def seed_val():
        if rnd.random() < a.zero:
            return 0
        # skewed pick so duplicates are common
        return 1 + int(a.pool * rnd.random() ** 2)

    for _ in range(a.ops):
        r = rnd.random()
        if r < a.err:
            kind = rnd.choice(["lba", "snapread", "dupsnap", "delsnap"])
            if kind == "lba":
                out.append(rnd.choice([f"WRITE {a.volume + rnd.randrange(5)} 1", f"READ {a.volume + rnd.randrange(5)}"]))
            elif kind == "snapread":
                out.append(f"READ {lba()} nosuch")
            elif kind == "dupsnap" and live:
                out.append(f"SNAP {rnd.choice(live)}")
            else:
                out.append("DELSNAP nosuch")
            continue
        r = rnd.random()
        if r < a.snap_rate and len(live) < a.max_snaps:
            name = f"s{counter}"
            counter += 1
            live.append(name)
            out.append(f"SNAP {name}")
        elif r < 2 * a.snap_rate and live:
            out.append(f"DELSNAP {live.pop(rnd.randrange(len(live)))}")
        elif r < 2 * a.snap_rate + 0.04 and a.trim:
            out.append(f"TRIM {lba()}")
        elif r < 2 * a.snap_rate + 0.08:
            out.append("STATS")
        elif r < 0.55:
            out.append(f"WRITE {lba()} {seed_val()}")
        else:
            if live and rnd.random() < 0.3:
                out.append(f"READ {lba()} {rnd.choice(live)}")
            else:
                out.append(f"READ {lba()}")
    out.append("STATS")
    return out


def main():
    print("\n".join(generate(build_parser().parse_args())))


if __name__ == "__main__":
    main()
