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

Release build, 3.15, Apple silicon; full tables in ADR-0035; "before" is
2e1a011.

| | before | after |
| --- | --- | --- |
| `search(s, 900_000, 900_003)`, warm 1M chars, all non-ASCII | 2360 to 2380 µs | 0.20 µs (hit); 12 / 33 / 102 µs (miss, UCS-1/2/4) |
| same, mostly ASCII | 779 µs | 0.20 µs |
| lexer loop 200k chars, `é` cold / warm | 16.7 s / 16.7 s | 0.027 s / 0.026 s |
| lexer loop 2M chars, `é` cold / warm | not run (est. 28 min) | 0.270 s / 0.269 s (`re` 0.206 s) |

### Docs checked

Each claim was re-read at this commit and the whole suite was run on a
`--features counters` build of it (`RUREX_REQUIRE_COUNTERS=1 pytest -q
tests`: 9189 passed, 22 skipped). Interpreter: free-threaded 3.14.2; the
ADR numbers came from 3.15, which was not available.

- `spec/docs/adr/0035-warm-pos-from-ucs-units.md:29` (decisions 1-4) — a warm
  view's byte offset is a vectorized count over the UCS units, anchored at a
  per-thread cursor for strings of at least 16,384 units, nearer of the start
  and the cursor wins — `src/utf8.rs:warm_units`, `Units::utf8_len`,
  `WarmText::origin`/`bytes_before`/`remember`, `CURSOR_MIN_UNITS = 1 << 14`;
  `src/regex.rs:view_window` skips it for ASCII, `base > 0` and `pos == 0`
  with no `endpos`; tests `test_positions_around_the_cursor_equal_re`,
  `test_only_strings_of_the_threshold_size_are_held`,
  `test_a_shallow_call_after_a_deep_one_counts_from_the_text_start`.
- `spec/docs/adr/0035-warm-pos-from-ucs-units.md:50` (decisions 3, 5, 6) — the
  cursor holds a strong reference, the old entry is dropped after the new one
  is stored, and a reference dropped at thread exit is queued, then drained by
  the next rurex call — `Cursor { string: Py<PyString> }` and
  `remember` in `src/utf8.rs`; PyO3 0.30.1 (`Cargo.lock`)
  `Py::drop` takes `drop_slow` when the thread is not attached and
  `internal/state.rs` drains `POOL` in `do_attach_unchecked`;
  tests `test_cursor_keeps_its_string_alive_until_the_next_large_string`,
  `test_a_finalizer_that_calls_back_in_runs_after_the_cursor_is_replaced`,
  `test_a_thread_that_exits_leaves_no_held_string`. "Never, if there is no
  later call" and the leak after `Py_Finalize` follow from `drop_slow` queuing
  only; not run.
- `spec/docs/adr/0035-warm-pos-from-ucs-units.md:81` (decision 7) —
  free-threaded safety — behaviour only:
  `test_threads_sharing_one_string_each_keep_their_own_cursor` passes on
  3.14t; the acquire/release reasoning was not re-derived from CPython.
- `spec/docs/adr/0035-warm-pos-from-ucs-units.md:97` (measured effect) — a
  cursor hit is flat in `pos` and the lexer loop is linear — spot-check on
  3.14t, counters build: hit 0.13 / 0.15 / 0.17 us for UCS-1 / UCS-2 / UCS-4
  at 1M characters (ADR: 0.20); lexer loop 0.0397 / 0.395 s for 200k / 2M
  UCS-1 (9.95 times for 10 times the text; ADR: 0.027 / 0.270 s), `re` 0.024
  / 0.244 s. The ratio matches; absolute times differ (3.14t and counters
  build). The "before" columns and the miss column were not re-run: the base
  `2e1a011` is a pre-rebase hash, not an ancestor of this branch.
- `spec/docs/adr/0035-warm-pos-from-ucs-units.md:150` and `:161`
  (consequences) — memory and lifetime cost, one string per thread,
  `pos=0` with no `endpos` does not touch the cursor — `view_window` guard
  above and `test_only_strings_of_the_threshold_size_are_held`.
- `spec/docs/api.md:423` — the last large warm non-ASCII `str` a thread
  searched stays alive (at least 16,384 characters, after a call with
  `pos > 0` or an `endpos`) — `view_window` and `WarmText::remember`; test
  `test_cursor_keeps_its_string_alive_until_the_next_large_string`. The
  `__del__`/weak-reference delay is the `Py<PyString>` drop above.
- `spec/docs/architecture.md:101` — warm offsets from UCS units through
  `view_window`, with `WarmText` and `Cursor` in `src/utf8.rs` — names
  confirmed by `git grep -n 'fn view_window\|struct WarmText\|struct Cursor'`.
- `spec/docs/architecture.md:299` — the pointer to ADR-0034 and ADR-0035 —
  links resolve (`python3 tools/check_docs.py` reports 0 link findings).
- `spec/docs/adr/0034-window-bounded-transcode.md:4`, `:67`, `:160`, `:227`
  — `Status:` annotation, decision 5 tense, AC2 and the "lifetime cost"
  remark now say ADR-0035 removed the quadratic walk — consistent with the
  lexer-loop spot-check above and with decision 5's unchanged rule (a windowed
  call still never fills: `test_explicit_window_calls_never_fill_the_utf8_cache`).
  The quoted 0.027 s / 16.7 s / 9.9-10.3 figures are ADR-0035's and carry the
  same caveats.
- `spec/docs/adr/0026-start-anchored-match.md:4`,
  `0027-window-conversion.md:4`, `:27`, `:46` — `Status:` annotations and
  past-tense rewrites of the walk — re-read against `text_window`, which
  still walks characters for any view that is not a warm cache (cold or
  windowed); `check_docs.py` reports 0 `adrs` findings.
- `spec/docs/index.md:122`, `:157` — the ADR-0027 and ADR-0034 entries now point
  at ADR-0035 and the new ADR-0035 entry (16,384-unit threshold, strong
  reference) — entry text re-read against `CURSOR_MIN_UNITS` and `Cursor`; the
  `adrs` check lists ADR-0035.

### Spec/ADR amendments

- [acted] New `spec/docs/adr/0035-warm-pos-from-ucs-units.md`, cataloged in
  `spec/docs/index.md`; ADR-0026, 0027 and 0034 point at it.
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
