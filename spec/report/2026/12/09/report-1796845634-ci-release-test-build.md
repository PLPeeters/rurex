## Report on task: Build the CI test extension in release mode

### Done

- `.github/workflows/ci.yml`: the `python` job's "Build extension and run
  tests" step runs `maturin develop --release --features counters`. It ran
  without `--release`, so the suite tested a debug extension while the
  benchmarks, `make build-test`, the abi3 step and the shipped wheel are
  release builds.
- `spec/docs/testing.md`: the description of the `python` job names the
  flag.
- `tests/test_ascii_classes.py`: a comment said that CI tests a debug build;
  it now says what a debug build costs and how to make one.

### Docs checked

- `spec/docs/testing.md:78` — the `python` job builds with `maturin develop
  --release --features counters` — read `.github/workflows/ci.yml` at the
  "Build extension and run tests" step; `Makefile:build-test` runs the same
  command line.
- `spec/docs/dev.md:42` — "`make build` is deliberately a release build" and
  `make build-debug` for debug assertions — unchanged, still true: the CI
  step is not `make build`.

### Dependence on a debug build (checked before the change)

- `rg -n 'debug_assert|overflow-checks|debug_assertions|cfg!\(debug' src
  Cargo.toml tests`: three `debug_assert!` (`src/utf8.rs:push_restored`,
  `src/utf8/simd.rs`, `src/regex.rs`) and no profile setting for overflow
  checks or panic mode (`[profile.release]` sets `opt-level`, `lto`,
  `codegen-units`, `strip` only). Release disables the three assertions in
  the Python suite. The `rust` job's `cargo test` still runs in the debug
  profile and covers `push_restored` and the SIMD transcoder with the
  differential tests in `src/utf8.rs` and `src/utf8/simd.rs`; the assertion
  in `src/regex.rs` (a `str` is a `PyString`) is reached only through
  Python, so it is no longer checked in CI.
- `rg -n -i 'PanicException|should_panic|overflow|debug' tests/*.py
  tests/conftest.py`: no test expects a panic or an arithmetic overflow
  from the extension; the `OverflowError` tests are Python-level argument
  checks.
- The abi3 step and the shipped-configuration step already run
  `maturin build --release`; only the feature set differs from the
  develop step, and cargo keys build artifacts by features, so they do not
  see the develop build.
- Run on 3.14.7 with a release `counters` build: `RUREX_REQUIRE_COUNTERS=1
  pytest tests/ -q` gives 10980 passed and 29 skipped in 12 s; the two
  conformance invocations pass (77 passed and 88 skipped; 3484 passed).
  `tests/test_ascii_classes.py` and `tests/test_whitespace_separators.py`
  take 2 s, against 12 s on a debug build.

### Tooling/process

- [open] The release build links with `lto = "fat"`, so a cold CI cell takes
  longer to build than a debug one; the Rust cache key is per Python
  version. Watch the job time of the first run.
