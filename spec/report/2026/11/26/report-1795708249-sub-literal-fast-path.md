## Report on task: sub/subn literal-replacement fast path

### Done

- `sub`/`subn` take a whole-scan `find_iter` path when the parsed
  template has no group reference (escapes such as `\n` qualify) and
  the pattern cannot match empty text. The path appends each gap and the
  pre-expanded replacement (`Template::literal`) to one buffer and counts
  in the same loop. It uses the `findall` detach gate.
- Added `Regex::can_match_empty()`: a lazy `OnceLock<bool>` from the
  engine source's HIR `minimum_len()`. It is not computed at compile
  time, so the single-parse compile (ADR-0015) stays intact. It is
  checked only for literal templates.
- General text path: template expansion writes directly into the
  output buffer (no per-match `Vec` and `from_utf8_lossy`). The
  per-match character count runs only for a callable `repl` on a
  non-ASCII haystack.
- Added `tests/test_sub_literal.py`: 1458 parity cases against `re`
  (str/bytes, counts, non-ASCII, astral, lone surrogates, anchors,
  `\b`, empty-matchable and group-reference fallbacks, callable spans).
- Release build, best of 7×5, ms. `re` / before / after:
  `\s+`→" " str ASCII 265 KB 5.5 / 4.27 / 2.19; bytes 5.7 / 2.89 /
  2.20; str non-ASCII 220 KB 5.3 / 5.20 / 3.76; `(\w+)@`→`\1 at` str
  17.2 / 3.70 / 2.59. pyre2 was not installed, so it was not measured.

### Spec/ADR amendments

- [acted] architecture.md matching path now describes the literal
  `sub` path and the lazy can-match-empty flag.

### Future-task notes

- [acted] `text_result` restores stand-ins over the whole `sub` output,
  replacement text included: `compile(r"\s+").sub("\U000F0000",
  "a\ud800 b")` gives `'a\ud800\ud800b'`; `re` gives
  `'a\ud800\U000f0000b'`. Same for callable results. Existed before
  this work. Fixed: only haystack gaps and group copies are restored
  (report-1795710444-sub-surrogate-parity).
- [acted] A `str` `repl` or callable result that holds a lone surrogate
  raises `TypeError` (`extract::<&str>()`); `re` accepts it
  (`re.sub('a', '\ud800', 'a')`). Existed before this work. Fixed:
  read as UTF-8 with `surrogatepass` (report-1795710444-sub-surrogate-parity).
- [acted] `text_result` merges an adjacent lone high and low surrogate
  into one astral character: `compile(r"\s+").subn("",
  "a\ud800 \udfffb  c")`. Existed before this work. Fixed: results are
  decoded from UTF-8 with `surrogatepass`, which never merges a pair
  (report-1795710444-sub-surrogate-parity).
- [open] After this change, the literal `sub` cost is mostly engine
  per-match overhead (about 48 ns × 45k matches). It now beats `findall`
  on the same text. A further gain against pyre2 needs an engine-level
  change.

### Tooling/process

- [acted] On Python 3.15, `make check` stops in the CPython harness
  (`test_deprecated_modules`: the `sre_*` modules are gone; the suite
  is pinned to 3.13.5). The rustregex and divergences suites show 9 more
  live-`re` failures. The failure set was identical before and after
  this work. Pin the conformance run to 3.13, or ledger the 3.15 drift.
  The 3.15 drift is ledgered per version and the `sre_*` test is
  version-skipped (ADR-0021).
