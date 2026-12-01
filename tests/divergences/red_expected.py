"""Parser for the EXPECTED.md ledger.

Exposes LEDGER: {construct_id: bucket} for every construct that does
not simply pass. Buckets: `by-design: <family>` (mode L mismatch in a
documented family), `discuss` (mode E mismatch not explained by a
documented adjustment), `unmapped`.
"""

from __future__ import annotations

import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from oracle_drift import apply_drift  # noqa: E402

_LEDGER_PATH = pathlib.Path(__file__).parent / "EXPECTED.md"

LEDGER: dict[str, str] = {}


def _load():
    for line in _LEDGER_PATH.read_text().splitlines():
        if not line.startswith("| "):
            continue
        parts = [p.strip() for p in line.strip("|").split("|")]
        if len(parts) == 2 and parts[0] not in ("case", ""):
            LEDGER[parts[0]] = parts[1]


_load()


# EXPECTED.md is triaged on Python 3.13. These constructs get another
# stdlib `re` answer; rurex does not change (see tests/oracle_drift.py).
_NEVER = (99, 0)
_NO_POSSESSIVE = (
    "by-design: possessive quantifiers (Python 3.10 `re` rejects them; "
    "engine: stacked repetition)"
)
DRIFT = [
    # Python 3.10 `re` has no atomic groups either, so both sides reject.
    ((3, 10), (3, 11), cid, None)
    for cid in (
        "group-atomic",
        "l2-atomic-quantifier",
        "l2-possessive-in-group",
        "l2-non-backtracking-group",
        "l2-possessive-group-class",
        "ruby-atomic-group",
        "r-pcre-atomic",
        "elixir-pcre-atomic",
        "l3-atomic-alternation-quantifier",
        "l3-atomic-backref-anchor",
        "l3-edge-atomic-no-backtrack",
        "lib-atomic-group-efficient-property-parser",
        "lib-atomic-group-efficient-json-like-value-match",
        "lib-atomic-efficient-hostname-match",
    )
] + [
    # Python 3.10 `re` rejects possessive quantifiers; the engine reads
    # them as stacked repetition and matches.
    ((3, 10), (3, 11), cid, _NO_POSSESSIVE)
    for cid in (
        "quant-possessive",
        "l2-possessive-class",
        "l3-possessive-class-anchor",
        "l3-edge-possessive-no-backtrack",
        "l3-flavor-java-possessive-class",
        "lib-possessive-quantifier-identifier-without-backtracking",
        "lib-possessive-faster-hex-color-match",
    )
] + [
    # `re` 3.14 added `\z`, which the engine already supported.
    ((3, 14), _NEVER, "anchor-end-string-only", None)
]
apply_drift(LEDGER, DRIFT)
