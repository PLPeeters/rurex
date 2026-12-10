# The stacked-quantifier scan reads a pattern the way re does

Date: 2026-11-30
Status: accepted

## Context

`re` rejects a quantifier after a quantifier (`a**`, `a*{1,2}`) as
`multiple repeat`. The engine reads the same text as nested repetition,
so `Regex::build` scans the pattern for it before the engine builds
(`multiple_repeat` in `src/flags.rs`, ADR-0015). The scan was a rough
reader and gave answers that differ from `re`:

- It saw only an inline `(?x)`, not the `VERBOSE` flag or a scoped
  `(?x:`/`(?-x:` group.
- It read `\x0b` as a literal where `re` ignores it under `VERBOSE`.
- It read the braces of `\x{41}` as a counted quantifier, and the digits
  and `}` that follow a counted quantifier as part of it (`a{2}1*`).
- It counted a self-closed flag group such as `(?u)` as an atom, so
  `(?u)**` said `multiple repeat` where `re` says `nothing to repeat`.

## Decision

`compile`, `Pattern`, `Scanner` and the module functions run the scan
once per compile (`Regex::build`). `compile_set` does not run it yet; it
reads each of its patterns as written, so `compile_set(["a**"])` still
compiles. Verbose mode reaches the scan as `re` reads it:

- The `VERBOSE` flag counts: `Regex::build` passes
  `(flags | extra) & VERBOSE`, where `extra` holds a leading inline
  `(?x)`.
- The scan follows scoped `(?x:` and `(?-x:` groups through `open_group`,
  the group-opener reader that `engine_text` uses.
- Whitespace (including `\x0b`) and comments are skipped between tokens,
  but `re` reads a `+` or `?` modifier only as the character right after
  its quantifier. In verbose mode `a* +`, `a* ?` and `a*  # note\n +` are
  therefore a second repeat and raise `multiple repeat`.
- Verbose whitespace includes the vertical tab (`\x0b`), which `re`
  ignores and `u8::is_ascii_whitespace` does not. The leading-flag rule in
  `inline_adjust` uses the same test, so `\x0b(?i)a` compiles under
  `VERBOSE`, as in `re`.

The scan also reads these atoms and quantifiers as `re` does:

- A braced escape (`\x{41}`, `\u{2603}`, `\U{1F600}`) is one atom, and a
  counted quantifier ends at its first `}`, so `\x{41}*` and `a{2}1*` are
  no second repeat.
- A scoped flag opener such as `(?i:` still counts as an atom, so
  `(?i:**)` keeps its `multiple repeat at position 5` (`re` says
  `nothing to repeat at position 4`). A self-closed flag group, `(?i)` or
  `(?x)`, holds nothing and is no atom: an operator after it has nothing
  to repeat, and the engine's own `nothing to repeat` is the answer.
  `compile` strips a leading `(?i)` before the scan, but not `(?u)`.

Outcomes that differ from before, all now equal to `re` (apart from the
braced escapes, which `re` rejects):

- These used to compile and now raise `multiple repeat`: the
  verbose-space-before-modifier patterns above (also under `(?x)` and
  `(?x:`); `a* *` and `a* {2}` under the `VERBOSE` flag, which the scan
  ignored; `(?x:a* *)`, for the same reason; and `(?x)a*\x0b*`, where the
  scan read `\x0b` as a literal.
- `(?x)(?-x:a* *)` used to be rejected and now compiles.
- `\x{41}*`, `a{2}1*` and `a{2}}*` no longer give a false
  `multiple repeat`.
- `(?u)**` says `nothing to repeat`, not `multiple repeat`.
- `\x0b(?i)a` under `VERBOSE` used to raise `global flags not at the
  start of the expression` and now compiles.

The `multiple repeat` position is unchanged: it is an offset in the text
`inline_adjust` returns, not in the pattern as written. `(?i)a**` says
position 2 where the second `*` is at 6, and a `bytes` pattern gets a
character index. That defect is recorded in `architecture.md` and is left
as it was.

## Alternatives rejected

- **Reject stacked quantifiers from the engine's parse tree.** The engine
  accepts them, so a tree check needs a parse of every pattern, and
  ADR-0015 runs that parse only after the engine rejects one. The textual
  scan stays ahead of the engine build.
- **Copy the flag-letter reading into the scan.** The scan has to know
  which `(?x:` scope it is in, the same question `engine_text` answers.
  Two copies drift when a flag letter changes; `open_group` is one
  reader for both.
- **Read `a* +` under `VERBOSE` as a possessive `*+`.** `re` reads the
  modifier only as the character right after its quantifier and raises
  `multiple repeat` for `a* +`; rurex would accept what `re` rejects.
