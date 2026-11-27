"""Python-version conditions for the EXPECTED.md ledgers.

A ledger row's optional `python` cell says which interpreters the row
applies to; an empty cell means all of them. The only form is
`<X.Y` ("interpreters older than X.Y"), the shape every row needs so
far: newer stdlib `re` releases adopted engine behavior, so the
disagreement a row records exists only on older interpreters.

On an interpreter a condition excludes, the loaders treat the row as
absent, so the case must pass there.
"""

import re
import sys

_CONDITION = re.compile(r"<(\d+)\.(\d+)")


def applies(condition, version=None):
    """Whether a ledger row with this condition applies on `version`
    (`(major, minor)`; the running interpreter by default)."""
    if not condition:
        return True
    m = _CONDITION.fullmatch(condition)
    if m is None:
        raise ValueError(
            f"bad ledger python condition {condition!r}: expected '<X.Y'"
        )
    if version is None:
        version = sys.version_info[:2]
    return tuple(version) < (int(m[1]), int(m[2]))
