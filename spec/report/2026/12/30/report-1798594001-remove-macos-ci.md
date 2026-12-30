## Report on task: Remove macOS GitHub workflows

### Done

- Deleted `.github/workflows/macos.yml` and
  `.github/workflows/macos-retry.yml`; only `.github/workflows/ci.yml`
  and `.github/workflows/release.yml` remain.
- Removed the macOS workflow badge from `README.md`.
- Kept all macOS tests unchanged in the suite. They remain guarded by
  `sys.platform == "darwin"` and are run manually on physical Mac
  hardware, not in GitHub CI.
- Updated `spec/docs/testing.md` and `spec/docs/dev.md` to describe
  manual macOS testing and remove the workflow, schedule, and retry
  claims.

### Docs checked

- `spec/docs/testing.md:169` — macOS tests are not run in GitHub CI; only
  `ci.yml` and `release.yml` remain; macOS-only cases are guarded by
  `sys.platform == "darwin"` in `tests/test_bench_harness.py` — read
  `.github/workflows/` after the deletion and the `skipif` guards in
  `tests/test_bench_harness.py`; ran `make docs-report`.
- `spec/docs/dev.md:563` — Repository and CI macOS bullet now says
  macOS tests run manually on physical Mac hardware, while preserving
  the statement that `release.yml` stays manylinux-only — read
  `.github/workflows/` and `spec/docs/testing.md:169`; ran
  `make docs-report`.
- `README.md:3` — workflow badge list now has CI and PyPI only — read
  the top of `README.md` after removing the macOS badge; ran
  `git grep` to confirm no remaining `macos.yml` or `macos-retry`
  references outside `spec/report/`.

### Spec amendments

- [acted] Removed the macOS workflow, schedule, and retry claims from
  `spec/docs/testing.md` and `spec/docs/dev.md`; documented manual
  macOS runs on physical hardware.

### Future-task notes

- [open] Run the macOS-only cases on a physical Mac when validating
  macOS behavior or the in-process instruction counter; GitHub CI no
  longer covers them.

### Tooling/process

- GitHub's hosted macOS runners are virtual machines and have proven
  unreliable for this project, so macOS tests are intentionally kept
  out of GitHub CI while remaining in the test suite.
