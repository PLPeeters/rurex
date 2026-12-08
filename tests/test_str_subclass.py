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
from support import warm_utf8_cache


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
SMALL = [Sub(""), Sub(), Sub("a"), Sub("é")]
PATTERNS = ["c", "(c)", r"(?P<x>\w)c?", ".", r"[^a]", r"$", r"\w+", "c|"]


def haystacks():
    for text in SMALL:
        yield pytest.param(text, id="small-" + ascii(text))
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
