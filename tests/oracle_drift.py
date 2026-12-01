"""Version drift of the live `re` oracle.

The parity ledgers (tests/rustregex/EXPECTED.md, tests/divergences/
EXPECTED.md) are triaged on Python 3.13, the version whose `re`
semantics rurex documents (spec/docs/api.md). Where an older or newer
stdlib `re` answers a case differently, rurex is unchanged and the
oracle moved. Each suite lists those cases in its own drift table, and
`apply_drift` turns the 3.13 ledger into the ledger for the running
interpreter. Entries are exact in both directions: a row removed here
makes a failing case fail the suite, a row added here makes a passing
case stale.

A drift entry is `(first, until, key, row)`: on interpreters with
`first <= (major, minor) < until`, `row` replaces the 3.13 ledger row
for `key`, or removes it when `row` is None.
"""

import sys


def apply_drift(ledger, drift, version=None):
    version = version or sys.version_info[:2]
    for first, until, key, row in drift:
        if not first <= version < until:
            continue
        if row is None:
            del ledger[key]
        else:
            ledger[key] = row
