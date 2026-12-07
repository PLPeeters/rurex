## Report on task: Per-thread engine cache that keeps hitting with many rotating patterns

### Task (archived from .scratch/issues/05-lru-engine-cache.md)

**What to build:** A program that rotates through more than four compiled patterns on the same thread keeps each pattern's engine and lazy-DFA cache warm. Today the per-thread cache has 4 slots with round-robin eviction. When 5 or more patterns cycle, every call misses: it clones the engine and rebuilds the lazy DFA from cold.

Measured with Unicode `\w` patterns: 50.7 µs per `search` with 5 rotating patterns, and 233 ns with 4. `re` takes 750 ns in both cases. Lexers, routers, and validators with many patterns are common. The anchored `fullmatch` variant uses a slot of its own, so the effective limit is lower than 4.

Use LRU eviction, or an equivalent policy that keeps hitting under cyclic access, with a slot count that is larger but still bounded. Keep the properties that ADR-0017 and ADR-0019 established: each thread has its own engine clone and capture scratch, no lock is taken on the hot path, and slots are keyed by pattern ids that are never reused.

**Alternative to evaluate first:** per-pattern thread-local storage, for example `thread_local::ThreadLocal` stored in the pattern. Each pattern owns one lock-free slot per thread, so its working state is freed when Python frees the pattern, and no eviction policy is necessary. Before you choose a design, compare this alternative with LRU on these points:

- Hot-path cost: the `ThreadLocal::get` lookup compared with the current thread-local table lookup, measured with 1 pattern and with 8 rotating patterns.
- Free-threaded scaling: the pattern pyclass must stay `frozen` (ADR-0019 measured a 2.5× cost at four workers for a mutable pyclass).
- Memory: the storage is not bounded across patterns × threads, and a thread that exits keeps its slot until the pattern is freed. State whether this is acceptable, or which cap is necessary.
- Dependency: `thread_local` is a new crate. Use `evaluate-dependencies` and get user approval before you add it.

Record the comparison and the decision in the ADR (AC5). If the decision is to use per-pattern storage, ask the user to confirm the change to AC3 before you implement it.

**Blocked by:** None (can start immediately).

**Status:** done

- [x] AC1: Rotating through 8 Unicode-class patterns costs about the same per `search` as using 1 pattern; the 200× drop is gone.
- [x] AC2: The cost per call with 1 to 4 patterns does not get worse; a single-pattern microbenchmark proves this.
- [x] AC3: The engine-cache storage stays bounded per pattern (at most 4 lazy-DFA cache bundles per engine, plus a per-thread fallback table of at most 16 bundles), and dropping a pattern frees its slot bundles at once; its busy-path copies in per-thread tables age out through LRU eviction or at thread exit. (Changed 2026-11-27 with owner approval: per-pattern lock-free cache handoff, variant E4, replaces the per-thread LRU.)
- [x] AC4: A free-threaded build still scales across threads, as ADR-0019 measured.
- [x] AC5: Record the chosen design (slot count and eviction policy, or per-pattern storage) as an ADR update. Include the measured comparison with the per-pattern thread-local alternative.

### Done

- Replaced the per-thread 4-slot round-robin table of cloned
  `regex::Regex` engines with a per-pattern lock-free cache handoff
  (`src/engine_cache.rs`, ADR-0029). Each engine is a
  `regex_automata::meta::Regex` with 4 cache-line-padded `AtomicPtr`
  slots. Each slot holds a `meta::Cache` plus capture scratch. When all
  4 slots are busy, a call borrows from a bounded per-thread LRU-16 table.
- Compared five designs before the choice: HEAD, LRU 16, per-pattern
  `thread_local`, handoff with 1 slot, and handoff with 4 slots. The owner
  rejected LRU 16 because it still has the cliff above 16 engine ids. The
  owner's app has 20+ patterns spread over `asyncio.to_thread` workers.
- `fullmatch` and start-anchored engines are lazy `OnceLock<Box<Engine>>`.
- The review found that a `#[repr(align(128))]` field inside a pyclass is
  misaligned in CPython's allocator. Fixed with a `Box`. Compile-time
  `align_of <= 16` guards now protect every pyclass.
- The review found that a nested busy-path `with` panicked. Fixed: the
  bundle is lent out of the table. A nesting regression goes to depth 32.
- Results with uni8: 48 µs to 229 ns. Results with uni32: 29 µs to
  232 ns. The 24-pattern thread-pool app case: 2.6 µs to 232 ns (GIL),
  and 7.6 µs to 484 ns (3.14t). Free-threaded `is_match` scaling at
  4 workers did not change. The development machine was macOS M2 Pro,
  unpinned.
- Re-measured after the rebase, parent commit against this one in one
  session (Python 3.14.7 with the GIL; development machine, relative
  figures, not `docs/benchmarks.md`): Unicode `\w` `search`, ns per call,
  5 rotating patterns 35,806 -> 452, 8 patterns 35,834 -> 452, 32 patterns
  35,901 -> 464, 4 patterns 513 -> 497, 1 pattern 883 -> 934 (`re` 405 to
  1,276). Python 3.14.2 free-threaded: 5 patterns 35,809 -> 471, 32
  patterns 35,936 -> 478; `is_match` on one shared pattern, slowest worker
  (median of 9): 1 worker 56-62 -> 49-55 ns, 4 workers 531-564 ->
  503-854 ns (minimum 418-470 -> 439-555), which is within the noise of
  those runs.
- AC2 note: 1 pattern is within noise. 4 rotating Unicode patterns cost
  8% more (142 to 153 ns), because of the atomic take and put. The owner
  accepted this when E4 was chosen.
- Rebased onto the merged group-read work (ADR numbers shifted: this
  record is ADR-0029). Every engine, including the start-anchored one,
  now comes from `Engine::new`, so the start-anchored build no longer
  restates the builder settings, and a failed build is an error rather
  than a panic. `Engine::new` itself restates the settings of
  `regex::RegexBuilder`; a Rust test (`engine_agrees_with_the_regex_crate`)
  compares both over eight patterns and 32 flag sets (acceptance, error
  text, matches). The guards no longer use `expect`: `Held` owns a raw
  slot pointer, `Lent` a `ManuallyDrop`, and the table's victim search is
  a loop.
- The `caches` work counter (ADR-0028, revised) counts search-state
  bundles built. `test_rotating_patterns_build_each_cache_once` asserts 40
  patterns rotated through three rounds build 40 bundles in the first
  call and none in the second: the work the old four-entry table repeated
  on every call. No test asserts a time.
- Checks: fmt, clippy -D warnings, 60 Rust tests, pytest 2735 passed on
  GIL 3.15 and on 3.14t, and debug-build thread tests without an
  alignment abort. The conformance failure counts are the same as HEAD.

### Spec/ADR amendments

- [acted] ADR-0029 added. ADR-0017, ADR-0019 and ADR-0026 point to it.
  `architecture.md` and `index.md` are updated.

### Future-task notes

- [open] All numbers come from the development machine. The benchmark
  host cannot be reproduced from here. Re-measure on it before a
  publication cites the ADR-0029 figures.
- [open] Each engine is now a `meta::Regex`. The start-anchored search
  can use the main engine with `Anchored::Yes`. That removes the second
  compiled program per pattern, and it changes ADR-0026 decision 1.
- [open] On free-threaded builds, a `search` that builds a `Match` does
  not scale at 4 workers on any variant, HEAD included (250 to 1450 ns).
  The cause is `Match` creation or refcounts on the shared pattern, not
  the engine cache.
- [open] With 4 workers on the same 4 shared patterns, free-threaded
  `uni4` is probably 10-20% slower than HEAD, because of coherence
  traffic on the shared slots. The data is noisy.

### Tooling/process

- [open] Shared hot atomics need cache-line padding (128 bytes). Without
  padding, 4 slots cost 4 times as much at 4 workers (181 ns against
  44 ns).
- [open] A pyclass must not need an alignment of more than 16 bytes.
  Put over-aligned state behind a `Box`. The `const` guards enforce this.
- [open] On a GIL build, the busy path is reached only when calls
  overlap. For that, a haystack needs at least `GIL_RELEASE_MIN_HAY`
  (4 KiB) so that the call releases the GIL.
- [open] Benchmark free-threaded scaling with threads made once per
  process. Report the slowest worker, with min over rounds.
