## Report on task: `finditer` GIL statement and scan-ahead

### Task (archived from .scratch/issues/19-finditer-gil-release.md)

**What to build:** `spec/docs/api.md:119` says that `finditer` releases the GIL around each scan step. This is not true. `per_step` in `src/regex.rs` holds the GIL for each step, as `architecture.md:80` says. Only the single-window scans (`search`, `count` and the others) detach. Correct `api.md`. Then decide whether `finditer` must release the GIL while it scans, and how often.

**Evidence:** with the `counters` build, `finditer` over a 400 KB `bytes` haystack gave `detached == 0` across 200,000 matches. `count` over the same data gave `detached == 1`.

**Prior art to read first:** in ahocorasick-rs, we implemented an `iter` and did not release the GIL on every match, because the release cost too much per match. We used a scan-ahead buffer of about 4 KiB (examine the exact size and mechanism there) so that the iterator released the GIL only once for each buffer. Examine that implementation and its measurements before you design a change here.

**Context:**
- ADR-0014 found that a GIL release costs too much on short inputs, and set a size threshold for one-shot calls.
- ADR-0019 and ADR-0029 cover per-thread and per-pattern engine caches. A scan-ahead buffer must work with the cache handoff in ADR-0029.
- The `detached` counter (ADR-0028) counts the scans that ran with the GIL released. Use it in the tests, not wall-clock time.
- `finditer` takes one snapshot of a bytes-like haystack when you create it (ADR-0030), so a scan ahead of the caller does not see later writes.

**Blocked by:** None for the doc correction. The design part needs the stack PR with ADR-0029 and ADR-0030 merged.

**Status:** done

- [x] AC1: `api.md` describes the current `finditer` GIL behavior correctly.
- [x] AC2: A short note records how ahocorasick-rs batches the GIL release in its `iter`, with its buffer size and the reason.
- [x] AC3: The decision (keep the GIL for each step, or scan ahead in batches with the GIL released) is recorded in an ADR, with measurements for one thread and for several threads, on GIL and free-threaded builds.
- [x] AC4: If a scan-ahead change lands, the results of `finditer` and `scanner` stay identical to `re` (lazy semantics, `pos`/`endpos`, mutation of the snapshot), and the `detached` counter shows one release for each batch, not for each match.

Resolution: AC1 and AC2 as written. AC3: ADR-0044 records the decision (scan ahead, with the measurements for 1, 4 and 8 threads on GIL and free-threaded builds). AC4: the owner extended the scope to the scanner's `search`; `match` drops the buffer.

### Done

- `api.md` said `finditer` released the GIL around each step. It never
  did (`per_step`). Upstream #67 corrected `api.md` and the 2026-10-16
  report's item on it while this change was in review; this change
  replaces `FindIter::step` and its wrong comment, adds the batching to
  that report item, and rewrites the `per_step` and `spans_at_text` doc
  comments for the batching below.
- Owner decision after measuring: land scan-ahead for `finditer` and the
  scanner's `search`. `FindIter` and `SreScanner` share one `ScanCursor`;
  a refill (`ScanCursor::refill`) holds one engine bundle, scans 1, 2, 4,
  ... up to 1024 matches (asking for no more once its scan is 64 KiB past
  the first; the search under way still runs to its match or the end of
  the window) into a buffer (`Ahead`), and detaches only when the previous
  refill covered the 4 KB gate. The scanner's `match` drops the buffer and
  runs from the cursor, which moves only when a match is taken.
  `re.Scanner.scan` uses the same cursor.
- Review fix, then redone (2026-12-15): two threads sharing one iterator
  got `RuntimeError: Already borrowed` once a refill released the GIL
  (`&mut self` methods). The first fix put the cursor behind a `Mutex`
  (frozen pyclasses) so the threads took turns on every build; it cost
  about 107 instructions a pull on macOS and let a program that `re` rejects
  on a free-threaded build run. Now `FindIter` and `SreScanner` borrow
  themselves mutably per pull (`borrow_scan`): with a GIL a second caller
  waits (detached, yielding), and without one it raises `re`'s
  `ValueError: regular expression scanner already executing`, the rule read
  in CPython's `Modules/_sre/sre.c` (3.13.5, 3.14.2) and checked on 3.14.7
  and 3.14.2t. `test_threads_sharing_one_iterator_get_each_match_once` (four
  threads, `finditer` and scanner, `str` and `bytes`) checks the exactly-once
  delivery on both builds and, without a GIL, that the error is raised;
  that last assertion fails on 785ca1f (3.14.2t), where the mutex never
  raised. `test_a_free_threaded_build_with_the_gil_enabled_serializes` runs
  it with `PYTHON_GIL=1`, where nothing may raise. On a GIL build, with the
  `counters` feature, the same test asserts the `waited` counter is above
  zero, so a waiting pull is shown rather than assumed.
  `test_reading_pattern_never_makes_a_scan_raise` (a thread reads
  `sc.pattern` while another scans) failed on 3.14.2t with `already
  executing` before `borrow_scan` waited for a reader; it passes now.
- `tests/test_scan_ahead.py` (195 tests): `finditer` and the scanner equal
  `re` on 12 patterns (zero-width included) in `str` and `bytes`, on
  windows, on `bytes`/`bytearray`/`memoryview`, on partly drained
  iterators, on random interleaved `search`/`match` runs and on a snapshot
  overwritten after the scan ran ahead; the counter tests check `detached`
  (exactly 19 for 20,000 dense matches, as the ramp and the 4 KB gate give
  it, none under the gate, 8 for the 60 sparse matches), `searched` after
  each of ten pulls (`[1, 2, 0, 4, 0, 0, 0, 8, 0, 0]`) and that `match` after buffered
  searches discards them. Written first: the counter tests failed on the
  old code, the differential tests passed on both.
- ADR-0044 records the decision, the ahocorasick-rs note, the
  alternatives and the measurements.

### Evidence

ahocorasick-rs (checked 2026-12-10): `main` has no iterator; the batching
is the open PR 186 (`ITER_BATCH_SIZE = 128`, `LOOKAHEAD_BYTES = 4 KiB`,
one `py.detach` per refill, mutable buffers searched per match with the
GIL held); issue 163 asks for an iterator. Details and links are in
ADR-0044.

Measured on an M2 Pro with release builds, Python 3.14.7 (GIL) and 3.14.2
(free-threaded), median of 7, base commit -> this change (the full tables
are in ADR-0044; they come from a local script, and `benchmarks/synthetic.py`
carries the same loops as the forms `finditer-words`, `finditer-markers`,
`finditer-first` and `scanner-words`, on its own documents):

| workload (GIL 3.14.7) | 1 thread, ms | 4 threads, ms | 4-thread speedup |
|---|---:|---:|---:|
| dense `bytes` (70K matches) | 7.6 -> 8.1 | 30.3 -> 22.0 | 1.0x -> 1.5x |
| match per 200 B, 8 MB | 15.3 -> 15.5 | 61.3 -> 17.1 | 1.0x -> 3.6x |
| match per 8 KB, 16 MB | 23.8 -> 23.8 | 95.3 -> 25.2 | 1.0x -> 3.8x |
| `next(finditer)` x 2000 | 0.4 -> 0.6 | 1.7 -> 2.3 | 1.0x -> 1.0x |

The figures were re-taken after the lock was added. On the free-threaded
build the multi-thread columns mostly move by run-to-run noise; the
exceptions are dense `str` at 4 threads (60.1 -> 50.0 ms), the short row at
8 threads (143.9 -> 159.6 ms) and the scanner's medium row (1.6x -> 2.2x at
4 threads, unexplained: the `finditer` medium row does not move).
Single-thread cost is up to 12% (dense `str` 7.8 -> 8.7 ms), about 75 ns
more per `next(finditer)`, and the free-threaded 1-thread column shows the
same cost (dense `bytes` 9.0 -> 9.9, dense `str` 8.3 -> 9.1, short 8.0 ->
8.9, about +10%). Before the lock it was up to 8% and 27 ns, so the lock is
most of the growth. A follow-up (2026-12-15, ADR-0044 "Amendment: the cost
of a pull") moved the offset conversion into the refill and replaced the
`VecDeque` and `first` slot with a `Vec` read by index: instructions
retired on dense `str` went from +8.5% over the base to -0.1%, short `str`
from +9.7% to +2.0%, and dense `bytes` stayed at +8.2% (+8.5% before). The
`bytes` rows were held up by the per-pull lock, about 107 of the 167 extra
instructions per match on macOS, where `std::sync::Mutex` is a
`pthread_mutex_t`; with the mutex dropped (below) the final tree is +4.1%
on dense `bytes`, -3.6% on dense `str`, +5.6% on `next(finditer)` (+12% wall,
210 -> 235 ns a call; 280 ns with the mutex), and dense `str` at 4 threads
is 20.6 ms (base 32.3, first version 22.1), the conversion running with the
GIL released. The first prototype
used ahocorasick-rs's 128 matches / 4 KiB with no ramp: `next(finditer)`
x 2000 took 15.5 ms instead of 0.5 ms, and the first-refill detach made it
13.6 ms instead of 2.0 ms at 4 threads, which is why the ramp and the
coverage gate exist.

`detached` over a 400 KB `bytes` haystack with 69,583 matches: 0 -> 66.
`count`: 1, unchanged. `next(finditer)`: 0, `searched` 1.

Smoke run on both builds, 8 threads each running differential `finditer`
and random `search`/`match` scanner runs against `re` over 5 patterns: no
mismatch on 3.14.7 and on 3.14.2t.

### Docs checked

- `spec/docs/api.md:135` — `finditer` scans ahead and releases the GIL
  once per large batch; #67 had it hold the GIL for each step — read
  `per_step`, `ScanCursor::refill` and `maybe_detach`
  in `src/regex.rs`; `test_a_long_loop_releases_the_gil_once_per_batch`
  counts it.
- `spec/docs/api.md:161` — the scanner's `search` scans ahead and `match`
  drops the buffer — `ScanCursor::match_here` calls `Ahead::discard`;
  `test_interleaved_scanner_search_and_match_equal_re` compares 72 runs
  with `re`.
- `spec/docs/api.md:249` and `:251` — "only `bytes` data lets other threads
  run during a long scan" was true of one-shot calls only; `finditer` and
  the scanner scan a snapshot and can release the GIL over any bytes-like
  input. Narrowed to one-shot scans; checked against `extract_snapshot_hay`
  use in `finditer_from` and
  `test_a_long_loop_releases_the_gil_once_per_batch`. The same document
  (`api.md:271`) now says threads may share one iterator, that the calls run
  one at a time with a GIL and that a second caller raises `re`'s
  `ValueError` without one: `borrow_scan`, `gil_enabled`;
  `test_threads_sharing_one_iterator_get_each_match_once`; the `re` side
  from `scanner_begin` in `Modules/_sre/sre.c` (3.13.5 plain flag, 3.14.2
  atomic exchange under `Py_GIL_DISABLED`; neither releases the GIL inside
  the search) and a 4-thread run of `re` on 3.14.7 (waits) and 3.14.2t
  (`ValueError`).
- `spec/docs/architecture.md:105` — which loops hold the GIL per step —
  enumerated `per_step` call sites: `split_from`, the general `substitute`
  path, `match_from` and `ScanCursor::match_here`; `finditer` and
  `search` go through `refill`.
- `spec/docs/architecture.md:119` — the scan-ahead rules (ramp, 64 KiB,
  gate, buffer dropped by `match`, immutability) — `AHEAD_MAX_MATCHES`,
  `AHEAD_MAX_BYTES`, `Ahead`, `ScanCursor` in `src/regex.rs`;
  `test_a_pull_scans_ahead_by_doubling`.
- `spec/docs/architecture.md:122` and `:334` — the capture scratch is
  taken per refill; the buffered matches are already in Python offsets; the
  `extract::<&str>` fetch runs per refill and per scanner `match`, not per
  pull — `ScanCursor::refill`, `ScanCursor::match_here` and
  `ScanCursor::take` (which fetches nothing). Searched `rg -n
  "extract::<&str>|yield_match|per match" spec/docs/architecture.md`.
- `spec/docs/testing.md:34` — cost guards list — read
  `tests/test_scan_ahead.py`.
- `spec/docs/index.md:200` — entry for ADR-0044 — `make docs-check`.
- `spec/docs/adr/0044-scan-ahead-in-finditer.md`, amendment — "converts
  in the refill", "a `Vec` of (byte end, `Spans`) read by index", "the first
  match is not buffered": `ScanCursor::refill`, `to_py_units`,
  `Ahead::pop`; the instruction counts come from `/usr/bin/time -l` on a
  loop of `finditer` over the dense documents (GIL 3.14.7 and free-threaded
  3.14.2, the four builds 18d374d, 66ad484, 785ca1f and the working tree);
  the lock cost from a throwaway build with the mutex replaced by an
  unchecked cell. The wall-time tables are 10 interleaved rounds of 11 runs
  of the same loops (`fi.py`, a local script), one and four threads. The
  lock-cost sentences are limited to what was measured (macOS only).
- `spec/docs/adr/0044-scan-ahead-in-finditer.md` — decisions 1 to 7 against
  the code: 1, `ScanCursor` and `Ahead` shared by `FindIter` and
  `SreScanner` (`test_finditer_equals_re`, `test_scanner_search_equals_re`);
  2, `AHEAD_MAX_MATCHES` in `ScanCursor::refill` and `AHEAD_MAX_BYTES` in
  `scan_ahead` (`test_a_pull_scans_ahead_by_doubling`,
  `test_the_first_match_costs_one_search_and_no_release`); 3, the gate in
  `maybe_detach` (`test_short_haystacks_never_release_the_gil`,
  `test_a_long_loop_releases_the_gil_once_per_batch`); 4,
  `ScanCursor::match_here` and `Ahead::discard`
  (`test_a_match_call_discards_what_was_scanned_ahead`); 5, the snapshot
  (`test_snapshot_is_not_disturbed_by_a_scan_that_ran_ahead`); 6,
  `borrow_scan`, `gil_enabled`, `Ahead::refilling`
  (`test_threads_sharing_one_iterator_get_each_match_once`,
  `test_a_free_threaded_build_with_the_gil_enabled_serializes`); 7, the
  `per_step` call sites listed above. The measurement paragraph names the
  forms `finditer-words`, `finditer-markers`, `finditer-first` and
  `scanner-words`: checked against `benchmarks/synthetic.py:FORMS` (the four
  names, ops `finditer`, `first` and `scanner`). The tables come from a
  local script on other documents, so no command here reproduces them.
- `spec/docs/dev.md:232` — the four new `synthetic.py` forms — read
  `benchmarks/synthetic.py:FORMS` and ran `synthetic.build` on each
  (checksums `count` 50,656 / 1,267, `match`); `pytest
  tests/test_bench_harness.py` (89 passed) pins the registry and the
  driver defaults.
- ADR-0014 `Status:` line — annotated with ADR-0044, checked by
  `tools/check_docs.py`.
- `src/regex.rs` `per_step` and `spans_at_text` doc comments — said
  "`FindIter` ... one bundle per step" and "once per call"; rewritten
  against the new `refill`.
- Search for the stale claim: `rg -n "per step|per-step|each scan step"
  spec/docs README.md` (ADRs excluded) leaves `architecture.md:114`, the
  `split`/`sub`/`match` statement, and `architecture.md:334`, the
  `extract::<&str>` fetch, which still runs per refill and per match.

### Spec/ADR amendments

- [acted] ADR-0044 revises ADR-0014's per-step policy for `finditer` and
  the scanner's `search`; ADR-0014's `Status:` carries the pointer.
- [open] ADR-0044 leaves `split`, the general `sub` path and the anchored
  `match` on one engine call per match with the GIL held. `split` and the
  literal-free `sub` could scan ahead the same way; no measurement yet.

### Future-task notes

- [acted] Single-thread `finditer` costs up to 12% more on dense and short
  loops. Done 2026-12-15: conversion in the refill and a `Vec` buffer
  recovered all of it on `str` and left `bytes` at +8.2% instructions
  (from +8.5%) (ADR-0044 amendment). A flat buffer of offsets was tried and was worse.
- [acted] What was left on `bytes` after the first trim was mostly the
  per-pull `Mutex` (about 107 instructions a pull and 50 ns a
  `next(finditer(...))` call on macOS). Done 2026-12-15: the mutex is gone;
  `FindIter` and `SreScanner` borrow themselves per pull and behave as `re`
  does on each build (ADR-0044 decision 6 and its amendment). The cost of
  the borrow on Linux was not measured.
- [open] Free-threaded builds do not scale dense `finditer` loops (0.6x at
  4 threads with or without the change): the cost is per-`Match`
  allocation, not the scan. Belongs to ticket 18.

### Tooling/process

- [open] The ticket text named ADR-0029 for the engine cache handoff; it is
  ADR-0030 (0029 is the A/B checksums). The tickets directory
  `.scratch/issues/` carries the old number.
- The four `finditer`/scanner forms in `benchmarks/synthetic.py` are new
  (op `finditer`, `first`, `scanner`; the `count` check kind). The harness
  refuses a counters build. It was not used for the ADR tables, which come
  from a local script of the same loops on other documents; one point of
  the plain release build ran end to end (`synthetic.py --point rurex 4
  finditer-markers`: 970 us/call, efficiency 3.72 of 4). An A/B run of the
  forms on the benchmark host would measure the same loops on the synthetic
  documents.
- zsh does not word-split `set -- $cfg`; the first counter run used the
  default knobs for every configuration because of it. Shell loops that
  split a string run under `sh`.
