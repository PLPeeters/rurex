"""`sub`/`subn` parity with stdlib `re`, aimed at the literal fast path.

A template with no group reference, on a pattern that cannot match the
empty string, is substituted from the engine's match spans alone (no
captures, no zero-width machinery). Every case here is differential
against stdlib `re`; the same cases run through the group-reference and
empty-matchable paths, which must stay `re`-identical too.
"""

import re as stdre

import pytest

import rurex

TEXTS = [
    "",
    "no-whitespace-here",
    "  leading and trailing  ",
    "one two\tthree\nfour   five",
    "café  crème 日本語\tбуквы  \U0001f600 end",
    "aaaaa",
    "ab ab abab",
    "a\ud800 b\udfff  c",  # lone surrogates: matched through the stand-in
    "a b ax b",  # an empty match right after a non-empty one
]

# (pattern, repl). The first block takes the literal fast path; the
# rest must keep taking the general path and still agree with `re`.
LITERAL = [
    (r"\s+", " "),
    (r"\s+", ""),
    (r"\s+", r"\n"),
    (r"\s+", r"\\"),
    (r"\s+", r"\t\q"),  # bad escape: both raise
    (r"a", "b"),
    (r"aa", "<\\0>"),
    (r"ab", r"\141"),  # octal escape
    (r"\s+", "é\U0001f600"),
    (r"(?m)^a", "X"),
    (r"(?m)b$", "X"),
    (r"\bab\b", "X"),
    (r"\w+", "w"),
    (r"(\s)+", "-"),  # groups in the pattern, none in the template
    (r"[^\s]+|\s", "."),
]
GENERAL = [
    (r"(\w+)", r"[\1]"),
    (r"(?P<w>\w+)", r"<\g<w>>"),
    (r"(\s)+", r"\1\1"),
    (r"x*", "-"),
    (r"\s*", "-"),
    (r"\b", "|"),
    (r"(?m)^", "> "),
    (r"a?", r"\n"),
    (r"(a)|", r"\1_"),
    # No empty match on "", yet an empty match inside a word-boundary
    # context, next to a non-empty match: `re` keeps that empty match,
    # the engine's own iteration drops it.
    (r"a|\b", "-"),
    (r"x*\b", "-"),
]
CASES = LITERAL + GENERAL
COUNTS = [0, 1, 2, 100]


RAISED = "raised"


def _outcome(module, pattern, repl, text, count):
    try:
        return module.compile(pattern).subn(repl, text, count)
    except Exception:
        return RAISED


@pytest.mark.parametrize("count", COUNTS)
@pytest.mark.parametrize("text", TEXTS)
@pytest.mark.parametrize(("pattern", "repl"), CASES)
def test_str_subn_parity(pattern, repl, text, count):
    ours = _outcome(rurex, pattern, repl, text, count)
    ref = _outcome(stdre, pattern, repl, text, count)
    assert ours == ref
    if ref != RAISED:
        assert rurex.compile(pattern).sub(repl, text, count) == ref[0]


@pytest.mark.parametrize("count", COUNTS)
@pytest.mark.parametrize("text", [t for t in TEXTS if t.isascii()] + ["café  x"])
@pytest.mark.parametrize(("pattern", "repl"), CASES)
def test_bytes_subn_parity(pattern, repl, text, count):
    pat, rep, hay = (x.encode() for x in (pattern, repl, text))
    ours = _outcome(rurex, pat, rep, hay, count)
    ref = _outcome(stdre, pat, rep, hay, count)
    assert ours == ref


@pytest.mark.parametrize("count", COUNTS)
def test_module_functions_parity(count):
    text = "a  b   c\n d"
    assert rurex.sub(r"\s+", " ", text, count=count) == stdre.sub(
        r"\s+", " ", text, count=count
    )
    assert rurex.subn(r"\s+", " ", text, count=count) == stdre.subn(
        r"\s+", " ", text, count=count
    )
    assert rurex.subn(rb"\s+", b"_", text.encode(), count=count) == stdre.subn(
        rb"\s+", b"_", text.encode(), count=count
    )


def test_counts_and_unchanged_results():
    rx = rurex.compile(r"\s+")
    assert rx.subn(" ", "a b  c") == ("a b c", 2)
    assert rx.subn(" ", "a b  c", 1) == ("a b  c", 1)
    assert rx.subn(" ", "abc") == ("abc", 0)
    assert rx.subn(" ", "") == ("", 0)
    assert rurex.compile(rb"\s+").subn(b"", b" a  b ") == (b"ab", 3)


def test_surrogates_are_restored():
    text = "a\ud800 b\udfff  c"
    assert rurex.compile(r"\s+").subn("-", text) == ("a\ud800-b\udfff-c", 2)


@pytest.mark.parametrize("pattern", [r"\s+", r"\w+", r"\s*"])
@pytest.mark.parametrize("count", COUNTS)
def test_callable_spans_after_non_ascii(pattern, count):
    # The callable path tracks the character offset incrementally; spans
    # must stay correct after multi-byte text between matches.
    text = "café  日本語 x \U0001f600  y"

    def spans(module):
        return module.compile(pattern).subn(
            lambda m: f"<{m.start()}:{m.end()}>", text, count
        )

    assert spans(rurex) == spans(stdre)
