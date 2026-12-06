## Report on task: drop the plan.md task registry

### Done

- Deleted `spec/docs/plan.md` and `spec/skills/task_tracking.md`.
- Stripped every reference to them: `AGENTS.md`, `spec/skills/work.md`,
  `spec/skills/report_tracking.md`, `spec/skills/adr_tracking.md`,
  `spec/docs/index.md`, `spec/docs/conventions.md`,
  `spec/docs/architecture.md`, `tests/test_prefilter.py`.
- `work.md` no longer lets the agent pick its own task: the user gives the
  task, and if there is none the agent asks. The report step lost its
  "archive the record" and "remove the record from the plan" bullets.
- `report_tracking.md` no longer describes an archived-task section, so a
  report is `### Done` then the suggestion categories.
- Two decision records (ADR-0013 and ADR-0018) carried a pointer to the
  deleted file; the pointer text is gone, the decisions are unchanged.
- Filed issue #5 for the one record the plan still held (the synthetic
  A/B workload, `benchmarks/ops.py`) before deleting the file, and the
  commit message names it.

### Spec/ADR amendments

- [acted] `conventions.md`'s document bullet, `index.md`'s reading order
  and `adr_tracking.md`'s Referencing section no longer mention a task
  registry in the repository.

### Future-task notes

- [open] 33 reports mention `plan.md` as history: their
  `### Task (archived from plan.md)` headers, `[acted]` notes and the
  prose around them. Those are records and stay as they are; nothing
  new should copy the form.
- [open] `spec/skills/report_tracking.md` still tells the session to run
  `grep -rn "\[open\]|\[needs-decision\]" spec/report/` before committing.
  That works, but it is now the only registry-like state in the
  repository, and the two markers have different owners (open work vs
  owner decisions). Worth a sentence if the set ever grows.

### Tooling/process

- `git rm` of the two files plus the nine edits are one commit, because
  the tree would otherwise carry a document that nothing reads.
- The report filename date follows the machine clock, which read
  2026-12-08 here; earlier reports in this session were dated by the same
  clock and landed under 12-02, 12-04 and 12-05.
