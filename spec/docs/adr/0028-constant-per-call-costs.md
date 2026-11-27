# Constant per-call costs

Date: 2026-11-27
Status: accepted

## Context

Three costs did not depend on input size but were paid on every call:

- `RegexSet.is_match` and `matches` released the GIL on every call. The
  4 KB gate that `Pattern` scans use (`maybe_detach`) exists because a
  handoff costs more than a short scan and convoys threads under
  contention (ADR-0014).
- The per-thread front of the module cache (ADR-0006) held the previous
  hit's key. When two module-level patterns alternated, each call missed
  the front, built a fresh `(bool, Vec<u8>, u32)` key to ask the shared
  cache, and then copied the pattern again into the front.
- `sub`, `subn` and `Match.expand` parsed the replacement template on
  every call, and `sub` copied the template bytes besides. `re` caches
  parsed templates.

## Decision

1. **`RegexSet` scans go through `maybe_detach`** with the UTF-8 or bytes
   length of the haystack, so they release the GIL only from 4 KB up and
   never over a writable buffer.
2. **The front slot owns its key buffer.** A call that misses the slot
   writes its pattern into that buffer (reusing the capacity) and looks
   the shared cache up with it; a hit keeps the buffer as the slot's key.
   Alternating between two cached patterns allocates nothing. A compile
   still builds one owned key for the shared cache. The cost is that each
   thread's key buffer keeps the capacity of the longest pattern that
   thread has looked up.
3. **Parsed templates are cached per pattern**, in a small FIFO of 16
   entries (`template::Cache`, held by `Regex`). A template parses
   against the pattern's group count and names, so the pattern is the
   natural owner and the key is the template text alone. The entry holds
   the template, its bytes and the pre-expanded literal replacement, so
   `substitute` and `Match.expand` use it without copying. A template
   that fails to parse is not cached, so each call raises the same error
   from the same parser as before. Module-level calls inherit the cache
   through the module pattern cache, which bounds the number of patterns
   (512) and so the total number of templates.

## Alternatives rejected

- **One global template cache keyed by (template, group count, names),
  like `re`:** a second lock and hash per call, and a key that must
  include the group names. The per-pattern cache needs only a scan of at
  most 16 short entries under the pattern's own lock.
- **Caching only for module-level calls:** `Pattern.sub` and
  `Match.expand` reach the same `substitute` and `expand` code, so one
  cache serves all of them.
- **A bigger or LRU template cache:** a loop reuses a handful of
  templates per pattern; recency bookkeeping would add cost to the hit
  path for no measured gain.
- **Replacing the front slot with a map keyed by borrowed slices:** the
  shared cache's key type is the owned tuple; a borrowed-key lookup needs
  a second map type or a hash-first key, for a path that the owned
  buffer already makes allocation-free.
