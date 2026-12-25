## Report on task: raise `rurex.error` where a malformed pattern panicked

### Done

- Two places in `src/error.rs` panicked while they rewrote an engine error
  into `re`'s wording:
  - `group_name_error` cut the text after `(?` one byte past a character
    that can be several bytes (`(?é`).
  - `group_redefinition` skipped two bytes past a `\`, then sliced there,
    inside a character (`(?x:#\é` and a line feed before a duplicate
    name).
- A third one, `[z-a\`, read past the end of the pattern in
  `bad_character_range`. The range rewrite in
  `report-1798208400-bad-range-parity.md` removed it. A test here pins it,
  also with a stray `{` in front.
- For a `bytes` pattern, `unknown extension` quotes the escaped first byte
  of a non-ASCII character, as `re` does.
- Tests: `tests/test_error_parity.py`, with `re` as the oracle. The file
  gives `25 failed, 94 passed` on the previous commit and `119 passed` on
  the change. 3.10 `re` quotes a non-ASCII `bytes` character after `(?` as
  latin-1 text, so those cases pin the 3.13 wording.
- `tests/test_literal_braces.py` failed on 3.10, where `re` has no
  possessive quantifiers and stops at the `+`. It now skips those errors
  there.
- `make check` passes: `cargo test` 122 passed; 19299 passed and 49
  skipped with counters, 77 and 3484 passed in the conformance suites,
  14499 passed and 4849 skipped on the plain release build. The suite and
  the conformance suites also pass on 3.10 and 3.11.
- One-off sweep (not tracked): 2000000 short malformed patterns, `str` and
  `bytes`, through `compile` and, for every fourth, `compile_set`. On the
  previous commit: 4536 and 1348 panics. After: none.
- One-off differential (not tracked): the previous commit against the
  change, about 1600000 random patterns. No result that agreed with `re`
  stopped agreeing.

### Docs checked

- `spec/docs/api.md:383` — error positions come from `regex-syntax` and
  are rewritten to `re`'s wording for the cases the test suite asserts —
  read `regex::validate_pattern` and `error::cppythonize_ast`; ran
  `tests/test_error_parity.py`.
- `spec/docs/architecture.md:43` — the `regex-syntax` pass runs only when
  the engine rejects the pattern, and `src/error.rs` builds the
  `rurex.error` — read the two callers of `validate_pattern`, in
  `src/regex.rs` and `src/regexset.rs`.
- `spec/docs/testing.md:65` — added the 3.10 skip of the brace tests —
  read `check_like_re` and ran the file on 3.10, 3.11 and 3.15.

### Spec amendments

- None.

### Future-task notes

These differences from `re` remain. None panics.

- [open] `re` reports `bad escape (end of pattern)` for a `\` that ends
  the pattern right after `(?` and one character (`(?q\`). rurex reports
  `unknown extension`.
- [open] `unknown extension` differs for `(?'a`, `(?<é`, `(?Pé` and
  `(?Zq)`.
- [open] rurex rejects some classes that `re` accepts, with the engine's
  message: `[--z-a]`, `[\b-a]`, and `[é-à]` in a `bytes` pattern. With a
  `\` that ends the pattern after `[\b-a`, rurex gives that message too,
  where `re` reports `bad escape (end of pattern)`.
- [open] Where `re` rejects an escape in a class before a bad range, rurex
  gives the engine's message: `[\p{L}-a]`, `[\x{7a}-a]`, `[\z-a]`, and
  `[\u007a-a]` in a `bytes` pattern.
- [open] A `(?#...)` comment before a bad range gives `missing ),
  unterminated comment` (`(?#x)[z-a]`).
- [open] Under the `VERBOSE` flag, an error position after leading
  whitespace or a comment counts from the adjusted text (` [z-a]`: 1,
  `re` 2). `(?i)` and `(?x)` at the start shift it too.
- [open] rurex rejects `\é`, which `re` reads as `é`.
