# Mini Block Store: specification

You are building the core of a tiny storage engine in Python. It stores fixed-size blocks, keeps only one copy of identical data, takes point-in-time snapshots without copying data, and serves reads through a bounded cache. A trace file drives it, one command per line, and the provided runner prints one result line per command.

The engine is a class, `BlockStore`, in `blockstore/store.py`. You implement it. The trace runner (`blockstore/runner.py`) and the helpers (`blockstore/common.py`) are provided.

## Model

- A **volume** has `V` addressable blocks, numbered by logical block address (LBA) `0 .. V-1`. Every block is 4096 bytes.
- A block's content comes from a **seed**: `WRITE 5 42` writes the block that `fill_block(42)` produces. Seed `0` is the all-zero block. Two writes with the same seed write identical bytes.
- An LBA that has never been written, or was trimmed, is **unwritten**.
- The checksum printed by `READ` is `block_checksum()` of the bytes your store returns.

## The `BlockStore` interface

```python
class BlockStore:
    def __init__(self, volume_blocks: int, cache_blocks: int, hasher: Hasher = default_hasher): ...
    def write(self, lba: int, data: bytes) -> Status: ...
    def read(self, lba: int, snapshot: str | None = None) -> tuple[Status, bytes | None]: ...
    def snapshot(self, name: str) -> Status: ...
    def delete_snapshot(self, name: str) -> Status: ...
    def trim(self, lba: int) -> Status: ...          # stretch goal
    def stats(self) -> Stats: ...
```

`Status`, `Stats`, `Hasher`, `default_hasher`, `fill_block` and `block_checksum` come from `blockstore/common.py`. Keep these signatures: the grader imports your class and calls it directly.

## Requirements

### 1. Deduplicate

Identical blocks are stored once. Every LBA that holds that content points at the same stored block, and the block is freed when nothing references it any more.

- Fingerprint each block by calling `self._hasher(data)` **exactly once for every `write` that has a valid LBA** (and never on `read`, `snapshot` or `delete_snapshot`). Real storage systems fingerprint on the write path so they do not compare against every stored block.
- **Compare the bytes when fingerprints match** before sharing a block. The grader passes a hasher that returns the same value for every block, and your results must still be correct.
- `physical_blocks` in `STATS` is the number of distinct blocks you currently store.

### 2. Snapshots

- `SNAP <name>` freezes the volume's current contents under a name. `READ <lba> <name>` returns the data as it was at that moment, no matter what is written later.
- Do not copy block data for a snapshot, and never modify a stored block in place. A write stores (or finds) a block and repoints the LBA.
- `DELSNAP <name>` removes a snapshot. Blocks that only that snapshot referenced are freed. Blocks still used by the active volume or another snapshot stay.
- Plan for many snapshots on a large volume. A snapshot that copies the whole mapping is correct on small traces but too slow on the large ones, and counting blocks by rescanning every snapshot makes `STATS` too slow. Keep the counts up to date as you go.

### 3. Read cache

- A least-recently-used cache holds up to `C` blocks (the second number on the `CONFIG` line). `C = 0` means no caching.
- Every **successful** `READ` (active volume or snapshot) is one cache lookup of the stored block that the LBA resolves to. Present: **hit**, and it becomes most recently used. Absent: **miss**, it is inserted as most recently used, and the least recently used block is evicted if the cache is over capacity.
- The cache is keyed by stored block, not by LBA. Two LBAs that share a block share a cache entry. A block that is freed leaves the cache. Writes and failed reads do not touch the cache.
- Lookup, insert and eviction must be O(1). (`collections.OrderedDict` is allowed.)

## Trace format

Plain text, one command per line, tokens separated by spaces. Blank lines and lines starting with `#` are ignored. The first command is `CONFIG`. All numbers are unsigned decimal integers.

| Command | Meaning | Output |
|---|---|---|
| `CONFIG <volume_blocks> <cache_blocks>` | Create the store. Once only. | none |
| `WRITE <lba> <seed>` | Write the block for `seed` at `lba`. | `OK` |
| `READ <lba>` | Read the active volume. | `DATA <checksum>` |
| `READ <lba> <snapshot>` | Read as of a snapshot. | `DATA <checksum>` |
| `SNAP <name>` | Create a snapshot. | `OK` |
| `DELSNAP <name>` | Delete a snapshot. | `OK` |
| `STATS` | Report counters. | one `STATS` line |
| `TRIM <lba>` | Stretch goal. Unmap an LBA. | `OK` |

`<checksum>` is `block_checksum(data)`: 16 lowercase hex digits (`DATA 0123456789abcdef`). The runner prints it for you.

### Errors

An error prints `ERR <reason>` and changes nothing. In your `BlockStore`, return the matching `Status` and the runner prints it. When more than one error applies, check in this order: unknown snapshot, LBA out of range, unwritten.

| Reason | `Status` | When |
|---|---|---|
| `out_of_range` | `OUT_OF_RANGE` | `lba >= volume_blocks` (`WRITE`, `READ`, `TRIM`) |
| `unwritten` | `UNWRITTEN` | `READ` of an LBA with no data (in that snapshot, or in the active volume) |
| `no_such_snapshot` | `NO_SUCH_SNAPSHOT` | `READ` with an unknown snapshot, or `DELSNAP` of an unknown name |
| `exists` | `EXISTS` | `SNAP` with a name already in use |
| `bad_command` | (runner) | unknown command, wrong number of arguments, or a number that does not parse. Also a second `CONFIG`. |
| `no_config` | (runner) | any command other than `CONFIG` before `CONFIG` |

### STATS

One line, fields in this order:

```
STATS logical=<n> physical=<n> dedup_ratio=<x.xx> snapshots=<n> snapshot_only=<n> hits=<n> misses=<n> hit_rate=<x.xxxx>
```

| Field | Definition |
|---|---|
| `logical` | LBAs currently mapped in the active volume |
| `physical` | distinct blocks stored, counting those held by the active volume or any snapshot |
| `dedup_ratio` | `logical` divided by the number of distinct blocks the active volume references; `0.00` if `logical` is 0. Two decimals. |
| `snapshots` | live snapshots |
| `snapshot_only` | `physical` minus the distinct blocks the active volume references |
| `hits`, `misses` | cache counters since the start |
| `hit_rate` | `hits / (hits + misses)`; `0.0000` if there have been no reads. Four decimals. |

Your `stats()` returns a `Stats` object. The runner formats the line, including `dedup_ratio` and `hit_rate`, from your counts.

## Worked example

```
CONFIG 16 2
WRITE 0 7            -> OK
WRITE 1 7            -> OK
STATS                -> STATS logical=2 physical=1 dedup_ratio=2.00 snapshots=0 snapshot_only=0 hits=0 misses=0 hit_rate=0.0000
SNAP a               -> OK
WRITE 0 9            -> OK
READ 0 a             -> DATA <checksum of seed 7>   (miss)
READ 0               -> DATA <checksum of seed 9>   (miss)
READ 1               -> DATA <checksum of seed 7>   (hit: LBA 1 shares the block with LBA 0 in snapshot a)
STATS                -> STATS logical=2 physical=2 dedup_ratio=1.00 snapshots=1 snapshot_only=0 hits=1 misses=2 hit_rate=0.3333
```

Look at `traces/public/*.trace` and `*.expected` for more.

## Stretch goals (pick one or two)

1. **TRIM.** `TRIM <lba>` unmaps an LBA (like SCSI UNMAP). It reads as unwritten afterwards. Snapshots taken earlier still see the old data. Trimming an unwritten LBA is `OK`. Example traces are in `traces/stretch/`; run them with `python dev.py check --stretch`.
2. **File scan report.** Write a second small script, `fsscan.py`, that reads a manifest of files (`path`, `size`, `modified time`, `content hash`, tab separated) and prints duplicate groups ordered by wasted bytes, the K largest files, and files not modified for N days. Define and document your own output format, and test it.

## Constraints

- Python 3.10 or newer, standard library only. No `pip install`, no NumPy, no C extensions.
- Do not edit `blockstore/common.py`, `blockstore/runner.py` or `blockstore/__init__.py`. Add private methods, new modules and tests freely.
- Large traces run about one million commands with up to about 20,000 distinct blocks. The grader's speed target is 60 seconds on its machine, with less than 1 GB of memory. `python dev.py perf` shows you where you stand.
- No threads required. No file or network I/O inside `BlockStore`.
