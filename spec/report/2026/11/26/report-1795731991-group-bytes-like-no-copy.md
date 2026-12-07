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
- `bytes_like_slice` reads the piece in one of two ways. The default
  (non-abi3) build exports the buffer with `PyObject_GetBuffer` and
  `PyBUF_SIMPLE`, makes the `bytes` with `PyBytes_FromStringAndSize` over
  the clamped range, and releases the export (`buffer_piece`). The abi3
  build cannot do that: `Py_buffer` is stable-ABI only from 3.11 and the
  abi3 wheel targets 3.10 (ADR-0005). It, and any object that refuses the
  simple export (a strided memoryview, a non-buffer, a released view),
  take `PyMemoryView_FromObject`, `cast("B")`, a slice, and `tobytes()`.
- CPython bounds-checks the slice at call time, so a shrunk bytearray
  gives the clamped, possibly empty piece. Nothing outside the buffer is
  read.
- A group read on a released memoryview now raises `re`'s
  `TypeError("expected string or bytes-like object, got 'memoryview'")`
  instead of `TypeError("invalid piece")`. The message comes from one
  shared `not_bytes_like` helper in `src/regex.rs`, which drops the
  `, got '<type>'` suffix on Python 3.10, as `re` does (the suffix first
  appears in 3.11).
- A view that refuses `cast("B")` (strided; on the abi3 build also an N-D
  view with a zero-length axis, which the non-abi3 build reads directly as
  an empty export) falls back to `tobytes()` of the whole view plus a
  clamp, which is the previous behavior. A `bytes` subclass is sliced in place.
- Tests: `tests/test_match_bytes_like.py`. AC1 reads `group()`,
  `groups()` and `expand()` for 20 K matches over a bytearray, a
  memoryview and an array, and asserts the new `copied` work counter
  (ADR-0028) equals the sum of the group lengths (the old code counts about
  1.2 billion against 40,000); a strided memoryview counts its whole
  view. AC2 compares every `Match` read with `re` over
  12 haystack kinds (before 3.12, `re.Match.expand` fails on a memoryview
  or array, so the oracle expands over a `bytes` copy there). AC3 pins 8
  mutation cases against `re`, plus memoryview and array resize cases. All except the counter tests pass on
  the old code.
- Timing (release build, macOS arm64, development machine, best of 5),
  `[m.group() for m in finditer(bytearray(b"ab " * N))]`, as first
  measured with the memoryview chain only:

  | matches | before | memoryview chain | `re` |
  |--------:|-------:|-----------------:|-----:|
  | 12,500 | 15.7 ms | 4.7 ms | 1.6 ms |
  | 25,000 | 41.4 ms | 9.5 ms | 3.3 ms |
  | 50,000 | 145 ms | 18.9 ms | 6.2 ms |

  The remaining gap was the four Python calls per read (about 0.29 µs).
  Reading through `Py_buffer` removes them. Group reads only (50 K `\w+`
  matches built first, then `[m.group() for m in ms]`, best of 7, Python
  3.14 free-threaded, non-abi3 release build, one session):

  | haystack | `re` | rurex, memoryview chain | rurex, `Py_buffer` |
  |----------|-----:|------------------------:|-------------------:|
  | `bytes` | 2.31 ms | 2.19 ms | 2.00 ms |
  | `bytearray` | 2.26 ms | 15.71 ms | 2.46 ms |
  | `memoryview` | 1.81 ms | 13.53 ms | 2.18 ms |
  | `array.array` | 1.79 ms | 15.24 ms | 2.05 ms |

  The bytes-like rows are 1.23x, 1.09x and 1.03x the `bytes` row. The full
  `finditer` plus `group()` loop over 50 K bytearray matches measures 20.3
  ms with the memoryview chain and 7.1 ms with `Py_buffer` (`re` 5.4 ms) in
  the same session.

### Spec/ADR amendments

- [acted] `spec/docs/architecture.md`: the per-match paragraph describes
  the `bytes_like_slice` read and the strided-view fallback.
- [acted] `spec/docs/api.md`: the Bytes mode paragraph says `Match` reads
  copy only their slice and see the current contents, clamped.
- [acted] `spec/docs/adr/0028-work-counters-test-hook.md` and
  `spec/docs/testing.md`: the `copied` counter joins the list of work
  counters.
- [acted] No new ADR: the abi3 decision in ADR-0005 already fixes the
  split. Non-abi3 builds use `Py_buffer`; the abi3 build keeps the
  memoryview chain.

### Future-task notes

- [acted] Ticket 06 can reuse `bytes_like_slice` for piece reads. A
  whole-buffer borrow needs its own helper, because the abi3-py310 build
  has no `Py_buffer` accessor (it needs
  `cfg(any(not(Py_LIMITED_API), Py_3_11))` or another approach).
  Ticket 06 (ADR-0030) borrows through `Export` (`PyBUF_SIMPLE`, shared with `buffer_piece`) under
  `cfg(not(feature = "abi3"))` and copies in the abi3 build;
  `bytes_like_slice` stays the piece reader, since a memoryview gives no
  pointer to scan.
- [acted] rurex accepts a non-contiguous memoryview haystack
  (logical C-order bytes) where `re` raises `TypeError`. This existing
  behavior is pinned by `test_non_contiguous_memoryview_is_still_read`.
  Decided: keep it and document it; `spec/docs/api.md` (Bytes mode) now
  lists it as a difference from `re`.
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
- [acted] The wall-clock scaling test is replaced by a `copied` counter
  assertion, which does not depend on haystack size or cache.
- [acted] CI never compiled the abi3 route, which is the only build that
  uses the memoryview read. The `rust` job now runs `cargo clippy
  --all-targets --features abi3`, and the 3.10 `python` cell builds an
  abi3 wheel with `counters`, installs it and runs
  `tests/test_match_bytes_like.py` and `tests/test_buffers.py`.
