# A warm non-ASCII `pos` is found by counting UCS units from a per-thread cursor

Date: 2026-11-27
Status: accepted (revises the non-ASCII `pos` walk in ADR-0027)

## Context

ADR-0027 left one walk in `text_window`: for a non-ASCII `str`, the byte
offset of `pos` (and of `endpos`) comes from `char_indices()` over the UTF-8
view, because UTF-8 has no character index. A warm string (CPython's UTF-8
cache filled) pays it on every call, so `m = tok.search(s, pos); pos =
m.end()` is quadratic. ADR-0034 made a cold string read like a warm one
after its second whole-tail call, so the cold lexer loop met the same walk
(its AC2 stayed unmet).

Measured with a release build, Python 3.15, Apple silicon, on the commit
before this change (2e1a011): `search(s, 900_000, 900_003)` on a warm
1M-character string costs 2.36 to 2.38 ms when the text is all non-ASCII
and 0.78 ms when it is mostly ASCII, whatever the storage width. The
`\w+|.` lexer loop over 200k characters takes 16.3 to 21.8 s against 0.02 s
in `re`.

The offset does not need the UTF-8 view. A string's UCS buffer is always
there, a character index is a unit index, and the UTF-8 length of the units
before it depends on those units alone.

## Decision

1. **Count the UTF-8 length from the UCS units.** When the view `text_window`
   reads is the string's own filled UTF-8 cache (`utf8::warm_units`: the
   view's address equals the cache pointer, so a transcode, a window or
   another string's text never qualifies), the byte offset of character `p` is
   `p` plus one for every unit at or above 0x80, 0x800 and 0x10000, as the
   storage width allows (`Units::utf8_len`). The count runs in chunks with a
   counter that cannot overflow, so the compiler vectorizes it. A warm string
   holds no lone surrogate (strict encoding would have failed), so the count
   equals the cache byte for byte; astral characters take 4 bytes and a UCS-2
   unit 1 to 3. `search`, `match`, `fullmatch`, `findall`, `finditer`, `count`
   and the scanner all reach it through `view_window`, which wraps
   `text_window`.
2. **Start the count at a per-thread cursor.** A thread keeps one entry:
   the last warm string it located a `pos` in, with that character index and
   its byte offset (`Cursor` in `src/utf8.rs`). A call on the same string
   counts from whichever of the text start and the cursor is nearer, forwards
   or backwards, and then moves the cursor to the new position. A `search(s,
   pos)` loop moves the cursor by one token per call, so a call costs a
   few units, not `pos`. A different string, a cold or windowed view, or no
   entry means a count from the text start (decision 1), which is still
   correct, only slower.
3. **The cursor holds a strong reference to its string.** While it does, the
   string is alive, so its address cannot name a different string and a hit on
   the address is a hit on the same immutable text. That is the whole argument
   for correctness: no content check, fingerprint or generation number is
   needed, and none would be sound, because a string freed and reallocated at
   the same address with the same length and kind passes every check that does
   not read the whole prefix. A weak scheme that cannot hold the string (the
   address record of ADR-0034, decision 6) is safe only because its false
   match merely asks for a cache fill; a wrong byte offset would change an
   answer.
4. **Only strings of at least 16,384 units use the cursor.** Below that, a
   count costs at most 0.45 µs (UCS-1) or 0.75 µs (UCS-2) at the end of the
   string, against 0.15 µs for a call at `pos=0` and 0.04 µs more for the
   cursor lookup, and holding a reference costs more than it saves. The
   threshold also bounds what the cursor can pin per thread to the strings
   where the count matters. `CURSOR_MIN_UNITS` holds it.
5. **Release the reference outside the cell.** Replacing the entry takes the
   old entry out, stores the new one, and only then drops the old one.
   Dropping a `str` subclass instance can run its `__del__`, which may call
   back into a rurex method that takes the same cell; the cell already holds
   a consistent entry by then. `try_with` skips the cursor when the
   thread-local is being destroyed.
6. **A reference dropped while detached is deferred, not lost.** At thread
   exit the thread-local destructor runs after the thread has left the
   interpreter. PyO3 0.30 (`Py::drop`) then queues the pointer in a global,
   mutex-guarded pool and calls no Python API; the next call into rurex from
   any thread, which attaches through PyO3's trampoline, drains it
   (`internal/state.rs`: `AttachGuard::assume` and `do_attach_unchecked`).
   After `Py_Finalize` the same drop only queues, so the string leaks at
   process exit, which is harmless. `tests/test_pos_cursor.py` checks the
   thread case.
7. **Free-threaded builds.** The cell is per thread and holds no pointer into
   the string's buffers, only two integers that are pure functions of the
   immutable units. The units and the cache pointer are read as before
   (acquire load of `utf8`), and one string may carry any number of cursors,
   one per thread. `tests/test_pos_cursor.py` runs eight threads on one string,
   on 3.15 and 3.14t.
8. **The ADR-0034 fill trigger stays.** A repeated whole-tail read of a cold
   string still fills CPython's cache on its second call. What changed is
   what the warm read costs afterwards: a vectorized count (below the
   threshold) or a few units (above it), where it was an O(pos) decode.
   A repeated large-`pos` tail call, which ADR-0034 said trades an O(tail)
   transcode for an O(pos) walk, now trades it for a cursor hit. Explicit-window
   calls still never fill: the warm read is now cheap, but a fill buys such a
   call nothing (a window is already O(window) cold) and leaves a UTF-8
   copy behind.

## Measured effect

Release build, Python 3.15, Apple silicon. "Before" is 2e1a011.

`search(s, 900_000, 900_003)` on a warm 1M-character string:

| text | width | before | after, cursor hit | after, cursor miss |
| --- | --- | --- | --- | --- |
| `"é" * 1M` | UCS-1 | 2380 µs | 0.20 µs | 12.3 µs |
| `"日" * 1M` | UCS-2 | 2359 µs | 0.20 µs | 32.8 µs |
| `"😀" * 1M` | UCS-4 | 2364 µs | 0.20 µs | 102 µs |
| `é` plus `"ba" * 500k` | UCS-1 | 779 µs | 0.20 µs | |

A hit is the second call on a string or a loop step; a miss is a call that
follows a call on another string (two strings in turn), which counts from the
text start. `findall` at the same window: 2359 µs before, 0.18 µs after. The
call at `pos=0` costs 0.08 µs before and after.

Lexer loop, `m = tok.match(s, pos); pos = m.end()` with `\w+|.` over
`unit + "a+ "` repeated, seconds for the whole loop (cold: a fresh string;
warm: its cache filled first):

| unit | characters | `re` | before, cold | before, warm | after, cold | after, warm |
| --- | --- | --- | --- | --- | --- | --- |
| `é` | 20 000 | 0.002 | 0.185 | 0.171 | 0.0035 | 0.0032 |
| `é` | 200 000 | 0.021 | 16.72 | 16.65 | 0.027 | 0.026 |
| `é` | 2 000 000 | 0.206 | not run | not run | 0.270 | 0.269 |
| `日` | 20 000 | 0.002 | 0.164 | 0.166 | 0.0033 | 0.0032 |
| `日` | 200 000 | 0.021 | 16.52 | 16.31 | 0.027 | 0.027 |
| `日` | 2 000 000 | 0.209 | not run | not run | 0.272 | 0.267 |
| `😀` | 20 000 | 0.003 | 0.295 | 0.224 | 0.0035 | 0.0035 |
| `😀` | 200 000 | 0.027 | 21.81 | 21.41 | 0.035 | 0.035 |
| `😀` | 2 000 000 | 0.269 | not run | not run | 0.349 | 0.347 |

Ten times the text now takes 9.9 to 10.3 times the time (200k to 2M, warm
and cold, all widths), and a loop over 2M characters takes 1.3 times what
`re` takes. The "before" rows at 2M were not run: they would take about a
hundred times the 200k rows (nearly half an hour each).

Calls that did not change, 20,000 calls best of 7 (before / after, ns):
ASCII `search` 145.5 / 144.8, at `pos=10` 145.2 / 143.9, at 900,000 181.7 /
184.9; `bytes` `search` 130.4 / 129.0, at 900,000 169.9 / 166.3; a 40-character
warm non-ASCII string `search` 159.1 / 161.7, `search(s, 10, 18)` 173.8 /
162.4, `match(s, 5)` 216.6 / 222.6, first `finditer` item 329.0 / 321.7;
a warm 1M-character string `search` 192.2 / 190.2; a cold 1M-character string
`search(s, 500_000, 500_008)` 219.0 / 222.8.

## Consequences

- AC1 (ticket 09) holds: a `search(s, pos)` loop over a warm non-ASCII `str`
  is linear. ADR-0034's AC2 holds too: after the fill (its second call) the
  cold lexer loop reads a warm string, so it is linear with the same
  constant as the warm loop.
- **Memory and lifetime cost.** The last large warm non-ASCII `str` a thread
  located a `pos` in stays alive, together with its UTF-8 cache, after the
  caller's last reference is gone. It is released when the same thread next
  makes a call that qualifies on another string, when that thread exits (its
  reference is dropped at the next rurex call from any thread, decision 6),
  or never if neither happens. The cost is one string per thread, 16,384 units
  or more (4 bytes per unit in UCS-4, plus up to 4 bytes per character for the
  UTF-8 cache), not a quantity that grows with use. The entry itself is a
  pointer and two integers per thread, and nothing is added per string. A
  `str` subclass instance with a `__del__` or a weak reference sees its
  finalization delayed by the same amount.
- A call that does not use the cursor (an ASCII string, `bytes`, a cold or
  windowed view, a string under the threshold) holds nothing.
- A string of at least 16,384 units is held after a call with `pos > 0`, or
  with an `endpos`, even if the program never calls it again. `pos=0` with no
  `endpos` does not touch the cursor.
- A call nearer the text start than the cursor (a `match(s, 5)` right after a
  `search(s, 999_993)`) counts from the start, not back from the cursor: 0.17 µs
  on a 1M-unit string at any width.
- A call that alternates between large strings counts from the text start each
  time (a miss) and swaps the entry. It costs a cursor miss as the Measured
  effect table shows it (12 to 102 µs per 1M units), never an answer change.
- `endpos` costs a count over the window `[pos, endpos)` on top of the
  scan of that window, so it is proportional to what the call reads.
- Cold strings, ASCII `str` and `bytes` take the same paths as before.

## Alternatives rejected

- **Only the vectorized count (no cursor).** It works for every string with no
  state, and it cut the one-shot cost 190 times on UCS-1 (2380 to 12.3 µs),
  but it is still O(pos) per call: the 200k to 2M lexer loop grew 86 to 89 times for
  10 times the text (0.24 s to 20.7 s on UCS-1), so AC1 failed. It is the
  fallback in decision 2, and the whole mechanism below the threshold.
- **A cursor that holds no reference.** A cached position is a property of one
  string's text. Keyed on the address, a string freed and reallocated at the
  same address, length and kind (the allocator reuses blocks of one size)
  would be read through another string's offset. A fingerprint of the
  neighbourhood of the cursor, or of sampled units, cannot detect a
  difference elsewhere in the prefix. Only reading the prefix does, which is the
  count again.
- **A checkpoint index built on first use (one entry every `k` characters).**
  `str` has no slot to keep it in, so it needs a side table keyed on the
  string, which has the same identity and lifetime problem as the cursor and
  costs O(n/k) memory per indexed string. ADR-0027 rejected the full index
  for the same reasons.
- **Counting from the nearer end of the string.** It is still O(min(`pos`, n -
  `pos`)), so a loop is still quadratic.
- **A lower threshold or none.** Below 16,384 units a count costs about what
  the lookup and the held reference do, and every small `pos > 0` call would
  retain its string.
- **Keep the strong reference only for the duration of a loop.** The library
  cannot see a loop; only the next call shows that one ended.
