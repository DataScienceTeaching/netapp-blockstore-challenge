#!/usr/bin/env python3
"""dev.py - one command for every check. Standard library only.

    python dev.py check          run the public traces and diff against expected output
    python dev.py test           run the unit tests in tests/
    python dev.py fuzz [N]       compare against tools/oracle.py on N random traces (default 200)
    python dev.py perf           time a one-million-command trace
    python dev.py all            check + test + fuzz 50

Add --stretch to check and fuzz to include TRIM (stretch goal 1).
"""
from __future__ import annotations

import argparse
import difflib
import glob
import os
import subprocess
import sys
import tempfile
import time
import unittest

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))

import gen_trace  # noqa: E402
import oracle  # noqa: E402
from blockstore.runner import run_trace  # noqa: E402


def _run_file(path: str) -> tuple[list[str], str]:
    """Run the real runner as a subprocess, as the grader does."""
    p = subprocess.run([sys.executable, "-m", "blockstore.runner", path], cwd=ROOT,
                       capture_output=True, text=True)
    err = p.stderr.strip().splitlines()
    return p.stdout.splitlines(), (err[-1] if p.returncode and err else "")


def cmd_check(args) -> bool:
    dirs = ["public"] + (["stretch"] if args.stretch else [])
    passed = failed = 0
    for d in dirs:
        for trace in sorted(glob.glob(os.path.join(ROOT, "traces", d, "*.trace"))):
            expected = open(trace[:-6] + ".expected").read().splitlines()
            got, crash = _run_file(trace)
            name = f"{d}/{os.path.basename(trace)}"
            if got == expected:
                print(f"PASS  {name}")
                passed += 1
            else:
                print(f"FAIL  {name}" + (f"  (crashed: {crash})" if crash else ""))
                diff = list(difflib.unified_diff(expected, got, "expected", "got", lineterm="", n=1))
                for line in diff[:12]:
                    print("      " + line)
                failed += 1
    print(f"{passed} passed, {failed} failed")
    return failed == 0


def cmd_test(_args) -> bool:
    suite = unittest.defaultTestLoader.discover(os.path.join(ROOT, "tests"))
    return unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful()


def cmd_fuzz(args) -> bool:
    bad = 0
    for i in range(1, args.n + 1):
        opts = gen_trace.build_parser().parse_args([
            "--seed", str(i), "--ops", "1500", "--volume", str(8 + (i * 37) % 120),
            "--cache", str(i % 9), "--pool", str(2 + (i * 11) % 40),
            "--max-snaps", str(1 + i % 8), "--err", "0.03"] + (["--trim"] if args.stretch else []))
        lines = gen_trace.generate(opts)
        expected = oracle.run(lines)
        got = list(run_trace(lines))
        if got != expected:
            bad += 1
            path = os.path.join(ROOT, f"fuzz-fail-{i}.trace")
            open(path, "w").write("\n".join(lines) + "\n")
            k = next(j for j, (a, b) in enumerate(zip(expected, got)) if a != b) if len(got) == len(expected) else min(len(got), len(expected))
            print(f"MISMATCH seed={i}: first difference at output line {k + 1}; trace saved to {os.path.basename(path)}")
            print(f"  expected: {expected[k] if k < len(expected) else '(none)'}")
            print(f"  got:      {got[k] if k < len(got) else '(none)'}")
            if bad >= 3:
                break
    print(f"fuzz: {args.n} traces, {bad} mismatches")
    return bad == 0


def cmd_perf(_args) -> bool:
    path = os.path.join(tempfile.gettempdir(), "blockstore_perf.trace")
    if not os.path.exists(path):
        print("generating one-million-command trace ...")
        opts = gen_trace.build_parser().parse_args([
            "--seed", "42", "--ops", "1000000", "--volume", "1000000", "--cache", "4096",
            "--pool", "20000", "--max-snaps", "100", "--snap-rate", "0.0005"])
        with open(path, "w") as f:
            f.write("\n".join(gen_trace.generate(opts)) + "\n")
    t0 = time.time()
    subprocess.run([sys.executable, "-m", "blockstore.runner", path], cwd=ROOT,
                   stdout=subprocess.DEVNULL, check=True)
    dt = time.time() - t0
    try:
        import resource as r
        rss = r.getrusage(r.RUSAGE_CHILDREN).ru_maxrss
        rss_mb = rss / (1024 * 1024 if sys.platform == "darwin" else 1024)
        mem = f", peak memory {rss_mb:.0f} MB"
    except Exception:
        mem = ""
    print(f"1,000,001 commands in {dt:.1f}s = {1000001 / dt:,.0f} commands/s{mem}")
    print("target: under 60 seconds and under 1 GB")
    return dt < 60


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("check", "test", "perf", "all"):
        p = sub.add_parser(name)
        p.add_argument("--stretch", action="store_true")
    f = sub.add_parser("fuzz")
    f.add_argument("n", nargs="?", type=int, default=200)
    f.add_argument("--stretch", action="store_true")
    args = ap.parse_args()
    if args.cmd == "all":
        args.n = 50
        ok = cmd_check(args) & cmd_test(args) & cmd_fuzz(args)
    else:
        ok = {"check": cmd_check, "test": cmd_test, "fuzz": cmd_fuzz, "perf": cmd_perf}[args.cmd](args)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
