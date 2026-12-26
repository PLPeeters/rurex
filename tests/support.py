"""Helpers shared by the differential and work-counting test files."""

import pathlib
import re as stdre
import sys

import pytest

import rurex

# The UTF-8 cache warmer is the benchmark harness's; there is exactly one
# implementation, because "is this haystack warm" must mean the same thing
# in a test and in a measured point.
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "benchmarks"))

from suite import warm_utf8_cache  # noqa: E402,F401


def same_match(ours, theirs, context):
    """Assert two matches (or two misses) agree on span, regs and groups."""
    assert (ours is None) == (theirs is None), context
    if theirs is None:
        return
    assert ours.span() == theirs.span(), context
    assert tuple(ours.regs) == tuple(theirs.regs), context
    assert ours.groups() == theirs.groups(), context


def raised(compile_, pattern, flags=0):
    """What the pattern error from `compile_(pattern, flags)` reports."""
    with pytest.raises((stdre.error, rurex.error)) as caught:
        compile_(pattern, flags)
    e = caught.value
    return (str(e), e.msg, e.pos, e.lineno, e.colno, e.pattern)


def recorded_error(pattern, msg, pos):
    """What `raised` gives for the error `msg` at `pos` in `pattern`."""
    newline = "\n" if isinstance(pattern, str) else b"\n"
    lineno = pattern.count(newline, 0, pos) + 1
    colno = pos - pattern.rfind(newline, 0, pos)
    text = f"{msg} at position {pos}"
    if newline in pattern:
        text += f" (line {lineno}, column {colno})"
    return (text, msg, pos, lineno, colno, pattern)


def assert_error(pattern, msg, pos, flags=0, compile_=rurex.compile):
    """Assert that `compile_` raises an error recorded from Python 3.13,
    and on 3.13 and later that `re` raises it too."""
    recorded = recorded_error(pattern, msg, pos)
    ours = raised(compile_, pattern, flags)
    assert ours == recorded, (ours, recorded)
    if sys.version_info >= (3, 13):
        theirs = raised(stdre.compile, pattern, flags)
        assert theirs == recorded, (
            "recorded error drifted from this interpreter's re",
            theirs,
            recorded,
        )


def seen_elsewhere():
    """Make another string the last cold one this thread read through its end.

    The fill trigger keys on that string's address, length and width. The
    call must get past the prefilter (a non-ASCII first byte disables it)
    and read to the end of the string, or it would not write the record.
    """
    rurex.search("é", "é".join(["", "", "", "", "", "", "", ""]))


def borrows_bytes_like():
    """Whether one-shot calls read a bytes-like haystack in place.

    True except in the abi3 build, which copies it. Detected by
    the call holding its buffer: a resize from `repl` is refused only then.
    """
    probe = bytearray(b"a")
    try:
        rurex.sub(b"a", lambda m: probe.append(0) or b"", probe)
    except BufferError:
        return True
    return False


def gil_enabled():
    """False on a free-threaded build running without the GIL."""
    return getattr(sys, "_is_gil_enabled", lambda: True)()
