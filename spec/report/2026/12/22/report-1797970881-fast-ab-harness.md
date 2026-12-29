## Report on task: a faster paired A/B harness

### Done

- `benchmarks/ab.py` takes each pair from two new `benchmarks/worker.py`
  processes and times one burst in each, instead of one child per point
  with five rounds, warm-ups and calibrations. Iterations are calibrated
  once per row and shared by both sides.
- Pairs stop when the half-width of the bootstrap 95% interval of the
  median ratio is at most `--ci` percent (0.5), between `--samples` (8,
  or 5 under `--instructions`) and `--max-samples` (30).
- `--instructions` works on macOS through `proc_pid_rusage`, around the
  burst only. Linux does the same with `perf stat --control`.
- `synthetic.py`, `telegram.py` and `frontend_html.py` each give the
  workers a `workload(form)`.
- Long-lived workers, the first design, were dropped: a process keeps a
  timing offset that pairs from the same two processes cannot average
  out. A/A medians of different process pairs ranged from -1.0% to +1.6%
  (`finditer-words`), -3.9% to +1.1% (`finditer-first`) and -1.7% to
  +1.5% (homepage `bytes`), with intervals that did not overlap. With a
  new pair per sample, five A/A repeats of 12 pairs stayed within 0.7%
  and every interval covered zero.
- Review fixes: the macOS counter read `ri_cycles`, one field past
  `ri_instructions`, and now reads the right one (94.19 G for a Python
  loop against 94.21 G instructions retired from `/usr/bin/time -l`, which
  also reported 13.4 G cycles). A Ctrl-C during a burst left the worker,
  and so the driver with the core lock, waiting for ever; the worker now
  breaks its barriers, and the driver kills a worker that does not exit
  within 30 s.

- `--instructions` became an instructions-only mode: rows carry the
  instruction ratio and its interval and no wall time, layout floors are
  refused, no burst is rejected for efficiency or load, there is no
  warm-up, a row takes at least 5 pairs, and single-threaded rows run
  `--jobs` at a time, on Linux each held to a locked core of its own.
- A telegram worker loads the posts from a parsed cache
  (`telegram.py:load_posts`). The driver builds a missing corpus cache
  before the first worker starts, so the first two workers of a row now
  load together.
- Second review: a run that failed or was interrupted waited for a worker
  that did not reply, without limit in a burst or a load of a parallel run,
  with the core lock held. The driver now kills every open worker at once
  (`ab.py:OpenSides`). A worker under `perf` and its wrapper form a process
  group, so that the kill reaches both; before, the worker outlived it.
  `parse_perf_count` accepts the event with modifiers (`instructions:u`,
  `cpu_core/instructions/u`).

- Instruction runs calibrate each row's iteration count, in two workers of
  their own (`ab.py:measure_cell`), for bursts of 0.05 s.
  `--iterations` has no default now. A row that reaches `--max-samples`
  with a wide interval prints `NOT CONVERGED` and the reason.
- Pull request review: `synthetic` and `small_call` bursts scored their
  efficiency from the CPU clock of the process, so several threads added up
  to about 4 at 4 threads and a starved one passed; each thread's own clock
  is read now (`worker.py:efficiency`). `perf stat` counted the whole
  worker; it now counts the burst only (`ab.py:perf_stat`,
  `worker.py:PerfControl`). The corpus benches compare a digest of every
  document's result, once per row. A bad `--iterations` is refused. The
  lexer rows make their strings and reset the cold-read state before the
  burst. The telegram cache is read one post at a time.
- Second pull request comment: on a GIL build, one starved thread among
  others that ran in parallel still passed. The score now also reads how
  long threads were ready to run without a core
  (`measurement.py:thread_run_delay_s`, `measurement.py:process_times_s`).
- A timed run with more threads than physical cores was accepted, and only
  recorded that threads shared a core. It is now refused
  (`ab.py:check_cores`).
- Third pull request comment. Timed rows calibrated in the workers of their
  first pair, whose bursts then ran warmer than later ones; they now
  calibrate in workers of their own. A worker ends right after its burst
  (`ab.py:Side.burst`), so the second side of a corpus pair decodes after the
  first freed its own. The `perf` probe now counts and reads the count, and a
  probe that hangs is a usage error (`ab.py:perf_required`). The
  `Events enabled` and `Events disabled` lines of `perf` are left out. The
  homepage burst counts its matches as the published run does. A telegram
  cache whose post lengths do not add up is built again.
- Fourth pull request comment. `perf_required` and `Side.burst` turn an
  unreadable or malformed count output, a failed probe and undecodable stderr
  into refusal errors instead of tracebacks. `Side` cleans up its temporary
  directory when construction fails, and `Side.close` always cleans it up
  without masking the original error. `perf` notices with CRLF endings or
  ANSI/timestamp prefixes are filtered while worker stderr survives. The
  Linux `perf` path and `--jobs` were validated on `regexus`, and tests cover
  the new error paths.
- Fifth pull request comment. Telegram cache reads treat an open/read
  `OSError`, an `EOFError` in the length table and a short post read as an
  unusable cache, so `load_posts` rebuilds it; tests cover each failure path
  and `dev.md` names unreadable caches too. The tests stub `os` and `array`
  only inside `telegram`, not process-wide, so unrelated callers are unaffected.

### Old and new driver

Apple M2 Pro. The new driver was measured on 2026-12-27, after the review
changes, and the old one, that of `upstream/main`, on 2026-12-26
(`small_call`: 2026-12-27). Both compared the same two release builds, the
commits before and after "Scan ahead in finditer and the scanner", with
`--retries 10`. Runs went one at a time, at a load average of 3 to 5 from
other work for the new driver and 4 to 22 for the old one.

| matrix | rows | old, 6 pairs | new, default | new, 6 pairs |
| --- | --- | --- | --- | --- |
| `finditer-*`, 1 and 4 threads, A/B | 6 | 726 s | 184 s, 177 s | 52 s |
| `finditer-*`, 1 and 4 threads, A/A | 6 | 677 s | 140 s, 139 s | not timed |
| `small_call`, A/B | 7 | 19 s | 101 s, 90 s | 42 s |
| telegram, 1 and 4 threads, A/B | 4 | 257 s | 347 s, 336 s | 75 s |

The new default is slower on two benches. An old `small_call` point was
already one process with under 0.3 s of timed calls, so new workers, a
0.25 s burst and up to 30 pairs cost more. A telegram pair is cheaper than
before, but all 8 rows ran to 30 pairs. Telegram used a generated corpus of
1M posts, with its parsed cache already built. Homepage was not timed,
because its corpus was not on the machine.

Half-width of the intervals, in percentage points:

| matrix | old, median | old, largest | new, median | new, largest |
| --- | --- | --- | --- | --- |
| `finditer-*`, A/B | 0.75 | 6.03 | 0.64, 0.49 | 0.94, 0.59 |
| `finditer-*`, A/A | 1.76 | 20.11 | 0.54, 0.47 | 0.56, 0.60 |
| `small_call` | 0.88 | 2.40 | 0.49, 0.40 | 1.39, 0.91 |
| telegram | 2.32 | 3.44 | 1.31, 1.45 | 1.61, 1.62 |

Ratios of the `finditer-*` rows are percent, candidate over baseline:

| form | threads | A/B old | A/B new, run 1 | A/B new, run 2 |
| --- | --- | --- | --- | --- |
| words | 1 | +4.4 [+3.2, +5.1] | +3.6 [+2.9, +4.1] | +3.0 [+2.5, +3.5] |
| markers | 1 | +1.8 [+1.5, +2.7] | +2.0 [+1.1, +2.4] | +2.3 [+2.0, +3.0] |
| first | 1 | +5.1 [+1.9, +5.4] | +3.3 [+2.8, +4.4] | +3.6 [+3.0, +4.2] |
| words | 4 | -48.0 [-48.2, -47.5] | -46.7 [-47.0, -46.4] | -47.2 [-47.5, -46.5] |
| markers | 4 | -70.6 [-70.8, -70.2] | -69.9 [-70.3, -69.8] | -70.5 [-70.6, -69.9] |
| first | 4 | +7.4 [-0.1, +12.0] | +3.9 [+3.0, +4.8] | +3.7 [+3.3, +4.3] |

| form | threads | A/A old | A/A new, run 1 | A/A new, run 2 |
| --- | --- | --- | --- | --- |
| words | 1 | +0.3 [-1.0, +3.6] | -0.1 [-0.8, +0.3] | -0.6 [-1.1, -0.2] |
| markers | 1 | +0.0 [-1.2, +0.2] | +0.1 [-0.5, +0.6] | -0.2 [-0.7, +0.1] |
| first | 1 | -0.3 [-1.2, +1.3] | +0.2 [-0.4, +0.7] | +0.4 [-0.1, +0.9] |
| words | 4 | +0.1 [-0.9, +0.5] | -0.0 [-0.6, +0.5] | +0.0 [-0.5, +0.2] |
| markers | 4 | +1.4 [-6.3, +33.9] | +0.2 [-0.2, +0.7] | +0.0 [-0.4, +0.6] |
| first | 4 | -0.8 [-9.1, +9.2] | -0.9 [-1.2, -0.2] | -0.5 [-1.1, +0.1] |

The A/B medians of the two drivers differ by at most 3.6 points at
`first`/4, where the old interval is 12 points wide, and by at most 1.8
elsewhere. The two new runs differ by at most 0.6. Two of the 12 new A/A
intervals exclude zero, so a delta below about 1% needs a repeat.

Before the review changes, the standard matrix (`literal-str`, `group-str`, `zero-width`,
`cold-ucs4`, `rotating-32`, `split-str` at 1, 4 and 8 threads), new driver:
613 s by default, with 12 of the 18 rows at 30 pairs, and 203 s with
`--max-samples 8`, with 15 rows above `--ci`.

With `--instructions` and default options, the 17 single-threaded
`synthetic` rows took 13.7 s, the six `finditer-*` rows at 1 and 4 threads
9.0 s, and the 7 `small_call` rows 1.7 s. The old driver counts
instructions on Linux only.

### Instruction counts on macOS

`--instructions` at 50 iterations, `literal-str` and `group-str` at 1 and 4
threads, the same two builds. A/B and A/A each ran 8 pairs per row.

| form | per call | burst from its side's median | A/B | A/A |
| --- | --- | --- | --- | --- |
| `literal-str` | 34.0 M | at most 0.04% | -0.00% to +0.00% | -0.00% |
| `group-str` | 0.65 M | at most 0.8% | +0.02% to +0.09% | -0.4% to +0.1% |

### Faster instruction runs and corpus loads

Apple M2 Pro (8 performance cores), 2026-12-26, load average 3 to 8 from
other work and from the runs themselves. A/A at `--threads 1` with
`--instructions` and default options, on the same extension: the harness
before this work, with rows in parallel at 50 iterations, and with
calibrated counts.

| rows | before | parallel, 50 iterations | calibrated |
| --- | --- | --- | --- |
| 17 `synthetic` | 439 s | 215 s | 14.5 s |
| 7 `small_call` | not timed | 8.8 s | 2.2 s |

At 50 iterations a `mapped-sub` burst took 7.6 s, and `group-str`,
`window-search`, `rotating-32`, `bytes-like-match`, `finditer-first` and
`zero-width` took 17, 23, 30, 30, 30 and 30 pairs. With calibrated counts
(from 1 for `mapped-sub` to 206844 for `finditer-first`) every row took 5
pairs, except `zero-width`, which took 30 and did not converge.

In the calibrated run every interval covered zero except two:
`bytes-like-match` [+0.00%, +0.15%] and `search-ascii` [+0.04%, +0.14%].
The largest median was 0.23% from zero.

Burst lengths on macOS, three `synthetic` and two `small_call` runs each.
The last three columns are the 16 `synthetic` rows without `zero-width`,
48 row runs; all `small_call` rows took 5 pairs at each length.

| `--burst` | `synthetic` | `small_call` | above 5 pairs | half-width, median | SD of counts, median |
| --- | --- | --- | --- | --- | --- |
| 0.02 s | 14.5 to 16.1 s | 1.4 s | 7 | 0.24% | 0.15% |
| 0.05 s | 9.1 to 15.6 s | 1.7 s | 1 | 0.15% | 0.09% |
| 0.1 s | 18.8 to 19.2 s | 2.4 s | 1 | 0.13% | 0.08% |

0.05 s is the shortest at which rows stop at the minimum.

The wider spread of some counts came from the fixed 50 iterations more than
from rows running beside each other. Standard deviation over the median of
24 processes per cell, in 3 interleaved rounds:

| row | iterations, burst | `--jobs 1` | `--jobs 4` | `--jobs 8` |
| --- | --- | --- | --- | --- |
| `window-search` | 50, 0.6 ms | 0.35% | 0.49% | 0.51% |
| `window-search` | 4922, 51 ms | 0.33% | 0.30% | 0.33% |
| `group-str` | 50, 2 ms | 0.37% | 0.44% | 0.77% |
| `group-str` | 1133, 43 ms | 0.04% | 0.04% | 0.07% |
| `literal-str` | 24, 45 ms | 0.04% | 0.02% | 0.05% |
| `split-str` | 17, 48 ms | 0.08% | 0.12% | 0.10% |

A few `window-search` processes count about 1.3% high at either length, which
sets its standard deviation. Its interquartile range at `--jobs` 1, 4 and 8
was 0.30%, 0.34% and 0.58% at 50 iterations, and 0.22%, 0.08% and 0.06% at
the calibrated count.

`zero-width` counts differ between processes (SD about 1.6%) and are steady
within one (0.01% between bursts), so a longer burst does not help: it ran
to the cap in 9 of 10 runs at 0.02 to 0.1 s. Each match there is empty, and
the retry after it builds a new PikeVM cache (`retry.rs:RetryEngine::retry`):
7.7 heap allocations per match, where `.` makes none. The instruction cost
of the macOS allocator differs between processes: a C loop of `malloc` and
`free` had an SD of 0.8% and a range of 2.6% over 20 processes. A throwaway
build that reused the cache made no allocation per match, and over 20
processes its SD was 0.11% against 1.56%, at 2291 instructions per character
against 5913. The extension is unchanged.

A telegram worker's `workload` on a generated corpus of 1M posts (347 MB of
UTF-8), three runs each: 3.7 s before, 0.16 s from the cache, and 0.11 s
since the posts are read one at a time, which cut the peak memory of the
load from 827 to 453 MB; building the cache took 4.1 s once. The posts were byte-identical. The published corpus
was not on the machine.

A Ctrl-C typed in a pseudo-terminal during a parallel run ended the driver
in under 0.1 s, with no worker left and the core lock free, both on the
macOS path and with each worker under a stand-in `perf`, in a group of its
own. SIGINT sent to the driver alone or to its group did the same. Workers
that never reply ran in the harness tests only.

On a free-threaded CPython 3.14.2 build of this branch, a 4-thread
`literal-str` burst scored an efficiency of 3.97 with the process clock and
1.00 with the clock of each thread, and `finditer-words` the same.

The wait for a core, on GIL builds with 4 threads, five bursts each. Linux
is the worker of this branch in a CPython 3.15 container, with stand-in work
and each thread on a core of its own; a busy loop then shared one of them.

| work | healthy, new | healthy, before | shared core, new | shared core, before |
| --- | --- | --- | --- | --- |
| hashing, GIL released | 1.00 | 3.46 to 3.89 | 0.50 | 1.88 to 2.18 |
| hashing and Python | 1.00 | 2.81 to 3.15 | 0.53 to 0.56 | 2.31 to 2.72 |
| Python, GIL held | 0.99 | 1.00 to 1.08 | 0.80 to 0.84 | 0.83 to 1.02 |

A floor on each thread's CPU / wall would not do: `finditer-words` on the
M2 Pro has about 0.53 per thread, because its threads also wait for the GIL.

The same check on the M2 Pro with the rurex release build, 4 threads and
five bursts per row, first with the machine nearly idle (load 2.7) and then
with 12 busy loops:

| work | idle | rejected | overloaded | rejected |
| --- | --- | --- | --- | --- |
| `finditer-words` | 0.96 to 0.97 | 0 of 5 | 0.55 to 0.59 | 5 of 5 |
| `finditer-markers` | 0.98 | 0 of 5 | 0.54 to 0.56 | 5 of 5 |
| `literal-str` | 1.00 | 0 of 5 | 0.85 to 0.92 | 4 of 5 |
| telegram `str` | 1.00 | 0 of 5 | 0.90 to 0.91 | 1 of 5 |
| telegram `bytes` | 1.00 | 0 of 5 | 0.78 to 0.92 | 1 of 5 |

macOS thus misses a mild loss, mostly on telegram. The timings above were
taken before this change.

A burst in a worker that had calibrated, against one in a new worker, same
build and iteration count, 12 paired bursts per row on 2026-12-28:

| row | calibrated against new | 95% interval |
| --- | --- | --- |
| `finditer-words`, 1 thread | +0.68% | -0.00 to +1.10 |
| `finditer-words`, 4 threads | +0.94% | -0.05 to +1.62 |
| `literal-str`, 1 thread | +0.14% | -0.13 to +0.48 |
| `search-ascii`, 1 thread | +0.21% | -0.38 to +0.67 |
| `search-nonascii`, 1 thread | -0.04% | -0.28 to +0.51 |

The driver before and after the changes of the third comment, one A/A run
each on the M2 Pro, 6 pairs for the timed matrices. The peak is the memory of
all workers together, sampled every 0.3 s:

| matrix | before | after | peak before | peak after |
| --- | --- | --- | --- | --- |
| `finditer-*`, 1 and 4 threads | 46.3 s | 47.2 s | 66 MB | 65 MB |
| `small_call` | 42.0 s | 42.7 s | 93 MB | 82 MB |
| telegram, 1M generated posts, 1 and 4 threads | 81.5 s | 76.5 s | 3841 MB | 2377 MB |
| `synthetic --instructions`, 1 thread | 14.4 s | 14.7 s | 660 MB | 561 MB |

On a memory-limited host, `RUREX_TG_LIMIT=100000` limits each Telegram A/B
worker to the first 100,000 posts of the default 1M-post corpus; a missing
parsed cache is still built from the whole source once before workers start
(`telegram.py:load_posts`, `ab.py:build_corpus_cache`).

### Real `perf` validation on regexus

On 2026-12-29, on `regexus` (13th Gen Intel Core i5-13500, 10 physical /
20 logical CPUs, Linux `perf` 6.12.113, `perf_event_paranoid=1`), a plain
release build of the PR head (`maturin develop --release`, extension sha256
`70763291ebca7e2e651e29262d08be1fc1e15baffe66caae5502feb19a8ad4e6`) was run
through the real Linux instruction path:

    python benchmarks/ab.py --bench synthetic \
        --forms literal-str,group-str,finditer-words --threads 1,4 \
        --instructions --jobs 2 --samples 5 --max-samples 5 --aa \
        --json /tmp/syn-jobs2.json
    python benchmarks/ab.py --bench synthetic \
        --forms literal-str,group-str,finditer-words --threads 1,4 \
        --instructions --jobs 1 --samples 5 --max-samples 5 --aa \
        --json /tmp/syn-jobs1.json
    python benchmarks/ab.py --bench small_call --threads 1 \
        --instructions --jobs 2 --samples 5 --max-samples 5 --aa \
        --json /tmp/small-jobs2.json
    python benchmarks/ab.py --bench small_call --threads 1 \
        --instructions --jobs 1 --samples 5 --max-samples 5 --aa \
        --json /tmp/small-jobs1.json

Both runs of the 6 `synthetic` rows and both runs of the 7 `small_call` rows
finished at 5 pairs on `ci`. Every `small_call` interval covered zero; one
`synthetic` interval was [+0.000%, +0.005%] around a median of +0.002%, so
it excluded zero just above it, inside the repeat-before-trusting range noted
above. The largest absolute
median ratio was 0.016% (`synthetic`) and 0.184% (`small_call`). Independent
`--jobs 1` and `--jobs 2` runs agreed in median per-call instruction counts
within 0.201% and 0.170%. Stderr had only the core-lock line, without
`Events` notices. A SIGINT sent to a real-`perf` run stopped the driver in
0.016 s, left no `perf` or worker process and released the core lock.

### Docs checked

- `spec/docs/dev.md:203` — a rejected pair is retried, none under
  `--instructions` — read `ab.py:paired_bursts` and `ab.py:measure_cell`;
  tests.
- `spec/docs/dev.md:207` — how a paired burst is scored — read
  `worker.py:efficiency`, `worker.py:Gates.follow`,
  `measurement.py:thread_run_delay_s` and `measurement.py:process_times_s`;
  starved-thread and GIL tests, and the runs above.
- `spec/docs/dev.md:233` — which thread counts a timed run refuses — read
  `ab.py:check_cores` and `measurement.py:usable_physical_cores`; core-count
  tests, and the count in Linux containers of 2 and 4 CPUs.
- `spec/docs/dev.md:242` — pair order, one process per burst, loading,
  warm-ups, who builds a corpus cache — read `ab.py:measure_cell`,
  `ab.py:Side`, `ab.py:build_corpus_cache`, `worker.py:serve`; lifecycle
  and cache-order tests.
- `spec/docs/dev.md:256` — what ends a worker of a run that fails or is
  interrupted — read `ab.py:OpenSides`, `ab.py:measure_cell`,
  `ab.py:run_matrix`, `ab.py:Worker`; stuck-worker tests.
- `spec/docs/dev.md:260` — calibration, burst defaults and corpus bursts —
  read `ab.py:measure_cell`, `ab.py:main`, `worker.py:Bursts.calibrate` and
  the three `workload` functions; calibration and default tests.
- `spec/docs/dev.md:274` — the telegram cache and when it is built again,
  including unreadable and short caches — read `telegram.py:load_posts`,
  `telegram.py:read_posts` and `telegram.py:source_key`; cache tests.
- `spec/docs/dev.md:287` — stopping rule, minimum pairs, `--aa` and the
  `NOT CONVERGED` line — read `ab.py:stop_reason`, `ab.py:row_line` and
  `ab.py:main`; stopping and default tests.
- `spec/docs/dev.md:304` — `RUREX_TG_LIMIT=100000` for low-memory Telegram
  A/B runs, and the whole-source first cache build — read
  `telegram.py:read_posts`, `telegram.py:load_posts`,
  `telegram.py:workload` and `ab.py:build_corpus_cache`.
- `spec/docs/dev.md:352` — `check` field per burst — read
  `worker.py:Bursts.run`, `ab.py:measure_cell`, `ab.py:check_mismatch` and
  the corpus checks; tests with a wrong candidate.
- `spec/docs/dev.md:401` — instruction runs: output, floors, warm-up, burst
  length, `--jobs`, seeds — read `ab.py:main`, `ab.py:job_slots`,
  `ab.py:run_at_once`, `ab.py:run_matrix`; tests, and the runs above on
  macOS.
- `spec/docs/dev.md:448` — instruction counts per host — read
  `measurement.py:instructions_retired` and `ab.py:Side`; ran
  `--instructions` on macOS and checked the counter against
  `/usr/bin/time -l`, and ran the Linux path on `regexus` with real `perf`
  6.12.113, `--jobs` 1 and 2, and SIGINT cleanup (see "Real `perf` validation
  on regexus").
- `spec/docs/dev.md:462` — `perf` stderr printing without the `Events` lines
  — read `ab.py:Side.close` and `ab.py:without_perf_notices`; tests for CRLF,
  prefixed and near-miss lines, and missing captured stderr.
- `spec/docs/dev.md:498` — floors are read by timed runs — read
  `ab.py:main`; usage tests.
- `spec/docs/testing.md:93` — what the harness tests cover — ran
  `pytest tests/test_bench_harness.py`.

### Future-task notes

- [open] `feature/finditer-scan-ahead` adds forms to `synthetic.py`. A
  three-way merge onto the new module had no conflicts; run
  `tests/test_bench_harness.py` after that rebase, and update
  `FORMS_DEFAULTS` if the test asks.
- [acted] The Linux `perf` path had no run on a real `perf` host. Validated
  on `regexus` with real `perf` 6.12.113 and `--jobs` 1 and 2 on `synthetic`
  and `small_call`, plus real-`perf` SIGINT cleanup and core-lock release
  (see "Real `perf` validation on regexus").
- [open] SIGTERM or SIGHUP ends the driver with no kill. A worker under
  `perf`, in a group of its own, then ends when its input does, after the
  burst it is in; one that is stuck stays.
- [acted] A telegram worker takes about 5 s to load the corpus, so a
  telegram pair takes about 8 s. A parsed cache would cut most of it.
  Resolved by `telegram.py:load_posts`.
- [acted] The corpus caches are written through a fixed `.part` name
  (`telegram.py:resolve_data`, `frontend_html.py:build_corpus`), so two
  processes that build one at once can corrupt it. `ab.py` starts a row's
  first workers one after the other for this reason. Resolved for `ab.py`,
  which now builds the caches itself, under the core lock, before any
  worker; the `.part` names are unchanged.
- [acted] Under `--instructions` the row stops on the instruction ratio but
  prints only the wall interval, so a `(cap)` row does not show how wide
  the instruction interval was. Resolved: the row prints the instruction
  interval and no wall figure.
- [acted] At 50 iterations a `group-str` burst lasts about 2 ms. At a load
  average near 5 the efficiency check rejected three such pairs in a row
  once, which aborted the run; the same command passed on the next try. A
  higher `--iterations`, or a floor on the burst length, would avoid it.
  Resolved for instruction runs, which reject nothing; a wall run of this
  row can still be rejected.
- [acted] The pairs of a row run one after the other, so an instruction
  matrix takes as long as its longest row. Resolved by calibrating each
  row's iteration count.
- [needs-decision] `retry.rs:RetryEngine::retry` builds a new PikeVM cache
  and new slots for each empty match. Reusing them would make zero-width
  iteration cheaper (see the figures above), but it changes the extension,
  and threads share the engine.
- [acted] A wall run of telegram `str` at 4 threads on the M2 Pro, with
  `RUREX_TG_LIMIT=100000` on the generated corpus, aborts on an efficiency
  of about 0.3, with the harness before this change too. Resolved: under the
  GIL the CPU time of all threads counts together (`worker.py:efficiency`);
  the run now scores 1.02.
- [acted] On a GIL build, one starved thread among others that run in
  parallel passes the efficiency check of `worker.py:efficiency`. Resolved
  by the wait for a core.
- [open] macOS reports that wait for the whole process only, so one thread
  that loses less than about a tenth of the CPU time of all threads passes.
