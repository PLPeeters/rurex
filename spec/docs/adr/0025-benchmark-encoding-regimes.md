# Benchmark haystacks by encoding regime

Date: 2026-12-02
Status: accepted

## Context

The nine published tests in `docs/benchmarks.md` build their haystacks
from fixed ASCII word lists, so every point is a compact UCS-1 `str`
whose bytes are already valid UTF-8. rurex borrows that storage
zero-copy, and the UCS-to-UTF-8 transcode never runs. That is the fastest
regime and the least representative one: `re` matches the UCS buffer
directly, while rurex must materialise UTF-8 for any other `str`, and its
transcode path never writes CPython's UTF-8 cache (ADR-0012; the warm
regime below has it filled by one `finditer` step), so a string that
nothing else in the process has encoded is encoded again on every call
(`architecture.md`, "The transcoded buffer lives for the duration of the
call").

The cost is large and public: `telegram-benchmark.md` measures a
470-character post at 630 ns cold, 126 ns warm and 140 ns as `bytes`.
Nothing in `docs/benchmarks.md` showed that, and a reader could not tell
from the page that its tables only describe the zero-copy path.

Two axes describe the regime: the storage kind CPython chose for the
string (UCS-1 compact ASCII, UCS-1 non-ASCII, UCS-2, UCS-4) and whether
that string's UTF-8 cache is populated. `bytes` has neither: it is
already UTF-8.

## Decision

1. **Ten tests (10-19) sweep the regime** instead of a size or a
   density: five operations (`search`, `findall`, `split`, and `sub`
   with a literal and with a group-reference template) times two
   outcomes (matching, and a pattern that cannot match), times eight
   regimes: `ascii`, `{latin1,ucs2,ucs4}-{cold,warm}`, `bytes`.
2. **The document is fixed at 1024 K characters.** Each script's unit
   is exactly 26 characters (five words, single spaces, trailing
   newline), so every regime holds the same number of characters, units
   and words, and the marker token appears the same number of times
   within 2%. Rows are compared at equal character count, not equal
   bytes; the page says so.
3. **The outcome axis exists to separate the encode from the scan.** A
   matching row measures encode plus scan plus result objects; a
   non-matching row measures encode plus a full scan and no result. Both
   use class-based patterns with no required first byte, because the
   ADR-0013 prefilter scans the *raw UCS bytes*, where whether a literal
   prefix "occurs" depends on the script's byte pattern rather than on
   the text, so a prefilter-hit/miss axis cannot be made uniform across
   storage kinds.
4. **The warm regime is created by one `finditer` step**, outside the
   timed region: that path goes through `extract::<&str>`, which calls
   `PyUnicode_AsUTF8` and fills the cache. Cold rows rely on rurex not
   writing that cache, so one object is reused for the whole point.
5. **Two guards make a wrong regime fail the run instead of the page:**
   a cold row whose last repeat is more than 15% faster than its first
   has warmed up and aborts the run; and `re`'s cold and warm columns
   must agree within 25% (skipped for points below 5 µs), because `re`
   never encodes and a difference means the harness, not rurex, changed.
6. **The suite stays single-variable.** The threaded tests keep their
   worker sweep and the pathological test keeps its single ASCII
   haystack; multiplying every test by eight would bury their variables
   under the encode and multiply the publication cycle without adding
   information.

7. **The size and density families carry the form as a column.** Tests
   1-4 are measured twice, on ASCII `str` and on the same document as
   UTF-8 `bytes`; the table shows `re` and rurex per form, and the chart
   draws `str` solid and `bytes` dashed. This is the real-world pages'
   convention (`telegram-benchmark.md` and `homepage-benchmark.md`
   publish `re` str/bytes and rurex str/bytes columns). The documents
   are ASCII, so no transcoding is involved and the scanning rows should
   coincide; the extraction rows can diverge because `\d` and `\w` are
   ASCII-only in `bytes` mode for both engines, and rurex returns byte
   slices rather than character-converted strings.

## Alternatives rejected

- **Cross every test with the eight regimes.** 38 points become 304, the
  threaded piles pay one encode per call (a 1 MB encode times 8000
  searches), and their charts stop being about thread scaling.
- **One regime test with one pattern.** The pattern decides whether the
  transcode happens at all, through the prefilter, so a single lucky
  pattern would have shown no cost.
- **A prefilter-hit/miss axis instead of match/no-match.** The prefilter
  searches raw UCS storage bytes, so a literal's "presence" is a
  property of the script's byte pattern; for example the byte 0x40 of
  `@` occurs inside Cyrillic UCS-2 units whether or not the text has an
  `@`.
- **A fresh object per timed call for cold rows.** Unnecessary: rurex
  never fills the cache of an exact `str`, and every `str` row uses one,
  so a reused object stays cold (a `str` subclass instance fills its own
  cache, ADR-0032). It would have multiplied memory by the iteration
  count.
- **Warm the cache with `pickle` or another stdlib path.** Fragile and
  version-dependent; rurex's own borrow path is the operation the warm
  regime is meant to describe.
