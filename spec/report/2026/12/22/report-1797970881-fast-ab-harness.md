## Report on task: a faster paired A/B harness

### Done

- `benchmarks/ab.py` takes each pair from two new `benchmarks/worker.py`
  processes and times one burst in each, instead of one child per point
  with five rounds, warm-ups and calibrations. Iterations are calibrated
  once per row and shared by both sides.
- Pairs stop when the bootstrap 95% interval of the median ratio is
  within `--ci` percent (0.5), between `--samples` (8) and
  `--max-samples` (30).
- `--instructions` works on macOS through `proc_pid_rusage`, around the
  burst only. Linux keeps `perf stat` over the whole worker.
- `synthetic.py`, `telegram.py` and `frontend_html.py` each give the
  workers a `workload(form)`.
- Long-lived workers, the first design, were dropped: a process keeps a
  timing offset that pairs from the same two processes cannot average
  out. A/A medians of different process pairs ranged from -1.0% to +1.6%
  (`finditer-words`), -3.9% to +1.1% (`finditer-first`) and -1.7% to
  +1.5% (homepage `bytes`), with intervals that did not overlap. With a
  new pair per sample, five A/A repeats of 12 pairs stayed within 0.7%
  and every interval covered zero.

### Old and new driver

Same two builds (`upstream/main` against `feature/finditer-scan-ahead`),
forms and threads, on an Apple M2 Pro, 2026-12-22. The `finditer-*` forms
come from the candidate branch and ran from a scratch copy of the harness.
Ratios are percent, candidate over baseline.

| form | threads | A/B old | A/B new | A/A old | A/A new |
| --- | --- | --- | --- | --- | --- |
| words | 1 | +3.1 [+2.5, +4.4] | +2.9 [+2.4, +3.2] | +0.2 [-0.4, +0.8] | +0.2 [-0.5, +0.5] |
| markers | 1 | +2.0 [+1.8, +2.3] | +2.2 [+1.9, +2.8] | +0.0 [-1.7, +0.1] | -0.2 [-0.4, +0.5] |
| first | 1 | +5.9 [+3.8, +9.3] | +5.9 [+5.4, +6.4] | +1.1 [-0.9, +2.8] | +0.3 [-0.1, +1.2] |
| words | 4 | -45.2 [-46.1, -43.7] | -46.2 [-46.3, -45.4] | -0.4 [-1.0, +0.4] | -0.2 [-0.6, +0.9] |
| markers | 4 | -69.8 [-70.1, -69.5] | -70.4 [-70.8, -70.0] | -0.0 [-1.1, +0.3] | +0.1 [-0.4, +1.1] |
| first | 4 | +4.4 [-1.7, +13.5] | +4.7 [+4.2, +5.1] | -2.8 [-8.0, +0.7] | -0.0 [-0.5, +0.7] |

| wall time | old (6 samples) | new (8 to 30 pairs) |
| --- | --- | --- |
| A/B matrix | 722 s | 144 s |
| A/A matrix | 739 s | 259 s |

The standard matrix (`literal-str`, `group-str`, `zero-width`,
`cold-ucs4`, `rotating-32`, `split-str` at 1, 4 and 8 threads, default
options) took 568 s at a load average near 5; 12 of its 18 rows ran to the
cap. The matrices above ran before the last change, which starts the two
workers of a row's first pair one after the other instead of together.

### Docs checked

- `spec/docs/dev.md:203` — a rejected pair is retried — read
  `ab.py:paired_bursts` and its tests.
- `spec/docs/dev.md:216` — pair order, one process per burst, start order
  of the workers, warm-ups — read `ab.py:measure_cell`, `ab.py:Side`,
  `worker.py:serve`; lifecycle test.
- `spec/docs/dev.md:228` — calibration and corpus bursts — read
  `worker.py:Bursts.calibrate` and the three `workload` functions.
- `spec/docs/dev.md:235` — stopping rule and `--aa` — read
  `ab.py:stop_reason` and `ab.py:main`; stopping tests.
- `spec/docs/dev.md:280` — `check` field per burst — read
  `worker.py:Bursts.run` and `ab.py:check_mismatch`.
- `spec/docs/dev.md:302` — instruction counts per host — read
  `measurement.py:instructions_retired` and `ab.py:Side`; ran
  `--instructions` on macOS; the Linux path ran only against a stand-in
  `perf`.
- `spec/docs/testing.md:59` — what the harness tests cover — ran
  `pytest tests/test_bench_harness.py` and `make check`.

### Future-task notes

- [open] `feature/finditer-scan-ahead` adds forms to `synthetic.py`. A
  three-way merge onto the new module had no conflicts; run
  `tests/test_bench_harness.py` after that rebase, and update
  `FORMS_DEFAULTS` if the test asks.
- [open] The Linux `perf` path has no run on a real `perf` host. Check
  one `--instructions` row on `regexus`.
- [open] A telegram worker takes about 5 s to load the corpus, so a
  telegram pair takes about 8 s. A parsed cache would cut most of it.
- [open] The corpus caches are written through a fixed `.part` name
  (`telegram.py:resolve_data`, `frontend_html.py:build_corpus`), so two
  processes that build one at once can corrupt it. `ab.py` starts a row's
  first workers one after the other for this reason.
- [open] Under `--instructions` the row stops on the instruction ratio but
  prints only the wall interval, so a `(cap)` row does not show how wide
  the instruction interval was. Short forms such as `group-str` spread
  about 2% per burst at 50 iterations.
