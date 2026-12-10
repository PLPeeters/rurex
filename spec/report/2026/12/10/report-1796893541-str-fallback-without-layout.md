## Report on task: `str` without a layout keeps `re` parity on lone surrogates

### Task (archived from .scratch/issues/23-str-fallback-without-layout.md)

**What to build:** Add a correct path for a `str` haystack that does not need the PEP 393 layout. Today, if `layout()` returns `None`, every `str` uses `to_cow` (CPython's strict UTF-8 encoder). A lone surrogate then raises `UnicodeEncodeError`, where `re` matches. This applies to an exact `str` and to a subclass.

**Source:** review of lorien/rurex#12 (item 1). The PR qualified the sentence in `api.md` and left this fallback as a separate task.

**Possible approach:** Read the code points with `PyUnicode_ReadChar` (limited API) and transcode them with the same stand-in mapping as `transcode_scalar`. This path is slow, but it runs only when the layout is unavailable.

**Context:**
- The layout check runs once at import (ADR-0032). The Rust unit test does `layout(py).expect("layout")`, so a CI interpreter where detection fails gives a red build.
- The fallback must give the same output and first error as `transcode_scalar` (ADR-0012, ADR-0023).

**Blocked by:** lorien/rurex#12.

**Status:** done

- [x] AC1: With layout detection forced off, `rurex.compile("c").search("ab\ud800cd")` matches like `re`, for an exact `str` and a subclass.
- [x] AC2: With layout detection forced off, the differential tests in `tests/test_str_subclass.py` and the surrogate tests pass.
- [x] AC3: `api.md` no longer qualifies subclass and lone-surrogate parity on layout detection.

Resolution: ADR-0043; the path runs `PyUnicode_ReadChar` over the call's window.

### Done

- `utf8_by_code_point` (`src/utf8.rs`) reads the call's window with
  `PyUnicode_ReadChar` and transcodes it as UCS-4 through the same
  `transcode` as the layout path. `utf8_of_filtered` calls it where it
  called `to_cow`, for a failed detection and for an unready legacy
  string. Output, stand-in mapping and first error are the layout path's.
- `rurex._layout_off(bool)` turns the layout off for the process. It exists
  only in the `counters` build (`utf8::test_hook`, an atomic flag checked
  in `layout`), so the release surface has neither the function nor the
  check. The `layout_off` fixture is in `tests/conftest.py`.
- `tests/test_no_layout.py` runs the lone-surrogate case for an exact `str`
  and a subclass, and re-runs the differential tests of
  `test_str_subclass`, `test_surrogates`, `test_sub_surrogates`,
  `test_surrogate_stand_in_collision` and `test_window_transcode` with the
  layout off. `test_the_hook_sends_a_cold_str_down_the_fallback` proves the
  hook takes effect: it fails with the check in `layout` bypassed. A Rust
  test compares both paths on random strings, windows and `stand_in`
  settings.
- `benchmarks/no_layout_speed.py` times the code-point read against the
  layout path and `str.encode` on cold 1M-character strings; ADR-0043
  decision 2 and the slide quote its output. It is the one benchmark that
  times the `counters` build (`_layout_off` exists only there); it takes the
  core lock with no cores named and clears the last cold read before each
  timer.
- ADR-0043 records the decision and the measured speed of the path (3.0 to
  4.2 ms per 1M characters, 2.3 to 3.3 times slower than the layout
  path); `api.md` no longer qualifies the subclass and lone-surrogate
  claims on layout detection.

### Docs checked

- `spec/docs/api.md:490` — answers do not depend on layout detection —
  `utf8_by_code_point`; `tests/test_no_layout.py` and the Rust test
  `the_code_point_path_matches_the_layout_path`.
- `spec/docs/architecture.md:272` — a failed layout validation reads a `str`
  by code point and gives the fast path's answers — `utf8_by_code_point`,
  `utf8_of_filtered` in `src/utf8.rs`.
- `spec/docs/architecture.md:310` — the cache-fill list is three paths, no
  longer four: the `to_cow` fallback is gone — `rg -n "to_cow" src/`
  finds only a history comment (`src/utf8.rs:892`).
- `spec/docs/architecture.md:358` — an unready legacy string is read by
  code point, fills no cache and applies no prefilter —
  `utf8_by_code_point`, `Stored::Unknown` in `src/utf8.rs`.
- `spec/docs/dev.md:40` — the counters build is never benchmarked except
  by `benchmarks/no_layout_speed.py` — read `measurement.require_plain_build`
  (it exits through `pick_physical_cpus`, so the script names its lock's
  cores itself) and ran the script on the counters build.
- `spec/docs/testing.md:48` — the `_layout_off` hook — read
  `src/utf8.rs:test_hook` and `tests/conftest.py:layout_off`.
- `spec/docs/index.md:196` — entry for ADR-0043 — `make docs-check`.
- `spec/docs/adr/0043-str-without-layout-reads-code-points.md` — decisions
  1 to 3 against the code: decision 1, `utf8_by_code_point` and its two
  call sites in `utf8_of_filtered`; decision 2, the figures are the output
  of `.venv/bin/python benchmarks/no_layout_speed.py` after
  `make build-test` (run three times, same to 0.1 ms); decision 3,
  `test_hook` in `src/utf8.rs` and `tests/test_no_layout.py`, including the
  bypass check above.
- `docs/ucs-slides.typ:210`, `:235`, `:239` — said a failed layout
  detection sends every `str` to `to_cow` at 0.45 GB/s; now
  `PyUnicode_ReadChar`, 0.6 to 1.0 GB/s on uniform 1M-character strings
  (`benchmarks/no_layout_speed.py`), with a note that the row is not the
  Telegram corpus. The compiled `docs/ucs-slides.pdf` is not rebuilt:
  `typst` is not installed here.
- ADR-0012, 0028, 0032 and 0034 `Status:` lines — annotated with ADR-0043,
  checked by `tools/check_docs.py`.

### Spec/ADR amendments

- [acted] ADR-0043 revises ADR-0012 and ADR-0032 (CPython's encoder when
  detection fails). Their `Status:` lines carry the pointer, as do
  ADR-0028 (the `_layout_off` hook) and ADR-0034 (decision 9, whole text
  without a layout, became the window).

### Future-task notes

- [open] Rebuild `docs/ucs-slides.pdf` from the edited `docs/ucs-slides.typ`
  (`make docs-pdf`). `typst` is not installed here, so the committed PDF
  still shows the old `to_cow` row and the old figures.
- [open] The layout-off tests were not run on a free-threaded interpreter
  (no pytest installed there); the `_layout_off` hook is thread-safe by
  construction (an atomic flag) but unproven on that build.
