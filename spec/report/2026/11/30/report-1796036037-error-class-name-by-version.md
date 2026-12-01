## Report on task: Ad-hoc — pattern-error class name follows the running Python

### Done

- `rurex.error` and `rurex.PatternError` stay one class, but its
  `__name__`/`__qualname__` is now `error` on Python < 3.13 and
  `PatternError` on 3.13+, matching stdlib `re`. The rename happens once
  at module init (`error::pattern_error_type`).
- `tests/test_module.py` asserts the name equals `re.error.__name__` on
  every version; `spec/docs/api.md` describes the rule.
- The `needless_bool` clippy fix in `src/utf8.rs` that the PR's CI
  needed: the end of the PEP 393 layout probe (`validate`) was an
  `if ... { return false; }` followed by `true`; it now returns the
  comparison with `eq`.

### Spec/ADR amendments

- [acted] api.md "Errors" now states the version-dependent name.
- [acted] ADR-0024 records the version-dependent name as a decision.

### Tooling/process

- [acted] The conformance suites (`tests/cpython`, `tests/rustregex`,
  `tests/divergences`) fail on Python 3.10 (missing `tomllib`, CPython
  3.13 tests vs older stdlib); CI runs them on 3.13 only. Not a regression.
  Note: the suites pass on 3.10-3.15 and run on every CI cell (ADR-0021).
