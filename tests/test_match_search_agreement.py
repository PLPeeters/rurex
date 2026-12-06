"""`match` and `search` agree wherever both can answer, over the rust-regex corpus.

`match` runs on a separate start-anchored engine that restates the flag
and syntax configuration of the unanchored one (ADR-0026). Any drift
between the two shows up as a disagreement here: the anchored answer at
`pos` must be the unanchored answer whenever that starts at `pos`, and
must be `None` otherwise. The inputs are the vendored corpus of ADR-0010
(patterns, haystacks and the case-insensitive option; no expected spans),
each compiled with several flag sets so that every setting the anchored
engine restates is switched on at least once, both through the flags
argument and through the pattern's own inline flags (ASCII only for `str`
patterns, as a `bytes` pattern is always ASCII).
"""

import pathlib
import sys

import pytest

import rurex
from support import same_match

sys.path.insert(0, str(pathlib.Path(__file__).parent / "rustregex"))
from corpus import IGNORECASE, load_cases, unescape_haystack  # noqa: E402

CASES = [c for c in load_cases() if not c.multi]
# Extra compile flags, OR'd with the case's own: none, each of multi-line,
# dot-all and verbose alone, and the three together. `str` patterns also
# get ASCII, which turns Unicode classes off.
EXTRA_FLAGS = [0, rurex.M, rurex.S, rurex.X, rurex.M | rurex.S | rurex.X]


def _inputs(case):
    """The (pattern, haystack) pairs a case supports: bytes for an
    `unescape` case, `str` otherwise, plus `bytes` when both are ASCII."""
    pattern = case.patterns[0]
    if case.unescape:
        yield pattern.encode(), unescape_haystack(case.haystack)
        return
    yield pattern, case.haystack
    if pattern.isascii() and case.haystack.isascii():
        yield pattern.encode(), case.haystack.encode()


def _windows(n):
    """`(pos, endpos)` pairs: the ends, the middle and the inside of the
    text, each with the default end, an empty window and a shorter one."""
    for pos in sorted({0, min(1, n), n // 2, max(n - 1, 0), n}):
        for endpos in sorted({None, pos, (pos + n) // 2, n}, key=lambda e: e or 0):
            yield pos, endpos


@pytest.mark.parametrize("case", CASES, ids=lambda c: c.case_id)
def test_match_is_the_search_that_starts_at_pos(case):
    base = IGNORECASE if case.opt("case-insensitive") else 0
    compiled = 0
    for pattern, haystack in _inputs(case):
        extra = EXTRA_FLAGS + ([rurex.A] if isinstance(pattern, str) else [])
        for flags in extra:
            try:
                rx = rurex.compile(pattern, base | flags)
            except rurex.error:
                continue
            compiled += 1
            for pos, endpos in _windows(len(haystack)):
                found = rx.search(haystack, pos, endpos)
                same_match(
                    rx.match(haystack, pos, endpos),
                    found if found is not None and found.start() == pos else None,
                    (case.case_id, pattern, flags, haystack, pos, endpos),
                )
    if not compiled:
        pytest.skip("rurex does not compile the pattern")
