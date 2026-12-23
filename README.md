# Mini Block Store: NetApp technical challenge

Build a small storage engine in Python: deduplicated 4 KB blocks, snapshots, and an LRU read cache. Read `docs/SPEC.md` first.

You need Python 3.10 or newer. There is nothing to install.

## Quick start

```
python dev.py check      # run the public traces and diff against the expected output
python dev.py test       # run the unit tests in tests/ (add your own)
python dev.py fuzz       # compare your output with tools/oracle.py on 200 random traces
python dev.py perf       # time a one-million-command trace
python dev.py all        # check + test + a short fuzz run
```

Add `--stretch` to `check` and `fuzz` if you attempt TRIM. On Windows, use `py dev.py ...` if `python` is not found.

To run one trace by hand: `python -m blockstore.runner traces/public/01_dedup_basic.trace`

## What to edit

- `blockstore/store.py`: your implementation (start here).
- `tests/test_blockstore.py`: add tests of your own.
- Everything else is provided. Leave `blockstore/common.py`, `blockstore/runner.py` and `blockstore/__init__.py` as they are.

## Check your own work

`tools/oracle.py` is a slow, simple model of the spec. `python dev.py fuzz` runs it against your store on random traces and shows the first difference. `tools/gen_trace.py` makes your own traces (`--help` lists options).

Passing the public traces is necessary, not sufficient. The grader runs larger hidden traces and a hidden unit test that passes a weak hasher. Test snapshots, deletion and eviction yourself.

## Submit

Put these in your repo. The first pass is automatic, so use these exact names:

| File | What |
|---|---|
| `blockstore/store.py` | your implementation (and any extra modules you add under `blockstore/`) |
| `tests/` | your tests. Add some beyond the examples, including one for snapshot isolation |
| `README.md` | replace this file: how to run, your approach, what is unfinished, and which AI tools you used (or "none") |
| `DESIGN.md` | 300 words or fewer on one design decision, and an alternative you considered |
| `VIDEO.md` | a link to your video (3 to 5 minutes) |

Before you submit, run `python dev.py all` from a clean copy of your repo. Submission details (link or form) come from CodePath.
