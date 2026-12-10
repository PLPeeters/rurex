## Report on task: Reject stacked quantifiers like re in compile

### Done

- `src/flags.rs:multiple_repeat`, the stacked-quantifier scan of
  `Regex::build`, follows `re` more closely:
  - it honours the `VERBOSE` flag (`src/regex.rs` passes
    `(flags | extra) & VERBOSE`) and scoped `(?x:...)`/`(?-x:...)` groups,
    and treats `\x0b` as verbose space (`is_verbose_space`, also used by
    `inline_adjust`);
  - whitespace or a comment between a quantifier and `+`, `?`, `*` or
    `{n}` raises `multiple repeat`: the scan remembers where the quantifier
    ended and reads a modifier only right after it;
  - a braced escape (`\x{41}*`) is one atom, and a counted quantifier ends
    at its first `}` (`a{2}1*`), so neither gives a false `multiple repeat`;
  - a self-closed flag group (`(?u)`) is no atom, so `(?u)**` says
    `nothing to repeat`, as `re` does.
- `src/flags.rs:open_group`: the group-opener logic of `engine_text` moved
  out so the scan shares it.
- `tests/test_stacked_quantifiers.py` (new, 36 tests), compared with `re`
  where `re` has an answer on every supported Python (3.10 and later).
- Docs: ADR-0040 (new), `index.md`, `api.md`.
- No warning is emitted and nothing new is exposed: the scan still returns
  `Option<usize>` and `rurex.compile("a*+")` is silent.

### Docs checked

Each claim was re-read at this commit; line numbers are those of this
commit. Interpreter: free-threaded 3.14.2, `--features counters` build
(`RUREX_REQUIRE_COUNTERS=1`). "Base" is `25cf0c9` (upstream `main`), the
release extension of that commit probed with the same script as this
commit (`probe1.py` in the session scratch directory, not committed). Counts:
`pytest tests/` 11037 passed, 29 skipped; `make test-conformance` 77 and
3484 passed; `cargo test --lib` 98 passed;
`tests/test_stacked_quantifiers.py` 36 passed on 3.10, 3.12 and 3.14t, and
19 of its 36 fail on base.

- `spec/docs/api.md:399-407` — stacked quantifiers are rejected as
  `multiple repeat` in `compile` and the module functions, and
  `compile_set` does not check for them — `src/regex.rs:Regex::build`
  calls `flags::multiple_repeat`; it is reached from `rurex.compile`
  (`src/lib.rs:234`), the module-function cache miss (`src/lib.rs:164`),
  `Pattern` (`src/regex.rs:1967`) and `Scanner` (`src/regex.rs:3394`);
  `src/regexset.rs` does not call it (`rg multiple_repeat src` finds two
  uses, `Regex::build` and the definition). Probe: `Pattern("a**")`,
  `Scanner([("a**", None)])`, `search("a* +", "x", X)` and
  `compile("a* ?", X)` raise `multiple repeat`, `compile_set(["a**"])`
  compiles.
- `spec/docs/api.md:402-405` — the scan reads `VERBOSE` and scoped `(?x:`
  groups, a modifier must directly follow its quantifier, `a* +` and
  `a* ?` under `VERBOSE` raise `multiple repeat` — probe: `re` and rurex
  both raise `multiple repeat at position 3` for each, and on base both
  compiled in rurex;
  `test_verbose_space_before_a_modifier_is_a_second_repeat` compares the
  message with `re` for 8 patterns.
- `spec/docs/api.md:405-407` — `a*+` compiles as nested repetition and
  possessive semantics are unsupported: `rurex.compile("a*+")` compiles
  with no warning on this commit. The `(ADR-0002)` citation is the base
  text and was not re-read; ADR-0002 is not touched here.
- `spec/docs/index.md:181-185` — ADR-0040 catalog entry: the scan reads the
  `VERBOSE` flag, scoped groups, braced escapes, counted quantifiers and
  self-closed flag groups like `re`; a modifier after verbose space is a
  second repeat — as the ADR entries below.
- `spec/docs/adr/0040-stacked-quantifier-scan.md:8-20` — what the old scan
  got wrong — each row probed on base against `re`: `(?x:a* *)`,
  `a* +` (VERBOSE) and `(?x)a*\x0b*` compiled where `re` raises
  `multiple repeat`; `\x{41}*`, `a{2}1*` and `a{2}}*` raised
  `multiple repeat`; `(?x)(?-x:a* *)` raised and `re` compiles; `(?u)**`
  said `multiple repeat at position 5` and `re` says `nothing to repeat`.
  The "digits and `}` after a counted quantifier" cause is the base loop
  `b[i].is_ascii_digit() || matches!(b[i], b',' | b'}')`
  (`git show 25cf0c9:src/flags.rs`, `multiple_repeat`).
- `spec/docs/adr/0040-stacked-quantifier-scan.md:24-27` — the scan runs
  once per compile in `Regex::build`; `compile_set` does not run it —
  entry points as the `api.md:399-407` line; `compile_set(["a**"])`
  compiles.
- `spec/docs/adr/0040-stacked-quantifier-scan.md:29-33` — the `VERBOSE`
  flag counts, scoped groups are followed through `open_group` —
  `src/regex.rs:Regex::build` (`(flags | extra) & flags::VERBOSE`);
  `src/flags.rs:open_group` is called by `engine_text` and
  `multiple_repeat`; `test_verbose_flag_rejects_stacked_quantifiers_like_re`,
  `test_scoped_verbose_decides_whether_a_space_is_ignored`.
- `spec/docs/adr/0040-stacked-quantifier-scan.md:34-41` — whitespace and
  comments are skipped, a modifier is read only right after its
  quantifier; `\x0b` is verbose space and `\x0b(?i)a` compiles under
  `VERBOSE` — `src/flags.rs:is_verbose_space` is used by `inline_adjust`
  and `multiple_repeat`; `test_vertical_tab_is_verbose_space`; probe on
  base: `\x0b(?i)a` with `VERBOSE` raised `global flags not at the start of
  the expression at position 1`, now compiles; `re` compiles it. That
  `re` ignores `\x0b` and `u8::is_ascii_whitespace` does not: `re` is
  probed through `(?x)a*\x0b*` (raises `multiple repeat`); the `rustc`
  check of `0x0Bu8.is_ascii_whitespace()` was not run, and the Rust
  documentation lists the ASCII whitespace as space, tab, newline, form
  feed and carriage return.
- `spec/docs/adr/0040-stacked-quantifier-scan.md:45-47` — a braced escape
  is one atom and a counted quantifier ends at its first `}` —
  `src/flags.rs:multiple_repeat`; `test_braced_escape_is_not_a_quantifier`
  (5 patterns) and `test_counted_quantifier_ends_at_its_first_brace` (5
  patterns, each also compiled by `re`).
- `spec/docs/adr/0040-stacked-quantifier-scan.md:48-53` — `(?i:**)` keeps
  `multiple repeat at position 5` where `re` says `nothing to repeat at
  position 4`; `(?i)`/`(?x)`/`(?u)` are no atom; `compile` strips a leading
  `(?i)` but not `(?u)` — probe, same on base and here for `(?i:**)`;
  `(?u)**` says `nothing to repeat at position 4` here, `multiple repeat at
  position 5` on base; `(?i)**` and `(?x)**` say `nothing to repeat at
  position 0` on both (the leading group is stripped before the scan).
  `test_flag_group_opener_keeps_its_repeat_errors`,
  `test_repeat_after_a_self_closed_flag_group_is_nothing_to_repeat`.
- `spec/docs/adr/0040-stacked-quantifier-scan.md:55-68` — outcomes that
  differ from before, equal to `re` — every row probed on base and here
  with the `probe1.py` script; `a* {2}` (VERBOSE) compiled on base and
  raises here, as `re`; `\x{41}*` is rejected by `re` (`incomplete escape
  \x`) and compiles here, as the line says.
- `spec/docs/adr/0040-stacked-quantifier-scan.md:70-74` — the `multiple
  repeat` position is in the adjusted text — probe, base and here:
  `(?i)a**` says position 2 and `re` 6; a `bytes` pattern `(?i)é**` says 2
  and `re` 7 (a character index, where `re` counts bytes);
  `architecture.md` is the cited record of the defect — not re-read for
  this claim (the same text is on base).
- `spec/docs/adr/0040-stacked-quantifier-scan.md:78-88` — alternatives:
  ADR-0015 runs the positional parse only after the engine rejects a
  pattern (`spec/docs/adr/0015-single-parse-compile.md:32-39`); the
  other two are design judgements with no test, not verified.
- `spec/docs/architecture.md:33-36` — "stacked quantifiers are refused" in
  the compile path — still true for `Regex::build`; the paragraph is about
  that path and does not mention `compile_set`. Unchanged.

### Spec/ADR amendments

- [open] The `multiple repeat` position of `compile` still reports the
  adjusted text (the defect that `architecture.md` records), so it
  differs from `re` after a leading `(?i)` or `(?x)`.

### Future-task notes

- [open] `engine_text` and `multiple_repeat` share `open_group`, so a
  change to the flag letters it reads moves both.
- [acted] `compile_set` does not run the scan: `compile_set(["a**"])`
  compiles, unlike `compile`. `compile_set` runs it as of the next
  commit (ADR-0040 amendment 2026-12-10).
