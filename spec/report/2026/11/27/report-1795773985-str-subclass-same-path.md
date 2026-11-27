## Report on task: Read `str` subclasses through the same path as exact `str`

### Task (archived from .scratch/issues/10-str-subclass-lone-surrogate.md)

**What to build:** A `str` subclass is a non-compact PEP 393 object.
`inspect` (`src/utf8.rs`) returns `Stored::Unknown` for it, so
`utf8_of_filtered` falls back to CPython's UTF-8 encoder (`to_cow`). That
fallback causes two defects:

- It ignores `stand_in`, so a subclass that holds a lone surrogate cannot
  be searched at all. `rurex.compile("c").search(Sub("ab\ud800cd"))` raises
  `UnicodeEncodeError`. The same text as an exact `str` works, and `re`
  matches both.
- It skips the cold-`str` prefilter (ADR-0013/ADR-0015) and the Rust
  transcode. This is the `[open]` item "`str` subclasses never reach the
  prefilter" in `spec/report/2026/11/26/report-1795715512-split-sub-prefilter.md`.

Read the UCS kind, length and data of a non-compact string. Then route the
string through the same `Stored::Transcode` (and warm-cache) handling as a
compact string, so that stand-ins, the prefilter and the Rust transcode
all apply. Keep `to_cow` only for an object whose layout cannot be
validated.

**Status:** done

- [x] AC1: Every `Pattern` method (`Pattern.scanner` included), module function and `RegexSet` method that takes a haystack gives the same result as `re` for a `str` subclass that holds a lone surrogate, including `Match.string`, spans, `group()` values and `sub` output. The legacy `Scanner.scan` is outside this path and still raises `TypeError` for a lone surrogate, for an exact `str` too.
- [x] AC2: A cold non-ASCII `str` subclass goes through the prefilter: a no-match call does not transcode, as for an exact `str`. A test proves this the same way `tests/test_prefilter.py` does for exact `str`.
- [x] AC3: `str` subclasses still do not call `__len__`, `__str__` or other overridden methods, as in `re`.
- [x] AC4: The `str`-subclass skip in `tests/test_match_endpos.py` is removed, and the report item above is marked `[acted]`.

### Done

- `Layout::data_nonascii` (`src/utf8.rs`) is also the offset of the
  `void *data` that `PyUnicodeObject` appends to the compact fields (a
  separate `data_ptr` field would hold the same value). `inspect` reads
  the UCS data through it when `state.compact`
  is clear, then runs the compact logic unchanged (ASCII borrowed, warm
  cache borrowed, cold -> `Stored::Transcode`). A null `data` (a pre-3.12
  legacy string that was never readied) stays `Unknown`.
- `validate_non_compact` extends the layout validation: it builds a subclass
  instance of ASCII, UCS-1, UCS-2 and UCS-4 text and checks state bits,
  length, the units behind the `data` pointer, and the `utf8` cache after
  `PyUnicode_AsUTF8AndSize`. A failure makes `layout` return `None`, the
  existing "slow, never wrong" fallback.
- `is_ascii_obj` follows the `ascii` bit alone, so an ASCII subclass skips
  offset conversion as a compact one does.
- Prefiltered no-match answers of `split` and `sub`/`subn` call a new
  `unmatched_text` (`PyUnicode_FromObject`): the exact `str` itself, a plain
  `str` copy of a subclass, as `re` returns. `string.clone()` returned the
  subclass instance, which the new subclass cases in `test_prefilter.py`
  caught.
- The layout cell is a `PyOnceLock`, not a `std::sync::OnceLock`. The
  validation now builds a class (GC-tracked allocations); on a free-threaded
  build a thread parked in a plain `OnceLock` while attached deadlocks the
  stop-the-world collection that allocation can start. The `utf8` unit tests
  hung in parallel on 3.14t (3 of 3 runs) and pass with `PyOnceLock` (8 of 8).
- Review fix: `rurex` init (`src/lib.rs`) calls `utf8::layout` first, so
  detection finishes at import. The class and instances it builds allocate
  GC-tracked objects, a collection can run a finalizer, and a finalizer that
  calls rurex on a `str` during the first call re-entered the `PyOnceLock`
  from inside its own initialiser. `tests/test_layout_init.py` runs a
  subprocess with `gc.set_threshold(1)` and a self-renewing garbage object
  whose `__del__` calls rurex: on 3.15 it hangs (timeout) without the call and
  passes with it. On 3.11 and 3.14t it passed on the build without the call
  too (3.11 checked with a probe that also catches `BaseException`: no
  re-entry error), so the test discriminates on 3.15 only.
- ADR-0032 records the decision; ADR-0013's status line and prefilter
  paragraph, `architecture.md` and `api.md` are updated; `index.md` lists the
  ADR.
- Tests: `tests/test_str_subclass.py` (1,458 tests): the `Pattern` methods and module
  functions (search, match, fullmatch, prefixmatch, is_match, findall,
  finditer, count, scanner search/match, split, sub, subn) against `re` for a
  subclass in ASCII, UCS-1, UCS-2 and UCS-4 storage, with and without lone
  surrogates, cold and (without surrogates) with CPython's cache warm,
  comparing `Match.string` identity, spans, regs, `group`/`groups`/
  `groupdict`, `pos`/`endpos`, result types, and `pos`/`endpos` windows; plus
  subclasses that raise from every overridden method (`__len__`, `__str__`,
  `__getitem__`, ...) or lie about them. `test_prefilter.py` adds the
  subclass-with-`transcode-would-raise` haystack to `NO_REQUIRED_BYTE` (the
  existing seam: transcoding that string raises) and a test for the query
  methods over that list. `test_match_endpos.py` no longer skips subclasses
  with a lone surrogate. A Rust unit test covers the three routes of a
  subclass in `utf8.rs`.
- Against the pre-change build, 502 of the new and changed tests failed, all
  on a lone surrogate or the prefilter (`UnicodeEncodeError` or, for
  prefiltered `split`/`sub`, the wrong result type).

### Spec/ADR amendments

- [acted] New `spec/docs/adr/0032-str-subclass-same-path.md`, cataloged in
  `spec/docs/index.md`; ADR-0013 notes it.
- [acted] `spec/docs/architecture.md` (text transcoding, layout validation,
  no-match answers) and `spec/docs/api.md` (lone surrogates, subclasses).
- [acted] The `[open]` items about subclasses in
  `report-1795715512-split-sub-prefilter.md` and
  `report-1795723164-match-endpos-o1.md` are marked `[acted]`.

### Future-task notes

- [open] A callable `repl` that returns text holding a lone surrogate fails
  for an exact `str` and a subclass alike (`TypeError: expected str instance`;
  `re` accepts it): the returned `str` is read back as UTF-8. Found while
  writing the `sub` cases; the new test avoids it. Not fixed here.
- [acted] (done in ADR-0034) Ticket 07's window-bounded transcode now has one path for exact
  `str` and subclasses: `inspect` yields `Stored::Transcode(kind, len, data)`
  for both.
- A cold non-ASCII subclass fills its own UTF-8 cache on first use
  (`to_str` in `utf8_of_filtered`, after the prefilter), as `to_cow` did
  before this change, so a reused instance is encoded once. An earlier
  version never filled it and made a reused instance 10 to 15 times slower
  for a late match; the review found that. An exact `str` is still never
  filled. A UCS-2 or UCS-4 instance is first probed for a surrogate
  (`has_surrogate`); a lone surrogate cannot be encoded, so such an
  instance skips the fill and takes the Rust transcode. A first version
  tried the fill and let it fail: with the surrogate at the end of 600K
  characters that took 1054-1100 us (UCS-2) and 1912-1950 us (UCS-4); with
  the probe it takes 735-765 and 1265-1283 us (exact `str`: 715-794 and
  1218-1248). The probe costs a new instance about 25 us (UCS-2) or 35 us
  (UCS-4) on its first call; UCS-1 pays nothing.
  Measured on Apple Silicon (3.14.7 GIL, plain release, 600K characters,
  UCS-1; UCS-2 is in ADR-0032), us `upstream/main` -> now: new instance,
  match at end 356-380 -> 349-360, no match 340-357 -> 16-18 (about 20
  times faster); reused instance, match at end 35-44 -> 26-36, no match
  17-18 -> 8-9. Counter tests cover the fill, the no-match skip and the exact
  `str`. A faster arm64 transcode is separate work.
- `tests/test_str_subclass.py` ran locally on 3.15 (full suite), and on 3.11
  and 3.14t (that file and the neighbouring `str` tests). The CI matrix
  (3.10 to 3.15 and the free-threaded 3.14t and 3.15t) passed, and its abi3
  job runs the file on 3.10.

### Tooling/process

- `cargo test` on a free-threaded interpreter needs `PYO3_PYTHON` and
  `PYTHONHOME` for the test binary, and PyO3 0.30 refuses 3.13t. A hang in a
  parallel `utf8` test run is the symptom of a first-use deadlock; run the
  binary with an alarm (`perl -e 'alarm 30; exec @ARGV'`), since `timeout` is
  not installed.
- [open] `make test-all` still stops at `test-conformance` on Python 3.15 with
  the same 3 + 9 failures as before this change. `tests/` itself: 4,293
  passed, 5 skipped, 2 xfailed.
