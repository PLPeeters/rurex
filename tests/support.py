"""Helpers shared by the differential and cost-scaling test files."""

import ctypes
import sys
import time

import rurex


def same_match(ours, theirs, context):
    """Assert two matches (or two misses) agree on span, regs and groups."""
    assert (ours is None) == (theirs is None), context
    if theirs is None:
        return
    assert ours.span() == theirs.span(), context
    assert tuple(ours.regs) == tuple(theirs.regs), context
    assert ours.groups() == theirs.groups(), context


def best(fn, number, repeat=5):
    """Best-of-`repeat` mean seconds per call of `fn` over `number` calls."""
    best_time = float("inf")
    for _ in range(repeat):
        start = time.perf_counter()
        for _ in range(number):
            fn()
        best_time = min(best_time, (time.perf_counter() - start) / number)
    return best_time


def warm_utf8_cache(text):
    """Fill CPython's UTF-8 cache so the haystack is borrowed, not transcoded."""
    ctypes.pythonapi.PyUnicode_AsUTF8.argtypes = [ctypes.py_object]
    ctypes.pythonapi.PyUnicode_AsUTF8.restype = ctypes.c_char_p
    ctypes.pythonapi.PyUnicode_AsUTF8(text)
    return text


def borrows_bytes_like():
    """Whether one-shot calls read a bytes-like haystack in place.

    True except in the abi3 build, which copies it (ADR-0029). Detected by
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
