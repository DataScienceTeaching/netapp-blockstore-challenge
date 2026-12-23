#!/usr/bin/env python3
"""oracle.py - slow, obviously-correct model of the Mini Block Store.

Usage: python3 tools/oracle.py trace.trace > expected.txt

Everything is brute force on purpose: a snapshot is a full copy of the mapping,
and every statistic is recomputed from scratch. A block's identity is its seed
(seed -> 4096 bytes is deterministic, and distinct seeds give distinct bytes).
It does not use your BlockStore at all, only the provided block helpers.
Keep traces small (a few thousand ops, volume <= a few thousand lbas).
"""
import os
import sys
from collections import OrderedDict

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from blockstore.common import block_checksum, fill_block  # noqa: E402

MASK = (1 << 64) - 1
_checksum_cache = {}


def block_checksum_for_seed(seed):
    """Checksum of the block that WRITE <lba> <seed> stores."""
    if seed not in _checksum_cache:
        _checksum_cache[seed] = block_checksum(fill_block(seed))
    return _checksum_cache[seed]


def parse_u64(s):
    if not (s.isascii() and s.isdigit()) or len(s) > 20 or int(s) > MASK:
        return None
    return int(s)


def run(lines):
    out = []
    volume = cache_cap = None
    active = {}          # lba -> seed
    snaps = {}           # name -> {lba: seed}
    cache = OrderedDict()  # seed -> None, most recent at the end
    hits = misses = 0

    def live_seeds():
        s = set(active.values())
        for m in snaps.values():
            s |= set(m.values())
        return s

    def drop_freed_from_cache():
        live = live_seeds()
        for k in [k for k in cache if k not in live]:
            del cache[k]

    for raw in lines:
        t = raw.split()
        if not t or t[0].startswith("#"):
            continue
        cmd = t[0]
        if cmd == "CONFIG":
            v = parse_u64(t[1]) if len(t) == 3 else None
            c = parse_u64(t[2]) if len(t) == 3 else None
            if volume is not None or v is None or c is None:
                out.append("ERR bad_command")
            else:
                volume, cache_cap = v, c
            continue
        if volume is None:
            out.append("ERR no_config")
            continue
        n = len(t)
        if cmd == "WRITE" and n == 3 and parse_u64(t[1]) is not None and parse_u64(t[2]) is not None:
            lba, seed = int(t[1]), int(t[2])
            if lba >= volume:
                out.append("ERR out_of_range")
            else:
                active[lba] = seed
                out.append("OK")
                drop_freed_from_cache()
        elif cmd == "READ" and n in (2, 3) and parse_u64(t[1]) is not None:
            lba = int(t[1])
            if n == 3:
                if t[2] not in snaps:
                    out.append("ERR no_such_snapshot")
                    continue
                m = snaps[t[2]]
            else:
                m = active
            if lba >= volume:
                out.append("ERR out_of_range")
            elif lba not in m:
                out.append("ERR unwritten")
            else:
                seed = m[lba]
                if cache_cap > 0 and seed in cache:
                    hits += 1
                    cache.move_to_end(seed)
                else:
                    misses += 1
                    if cache_cap > 0:
                        cache[seed] = None
                        if len(cache) > cache_cap:
                            cache.popitem(last=False)
                out.append("DATA " + block_checksum_for_seed(seed))
        elif cmd == "SNAP" and n == 2:
            if t[1] in snaps:
                out.append("ERR exists")
            else:
                snaps[t[1]] = dict(active)
                out.append("OK")
        elif cmd == "DELSNAP" and n == 2:
            if t[1] not in snaps:
                out.append("ERR no_such_snapshot")
            else:
                del snaps[t[1]]
                out.append("OK")
                drop_freed_from_cache()
        elif cmd == "TRIM" and n == 2 and parse_u64(t[1]) is not None:
            lba = int(t[1])
            if lba >= volume:
                out.append("ERR out_of_range")
            else:
                active.pop(lba, None)
                out.append("OK")
                drop_freed_from_cache()
        elif cmd == "STATS" and n == 1:
            logical = len(active)
            uniq_active = len(set(active.values()))
            physical = len(live_seeds())
            ratio = logical / uniq_active if uniq_active else 0.0
            total = hits + misses
            rate = hits / total if total else 0.0
            out.append(
                "STATS logical=%d physical=%d dedup_ratio=%.2f snapshots=%d snapshot_only=%d "
                "hits=%d misses=%d hit_rate=%.4f"
                % (logical, physical, ratio, len(snaps), physical - uniq_active, hits, misses, rate)
            )
        else:
            out.append("ERR bad_command")
    return out


if __name__ == "__main__":
    src = open(sys.argv[1]) if len(sys.argv) > 1 and sys.argv[1] != "-" else sys.stdin
    res = run(src.read().splitlines())
    if res:
        sys.stdout.write("\n".join(res) + "\n")
