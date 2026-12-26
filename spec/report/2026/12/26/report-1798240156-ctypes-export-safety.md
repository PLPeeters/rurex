## Report on task: Document ctypes-style exporters as unsupported during a scan

### Done

- Recorded the issue 16 decision (option 1): documentation only, no
  runtime change. A haystack whose backing memory owner ignores buffer
  exports can resize or free the memory while rurex holds its
  `Py_buffer` export, so it is unsupported during a scan; this includes
  a ctypes array and a memoryview over one.
- `spec/docs/api.md`: named the ctypes-array and memoryview-over-ctypes
  haystack as unsupported during a scan, a `Match` read, or (on a
  free-threaded build) a `finditer`/scanner snapshot copy; scoped the
  free-threaded read-inside-allocation guarantee to haystacks whose
  backing memory owner honors exports; named the callable-`repl` vector
  on any build; and added the short-export caveat for `Match` reads and
  snapshots on free-threaded builds.
- `spec/docs/architecture.md`: qualified the write-race wording to the
  backing memory owner; replaced the unqualified "benign" and "stays
  inside the allocation" claims with the ctypes/memoryview exception for
  both GIL and free-threaded builds; named callable `repl` on any build;
  qualified the "export stops a resize" sentence; and noted the same
  short-export exposure in `bytes_like_slice`/`buffer_piece` for `Match`
  reads and in `bytes_like`/`extract_snapshot_hay` for snapshot copies.
- `src/regex.rs`: updated the `HayKeep::Buffer`, `Export`,
  `Export::bytes`, `bytes_like_slice`, `buffer_piece`, `bytes_like`, and
  `extract_snapshot_hay` comments to state the same rule, including the
  free-threaded short-export cases.
- `tests/test_one_shot_bytes_like.py`: added
  `test_ctypes_resize_ignores_the_export`, a parameterized `@needs_borrow`
  test over a direct ctypes array and a memoryview over one that calls
  `ctypes.resize` from a callable `repl` and stops the scan with a
  sentinel before it can read the moved block; the existing bytearray
  `BufferError` test remains the control. Narrowed the module docstring's
  resize guarantee to haystacks whose backing memory owner honors exports.
- Follow-up wording pass: qualified the `// SAFETY:` comment on
  `Export::bytes` (`src/regex.rs`) with the same backing-owner
  precondition, made `spec/docs/architecture.md` say "benign in practice"
  rather than "benign" to match `api.md`'s undefined-behavior wording,
  and made `api.md`'s `BufferError` owner list name memoryviews over them
  while excluding a memoryview over a ctypes array. Removed the duplicated
  bytearray control from the new parameterized test and corrected this
  report's citations.
- Checks: `cargo fmt --check`, `cargo clippy --all-targets -- -D warnings`
  (plain and `--features counters`), `cargo test` (126 passed),
  `pytest tests/test_one_shot_bytes_like.py -k 'ctypes or
  resizing_inside_a_callable'` (5 passed), `make test-all`,
  `make docs-check`, `make docs-report BASE=origin/main`.

### Docs checked

- `spec/docs/api.md:238-243` — a `Match` read holds its own short export;
  on a free-threaded build a concurrent `ctypes.resize` can still move or
  free a ctypes array, or a memoryview over one, during the copy — read
  against `src/match_.rs:287` (`bytes_like_slice`), `src/regex.rs:859-866`
  (`bytes_like_slice` doc), and `src/regex.rs:928-935` (`buffer_piece`
  SAFETY).
- `spec/docs/api.md:249-259` — `BufferError` on resize while the export
  is held is scoped to haystacks whose backing memory owner honors
  exports (`bytearray`, `array.array`, `mmap`, memoryviews over them),
  excluding a memoryview over a ctypes array; an owner that ignores
  exports is unsupported during a scan, a `Match` read, or on a
  free-threaded build a `finditer`/scanner snapshot copy through
  `bytes_like` — read against `src/regex.rs:1061-1065` (`Export`),
  `src/regex.rs:1122-1126` (`Export::bytes` SAFETY),
  `src/regex.rs:818-820` (`bytes_like`), `src/regex.rs:1190-1193`
  (`extract_snapshot_hay`), and the new test.
- `spec/docs/api.md:272-279` — the free-threaded guarantee scoped to a
  haystack whose backing memory owner honors exports; a ctypes array or
  memoryview over one can move or free it from a callable `repl` on any
  build or another thread on a free-threaded build — read against
  `src/regex.rs:965-967` (`HayKeep::Buffer`), `1061-1065` (`Export`), and
  the new test.
- `spec/docs/architecture.md:550-562` — the export prevents a resize or
  free only when the backing memory owner honors exports; a ctypes array
  or memoryview over one does not qualify; the same short-export rule
  applies to `Match` reads through `bytes_like_slice`/`buffer_piece` and
  to free-threaded snapshot copies through `bytes_like`/
  `extract_snapshot_hay` — read against `src/regex.rs:1061-1065`,
  `src/regex.rs:928-935`, `src/regex.rs:818-820`,
  `src/regex.rs:1190-1193`, and the new test
  `tests/test_one_shot_bytes_like.py:276-297` (both haystack kinds).
- `spec/docs/architecture.md:564-566` — "For a haystack whose backing
  memory owner honors exports, the export stops a resize, not a write" —
  read against `src/regex.rs:965-967` and `src/regex.rs:1061-1065`.
- `spec/docs/architecture.md:574-587` — the write-between-steps race is
  formally undefined behavior and benign in practice only when the
  backing memory owner honors exports; the free-threaded guarantee is
  scoped likewise; a ctypes array or memoryview over one can move or free
  the buffer from a callable `repl` on any build or another thread on a
  free-threaded build — read against `src/regex.rs:1105-1126`
  (`Export::bytes`) and the new test.
- `spec/docs/conventions.md:13` — wrap at 80; `make docs-check` passes.

### Future-task notes

- [open] Issue #16 option 2: detect haystacks whose backing memory owner
  ignores exports (ctypes arrays and memoryviews over them) and copy their
  data instead of borrowing it, so a `ctypes.resize` from a callable `repl`
  or another thread cannot leave a scan reading freed memory. Option 1 here
  only documents them as unsupported; closing #16 should not lose this
  follow-up.
