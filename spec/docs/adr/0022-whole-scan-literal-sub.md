# Whole-scan `sub` for literal templates, with a lazy can-match-empty test

Date: 2026-11-26
Status: accepted

## Context

`sub`/`subn` ran one capture search per match, expanded the template
into a temporary buffer that was re-validated as UTF-8, and counted
characters even though only a callable `repl` needs the count. Replacing
`\s+` with `" "` on 265 KB of ASCII took 4.27 ms, and the per-match
overhead dominated it.

A template with no group reference produces the same text for every
match, so the per-match work is avoidable, but only if no match is empty.
CPython 3.7+ keeps an empty match that touches the end of the previous
match (`re.sub("x*", "-", "abxd")` is `-a-b--d-`); the engine's own
iteration drops it. For a pattern that cannot match empty text the two
agree, so the whole-scan result equals the per-step loop's.

`regex::Regex` has no HIR entry point (ADR-0015), so "can match empty"
cannot be read from the engine without parsing the pattern again.

## Decision

1. **One `find_iter` scan for a literal template on a pattern that
   cannot match empty text.** The scan collects spans only (no captures,
   no zero-width retry), appends each gap and the pre-expanded
   replacement to one buffer, and counts in the same loop, so `subn`
   shares the path. It uses the same 4 KB detach gate as `findall`.
2. **"Can match empty" is the HIR's minimum match length being zero**,
   parsed under the engine's own configuration. It is computed on the
   first literal `sub` and cached in a `OnceLock`, like the prefilter
   and the retry engine, so compiling a pattern still parses it once
   (ADR-0015). The test is conservative: a pattern with an assertion
   such as `\b` counts as able to match empty, because the assertion
   has minimum length zero whatever the text. The parse repeats the
   engine's configuration, so it cannot fail for a pattern the engine
   accepted; if it does, `sub` raises `RuntimeError` instead of guessing.
3. **Every other `sub` keeps the per-step loop**, which now expands
   templates directly into the output buffer and counts characters only
   for a callable `repl`.

Result, measured before and after on the arm64 development machine (not
the benchmark host; release build, best of 7x5), `\s+` to `" "`: `str`
ASCII 265 KB 4.27 to 2.19 ms, `bytes` 2.89 to 2.20 ms, non-ASCII 220 KB
5.20 to 3.76 ms; `(\w+)@` to `\1 at` on `str` 3.70 to 2.59 ms. These
are rurex timings on one machine; they are not compared with other
engines.

## Alternatives rejected

- **Keep the per-step loop for every template.** Its cost is per-match
  overhead; only skipping the capture search removes it.
- **Take the whole-scan path for empty-matchable patterns too.** The
  engine drops the empty match after a non-empty one, so `x*` on
  `"abxd"` would give `-a-b-d-` instead of `-a-b--d-`.
- **Decide can-match-empty at compile time.** It needs a second parse of
  every accepted pattern, which ADR-0015 removed.
- **Ask the engine: `is_match("")`.** It is false for a pattern whose
  empty match needs context. `a|\b` and `x*\b` do not match `""`, yet
  `re.sub("a|\\b", "-", "a b")` is `-- -b-` because of the empty match
  after `a`. Using `is_match("")` as the test sends such patterns down
  the whole-scan path, which gives `- -b-`. Checked by building that
  variant; `tests/test_sub_literal.py` now carries both patterns and
  fails 19 cases under it.
