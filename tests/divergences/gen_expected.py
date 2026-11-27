"""Regenerate EXPECTED.md from a triage run (mode L: rurex vs live
stdlib `re`). Mode E rows (engine contract) are reported in the
summary but only `discuss` rows would need a ledger entry — currently
there are none.

Run manually from tests/divergences after driver changes or corpus
re-vendoring:

    python gen_expected.py

Rows carry an optional `python` version condition (tests/ledger_version.py)
that a triage run cannot derive. The run keeps the condition of every
row it regenerates, and keeps verbatim any row whose condition excludes
this interpreter (the case passes here, so the run cannot see it). Run
on the oldest supported interpreter, where every row applies.
"""

import collections
import re as _re
import warnings

warnings.simplefilter("ignore")

import red_corpus  # noqa: E402
import red_engine  # noqa: E402
import red_live  # noqa: E402
from red_expected import ROWS  # noqa: E402
from ledger_version import applies  # noqa: E402

# rurex is a superset: the engine accepts these and `re` does not.
SUPERSET_MARKERS = (
    r"\p", r"\P", r"(?<", r"\z", r"(?-u", r"\b{", r"\B{", "[[:",
    r"(?R)", r"(?&", r"\h", r"\H", r"\V", r"\v", r"\N", r"\X",
    r"~~", r"&&", r"--", r"(?~",
)
# `re` supports these and the engine does not (compile error in rurex).
RE_ONLY_MARKERS = (
    r"(?=", r"(?!", r"(?<=", r"(?<!", r"(?>", r"(?(", r"\1", r"\2",
    r"\3", r"(?P=", r"\Z", r"\Q", r"\K", r"\G", r"(?|", r"(?C",
    r"(?<name>", r"(?P<",
)
SET_SYNTAX = ("&&", "--", "~~", "[[:", r"\<", r"\>")


def classify(c, ru, ref):
    """-> bucket string or None (unclassified: discuss)."""
    p = c.pattern
    if ru["error"] and not ref["error"]:
        for m in RE_ONLY_MARKERS:
            if m in p:
                return f"by-design: re-only syntax ({m.strip(chr(92))})"
        if r"\0" in p:
            return "by-design: re-only syntax (octal escape)"
        if r"\b{" in p or r"\B{" in p:
            return (
                "by-design: unknown \\b{...} extension errors in the "
                "engine; re reads \\b + literal"
            )
        return None
    if ref["error"] and not ru["error"]:
        for m in SUPERSET_MARKERS:
            if m in p:
                return f"by-design: engine superset syntax ({m.strip(chr(92))})"
        if _re.search(r"(?:\^|\$|\\b|\\B)[*+?{]", p):
            return "by-design: engine superset (anchor/boundary repetition)"
        return None
    # Both compiled: divergent parses or semantics.
    if "-[" in p or "[[" in p:
        return (
            "by-design: engine nested-class syntax re parses as literals"
        )
    for m in SET_SYNTAX:
        if m in p:
            return (
                "by-design: engine class-set syntax "
                f"({m}) re parses as literals"
            )
    if "[[:" in p:
        return "by-design: POSIX classes re parses as literals"
    if any(q in p for q in ("?+", "*+", "++")):
        return "by-design: possessive quantifiers (engine: stacked repetition)"
    if "$" in p:
        return "by-design: $ end-only vs before-trailing-newline"
    if r"\b" in p or r"\B" in p:
        return "by-design: word-boundary semantics differ (unicode vs ascii)"
    return None


def main():
    rows = []
    counts = collections.Counter()
    mode_e = collections.Counter()
    discuss = []
    for c in red_corpus.load_constructs():
        s, _ = red_engine.run_case(c)
        mode_e[s] += 1
        ls, detail = red_live.run_case(c)
        if ls == "pass":
            continue
        ru = red_live._run(__import__("rurex"), c)
        bucket = classify(c, ru, red_live._run(__import__("re"), c))
        if bucket is None:
            discuss.append((c.cid, detail))
            rows.append((c.cid, "discuss"))
            counts["discuss"] += 1
        else:
            rows.append((c.cid, bucket))
            counts[bucket] += 1

    seen = {cid for cid, _ in rows}
    rows += [
        (cid, bucket)
        for cid, (bucket, py) in ROWS.items()
        if cid not in seen and not applies(py)
    ]

    print("mode E:", dict(mode_e))
    print("mode L buckets:")
    for k, n in counts.most_common():
        print(f"  {n:4}  {k}")
    print(f"discuss rows: {len(discuss)}")
    for cid, d in discuss[:20]:
        print(f"  {cid}: {d[:160]}")

    hdr = """# EXPECTED ledger — regex-engine-divergences (mode L)

Mode L compares rurex with **live** stdlib `re` on the vendored
constructs (ADR-0011); the harness enforces exhaustiveness in both
directions. Mode E (vs the recorded Rust answers) currently has zero
`discuss` rows and needs no ledger.

The optional `python` column is a version condition, `<X.Y` (empty =
every interpreter). On an interpreter the condition excludes, the row
is treated as absent, so its case must pass there; use it where newer
stdlib `re` releases adopted engine behavior. The generator cannot
derive it: it preserves the column, so edit it by hand. Regenerate on
the oldest supported interpreter.

| case | bucket | python |
|---|---|---|
"""
    with open("EXPECTED.md", "w") as f:
        f.write(hdr)
        for cid, bucket in sorted(rows):
            py = ROWS.get(cid, (None, ""))[1]
            f.write(f"| {cid} | {bucket} | {py} |\n")
    print("wrote EXPECTED.md,", len(rows), "rows")


if __name__ == "__main__":
    main()
