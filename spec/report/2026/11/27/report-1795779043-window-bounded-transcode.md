## Report on task: Transcode only the scan window for cold non-ASCII `str`

### Task (archived from .scratch/issues/07-window-bounded-transcode.md)

**What to build:** For a non-ASCII `str` whose UTF-8 cache is cold, a call transcodes only the characters it can read: the `[pos, endpos)` window plus one character of context on each side, because the Rust engine looks around at most one character. Today every call transcodes the whole string, which puts an O(n) floor on each call. A non-ASCII lexer loop takes 28.5 s in rurex and 13 ms in `re`.

Open design point: `match` and `search` without an `endpos` still reach the end of the text. Pick one of these approaches, measure it, and record the result in an ADR:
- chunked or lazy transcoding that stops where the engine stops;
- filling CPython's UTF-8 cache once the same string object is used again. `finditer` already does this, while the one-shot paths deliberately do not.

**Blocked by:** 01 (anchored `match` reads only near `pos`), 02 (window conversion counted from the window start), 10 (`str` subclasses read through the same transcode path, so this ticket changes one path, not two).

**Status:** done

- [x] AC1: On a 1 M-character non-ASCII string, `search(s, pos, endpos)` with a small window costs O(window), not O(n).
- [x] AC2: The non-ASCII lexer loop, `match(s, pos)` with no `endpos`, scales linearly, or the ADR states and measures the remaining cost. (Second clause: the loop stays quadratic; ADR-0034 states and measures it.)
- [x] AC3: Results at the window edges are identical to `re`: `\b`, `^`/`$` in multiline mode, CRLF mode, astral characters, and lone surrogates (stand-in mapping).
- [x] AC4: The cold-string prefilter (ADR-0013 and ADR-0015) still skips the transcode when no match is possible.

### Done

- `Window` and `Window::units` (`src/utf8.rs`) give the units `[pos - 1,
  endpos)` of a cold string, clamped. `utf8_of_filtered` takes an
  `Option<Window>`, runs the prefilter over those units, and transcodes only
  them; the result records where it starts (`Utf8Scratch::base`).
  `HayKeep::hay_with` passes the window through, and `Hay::Text` carries the
  base as a third field. `match`, `fullmatch`, `search`, `count`, `findall` and
  `finditer`/the scanner pass a window; `split`, `sub`/`subn`, `is_match` and
  the regex set pass none.
- `text_window` takes the base: it shifts `pos`/`endpos` into the view for its
  walk and shifts the returned character index back, so spans, `Match.pos` and
  `Match.endpos` still index the whole string.
- `fill_on_reuse` (`src/utf8.rs`): a read through the end of the string that
  matches a thread-local `(address, length, width)` record calls
  `PyUnicode_AsUTF8AndSize` and borrows the cache. The first read only records;
  an `endpos` before the end never fills; a failed fill (lone surrogate) clears the
  exception and is not retried. The record holds no reference and nothing
  reads through it.
- `FindIter` and `SreScanner` keep the windowed `Utf8Scratch` from creation.
  Before, they dropped it and re-extracted `&str` from the object each step.
  The per-step transcode fallback for a lone surrogate is gone. Review fix: the
  `mapped` field on both is removed (no step read it; `Scanner::scan` only ever
  passed `false`), and the stale comments on `utf8` are rewritten.
- `utf8_of` is `#[cfg(test)]` now: only the unit tests call it.
- ADR-0034 records the design, the free-threaded argument, the memory cost, the
  measurements and the rejected alternatives. The status lines of ADR-0012,
  0013, 0026, 0027 and 0032, `architecture.md`, `api.md` and `index.md` are
  updated.
- Rebase onto ADR-0032 (subclass fill) and ADR-0033 (deferred collision
  scan): a non-compact `str` fills its own cache on its first read through
  the end that passes the prefilter, and never takes `fill_on_reuse`. A
  call with an earlier `endpos` neither fills it nor probes it for a
  surrogate, so a windowed loop does not read the string up to a surrogate
  on every call. A subclass that holds a lone surrogate skips the fill and
  takes the windowed transcode. `fill_on_reuse` applies to a compact `str`
  only. ADR-0033's scan runs inside `transcode`, so its scope is the
  window; ADR-0033's status line says so. Tests added:
  `test_the_collision_scan_covers_the_window_only`, and in
  `tests/test_str_subclass.py` the fill on a read through the end, no fill
  and a windowed transcode for an earlier `endpos`, and the windowed
  transcode of a surrogate subclass. No counter sees the probe, so the
  bound on a windowed call rests on the code path (`hi == len` gates it).
  The ADR-0032 test that an exact `str` is never filled now asserts only
  that its first call does not fill it, and covers `finditer` and the
  scanner.
- Tests: `tests/test_window_transcode.py` (172 cases): window edges against
  `re` for search, match, fullmatch (see below), findall, finditer, count and
  the scanner, over seven texts (Latin-1, UCS-2, astral, lone surrogates,
  newlines) and 13 look-around patterns, with every `(pos, endpos)` pair from a
  grid; the same on a subclass; CRLF mode against the same call on a warm
  string; a stand-in collision outside the window; the prefilter looking at
  the window only; 1M-character scaling of search, match, findall and count
  at the start, middle and end; the fill on the second call and not the first
  (`sys.getsizeof` shows CPython's cache), not for an `endpos` before the end, not
  when another string came between, not for a lone surrogate; eight threads on
  one cold string, which must end with the one cache a one-thread fill leaves;
  `seen_elsewhere()` (the isolation helper) has its own test, which fails if
  the helper writes no record. The strict `xfail` in `tests/test_match_anchored.py` for a
  cold non-ASCII failed `match` is removed: it XPASSed. Rust unit tests cover
  `Window::units`, a windowed transcode in every width, the fill sequence, a
  failed fill, and `text_window` over a view that starts mid-string.
- Before the change, 20 of the new tests failed for the expected reasons: the
  12 scaling cases, the stand-in collision, the five prefilter-window cases and
  the two fill cases. The edge-parity cases passed, as they should (the
  change must not move them).

### Measurements

Release build, 3.15, Apple silicon (scalar transcoder). Full tables and the
other numbers are in ADR-0034.

| | before (4e4d7ba) | after |
| --- | --- | --- |
| `search(s, mid, mid + 8)`, cold 1M chars | 1084 µs | 0.24 µs |
| same, `q+` (prefilter miss) | 10.7 µs | 0.07 µs |
| lexer loop, 80k chars, cold | 5.90 s | 2.53 s |
| lexer loop, 80k chars, warm | 2.52 s | 2.53 s |
| lexer loop, 320k chars, cold | 93.4 s | 40.9 s |

### Spec/ADR amendments

- [acted] New `spec/docs/adr/0034-window-bounded-transcode.md`, cataloged in
  `spec/docs/index.md`; ADR-0012, 0013, 0026, 0027 and 0032 note it on their
  status lines.
- [acted] `spec/docs/architecture.md` (text transcoding, window conversion)
  and `spec/docs/api.md` (the retained UTF-8 copy, the collision corner).
- [acted] The `[open]` item about the whole-text transcode in
  `report-1795712520-start-anchored-match.md` and the ticket-07 note in
  `report-1795773985-str-subclass-same-path.md` are marked `[acted]`.

### Future-task notes

- [acted] (ADR-0035: the loop is linear, cold and warm alike.) The lexer loop is still quadratic: after the fill it reads a warm
  string, whose `pos` to byte offset walk is O(pos) per call. Ticket 09 owns
  it. When it lands, the warm and cold columns of ADR-0034's table should
  both go linear, and the "AC2 does not hold" consequence should be rewritten.
- [acted] (recorded in ADR-0034, decision 9) The ticket said `finditer` already fills CPython's cache. It did, at
  its first step (+1,000,005 bytes on a 1M-character string), because the
  iterator re-extracted `&str` per step; the first draft of this work said
  otherwise by mistake. Now the iterator keeps its own windowed view and its
  steps write nothing to the string. Creating a second whole-tail
  `finditer(s)` in a row still fills the cache, like a second `search(s)`.
- [acted] (recorded in ADR-0034, rejected alternatives) The ticket and the
  agreed design said `endpos + 1` as trailing context. The implementation transcodes to `endpos`: `re` ends the text there
  and every call site already scans `&s[..eb]`, so the extra character would
  never be read.
- [acted] (known divergences, not changed here) `fullmatch` with `pos > 0` sees no context before `pos` (documented
  in `api.md`), so the new edge tests compare it with the same call on a warm
  string instead of `re`. The same holds for the `$` before a trailing newline
  and for `endpos < pos` on empty-matching patterns, which the new tests leave
  out for the same documented reasons.
- [open] A string read through its end twice in a row now keeps a UTF-8 copy
  for its lifetime, visible in `sys.getsizeof`. No workload benchmark
  (Telegram, homepage) was run for it; the micro-measurements show distinct
  40-character strings unchanged (0.31 µs) and the same 40-character string
  twice as fast (0.29 µs to 0.16 µs). Unmeasured worst case: a stream such as
  `for line in f: pat.search(line.rstrip())` with equal-length lines may
  put each new string at the freed one's address, so a false identity match
  makes one early fill (a CPython encode and a UTF-8 copy of a string used
  once). It happens once per run of same-key reads (`tried` stays set), but
  no benchmark has measured it. The same sticky `tried` stops later strings
  at that key from filling, so a lexer loop per equal-length line keeps the
  cold-tail cost after the first line. Clearing the record after a
  successful fill would avoid that, at the cost of an early fill on every
  second line of a one-shot stream; not decided.
- [open] Not checked: the abi3 wheel under Python (only `cargo clippy
  --features abi3` ran) and 3.10 (not installed). The Python suite ran on
  3.15, 3.11 and 3.14t.

### Tooling/process

- `sys.getsizeof(s)` counts CPython's UTF-8 cache, so it observes the fill
  from Python without a new API. Tests that use it must make a fresh `str`
  (`text.encode().decode()`) and read another string first, because the fill
  trigger is the last string this thread read.
