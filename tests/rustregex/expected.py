"""Parser for the EXPECTED.md ledger.

Exposes LEDGER: {(case_id, layer): (bucket, reason)}. Layers: "A" =
binding conformance vs the corpus, "B" = parity vs stdlib `re`.
"""

from __future__ import annotations

import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from oracle_drift import apply_drift  # noqa: E402

_LEDGER_PATH = pathlib.Path(__file__).parent / "EXPECTED.md"

LEDGER: dict[tuple[str, str], tuple[str, str]] = {}


def _load():
    for line in _LEDGER_PATH.read_text().splitlines():
        if not line.startswith("| "):
            continue
        parts = [p.strip() for p in line.strip("|").split("|")]
        if len(parts) == 4 and parts[1] in ("A", "B"):
            LEDGER[(parts[0], parts[1])] = (parts[2], parts[3])


_load()


# EXPECTED.md is triaged on Python 3.13. These layer B cases get another
# stdlib `re` answer; rurex does not change (see tests/oracle_drift.py).
_NEVER = (99, 0)
DRIFT = [
    # Python 3.10 `re` accepts a mid-pattern global flag with only a
    # DeprecationWarning; 3.11+ and rurex reject it.
    (
        (3, 10),
        (3, 11),
        (cid, "B"),
        (
            "by-design: python-parity",
            "Python 3.10 `re` accepts a mid-pattern global flag "
            "(DeprecationWarning only); 3.11+ and rurex reject it",
        ),
    )
    for cid in ("regression/empty-flag-expr", "regression/flags-are-unset")
] + [
    # `re` 3.14 added `\z` and matches `\B` on the empty haystack, as
    # the engine does, so the by-design rows no longer apply.
    ((3, 14), _NEVER, (cid, "B"), None)
    for cid in (
        "regression/i969",
        "word-boundary/nb9",
        "word-boundary/nb21",
        "word-boundary/nb23",
        "word-boundary/nb29",
        "word-boundary/nb31",
        "word-boundary/nb33",
        "word-boundary/nb37",
    )
]
apply_drift(LEDGER, DRIFT)
