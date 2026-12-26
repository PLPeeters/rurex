## Report on task: Document ctypes-style exporters as unsupported during a scan

### Done

- Recorded the issue 16 decision (option 1): documentation only, no
  runtime change. A haystack whose backing memory owner ignores buffer
  exports can resize or free the memory while rurex holds its
  `Py_buffer` export, so it is unsupported during a scan; this includes
  a ctypes array and a memoryview over one.
- `spec/docs/api.md`: named the ctypes-array and memoryview-over-ctypes
  haystack as unsupported in the buffer-pinning paragraph and scoped the
  free-threaded read-inside-allocation guarantee to haystacks whose
  backing memory owner honors exports; named the callable-`repl` vector
  on any build.
- `spec/docs/architecture.md`: qualified the write-race wording to the
  backing memory owner; replaced the unqualified "benign" and "stays
  inside the allocation" claims with the ctypes/memoryview exception for
  both GIL and free-threaded builds; named callable `repl` on any build.
- `src/regex.rs`: updated the `HayKeep::Buffer`, `Export`, and
  `Export::bytes` comments to state the same rule.
- `tests/test_one_shot_bytes_like.py`: added
  `test_ctypes_resize_ignores_the_export_and_a_bytearray_refuses`, a
  parameterized `@needs_borrow` test over a direct ctypes array and a
  memoryview over one that calls `ctypes.resize` from a callable `repl`,
  stops the scan with a sentinel before it can read the moved block, and
  keeps the `bytearray` `BufferError` control; narrowed the module
  docstring's resize guarantee to haystacks whose backing memory owner
  honors exports.
- Follow-up wording pass: qualified the `// SAFETY:` comment on
  `Export::bytes` (`src/regex.rs`) with the same backing-owner
  precondition, made `spec/docs/architecture.md` say "benign in practice"
  rather than "benign" to match `api.md`'s undefined-behavior wording,
  and made `api.md`'s `BufferError` owner list name memoryviews over them
  while excluding a memoryview over a ctypes array.
- Checks: `cargo fmt --check`, `cargo clippy --all-targets -- -D warnings`
  (plain and `--features counters`), `cargo test` (126 passed),
  `pytest tests/test_one_shot_bytes_like.py -k 'ctypes or
  resizing_inside_a_callable'` (5 passed), `make test-all`,
  `make docs-check`, `make docs-report BASE=origin/main`.

### Docs checked

- `spec/docs/api.md:246-250` — `BufferError` on resize while the export
  is held is scoped to haystacks whose backing memory owner honors
  exports (`bytearray`, `array.array`, `mmap`, memoryviews over them),
  excluding a memoryview over a ctypes array — read against
  `src/regex.rs:1051-1055` (`Export`) and the new test.
- `spec/docs/api.md:251-254` — "A haystack whose backing memory owner
  ignores exports is unsupported during a scan: a ctypes array, or a
  memoryview over one, can still be resized while the export is held, so
  the bytes rurex reads can be moved or freed while the call runs" —
  read against `src/regex.rs:1112-1116` (`Export::bytes` SAFETY) and the
  new test `tests/test_one_shot_bytes_like.py:274-307` (both haystack
  kinds).
- `spec/docs/api.md:268-274` — the free-threaded guarantee scoped to a
  haystack whose backing memory owner honors exports; a ctypes array or
  memoryview over one can move or free it from a callable `repl` on any
  build or another thread on a free-threaded build — read against
  `src/regex.rs:955-957` (`HayKeep::Buffer`), `1051-1055` (`Export`), and
  the new test.
- `spec/docs/architecture.md:550-553` — the export prevents a resize or
  free only when the backing memory owner honors exports; a ctypes array
  or memoryview over one does not qualify — read against
  `src/regex.rs:1051-1055` and the new test.
- `spec/docs/architecture.md:567-580` — the write-between-steps race is
  formally undefined behavior and benign in practice only when the
  backing memory owner honors exports; the free-threaded guarantee is
  scoped likewise; a ctypes array or memoryview over one can move or free
  the buffer from a callable `repl` on any build or another thread on a
  free-threaded build — read against `src/regex.rs:1095-1116`
  (`Export::bytes`) and the new test.
- `spec/docs/conventions.md:13` — wrap at 80; `make docs-check` passes.

### Future-task notes

- [open] Issue #16 option 2: detect haystacks whose backing memory owner
  ignores exports (ctypes arrays and memoryviews over them) and copy their
  data instead of borrowing it, so a `ctypes.resize` from a callable `repl`
  or another thread cannot leave a scan reading freed memory. Option 1 here
  only documents them as unsupported; closing #16 should not lose this
  follow-up.
