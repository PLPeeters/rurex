## Report on task: benchmark haystacks by encoding regime

### Done

- Added the encoding-regime axis to the benchmark suite: Tests 10-19,
  ten tests of eight points each (five operations × match/no-match ×
  eight regimes), at a fixed 1024 K-character document. Regimes:
  compact ASCII, UCS-1/2/4 `str` with CPython's UTF-8 cache cold and
  warm, and the same characters as UTF-8 `bytes`.
- Harness (`benchmarks/run.py`): `split` and `sub` ops, `repl`
  threading, the `bytes`-pattern adaptation, the warmer, a one-time
  warmer self-check, a cold-row drift guard, a warm-cannot-be-slower
  guard, and the `re` cold/warm control.
- Construction (`benchmarks/suite.py`): one 26-character unit per
  script so every regime holds the same character, unit and word counts
  and the same marker count within 2%; the `bytes` regime is the UTF-8
  of the UCS-2 one.
- `tests/test_bench_harness.py`: 22 tests over the construction and the
  suite wiring, since a wrong regime silently publishes a wrong page.
- Presentation: `bench_tables.py` gained ten `SECTIONS` entries,
  `make_charts.py` honours `"chart": False` so only the matching rows
  get a chart, and `docs/benchmarks.md` gained the ten sections, their
  prose and a Methodology paragraph.
- Published one full run on the benchmark host (i5-13500, CPython
  3.13.5, governor `performance`, extension sha256 `e1d6ce51…`): 19
  tests, 125 points, 4 m 18 s. All nine older tables were regenerated
  from that same run, so the page is one measurement; five new charts.

### What the new rows show

- **The cold encode dominates everything else.** On a 1024 K-character
  `str` with a cold cache, a `search` that matches at position 0 costs
  242 µs (Latin-1), 364 µs (UCS-2) and 607 µs (UCS-4), against `re`'s
  126-165 ns: ×1,900 to ×3,700. The warm row is back to 188-214 ns,
  which is the borrow path. This is the first published table in
  `docs/benchmarks.md` where `re` wins by orders of magnitude.
- **`bytes` is the shape that pays nothing.** A `findall` that cannot
  match answers in 42 µs on `bytes` against `re`'s 13.5 ms (×321),
  because the byte-class prefilter rejects the document with a
  `memchr`-style scan, while on `str` the same pattern needs the
  transcode first.
- **How visible the encode is depends on the operation.** `split` on
  whitespace returns 40 000 parts and takes ~19 ms, so the 0.5 ms
  encode is a 2% effect there and the cold and warm rows nearly
  coincide; `search` with an immediate match hides nothing. Both are
  honest rows, and the page now says so instead of claiming a uniform
  cliff.
- **The literal `sub` path (ADR-0022) holds across scripts**: `sub`
  with `\s+` to `" "` is ×2.9 to ×3.4 against `re` on every regime, and
  the cold row pays only the encode on top.

### Spec/ADR amendments

- [acted] ADR-0025 records the matrix, why the outcome axis is
  match/no-match rather than prefilter hit/miss (the prefilter scans raw
  UCS bytes, so a literal's presence is a property of the script's byte
  pattern), the warmer, and the guards. `index.md` catalogs it.
- [acted] `dev.md` states the axis and the two guards next to the
  benchmark-host rule; `docs/benchmarks.md` gains the Methodology
  paragraph and Tests 10-19.

### Future-task notes

- [acted] `benchmarks/merge_runs.py` merges the real-world suites' flat
  `points` format only; `run.py`'s nested `{tests: [{sweeps: [...]}]}`
  has no merge path, and `benchmarks/results.json` carries no
  merge provenance, so the nine published tables have always come from
  a single run. Settled by documenting it instead of adding a merge
  mode: `dev.md` now says the real-world pages publish the median of
  three runs while `docs/benchmarks.md` publishes one run with
  median-of-three repeats, and the page's Timing protocol says the
  same.
- [acted] The nine older tests still measure only compact ASCII `str`,
  deliberately: multiplying them by eight would bury the threaded
  tests' worker sweep under the encode and multiply the publication
  cycle. Settled for the size and density families by adding the form as
  a *column* (Tests 1-4 run on `str` and on the same document as
  `bytes`); threaded and pathological stay single-form (ADR-0025).
- [acted] The warmer depends on `FindIter`'s `extract::<&str>` filling
  CPython's cache (`src/regex.rs`). `architecture.md` now names all five
  paths that fill it (`FindIter` and `SreScanner` steps, `Scanner.scan`,
  a lazy `Match.endpos`, the layout fallback) and says the benchmark's
  warm regime is built from the first of them; the "never writes"
  wording in `dev.md`, `docs/benchmarks.md` and ADR-0025 was qualified
  to the transcode path.
- [open] The UCS-4 rows pay the stand-in block check measured in issue
  #2 (2.6% of the cold transcode). It is inside the cold rows' noise
  here and not separately visible; no action unless the check is
  optimised, at which point the UCS-4 cold rows should move by that
  amount.

### Tooling/process

- The host has no `uv` on the `web@` PATH, so the free-threaded venv was
  copied from the published checkout (`.venv-t`, CPython 3.14.8, GIL
  off) and rebuilt with `python -m maturin develop --release`; `make
  venv` does not create `.venv-t`.
- A full `run.py` on the host takes 4 m 18 s for 19 tests and 125
  points, so a republication is cheap; the three-run cycle the real-world
  pages need is not (see the merge note above).
- The scratch tree lives at `/web/benchmark/bench-enc` (tree, both
  venvs, results, charts); `/web/benchmark/rurex` was read only for
  copying `.venv-t` and was not rebuilt, so its recorded artifact hashes
  stay valid.
