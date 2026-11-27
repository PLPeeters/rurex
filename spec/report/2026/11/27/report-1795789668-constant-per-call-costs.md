## Report on task: Remove small fixed per-call costs

### Task (archived from .scratch/issues/08-constant-per-call-costs.md)

**What to build:** These fixes remove overheads that do not depend on input size but are paid on every call:
- `RegexSet.is_match` and `RegexSet.matches` release the GIL only above the size threshold that `Pattern` already uses. Today they release it on every call, which ADR-0014 found harmful under contention.
- The module cache's per-thread last-hit slot reuses its pattern buffer. Today, when two module-level patterns alternate, each shared-cache hit allocates a new copy of the pattern.
- Parsed replacement templates are cached for the module-level `sub`/`subn` and for `Match.expand`, as `re` caches them. Today the template is parsed again on every call.

**Blocked by:** None (can start immediately).

**Status:** done

- [x] AC1: `RegexSet` on short haystacks does not release the GIL, and on large haystacks it still does.
- [x] AC2: Module-level calls that alternate between two patterns do not allocate in the cache-hit path.
- [x] AC3: A repeated `rurex.sub(pattern, template, s)` and a repeated `m.expand(template)` do not parse the template again. The cache is bounded, and template errors are still raised identically to `re`.
- [x] AC4: Microbenchmarks show no regression for any single-pattern path.

### Done

- `src/regexset.rs`: `is_match` and `matches` call `regex::maybe_detach`
  with the haystack length, replacing the private always-detach `scan`
  helper. `maybe_detach` became `pub(crate)`. Set scans therefore release
  the GIL from 4 KB up and never over a writable buffer.
- `src/lib.rs`: `LastHit` is always present and owns a `CacheKey`. A front
  miss runs `LastHit::stage`, which clears and refills the key buffer, and
  the shared cache is looked up with that key; a hit keeps it. Alternating
  between two cached patterns allocates nothing. A real compile still
  builds one owned key.
- `src/template.rs`: `Parsed` (template, its bytes, the pre-expanded
  literal replacement) and `Cache`, a 16-entry FIFO (`MAX_CACHED`) with
  `get_or_parse`. A template that fails to parse is not cached.
- `src/regex.rs`: `Regex` holds `templates: Mutex<template::Cache>`;
  `Regex::template` reads it, and recovers a poisoned lock because an
  insert is one push. `substitute` and `src/match_.rs` `Match.expand` both
  parse through it, so `sub`, `subn`, `Pattern.sub` and `Match.expand`
  share one cache, and module-level calls inherit it through the module
  pattern cache.
- The stash from an interrupted earlier run was applied on top of tickets
  07 and 09. Two conflicts (the `Hay::Text` arity in `substitute` and in
  `RegexSet.is_match`) were resolved by keeping HEAD's shape and the
  stash's changes.
- Docs: new ADR-0036; `index.md`, `architecture.md` and `api.md` updated.
  The `[open]` item in `report-1792259247-gil-release-threshold.md` about
  `RegexSet` detaching unconditionally is marked `[acted]`.

### Evidence per acceptance criterion

- AC1: `tests/test_per_call_costs.py` has four tests (`str` and `bytes`,
  `is_match` and `matches`) that a short-haystack set call keeps the GIL,
  using a spinner thread and a long switch interval. All four fail against
  a build of the previous HEAD and pass now. A probe test shows a 12 KB set
  scan still releases the GIL, and `tests/test_one_shot_bytes_like.py`
  `test_gil_handling_of_a_regex_set_scan` covers large bytes and bytearray
  haystacks. Rust tests pin the gate: `a_scan_releases_the_gil_only_from_the_threshold_up`
  and `a_scan_over_writable_memory_keeps_the_gil_at_any_size`.
- AC2: the Rust test `alternating_module_patterns_do_not_allocate_on_a_cache_hit`
  counts per-thread allocations with a test-only global allocator and
  asserts 0 over eight alternating hits, and that the hits are the same
  objects as the first compiles.
- AC3: four Rust tests in `src/template.rs` cover no re-parse, the kept
  literal, the bound (oldest dropped first) and no caching of errors.
  `a_pattern_parses_a_template_once_and_not_for_another_pattern` in
  `src/regex.rs` checks `Regex::template` returns the same `Arc` for the
  same bytes and a different one for another template or pattern; it fails
  when `Regex::template` is replaced by a direct `template::parse`. Python
  tests compare 9 str and 4 bytes bad templates through `sub`, `subn` and
  `expand` with `re` (class kind, `msg`, `pos`, `lineno`, `colno`), on the
  first and on the repeated call, and check results past the cache bound
  and per-pattern resolution. No Python test observes a re-parse; that
  rests on the Rust tests and the timings below.
- AC4: see the table. Single-pattern paths are within 1% of the previous
  HEAD.

### Measurements

Indicative only: measured on a development laptop (Apple silicon, Python
3.15), not on the benchmark host `regexus`, so none of it is publishable.
Two release wheels (previous HEAD 03a8d66, and this working tree) ran in
alternating fresh processes, 7 pairs; each cell is the median of min-of-9
rounds, in ns per call. The microbenchmark script was a throwaway outside
the repository.

| path | before | after | ratio |
| --- | ---: | ---: | ---: |
| `search`, ASCII | 295.5 | 297.4 | 1.006 |
| `search`, non-ASCII | 305.2 | 305.7 | 1.002 |
| `search`, bytes | 292.1 | 294.5 | 1.008 |
| `match` | 111.8 | 112.3 | 1.005 |
| `fullmatch` | 187.3 | 188.9 | 1.009 |
| `is_match` | 133.6 | 134.2 | 1.005 |
| `findall` | 401.7 | 397.2 | 0.989 |
| module `search`, one pattern | 310.2 | 309.9 | 0.999 |
| `Pattern.sub`, callable | 539.2 | 523.8 | 0.972 |
| `Pattern.sub`, group template | 457.5 | 407.7 | 0.891 |
| `Pattern.sub`, literal | 241.1 | 183.8 | 0.762 |
| `Match.expand` | 213.6 | 189.7 | 0.888 |
| module `sub`, literal | 259.5 | 200.1 | 0.771 |
| module `sub`, group template | 477.4 | 421.8 | 0.884 |
| module `search`, two patterns alternating (per pair) | 703.3 | 627.6 | 0.892 |
| `RegexSet.is_match`, short `str` | 124.0 | 86.3 | 0.696 |
| `RegexSet.matches`, short `str` | 310.2 | 262.6 | 0.846 |
| `RegexSet.is_match`, short bytes | 129.1 | 89.6 | 0.694 |

### Docs checked

Each claim was re-read at this commit and the whole suite was run on a
`--features counters` build of it (`RUREX_REQUIRE_COUNTERS=1 pytest -q
tests`: 9233 passed, 22 skipped; `cargo test --lib`: 86 passed). The
benchmark claims in the ADR ("no single-pattern path regressed") were not
re-measured here.

- `spec/docs/adr/0036-constant-per-call-costs.md:24` (decision 1) —
  `RegexSet` scans release the GIL only from 4 KB and never over a writable
  buffer — `src/regexset.rs:is_match`/`matches` now call
  `regex::maybe_detach` (`GIL_RELEASE_MIN_HAY = 4 * 1024`, `detach` from
  `HayKeep::detachable`); the base used `scan(py, detach, ...)` on every call
  (`git show <parent>:src/regexset.rs`, the `scan` helper); tests
  `test_regex_set_scan_of_a_short_haystack_keeps_the_gil` and
  `test_regex_set_scan_of_a_long_haystack_releases_the_gil`.
- `spec/docs/adr/0036-constant-per-call-costs.md:27` (decision 2) — the front
  slot owns its key buffer and alternating cached patterns allocate nothing on
  a hit; a compile still builds one owned key — `src/lib.rs:LastHit::stage`
  and `cached_compile` (the compile path still does `text.to_vec()`); the
  Rust test `tests::alternating_module_patterns_do_not_allocate_on_a_cache_hit`
  counts allocations on the thread and passes. The "capacity of the longest
  pattern" cost follows from `key.1.clear()` plus `extend_from_slice`; not
  measured.
- `spec/docs/adr/0036-constant-per-call-costs.md:34` (decision 3) — templates
  are cached per pattern, 16 entries FIFO, failures not cached, the module
  cache bounds the pattern count at 512 — `src/template.rs:Cache::get_or_parse`
  (`MAX_CACHED = 16`, `pop_front` at the limit, `parse()?` returns before the
  insert) and `src/lib.rs:MAX_CACHE = 512`; tests
  `test_template_errors_match_re_on_every_call`,
  `test_bytes_template_errors_match_re`,
  `test_repeated_templates_give_the_same_result_as_re`,
  `test_many_distinct_templates_stay_correct_past_the_cache_bound`,
  `test_templates_are_resolved_per_pattern`. No test asserts the 16-entry
  bound or the eviction order itself; those are read from the code only. The
  Context claim that `re` caches parsed templates holds:
  `re._compile_template` is an `lru_cache(maxsize=512)` on the installed
  Python.
- `spec/docs/api.md:273` — a parsed template is cached per pattern (16, oldest
  dropped first) for `sub`, `subn` and `expand`; a failing template is never
  cached and raises the same error every call — same code and tests as
  decision 3. The `expand` path through `src/match_.rs` was read and calls the
  same cache; `re.error` text parity is the tests above.
- `spec/docs/api.md:270` — the `CPPython` typo is now `CPython` —
  `git grep -n CPPython -- spec/docs docs README.md` returns nothing.
- `spec/docs/architecture.md:57` — the module cache front is compared by slice
  with no lock and no hash, a miss writes into the front's own key buffer —
  `src/lib.rs:cached_compile` and `LastHit::stage`. The old "no key
  allocation" wording was dropped because a compile still allocates one key.
- `spec/docs/architecture.md:84` — `RegexSet`'s `is_match`/`matches` joined
  the `maybe_detach` list — `src/regexset.rs` calls at lines 162, 166, 183,
  190.
- `spec/docs/architecture.md:127` — parsed templates, with the pre-expanded
  literal, cached per pattern, 16 FIFO, for `sub`, `subn`, `Match.expand`,
  failures not cached — `src/template.rs:Parsed` (`literal` field) and
  `Cache`.
- `spec/docs/index.md:162` — the ADR-0036 catalogue entry — listed; the
  `adrs` check confirms numbering is contiguous.

### Spec/ADR amendments

- [acted] New `spec/docs/adr/0036-constant-per-call-costs.md`, cataloged in
  `spec/docs/index.md`.
- [acted] `architecture.md` (front slot, GIL gate, template cache) and
  `api.md` (template cache); the "CPPython" typo in `api.md` is fixed.
- [acted] The `[open]` item about `RegexSet` detaching unconditionally
  (`report-1792259247-gil-release-threshold.md`) is marked `[acted]`.

### Future-task notes

- [open] Free-threaded contention on the per-pattern template `Mutex` has
  not been measured. The lock covers a lookup and an `Arc` clone only, but
  every `sub`/`subn`/`expand` on a shared pattern takes it, and ADR-0019
  and ADR-0030 show that shared state is what limits free-threaded
  scaling. Measure `sub` with a group template on one shared pattern at 1,
  2 and 4 workers.
- [open] All numbers come from the development laptop. Re-measure on
  `regexus` before quoting them in `docs/benchmarks.md`.
- [open] Each thread's key buffer in the module-cache front keeps the
  capacity of the longest pattern that thread has looked up (stated in
  ADR-0036); no workload showed it matters.
- [open] The template cache holds 16 entries per pattern, so a loop that
  cycles through more than 16 distinct templates on one pattern parses
  every call. No measurement says that case exists.

### Tooling/process

- A bare `python3 - <<EOF` triggers the uv hook, which reinstalls an old
  rurex over `make build`; use `.venv/bin/python`, and rebuild before the
  final test run.
- A scratch `git worktree add --detach` of HEAD plus
  `maturin build --release -o <dir>` and `unzip` gave a clean baseline
  extension for paired runs (`PYTHONPATH=<dir>` selects it); remove the
  worktree afterwards.
