"""Trace runner (provided; do not edit).

    python -m blockstore.runner traces/public/01_dedup_basic.trace

Reads a trace (a file, or stdin if no file is given) and prints one result line per
command. CONFIG, blank lines and # comments print nothing. See docs/SPEC.md.
"""
from __future__ import annotations

import sys
from typing import Iterable, Iterator

from .common import Status, block_checksum, fill_block
from .store import BlockStore

_MAX_U64 = (1 << 64) - 1


def _u64(token: str) -> int | None:
    if token.isascii() and token.isdigit() and len(token) <= 20:
        value = int(token)
        if value <= _MAX_U64:
            return value
    return None


def _status(s: Status) -> str:
    return "OK" if s is Status.OK else "ERR " + s.value


def run_trace(lines: Iterable[str]) -> Iterator[str]:
    """Yield one output line per command."""
    store: BlockStore | None = None
    for raw in lines:
        t = raw.split()
        if not t or t[0].startswith("#"):
            continue
        cmd, n = t[0], len(t)
        if cmd == "CONFIG":
            v = _u64(t[1]) if n == 3 else None
            c = _u64(t[2]) if n == 3 else None
            if store is not None or v is None or c is None:
                yield "ERR bad_command"
            else:
                store = BlockStore(v, c)
            continue
        if store is None:
            yield "ERR no_config"
        elif cmd == "WRITE" and n == 3 and _u64(t[1]) is not None and _u64(t[2]) is not None:
            yield _status(store.write(int(t[1]), fill_block(int(t[2]))))
        elif cmd == "READ" and n in (2, 3) and _u64(t[1]) is not None:
            status, data = store.read(int(t[1]), t[2] if n == 3 else None)
            yield ("DATA " + block_checksum(data)) if status is Status.OK else _status(status)
        elif cmd == "SNAP" and n == 2:
            yield _status(store.snapshot(t[1]))
        elif cmd == "DELSNAP" and n == 2:
            yield _status(store.delete_snapshot(t[1]))
        elif cmd == "TRIM" and n == 2 and _u64(t[1]) is not None:
            yield _status(store.trim(int(t[1])))
        elif cmd == "STATS" and n == 1:
            s = store.stats()
            yield (
                f"STATS logical={s.logical_blocks} physical={s.physical_blocks} "
                f"dedup_ratio={s.dedup_ratio:.2f} snapshots={s.snapshots} "
                f"snapshot_only={s.snapshot_only_blocks} hits={s.cache_hits} "
                f"misses={s.cache_misses} hit_rate={s.cache_hit_rate:.4f}"
            )
        else:
            yield "ERR bad_command"


def main(argv: list[str]) -> int:
    src = sys.stdin if len(argv) < 2 or argv[1] == "-" else open(argv[1], encoding="utf-8")
    out = sys.stdout
    buf: list[str] = []
    for line in run_trace(src):
        buf.append(line)
        if len(buf) >= 4096:
            out.write("\n".join(buf) + "\n")
            buf.clear()
    if buf:
        out.write("\n".join(buf) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
