"""The per-thread `pos` cursor on large warm non-ASCII strings (ADR-0027).

A call on a warm non-ASCII `str` finds the byte offset of `pos` by counting
UCS units from the nearer of the text start and the thread's cursor. The
cursor holds a strong reference to the string it points into, so its
address cannot name another string. These tests check that the answers
equal `re`'s wherever the cursor stands, and that the reference is held
and released as the ADR states.
"""

import gc
import random
import re as stdre
import threading
import time
import weakref

import pytest

import rurex
from support import warm_utf8_cache

# The cursor's threshold in units, and a size well above it.
THRESHOLD = 1 << 14
BIG = 70_000

UNITS = {
    "ucs1": "é",
    "ucs2": "日",
    "ucs4": "\U0001f600",
}


class Text(str):
    """A `str` subclass: it takes the same path and supports weak references."""


def big_text(unit, cls=str, salt="b"):
    # Mixed widths of UTF-8 (1 to 4 bytes) in one string of the kind `unit`
    # forces, with a distinct pattern per salt.
    text = (unit + "a" + salt + " ") * (BIG // 4 + 1)
    return warm_utf8_cache(cls(text.encode().decode()))


def other_big_text():
    return big_text("é", salt="c")


def shifted_text(unit, odd):
    """Same length and storage width for both layouts, different byte offsets.

    `unit` sits at index 0 mod 4 in one layout and at index 1 mod 4 in the
    other, so a byte offset taken from one string and applied to the other
    at an index that is 1 mod 4 is off by `w - 1` bytes, where `w` is the
    UTF-8 width of `unit` (1, 2 or 3 bytes).
    """
    block = "a" + unit + "b " if odd else unit + "ab "
    return warm_utf8_cache((block * (BIG // 4 + 1)).encode().decode())


def spans_equal_re(pattern, reference, text, positions):
    for pos in positions:
        theirs, ours = reference.search(text, pos), pattern.search(text, pos)
        assert (ours is None) == (theirs is None), pos
        if theirs:
            assert ours.span() == theirs.span(), pos


@pytest.mark.parametrize("unit", list(UNITS.values()), ids=list(UNITS))
def test_positions_around_the_cursor_equal_re(unit):
    text = big_text(unit)
    ours, theirs = rurex.compile("b"), stdre.compile("b")
    rng = random.Random(unit)
    # Forwards, backwards, repeated and jumping positions, with `endpos`
    # before, inside and past the text.
    positions = [0, 1, 7, 7, 8, 5, BIG - 3, 3, len(text) - 1, len(text), len(text) + 5]
    positions += [rng.randrange(len(text)) for _ in range(300)]
    for pos in positions:
        for endpos in (None, pos, pos + 9, len(text) // 2, len(text) + 3):
            if endpos is None:
                a, b = ours.search(text, pos), theirs.search(text, pos)
            else:
                a, b = ours.search(text, pos, endpos), theirs.search(text, pos, endpos)
            assert (a is None) == (b is None), (pos, endpos)
            if b:
                assert a.span() == b.span(), (pos, endpos)


def test_two_large_strings_in_turn_each_get_their_own_offsets():
    first, second = big_text("é"), big_text("日", salt="c")
    pairs = [(rurex.compile("b"), stdre.compile("b"), first), (rurex.compile("c"), stdre.compile("c"), second)]
    for pos in range(0, BIG, 997):
        for ours, theirs, text in pairs:
            assert ours.search(text, pos).span() == theirs.search(text, pos).span()


def test_cursor_keeps_its_string_alive_until_the_next_large_string():
    pattern = rurex.compile("b")
    text = big_text("é", cls=Text)
    ref = weakref.ref(text)
    assert pattern.search(text, BIG // 2) is not None
    del text
    gc.collect()
    assert ref() is not None  # the cursor holds it
    assert pattern.search(other_big_text(), BIG // 2, BIG // 2 + 8) is None
    gc.collect()
    assert ref() is None  # replaced, so released


@pytest.mark.parametrize(
    ("units", "held"), [(THRESHOLD - 1, False), (THRESHOLD, True)], ids=["below", "at"]
)
def test_only_strings_of_the_threshold_size_are_held(units, held):
    pattern = rurex.compile("b")
    text = warm_utf8_cache(Text("é" * (units - 1) + "b"))
    ref = weakref.ref(text)
    assert pattern.search(text, units // 2) is not None
    del text
    gc.collect()
    assert (ref() is not None) is held


# Ends at a shallow index so the next string's first call, which is deep,
# is nearer the stale anchor than the text start.
POSITIONS = (BIG // 2 + 1, BIG - 7, 1, 5)


@pytest.mark.parametrize("unit", list(UNITS.values()), ids=list(UNITS))
def test_strings_of_one_length_and_other_layouts_are_read_with_their_own_offsets(unit):
    pattern, reference = rurex.compile("b"), stdre.compile("b")
    text = shifted_text(unit, odd=False)
    address = id(text)
    spans_equal_re(pattern, reference, text, POSITIONS)  # the cursor points here
    del text
    # The cursor keeps the string alive, so nothing can be allocated at its
    # address however much is allocated (no call on these replaces it yet).
    held = [shifted_text(unit, odd=bool(k % 2)) for k in range(60)]
    assert all(id(candidate) != address for candidate in held)
    # The first call below replaces the entry, which frees the first string.
    # These candidates already exist, so none can take its address; that can
    # happen only to the strings allocated after the loop. The entry always
    # comes from the previous string, which has another layout, so an offset
    # kept across strings would be off by `w - 1` bytes here (every index in
    # POSITIONS is 1 mod 4).
    for candidate in held:
        spans_equal_re(pattern, reference, candidate, POSITIONS)
    del held, candidate
    gc.collect()
    for k in range(100):
        spans_equal_re(pattern, reference, shifted_text(unit, odd=bool(k % 2)), POSITIONS)


def test_a_thread_that_exits_leaves_no_held_string():
    pattern = rurex.compile("b")
    made = []

    def work():
        text = big_text("é", cls=Text)
        made.append(weakref.ref(text))
        assert pattern.search(text, BIG // 2) is not None

    thread = threading.Thread(target=work)
    thread.start()
    thread.join()
    # The exiting thread's cursor drops its reference while detached; the
    # release is deferred to the next call that attaches (any rurex call).
    pattern.search("b")
    gc.collect()
    assert made[0]() is None


def test_a_finalizer_that_calls_back_in_runs_after_the_cursor_is_replaced():
    # Releasing the old entry runs this subclass's `__del__`, which reads a
    # large string itself and so takes the cursor's cell while it is released.
    pattern, reference = rurex.compile("b"), stdre.compile("b")
    other = shifted_text("é", odd=True)
    nested = []

    class Noisy(Text):
        def __del__(self):
            nested.append(pattern.search(other, BIG // 2 + 1).span())

    text = warm_utf8_cache(Noisy(shifted_text("é", odd=False)))
    assert pattern.search(text, BIG // 2) is not None
    del text
    assert not nested  # still held
    pattern.search(other_big_text(), BIG // 2)  # replaces the entry, releasing `text`
    expected = reference.search(other, BIG // 2 + 1).span()
    assert nested == [expected]
    assert pattern.search(other, BIG // 2 + 1).span() == expected


def test_threads_sharing_one_string_each_keep_their_own_cursor():
    text = big_text("日")
    pattern, reference = rurex.compile("b"), stdre.compile("b")
    expected = {pos: (m.span() if (m := reference.search(text, pos)) else None) for pos in range(0, BIG, 13)}
    errors = []

    def work(offset):
        try:
            for pos in sorted(expected, key=lambda p: (p * 7 + offset) % BIG):
                m = pattern.search(text, pos)
                assert (m.span() if m else None) == expected[pos], pos
        except BaseException as exc:  # noqa: BLE001 - reported to the main thread
            errors.append(exc)

    threads = [threading.Thread(target=work, args=(k,)) for k in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert not errors


@pytest.mark.parametrize("unit", ["é", "日"], ids=["ucs1", "ucs2"])
def test_a_shallow_call_after_a_deep_one_counts_from_the_text_start(unit):
    # The cursor stands near the end of a 1M-unit string; a call at `pos` 5
    # is nearer the text start, so it must not count back over the whole
    # string (12 to 33 µs here, against 0.2 µs).
    pattern = rurex.compile("b")
    text = warm_utf8_cache((unit + "ab ") * 250_000)
    deep, shallow = len(text) - 7, 5

    def call_after_deep(at):
        pattern.search(text, deep)
        start = time.perf_counter()
        pattern.match(text, at)
        return time.perf_counter() - start

    after_deep = min(call_after_deep(shallow) for _ in range(300))
    # The same call with the cursor already beside it.
    pattern.match(text, shallow)
    start = time.perf_counter()
    for _ in range(300):
        pattern.match(text, shallow)
    beside = (time.perf_counter() - start) / 300
    assert after_deep < 10 * beside + 3e-6, (after_deep, beside)
