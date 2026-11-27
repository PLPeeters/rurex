"""Helpers shared by the differential and work-counting test files."""

import pathlib
import sys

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


def seen_elsewhere():
    """Make another string the last cold one this thread read through its end.

    The fill trigger keys on that string's address, length and width. The
    call must get past the prefilter (a non-ASCII first byte disables it)
    and read to the end of the string, or it would not write the record.
    """
    rurex.search("é", "é".join(["", "", "", "", "", "", "", ""]))


def borrows_bytes_like():
    """Whether one-shot calls read a bytes-like haystack in place.

    True except in the abi3 build, which copies it (ADR-0031). Detected by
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
