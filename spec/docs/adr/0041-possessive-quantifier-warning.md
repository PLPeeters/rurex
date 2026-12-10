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
repetition rurex uses, and says that rurex has no possessive semantics,
so the result can differ from `re`. A warning from
`compile_set` also names the pattern's index in the list ("at position 1
of the pattern at index 3"); one from `compile` has no index. The warning
applies to every possessive modifier; rurex does not analyse whether the
result can differ from `re`.

- The stacked-quantifier scan of ADR-0040 (`check_repeats` in
  `src/flags.rs`) already accepts the single `+` modifier, so it also
  returns those modifiers. Escaped and class-internal `+` and the lazy
  `?` modifier are never reported. The scan reads a braced escape
  (`\x{41}`, `\u{2603}`, `\U{1F600}`) as one atom and a counted
  quantifier as ending at its first `}`, so neither makes a false
  warning. A `{` without a closing `}` of digits is text, so the `+` in
  `a{2,3+` repeats the `3` and warns for nothing. `{,3}` is a counted
  quantifier, so `{,3}+` is a possessive operator like `{2,3}+`; the
  engine rejects a lone `{,3}` today (ADR-0040), so no compiled pattern
  shows that warning yet.
- `compile_set` warns too (ADR-0040 amendment): each possessive modifier
  of its patterns warns once the set compiled (`regex::warn_possessive`),
  so a rejected set warns for none of its patterns. A set reads each
  pattern as written, so the position is in that pattern.
- `Scanner` warns too, in the same words as `compile_set`, with the
  entry's index in the lexicon. It compiles the compound pattern
  `(p1)|(p2)|...` and gets the positions in that text, so it maps each one
  back to the entry that holds it and subtracts the entry's start
  (`Scanner::new`, from `Regex::build_unwarned`, which leaves the warning
  to its caller). The result is the position in the entry as written, one
  warning per modifier. The compound position is already in the compound
  as written, so flags, a leading `(?a:` and verbose text need no
  further mapping. A rejected lexicon warns for none of its entries.
- The warnings are emitted after the pattern compiled: at the end of
  `Regex::build`, or in `compile_set` and `Scanner` after their own
  build. So a rejected pattern raises its own error and not a warning.
  The call uses stacklevel 1: a built-in function has no frame of its
  own, so level 1 is the Python code that called `compile`, a module
  function, `Pattern` or `Scanner`.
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
- The price of emitting after the build: `warn_possessive` runs once the
  engine has built the program, so under an `error` filter the build
  cost comes before the raise, not after a cheaper check. Raising first
  would report a possessive pattern that the engine then rejects, where
  the rejection is its own error.
- A modifier is read only as the character right after its quantifier
  (ADR-0040). Under `VERBOSE`, `a *+` and `a  # note\n *+` warn, while
  `a* +`, `a* ?` and `a*  # note\n +` raise `multiple repeat` and never
  warn.
- The position is in the pattern as written. `inline_adjust` strips leading
  global flag groups (`(?i)`, `(?ims)`, `(?a)`), verbose whitespace and
  comments while no atom has started, and rewrites `(?a:` to the one
  byte longer `(?-u:`. A bare `(` ends that leading state (ADR-0040), so
  nothing after it is stripped. `inline_adjust` records each move in
  `Shifts`, and `original_offset` maps the scan's offset back, so only
  the warning reports the position in the text as written. The
  `multiple repeat` error of `compile` keeps the offset in the adjusted
  text (ADR-0040).

## Alternatives rejected

- **Reject possessive quantifiers with `PatternError`.** Patterns such as
  `a++` give the same results as `re`; rejecting them breaks working code
  for a divergence only some patterns hit.
- **Warn only when the result can differ from `re`.** It needs an
  analysis of what follows the quantifier, with no guarantee of
  completeness. A warning on every modifier is a rule a user can predict.
- **Do nothing but document it.** The README entry asks users to search
  their code for `*+`; a compile-time warning does that search for them.
- **A plain `UserWarning`.** Users could not filter this one without
  silencing every other warning.
