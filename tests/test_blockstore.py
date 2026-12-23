"""Example unit tests (standard library unittest). Add your own.

Run with:  python dev.py test
"""
import unittest

from blockstore import BlockStore, Status, block_checksum, default_hasher, fill_block


def block(seed):
    return fill_block(seed)


def read_sum(store, lba, snap=None):
    status, data = store.read(lba, snap)
    return block_checksum(data) if status is Status.OK else None


class DedupTests(unittest.TestCase):
    def test_identical_blocks_are_stored_once(self):
        s = BlockStore(16, 4)
        for i in range(5):
            self.assertIs(s.write(i, block(7)), Status.OK)
        st = s.stats()
        self.assertEqual(st.logical_blocks, 5)
        self.assertEqual(st.physical_blocks, 1)
        self.assertEqual(st.dedup_ratio, 5.0)
        s.write(0, block(8))  # other lbas still use seed 7
        self.assertEqual(s.stats().physical_blocks, 2)

    def test_weak_hasher_does_not_merge_different_data(self):
        # Every block hashes to the same value. Dedup must still compare bytes.
        s = BlockStore(16, 4, hasher=lambda data: 0)
        s.write(0, block(1))
        s.write(1, block(2))
        s.write(2, block(1))
        self.assertEqual(s.stats().physical_blocks, 2)
        self.assertEqual(read_sum(s, 0), read_sum(s, 2))
        self.assertNotEqual(read_sum(s, 0), read_sum(s, 1))

    def test_hasher_is_called_once_per_write_and_never_on_read(self):
        calls = []

        def hasher(data):
            calls.append(1)
            return default_hasher(data)

        s = BlockStore(16, 4, hasher=hasher)
        for i in range(10):
            s.write(i, block(i % 3))
        self.assertEqual(len(calls), 10)
        for i in range(10):
            s.read(i)
        self.assertEqual(len(calls), 10)


class SnapshotTests(unittest.TestCase):
    def test_snapshot_isolation(self):
        s = BlockStore(16, 0)
        s.write(0, block(1))
        self.assertIs(s.snapshot("a"), Status.OK)
        old = read_sum(s, 0)
        s.write(0, block(2))
        s.write(1, block(3))
        self.assertEqual(read_sum(s, 0, "a"), old)
        self.assertNotEqual(read_sum(s, 0), old)
        self.assertIs(s.read(1, "a")[0], Status.UNWRITTEN)
        self.assertIs(s.snapshot("a"), Status.EXISTS)
        self.assertIs(s.read(0, "zzz")[0], Status.NO_SUCH_SNAPSHOT)

    def test_delete_snapshot_frees_only_unshared_blocks(self):
        s = BlockStore(16, 0)
        s.write(0, block(1))
        s.write(1, block(2))
        s.snapshot("a")
        s.write(0, block(3))  # seed 1 is now held only by the snapshot
        st = s.stats()
        self.assertEqual(st.physical_blocks, 3)
        self.assertEqual(st.snapshot_only_blocks, 1)
        self.assertIs(s.delete_snapshot("a"), Status.OK)
        st = s.stats()
        self.assertEqual(st.physical_blocks, 2)
        self.assertEqual(st.snapshot_only_blocks, 0)
        self.assertIs(s.delete_snapshot("a"), Status.NO_SUCH_SNAPSHOT)

    def test_deleted_snapshot_then_rewrite_does_not_leak(self):
        s = BlockStore(16, 0)
        s.write(0, block(1))
        s.snapshot("a")
        s.delete_snapshot("a")
        s.write(0, block(2))
        self.assertEqual(s.stats().physical_blocks, 1)

    def test_snapshot_of_large_empty_volume_is_cheap(self):
        s = BlockStore(10**12, 0)
        for i in range(2000):
            s.snapshot(f"s{i}")
        self.assertEqual(s.stats().snapshots, 2000)


class CacheTests(unittest.TestCase):
    def test_lru_order(self):
        s = BlockStore(16, 2)
        s.write(0, block(1)); s.write(1, block(2)); s.write(2, block(3))
        read_sum(s, 0); read_sum(s, 1)   # miss, miss   cache: 1 0
        read_sum(s, 0)                   # hit          cache: 0 1
        read_sum(s, 2)                   # miss, evict 1  cache: 2 0
        read_sum(s, 0)                   # hit
        read_sum(s, 1)                   # miss (was evicted)
        st = s.stats()
        self.assertEqual((st.cache_hits, st.cache_misses), (2, 4))

    def test_shared_block_shares_a_cache_entry(self):
        s = BlockStore(16, 2)
        s.write(0, block(5)); s.write(1, block(5))
        read_sum(s, 0); read_sum(s, 1)
        st = s.stats()
        self.assertEqual((st.cache_hits, st.cache_misses), (1, 1))

    def test_failed_reads_never_touch_the_cache(self):
        s = BlockStore(4, 2)
        self.assertIs(s.write(4, block(1)), Status.OUT_OF_RANGE)
        self.assertIs(s.read(4)[0], Status.OUT_OF_RANGE)
        self.assertIs(s.read(0)[0], Status.UNWRITTEN)
        self.assertEqual(s.stats().cache_misses, 0)


class StretchTests(unittest.TestCase):
    """Only needed if you attempt the TRIM stretch goal."""

    def test_trim_keeps_snapshot_data(self):
        s = BlockStore(8, 0)
        s.write(0, block(1))
        s.snapshot("a")
        self.assertIs(s.trim(0), Status.OK)
        self.assertIs(s.read(0)[0], Status.UNWRITTEN)
        self.assertIs(s.read(0, "a")[0], Status.OK)
        s.delete_snapshot("a")
        self.assertEqual(s.stats().physical_blocks, 0)
        self.assertIs(s.trim(8), Status.OUT_OF_RANGE)


if __name__ == "__main__":
    unittest.main()
