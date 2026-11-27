# A `str` subclass is read through the same path as an exact `str`

Date: 2026-11-27
Status: accepted (the cold-cache cost under Consequences changed by
ADR-0033: a window-bounded transcode, and a cache fill on reuse)

## Context

An instance of a `str` subclass is not a compact PEP 393 object: its UCS
data sits in a separate allocation behind a `data` pointer, and the
layout detection of ADR-0012 only described compact strings. `inspect`
therefore reported `Stored::Unknown` and `utf8_of_filtered` fell back to
CPython's UTF-8 encoder (`to_cow`). That fallback ignored the surrogate
stand-in, so `rurex.compile("c").search(Sub("ab\ud800cd"))` raised
`UnicodeEncodeError` while the same text as an exact `str` matched, as it
does in `re`. It also skipped the cold-`str` prefilter (ADR-0013), so a
subclass always paid a CPython encode, and it left the exact-`str` and
subclass paths different ahead of a window-bounded transcode.

## Decision

1. **Read the non-compact storage with the validated layout.**
   `PyUnicodeObject` appends `void *data` to `PyCompactUnicodeObject`,
   which is where compact non-ASCII data begins, so the new
   `Layout::data_ptr` equals `data_nonascii` and the `utf8_length` and
   `utf8` cache fields are the same ones. `inspect` takes the UCS data
   from `data_ptr` when `state.compact` is clear and then runs the
   compact logic unchanged: ASCII is borrowed, a warm cache is borrowed,
   a cold string yields `Stored::Transcode`. Stand-ins, the prefilter and
   the Rust transcode apply with no further change.
2. **Validate it like the compact fields.** `validate` ends with
   `validate_non_compact`, which builds a subclass instance of every
   storage width (ASCII, UCS-1, UCS-2, UCS-4) and checks the state bits,
   the length, the units behind `data_ptr` and, for non-ASCII text, the
   cache `PyUnicode_AsUTF8AndSize` fills. Failure makes `layout` return
   `None`, so every `str` takes `to_cow`, as before this ADR. The checks
   validation passed in the `utf8` unit tests on 3.11 (pre-3.12
   layout), 3.12, 3.14, 3.15 and the free-threaded 3.14t and 3.15t, and
   the pytest suite passed on 3.11, 3.14t and 3.15.
3. **Refuse an unreadied string.** Before 3.12 a legacy string may be
   non-compact with a null `data`. `inspect` returns `Unknown` for it, so
   it keeps the `to_cow` fallback, which `to_cow` readies.
4. **`is_ascii_obj` follows the `ascii` bit alone.** An ASCII subclass
   instance has one byte per character like a compact one, so it skips
   offset conversion too.
5. **A prefiltered no-match answers like `re`.** `re` returns the
   haystack itself for an exact `str` and a plain `str` copy for a
   subclass. `split` and `sub`/`subn` now build that answer with
   `PyUnicode_FromObject`, which copies a subclass without calling any
   overridden method (as `Match.group` does with `PyUnicode_Substring`).
   The subclass previously reached these answers through the general
   path, which always built a new `str`.
6. **Initialise the layout with `PyOnceLock`.** The new validation builds
   a class, which allocates GC-tracked objects. On a free-threaded build
   that can start a stop-the-world collection, which waits for every
   attached thread, so a thread parked in a plain `OnceLock` while
   attached deadlocks it: the `utf8` unit tests hung when run in
   parallel on 3.14t. `PyOnceLock` detaches while it waits.
7. **Detect at import.** The same allocations can start a collection on
   any build, and a collection runs finalizers and weakref callbacks. If
   one calls rurex on a `str` during the first call, it re-enters the
   cell from inside its own initialiser, which a `PyOnceLock` does not
   allow (a hang on 3.15 in `tests/test_layout_init.py`). The `#[pymodule]`
   init now calls `utf8::layout` first, so detection ends before user code
   can call rurex; the lazy call in `layout()` stays and reads the cached
   result. A finalizer that runs during that import sees a half-built
   module and cannot call rurex.

## Alternatives rejected

- **`PyUnicode_KIND`/`PyUnicode_DATA` through the C API for a
  subclass.** The macros are not usable under the abi3 build, and the compact
  path already has a validated layout; a second route to the same fields would
  diverge from it.
- **Keep `to_cow` for a subclass and map surrogates around it.** CPython
  fails inside the encoder, before any mapping, and the prefilter would
  still be skipped.
- **Return `string.clone()` for a prefiltered subclass.** It hands back
  the subclass instance, where `re` returns a plain `str`.
- **Validate the non-compact fields apart from the compact ones.** The
  compact fast path would survive a future change that only moves the
  `data` field, but the two share every offset, so one validation keeps
  the "never wrong" guarantee simple.

## Consequences

- A `str` subclass holding a lone surrogate is searchable by every
  method and module function; a cold non-ASCII subclass is prefiltered and
  transcoded in Rust.
- No overridden method (`__len__`, `__str__`, `__getitem__`, ...) is
  called, as in `re`.
- A subclass instance whose cache is cold is still transcoded on every
  call (CPython's cache is never written by rurex), as an exact `str` is.
- The subclass used by the validation is built from the C-level `type`
  and `str` objects, not through `builtins`, so a program that rebinds
  `builtins.str` or `builtins.type` before the import does not disable
  the fast path. If validation fails, every `str` (subclass or not) uses
  CPython's encoder, and a lone surrogate raises `UnicodeEncodeError`.
