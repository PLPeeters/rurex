"""Tests for the EXPECTED.md `python` version condition
(``tests/ledger_version.py``)."""

import sys

import pytest

from ledger_version import applies


@pytest.mark.parametrize(
    ("condition", "version", "expected"),
    [
        ("", (3, 13), True),
        ("", (3, 99), True),
        ("<3.14", (3, 10), True),
        ("<3.14", (3, 13), True),
        ("<3.14", (3, 14), False),
        ("<3.14", (3, 15), False),
        ("<4.0", (3, 15), True),
        ("<3.9", (3, 10), False),
        ("<3.100", (3, 99), True),
    ],
)
def test_applies_to_older_interpreters_only(condition, version, expected):
    assert applies(condition, version) is expected


def test_version_defaults_to_the_running_interpreter():
    major, minor = sys.version_info[:2]
    assert applies(f"<{major}.{minor}") is False
    assert applies(f"<{major}.{minor + 1}") is True


@pytest.mark.parametrize(
    "condition",
    [">=3.14", "<=3.14", "3.14", "<3", "<3.14.1", "< 3.14", "<3.x", "py<3.14"],
)
def test_unsupported_condition_is_rejected(condition):
    with pytest.raises(ValueError, match="bad ledger python condition"):
        applies(condition, (3, 13))
