## Report on task: `Match.group()` on a bytes-like haystack without copying the whole buffer

### Task (archived from .scratch/issues/04-group-on-bytes-like-without-copy.md)

**What to build:** When the haystack is a `bytearray`, `memoryview`,
`array.array`, or another bytes-like object, `Match.group()`, `groups()`,
`groupdict()`, `__getitem__`, and `expand()` copy only the slice they
return. Today each call converts the whole haystack to `bytes` first, so
reading groups across a `finditer` is quadratic: 50 K matches over a
bytearray take 267 ms in rurex and 8 ms in `re`.

This ticket introduces a reusable way to read a slice of a bytes-like
object through the buffer protocol. Ticket 06 reuses it.

The visible results do not change: the returned values are plain `bytes`,
and `Match.string` is still the original object.

**Status:** done

- [x] AC1: `[m.group() for m in pb.finditer(bytearray_haystack)]` scales linearly.
- [x] AC2: Group values are identical to `re` for `bytearray`, `memoryview` (including non-contiguous and multi-byte item formats, if `re` accepts them), `array.array`, and `bytes` subclasses.
- [x] AC3: A haystack that was mutated or resized after the match behaves the same as before this change, with no crash and no out-of-bounds read. A test documents the chosen behavior.

### Done

- `Match::group_value` (`src/match_.rs`) owns every group read
  (`group`, `groups`, `groupdict`, `__getitem__`, `expand`, `__repr__`).
  Its non-`bytes` bytes-like branch no longer calls `bytes_like()`
  (`bytes(obj)` of the whole haystack). It calls the new
  `crate::regex::bytes_like_slice(py, obj, start, end)`.
- `bytes_like_slice` takes `PyMemoryView_FromObject`, `cast("B")`, a
  slice, and `tobytes()`. It does not use `PyBuffer`/`Py_buffer`: they
  are stable-ABI only from 3.11, and the abi3 wheel targets 3.10
  (ADR-0005).
- CPython bounds-checks the slice at call time, so a shrunk bytearray
  gives the clamped, possibly empty piece. Nothing outside the buffer is
  read.
- A group read on a released memoryview now raises `re`'s
  `TypeError("expected string or bytes-like object, got 'memoryview'")`
  instead of `TypeError("invalid piece")`. The message comes from one
  shared `not_bytes_like` helper in `src/regex.rs`.
- A view that refuses `cast("B")` (strided, or N-D with a zero-length
  axis) falls back to `tobytes()` of the whole view plus a clamp, which is
  the previous behavior. A `bytes` subclass is sliced in place.
- Tests: `tests/test_match_bytes_like.py` (47 tests). AC1 compares
  20 K and 200 K matches over a bytearray (fails at 62.8x on the old
  code, threshold 30x). AC2 compares every `Match` read with `re` over
  12 haystack kinds. AC3 pins 8 mutation cases against `re`, plus
  memoryview and array resize cases. All except the scaling test pass on
  the old code.
- Timing (release build, macOS arm64, development machine, best of 5),
  `[m.group() for m in finditer(bytearray(b"ab " * N))]`:

  | matches | before | after | `re` |
  |--------:|-------:|------:|-----:|
  | 12,500 | 15.7 ms | 4.7 ms | 1.6 ms |
  | 25,000 | 41.4 ms | 9.5 ms | 3.3 ms |
  | 50,000 | 145 ms | 18.9 ms | 6.2 ms |

  The remaining gap is per-group Python call machinery (about 0.38 µs).

### Spec/ADR amendments

- [acted] `spec/docs/architecture.md`: the per-match paragraph describes
  the `bytes_like_slice` read and the strided-view fallback.
- [acted] `spec/docs/api.md`: the Bytes mode paragraph says `Match` reads
  copy only their slice and see the current contents, clamped.
- [acted] No ADR: the only alternative (raw `Py_buffer`) is ruled out by
  the abi3 decision in ADR-0005.

### Future-task notes

- [acted] Ticket 06 can reuse `bytes_like_slice` for piece reads. A
  whole-buffer borrow needs its own helper, because the abi3-py310 build
  has no `Py_buffer` accessor (it needs
  `cfg(any(not(Py_LIMITED_API), Py_3_11))` or another approach).
  Ticket 06 (ADR-0029) borrows through `PyUntypedBuffer` under
  `cfg(not(feature = "abi3"))` and copies in the abi3 build;
  `bytes_like_slice` stays the piece reader, since a memoryview gives no
  pointer to scan.
- [needs-decision] rurex accepts a non-contiguous memoryview haystack
  (logical C-order bytes) where `re` raises `TypeError`. This existing
  behavior is pinned by `test_non_contiguous_memoryview_is_still_read`
  but `spec/docs/api.md` does not list it as a difference from `re`.
  Decide: document it, or reject such views. (Ticket 06 documented the
  copy in `api.md` and kept the behavior; the owner has not decided.)
- [open] A group read on a strided memoryview still flattens the whole
  view per call, so reading groups across a `finditer` over one stays
  quadratic. It is reachable only because of the previous item.

### Tooling/process

- [open] `make check` stops at `test-conformance` on Python 3.15. There
  are 12 failures before and after this change: 3 in
  `tests/cpython/vendored_test_re.py` (`sre_compile`, `sre_constants`,
  `sre_parse` are gone in 3.15) and 9 in the rustregex/divergences
  suites (`word-boundary/nb9`, `nb21`, `nb23`, `nb29`, `nb31`, `nb33`,
  `nb37`, `regression/i969`, `anchor-end-string-only`). Until they are
  triaged, run those suites by hand and compare counts with `HEAD`.
- [open] A scaling test for a quadratic-copy fix must size the haystack
  past the CPU cache (about 60 KB vs 600 KB or more). At 6 KB the copy
  stays in cache and the test passes on the quadratic code.
