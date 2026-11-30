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
- `tests/test_possessive_warning.py` (new, 145 tests, 32 of them for
  `compile_set` and its scan) plus one row each in
  `tests/test_error_parity.py` and `tests/test_module.py`. The `re`
  comparisons in it are gated: `POSSESSIVE_IN_RE` skips the ones that need
  `re` to read `*+` as possessive on Python 3.10.
- `src/regexset.rs`: `compile_set` holds back the first `multiple repeat`
  with its pattern's index instead of raising it, so the earliest invalid
  pattern gives the error: the explanation loop returns the held error on
  reaching its index, and raises it after an accepted build (ADR-0040).
  `compile_set(["(", "a**"])` says `missing )` again.
- `src/flags.rs`: `check_repeats` no longer counts a self-closed flag group
  (`(?i)`, `(?x)`) as an atom, so `(?i)**`, `(?x)**` and `(?u)**` say
  `nothing to repeat`, as `re` does, in `compile_set` and (for `(?u)`) in
  `compile`.
- Docs: ADR-0040 (new), `index.md`, `api.md`, `README.md`.
- Rebase: the commit was rebased onto `main` after #27 merged (ADR-0038
  and ADR-0039), so its ADR moved from 0036 to 0040. The conflicts in
  `src/error.rs` and `src/lib.rs` kept both sides, and the `inline_adjust`
  comments combine the two versions. It was then rebased again onto #32 and
  #38; those merged without a textual conflict, and a probe with `bytes`
  and `str` subclasses as patterns (`compile`, `compile_set`) warned and
  raised as for the exact types.

### Docs checked

Each claim was re-read at this commit; line numbers are those of this
commit. Interpreter: free-threaded 3.14.2, `--features counters` build
(`RUREX_REQUIRE_COUNTERS=1`). "Base" is `25cf0c9` (upstream `main`),
built in the session scratch directory and probed with the same script as
the tip; the throwaway scripts there are not committed. Counts:
`pytest tests/` 11146 passed, 29 skipped on 3.14t, 11126 / 48 on 3.10,
11125 / 49 on 3.11 and 11145 / 30 on 3.12;
`tests/test_possessive_warning.py` 145 passed on each of the four;
`make test-conformance` 77 and 3484 passed; `cargo test --lib` 98 passed.

Not re-run on this base: the one-line `rustc` check of
`0x0Bu8.is_ascii_whitespace()`, the 108-pair `engine_text` comparison
(replaced by `tests/test_ascii_classes.py` and
`tests/test_whitespace_separators.py`, 1746 passed, 6 skipped, which cover
#27's code), and the hand check of every position in the pattern list at
ADR line 93-101 (`test_position_is_in_the_pattern_as_written` covers 16
patterns, as `str` and `bytes`). Claims that say "on base" were measured on
`25cf0c9` in this session.

- `README.md:42-46` — a possessive quantifier compiles as nested repetition
  and each one, in `compile` and in `compile_set`, emits
  `rurex.PossessiveQuantifierWarning`; `warnings.simplefilter("error", ...)`
  turns it into an error — `test_warning_as_error_propagates_and_does_not_poison_the_cache`
  (`rurex.search("a*+", "aa")` raises twice under the filter) and
  `test_compile_set_warning_as_error_raises_every_time`;
  `src/regex.rs:warn_possessive` emits the warning, called from
  `Regex::build` and `src/regexset.rs:build`.
- `spec/docs/api.md:21-22` — `rurex.PossessiveQuantifierWarning` is a
  `UserWarning` subclass — `test_warning_is_a_user_warning`; `src/lib.rs`
  registers it.
- `spec/docs/api.md:270` — a set's error `pattern` and `pos` refer to the
  first invalid pattern in list order — `test_compile_set_reports_the_earliest_invalid_pattern`
  (5 cases: engine failure first, stacked quantifier first, an engine
  rejection `(?>b)` before a stacked one, two stacked patterns with a
  syntax error between, `bytes`); `compile_set(["a", "b**"])` gave
  `.pattern` `'b**'`, `.pos` 2
  (`test_compile_set_multiple_repeat_error_names_the_stacked_pattern`). A
  pattern the engine rejects for size alone is passed over, as before; no
  test covers that case with a later stacked quantifier.
- `spec/docs/api.md:401-404` — stacked quantifiers are rejected as
  `multiple repeat` in `compile`, the module functions and each pattern of
  `compile_set` — `src/regex.rs:scan_repeats` is called from
  `Regex::build` (reached by `compile`, `Pattern`, `Scanner` and the module
  functions, `src/lib.rs:164` and `:234`) and from `src/regexset.rs:build`;
  `compile_set(["b", "a**"])`, `["a*{1,2}"]`, `[b"a**"]` and `["a* *"]` with
  `VERBOSE` raise the same message as `compile` of the last pattern
  (`test_compile_set_rejects_stacked_quantifiers_like_compile`); on base
  `compile_set(["a**"])` compiled and now raises `multiple repeat at
  position 2`.
- `spec/docs/api.md:405-412` — each modifier emits one warning naming the
  operator, its position and the nested repetition, for every pattern of
  `compile_set` too — on the tip `compile_set(["a*+", "é++b", "(?i)c?+",
  "x{2,3}+"])` gave 4 warnings at positions 1, 1, 5, 1 in their own
  patterns, and 0 on base; `test_compile_warns_once_naming_operator_position_and_nesting`,
  `test_each_modifier_warns`, `test_compile_set_warns_per_modifier_across_patterns`
  (`str` and `bytes`). `compile_set(["(?i)a*+"])` warns at position 5, the
  position in the text as written, the same message as `compile`
  (`test_compile_set_position_after_a_leading_flag_group_is_as_written`).
- `spec/docs/api.md:410-412` — the warning reports the caller's file and
  line, also for the module functions and `compile_set`; a pattern served
  from the module cache does not warn again —
  `test_warning_reports_the_caller_of_compile`,
  `test_warning_reports_the_caller_of_module_functions`,
  `test_compile_set_warning_names_the_caller_of_compile_set`,
  `test_cached_module_compile_does_not_warn_again` (cache-miss build,
  `src/lib.rs:164`). `rurex.compile` has no cache (`src/lib.rs:234`) and
  `compile_set` has none (`src/lib.rs:241`); the text claims neither. Not
  re-run this time: the `Pattern("a*+")` and `Scanner` caller probe.
- `spec/docs/api.md:414-417` — `-W error::rurex.PossessiveQuantifierWarning`
  works only when `rurex` is importable at start — the base interpreter
  ignores an unknown category (`Invalid -W option ignored`), checked in the
  earlier session and not re-run; with the site-packages directory on
  `PYTHONPATH` the option makes `rurex.compile('a*+')` raise
  (`test_dash_w_error_raises_from_the_command_line`, run on all four
  interpreters).
- `spec/docs/api.md:417-419` — under `VERBOSE`, `a* +` and `a* ?` raise
  `multiple repeat` as in `re`, and `a *+` warns — probe on 3.14: `re.X` and
  `rurex.X` both raise `multiple repeat at position 3` for `a* +` and
  `a* ?`, and `a *+` compiles in both with one rurex warning; on base
  `a* +` and `a* ?` compiled
  (`test_verbose_space_before_a_modifier_is_a_second_repeat`,
  `test_verbose_warns_and_skips_whitespace_and_comments_elsewhere`).
- `spec/docs/index.md:181-184` — ADR-0040 catalog entry: still compiles as
  nested repetition, one warning per modifier, `VERBOSE` reaches the repeat
  scan — `test_compile_result_is_nested_repetition`;
  `src/regex.rs:Regex::build` passes `(flags | extra) & VERBOSE` to
  `scan_repeats`. "Once per compile" holds as one warning per modifier per
  `compile` call; it does not say whether `compile_set` is included.
- `spec/docs/adr/0040-possessive-quantifier-warning.md:8-12` — `re` 3.11+
  reads `*+`, `++`, `?+`, `{m,n}+` as possessive, the engine as nested
  repetition — probe: `re.search("a*+a", "aa")` is `None`,
  `rurex.search("a*+a", "aa")` is `<Match span=(0, 2)>`.
- `spec/docs/adr/0040-possessive-quantifier-warning.md:12-14` — "Until now
  `api.md` documented the divergence" — `git show upstream/main:spec/docs/api.md`
  line 400 has the `a*+` bullet saying it compiles as nested repetition
  with unsupported possessive semantics.
- `spec/docs/adr/0040-possessive-quantifier-warning.md:14-15` — many
  possessive patterns give the same results (`a++` alone) — probe:
  `re.finditer` and `rurex.finditer` gave the same spans for `a++` and
  `a*+` over all 63 strings of length 0 to 5 over `{a, b}`; `a?+` differed
  on 31, so the claim holds for the example it names.
- `spec/docs/adr/0040-possessive-quantifier-warning.md:15-16` — atomic
  groups are already rejected with `PatternError` — `rurex.compile("(?>a)")`
  raised `PatternError: unknown extension ?> at position 1`.
- `spec/docs/adr/0040-possessive-quantifier-warning.md:20-26` — one
  warning per modifier, naming the operator, its position (character
  index for `str`, byte offset for `bytes`) and the nested form, for every
  possessive modifier — probe with `compile`: `é(?a:x)y{1,2}+` gives `str`
  8, `bytes` 9; `☃(?i:x)☃*+` gives `str` 8, `bytes` 12; each position is
  the index of the quantifier's first character in the pattern as written.
  For `compile_set` see the `:35-42` entry below.
- `spec/docs/adr/0040-possessive-quantifier-warning.md:28-34` —
  `check_repeats` returns the modifiers; escaped and class-internal `+`
  and the lazy `?` are never reported; `\x{41}`, `\u{2603}`, `\U{1F600}`
  are one atom; a counted quantifier ends at its first `}` —
  `src/flags.rs:check_repeats`; 0 warnings and no `multiple repeat` for the
  patterns of `test_no_warning_without_a_possessive_modifier`,
  `test_braced_escape_is_not_a_quantifier` and
  `test_counted_quantifier_ends_at_its_first_brace`.
- `spec/docs/adr/0040-possessive-quantifier-warning.md:35-42` —
  `compile_set` runs the same scan on each pattern through `scan_repeats`
  and `warn_possessive`; a rejected set warns for none; a set does not run
  `inline_adjust`, so positions are in the text as written —
  `src/regexset.rs:build` calls `scan_repeats` for every pattern before the
  engine builds and `warn_possessive` after it; `src/regexset.rs` has no
  `inline_adjust` call (`rg inline_adjust src/regexset.rs` finds none);
  `compile_set(["a*+", "b**"])` raised `multiple repeat` and
  `compile_set(["a*+", "("])` raised `missing )`, each with 0 warnings
  (`test_compile_set_error_does_not_warn_for_the_possessive_modifiers_before_it`,
  `test_compile_set_rejected_by_the_engine_warns_for_no_pattern`, 4 cases;
  the second fails when `warn_possessive` is moved to right after the scan
  loop). `compile_set(["(?a)\\w"])` is rejected by the engine as `unknown
  extension ?a` (probe), so the set takes no `(?a` forms. Position
  difference from `compile`, by design: `compile_set(["(?i)a**"])` says
  `multiple repeat at position 6` (as written, as `re` says),
  `compile("(?i)a**")` says 2 (the known defect, ADR line 93-101); the two
  agree where `inline_adjust` moves nothing. A leading inline `(?x)` reaches
  the set's scan: `compile_set(["(?x)a* *"])` raises `multiple repeat at
  position 7` as `re` does, and `(?x)a # *+ note\n b` raises no warning
  (`test_compile_set_leading_inline_verbose_is_read_like_re`; `(?x)a *+`
  warns once, but a set that ignored `(?x)` would warn too, so the first
  two cases carry that property).
- `spec/docs/adr/0040-possessive-quantifier-warning.md:43-55` — a rejected
  set reports the earliest invalid pattern, scan or engine —
  `src/regexset.rs:build` holds the first `multiple repeat` with its index
  in `stacked`; `rejected` returns it on reaching that index; an accepted
  build raises it. Probe on the tip against base: `["(", "a**"]` says
  `missing ), unterminated subpattern at position 0` on both; `["a**", "("]`
  says `multiple repeat at position 2` on the tip and `missing )` on base
  (the engine accepted `a**` there). "The price is one engine build" — the
  held error is raised after the engine build in `build`; not measured.
  `test_compile_set_reports_the_earliest_invalid_pattern`.
- `spec/docs/adr/0040-possessive-quantifier-warning.md:56-59` — warnings
  come after the pattern compiled, so a rejected pattern raises its own
  error; stacklevel 1 names the caller — `src/regex.rs:Regex::build` calls
  `warn_possessive` after the engine build and its `Err` return;
  `src/regex.rs:warn_possessive` calls `PyErr::warn(..., 1)`;
  `test_errors_do_not_change_and_do_not_warn` (`a*+(`, `a**+`, `(?>a)`).
- `spec/docs/adr/0040-possessive-quantifier-warning.md:60-61` — module
  functions emit from the cache-miss compile only — as `api.md:410-412`.
- `spec/docs/adr/0040-possessive-quantifier-warning.md:62-69` — under an
  error filter `compile` raises; a failed build is not cached, so each
  module call raises again; `-W` needs `rurex` importable at start —
  `test_warning_as_error_propagates_and_does_not_poison_the_cache`; `-W` as
  `api.md:414-417`. The pytest `filterwarnings` half is not verified: no
  test sets it (`tests/test_error_parity.py` uses a `filterwarnings` mark
  to ignore the warning, which is not the claim).
- `spec/docs/adr/0040-possessive-quantifier-warning.md:70-78` — the
  `VERBOSE` flag counts (it used to see only inline `(?x)`); scoped
  `(?x:`/`(?-x:` are followed; a modifier is read only right after its
  quantifier; `a* +`, `a* ?`, `a*  # note\n +` are `multiple repeat`; `a *+`
  and `a  # note\n *+` warn — on base `a* +` with `re.X` compiled and now
  raises; `src/flags.rs:open_group` is shared by `engine_text` and
  `check_repeats`; `test_scoped_verbose_decides_whether_a_space_is_ignored`.
- `spec/docs/adr/0040-possessive-quantifier-warning.md:79-92` — outcomes
  that differ from before, all now equal to `re` — the earlier session
  probed each on its base and on this commit; on this base I re-ran
  `a* +` and `a* ?` (`re.X`) and `compile_set(["a**"])` only. The other
  rows (`a* {2}`, `(?x:a* *)`, `(?x)a*\x0b*`, `(?x)(?-x:a* *)`, `\x{41}*`,
  `a{2}1*`, `a{2}}*`, `\x0b(?i)a`) are pinned by tests
  (`test_verbose_flag_rejects_stacked_quantifiers_like_re`,
  `test_vertical_tab_is_verbose_space`,
  `test_scoped_verbose_decides_whether_a_space_is_ignored`,
  `test_braced_escape_is_not_a_quantifier`,
  `test_counted_quantifier_ends_at_its_first_brace`) but not re-measured
  against base. The `\x{41}` claim that `re` rejects it was not re-run.
- `spec/docs/adr/0040-possessive-quantifier-warning.md:93-101` — warning
  position is in the pattern as written; the `multiple repeat` position of
  `compile` is still in the adjusted text (`(?i)a**` says 2 where the
  second `*` is at 6; a `bytes` pattern gets a character index) — probe:
  rurex `compile("(?i)a**")` gives `multiple repeat at position 2` (`re`:
  6), and `compile_set(["(?i)a**"])` gives 6;
  `src/flags.rs:inline_adjust`, `original_offset`;
  `test_position_is_in_the_pattern_as_written`. The `bytes` `(?i)é**`
  character-index claim was not re-run.
- `spec/docs/adr/0040-possessive-quantifier-warning.md:102-110` —
  `(?i:**)` keeps `multiple repeat at position 5` and `re` says `nothing to
  repeat at position 4` (`test_flag_group_opener_keeps_its_repeat_errors`);
  a self-closed flag group is no atom — probe: `(?i)**`, `(?x)**` and
  `(?u)**` say `nothing to repeat at position 4` in `compile_set`, equal to
  `re`; on base `compile_set` said the same, so the commit had regressed
  it, and `compile("(?u)**")` said `multiple repeat at position 5` on base
  and now says `nothing to repeat at position 4`. `compile("(?i)**")` says
  `nothing to repeat at position 0` on base and tip (the adjusted-text
  position defect); the test compares its message only
  (`test_repeat_after_a_self_closed_flag_group_is_nothing_to_repeat`;
  fails on the earlier `check_repeats`). `src/flags.rs:check_repeats`.
- `spec/docs/adr/0040-possessive-quantifier-warning.md:111-113` — `re`
  ignores `\x0b` under `VERBOSE`, `u8::is_ascii_whitespace` does not,
  `\x0b(?i)a` compiles under `VERBOSE` —
  `src/flags.rs:is_verbose_space`; `test_vertical_tab_is_verbose_space`; the
  `rustc` check of `0x0Bu8.is_ascii_whitespace()` was not re-run.
- `spec/docs/adr/0040-possessive-quantifier-warning.md:116-130` —
  alternatives — `a++` as lines 14-15; "grep your codebase for `*+`, `++`,
  `?+`" is in the pre-change README (`git show upstream/main:README.md`, line
  43); the "analysis is not complete", "plain `UserWarning`" and
  "raise before the engine builds" points are design judgements with no
  test, not verified.
- #27 `engine_text` behaviour unchanged by the `open_group` move —
  `tests/test_ascii_classes.py` and `tests/test_whitespace_separators.py`
  pass (1746 passed, 6 skipped); the earlier 108-pair comparison against
  the pre-#27 base was not repeated.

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
