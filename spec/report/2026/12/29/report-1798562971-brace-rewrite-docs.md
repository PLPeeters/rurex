## Report on task: clarify the `{,}` rewrite in the braces notes

### Done

- Documented the missing-minimum rewrite for both `{,n}` and `{,}`:
  - `spec/docs/api.md` now says `{,n}` is `{0,n}` and `{,}` is `{0,}`.
  - `spec/docs/architecture.md` says a missing minimum gets its `0`
    written out: `{,n}` as `{0,n}`, `{,}` as `{0,}`.
  - `src/flags.rs`'s `spell_as_re` doc comment names both `{,3}` as
    `{0,3}` and `{,}` as `{0,}`.
- Checked the in-scope documentation for other omitted `{,}` rewrites;
  no stale claim remained.
- This is a documentation-only follow-up; no implementation or test
  behavior changed.

### Docs checked

- `spec/docs/api.md:510` — the counted-quantifier entry states that
  `{,n}` is `{0,n}` and `{,}` is `{0,}` — matched the two branches of
  `flags::spell_as_re`: escaping a `{` that `flags::counted_end` does
  not read, and inserting `0` after a counted quantifier whose next byte
  is `,`; checked by `flags::tests::a_brace_that_starts_no_counted_quantifier_is_escaped`
  and `a_rewritten_brace_keeps_offsets`.
- `spec/docs/architecture.md:70` — the first rewrite writes out a missing
  minimum as `{0,n}` or `{0,}` — read `flags::spell_as_re`,
  `flags::counted_end` and `flags::engine_text`.
- `src/flags.rs:324` — the `spell_as_re` doc comment names both missing
  minimum forms — read the function and its tests; `rg -n -F '{,}'`
  matches the documented examples.
- `README.md`, `AGENTS.md`, `spec/skills/`, `docs/` — searched `{,n}`,
  `{0,n}` and `{,}`; no brace-rewrite claim needed changing there.

### Spec amendments

- None.

### Future-task notes

- [open] `tests/test_literal_braces.py`'s module docstring still names
  only the `{,n}` rewrite; it is a test-file docstring outside this
  documentation-only change.
- [open] The earlier PR report
  `spec/report/2026/12/25/report-1798192964-literal-braces.md` mentions
  only the `{,n}` rewrite in its Done bullet; it is an earlier report in
  the same PR and is left untouched.

### Tooling/process

- PR 136's head branch is on the `PLPeeters/rurex` fork, not `origin`;
  the follow-up commit has to be pushed to the fork branch.
