## Report on task: Reject stacked quantifiers in compile_set like compile

### Done

- `src/regex.rs:scan_repeats` (new): the scan and its `multiple repeat`
  error, shared by `Regex::build` and `src/regexset.rs:build`.
- `src/regexset.rs:build`: `compile_set` runs the scan on each pattern, as
  written (a set does not run `inline_adjust`), with the `VERBOSE` flag
  and any leading inline `(?x)`. The first `multiple repeat` is held with
  its pattern's index: when the engine rejects the set, the explanation
  loop returns it on reaching that index, and an earlier pattern that the
  engine cannot compile alone gives its own error first; when the engine
  accepts the set, the held error is raised. So the error is the earliest
  invalid pattern in list order, scan or engine.
  `compile_set(["a**"])` used to compile and now raises `multiple repeat`
  with that pattern as `.pattern`. A self-closed flag group in a set
  (`(?i)**`) is `nothing to repeat`, as before and as `re`. The set reads
  group openers and braces as `compile` does, because it runs the same
  scan: `(?:**)` says `nothing to repeat`, `a*{,3}` says `multiple repeat`.
- `src/regexset.rs:build`, the `rejected` closure: when the engine rejects
  the set as a whole (its size limit) and no single pattern is at fault,
  the error was built with the whole `patterns` argument as `.pattern` (a
  list, a tuple or a spent `list_iterator`), as on `25cf0c9`. It now passes
  `None`: `pattern`, `pos`, `lineno` and `colno` are all `None` and the
  message is the engine's, as before. `re.error.pattern` is text or `None`,
  never a container. A pattern-level error still names its pattern.
- `tests/test_stacked_quantifiers.py`: 27 tests for the set (the file has
  114), compared with `re` where `re` has an answer. The possessive row of
  the leading-`(?x)` test is gated on Python 3.11 (`POSSESSIVE_IN_RE`).
- `tests/test_regexset.py`: 9 tests. `test_set_level_error_names_no_pattern`
  (a list, a tuple and an iterator of 20 patterns that compile alone and
  exceed the size limit together, `str` and `bytes`; the example runs in
  about 0.1 s) and `test_pattern_level_error_still_names_its_pattern`
  (3 containers).
- Docs: ADR-0040 amendment 2026-12-10 (with the divergences that hold for
  a set) and an alternative, `index.md`, `api.md` (the set note, which
  now also says a set-level error names no pattern, and the
  stacked-quantifier bullet).
- Report 1's open item "`compile_set` does not run the scan" is marked
  `[acted]`.
- No warning is emitted: `rurex.compile("a*+")` and
  `rurex.compile_set(["a*+"])` are silent (probe with
  `warnings.simplefilter("error")`).

### Docs checked

Each claim was re-read at this commit; line numbers are those of this
commit. Interpreter: free-threaded 3.14.2, `--features counters` build
(`RUREX_REQUIRE_COUNTERS=1`). "Base" is the parent commit, whose
`compile_set` is that of upstream `25cf0c9`; a `25cf0c9` release build was
probed with the same script as this commit (scripts in the session scratch
directory, not committed). Counts: `pytest tests/` 11124 passed, 29
skipped on 3.14t, 11094 / 58 on 3.10 and 11123 / 30 on 3.12;
`make test-conformance` 77 and 3484 passed; `cargo test --lib` 98
passed; `tests/test_stacked_quantifiers.py` 114 passed on 3.12 and 3.14t
and 104 passed with 10 skipped on 3.10; of its 27 `compile_set` tests, 15
fail on base and 12 are guards that pass there;
`tests/test_regexset.py` 19 passed, and 6 of its 9 new tests fail on base
(the set-level ones) while 3 are guards.

- `spec/docs/api.md:265-271` — a set's error `pattern` and `pos` refer to
  the first invalid pattern in list order; a set-level error such as the
  size limit names no pattern, so `pattern` and `pos` are `None`; a
  stacked quantifier in any pattern is `multiple repeat`, as in `compile` —
  `test_compile_set_reports_the_earliest_invalid_pattern` (5 cases: engine
  failure first, stacked quantifier first, an engine rejection `(?>b)`
  before a stacked one, two stacked patterns with a syntax error between,
  `bytes`); probe: `["a", "b**", "(c", "d**"]` gives `.pattern` `'b**'`,
  `["a", "(", "b**"]` gives `(`; `compile_set(["b", "a**"])` gave
  `.pattern` `'a**'` (`test_compile_set_multiple_repeat_error_names_the_stacked_pattern`).
  The sentence about `pos` stops at "first invalid pattern": a `bytes`
  pattern with a non-ASCII byte gets a character index (probe:
  `[b"\xc3\xa9**"]` says position 2, `re` 3), so the text does not say the
  position is in bytes. Not tested: a pattern the engine rejects for size
  alone before a stacked one; the code passes it over, as before.
- `spec/docs/api.md:268-270` — a set-level error names no single pattern,
  so `pattern` and `pos` are `None` — `src/regexset.rs:build` returns the
  `rejected` error with `py.None()` as the pattern, and
  `src/error.rs:make_error` sets `pattern` as given and builds `str(e)`
  from the message and the position only, so the text is unchanged. Probe
  with `pats = [("abcdefghij" * 5000) + str(i) for i in range(20)]`, each
  pattern compiling alone, passed as a list, a tuple and an iterator: on
  the parent commit (`25cf0c9` makes the same call, line 124 of
  `git show 25cf0c9:src/regexset.rs`) `str(e)` is `Compiled regex exceeds
  size limit of 10485760 bytes.` and `e.pattern` is the list, the tuple and
  the `list_iterator`, with `pos`, `lineno` and `colno` `None`; on this
  commit the same message, `e.pattern`, `e.pos`, `e.lineno` and `e.colno`
  all `None`, and `e.msg == str(e)`. `["a", "(", "b"]` still gives
  `.pattern` `'('` and `.pos` 0
  (`test_set_level_error_names_no_pattern`, `str` and `bytes`;
  `test_pattern_level_error_still_names_its_pattern`). Only the size limit
  was reproduced: the other path to the same error, a set the engine
  rejects although every pattern compiles alone, is not tested. ADR-0039
  says the error is "the engine's own" and does not name `pattern`, so no
  ADR changes (`rg` for `make_error` and the size-limit text in
  `spec/docs/` finds nothing else).
- `spec/docs/api.md:402-413` — stacked quantifiers are rejected as
  `multiple repeat` in `compile`, the module functions and each pattern of
  `compile_set` — `src/regex.rs:scan_repeats` is called from
  `Regex::build` (reached by `compile`, `Pattern`, `Scanner` and the
  module functions, `src/lib.rs:164` and `:234`) and from
  `src/regexset.rs:build`; probe on this commit: `compile_set(["a**"])`,
  `["b", "a**"]`, `["a*{1,2}"]`, `["a* *"]` with `VERBOSE` and
  `["(?x)a* *"]` raise `multiple repeat`; on base `["a**"]`,
  `["(?x)a* *"]` and `["(?i)a**"]` compiled
  (`test_compile_set_rejects_stacked_quantifiers_like_compile`, 6 cases,
  each comparing the message with `compile` of the last pattern). The
  `(ADR-0002)` citation is unchanged text, not re-read.
- `spec/docs/index.md:181-187` — ADR-0040 catalog entry now names
  `compile_set`, the earliest invalid pattern and the divergences that
  remain — as the ADR amendment below.
- `spec/docs/adr/0040-stacked-quantifier-scan.md:28-30` — `compile_set`
  runs the scan on each pattern, `Regex::build` once per compile — as the
  `api.md:402-413` line.
- `spec/docs/adr/0040-stacked-quantifier-scan.md:115-120` — `compile_set`
  runs the scan through `regex::scan_repeats`, shared with
  `Regex::build`; `compile_set(["a**"])` used to compile — `rg
  scan_repeats src` finds `Regex::build` and `regexset.rs:build`; probe on
  base: compiles; on this commit: `multiple repeat at position 2`.
- `spec/docs/adr/0040-stacked-quantifier-scan.md:122-128` — a set does not
  run `inline_adjust`, so the position is in the text as written —
  `rg inline_adjust src/regexset.rs` finds none; probe:
  `compile_set(["(?i)a**"])` says `multiple repeat at position 6`, `re`
  says 6, `compile("(?i)a**")` says 2
  (`test_compile_set_error_position_is_in_the_pattern_as_written`); a
  `bytes` pattern gets a character index, as in `compile` — probe above
  (`[b"\xc3\xa9**"]` says 2; `compile(b"(?i)\xc3\xa9**")` said 2 in the
  commit 1 probe). A leading inline `(?x)` reaches the scan:
  `compile_set(["(?x)a* *"])` raises `multiple repeat at position 7`, as
  `re` does (`test_compile_set_leading_inline_verbose_is_read_like_re`;
  the `(?x)a *+` row is compared with `re` only on 3.11 and later).
- `spec/docs/adr/0040-stacked-quantifier-scan.md:129-131` — `(?i)**` is
  `nothing to repeat at position 4` in a set, as in `re` — probe: the same
  on base and on this commit, so the test is a guard
  (`test_compile_set_repeat_after_a_self_closed_flag_group_is_nothing_to_repeat`,
  `(?i)`, `(?x)`, `(?u)`, compares the whole message with `re`). Group
  openers and braces are read as `compile` reads them — probe, `re` /
  `compile` / `compile_set` on this commit: `(?:**)`, `(?P<n>**)` and
  `(?i:**)` say nothing to repeat at 3, 6 and 4 in all three; `a*{,3}`,
  `a{,}*` and `a{2,3*{1}` say multiple repeat at 2, 4 and 6 in all three;
  `(?=**)` says `nothing to repeat` in `re` and the engine's look-around
  rejection at position 0 in both rurex entry points.
  `test_compile_set_reads_openers_and_braces_like_re` compares the whole
  message with `re` for 7 patterns; on base 4 of them fail (the braces) and
  3 are guards (the engine already says `nothing to repeat` for the
  openers).
- `spec/docs/adr/0040-stacked-quantifier-scan.md:132-135` — the divergences
  of the scan hold for a set, except the position — probe on this commit:
  `compile_set(["(?x)a* +"])` says `multiple repeat at position 7`, as
  `re` does, where `compile("(?x)a* +")` says 3;
  `compile_set(["?[a]{2,3}{2}"])` says `multiple repeat at position 9`
  where `re` says `nothing to repeat at position 0`, the same as
  `compile`. Not tested; the probes are the evidence.
- `spec/docs/adr/0040-stacked-quantifier-scan.md:136-148` — a rejected set
  reports the earliest invalid pattern, scan or engine; the held error;
  the price of one engine build — `src/regexset.rs:build` holds the first
  `multiple repeat` in `stacked` with its index; `rejected` returns it on
  reaching that index and runs `validate_pattern` first for an earlier
  pattern the engine cannot compile alone; an accepted build raises it.
  Probe on this commit against base: `["(", "a**"]` says `missing ),
  unterminated subpattern at position 0` on both; `["a**", "("]` says
  `multiple repeat at position 2` here and `missing )` on base (the engine
  accepted `a**` there). "Since ADR-0038 and ADR-0039" — the explanation
  loop of `rejected` is in `git show 25cf0c9:src/regexset.rs`. "The price
  is one engine build" — the held error is raised after the engine build
  in `build`; not measured.
- `spec/docs/adr/0040-stacked-quantifier-scan.md:163-165` — alternative:
  raising before the engine builds would explain `["(", "a**"]` with the
  second pattern — a design judgement; the held-error behaviour that avoids
  it is pinned by `["(", "a**"]` in
  `test_compile_set_reports_the_earliest_invalid_pattern`.

### Spec/ADR amendments

- ADR-0040 gained an amendment section for `compile_set`. The ADR was
  written one commit earlier in the same series, so its `Status:` line is
  unchanged: the decision is extended, not reversed.

### Future-task notes

- [open] `compile_set` reads its patterns as written (no `inline_adjust`),
  so `compile_set(["(?a)\\w"])` and `compile_set(["a(?i)b"])` still differ
  from `compile`: the first raises `unknown extension ?a` where `compile`
  accepts it, and the second compiles where `compile` raises `global flags
  not at the start of the expression`. The scan added here does not change
  that. The same holds for a global flag group after a bare `(` (commit 1):
  `compile` rejects it, the set does not run that check.
