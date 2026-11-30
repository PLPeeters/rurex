## Report on task: Warn on possessive quantifiers that rurex reads as nested repetition

### Done

- `src/flags.rs`: `multiple_repeat` became `check_repeats`. It still
  rejects stacked quantifiers and now returns the possessive modifiers
  (`*+`, `++`, `?+`, `{m,n}+`) it passes over, as `Possessive { at,
  operator }`. It honours the `VERBOSE` flag and scoped `(?x:` and `(?-x:`
  groups, treats `\x0b` as verbose space, reads a braced escape as one
  atom, and ends a counted quantifier at its first `}`.
- `src/flags.rs`: the group-opener logic of `engine_text` moved into
  `open_group`, which `check_repeats` shares. `inline_adjust` records every
  offset move in `Shifts`, and `original_offset` maps an offset back to the
  pattern as written. Only the warning uses the mapping; the `multiple
  repeat` position of `compile` is unchanged (the defect that
  `architecture.md` records).
- `src/regex.rs`: the scan and the warning moved into two shared functions.
  `scan_repeats` runs `check_repeats` and raises `multiple repeat`;
  `warn_possessive` emits one `rurex.PossessiveQuantifierWarning` per
  modifier with stacklevel 1. `Regex::build` calls both after the pattern
  compiled. `src/error.rs` and `src/lib.rs` define and register the class.
- `src/regexset.rs`: `compile_set` runs `scan_repeats` on each pattern and
  calls `warn_possessive` after the set compiled. `compile_set(["a**"])`
  used to compile and now raises `multiple repeat`. A set does not run
  `inline_adjust`, so the scan reads each pattern as written.
- `tests/test_possessive_warning.py` (new, 128 tests, 14 of them for
  `compile_set`) plus one row each in `tests/test_error_parity.py` and
  `tests/test_module.py`.
- Docs: ADR-0040 (new), `index.md`, `api.md`, `README.md`.
- Rebase: the commit was rebased onto `main` after #27 merged (ADR-0038
  and ADR-0039), so its ADR moved from 0036 to 0040. The conflicts in
  `src/error.rs` and `src/lib.rs` kept both sides, and the `inline_adjust`
  comments combine the two versions. Nothing else needed a fix.

### Docs checked

Each claim was re-read at this commit; line numbers are those of this
commit. Interpreter: free-threaded 3.14.2, `--features counters` build
(`RUREX_REQUIRE_COUNTERS=1`). "Base" is `c461805`, built in the session
scratch directory; the throwaway scripts there are not committed. Counts:
`pytest tests/` 11079 passed, 28 skipped; `tests/test_possessive_warning.py`
128 passed; `cargo test --lib` 98 passed.

- `README.md:41-45` — a possessive quantifier compiles as nested repetition
  and each one, in `compile` and in `compile_set`, emits
  `rurex.PossessiveQuantifierWarning`; `warnings.simplefilter("error", ...)`
  turns it into an error — ran `rurex.search("a*+", "a")` twice under that
  filter, which raised both times; `rurex.compile_set(["a", "b*+"])` under
  it raises too (`test_compile_set_warning_as_error_raises_and_builds_nothing`);
  `src/regex.rs:warn_possessive` emits the warning, called from
  `Regex::build` and `src/regexset.rs:build`.
- `spec/docs/api.md:21-22` — `rurex.PossessiveQuantifierWarning` is a
  `UserWarning` subclass — `issubclass(rurex.PossessiveQuantifierWarning,
  UserWarning)` is `True`; `src/lib.rs` registers it.
- `spec/docs/api.md:387-398` — stacked quantifiers are rejected as
  `multiple repeat` in `compile`, the module functions and each pattern of
  `compile_set` — `src/regex.rs:scan_repeats` is called from
  `Regex::build` (reached by `compile`, `Pattern`, `Scanner` and the module
  functions, `src/lib.rs:164` and `:234`) and from `src/regexset.rs:build`;
  `compile_set(["b", "a**"])`, `["a*{1,2}"]`, `[b"a**"]` and `["a* *"]` with
  `VERBOSE` raise the same message as `compile` of the last pattern
  (`test_compile_set_rejects_stacked_quantifiers_like_compile`); on base
  `compile_set(["a**"])`, `["a*{1,2}"]` and `[b"a**"]` compiled.
- `spec/docs/api.md:391-396` — each modifier emits one warning naming the
  operator, its position and the nested repetition, for every pattern of
  `compile_set` too — `rurex.compile("(?:a*+)(?:b++)")` gave 2 warnings;
  `rurex.compile_set(["a*+", "é++b", "(?i)c?+", "x{2,3}+"])` gave 4, at
  positions 1, 1, 5, 1 in their own patterns;
  `test_compile_warns_once_naming_operator_position_and_nesting`,
  `test_each_modifier_warns`, `test_compile_set_warns_per_modifier_across_patterns`
  (`str` and `bytes`).
- `spec/docs/api.md:396-398` — the warning reports the caller's file and
  line, also for the module functions and `compile_set`; a pattern served
  from the module cache does not warn again —
  `test_warning_reports_the_caller_of_compile`,
  `test_warning_reports_the_caller_of_module_functions`,
  `test_compile_set_warning_names_the_caller_of_compile_set`;
  `rurex.Pattern("a*+")` and `rurex.Scanner([("a*+", None)])` also report
  the calling file and line (probe in a script). Three
  `rurex.search("b*+c", "bc")` calls gave 1 warning (`src/lib.rs:164`, the
  cache-miss build; `test_cached_module_compile_does_not_warn_again`).
  `rurex.compile("c*+")` twice gave 2 warnings (`src/lib.rs:234`, no
  cache), and `compile_set` has no cache (`src/lib.rs:241`); the text
  claims neither.
- `spec/docs/api.md:399-402` — `-W error::rurex.PossessiveQuantifierWarning`
  works only when `rurex` is importable at start — ran
  `python -W error::rurex.PossessiveQuantifierWarning -c "print('ran')"`:
  `Invalid -W option ignored: invalid module name: 'rurex'`, then `ran`.
  With the site-packages directory on `PYTHONPATH` the option made
  `rurex.compile('a*+')` raise `rurex.PossessiveQuantifierWarning`
  (`test_dash_w_error_raises_from_the_command_line`).
- `spec/docs/api.md:403-405` — under `VERBOSE`, `a* +` and `a* ?` raise
  `multiple repeat` as in `re`, and `a *+` warns — compared with `re` on
  Python 3.14: both raise `multiple repeat at position 3` for `a* +` and
  `a* ?` with `re.X` and `rurex.X`; `a *+` compiles in both and rurex warns
  once (`test_verbose_space_before_a_modifier_is_a_second_repeat`,
  `test_verbose_warns_and_skips_whitespace_and_comments_elsewhere`).
- `spec/docs/index.md:176-179` — ADR-0040 catalog entry: still compiles as
  nested repetition, one warning per modifier, `VERBOSE` reaches the repeat
  scan — `test_compile_result_is_nested_repetition`;
  `src/regex.rs:Regex::build` passes `(flags | extra) & VERBOSE` to
  `scan_repeats`; on base `a* *` under `re.X` compiled and now raises
  `multiple repeat`. "Once per compile" holds as one warning per modifier
  per `compile` call; it does not say whether `compile_set` is included.
- `spec/docs/adr/0040-possessive-quantifier-warning.md:8-12` — `re` 3.11+
  reads `*+`, `++`, `?+`, `{m,n}+` as possessive, the engine as nested
  repetition — `re.search("a*+a", "aa")` is `None`,
  `rurex.search("a*+a", "aa")` is `<Match span=(0, 2)>`.
- `spec/docs/adr/0040-possessive-quantifier-warning.md:12-13` — "Until now
  `api.md` documented the divergence" — `git show c461805:spec/docs/api.md`
  has the `a*+` bullet saying it compiles as nested repetition with
  unsupported possessive semantics.
- `spec/docs/adr/0040-possessive-quantifier-warning.md:14-15` — many
  possessive patterns give the same results (`a++` alone) — `re.finditer`
  and `rurex.finditer` gave the same spans for `a++` and `a*+` over all 63
  strings of length 0 to 5 over `{a, b}`; `a?+` differed on 31, so the claim
  holds for the example it names.
- `spec/docs/adr/0040-possessive-quantifier-warning.md:15-16` — atomic
  groups are already rejected with `PatternError` — `rurex.compile("(?>a)")`
  raised `PatternError: unknown extension ?> at position 1`.
- `spec/docs/adr/0040-possessive-quantifier-warning.md:20-26` — one
  warning per modifier, naming the operator, its position (character
  index for `str`, byte offset for `bytes`) and the nested form, for every
  possessive modifier — checked with `compile` on 14 patterns as `str` and
  `bytes`, among them `é(?a:x)y{1,2}+` (`str` 8, `bytes` 9) and
  `☃(?i:x)☃*+` (`str` 8, `bytes` 12); each position is the index of the
  quantifier's first character in the pattern as written. For
  `compile_set` see the lines 35-42 entry below.
- `spec/docs/adr/0040-possessive-quantifier-warning.md:28-34` —
  `check_repeats` returns the modifiers; escaped and class-internal `+`
  and the lazy `?` are never reported; `\x{41}`, `\u{2603}`, `\U{1F600}`
  are one atom; a counted quantifier ends at its first `}` —
  `src/flags.rs:check_repeats`; 0 warnings for `a\*+`, `a\++`, `[*+]`,
  `a*?`, `a+?`, `a??`, `a{2}?`, `[+]+`, `\++`, `\x{41}*`, `\u{2603}*`,
  `\U{1F600}*`, `a{2}1*`, `a{2}}*`, and none gives `multiple repeat`
  (`test_braced_escape_is_not_a_quantifier`,
  `test_counted_quantifier_ends_at_its_first_brace`).
- `spec/docs/adr/0040-possessive-quantifier-warning.md:35-42` —
  `compile_set` runs the same scan on each pattern through `scan_repeats`
  and `warn_possessive`; a rejected set warns for none; a set does not run
  `inline_adjust`, so positions are in the text as written —
  `src/regexset.rs:build` calls `scan_repeats` for every pattern before the
  engine builds and `warn_possessive` after it; `src/regexset.rs` has no
  `inline_adjust` call (`rg inline_adjust src/regexset.rs` finds none);
  `compile_set(["a*+", "b**"])` raised `multiple repeat` with 0 warnings
  (`test_compile_set_error_does_not_warn_for_the_possessive_modifiers_before_it`);
  `compile_set(["(?a)\\w"])` is rejected by the engine as `unknown
  extension ?a`, so the set takes no `(?a` forms. Position difference
  from `compile`, by design: `compile_set(["(?i)a**"])` says `multiple
  repeat at position 6` (as written, as `re` says), `compile("(?i)a**")`
  says 2 (the known defect, line 81 below); the two agree where
  `inline_adjust` moves nothing.
- `spec/docs/adr/0040-possessive-quantifier-warning.md:43-47` — warnings
  come after the pattern compiled, so a rejected pattern raises its own
  error; stacklevel 1 names the caller — `src/regex.rs:Regex::build` calls
  `warn_possessive` after the engine build and its `Err` return;
  `src/regex.rs:warn_possessive` calls `PyErr::warn(..., 1)`; `a*+(`, `*+`
  and `(?>a)*+` raised their errors with 0 warnings.
- `spec/docs/adr/0040-possessive-quantifier-warning.md:48-49` — module
  functions emit from the cache-miss compile only — as `api.md:396-398`.
- `spec/docs/adr/0040-possessive-quantifier-warning.md:50-57` — under an
  error filter `compile` raises; a failed build is not cached, so each
  module call raises again; `-W` needs `rurex` importable at start —
  two `rurex.search("a*+", "a")` calls under `simplefilter("error", ...)`
  both raised; `-W` as `api.md:399-402`;
  `test_warning_as_error_propagates_and_does_not_poison_the_cache`. The
  pytest `filterwarnings` half is not verified: no test sets it.
- `spec/docs/adr/0040-possessive-quantifier-warning.md:58-66` — the
  `VERBOSE` flag counts (it used to see only inline `(?x)`); scoped
  `(?x:`/`(?-x:` are followed; a modifier is read only right after its
  quantifier; `a* +`, `a* ?`, `a*  # note\n +` are `multiple repeat`; `a *+`
  and `a  # note\n *+` warn — on base `a* +` with `re.X` compiled; now it
  raises, and `re` and rurex agree on all five patterns;
  `src/flags.rs:open_group` is shared by `engine_text` and `check_repeats`.
- `spec/docs/adr/0040-possessive-quantifier-warning.md:67-80` — outcomes
  that differ from before, all now equal to `re` — probe on base and on
  this commit: used to compile, now `multiple repeat`: `a* +`, `a* ?`,
  `a*  # note\n +` (flag), `(?x)a* +`, `(?x:a* +)`, `a* *` and `a* {2}`
  (flag), `(?x:a* *)`, `(?x)a*\x0b*`, and `compile_set(["a**"])` (line
  77-78; also `["a*{1,2}"]` and `[b"a**"]`). `(?x)(?-x:a* *)` used to raise
  `multiple repeat at position 8` and now compiles, as in `re`. `\x{41}*`,
  `a{2}1*`, `a{2}}*` used to raise `multiple repeat` and now compile; `re`
  accepts the last two and rejects `\x{41}` with `incomplete escape \x`,
  matching "apart from the braced escapes". `\x0b(?i)a` with `re.X` used to
  raise `global flags not at the start of the expression` and now compiles,
  as in `re`.
- `spec/docs/adr/0040-possessive-quantifier-warning.md:81-89` — warning
  position is in the pattern as written; the `multiple repeat` position of
  `compile` is still in the adjusted text (`(?i)a**` says 2 where the
  second `*` is at 6; a `bytes` pattern gets a character index) — ran:
  rurex `(?i)a**` gives `multiple repeat at position 2` (`re`: 6); the
  `bytes` pattern `(?i)é**` gives 2. Warning positions with a leading
  `(?i)`, `(?i)(?s)`, `(?a)`, `(?a:` groups before and after a leading
  `(?i)`, and `(?a:` inside `(?:...)` were each checked by hand against the
  pattern text (for example `(?i)(?a:x)(?a:y)a*+` gives 17);
  `src/flags.rs:inline_adjust`, `original_offset`;
  `test_position_is_in_the_pattern_as_written`.
- `spec/docs/adr/0040-possessive-quantifier-warning.md:90-92` — `(?i:**)`
  keeps `multiple repeat at position 5`; `re` says `nothing to repeat at
  position 4` — ran both; `test_flag_group_opener_keeps_its_repeat_errors`.
- `spec/docs/adr/0040-possessive-quantifier-warning.md:93-95` — `re`
  ignores `\x0b` under `VERBOSE`, `u8::is_ascii_whitespace` does not,
  `\x0b(?i)a` compiles under `VERBOSE` — `re` rejects `(?x)a*\x0b*` with
  `multiple repeat`; a one-line `rustc` program printed `false` for
  `0x0Bu8.is_ascii_whitespace()`; `src/flags.rs:is_verbose_space`;
  `test_vertical_tab_is_verbose_space`.
- `spec/docs/adr/0040-possessive-quantifier-warning.md:97-108` —
  alternatives — `a++` as lines 14-15; `git show c461805:README.md` has
  "grep your codebase for `*+`, `++`, `?+`"; the "analysis is not
  complete" and "plain `UserWarning`" points are design judgements with no
  test, not verified.
- #27 `engine_text` behaviour unchanged by the `open_group` move — 108
  (pattern, flags) pairs over 4 haystacks gave identical spans on base and
  on this commit (run again after the `compile_set` change);
  `tests/test_ascii_classes.py` (1479 passed, 6 skipped) and
  `tests/test_whitespace_separators.py` pass.

### Doc claims to resolve

- [acted] `compile_set` did not warn or reject stacked quantifiers while
  the README, `api.md` and ADR-0040 said "each" and "every": `compile_set`
  now runs the same scan, and the three documents say so.
- [acted] ADR-0040 and `api.md` cited ADR-0002 for the possessive
  divergence, which ADR-0002 does not mention: the citation is dropped and
  the ADR says `api.md` documented it.

### Spec/ADR amendments

- [open] The `multiple repeat` position of `compile` still reports the
  adjusted text (the defect that `architecture.md` records), so it
  differs from `compile_set` after a
  leading `(?i)` or `(?x)`. `Shifts` and `original_offset` hold the
  mapping; applying it to that error is the follow-up.

### Future-task notes

- [open] `engine_text` and `check_repeats` share `open_group`, so a change
  to the flag letters it reads moves both.
- [open] `compile_set` reads its patterns as written (no `inline_adjust`),
  so `compile_set(["(?a)\\w"])` and `compile_set(["a(?i)b"])` still differ
  from `compile`; the scan added here does not change that.
