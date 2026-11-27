## Report on task: Locate `pos` on a warm non-ASCII `str` without walking the prefix

### Task (archived from .scratch/issues/09-non-ascii-pos-without-prefix-walk.md)

**What to build:** On a non-ASCII `str` whose UTF-8 cache is warm, finding the byte offset of `pos` (and `endpos`) does not walk every character before it. Today `text_window` (`src/regex.rs`, ADR-0027) walks `char_indices()` up to max(`pos`, `endpos`) on every call. One call therefore costs O(pos + window), and a `while m := p.search(s, pos): pos = m.end()` loop over non-ASCII text is quadratic. The same applies to `match`, `fullmatch`, `findall`, `finditer`, `count` and the scanner with `pos > 0`.

Measured (release build, 1 M-character warm non-ASCII string): `search(s, 900_000, 900_003)` costs about 2.4 ms, against microseconds in `re`.

Open design point: ADR-0027 rejected a full per-string character-to-byte index (O(n) memory, no slot on `str` for it). Pick an approach, measure it, and record the decision in an ADR that revises ADR-0027:
- a one-entry cursor cache (string identity, char index, byte index) from the previous call, so a loop walks only from the last position; it must stay correct when the object is freed and its address reused;
- a sparse checkpoint index (one entry every k characters) built on first use for large strings;
- computing the UTF-8 offset from CPython's fixed-width PEP 393 buffer (UCS-1/2/4) with a vectorized count, instead of decoding UTF-8.

**Blocked by:** None. Coordinate with 07 (window-bounded transcode for cold strings), which changes the same code.

**Status:** done

- [x] AC1: A `search(s, pos)` loop over a warm non-ASCII `str` scales linearly: 10× the input takes at most about 12× the time.
- [x] AC2: The chosen ADR states the one-shot cost of `search(s, pos)` with a large `pos` on a warm non-ASCII `str`, before and after, and the memory cost per string.
- [x] AC3: Spans and clamping stay identical to `re` for non-ASCII, astral and lone-surrogate text with `pos`/`endpos` (the existing `tests/test_window_conversion.py` grid passes).
- [x] AC4: A cached position is never used for a different string object, including one allocated at the address of a freed string.
- [x] AC5: ASCII `str`, `bytes` and cold-string behavior do not regress.

When the work is done, mark the `[open]` item in `spec/report/2026/11/26/report-1795714579-o1-window-ascii.md` as `[acted]`.

### Done

- `src/utf8.rs`: `Units` with a vectorized `utf8_len`; `WarmText` (units
  plus an anchor) with `bytes_before`; `warm_units(obj, view)`, which answers
  only when the view is the string's own filled UTF-8 cache (address
  equality); `Cursor` and the thread-local cell holding one strong reference,
  replaced after the new entry is stored so a `__del__` can re-enter;
  `CURSOR_MIN_UNITS` (16,384). `inspect` was split into `ucs_data` and
  `utf8_cache`; its behavior is unchanged.
- `src/regex.rs`: `text_window` takes `Option<&WarmText>`; the new
  `view_window` wraps it at all six call sites and refreshes the cursor from
  the result. `pos == 0` with no `endpos` skips the lookup.
- Tests: `tests/test_pos_cursor.py` (15 tests); the parity grids in
  `tests/test_window_conversion.py` also run on warm copies and gained a UCS-2
  text; a warm lexer-loop scaling test for UCS-1/2/4 (bound 20x; linear
  growth measures 9.8x to 10.4x); three Rust unit tests.
- Before the cursor, with the count only, the scaling tests failed (74x for
  10x the text) and the 200k to 2M loop grew 86 to 89x. With the cursor's
  address check removed, the layout test (three widths), the finalizer test and
  the two-strings test failed, so they exercise AC4 (the shallow-call test also
  failed under that mutation, but it uses one string, so it is not counted as
  AC4 evidence). The AC4 candidates have the same length and width but another
  layout (`unit` at index 0 versus 1 mod 4), so an offset kept across strings
  is off by `w - 1` bytes at an index 1 mod 4.
  Removing the strong reference is caught by the weak-reference test, which
  asserts the string is alive after `del`; I did not mutate it, because a
  cursor that drops its reference and then drops it again would crash.
- Review fix: `WarmText::bytes_before` always counted from the anchor, so a
  shallow call after a deep one (`search(s, 999_993)` then `match(s, 5)`)
  counted back over the whole string (12 to 33 µs). It now counts from the
  start when that is nearer (`WarmText::origin`); 0.17 µs. Regression:
  `test_a_shallow_call_after_a_deep_one_counts_from_the_text_start` (failed
  before the fix, UCS-1 and UCS-2) and a Rust test for the choice.
- A `u16` counter for UCS-2 cut a cursor miss on 1M characters from 115 to
  33 µs; the same change for UCS-4 did not help and was dropped.

### Measurements

Release build, 3.15, Apple silicon; full tables in ADR-0032; "before" is
2e1a011.

| | before | after |
| --- | --- | --- |
| `search(s, 900_000, 900_003)`, warm 1M chars, all non-ASCII | 2360 to 2380 µs | 0.20 µs (hit); 12 / 33 / 102 µs (miss, UCS-1/2/4) |
| same, mostly ASCII | 779 µs | 0.20 µs |
| lexer loop 200k chars, `é` cold / warm | 16.7 s / 16.7 s | 0.027 s / 0.026 s |
| lexer loop 2M chars, `é` cold / warm | not run (est. 28 min) | 0.270 s / 0.269 s (`re` 0.206 s) |

### Spec/ADR amendments

- [acted] New `spec/docs/adr/0032-warm-pos-from-ucs-units.md`, cataloged in
  `spec/docs/index.md`; ADR-0026, 0027 and 0031 point at it.
- [acted] `architecture.md` (window conversion, text transcoding) and
  `api.md` (the retained string).
- [acted] The `[open]` items about the non-ASCII `pos` walk
  (`report-1795714579-o1-window-ascii.md`) and the quadratic lexer loop
  (`report-1795779043-window-bounded-transcode.md`) are marked `[acted]`.

### Future-task notes

- [open] The cursor retains the last large warm non-ASCII string per thread
  until that thread's next qualifying call or exit (accepted by the owner).
  No workload benchmark ran with it, and a loop alternating between two large
  strings counts from the text start on every call (12 to 102 µs per 1M
  units). A second entry would fix that at the price of a second retained
  string.
- [open] The UCS-4 count is about 100 µs per 1M units (8x UCS-1, 3x UCS-2);
  only a cursor miss pays it. A hand-written NEON or AVX2 count could shrink
  it if a workload shows misses.
- [open] x86_64 was not measured; the numbers are from Apple silicon.

### Tooling/process

- A bare `python3 - <<EOF` triggers the uv hook, which reinstalls an old rurex
  over `make build`; use `.venv/bin/python`.
- Allocator address reuse is not reproducible from a test (about one reuse
  per 100 to 200 allocations), so the AC4 test argues from the weak reference
  and checks answers for many same-length strings around the release.
