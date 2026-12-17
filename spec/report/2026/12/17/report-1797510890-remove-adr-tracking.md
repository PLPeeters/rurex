## Report on task: Remove ADR tracking and align workflow docs

### Done

- Applied the upgrade workflow's Current Upgrade: removed `spec/docs/adr/`
  (44 records) and `spec/skills/adr_tracking.md`, and removed every live
  ADR citation, index entry, workflow instruction, checker rule, and test
  expectation.
- Replaced the old ADR convention with one current-rule sentence in
  `spec/docs/conventions.md`; kept moved constraints for release builds
  (`spec/docs/dev.md`) and whole-haystack group identity
  (`spec/docs/api.md`).
- Updated `AGENTS.md`, `spec/skills/work.md`, `spec/skills/doc_sync.md`,
  `spec/skills/report_tracking.md`, and `.pi/skills/issue-to-pr/SKILL.md`
  while preserving local workflow wording and deferred canonical
  task-tracking drift.
- Updated source and benchmark comments, provenance files, benchmark
  pages, the tracked rebar HTML twin, and the two UCS Typst documents and
  their PDFs; left all existing `spec/report/` archives untouched.
- Updated `tools/check_docs.py` and `tests/test_check_docs.py` so the
  docs check no longer expects ADR files or emits ADR messages.

### Docs checked

- `spec/docs/conventions.md:11` — replacement guidance appears once and
  no ADR section or Status exception remains — read the edited file and
  ran `python3 tools/check_docs.py`.
- `spec/docs/index.md:16` — no decision-record catalog and every link
  resolves — ran `tools/check_docs.py` link check.
- `spec/docs/overview.md:11` — current API/packaging/runtime facts remain,
  dead ADR references removed — reviewed diff and ran `tools/check_docs.py`.
- `spec/docs/architecture.md:235` — safety and transcoding rules retain
  the current paths and behavior without ADR links — reviewed diff and
  ran `make check`.
- `spec/docs/api.md:300` — whole-haystack group identity/copy rule moved
  into Match objects; other API claims point only at current docs — reviewed
  diff and ran `make check`.
- `spec/docs/dev.md:424` — release-profile constraint moved into Project
  configuration notes; docs-check wording no longer names ADRs — reviewed
  diff and ran `make check`.
- `spec/docs/testing.md:70` — final-check and conformance instructions
  contain no ADR index or record expectations — reviewed diff and ran
  `make check`.
- `docs/benchmarks.md:126`, `docs/rebar-benchmark.md:74`,
  `docs/rebar-benchmark.html`, `docs/telegram-benchmark.md:68`,
  `docs/ucs-explainer.typ:464`, `docs/ucs-slides.typ:60` — dead ADR prose
  and links removed; PDFs regenerated with `make docs-pdf` — verified by
  scan for `ADR-` and `spec/docs/adr` in tracked text and PDFs.
- `tests/cpython/conftest.py:11` and remaining test/provenance comments —
  ledger reasons and docstrings carry no ADR citations — full `make check`
  passed (11089 passed, 4812 skipped in the final pytest run).
- `tools/check_docs.py:3` and `tests/test_check_docs.py` — checker and its
  unit tests no longer know ADRs — `pytest tests/test_check_docs.py`
  passed, `python3 tools/check_docs.py` reported ok.

### Spec amendments

- None separate from this change.

### Future-task notes

- Canonical `spec/skills/task_tracking.md` and `spec/docs/plan.md` task
  workflow drift remains out of scope for ADR removal; sync it separately
  if wanted.
- Historical `spec/report/` markers that mention ADRs remain untouched in
  preserved archives; resolving their marker text would be a separate
  owner-approved archive cleanup.

### Tooling/process

- `make docs-pdf` regenerated `docs/ucs-explainer.pdf` and
  `docs/ucs-slides.pdf`; both contain no dead ADR URLs.
- `python3 benchmarks/bench_tables.py --check` confirms the benchmark
  page tables are current after the description metadata update.
