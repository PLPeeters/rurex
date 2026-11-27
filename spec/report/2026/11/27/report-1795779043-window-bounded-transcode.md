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

### Docs checked

Each claim was re-read at this commit and its tests were run on a
`--features counters` build of it (`RUREX_REQUIRE_COUNTERS=1 pytest -q
tests/test_window_transcode.py tests/test_str_subclass.py
tests/test_bench_harness.py tests/test_match_anchored.py`: 2531 passed, 14
skipped; `cargo test --lib`: 75 passed). Interpreter: free-threaded 3.14.2;
the ADR numbers below came from 3.15, which was not available.

- `spec/docs/adr/0034-window-bounded-transcode.md:27` (decisions 1-4) — the
  window is `[pos - 1, endpos)` clamped, `split`/`sub`/`is_match` and the
  regex set read the whole string, the prefilter and the collision scan see
  the window only — `src/utf8.rs:Window::units` and `utf8_of_filtered`;
  `src/regex.rs:text_window` (the `base` shift); `window` is passed only from
  the six `*_from` methods (`match`, `fullmatch`, `search`, `count`,
  `findall`, `finditer`) and is `None` from `split_from`, `substitute`,
  `Pattern.is_match` and the regex set (`rg -n 'Window \{|hay_with\(.*None'`);
  tests `test_window_edges_equal_re`, `test_prefilter_looks_at_the_window_only`,
  `test_the_collision_scan_covers_the_window_only`,
  `test_collision_outside_the_window_is_not_seen`.
- `spec/docs/adr/0034-window-bounded-transcode.md:57` (decisions 5-7) — a
  read through the end fills CPython's cache on its second call, a windowed
  call never fills, a different string in between resets, a failed fill is not
  retried — `src/utf8.rs:fill_on_reuse` (the `LAST_COLD_READ` record, the
  `PyUnicodeEncodeError` branch) and the `hi == len` gate in
  `utf8_of_filtered`; tests `test_second_call_without_endpos_fills_the_utf8_cache`,
  `test_explicit_window_calls_never_fill_the_utf8_cache`,
  `test_a_different_string_in_between_resets_the_fill_trigger`,
  `test_a_string_at_the_address_of_a_filled_one_is_filled_too`,
  `test_a_lone_surrogate_string_is_not_filled_and_still_answers_like_re`.
- `spec/docs/adr/0034-window-bounded-transcode.md:93` (decision 8) — the fill
  is sound on free-threaded builds — verified only by behaviour:
  `test_threads_sharing_a_cold_string_fill_one_cache_and_agree_with_re` passes
  on 3.14t. The statement about CPython's double-checked fill, critical
  section and release store was not re-read in CPython's source here, and the
  3.15 run was not repeated.
- `spec/docs/adr/0034-window-bounded-transcode.md:103` (decision 9) — an
  iterator step writes nothing to the string — measured:
  `sys.getsizeof` delta after one `next(finditer(s))` on a cold 1.25M-char
  string is 0, and two whole-string searches add 1,500,001 bytes; two
  `search(s, 0, 500)` calls add 0 (a throwaway script in the session
  scratch directory, not committed).
- `spec/docs/adr/0034-window-bounded-transcode.md:117` (measured effect) —
  window cost independent of length, lexer loop quadratic with the cold string
  costing what a warm one does — spot-checked on 3.14t with a 1.25M-char
  string: `search(s, pos, pos + 8)` 0.30 / 0.36 / 0.32 us at start / middle /
  end, `q+` 0.08 us, a 40-char string 0.29 us; lexer loop 0.165 / 0.649 /
  2.58 s at 20k / 40k / 80k (ADR: 0.161 / 0.636 / 2.534). The "before"
  columns were not re-run: the base commit `4e4d7ba` named there is not an
  ancestor of this branch (it is an unrelated commit), so the base cannot be
  rebuilt from this history.
- `spec/docs/adr/0034-window-bounded-transcode.md:199` and `:206` (alternatives) — the
  hybrid DFA quits on non-ASCII next to a Unicode `\b` — read
  `unicode_word_boundary` in `regex-automata-0.4.18/src/hybrid/dfa.rs`
  (version equals `Cargo.lock`); and five of seven token patterns are
  unbounded, two bounded — `re._parser.parse(p).getwidth()` over the seven
  listed patterns gives exactly that split.
- `spec/docs/api.md:370` — the two stand-in corners raise only when the window
  holds the lone surrogate and the block character, "a lone surrogate outside
  it does not raise", and a surrogate string never has a UTF-8 cache — same
  functions and tests as decision 4 above, plus
  `test_a_block_naming_pattern_sees_a_lone_surrogate_only_inside_the_window`
  and `test_a_lone_surrogate_string_is_not_filled_and_still_answers_like_re`.
- `spec/docs/api.md:389` — a subclass fills its own cache on its first read
  through the end, an earlier `endpos` does not fill or probe, an exact `str`
  is filled only by the reuse fill — `src/utf8.rs:utf8_of_filtered` (the
  `l.compact(...)` branch, `has_surrogate` only under `hi == len`); tests
  `test_a_subclass_fills_on_its_first_read_through_the_end`,
  `test_a_subclass_window_that_stops_short_of_the_end_is_transcoded_not_filled`,
  `test_a_surrogate_subclass_transcodes_only_its_window`. The unchanged
  numbers in that paragraph ("about 20 times faster", "about 3% ... 600K
  characters") were not re-measured.
- `spec/docs/api.md:411` — a `str` read through its end twice in a row keeps a
  UTF-8 copy, an `endpos` before the end never fills, a lone-surrogate string
  is never filled, a subclass is filled on its first read through the end —
  same code and tests as above; "up to 4 bytes per character, typically 1 to
  3" is the ADR-0034 consequence and was seen as 1.2 bytes per character
  (1,500,001 bytes for 1.25M characters of "éaaa " text) in the check above.
- `spec/docs/architecture.md:266` — four paths fill the cache and no other
  haystack path does — enumerated with
  `git grep -n 'to_str()\|to_cow()\|extract::<&str>\|AsUTF8' -- src`: the
  haystack hits are `fill_on_reuse`, the subclass fill (`bound.to_str()` in
  `utf8_of_filtered`), `Scanner.scan` (`src/regex.rs:scan`) and the `to_cow`
  fallback; every other hit takes a pattern, a template, an `escape` argument,
  a result piece or a layout-probe string. `FindIter`/`SreScanner` steps call
  `extract::<&str>` only when `self.utf8` is `None` (a borrow), and
  `Match.endpos` is the stored field `src/match_.rs:endpos`.
- `spec/docs/architecture.md:281` — a cold call transcodes `[pos - 1, endpos)`
  through `Window::units`, `Utf8Scratch::base` and `Hay::Text`'s third field —
  names and behaviour read in `src/utf8.rs` and `src/regex.rs` at this commit;
  `text_window_over_a_view_that_starts_mid_string` passes.
- `spec/docs/architecture.md:101`, `:247`, `:261`, `:303` — the remaining
  edits (cold string transcoded for the window only; `PyUnicode_AsUTF8AndSize`
  named among the filling entry points; collision scan covers the transcoded
  units; subclass fill on its first read through the end, no probe for an
  earlier `endpos`) — each re-read against `src/utf8.rs:utf8_of_filtered` and
  `has_surrogate`; the scan's scope is covered by
  `test_the_collision_scan_covers_the_window_only`.
- `spec/docs/dev.md:93` — a cold benchmark row rotates over equal copies made
  before the timer, a warm row is made with two reads, the run aborts on a
  filled cold copy, a silent warmer, or `re` cold/warm disagreement —
  `benchmarks/run.py:cold_copies` (`COLD_COPIES = 2`), `check_warmer`,
  `measure_point` (`utf8_cached`, `COLD_DRIFT_MIN = 0.85`,
  `RE_CONTROL_TOLERANCE = 0.25`); `tests/test_bench_harness.py` passes.
- `spec/docs/adr/0025-benchmark-encoding-regimes.md:16`, `:54`, `:106`
  (Status, context, decisions 4 and 5, rejected alternative) — same functions
  as `dev.md:93`; the 15% figure is `COLD_DRIFT_MIN`, the 25% figure
  `RE_CONTROL_TOLERANCE`. "No two consecutive calls read the same object" holds
  for `COLD_COPIES = 2` only because the reuse fill needs two reads of one
  object in a row; the address-reuse hazard it names is the
  `test_a_string_at_the_address_of_a_filled_one_is_filled_too` case.
- `spec/docs/adr/0012-simd-transcoder-and-detected-layout.md:6`,
  `0013-cold-str-required-prefix-prefilter.md:7`,
  `0026-start-anchored-match.md:4`, `0027-window-conversion.md:4`,
  `0032-str-subclass-same-path.md:4`, `0033-deferred-stand-in-collision-scan.md:4`
  — `Status:` annotations naming ADR-0034 — each states a behaviour covered
  above (window transcode, prefilter over the window, collision scan over the
  window, subclass fill on a read through the end, exact `str` filled on its
  second read); `python3 tools/check_docs.py` reports 0 `adrs` findings.
- `spec/docs/index.md:151` — the ADR-0034 catalogue entry — listed, and the
  `adrs` check confirms numbering is contiguous; its closing clause (the lexer
  loop stays quadratic until the warm `pos` walk is removed) was true here
  (2.58 s at 80k above) and is revised by the next commit.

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
