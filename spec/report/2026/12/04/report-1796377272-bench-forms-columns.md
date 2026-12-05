## Report on task: bytes form as columns on the size and density sweeps

### Done

- `suite.py`: `form_sweeps()` turns one size/density sweep into an ASCII
  `str` sweep and the same document as UTF-8 `bytes`. Tests 1-4 now carry
  both; the threaded families and the pathological test stay single-form
  (ADR-0025 decision 7).
- `run.py`: the per-sweep result records `"form"`, which is what lets the
  table generator pair the two sweeps.
- `bench_tables.py`: `rows_for_forms()` renders one row per swept value
  with the real-world pages' column order (`re` str, `re` bytes, rurex
  str, rurex bytes, ratio str, ratio bytes); the header rows in the page
  were updated to match.
- `make_charts.py`: `forms_chart()` draws four lines in one panel, `str`
  solid and `bytes` dashed, so the existing chart filenames and page
  links are unchanged.
- `tests/test_bench_harness.py`: two new tests — Tests 1-4 carry exactly
  the two forms and their bytes are the same document; threaded and
  pathological carry none. 24 tests pass.
- Republished one full run on the benchmark host (143 points, up from
  125): `benchmarks/results.json`, the four form tables, all charts.

### What the new columns show

- **Scanning** (Tests 1-2): `re`'s two forms coincide to within noise
  (16.0 ms str vs 16.0 ms bytes at 16 MB), while rurex's `bytes` row is
  10-20% faster at every size (442 vs 373 µs at 16 MB). The needle is a
  byte-literal prefix in `bytes` mode and a UTF-8 one in `str` mode.
- **Dense extraction at fixed 80/KB** (Test 3): the forms nearly
  coincide (5.79 vs 5.69 ms rurex at 1 MB), because building the result
  objects dominates and the class vocabulary barely matters.
- **Extraction as a function of density** (Test 4): the interesting
  shape. At 5 matches/KB rurex takes 1.60 ms on `str` and 344 µs on
  `bytes` (x4.7), at 20/KB 2.40 ms vs 1.32 ms (x1.8), by 80/KB the two
  converge, and at 160/KB `bytes` is slightly slower (9.63 vs 11.5 ms on
  the str and bytes rows respectively). Two effects in opposite
  directions: `\d` is an ASCII byte class in `bytes` mode (a cheap
  byte-class scan) while `str` pays the Unicode class, and the result
  side builds byte slices instead of character-converted strings, which
  costs a little at high density.
- Consequence for the page's advice: "feed `bytes`" is not uniformly
  faster for extraction; it is much faster while the scan dominates and
  roughly neutral once result construction does.

### Spec/ADR amendments

- [acted] ADR-0025 gained decision 7: the form is a column on the size
  and density families and a sweep value only in Tests 10-19, with the
  reason (there the sweep *is* the regime).
- [acted] `docs/benchmarks.md`: four new column sets, one sentence of
  prose per family explaining the shape of the gap, and a Methodology
  paragraph on where the form axis lives.
- [acted] The encoding-regime report's `[open]` item about a bytes row
  for the older families is now `[acted]`, pointing here.

### Future-task notes

- [open] The threaded and pathological families stay single-form on
  purpose; the real-world Telegram and HTML pages already publish both
  forms for threaded workloads, so the coverage exists, just not in
  `docs/benchmarks.md`.
- [open] The size and density families still use ASCII documents only,
  so they say nothing about the transcode; that is what Tests 10-19 are
  for, at one size. A non-ASCII size sweep (transcode cost against
  haystack size) remains unmeasured and would answer a different
  question: whether the per-call encode amortises differently at 64 KB
  and at 16 MB.

### Tooling/process

- The table generator and the JSON schema have to change together: with
  the sweeps paired in `suite.py` but no `"form"` key in the results,
  `bench_tables.py` silently fell back to the single-form path and wrote
  four-cell rows under a seven-cell header. Caught by reading the
  regenerated page, not by `--check`, which compares tables to the JSON
  and therefore agreed with the wrong output. `bench_tables.py` now
  refuses to write a row whose cell count differs from its header's, with
  a regression test in `tests/test_bench_harness.py`.
- A republish rewrites every PNG, even where the chart shape did not
  change, because the run re-measures every point; the commit therefore
  touches all 19 images. Worth knowing before reviewing a benchmark
  diff.
