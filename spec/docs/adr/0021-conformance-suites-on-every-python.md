# Conformance suites run on every supported Python

Date: 2026-12-01
Status: accepted

## Context

CI ran the conformance suites on Python 3.13 only, and the CPython
harness not at all. They failed on other interpreters for reasons that
are not rurex defects:

- `tests/rustregex/corpus.py` imported `tomllib` (3.11+).
- The vendored CPython `test_re.py` is 3.13's own file. A few tests probe
  stdlib behavior that older or newer interpreters lack (`array('w')`,
  `_sre.template`, the deprecated `sre_*` modules, a `_sre.compile` error
  type).
- The parity layers use the live stdlib `re` as oracle, and its answers
  differ by version: 3.10 has no possessive quantifiers or atomic groups
  and accepts mid-pattern global flags; 3.14 added `\z` and matches `\B`
  on the empty haystack. The ledgers were triaged on 3.13.

rurex's contract is 3.13 `re` semantics on every interpreter
(`spec/docs/api.md`), so the harness has to adapt, not the library.

## Decision

1. The EXPECTED ledgers stay the Python 3.13 baseline; the generators
   refuse to run elsewhere.
2. Each oracle-based suite adds a small drift table
   (`tests/rustregex/expected.py`, `tests/divergences/red_expected.py`)
   applied by `tests/oracle_drift.py`: on a version range, a row is
   removed or replaced. Entries are exact in both directions, so a drift
   entry that stops being true fails the suite like any stale row.
3. Vendored-test failures caused only by the interpreter's stdlib are
   skipped by version range in `tests/cpython/conftest.py`
   (`INTERPRETER_VERSIONS`), each with a reason. Coverage lost to such a
   skip is replaced by a regular test where it matters
   (`tests/test_buffers.py::test_empty_array_haystack`). A missing
   `re._constants` on 3.10 is supplied by a shim instead of a skip.
4. `tomllib` falls back to `tomli` on 3.10; `tomli` is a test dependency
   with marker `python_version < "3.11"`.
5. CI runs the CPython harness and the corpus suites on every matrix
   cell, in two pytest processes as `make test-conformance` does.

## Alternatives rejected

- **Keep CI on 3.13 only.** Leaves the other cells unchecked against the
  documented contract.
- **One ledger file per Python version.** About 90 KB of mostly identical
  rows per version, regenerated and reviewed separately.
- **Compare against recorded 3.13 answers instead of the live `re`.**
  Loses the live oracle that ADR-0010 and ADR-0011 chose, and a recorded
  file can rot silently.
- **Tolerate either outcome on drifted cases.** Simpler, but hides a
  real regression on those cases.
