# Session Reports

Based on result of a working session, compile a list of suggestions about
how to change project environment, spec, tools, etc to help you build
things more effectively. Save this suggestions into new file in
`spec/report/<year>/<month>/<day>/` directory.

A report is written when a task's work is complete and ready to commit.
It documents the work and the suggestions directly. Blocked or unfinished
work does not produce a report.

Each task or session adds one new report; a PR may contain several
reports when it spans multiple sessions or tasks. While the PR is open,
a report may be revised with the PR so its final version describes the
whole result of the PR. Reports record the work of a single session;
they are not a live tracker of the project's future state. Later work is
not required to update or reconcile an earlier report, though it may.

Filename: `report-<epoch>-<slug>.md`, where `<slug>` is a short
hyphenated identifier of the task.

First line of report must be `## Report on task: <title>`.

## Structure

The report opens with what was done, then the suggestions:

- `### Done` — a brief list of things done during the work on the task.
- `### Docs checked` — one line per document the change touched, in the
  form `path:line — claim — how verified` (the search, the code read, the
  command, the test). Required when the change touches `spec/docs/`:
  `make docs-report` fails a change that edits `spec/docs/` without a new
  report carrying this section. See `doc_sync.md`.
- `### Spec amendments` — spec/doc changes suggested.
- `### Future-task notes` — reminders for work that later tasks must do.
- `### Tooling/process` — environment, toolchain, or workflow learnings.

Item markers describe the work as of the report: `[open]` not yet
addressed, `[acted]` already handled in the PR (with a one-line note in
the report), and `[needs-decision]` requires an owner decision. They are
historical labels; later work is not required to update them.
