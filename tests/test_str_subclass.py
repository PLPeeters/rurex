"""`str` subclasses are read like exact `str` and answer like `re`.

A subclass instance is not a compact PEP 393 object. It used to fall
back to CPython's UTF-8 encoder, which cannot hold a lone surrogate, so
`rurex.compile("c").search(Sub("ab\\ud800cd"))` raised
`UnicodeEncodeError` while the same text as an exact `str` matched. These
tests are differential: every answer is compared with stdlib `re`, for a
subclass of each storage width, with a lone surrogate, and with CPython's
UTF-8 cache warm and cold.
"""

import re as stdre
import subprocess
import sys

import pytest

import rurex
from support import seen_elsewhere, warm_utf8_cache


class Sub(str):
    pass


TEXTS = [
    "abcabc",  # ASCII
    "héllo c wörld c",  # UCS-1
    "مرحبا c م",  # UCS-2
    "\U0001f600 c \U0001f600 c",  # UCS-4
    "ab\ud800cd",  # lone surrogate in UCS-2 storage
    "\ud800c\udfffc",
    "a\ud800b\U0001f600c",  # lone surrogate in UCS-4 storage
    "café \ud800 c",
]
# Empty and one-character subclass instances: zero-length data, an ASCII
# character and a UCS-1 character. These must answer like `re` too.
SMALL = {
    "empty-from-empty-str": Sub(""),
    "empty-no-argument": Sub(),
    "ascii-char": Sub("a"),
    "latin1-char": Sub("é"),
}
PATTERNS = ["c", "(c)", r"(?P<x>\w)c?", ".", r"[^a]", r"$", r"\w+", "c|"]


def haystacks():
    for name, text in SMALL.items():
        yield pytest.param(text, id="small-" + name)
    for text in TEXTS:
        yield pytest.param(Sub(text), id="cold-" + ascii(text))
        # A string whose UTF-8 cache CPython filled is borrowed, not
        # transcoded. A lone surrogate cannot be encoded, so it stays cold.
        if not any("\ud800" <= ch <= "\udfff" for ch in text):
            yield pytest.param(warm_utf8_cache(Sub(text)), id="warm-" + ascii(text))


def same_match(ours, theirs):
    assert (ours is None) == (theirs is None)
    if theirs is None:
        return
    assert ours.string is theirs.string
    assert type(ours.string) is type(theirs.string)
    assert ours.span() == theirs.span()
    assert tuple(ours.regs) == tuple(theirs.regs)
    assert ours.pos == theirs.pos
    assert ours.endpos == theirs.endpos
    assert ours.group() == theirs.group()
    assert ours.groups() == theirs.groups()
    assert ours.groupdict() == theirs.groupdict()
    assert ours.lastindex == theirs.lastindex
    assert ours.lastgroup == theirs.lastgroup
    for i in range(theirs.re.groups + 1):
        assert ours.span(i) == theirs.span(i)
        assert ours.group(i) == theirs.group(i)
        assert type(ours.group(i)) is type(theirs.group(i))
        assert ours[i] == theirs[i]
        assert type(ours[i]) is type(theirs[i])
    # `expand` fails on a lone surrogate in the expanded text for an exact
    # `str` too (the template result is read back as UTF-8). The expected
    # text is built by hand: on 3.10 `re` itself calls `__getitem__`
    # on a subclass in `Match.expand`.
    if not any("\ud800" <= ch <= "\udfff" for ch in theirs.group()):
        assert ours.expand(r"[\g<0>]") == "[" + theirs.group() + "]"


def same_value(ours, theirs):
    """Equal values of the exact same types, containers included."""
    assert type(ours) is type(theirs)
    assert ours == theirs
    if isinstance(theirs, (list, tuple)):
        for a, b in zip(ours, theirs):
            same_value(a, b)


@pytest.mark.parametrize("text", list(haystacks()))
@pytest.mark.parametrize("pattern", PATTERNS)
class TestEveryMethodMatchesRe:
    @pytest.mark.parametrize("method", ["search", "match", "fullmatch"])
    def test_single_match(self, method, pattern, text):
        for window in [(), (1,), (1, 4), (0, 99)]:
            same_match(
                getattr(rurex.compile(pattern), method)(text, *window),
                getattr(stdre.compile(pattern), method)(text, *window),
            )
        same_match(
            getattr(rurex, method)(pattern, text), getattr(stdre, method)(pattern, text)
        )

    def test_prefixmatch_and_is_match(self, pattern, text):
        ours = rurex.compile(pattern)
        theirs = stdre.compile(pattern)
        same_match(ours.prefixmatch(text), theirs.match(text))
        assert ours.is_match(text) is (theirs.search(text) is not None)

    def test_findall(self, pattern, text):
        for window in [(), (1,), (1, 4)]:
            same_value(
                rurex.compile(pattern).findall(text, *window),
                stdre.compile(pattern).findall(text, *window),
            )
        same_value(rurex.findall(pattern, text), stdre.findall(pattern, text))

    def test_finditer_and_count(self, pattern, text):
        for window in [(), (1,), (1, 4)]:
            ours = list(rurex.compile(pattern).finditer(text, *window))
            theirs = list(stdre.compile(pattern).finditer(text, *window))
            assert len(ours) == len(theirs)
            for a, b in zip(ours, theirs):
                same_match(a, b)
            assert rurex.compile(pattern).count(text, *window) == len(theirs)

    def test_scanner(self, pattern, text):
        for method in ["search", "match"]:
            ours = getattr(rurex.compile(pattern).scanner(text), method)
            theirs = getattr(stdre.compile(pattern).scanner(text), method)
            for _ in range(len(text) + 2):
                a, b = ours(), theirs()
                same_match(a, b)
                if b is None:
                    break

    @pytest.mark.parametrize("maxsplit", [0, 1])
    def test_split(self, pattern, text, maxsplit):
        same_value(
            rurex.compile(pattern).split(text, maxsplit),
            stdre.compile(pattern).split(text, maxsplit),
        )
        same_value(
            rurex.split(pattern, text, maxsplit=maxsplit),
            stdre.split(pattern, text, maxsplit=maxsplit),
        )

    @pytest.mark.parametrize("count", [0, 1])
    # A callable that returns text holding a lone surrogate fails for an
    # exact `str` too (the result is read back as UTF-8); `ord` still
    # reads the surrogate from the match.
    @pytest.mark.parametrize("repl", ["-", r"<\g<0>>", lambda m: str(ord(m.group(0)[:1] or " "))])
    def test_sub_and_subn(self, pattern, text, repl, count):
        ours = rurex.compile(pattern)
        theirs = stdre.compile(pattern)
        same_value(ours.sub(repl, text, count), theirs.sub(repl, text, count))
        same_value(ours.subn(repl, text, count), theirs.subn(repl, text, count))
        same_value(
            rurex.sub(pattern, repl, text, count=count),
            stdre.sub(pattern, repl, text, count=count),
        )


SET_PATTERNS = [["c", r"\w+", "@x"], [r"(c)", "^$"], []]


@pytest.mark.parametrize("text", list(haystacks()))
@pytest.mark.parametrize("patterns", SET_PATTERNS)
def test_regex_set_matches_the_exact_str_answer(patterns, text):
    """`re` has no set, so the reference is the same text as an exact `str`."""
    pattern_set = rurex.compile_set(patterns)
    exact = str(text)
    assert pattern_set.is_match(text) is pattern_set.is_match(exact)
    assert pattern_set.matches(text) == pattern_set.matches(exact)


def test_the_reported_case():
    text = Sub("ab\ud800cd")
    match = rurex.compile("c").search(text)
    assert match.span() == stdre.compile("c").search(text).span() == (3, 4)
    assert match.string is text


def test_surrogate_group_text_is_restored():
    text = Sub("a\ud800b")
    ours = rurex.compile(r"(.)b").search(text)
    assert ours.group(1) == "\ud800"
    assert rurex.sub(r"b", "-", text) == "a\ud800-"


# A subclass instance fills CPython's UTF-8 cache on its first use, as it
# did before ADR-0032, so a reused instance is encoded once. An exact
# `str` is filled only by a second read through its end (ADR-0034).
# `sys.getsizeof` counts the cache.
COLD = ["héllo c wörld", "مرحبا c م", "\U0001f600 c \U0001f600"]
ENTRIES = {
    "search": lambda p, h: p.search(h),
    "findall": lambda p, h: p.findall(h),
    "finditer": lambda p, h: list(p.finditer(h)),
    "scanner": lambda p, h: p.scanner(h).search(),
    "split": lambda p, h: p.split(h),
    "sub": lambda p, h: p.sub("-", h),
    "is_match": lambda p, h: p.is_match(h),
    "count": lambda p, h: p.count(h),
    "set.is_match": lambda p, h: rurex.compile_set([p.pattern]).is_match(h),
    "set.matches": lambda p, h: rurex.compile_set([p.pattern]).matches(h),
    "module.search": lambda p, h: rurex.search(p.pattern, h),
    "module.sub": lambda p, h: rurex.sub(p.pattern, "-", h),
}
# Prefilter-driven entries: a pattern whose required byte is absent
# answers without reading the text at all.
NO_MATCH_ENTRIES = ["search", "findall", "split", "sub", "is_match", "count"]


def fresh_exact(text):
    """An exact `str` with a cold cache that is not interned or shared."""
    return "".join([text[:2], text[2:]])


@pytest.mark.parametrize("text", COLD)
@pytest.mark.parametrize("entry", ENTRIES)
def test_a_reused_cold_subclass_is_encoded_once(counted, entry, text):
    hay = Sub(text)
    pattern = rurex.compile("c")
    cold_size = sys.getsizeof(hay)
    call = lambda: ENTRIES[entry](pattern, hay)
    first = counted(call)
    # The fill keeps a separate UTF-8 buffer, which `__sizeof__` reports,
    # so the object grows once it has been encoded.
    assert sys.getsizeof(hay) > cold_size
    assert first["transcoded"] == 0
    assert counted(call)["transcoded"] == 0


@pytest.mark.parametrize("text", COLD)
@pytest.mark.parametrize("entry", NO_MATCH_ENTRIES)
def test_a_prefiltered_no_match_does_not_fill_a_subclass(counted, entry, text):
    hay = Sub(text)
    pattern = rurex.compile("Q")
    cold_size = sys.getsizeof(hay)
    work = counted(lambda: ENTRIES[entry](pattern, hay))
    assert sys.getsizeof(hay) == cold_size
    assert work["transcoded"] == 0


@pytest.mark.parametrize("text", COLD)
@pytest.mark.parametrize("entry", ENTRIES)
def test_an_exact_str_is_transcoded_and_not_filled_by_its_first_call(
    counted, entry, text
):
    # Only a second read through the end fills an exact `str`
    # (`fill_on_reuse`, ADR-0034); a subclass fills on its first one.
    seen_elsewhere()
    hay = fresh_exact(text)
    pattern = rurex.compile("c")
    cold_size = sys.getsizeof(hay)
    assert counted(lambda: ENTRIES[entry](pattern, hay))["transcoded"] > 0
    assert sys.getsizeof(hay) == cold_size


SUBCLASS_LEN = 20_002


@pytest.mark.parametrize("window", [(3,), (0, SUBCLASS_LEN), ()], ids=str)
def test_a_subclass_fills_on_its_first_read_through_the_end(counted, window):
    # A subclass never needs the reuse fill: its first read to the end fills.
    seen_elsewhere()
    hay = Sub("é" + "a" * 20_000 + "é")
    cold_size = sys.getsizeof(hay)
    work = counted(lambda: rurex.compile("a+").search(hay, *window))
    assert sys.getsizeof(hay) > cold_size
    assert work["transcoded"] == 0


@pytest.mark.parametrize("window", [(1, 4), (0, 5), (3, SUBCLASS_LEN - 1)], ids=str)
def test_a_subclass_window_that_stops_short_of_the_end_is_transcoded_not_filled(
    counted, window
):
    # A fill buys a windowed call nothing, and the surrogate probe it needs
    # reads the whole string, so a windowed loop would cost O(len) per call.
    hay = Sub("é" + "a" * 20_000 + "é")
    cold_size = sys.getsizeof(hay)
    for _ in range(2):
        work = counted(lambda: rurex.compile("a+").search(hay, *window))
        assert work["transcoded"] == window[1] - max(window[0] - 1, 0)
        assert sys.getsizeof(hay) == cold_size


@pytest.mark.parametrize("width", [2, 4], ids=["ucs2", "ucs4"])
def test_a_surrogate_subclass_transcodes_only_its_window(counted, width):
    # The fill is skipped for the surrogate, so the call must not fall back
    # to transcoding the whole string: only `[pos - 1, endpos)` is read.
    ch = "é" if width == 2 else "\U0001f600"
    hay = Sub(ch * 20_000 + "\ud800" + ch * 20_000)
    cold_size = sys.getsizeof(hay)
    ours, theirs = rurex.compile(ch), stdre.compile(ch)
    work = counted(lambda: ours.search(hay, 100, 108))
    assert 0 < work["transcoded"] <= 9
    same_match(ours.search(hay, 100, 108), theirs.search(hay, 100, 108))
    # A window that holds the surrogate, and a read through the end.
    for window in [(19_990, 20_010), (30_000,)]:
        same_match(ours.search(hay, *window), theirs.search(hay, *window))
    work = counted(lambda: ours.search(hay, 30_000))
    assert 0 < work["transcoded"] <= 10_002
    assert sys.getsizeof(hay) == cold_size


# A surrogate in UCS-2 and UCS-4 storage, near the start and past several
# 64-unit blocks of the probe that skips the fill.
SURROGATE_TEXTS = [
    "ab\ud800cd",
    "a\ud800b\U0001f600c",
    "é" * 300 + "c\udfff",
    "\U0001f600" * 300 + "c\ud800",
]


@pytest.mark.parametrize("text", SURROGATE_TEXTS)
def test_a_surrogate_subclass_matches_like_re_on_every_call(text):
    hay = Sub(text)
    cold_size = sys.getsizeof(hay)
    for _ in range(3):
        same_match(rurex.compile("c").search(hay), stdre.compile("c").search(hay))
        same_value(rurex.findall(".", hay), stdre.findall(".", hay))
    # The fill fails on the surrogate and leaves the cache cold.
    assert sys.getsizeof(hay) == cold_size


def test_a_stand_in_collision_in_a_reused_subclass_keeps_raising():
    hay = Sub("a\ud800b\U000f0000c")
    for _ in range(3):
        with pytest.raises(UnicodeEncodeError):
            rurex.compile("c").search(hay)


# `re` reads the characters of a `str` subclass directly and calls none
# of its methods. A method that is called would change or fail the answer.
class Tripwire(str):
    def _boom(self, *args, **kwargs):
        raise AssertionError("an overridden method was called")

    __len__ = __str__ = __repr__ = __getitem__ = __iter__ = _boom
    __contains__ = __eq__ = __hash__ = __bytes__ = __format__ = _boom
    encode = find = index = startswith = endswith = split = _boom


class LyingLen(str):
    def __len__(self):
        return 0

    def __str__(self):
        return "nothing"

    def __getitem__(self, item):
        return "?"


@pytest.mark.parametrize("cls", [Tripwire, LyingLen])
@pytest.mark.parametrize("text", TEXTS)
def test_overridden_methods_are_not_called(cls, text):
    hay = cls(text)
    for pattern in ["c", r"(\w)c?", r"$", "@x"]:
        ours = rurex.compile(pattern)
        theirs = stdre.compile(pattern)
        same_match(ours.search(hay), theirs.search(hay))
        same_match(ours.match(hay, 1), theirs.match(hay, 1))
        same_match(ours.fullmatch(hay), theirs.fullmatch(hay))
        same_value(ours.findall(hay), theirs.findall(hay))
        same_value(ours.split(hay), theirs.split(hay))
        same_value(ours.sub("-", hay), theirs.sub("-", hay))
        same_value(ours.subn("-", hay), theirs.subn("-", hay))
        assert [m.span() for m in ours.finditer(hay)] == [
            m.span() for m in theirs.finditer(hay)
        ]
    pattern_set = rurex.compile_set(SET_PATTERNS[0])
    assert pattern_set.is_match(hay) is pattern_set.is_match(str(text))
    assert pattern_set.matches(hay) == pattern_set.matches(str(text))


# The layout detection builds its own `str` subclass. A program that
# rebinds `builtins.str` and `builtins.type` before the import must not
# change which classes it uses, or the fast path would be lost and a lone
# surrogate in a subclass would raise `UnicodeEncodeError`. The import
# machinery itself needs `str` and `type`, so the stand-ins forward every
# use except the three-argument `type(...)` call that makes a class.
REBOUND = """
import builtins
import enum  # the extension imports `enum` and `types`; load them
import types  # with the real names, before the rebinding

real_str, real_type = builtins.str, builtins.type


class Standin(real_type):
    def __instancecheck__(cls, obj):
        return isinstance(obj, cls.real)

    def __getattr__(cls, name):
        return getattr(cls.real, name)

    def __call__(cls, *args):
        if len(args) == 3:
            raise RuntimeError("the detection looked up a rebound name")
        return cls.real(*args)


builtins.str = Standin("str", (), {"real": real_str})
builtins.type = Standin("type", (), {"real": real_type})
try:
    import rurex
finally:
    builtins.str, builtins.type = real_str, real_type


class Sub(str):
    pass


text = Sub("ab\\ud800cd")
assert rurex.compile("c").search(text).span() == (3, 4)
assert rurex.compile("(.)c").search(text).group(1) == "\\ud800"
print("ok")
"""


def test_rebinding_builtins_before_import_keeps_subclass_matching():
    done = subprocess.run(
        [sys.executable, "-c", REBOUND], capture_output=True, text=True, timeout=60
    )
    assert done.returncode == 0, done.stderr[-2000:]
    assert done.stdout.strip() == "ok"
