## Report on task: read `{` like `re` when it starts no counted quantifier

### Done

- `re` reads a counted quantifier only as `{n}`, `{n,}`, `{,n}`, `{n,m}`
  or `{,}`, with no space inside, even under `VERBOSE`. Any other `{` is
  text. The engine read `a{2, 3}` as repetition, and rejected `a{,3}`,
  `a{`, `{`, `a{}` and the other forms of lorien/rurex#39.
- `flags::spell_verbose_members` is now `flags::spell_as_re`. It also
  escapes a `{` that `flags::counted_end` does not read, and writes `{,n}`
  as `{0,n}`. It records both in `Shifts`, so `regex::validate_pattern`
  maps error positions back. `compile`, the module functions,
  `compile_set` and `Scanner` reach it through `flags::engine_text`. The
  stacked-quantifier scan already used `counted_end`.
- `flags::escape_end` (new) reads an engine escape with its braces. The
  rewrite and the stacked-quantifier scan both use it. The scan no longer
  reads `{41}` in a verbose `\x {41}` as a counted quantifier.
- `flags::classes`, the walk that `flags::bad_range` shares with the
  rewrite, is now `flags::constructs`. It yields classes and braces, and
  steps over each escape with `escape_end`.
- `escape_end` reads a word boundary name only up to the first character
  that no name holds. The first version read on to the next `}`, so a run
  of unclosed `\b{` cost quadratic time: 16000 of them compiled in 1677
  ms, and now in 13 ms (`\b\{` 16000 times takes 12 ms). Unclosed `\x{`
  and `\p{` runs were linear. No regression test: the work counters count
  search work only, and `tests/` takes no wall-clock assertion.
- Decision: the four word boundaries `\b{start}`, `\b{end}`,
  `\b{start-half}` and `\b{end-half}` keep the engine's reading. `re` reads
  them as `\b` and literal text. In any other `\b{`, the `{` follows the
  rule above, so `\b{x}` is literal text, as in `re`; before, the engine
  rejected it.
- Rebased onto 8ce2f2e, which has lorien/rurex#130. The two rewrites
  compose: `regex::validate_pattern` undoes the moves of `spell_as_re`,
  builds the message, and `scan_error` then undoes the moves of
  `inline_adjust` and counts bytes for a `bytes` pattern.
- Tests: new `tests/test_literal_braces.py`, with `re` as the oracle. Its
  errors elsewhere in the pattern are recorded from Python 3.13, and
  cover braces behind a flag group, leading verbose text and `(?a:`, for
  `str` and `bytes`. The generated tests compare errors with `re` on 3.13
  and later only. On the build of 8ce2f2e: `269 failed, 77 passed, 1
  skipped`. On the change: `346 passed, 1 skipped`. New Rust unit tests in
  `src/flags.rs`; `cargo test` gives `122 passed`.
- `tests/test_stacked_quantifiers.py`: the patterns with a `{` that `re`
  reads as text must now compile. Removed a stale comment.
- Removed two stale rows of `tests/divergences/EXPECTED.md`
  (`edge-perl-gcb-boundary`, `l3-flavor-perl-unicode-boundary`): the
  harness reported that both now agree with `re`. Removed the branch of
  `gen_expected.py` that made that bucket. The generator needs Python 3.13
  and did not run.
- One-off differential (not tracked): 8ce2f2e against this change, 3.9
  million random patterns of up to nine tokens, with flags `0`, `X`, `A`,
  `I` and `A|X`, about 35% as `bytes`. No pattern without a `{` changed,
  and no result that agreed with `re` on 8ce2f2e stopped agreeing.
- The suite passes: 20429 passed and 49 skipped with counters, 77 and
  3484 passed in the conformance suites, 15629 passed and 4849 skipped on
  the plain release build. The plain suite also passes on Python 3.10,
  3.11 and 3.13.

### Docs checked

- `spec/docs/api.md:505` — braces are read as `re` reads them, in `str`,
  `bytes`, `compile`, `compile_set` and `Scanner`; the differences
  that remain — read `flags::spell_as_re`, `flags::counted_end` and
  `flags::escape_end`; ran `tests/test_literal_braces.py`; compiled `^*`,
  `^{2}`, `\b{2}`, `$?` and `\A{,3}` with `re` and rurex;
  searched `"éé"` as `bytes` with `é{2}` in both.
- `spec/docs/api.md:474` — stacked quantifiers; removed the claim that
  `a{,3}` is rejected — `test_form_matches_like_re` and
  `tests/test_stacked_quantifiers.py`.
- `spec/docs/api.md:460` — the new function name — `rg
  spell_verbose_members src spec/docs` finds nothing.
- `spec/docs/architecture.md:67` — what the first rewrite spells, and what
  the validator parses — read `flags::engine_text`, `flags::spell_as_re`,
  `flags::check_repeats` and `regex::validate_pattern`.
- `spec/docs/testing.md:57` — the new test file, its generated tests,
  floors and skips — read `check_like_re` and ran the file.
- `README.md`, `spec/docs/overview.md`, `spec/docs/dev.md` — searched
  `brace`, `{,`, `quantifier`; no claim about braces.

### Spec amendments

- None.

### Future-task notes

- [open] Under `VERBOSE`, `re` reads a backslash and a line feed inside a
  comment as one escape, so the comment continues on the next line. The
  engine ends the comment at the line feed: `re.fullmatch("a#\\\nb", "a",
  re.X)` matches, and rurex does not. Braces play no part.
- [acted] `(?é` panics with `PanicException` where `re` raises an error
  (`src/error.rs`, `group_name_error`), without braces too. A stray `{`
  before it used to raise a `rurex.error` first, and now reaches the
  panic: `{(?é`. Note: both now raise the error `re` raises, and so does a
  panic of the same kind in `group_redefinition`.
- [open] A `bytes` pattern repeats a non-ASCII literal as a whole
  character, where `re` repeats its last byte (`b"\xc3\xa9{2}"` in the
  pattern text). `{,n}` compiles now and behaves the same way.

### Tooling/process

- `tests/divergences/gen_expected.py` needs Python 3.13. A machine whose
  only 3.13 is for another architecture cannot regenerate the ledger.
