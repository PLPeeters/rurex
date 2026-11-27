"""A cold non-ASCII `str` is transcoded for the `[pos, endpos)` window only.

Ticket 07 / ADR-0034. Three behaviors are under test:

- results at the window edges still equal `re` (`\\b`, `^`/`$`, multiline,
  astral characters, lone surrogates), because the window keeps one
  character of context before `pos`;
- a call with a small window costs O(window), not O(len), and a call whose
  window holds no possible match still does not transcode;
- a call with no `endpos` on a string it saw just before fills CPython's
  UTF-8 cache, so a loop over one string reads it warm.
"""

import re as stdre
import sys

import pytest

import rurex
from support import same_match, seen_elsewhere, warm_utf8_cache


def cold(text):
    """A fresh str object with the same text, so its UTF-8 cache is cold."""
    return text.encode("utf-8", "surrogatepass").decode("utf-8", "surrogatepass")


def has_surrogate(text):
    return any("\ud800" <= c <= "\udfff" for c in text)


class Sub(str):
    pass


TEXTS = [
    "été àb é ab éé",
    "ab é-b ab\u2028c  d",
    "مرحبا بك ab مرحبا",
    "\U0001f600a \U0001f600b a\U0001f600",
    "a\ud800b \udfffc é",
    "\ud800\ud800 é a\ud800",
    "ab\nc é\nd\n\né",
]
# Patterns that look behind or ahead, so a window edge matters.
PATTERNS = [
    r"\b\w+",
    r"\w+\b",
    r"\B\w",
    r"\w\B",
    r"^\w",
    r"(?m)^.",
    r"(?m).$",
    r"(?m)^$",
    r"^",
    r"[^a]",
    r"(\w)(\w)?",
    r"é|\b",
    r"",
]
SPOTS = [0, 1, 2, 3, 5, 8, 20, 99]
# `endpos < pos` is a documented divergence (api.md), so it is not compared.
WINDOWS = [(p, e) for p in SPOTS for e in [None, *SPOTS] if e is None or e >= p]


def bounds(pos, endpos):
    return (pos,) if endpos is None else (pos, endpos)


def spans(matches):
    return [(m.span(), tuple(m.regs), m.groups()) for m in matches]


@pytest.mark.parametrize("text", TEXTS, ids=ascii)
@pytest.mark.parametrize("pattern", PATTERNS)
def test_window_edges_equal_re(text, pattern):
    ours, theirs = rurex.compile(pattern), stdre.compile(pattern)
    for pos, endpos in WINDOWS:
        window = bounds(pos, endpos)
        ctx = (text, pattern, pos, endpos)
        for method in ("search", "match"):
            same_match(
                getattr(ours, method)(cold(text), *window),
                getattr(theirs, method)(text, *window),
                (method, ctx),
            )
        # `fullmatch` with pos > 0 sees no context before `pos` (api.md,
        # "Semantic differences"), so it is checked against `re` at pos 0
        # and, past it, against the same call on a warm string. A string
        # with a lone surrogate has no warm string to compare with, so its
        # `fullmatch` past pos 0 is not checked here (the stand-in path is
        # covered by every other method above).
        if pos == 0:
            same_match(
                ours.fullmatch(cold(text), *window),
                theirs.fullmatch(text, *window),
                ("fullmatch", ctx),
            )
        elif not has_surrogate(text):
            same_match(
                ours.fullmatch(cold(text), *window),
                ours.fullmatch(warm_utf8_cache(cold(text)), *window),
                ("fullmatch", ctx),
            )
        assert ours.findall(cold(text), *window) == theirs.findall(text, *window), ctx
        assert spans(ours.finditer(cold(text), *window)) == spans(
            theirs.finditer(text, *window)
        ), ctx
        assert ours.count(cold(text), *window) == len(
            list(theirs.finditer(text, *window))
        ), ctx
        o, t = ours.scanner(cold(text), *window), theirs.scanner(text, *window)
        for _ in range(3):
            same_match(o.search(), t.search(), ("scanner", ctx))


@pytest.mark.parametrize("text", TEXTS, ids=ascii)
def test_subclass_window_edges_equal_re(text):
    ours, theirs = rurex.compile(r"\b\w+"), stdre.compile(r"\b\w+")
    for pos, endpos in [(1, 4), (2, None), (0, 3), (5, 6)]:
        window = bounds(pos, endpos)
        same_match(
            ours.search(Sub(cold(text)), *window), theirs.search(text, *window), window
        )


@pytest.mark.parametrize("text", TEXTS, ids=ascii)
@pytest.mark.parametrize(
    "pattern", [r"(?mR:^.$)", r"(?mR:^)", r"(?mR:$)", r"(?R:\w)", r"(?mR:^\w+$)"]
)
def test_crlf_window_edges_equal_the_warm_answer(text, pattern):
    # `re` has no CRLF mode, so the reference is the same call on the same
    # text with CPython's UTF-8 cache warm (whole string, no window).
    text = text.replace("\n", "\r\n") + "\r\né\r"
    if has_surrogate(text):
        pytest.skip("a warm cache cannot hold a lone surrogate")
    compiled = rurex.compile(pattern)
    for pos, endpos in WINDOWS:
        window = bounds(pos, endpos)
        for method in ("search", "match", "fullmatch"):
            same_match(
                getattr(compiled, method)(cold(text), *window),
                getattr(compiled, method)(warm_utf8_cache(cold(text)), *window),
                (method, text, pattern, window),
            )
        assert spans(compiled.finditer(cold(text), *window)) == spans(
            compiled.finditer(warm_utf8_cache(cold(text)), *window)
        )


def test_collision_outside_the_window_is_not_seen():
    # U+F0000 is the stand-in for a lone surrogate, so a string holding
    # both cannot be transcoded whole (see `api.md`). A window that does not
    # reach the real U+F0000 reads like `re`; the whole string still raises.
    text = "é\U000f0000é\ud800é"
    ours, theirs = rurex.compile("é"), stdre.compile("é")
    for window in [(0, 1), (2, 3), (3, 5), (4, 5)]:
        same_match(ours.search(cold(text), *window), theirs.search(text, *window), window)
    with pytest.raises(UnicodeEncodeError):
        ours.search(cold(text))


@pytest.mark.parametrize("make", [cold, lambda t: Sub(cold(t))], ids=["str", "subclass"])
def test_the_collision_scan_covers_the_window_only(counted, make):
    # ADR-0033 scans for the stand-in block once, at the first lone
    # surrogate; the units it covers are the window being transcoded. A real
    # U+F0000 at the start and a lone surrogate at unit 100.
    text = "\U000f0000" + "\U0001f600" * 99 + "\ud800" + "\U0001f600" * 99
    ours, theirs = rurex.compile("."), stdre.compile(".")

    def scans(window):
        return counted(lambda: ours.search(make(text), *window))["scanned"]

    assert scans((0, 50)) == 0  # no surrogate in the window: no scan
    for window in [(50, 150), (101, 150), (100, 101)]:  # the block is outside
        same_match(ours.search(make(text), *window), theirs.search(text, *window), window)
        assert scans(window) == 1
    for window in [(0, 150), (0,), ()]:  # both are inside
        with pytest.raises(UnicodeEncodeError):
            ours.search(make(text), *window)


@pytest.mark.parametrize("method", ["search", "match", "fullmatch", "findall", "count"])
def test_prefilter_looks_at_the_window_only(method):
    # `q` occurs once, outside the window. The window holds the stand-in
    # character and a lone surrogate, so transcoding it (or the whole
    # string) would raise; the prefilter must answer "no match" from the
    # window alone.
    text = "é\U000f0000\ud800q"
    out = getattr(rurex.compile("q"), method)(cold(text), 2, 3)
    assert out in (None, [], 0)


# A string that holds a lone surrogate never has a UTF-8 cache, so every
# call on it goes through the cold transcode. A pattern that names the
# stand-in block disables the mapping, and the transcode raises only when
# the units it reads, `[pos - 1, endpos)`, hold the surrogate.
BLOCK_PATTERNS = ["\U000f0000", r"\p{Co}"]
SURROGATE_AT = 10


@pytest.mark.parametrize("pattern", BLOCK_PATTERNS, ids=ascii)
@pytest.mark.parametrize(
    "window, raises",
    [
        ((0, 5), False),
        ((0, SURROGATE_AT), False),
        ((SURROGATE_AT + 2,), False),
        ((0, SURROGATE_AT + 1), True),
        ((SURROGATE_AT,), True),
        ((SURROGATE_AT + 1,), True),  # the character before `pos` is read
        ((0,), True),
    ],
    ids=str,
)
def test_a_block_naming_pattern_sees_a_lone_surrogate_only_inside_the_window(
    pattern, window, raises
):
    text = "é" * SURROGATE_AT + "\ud800" + "é" * 10
    compiled = rurex.compile(pattern)
    if raises:
        with pytest.raises(UnicodeEncodeError):
            compiled.search(cold(text), *window)
    else:
        # The text holds no private-use character, so `re` finds nothing.
        assert compiled.search(cold(text), *window) is None


def test_no_match_on_a_cold_string_does_not_transcode():
    text = "é\U000f0000\ud800é"  # cannot be transcoded, whole or in part
    assert rurex.compile("q").search(cold(text)) is None


# --- cost scaling ----------------------------------------------------------

BIG = 1_000_000
WINDOW = 8


@pytest.mark.parametrize("call", ["search", "match", "findall", "count"])
@pytest.mark.parametrize("pattern", ["a+", "q+"])
@pytest.mark.parametrize("where", [0, BIG // 2, BIG - 20])
def test_small_window_work_does_not_follow_string_length(counted, call, pattern, where):
    # The string holds `q` once, near its end and outside every window. The
    # prefilter of `q+` must answer "no match" from the window alone, so
    # nothing is transcoded: a prefilter over the whole string would find
    # that `q` and transcode the window anyway. (The prefilter takes only
    # an ASCII first byte, so `é` would not do.) For `a+` the window is
    # transcoded and scanned.
    def make(n):
        return "é" + "ba" * (n // 2 - 2) + "qé"

    def work(n, at):
        s = cold(make(n))
        fn = getattr(rurex.compile(pattern), call)
        return counted(lambda: fn(s, at, at + WINDOW))

    small = work(40, min(where, 20))
    big = work(BIG, where)
    assert big["transcoded"] == small["transcoded"] <= WINDOW + 1  # one context character
    assert big["walked"] == small["walked"]
    if pattern == "q+":
        assert big["transcoded"] == 0


# --- fill on reuse ---------------------------------------------------------


def test_seen_elsewhere_resets_the_fill_trigger():
    # The helper the fill tests rely on for isolation: a string the thread
    # already read once is read "for the first time" again after it. Without
    # a record written by the helper the second search below would fill.
    s = cold("é" + "a" * 5000)
    pattern = rurex.compile(r"a+")
    pattern.search(s)
    seen_elsewhere()
    before = sys.getsizeof(s)
    pattern.search(s)
    assert sys.getsizeof(s) == before
    pattern.search(s)
    assert sys.getsizeof(s) > before


def test_second_call_without_endpos_fills_the_utf8_cache():
    text = "é" + "a" * 20_000 + "é"
    pattern = rurex.compile(r"a+")
    seen_elsewhere()
    s = cold(text)
    before = sys.getsizeof(s)
    assert pattern.search(s).span() == (1, 20_001)
    assert sys.getsizeof(s) == before, "the first call must not fill the cache"
    assert pattern.search(s).span() == (1, 20_001)
    assert sys.getsizeof(s) > before, "the second call fills the cache"
    assert pattern.search(s).span() == (1, 20_001)


def test_explicit_window_calls_never_fill_the_utf8_cache():
    seen_elsewhere()
    s = cold("é" + "a" * 20_000 + "é")
    before = sys.getsizeof(s)
    pattern = rurex.compile(r"a+")
    for _ in range(5):
        assert pattern.search(s, 1, 100).span() == (1, 100)
    assert sys.getsizeof(s) == before


def test_a_different_string_in_between_resets_the_fill_trigger():
    seen_elsewhere()
    a, b = cold("é" + "a" * 5000), cold("é" + "a" * 5001)
    pattern = rurex.compile(r"a+")
    sizes = sys.getsizeof(a), sys.getsizeof(b)
    for s in (a, b, a, b):
        pattern.search(s)
    assert (sys.getsizeof(a), sys.getsizeof(b)) == sizes


def test_a_string_at_the_address_of_a_filled_one_is_filled_too(counted):
    # A fill leaves a warm string, whose later reads never touch the
    # trigger record. If the record survived the fill, a new string of the
    # same length and kind at the freed address would match it as "already
    # tried" on every call, never fill, and transcode its tail each time.
    # `encode().decode()` is the copy that makes the allocator reuse the
    # address; `cold` with its error handler does not.
    text = "é" + "a" * 5000 + "é"
    pattern = rurex.compile(r"a+")
    for _ in range(200):
        a = text.encode().decode()
        pattern.search(a)
        pattern.search(a)
        address = id(a)
        del a
        b = text.encode().decode()
        if id(b) == address:
            break
    else:
        pytest.skip("the allocator did not reuse the freed address")
    before = sys.getsizeof(b)
    work = [counted(lambda: pattern.search(b, pos))["transcoded"] for pos in range(1, 6)]
    assert sys.getsizeof(b) > before, "b is filled"
    assert work[-1] == 0, work


def test_a_lone_surrogate_string_is_not_filled_and_still_answers_like_re():
    seen_elsewhere()
    text = "é\ud800" + "a" * 5000
    s = cold(text)
    before = sys.getsizeof(s)
    ours, theirs = rurex.compile(r"a+|[^a]"), stdre.compile(r"a+|[^a]")
    for _ in range(5):
        same_match(ours.search(s), theirs.search(text), "surrogate")
        same_match(ours.search(s, 1), theirs.search(text, 1), "surrogate")
    assert sys.getsizeof(s) == before


def test_the_filled_cache_gives_the_same_answers_as_re():
    seen_elsewhere()
    text = "é" + "ab " * 4000 + "é"
    s = cold(text)
    ours, theirs = rurex.compile(r"\b\w+\b"), stdre.compile(r"\b\w+\b")
    for pos in (0, 1, 2, 3, 4, 5, 5000, 12000, 12001):
        for _ in range(3):
            same_match(ours.search(s, pos), theirs.search(text, pos), pos)
            same_match(ours.match(s, pos), theirs.match(text, pos), pos)
    assert ours.findall(s) == theirs.findall(text)


def test_threads_sharing_a_cold_string_fill_one_cache_and_agree_with_re():
    # The fill is CPython's own lazy cache fill, guarded for free-threaded
    # builds. Every thread must see the answer `re` gives, and the string
    # must end up with the one cache a single-thread fill leaves.
    from concurrent.futures import ThreadPoolExecutor

    text = "é" + "ab " * 3000 + "é"
    shared = cold(text)
    cold_size = sys.getsizeof(shared)
    ours, theirs = rurex.compile(r"\b\w+\b"), stdre.compile(r"\b\w+\b")
    expected = [theirs.search(text, pos).span() for pos in (0, 1, 4, 7)]

    def work(_):
        for _ in range(200):
            got = [ours.search(shared, pos).span() for pos in (0, 1, 4, 7)]
            assert got == expected
        return True

    with ThreadPoolExecutor(8) as pool:
        assert all(pool.map(work, range(8)))
    filled_size = sys.getsizeof(warm_utf8_cache(cold(text)))
    assert sys.getsizeof(shared) == filled_size > cold_size
