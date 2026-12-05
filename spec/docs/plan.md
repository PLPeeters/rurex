# Open Tasks

Open-task list. Format, statuses, and lifecycle: `spec/skills/task_tracking.md`.
Priorities: higher number = more important; `-1` = deferred.

## Wire the cold-str prefilter into `split`/`sub`/`subn`

Status: new
Priority: 2

ADR-0013's required-first-byte prefilter covers `findall`, `finditer`,
`search`, `match`/`prefixmatch`, `fullmatch` and `is_match`, but not
`split`/`sub`/`subn`: those still transcode every cold non-ASCII `str`
before discovering there is nothing to do. A no-match answer there has to
reproduce `re`'s output exactly — a plain `str` (or `bytes`) copy of the
input, including subclass behaviour — so the work is to make the
"nothing matched" answer a copy of the original object rather than the
result of a scan, then gate the transcode on the same prefilter.

The `CaptureLocations` part of grouped `findall` is tracked in its own
record; this one is only the prefilter wiring.

References: ADR-0013,
`spec/report/2026/10/18/report-1792325206-findall-prefilter-speedup.md`

## One driver, several workload modules: the synthetic A/B workload and result equality

Status: new
Priority: 0

`benchmarks/ab.py` is the only paired A/B driver: fresh process per
point, alternating order, median paired ratio, bootstrap CI, `--aa`
noise floor, the `core4` lease. PR #3 adds `--op`/`--pattern` to it and
an operation selector to `telegram.py`; both are properties of that
corpus loop and stay there. Land PR #3 first, then start this record.

What is still missing is the other measurement shape: synthetic
single-call workloads on documents we choose, which is how PR #1 was
verified (`sub` with literal and group-reference templates, zero-width
patterns, non-ASCII haystacks, surrogate stand-ins, and a cold
UCS-to-UTF-8 transcode probe). That harness lived in `var/` and was
never committed.

Commit it as `benchmarks/ops.py`, a workload module beside `telegram.py`
and `frontend_html.py`, and register it as `ab.SCRIPTS["ops"]`. Do not
merge the shapes: the real-corpus modules measure a threaded pile with
one wall time per point, this one measures single calls with a per-call
median and a cache state that must be controlled per call. Do not keep a
wrapper: injecting a `SCRIPTS` entry is one line in `ab.py`.

Forms to port, each a named `--forms` value with a fixed character
count: `literal-str` and `literal-bytes` (ADR-0022 fast path),
`group-str` and `group-nonascii` (general path, Unicode classes),
`zero-width` (`x*`, the retry engine), `mapped-sub` (surrogate
stand-ins and the surrogate-pass result decode, ADR-0023), and
`cold-ucs4` (one `search` on a freshly built UCS-4 string, the only
workload that reaches the AVX2 transcode kernel and issue #2's block
check). Build the documents with `suite.script_text`/`regime_text`
rather than a second generator, so equal character counts and equal
marker density come from one place.

Also close the gap the scratch version exposed: `ab.py` compares wall
times only, so a build that skips work reads as faster. Each point
should report a result checksum, and the driver should abort when the
two sides disagree. The rule must be "compare when both sides report
one", because the real-corpus points report corpus statistics instead.

Scope: `benchmarks/ops.py`, the `SCRIPTS` entry, the checksum rule in
`ab.py`, one shared UTF-8 cache warmer used by both `ops.py` and
`tests/support.py` (which already warms the cache through ctypes), a
unit test over the form registry (storage kind, character count, marker
density, and that a cold form never reuses a warmed object), and
`dev.md` stating the layout: one driver, one workload module per
measurement shape, and which module to reach for. Record the layout and
the result-equality rule as an ADR (next free number), since merging the
shapes into one script and trusting wall time alone are both live
alternatives.

Not in scope: no changes to `telegram.py` or its operation selector, no
publication into `docs/benchmarks.md` (this is review evidence, like the
Telegram A/B), and no metrics beyond per-call time and the checksum.

References: ADR-0022, ADR-0023, ADR-0025,
`spec/report/2026/12/02/report-1796217265-bench-encoding-regimes.md`,
`spec/report/2026/12/04/report-1796377272-bench-forms-columns.md`,
PR #3
