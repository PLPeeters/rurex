## Report on task: `\s` and `\S` match U+001C-U+001F like `re`

### Task (archived from .scratch/issues/12-whitespace-information-separators.md)

**What to build:** In a Unicode `str` pattern, `re` gives `\s` the same meaning as `str.isspace()`. That set contains the information separators U+001C–U+001F. The engine's `\s` is the Unicode `White_Space` property, which does not contain them. Thus `re.compile(r"\s").fullmatch("\x1c")` matches, but rurex returns `None`. `\S`, `[\s]` and `[^\s]` disagree with `re` in the same way. These 4 code points are the only difference. `bytes` patterns and the `ASCII` flag already agree with `re`. Make rurex agree with `re` for all of these forms. rurex validates patterns today but does not rewrite them, so this ticket adds the first pattern-rewrite step.

**Blocked by:** None.

**Status:** done

- [x] AC1: For each code point from U+001C to U+001F, `\s` and `[\s]` match, and `\S` and `[^\s]` do not match, in a Unicode `str` pattern. This is the same as `re`.
- [x] AC2: These forms agree with `re`: `\s` and `\S` inside a larger class (for example `[a\s]` and `[^a\s]`), with `IGNORECASE`, and inside a scoped flag group.
- [x] AC3: For all code points, `\s`, `\S`, `[\s]` and `[^\s]` in a `str` pattern agree with `re`.
- [x] AC4: `bytes` patterns and `str` patterns with `ASCII` do not change: U+001C–U+001F and the bytes 0x1C–0x1F do not match `\s`, the same as `re`.
- [x] AC5: A literal escaped backslash before `s` (`\\s`) does not change, and an error in a pattern still gives the same message and position as before.

### Done

- `src/flags.rs`: `information_separators(text, unicode, verbose)` rewrites
  `\s` to `[\s\x1C-\x1F]` and `\S` to `[^\s\x1C-\x1F]` in a `str` pattern,
  where Unicode matching is on. It tracks the setting through scoped flag
  groups (`(?u:`, `(?-u:`, `(?x:`, `(?flags)`) with a stack, skips escapes,
  class bodies and verbose comments, and leaves a class escape that is a
  range endpoint (`[\s-a]`) unchanged. Under verbose mode it skips
  whitespace and `#` comments inside a class the way the engine's parser
  does (`bump_space`/`peek_space`), including before and after a range
  `-`, so `[\s -a]` and `[A - \s]` stay errors. Five Rust unit tests.
- `src/regex.rs`: `Regex::build` rewrites after all checks, builds the
  engine from the rewritten text, and validates the text from before the
  rewrite when the engine rejects the pattern, so error messages and
  positions are unchanged. `Regex.src` holds the rewritten text, so the
  prefilter, the empty-match test and the retry engine agree with the
  engine; `Pattern.pattern` is the original.
- `src/regexset.rs`: the same rewrite on the text handed to the engine,
  after per-pattern validation of the original.
- `tests/test_whitespace_separators.py` (229 tests, `re` as oracle).
- Docs: ADR-0034, `index.md`, `architecture.md`, `api.md`.

### Evidence per acceptance criterion

- AC1: `test_separator_is_whitespace` (4 code points x `\s`, `[\s]`, `\S`,
  `[^\s]`, `[\S]`, `[^\S]`); the 24 cases failed before the change.
- AC2: `test_forms_agree_with_re` (35 patterns x 3 flag sets: larger
  classes, leading `]` and `-`, trailing `-`, escaped backslashes, non-ASCII
  neighbours, verbose comments with `(` and `[`), IGNORECASE both as a flag
  and inline, and scoped groups in `test_scoped_flag_groups_agree`
  (`(?u:`, `(?a:`, nesting, with and without the `ASCII` flag).
- AC3: `test_every_code_point_agrees` scans one string of all 1,114,112
  code points (lone surrogates included) with the four patterns and compares
  match positions with `re`.
- AC4: `test_bytes_patterns_unchanged` (all 256 bytes) and
  `test_ascii_flag_keeps_separators_out_of_whitespace`.
- AC5: `test_error_message_and_position_unchanged` (22 patterns with an
  `\s` before the error, a class-range error, and non-ASCII text: message,
  `pos`, `lineno`, `colno`, `pattern` equal to `re`'s); passing before and
  after. Validating the rewritten text instead made 10 of them fail.
  `test_pattern_attribute_is_the_original` covers `Pattern.pattern`.
  `test_verbose_class_range_with_a_class_escape_stays_an_error` (8 verbose
  patterns, including `#` comments and newlines around the `-`) checks the
  message and position against the unrewritten twin (`\w` for `\s`) and
  that `compile`, `compile_set` and inline `(?x)` all raise; it failed before
  the review fix because they compiled. `test_verbose_classes_still_get_the_separators`
  covers the valid verbose forms.
  `\\s`, `\\\s` and `[\\s]` are in the agreement list.
- Speed: `\s+`, `\S+` over 1 MB with `findall` take the same time as the
  hand-written class (6.8 ms against 6.7 ms) on a development laptop.

### Spec/ADR amendments

- [acted] New `spec/docs/adr/0034-information-separators-in-whitespace.md`,
  cataloged in `index.md`; `architecture.md` and `api.md` describe the
  rewrite.

### Future-task notes

- [acted] `\S` and `[^\s]` in an `ASCII` (or `(?a:`) `str` pattern fail to
  compile ("pattern can match invalid UTF-8") although `re` accepts them.
  That predates this task and is not covered here.
  Fixed by ticket 15 (ADR-0035, report-1795793290-ascii-negated-classes.md).
- [open] Under `re.ASCII`, `re` itself answers `(?u:\s)` differently for
  `fullmatch` (matches U+001C) and `finditer` (does not), so the tests
  compare only `fullmatch` there. If CPython fixes that, extend the test.
- [open] The scan treats `[` as starting a Python-style class, like the
  other passes. Engine-only syntax that nests classes in a pattern (for
  example POSIX classes `[[:alpha:]]`) is scanned as Python would read it.

### Tooling/process

- A bare `python3` heredoc triggers the uv hook, which reinstalls an old
  rurex over `make build`; use `.venv/bin/python` and rebuild before the
  final run (the same note as in the previous report).
