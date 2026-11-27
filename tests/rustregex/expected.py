"""Parser for the EXPECTED.md ledger.

Exposes LEDGER: {(case_id, layer): (bucket, reason)}, the rows that
apply on this interpreter. Layers: "A" = binding conformance vs the
corpus, "B" = parity vs stdlib `re`. ROWS holds every row, with its
`python` condition (tests/ledger_version.py), for gen_expected.py.
"""

from __future__ import annotations

import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from ledger_version import applies  # noqa: E402

_LEDGER_PATH = pathlib.Path(__file__).parent / "EXPECTED.md"

ROWS: dict[tuple[str, str], tuple[str, str, str]] = {}
LEDGER: dict[tuple[str, str], tuple[str, str]] = {}


def _load():
    for line in _LEDGER_PATH.read_text().splitlines():
        if not line.startswith("| "):
            continue
        parts = [p.strip() for p in line.strip("|").split("|")]
        if len(parts) == 5 and parts[1] in ("A", "B"):
            case, layer, bucket, reason, python = parts
            ROWS[(case, layer)] = (bucket, reason, python)
            if applies(python):
                LEDGER[(case, layer)] = (bucket, reason)


_load()
