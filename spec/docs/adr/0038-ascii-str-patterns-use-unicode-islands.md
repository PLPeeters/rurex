# Negated classes in `ASCII` `str` patterns compile as Unicode islands

Date: 2026-11-27
Status: accepted

## Context

In a `str` pattern, `re.ASCII` (and `(?a:...)`) limits `\w`, `\d`, `\s`,
`\b`, `\B` and case folding to ASCII. Every other construct keeps its
Unicode meaning: `\S`, `\W`, `\D`, `[^a]`, `[^\s]` and `.` match any code
point, `\xe9` and `[é]` name a character. rurex maps `ASCII` to the
engine's non-Unicode mode, `(?-u)`, which makes classes byte-oriented.
The engine refuses a pattern in that mode when it could match invalid
UTF-8 on a UTF-8 haystack, so all of those constructs failed with
`PatternError: pattern can match invalid UTF-8` (or `Unicode not allowed
here` for a non-ASCII class member), although `re` accepts them.

ADR-0037 added a compile-time rewrite of the validated `str` pattern
that already follows the `ASCII` flag, scoped flag groups and verbose
mode through the text.

## Decision

1. **`ASCII` stays the engine's non-Unicode mode.** `\w`, `\d`, `\s`,
   `\b`, `\B`, literals and the engine's ASCII case folding keep working
   as they do today, so every pattern that compiles now is untouched.
2. **The ADR-0037 rewrite (`flags::engine_text`) turns each construct
   that needs Unicode matching into a Unicode island,** `(?u-i:...)`,
   in any non-Unicode region of a `str` pattern: under the `ASCII` flag,
   or inside any `(?-u:` group, nested to any depth, with `(?u:`
   switching Unicode back on. `inline_adjust` writes a `(?-u:` for each
   `(?a:`, and the scan cannot tell it from one the user wrote. `re`
   rejects a user-written `(?-u:`; rurex accepted it before and refused
   `(?-u:.)` and `(?-u:\xFF)` as able to match invalid UTF-8. They now
   compile: `(?-u:.)` matches any code point and `(?-u:\xFF)` matches
   U+00FF, as under `(?a:`. The constructs are `\S`, `\W`, `\D`, `.`, and a
   class that is negated, holds `\S`, `\W` or `\D`, or has a member above
   U+007F (a character, `\xHH`, `\uHHHH`, `\UHHHHHHHH`). `\xHH` above 0x7F
   outside a class becomes `\u00HH`, a character instead of a byte.
   `.` becomes `(?u:.)`, which inherits `s`. Nothing else is rewritten.
3. **An island spells out what `ASCII` changes.** Inside it `\w`, `\d`
   and `\s` become the ASCII sets `0-9A-Z_a-z`, `0-9` and `\x09-\x0D\x20`
   and their negations nested negated classes; every ASCII member is a
   letter, a digit or a hex escape, so no neighbour reads as class syntax.
4. **Case folding stays ASCII-only.** The engine's Unicode folding would
   fold `k` with U+212A and `s` with U+017F, and every non-ASCII letter
   with its other case; `re` folds none of them under `ASCII`. The island
   therefore turns the engine's `i` off (`-i`), and the rewrite tracks
   `(?i:`, `(?-i:` and the pattern-wide flag to add, when `IGNORECASE` is
   on, the other case of each ASCII letter and of the letters in each
   range (`[Z-b]` gains `A-B` and `z`). That is `re`'s own rule: a
   character matches if its ASCII lowercase is in the set's lowercase.
5. **A class the pass cannot read stays as written.** A class escape as a
   range endpoint (`[\w-a]`), an escape the pass does not know (`[\p{L}]`,
   `[\b]`, an octal escape) or a class with no closing `]` is left to the
   engine, which rejects the first two as it does today. The rewrite
   never makes a pattern that `re` rejects compile. An escaped ASCII
   character that is not a letter or a digit is that character, as in `re`.
   The same holds for a class that the engine reads differently from `re`:
   one with a `[` (the engine nests classes), `&&`, `--` or `~~` (set
   operators), or, in verbose mode, whitespace before the `^`. The scan
   models `re`'s reading, so such a class, and everything the engine
   reads inside it up to its closing `]`, is copied as written in a
   non-Unicode region. Whatever the engine then refuses in it is an error,
   as before the change.
6. **Errors still come from the text as written.** The validator first
   parses it with the engine's UTF-8 check off, because after the rewrite
   a `str` pattern no longer matches invalid UTF-8 except in the classes
   of item 5, so that error from a construct the rewrite removed would
   hide the real one. If that parse accepts the text, a `str` pattern is
   parsed again with the check on, which gives the positioned error the
   pattern had before the change for what the engine still refuses; the
   message never shows rewritten text. An engine size-limit error is
   not explained from the text: it is reported as the engine words it.
   `RegexSet` used to validate every pattern before building; it now
   builds first and, if the engine rejects the set, validates the first
   pattern that does not compile alone for a reason other than size, as
   `Regex` does. A pattern that is only too big is passed over, so a
   syntax error in a later pattern is reported in preference to an
   earlier pattern's size limit, as before the change. When every
   pattern that fails alone fails on size, or each compiles alone, the
   error is the engine's own.
7. **The class scan reads a hex escape as one item.** `[\x41-\s]` is a
   range with a class escape for an endpoint. The same change fixes a
   panic in the ADR-0037 scan: under verbose mode, a class item followed
   by a multi-byte character made it look for a range `-` inside that
   character.

`bytes` patterns are not scanned.

## Alternatives rejected

- **Compile `ASCII` `str` patterns in Unicode mode and rewrite `\w`, `\d`,
  `\s`, `\b`, `\B` and case folding to explicit ASCII classes** (the
  ticket's first suggestion). Folding cannot be left to the engine, so
  every literal letter, range and hex escape under `IGNORECASE` would be
  expanded, group names and `\p{...}`, `\x{...}` and `\N{...}` bodies would
  have to be skipped, and `\b` would still need `(?-u:\b)`. It changes
  every `ASCII` pattern, including all that compile and run on the
  byte-oriented engine today, for the benefit of a few constructs.
- **Build the engine with UTF-8 checking off for `ASCII` patterns.**
  Matches could then start or end inside a character, and the haystack is
  a `str`, so the binding would have to filter them.
- **Match, then post-filter.** The engine has already chosen the match;
  leftmost-first alternation and match lengths change.
- **Document the constructs as unsupported.** The ticket asks for
  `re`'s behavior, and the rewrite has no per-match cost.
