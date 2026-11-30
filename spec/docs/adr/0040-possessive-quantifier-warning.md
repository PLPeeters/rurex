# Warn when a pattern uses a possessive quantifier

Date: 2026-11-30
Status: accepted

## Context

`re` 3.11+ reads `*+`, `++`, `?+` and `{m,n}+` as possessive: the
repetition never gives characters back. The engine has no possessive
syntax and reads the same text as nested repetition, `(?:a*)+`. The
patterns compile on both sides, but the results can differ: `a*+a` finds
no match in `aa` under `re` and matches `aa` here. Until now
`api.md` documented the divergence and nothing told the user at compile
time. Many possessive patterns give the same results (`a++` alone), so
rejecting them would break working code. Atomic groups `(?>...)`, the
general form, are already rejected with `PatternError`.

## Decision

Compiling a pattern still succeeds and builds the same program. For each
possessive modifier the compile emits a `rurex.PossessiveQuantifierWarning`
(a `UserWarning` subclass). The message names the operator, its
position (a character index for `str`, a byte offset for `bytes`,
like `re.error.pos`) and the nested
repetition rurex uses. The warning applies to every possessive modifier;
rurex does not analyse whether the result can differ from `re`.

- The scan that rejects stacked quantifiers (`check_repeats` in
  `src/flags.rs`) already accepts the single `+` modifier, so it also
  returns those modifiers. Escaped and class-internal `+` and the lazy
  `?` modifier are never reported. The scan reads a braced escape
  (`\x{41}`, `\u{2603}`, `\U{1F600}`) as one atom and a counted
  quantifier as ending at its first `}`, so neither makes a false
  warning or a false `multiple repeat`.
- `compile_set` runs the same scan on each of its patterns
  (`regex::scan_repeats`, shared with `Regex::build`). A stacked
  quantifier in any pattern raises `multiple repeat`, and each possessive
  modifier warns once the set compiled (`regex::warn_possessive`), so a
  rejected set warns for none of its patterns. A set does not run
  `inline_adjust` (the engine reads its patterns as written), so the scan
  reads each pattern as written and its positions, for the warning and for
  `multiple repeat`, are in that text.
- A rejected set reports the error of its earliest invalid pattern,
  whether the scan or the engine finds it, as `RegexSet` has done since
  ADR-0038 and ADR-0039 for the engine. The scan holds back its first
  `multiple repeat` with the pattern's index and stops there. When the
  engine rejects the set, the explanation loop in `src/regexset.rs:build`
  returns the held error on reaching that index, and a pattern before it
  that the engine cannot compile alone (for a reason other than size)
  gives its own error first. When the engine accepts the set, the held
  error is raised. So `compile_set(["(", "a**"])` says `missing ),
  unterminated subpattern` for `(`, as before the scan existed, and
  `["a**", "("]` says `multiple repeat`. The price is one engine build on
  an error path: a set whose only fault is a stacked quantifier is built
  before the error is raised.
- The warnings are emitted at the end of `Regex::build`, after the
  pattern compiled, so a rejected pattern raises its own error and not a
  warning. The call uses stacklevel 1: a built-in function has no frame
  of its own, so level 1 is the Python code that called `compile`, a
  module function, `Pattern` or `Scanner`.
- The module functions emit it from the cache-miss compile only. A pattern
  served from the module cache gives no new warning.
- Under `-W error::rurex.PossessiveQuantifierWarning` (or
  `warnings.simplefilter("error", ...)`), `compile` raises the warning.
  The failed build is never stored in the module cache, so each module
  function call raises again. The `-W` option resolves its category when
  the interpreter starts, so it only takes effect when `rurex` is
  importable then (for example through `PYTHONPATH`); otherwise Python
  ignores the option. `warnings.simplefilter` and pytest's
  `filterwarnings` need no such setup.
- Verbose mode reaches the repeat scan as `re` reads it:
  - The `VERBOSE` flag now counts. It used to see only an inline `(?x)`.
  - The scan follows scoped `(?x:` and `(?-x:` groups, through the
    group-opener reader that `engine_text` uses.
  - Whitespace (including `\x0b`) and comments are skipped between tokens,
    but `re` reads a `+` or `?` modifier only as the character right after
    its quantifier. In verbose mode `a* +`, `a* ?` and `a*  # note\n +` are
    therefore a second repeat and raise `multiple repeat`, and never warn.
    `a *+` and `a  # note\n *+` warn.
  - Outcomes that differ from before this ticket, all now equal to `re`
    (apart from the braced escapes, which `re` rejects):
    - These used to compile and now raise `multiple repeat`: the
      verbose-space-before-modifier patterns above (also under `(?x)` and
      `(?x:`); `a* *` and `a* {2}` under the `VERBOSE` flag, which the scan
      ignored; `(?x:a* *)`, for the same reason; and `(?x)a*\x0b*`, where
      the scan read `\x0b` as a literal.
    - `(?x)(?-x:a* *)` used to be rejected and now compiles.
    - `\x{41}*`, `a{2}1*` and `a{2}}*` no longer give a false
      `multiple repeat`.
    - `compile_set(["a**"])` used to compile and now raises `multiple
      repeat`, as `compile` does.
    - `\x0b(?i)a` under `VERBOSE` used to raise "global flags not at the
      start" and now compiles.
- The position is in the pattern as written. `inline_adjust` strips leading
  global flag groups (`(?i)`, `(?ims)`, `(?a)`), verbose whitespace and
  comments while no atom has started (also right after a `(`), and
  rewrites `(?a:` to the one byte longer `(?-u:`. It records each move,
  and `original_offset` maps the scan's offset back. The `multiple repeat`
  error still reports the offset in the adjusted text (so
  `(?i)a**` says position 2 where the second `*` is at 6, and a `bytes`
  pattern gets a character index);
  that predates this decision and is left as it was.
- A scoped flag opener such as `(?i:` still counts as an atom in the repeat
  scan, so `(?i:**)` keeps its `multiple repeat at position 5` (`re` says
  `nothing to repeat at position 4`). A self-closed flag group, `(?i)` or
  `(?x)`, holds nothing and is no atom: an operator after it has nothing to
  repeat. Until now the scan counted it, so `compile_set(["(?i)**"])` said
  `multiple repeat at position 5` where `re` says `nothing to repeat at
  position 4`; it now defers to the engine and says the latter. `compile`
  strips a leading `(?i)` before the scan, but not `(?u)`, so it had the
  same wrong answer for `(?u)**`.
- Verbose whitespace includes the vertical tab (`\x0b`), which `re` ignores
  and `u8::is_ascii_whitespace` does not; the leading-flag rule uses the
  same test, so `\x0b(?i)a` compiles under `VERBOSE`, as in `re`.

## Alternatives rejected

- **Reject possessive quantifiers with `PatternError`.** Patterns such as
  `a++` give the same results as `re`; rejecting them breaks working code
  for a divergence only some patterns hit.
- **Warn only when the result can differ from `re`.** It needs an
  analysis of what follows the quantifier, with no guarantee of
  completeness. A warning on every modifier is a rule a user can predict.
- **Do nothing but document it.** The README entry asks users to search
  their code for `*+`; a compile-time warning does that search for them.
- **Raise a stacked quantifier before the engine builds the set.** It is
  one pass and needs no held error, but `compile_set(["(", "a**"])` then
  explains the second pattern while the first is the invalid one.
- **A plain `UserWarning`.** Users could not filter this one without
  silencing every other warning.
