# `\s` includes the information separators in Unicode `str` patterns

Date: 2026-11-27
Status: accepted

## Context

In a Unicode `str` pattern, `re` defines `\s` as `str.isspace()`. That set
contains U+001C-U+001F, the four information separators. The engine's
`\s` is the Unicode `White_Space` property, which does not. As of
Unicode 16.0 these four code points are the only difference, so
`re.fullmatch(r"\s", "\x1c")` matches and the same call in rurex returned
`None`; `\S`, `[\s]`, `[^\s]` and their uses inside larger classes
disagreed in the same way.
`bytes` patterns and the `ASCII` flag already agree with `re`, because
both mean `[ \t\n\r\f\v]`.

The engine cannot be configured to add code points to `\s`, so the
pattern text must change. Until now the passes in `src/flags.rs` only
validated the text, apart from folding leading global flags and renaming
`(?a:` to `(?-u:`. Those two passes already move offsets, and the validator
reports positions in the text after them: a stripped leading `(?i)` moves
every later position 4 characters back, and each `(?a:` moves the positions
after it 1 character forward. That is an older defect, which this record
does not fix.

## Decision

1. **A compile-time rewrite of the validated `str` pattern**
   (`flags::information_separators`) replaces `\s` with
   `[\s\x1C-\x1F]` and `\S` with `[^\s\x1C-\x1F]`. Each is one class
   item, so the same replacement is right outside a class and as an item
   inside one, in a negated class, and under `IGNORECASE`; the engine
   nests classes. Nothing changes per match, and the engine's own
   optimizations (literal prefilters, anchors, the DFA) see a class with
   one more range.
2. **Only where Unicode matching is on.** The scan tracks the setting
   through scoped flag groups: the pattern-wide `ASCII` flag and any
   `(?-u:` group turn it off (`inline_adjust` writes one for each `(?a:`,
   and the scan cannot tell it from one the user wrote), `(?u:` turns
   it on, and a group's setting ends at its closing parenthesis. `bytes`
   patterns are not scanned. The scan reuses the skipping rules of the
   existing passes (escapes, class bodies) and also skips verbose-mode
   comments, so a `(` or `[` in a comment does not unbalance it.
3. **The rewrite runs after every check and moves no reported position.**
   It is applied to the text that already passed `inline_adjust`, the
   name, repeat and conditional checks. The engine is built from the
   rewritten text; when it rejects the pattern, `validate_pattern` parses
   the text from before the rewrite, so messages and positions are the
   ones the user's pattern earns. `Regex.src`, which the prefilter, the
   empty-match test and the retry engine read, holds the rewritten text so
   that they agree with the engine; `Pattern.pattern` is the original.
   `RegexSet` applies the same rewrite to the text it hands the engine.
4. **A class item `re` rejects stays untouched.** `\s` or `\S` that is a
   range endpoint (`[\s-a]`, `[a-\s]`) is copied unchanged. The nested
   form `[[\s\x1C-\x1F]-a]` compiles in the engine, so rewriting it would
   turn a pattern that must fail into one that compiles. Under verbose
   mode the engine's parser skips whitespace and `#` comments inside a
   class, between items and around a range `-` (`[\s -a]`, `[A - \s]`
   are ranges for it), so the scan skips them the same way before it
   decides whether an item is a range endpoint, and a `]` inside such a
   comment does not close the class. `re` itself reads whitespace and `#`
   in a class literally; the scan follows the engine because the engine
   parses the rewritten text.

## Alternatives rejected

- **Rewrite the text before validation, mapping error positions back:**
  every error site would need an offset map, and the report of an error
  inside or after an inserted class could point into text the user never
  wrote. Validating the unrewritten text costs nothing on the success path.
- **Insert the separators at the start or end of the enclosing class
  (`[\s]` to `[\x1C-\x1F\s]`):** the position of a leading `]` or `-`, or
  of a trailing `-`, changes whether the inserted range merges with a
  neighbour. It also gives `\S` no answer, because the separators are
  inside `\S` in the engine and removing them needs a nested class anyway.
- **Rewrite only `\s`, `[\s]` and `[^\s]` as whole patterns:** misses
  `\s` inside larger classes, which the ticket requires.
- **Post-filter matches in the binding:** adds a per-match cost, and
  breaks leftmost-first alternation and match lengths, because the engine
  has already chosen a match that includes a separator.
- **Document the difference as a divergence:** the four code points are
  the only gap and a rewrite closes it with no runtime cost.
