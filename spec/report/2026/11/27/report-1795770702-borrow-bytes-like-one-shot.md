## Report on task: Borrow bytes-like haystacks in one-shot methods instead of copying them

### Task (archived from .scratch/issues/06-borrow-bytes-like-one-shot.md)

**What to build:** One-shot methods (`search`, `match`, `fullmatch`,
`findall`, `split`, `sub`, `count`, `is_match`, and their module-level
forms) read a `bytearray`, `memoryview`, or other bytes-like haystack in
place, for the duration of the call. Today they copy the whole input on
every call, so a loop like `p.match(buf, pos)` over a bytearray is
quadratic. `re` reads the buffer in place.

`finditer` and the scanners keep their current behavior: they take one
snapshot when they are created, as `api.md` documents.

**Status:** done

- [x] AC1: A `p.match(bytearray_haystack, pos)` loop scales linearly.
- [x] AC2: Results are identical to `re` for every bytes-like type the API accepts.
- [x] AC3: The buffer is held for the whole call, including any time the GIL is released, so a resize from another thread cannot cause a read after free. A test covers this, or the reason a test is not possible is recorded.
- [x] AC4: `api.md` is updated: one-shot methods no longer copy bytes-like inputs.

### Done

- `extract_hay` (`src/regex.rs`) now exports the haystack's buffer
  (`pyo3::buffer::PyUntypedBuffer`, `PyBUF_FULL_RO`) and keeps it in a new
  `HayKeep::Buffer` variant until the call returns. Every one-shot method
  reaches it through `extract_hay`, as do `RegexSet.is_match`/`matches`.
  While the export lives, an exporter that honors exports raises
  `BufferError` on a resize (`ctypes.resize` does not).
- Review fix, GIL rule: the export stops a resize, not a write, and a
  GIL-free scan over a writable buffer would race with another Python
  thread writing it (new on GIL builds: the input used to be copied, and
  `re` never releases the GIL). `HayKeep::detachable` is true for `str`,
  `bytes`, copies and a memoryview whose `.obj` is a `bytes` instance (an
  allowlist; a read-only export can sit over writable memory: an
  `ACCESS_READ` mmap, a read-only NumPy view, `toreadonly()` of a
  bytearray, a PEP 688 exporter of a read-only view of a bytearray).
  `maybe_detach` takes it as a new argument at every site, and
  `RegexSet.is_match`/`matches` use a local `scan` helper. A writable
  buffer is scanned with the thread attached. Free-threaded builds keep
  the remaining race with concurrent writers (user decision; same as
  `re` there), documented in `api.md`, `architecture.md`, ADR-0029 and
  the `buffer_bytes` SAFETY comment. The free-threaded race is formally
  UB and does not read out of bounds in practice, because the export
  blocks the resize.
- A buffer that is not C-contiguous (strided memoryview) or whose export
  fails goes to the previous `bytes_like` copy, which keeps the logical
  bytes and `re`'s `TypeError` messages unchanged.
- `finditer`/scanners call the new `extract_snapshot_hay`, which always
  copies (`HayKeep::Bytes { copied: true }`), so their snapshot behavior
  is unchanged. The scanners reach it through `finditer_from`.
- The abi3 build (`feature = "abi3"`, 3.10 floor) has no `Py_buffer`, so
  `HayKeep::Buffer` is compiled out and it copies, as before. Checked
  with `cargo clippy --features abi3` and an abi3 release build that ran
  the parity tests.
- One new `unsafe`: `buffer_bytes` (`slice::from_raw_parts` over the held
  export), recorded in ADR-0029 and the architecture safety section.
- Tests: `tests/test_one_shot_bytes_like.py` (78 tests). Parity with `re`
  over 13 haystack kinds (bytes, bytes subclass, bytearray, memoryviews of
  bytes/bytearray/an offset slice/cast `h`/2-D, `array` `b`/`B`/`h`/`i`,
  mmap) at 84 bytes and 33 KB (past the 4 KB GIL-release threshold), with
  `pos`/`endpos` windows, for every method and module function; scaling;
  export held inside a callable `repl` (BufferError, like `re`); export
  released after every method, after errors. GIL rule: a spinner thread
  stamps the clock while the main thread scans 8 MB (`count`, every byte
  a match, 0.18 s): the longest stall is 97% of the call for a bytearray,
  a memoryview of one, its `toreadonly()` view, an `array`, an
  `ACCESS_READ` mmap and a PEP 688 exporter of a read-only bytearray view,
  and 0.1% for `bytes` and a memoryview of `bytes` (limit 50%); the same
  for `RegexSet.matches` (patterns `a` and `zz`, 48 MB, 0.33 s: 98%
  against 0.1%). The export held across a GIL-free scan is checked with a
  memoryview of `bytes`: `release()` from the main thread raises
  `BufferError` during the scan. A PEP 688 exporter (Python 3.12+) shows
  the export live inside a callable `repl` and gone after the call. A resize-from-another-thread test
  (BufferError during the scan) runs only on a free-threaded build, since
  on a GIL build no thread runs during a scan of a writable buffer. The
  AC1 test and the other export tests skip on the abi3 build
  (`support.borrows_bytes_like`, a behavioral probe). Against the first
  version of this change (always detach), the five GIL-rule tests fail;
  against the pre-ticket build the AC1, callable-repl and failure-path
  tests fail.
- Timing (release build, macOS arm64, development machine, best of 5),
  `p.match(bytearray, pos)` loop of 1,500 steps:

  | haystack | before | after | `re` |
  |---------:|-------:|------:|-----:|
  | 30 KB | 1.69 ms | 0.231 ms | 0.196 ms |
  | 300 KB | 8.59 ms | 0.237 ms | 0.196 ms |
  | 3 MB | 72.4 ms | 0.237 ms | 0.197 ms |
  | 30 MB | 845 ms | 0.235 ms | 0.194 ms |

  After the GIL-rule fix the loop reads 0.242, 0.239, 0.238 and 0.242 ms
  (`match` runs a per-step anchored scan that never releases the GIL, so
  the rule does not touch it).

  Single calls over a 30 MB bytearray are unchanged or slightly better
  (`search` 1.46 -> 0.89 ms, `sub` 111 -> 113 ms, `findall` 527 -> 479 ms;
  `re`: 8.6, 410, 778 ms).

### Spec/ADR amendments

- [acted] New `spec/docs/adr/0029-borrow-bytes-like-one-shot.md`,
  cataloged in `spec/docs/index.md`.
- [acted] `spec/docs/api.md`: one-shot methods read in place and hold the
  buffer for the call (`BufferError` on resize, writes not blocked); the
  non-contiguous memoryview and abi3 copy cases are stated.
- [acted] `spec/docs/architecture.md`: the borrow path, its fallbacks, and
  the new `unsafe` in "Memory and safety".

### Future-task notes

- [open] No free-threaded venv (`.venv-t`) existed on the development
  machine, so `test_resize_from_another_thread_during_a_scan_is_refused`
  (free-threaded only) has never run, and no test ran there. The test
  waits up to 1 s for the call to report once a resize succeeds after a
  refusal (the export is released just before the worker sets its flag) and
  fails if no resize was ever refused; its 8 MB all-match scan takes
  0.1 to 0.4 s. Run it on 3.14t/3.15t before relying on it.
- [open] A strided memoryview haystack still copies per call, so a match
  loop over one stays quadratic (see the open note in
  `report-1795731991-group-bytes-like-no-copy.md`).

### Tooling/process

- [open] `make test-all` stops at `test-conformance` on Python 3.15 with the
  same 3 + 9 failures as before this change (see the engine-cache and
  group-bytes-like reports). `tests/` itself: 2,804 passed, 4 skipped,
  2 xfailed.
