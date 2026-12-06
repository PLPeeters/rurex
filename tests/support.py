"""Helpers shared by the differential and work-counting test files."""

import ctypes


def same_match(ours, theirs, context):
    """Assert two matches (or two misses) agree on span, regs and groups."""
    assert (ours is None) == (theirs is None), context
    if theirs is None:
        return
    assert ours.span() == theirs.span(), context
    assert tuple(ours.regs) == tuple(theirs.regs), context
    assert ours.groups() == theirs.groups(), context


def warm_utf8_cache(text):
    """Fill CPython's UTF-8 cache so the haystack is borrowed, not transcoded."""
    ctypes.pythonapi.PyUnicode_AsUTF8.argtypes = [ctypes.py_object]
    ctypes.pythonapi.PyUnicode_AsUTF8.restype = ctypes.c_char_p
    ctypes.pythonapi.PyUnicode_AsUTF8(text)
    return text
