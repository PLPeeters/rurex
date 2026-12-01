## Report on task: Ad-hoc — conformance suites pass and run on every supported Python

### Done

- `tests/rustregex/corpus.py` imports `tomllib`, falling back to `tomli` on
  3.10. `tomli` (marker `python_version < "3.11"`) is installed by CI, `make
  venv`, README and dev.md. pyproject declares no test dependencies, so
  there was nothing to add there.
- CPython harness (`tests/cpython/conftest.py`): `INTERPRETER_VERSIONS`
  skips four tests by version range, each with a reason
  (`test_empty_array` below 3.13, `test_deprecated_modules` outside
  3.11-3.14, `test_sre_template_invalid_group_index` below 3.12,
  `test_dealloc` below 3.11). A `re._constants` shim supplies
  `MAXGROUPS` on 3.10, so `test_re_groupref_overflow` runs.
- `tests/test_buffers.py::test_empty_array_haystack` keeps the empty-array
  coverage that the `test_empty_array` skip drops (no `'w'` typecode).
- Live-`re` oracle suites: the 3.13-triaged ledgers stay as they are. A
  `DRIFT` table in `tests/rustregex/expected.py` and
  `tests/divergences/red_expected.py`, applied by `tests/oracle_drift.py`,
  adjusts rows for 3.10 and for 3.14+. Both `gen_expected.py` scripts now
  refuse to run off 3.13.
- CI: the conformance step runs on every matrix cell and now includes the
  CPython harness (separate pytest process, as in `make test-conformance`).
- ADR-0021, `testing.md`, `dev.md`, `index.md` updated.

### Spec/ADR amendments

- [acted] ADR-0021 records the version-handling decision.

### Future-task notes

- [open] Python 3.15t was not run locally: the installed 3.15.0a5
  free-threaded interpreter cannot install pytest (`builtins.frozendict`
  missing). 3.15 and 3.14t pass. CI covers 3.15t.

### Tooling/process

- [acted] The `[open]` item in
  `report-1796036037-error-class-name-by-version.md` ("The conformance
  suites fail on Python 3.10 ... CI runs them on 3.13 only") is resolved by
  this work and is marked `[acted]` there.
- Also marked `[acted]`: the CPython-harness-not-in-CI item in
  `report-1792315997-conformance-re-guard.md` and the 3.15 harness item in
  `report-1795708249-sub-literal-fast-path.md`.
