## Report on task: raise on lone surrogate plus real stand-in character

### Done

- The transcoder now raises `UnicodeEncodeError` when a UCS-4 haystack
  holds a lone surrogate and a real U+F0000..U+F07FF character, in either
  order. This matches what api.md already said. The issue was recorded
  in report-1795710444-sub-surrogate-parity.
  - Scalar kernel (`utf8.rs`): a block character that comes after a
    mapped surrogate now raises. A block character that comes first
    turns mapping off, so a later surrogate raises, as before.
  - AVX2 kernel (`utf8/simd.rs`): UCS-4 chunks with no surrogate get a
    block check, `has_stand_in_block` (`(v & 0xFFFFF800) == 0xF0000`).
    It runs only while mapping is still possible. `scalar_into` gets the
    same raise as the scalar kernel.
- Added `tests/test_surrogate_stand_in_collision.py` (829 cases): 9
  APIs, both orders, gaps up to 20000 characters (the GIL-released
  path), a block character alone (parity with `re`), and opted-out
  patterns. Before the fix, 325 cases failed (`DID NOT RAISE`).
- Added Rust tests: scalar verdicts, and an AVX2-vs-scalar comparison
  over every position pair up to length 48, plus a fuzz test. The AVX2
  tests run only on x86_64.
- arm64 timings (scalar kernel) are within 2–4% of the previous ones,
  which is in the noise range. The scalar loop does no extra work per
  unit.

### Spec/ADR amendments

- None. api.md already says that this haystack raises.

### Future-task notes

- [acted] The AVX2 change was not compiled or run on the development
  host (arm64, no x86_64 std). CI (`ubuntu-latest`, x86_64) does the
  first build and runs the AVX2-vs-scalar tests. Check that job before
  you release. CI run 46404950338 built and tested it on x86_64.
- [open] Measure the cost of the AVX2 per-chunk block check
  (`has_stand_in_block` in `src/utf8/simd.rs`) on an x86_64 host with
  AVX2: the benchmark host `regexus` (see dev.md). The development host
  is arm64 and runs only the scalar kernel, so the cost cannot be
  measured there. The check adds one AND, one compare and one movemask
  per 8-lane chunk with no surrogate, on the cold UCS-4 path only (UCS-1
  and UCS-2 storage cannot hold the block). Compare the cold-transcode
  benchmark rows for a UCS-4 haystack, on a build with and without the
  check, and look for a change beyond run-to-run noise. If it shows up,
  OR the surrogate and block compares into one movemask, and send hits
  to `scalar_into`.
- [acted] The comment on `test_surrogates.py::test_stand_in_block_collision_raises`
  describes only the block-first order. The comment now states the
  rule: a lone surrogate plus a real block character, in either order.
- [open] When the cold-path prefilter (ADR-0013) rejects a haystack, it
  returns "no match" without a transcode. Thus a colliding haystack
  does not raise there. This is the same as `re`, which never raises,
  and it matches the existing behaviour for surrogates.

### Tooling/process

- None.
