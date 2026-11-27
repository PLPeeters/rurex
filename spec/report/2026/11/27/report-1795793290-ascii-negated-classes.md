## Report on task: Negated classes compile in an `ASCII` `str` pattern like `re`

### Task (archived from .scratch/issues/15-ascii-negated-classes.md)

**What to build:** In a `str` pattern with `ASCII`, or inside `(?a:…)`, every negated class (`\S`, `\W`, `\D`, `[^\s]`, `[^a]`, …) failed with `PatternError: pattern can match invalid UTF-8`, because `ASCII` maps to the engine's `(?-u)`. `re` accepts them: `ASCII` only limits `\w`, `\d`, `\s`, `\b` and case folding. `bytes` patterns do not change.

**Status:** done

- [x] AC1: `\S \W \D [^\s] [^\w] [^\d] [^a] [^a-z]` compile under `ASCII` and in `(?a:…)` and agree with `re` for all code points.
- [x] AC2: `\w \d \s \b \B` and `IGNORECASE` under `ASCII` still agree with `re`, including inside classes and scoped groups.
- [x] AC3: `bytes` patterns do not change.
- [x] AC4: Error messages and positions do not change; `Pattern.pattern` stays the user's text.
- [x] AC5: Fixed ledger entries removed, the skip removed, and the one case that stays unsupported (a class needing Unicode with an unescaped `[`, `&&`, `--`, `~~`, or verbose whitespace before `^`) is documented in `api.md` "Semantic differences from `re`".

### Done

- `src/flags.rs`: `information_separators` became `engine_text(text, cfg)`.
  It keeps the ticket-12 scan (flag stack, verbose mode, class parsing) and
  adds a `Mode {unicode, verbose, icase}`. Where Unicode matching is off it
  rewrites constructs the byte-oriented engine refuses into Unicode islands,
  `(?u-i:…)`: negated classes, classes with `\S \W \D` or a member above
  U+007F, the `\S \W \D` escapes, `.` (as `(?u:.)`) and `\xHH` ≥ 0x80
  outside a class (as `\u00HH`). Inside an island `\w \d \s` are written as
  ASCII sets, and under `IGNORECASE` the other case of each ASCII letter and
  range is added, so folding stays ASCII-only (no K-sign or long-s folding).
  `\b`/`\B` stay native. A class holding an escape the pass does not know,
  a class escape as a range endpoint, or an unterminated class is left
  as written, so what `re` rejects still fails.
- `src/flags.rs` `parse_class`/`item_len`: `\xHH`, `\uHHHH` and `\UHHHHHHHH`
  are one class item. Fixed a ticket-12 panic (verbose mode, a class item
  followed by a multi-byte character: `skip_verbose_space` was given an
  offset inside the character).
- `src/regex.rs`: call site uses `engine_text`; `validate_pattern` parses
  with `.utf8(false)` so the invalid-UTF-8 artifact of a rewritten-away
  construct is never reported. Positions still come from the original text.
- `src/regexset.rs`: builds the set from rewritten text first. On failure it
  finds the first pattern whose engine text does not compile alone and runs
  `validate_pattern` on its original text; if each compiles alone the error
  carries the engine's message. Upfront per-pattern validation is gone
  (it rejected `[^a]` under `(?-u)`).
- `tests/test_ascii_classes.py` (new, `re` is the oracle): every code point,
  flag and scoped, folding, scoped flag groups, boundaries, search/findall,
  group names and references, errors and positions, `RegexSet`, lone
  surrogate haystacks, `bytes` unchanged over all 256 bytes.
- `tests/test_whitespace_separators.py`: skip removed; the ASCII test covers
  `\S`, `[^\s]`, `[\S]`, `[^\S]`, `[a\S]`, `(?i)\S`, `(?a)\S`, `\S+`; new
  regression for the verbose-class panic.
- `tests/cpython/conftest.py` ledger: removed `test_ignore_case_range` and
  `test_ignore_case_set`. Kept four, with corrected reasons: `test_ascii_and_unicode_flag`
  and `test_re_escape_bytes` (a bytes pattern with a raw non-UTF-8 byte;
  pattern text must be UTF-8, by design), `test_scoped_flags` (error-message
  and position parity for malformed inline flags, a follow-up) and
  `test_special_escapes` (`\Z` is spelled `\z` by the engine, by design).
  The ASCII and negated-class lines of all four now pass.
- `tests/rustregex/EXPECTED.md`: three layer-B rows (`i429-2`, `-9`, `-12`).
  Their patterns use engine-only `(?-u:…)` groups with `.`; rurex used to
  reject them by accident (invalid UTF-8), and now compiles them like the
  other i429 rows (existing category, rurex superset).
- Docs: ADR-0038 (new), `index.md`, `architecture.md`, `api.md`.

- Review fixes (second pass):
  - `atom` reads any escaped ASCII character that is not a letter or a
    digit as that character (`[^\ ]`, `(?x)[^\ \#]`, `[\ \S]`, an escaped
    tab or line feed); the island hex-escapes it.
  - `parse_class` records `engine_differs` for a class holding `[`, `&&`,
    `--`, `~~`, or verbose whitespace before `^`. In a non-Unicode region
    the scan copies such a class as written up to the engine's own class
    end (`engine_class_end`, which nests `[` and knows `[:alpha:]`) and
    never emits an island in it, so `[[a].]` keeps its old meaning and
    `[[a]\S]` no longer yields broken engine text. Side effect: a class
    like `[^a&&b]` under `ASCII` that the previous pass compiled with
    `re`'s meaning (literal `&&`) now fails as before ADR-0038, since the
    engine would read the operator. Unicode regions are unchanged.
  - `validate_pattern` parses with the UTF-8 check off, then, for a `str`
    pattern, with it on, so an engine rejection of what stays as written
    gets the positioned error from the user's text that it had before the
    change; the message never shows rewritten text. `RegexSet` uses the
    same function.

### Evidence per acceptance criterion

- AC1/AC2: `test_ascii_flag_agrees_on_every_code_point`,
  `test_scoped_ascii_group_agrees_on_every_code_point` (scoped form against
  the equivalent global-flag pattern, because `re`'s `finditer` ignores a
  scoped `(?a:` for start positions), `test_ignorecase_*`, `test_unicode_groups_*`,
  `test_boundaries_in_scoped_groups`. All failed on the old build with the
  invalid-UTF-8 error and pass now. A throwaway differential fuzz of about
  32k ASCII-flag patterns against `re` showed 0 differences; a scoped-group
  fuzz showed only the existing Unicode-mode `İ` plus IGNORECASE differences.
- AC3: `test_bytes_patterns_unchanged`.
- AC4: `test_error_message_and_position` (against rurex without `ASCII`),
  `test_error_message_and_position_agree_with_re`, `test_set_error_names_the_failing_pattern`,
  `test_what_re_rejects_stays_rejected`, `test_pattern_attribute_and_flags_are_the_users`.
- AC5: ledger and skip as above; the remaining unsupported classes are the `api.md` entry.

### Spec/ADR amendments

- [acted] New `spec/docs/adr/0038-ascii-str-patterns-use-unicode-islands.md`,
  cataloged in `index.md`; `architecture.md` (rewrite paragraph) and
  `api.md` (ASCII semantics paragraph) updated. The `[open]` item in
  `report-1795790497-whitespace-information-separators.md` is marked `[acted]`.

### Future-task notes

- [open] `(?ia:` and `(?ai:` (scoped groups with `a` and another flag) are
  "unknown extension"; only a lone `(?a:` is handled. That predates this task.
- [open] The `inline_adjust` docstring says `(?a:` becomes `(?-u:` with the
  "same length". It is one byte longer, so positions after a scoped
  `(?a:` in an error are off by one. Pre-existing.
- [open] `\p{L}` in an `ASCII` `str` pattern still fails (the engine's
  Unicode property needs Unicode mode, and `re` has no such escape, so
  the rewrite leaves it alone). A user-written `(?-u:` is accepted and
  behaves as ASCII mode, an existing superset.
- [open] Octal escapes and `\x{…}` forms are not interpreted by the scan;
  a class containing one is left as written.

### Tooling/process

- A bare `python3` heredoc triggers the uv hook, which reinstalls an old
  rurex over `make build-release`; scripts must use `.venv/bin/python`
  (same note as in report-1795790497).
- The full `tests/` run takes about 100 s on a release build; a debug
  build did not finish in 2 minutes, so the test file uses a code-point
  slice for the scoped and multi-scan cases.
