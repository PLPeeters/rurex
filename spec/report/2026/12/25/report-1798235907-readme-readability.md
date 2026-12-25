## Report on task: Make README easier to read for humans

### Done

- Reorganized `README.md` for first-time readers: title and badges,
  concise introduction, installation, quick start, compatibility with
  `re`, why linear time, performance guidance, development, and license.
  The compatibility section now follows installation and quick start
  rather than sitting at the very top.
- Replaced the dense opening and inline benchmark figures with plain
  language and links to the benchmark documents. The performance summary
  is now scoped to what the pages show: large documents and long scans
  favor rurex; short non-ASCII `str` inputs can favor `re` single-threaded
  because of encoding; short texts under free-threaded Python with
  several workers can also favor `re`; already-encoded UTF-8 `bytes` avoid
  conversion and let rurex lead single-threaded.
- Merged the repeated unsupported-construct and semantic-divergence
  lists into one compatibility section. Removed the overclaims that every
  remaining gap fell into the listed categories and that everything else
  mirrors `re`; linked `spec/docs/api.md` for the complete contract.
- Separated pattern errors (`rurex.error`) from flag errors
  (`ValueError` for unsupported flags such as `LOCALE` and `DEBUG`) and
  noted that `rurex.PatternError` is the same class whose displayed name
  follows the interpreter's `re`.
- Simplified the quick-start examples into matching, searching and
  replacing, many-pattern, and bytes/error groups. Fixed the invalid
  `fullmatch("2024-10-07")` example and verified every example output
  against the built extension.
- Kept the bytes `(?u:...)` opt-in in the merged "Beyond `re`" list, and
  kept installation commands and license text inline for PyPI.
- Verified with `make check`, `make docs-check`, `git diff --check`, and
  `make docs-report`. `make check` passed with the release, counters, and
  conformance suites.

### Docs checked

- `spec/docs/api.md:18-27`, `:352-374`, `:383-574` — error class naming,
  flag errors, unsupported syntax, semantic differences, extensions,
  bytes mode, and `Pattern.count` — read the API contract and checked
  every README claim against it; confirmed the public error alias and
  traceback naming via the installed extension.
- `docs/benchmarks.md:10-36` — scan, extraction, pathological-input, and
  thread findings — read the test summaries; checked that the README
  keeps no stale inline figures and links to the page.
- `docs/telegram-benchmark.md:52-145` — short non-ASCII `str` and
  free-threaded byte/string results — verified the single-threaded and
  multi-worker caveats match the reported tables.
- `docs/homepage-benchmark.md:53-126` — long-document and thread scaling
  claims — verified the qualitative long-document and thread-scaling
  summary matches the page.
- `spec/report/2026/10/16/report-1792169433-regexflag-readme.md:16-24` —
  the earlier README's "Use it as `re`" placement and divergence list —
  preserved the technical items in the merged section and recorded the
  move below installation and quick start.
- `Makefile:27-85` — development commands and what `make check` covers —
  checked the README command block and description against the targets.

### Spec amendments

- None.

### Future-task notes

- None.

### Tooling/process

- The quick-start code was executed against the installed extension to
  check all shown results, including the corrected `fullmatch` argument
  and the compile-time backreference error.
