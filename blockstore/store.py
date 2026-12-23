"""YOUR IMPLEMENTATION GOES HERE.

Read docs/SPEC.md first. Suggested order, each step makes more of `python dev.py check` pass:
  1. write/read with plain storage (a dict from lba to bytes)
  2. dedup: fingerprint with self._hasher, compare bytes, share blocks, refcount, free at zero
  3. snapshots, then delete_snapshot freeing blocks only the snapshot held
  4. the LRU cache and the hit/miss counters
Keep your counters up to date as you go; stats() is called a lot.
"""
from __future__ import annotations

from .common import Hasher, Stats, Status, default_hasher


class BlockStore:
    def __init__(self, volume_blocks: int, cache_blocks: int, hasher: Hasher = default_hasher):
        self._volume = volume_blocks
        self._cache_cap = cache_blocks
        self._hasher = hasher
        # TODO: your data structures.

    def write(self, lba: int, data: bytes) -> Status:
        raise NotImplementedError

    def read(self, lba: int, snapshot: str | None = None) -> tuple[Status, bytes | None]:
        raise NotImplementedError

    def snapshot(self, name: str) -> Status:
        raise NotImplementedError

    def delete_snapshot(self, name: str) -> Status:
        raise NotImplementedError

    def trim(self, lba: int) -> Status:
        """Stretch goal."""
        raise NotImplementedError

    def stats(self) -> Stats:
        raise NotImplementedError
