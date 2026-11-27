"""Parser for the EXPECTED.md ledger.

Exposes LEDGER: {construct_id: bucket} for every construct that does
not simply pass on this interpreter. Buckets: `by-design: <family>`
(mode L mismatch in a documented family), `discuss` (mode E mismatch
not explained by a documented adjustment), `unmapped`. ROWS holds every
row, with its `python` condition (tests/ledger_version.py), for
gen_expected.py.
"""

from __future__ import annotations

import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from ledger_version import applies  # noqa: E402

_LEDGER_PATH = pathlib.Path(__file__).parent / "EXPECTED.md"

ROWS: dict[str, tuple[str, str]] = {}
LEDGER: dict[str, str] = {}


def _load():
    for line in _LEDGER_PATH.read_text().splitlines():
        if not line.startswith("| "):
            continue
        parts = [p.strip() for p in line.strip("|").split("|")]
        if len(parts) == 3 and parts[0] not in ("case", ""):
            case, bucket, python = parts
            ROWS[case] = (bucket, python)
            if applies(python):
                LEDGER[case] = bucket


_load()
