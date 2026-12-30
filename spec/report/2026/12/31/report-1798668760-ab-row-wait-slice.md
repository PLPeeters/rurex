## Report on task: Bound the benchmark row wait so a pending interrupt is noticed

### Done

- Added `ROW_WAIT_SLICE_S = 0.1` to `benchmarks/ab.py` and replaced the
  untimed `concurrent.futures.as_completed` wait in `run_at_once` with
  `concurrent.futures.wait` calls bounded by that slice, keeping the
  `FIRST_COMPLETED` behavior and the existing stop and shutdown path.
- Kept `tests/test_bench_harness.py` and fake workers unchanged; the
  `[ctrl-c]` test remains the regression coverage for prompt interruption.
- Ran the `[ctrl-c]` test 300 times without a failure, then `make check`,
  `python -c "import rurex"`, and `make docs-report`.
- Checked that the interrupt and row-printing claims in `spec/docs/dev.md`
  remain accurate with the bounded wait.

### Docs checked

- `spec/docs/dev.md:256` — "A run that fails, or that Ctrl-C interrupts,
  kills its open workers at once" — verified with
  `benchmarks/ab.py:run_at_once` and `benchmarks/ab.py:OpenSides`: a pending
  signal is now noticed within one `ROW_WAIT_SLICE_S` slice and calls
  `stop`, which kills the open workers.
- `spec/docs/dev.md:435` — single-threaded rows run at once via
  `ab.py:run_at_once` — verified by reading `benchmarks/ab.py:run_at_once`
  and `benchmarks/ab.py:run_matrix`; the bounded wait keeps the same row
  scheduling.
- `spec/docs/dev.md:441` — rows are printed as they finish and stored in
  matrix order — verified by the existing
  `test_rows_keep_matrix_order_and_print_as_they_finish` test and the
  `finish` callback order in `benchmarks/ab.py:run_at_once`.

### Future-task notes

- The `[ctrl-c]` regression test still detects a return to an untimed wait
  probabilistically, relying on the current slow pair accounting to see
  the signal before the 5000-pair cap. If that accounting becomes much
  faster, add an explicit synchronization point before the wait.

### Tooling/process

- `make check` already runs `make test-all`, so the final check needs
  `make check`, `python -c "import rurex"`, and `make docs-report` after the
  report is written rather than running `make test-all` twice.
