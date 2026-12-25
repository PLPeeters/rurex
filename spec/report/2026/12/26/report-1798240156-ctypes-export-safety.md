## Report on task: Document ctypes-style exporters as unsupported during a scan

### Done

- Recorded the issue 16 decision (option 1): documentation only, no
  runtime change. A `ctypes`-style exporter that ignores buffer exports
  can resize or free a haystack while rurex holds its `Py_buffer` export,
  so it is unsupported during a scan.
- `spec/docs/api.md`: named the `ctypes`-style exporter as unsupported in
  the buffer-pinning paragraph and qualified the free-threaded paragraph
  so the read-inside-allocation guarantee covers only exporters that
  honor exports; named the callable-`repl` vector on GIL builds.
- `spec/docs/architecture.md`: qualified the write-race sentence to
  exporters that honor exports; replaced the unqualified "benign" and
  "stays inside the allocation" claims with the `ctypes`-style
  exception for both GIL and free-threaded builds.
- `src/regex.rs`: updated the `Export` and `Export::bytes` comments to
  state the same rule.
- `tests/test_one_shot_bytes_like.py`: added
  `test_ctypes_resize_ignores_the_export_and_a_bytearray_refuses`, a
  `@needs_borrow` test that calls `ctypes.resize` from a callable `repl`,
  stops the scan with a sentinel before it can read the moved block, and
  keeps the `bytearray` `BufferError` control.
- Checks: `cargo fmt --check`, `cargo clippy --all-targets -- -D warnings`
  (plain and `--features counters`), `cargo test` (126 passed),
  `pytest tests/test_one_shot_bytes_like.py -k 'ctypes or
  resizing_inside_a_callable'` (4 passed), `make test-all`,
  `make docs-check`, `make docs-report BASE=origin/main`.

### Docs checked

- `spec/docs/api.md:250` — "A ctypes-style exporter that ignores exports
  is unsupported during a scan: holding the export does not stop its
  resize, so the bytes rurex reads can be moved or freed while the call
  runs" — read against `src/regex.rs:1051-1054` (`Export`) and the new
  test `tests/test_one_shot_bytes_like.py:274`.
- `spec/docs/api.md:267` — the free-threaded guarantee limited to
  exporters that honor exports, with `ctypes`-style exporters named as
  able to move or free the buffer from another thread or a callable
  `repl` on a GIL build — read against `src/regex.rs:944-958`
  (`HayKeep::Buffer`) and `tests/test_one_shot_bytes_like.py:247`.
- `spec/docs/architecture.md:566` — the write-between-steps race is
  benign only for exporters that honor exports; `ctypes`-style exporters
  can resize or free the buffer while the export is held (not benign) on
  both build kinds — read against `src/regex.rs:1092-1104`
  (`Export::bytes`) and the two vectors in the issue (`sub` callback and
  free-threaded thread).
- `spec/docs/architecture.md:570` — the read stays inside the allocation
  only for exporters that honor exports; `ctypes.resize` can move or free
  it and the read can touch freed memory — read against
  `src/regex.rs:1051-1054` and `tests/test_one_shot_bytes_like.py:274`.
- `spec/docs/conventions.md:11` — wrap at 80; `tools/check_docs.py`
  passes.
