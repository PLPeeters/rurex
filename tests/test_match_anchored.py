"""`match`/`prefixmatch` and the scanner's `match`: anchored at the start.

The match is asked of the engine at the window start, so a pattern that
fails there stops instead of scanning on to the next match or to the end
of the text. Two kinds of test: differential parity with stdlib `re`
(`pos`/`endpos` clamping, empty matches, look-behind context before
`pos`, the scanner's cursor), and work-counting tests that fail when a
miss goes through the unanchored engine, which scans on past the start.
"""

import itertools
import re as stdre
import sys

import pytest

import rurex
from support import same_match, warm_utf8_cache

PATTERNS = [
    r"a",
    r"b",
    r"ab+",
    r"a*",
    r"",
    r"(a)|(b)",
    r"(?P<x>\w+)\s*",
    r"^b",
    r"(?m)^b",
    r"\bb",
    r"\Bb",
    r"(?m)b$",
    r"\Ab",
    r"(?i)B",
    r"é+",
    r"(?s).+?c",
    r"x*|b",
    r"\d+",
]
TEXTS = [
    "",
    "abc",
    "ab\nbab",
    "aaa bb c",
    "héé bé é\U0001f600b",
    "xxbxb",
    "12 ab",
]


def _windows(text):
    n = len(text)
    positions = sorted({0, 1, 2, n // 2, n - 1, n, n + 1, n + 5} - {-1})
    ends = [sys.maxsize, 0, 1, n // 2, n, n + 3]
    # `endpos` below `pos` is documented to yield no match (api.md), where
    # CPython's `match` can report an empty one; tested separately.
    return [(p, e) for p in positions for e in ends if min(e, n) >= min(p, n)]


@pytest.mark.parametrize("method", ["match", "prefixmatch"])
@pytest.mark.parametrize("pattern", PATTERNS)
@pytest.mark.parametrize("as_bytes", [False, True])
def test_match_equals_re_over_windows(method, pattern, as_bytes):
    # `re.Pattern.prefixmatch` exists only on Python 3.15+; `match` is the
    # same operation under its historic name, so both rurex names compare
    # to it.
    for text in TEXTS:
        if as_bytes:
            if not text.isascii():
                continue
            text, pat = text.encode(), pattern.encode()
        else:
            pat = pattern
        ours, theirs = rurex.compile(pat), stdre.compile(pat)
        for pos, endpos in _windows(text):
            same_match(
                getattr(ours, method)(text, pos, endpos),
                theirs.match(text, pos, endpos),
                (pattern, text, pos, endpos),
            )
            if endpos == sys.maxsize:  # the default, spelled out
                same_match(
                    getattr(ours, method)(text, pos),
                    theirs.match(text, pos),
                    (pattern, text, pos),
                )


def test_module_level_match_and_prefixmatch():
    for text in TEXTS:
        same_match(rurex.match(r"\w+", text), stdre.match(r"\w+", text), text)
        same_match(rurex.prefixmatch(r"\w+", text), stdre.match(r"\w+", text), text)
    assert rurex.match(r"b", "ab") is None
    assert rurex.prefixmatch(r"a", "ab").span() == (0, 1)


def test_match_sees_text_before_pos():
    # The anchored search starts at pos but assertions still look back.
    assert rurex.compile(r"\bb").match("ab", 1) is None
    assert rurex.compile(r"\Bb").match("ab", 1).span() == (1, 2)
    assert rurex.compile(r"(?m)^b").match("a\nb", 2).span() == (2, 3)
    assert rurex.compile(r"^b").match("ab", 1) is None
    assert rurex.compile(r"\Ab").match("ab", 1) is None
    assert rurex.compile(rb"\bb").match(b"ab", 1) is None


def test_match_endpos_acts_as_the_text_end():
    assert rurex.compile(r"a$").match("ab", 0, 1).span() == (0, 1)
    assert rurex.compile(r"ab").match("abab", 0, 1) is None
    assert rurex.compile(r"a*").match("aaaa", 1, 3).span() == (1, 3)
    assert rurex.compile(r"a").match("a", 1, 0) is None  # endpos < pos
    assert rurex.compile(r"").match("abc", 1, 0) is None


def test_match_is_leftmost_first():
    assert rurex.compile(r"a|ab").match("ab").span() == (0, 1)
    assert rurex.compile(r"a+?").match("aaa").span() == (0, 1)
    assert rurex.compile(r"(a|ab)(c|bcd)?").match("abcd").groups() == ("a", "bcd")


def test_match_on_str_subclass_and_surrogates():
    class S(str):
        pass

    assert rurex.compile(r"b").match(S("ab"), 1).span() == (1, 2)
    for pattern, pos in [(r"\w+", 0), (r".", 1), (r"[^a]", 1), (r"a.b", 0)]:
        same_match(
            rurex.compile(pattern).match("a\ud800b", pos),
            stdre.compile(pattern).match("a\ud800b", pos),
            (pattern, pos),
        )


# --- scanner.match ---------------------------------------------------------

SCANNER_CASES = [
    (r"a", "baa"),
    (r"a", "aba"),
    (r"\w+", "ab cd"),
    (r"\w+", "ab cd ef"),
    (r"a*", "baa"),
    (r"a*", "aab"),
    (r"a*", "aabaa"),
    (r"", "ab"),
    (r"x*|a", "ab"),
    (r"é+", "ééaé"),
    (r"\d", "12a3"),
]
CALLS = [
    ["match"] * 5,
    ["search", "match", "match", "search", "match"],
    ["match", "search", "search", "match", "search"],
    ["search", "search", "search", "match", "match"],
]


@pytest.mark.parametrize("pattern,text", SCANNER_CASES)
@pytest.mark.parametrize("calls", CALLS)
@pytest.mark.parametrize("as_bytes", [False, True])
def test_scanner_cursor_equals_re(pattern, text, calls, as_bytes):
    if as_bytes:
        if not text.isascii():
            pytest.skip("bytes needs ASCII text")
        pattern, text = pattern.encode(), text.encode()
    ours = rurex.compile(pattern).scanner(text)
    theirs = stdre.compile(pattern).scanner(text)
    for i, call in enumerate(calls):
        o, t = getattr(ours, call)(), getattr(theirs, call)()
        same_match(o, t, (pattern, text, calls, i))


def test_scanner_match_with_pos_endpos():
    ours = rurex.compile(r"\w").scanner("abcd", 1, 3)
    theirs = stdre.compile(r"\w").scanner("abcd", 1, 3)
    for _ in range(4):
        o, t = ours.match(), theirs.match()
        same_match(o, t, "window")


# --- work counts -----------------------------------------------------------
#
# The counters (ADR-0028) cannot see how far an engine call reads, so these
# tests pin the structure that bounds it: a miss asks the start-anchored
# engine once, never the unanchored search engine that would scan on to the
# next match or the end of the text.


# kind -> (pattern, make(n)): a haystack whose `a+b` match fails at the start.
FAILING_HAYSTACKS = {
    "ascii": (rurex.compile(r"a+b"), lambda n: "x" + "a" * n),
    "bytes": (rurex.compile(rb"a+b"), lambda n: b"x" + b"a" * n),
    "non-ascii, CPython UTF-8 cache warm": (
        rurex.compile(r"a+b"),
        lambda n: warm_utf8_cache("é" + "a" * n),
    ),
    # The first call transcodes the tail; the repeat fills CPython's cache,
    # so the call reads the string warm (ADR-0033).
    "non-ascii, cold": (rurex.compile(r"a+b"), lambda n: "é" + "a" * n),
}


@pytest.mark.parametrize("kind", FAILING_HAYSTACKS)
@pytest.mark.parametrize("method", ["match", "prefixmatch"])
def test_failed_match_asks_only_the_anchored_engine(counted, kind, method):
    pattern, make = FAILING_HAYSTACKS[kind]
    text = make(1_000_000)
    call = getattr(pattern, method)
    assert call(text) is None
    counts = counted(lambda: call(text))
    assert counts["anchored"] == 1, (
        "guards: a miss asks the start-anchored engine exactly once. "
        "A deliberate engine-path change (a find_at fast path, a prefilter) "
        "needs this count updated, not the test removed."
    )
    assert counts["searched"] == 0, "guards: a miss never takes the unanchored search engine"
    assert counts["walked"] == 0, "guards: no `pos` walk on a match at the text start"


@pytest.mark.parametrize("kind", FAILING_HAYSTACKS)
@pytest.mark.parametrize("method", ["match", "prefixmatch"])
def test_failed_match_does_not_transcode_the_whole_text(counted, kind, method):
    pattern, make = FAILING_HAYSTACKS[kind]
    text = make(1_000_000)
    call = getattr(pattern, method)
    # A cold string is transcoded by its first read, whose window is the
    # whole text; the repeat fills CPython's cache and reads it warm. Read
    # another cold string first, so that a record an earlier test left at
    # this address cannot count as the first read already made.
    rurex.search("é", ("é" * 7).encode().decode())
    call(text)
    counts = counted(lambda: call(text))
    assert counts["transcoded"] < len(text)


def _lex_pass(tok, text, step):
    pos, n = 0, len(text)
    while pos < n:
        m = tok.match(text, pos)
        pos = m.end() if m and m.end() > pos else pos + step
    return n


@pytest.mark.parametrize("make_text", [str, lambda s: s.encode()], ids=["str", "bytes"])
def test_lexer_loop_asks_the_anchored_engine_once_per_position(counted, make_text):
    # Every position fails (the text has no digit), so a match that
    # searched on to the end of the text would be quadratic.
    tok = rurex.compile(make_text(r"\d+"))
    text = make_text("ab -" * 5_000)
    counts = counted(lambda: _lex_pass(tok, text, 1))
    assert counts["anchored"] == len(text), (
        "guards: one anchored engine call per position, so the loop is linear. "
        "A deliberate engine-path change (a find_at fast path, a prefilter) "
        "needs this count updated, not the test removed."
    )
    assert counts["searched"] == 0, "guards: a miss never takes the unanchored search engine"
    # No `pos` walk per call (ASCII) and no transcode (ASCII, bytes).
    assert counts["walked"] == 0
    assert counts["transcoded"] == 0


def test_lexer_loop_with_tokens_matches_re():
    tok = rurex.compile(r"(?P<num>\d+)|(?P<id>[A-Za-z_]\w*)|(?P<ws>\s+)|(?P<op>[-+*/=()])")
    ref = stdre.compile(tok.pattern)
    text = "let x1 = (42 + y_2) * 7 $ done é\n" * 50

    def run(rx):
        out, pos = [], 0
        while pos < len(text):
            m = rx.match(text, pos)
            if m is None:
                pos += 1
                continue
            out.append((m.lastgroup, m.span()))
            pos = m.end()
        return out

    assert run(tok) == run(ref)
