# The pattern-error class is named like `re` on each Python version

Date: 2026-11-30
Status: accepted

## Context

Python 3.13 renamed `re.error` to `re.PatternError` and kept `error` as
the module attribute. Before 3.13, `re.error` is the class and its
`__name__` is `error`; there is no `re.PatternError`.

rurex named its class `PatternError` on every version
(report-1792160400-patternerror-name) and exposed `error` as an alias,
and `api.md` called that name canonical. On Python 3.10-3.12 the class
therefore read `rurex.PatternError` in tracebacks, `repr` and
`type(e).__name__`, where `re` reads `error`. The suite's name check
against stdlib had to be skipped there (`hasattr(re, "PatternError")`,
report-1792173953-ci-pre315-fix).

## Decision

1. **One class under both attributes.** `rurex.error is
   rurex.PatternError` on every version, as before.
2. **Its `__name__` and `__qualname__` follow the running interpreter's
   `re`:** `error` before 3.13, `PatternError` from 3.13. The rename is
   done once at module init (`error::pattern_error_type`), before any
   error can be raised, so no traceback sees the other name. The Rust
   type keeps the fixed name that `create_exception!` needs.
3. **`PatternError` is exposed on every version**, although stdlib `re`
   has it only from 3.13, so code written for 3.13 runs unchanged.
4. **The name must stay resolvable.** The class pickles by reference
   (`rurex.<qualname>`); `tests/test_module.py` checks the round trip.

This replaces `api.md`'s earlier statement that `PatternError` is the
canonical name everywhere.

## Alternatives rejected

- **`PatternError` on every version (the earlier behavior).** The name
  differs from `re` on 3.10-3.12 in every place it is shown, and the
  parity test could not compare names there.
- **Hide `PatternError` below 3.13, as stdlib does.** Code that catches
  `rurex.PatternError` would fail on 3.10-3.12 for no gain; the alias
  costs nothing.
