"""A `{` that starts no counted quantifier is literal text, as in `re`.

`re` reads a counted quantifier only as `{n}`, `{n,}`, `{,n}`, `{n,m}` or
`{,}`, with no space inside, even under `VERBOSE`. Every other `{` is a
character. The engine reads `a{2, 3}` as repetition, and rejects `a{,3}`
and `a{`. rurex escapes such a `{` and writes `{,n}` as `{0,n}` before the
engine reads the pattern (lorien/rurex#39).

The stdlib `re` is the oracle, so run this file in its own process from the
CPython conformance harness (`tests/cpython` replaces `re` with rurex for
the rest of the process; `tests/re_guard.py` refuses a replaced `re`).
"""

import itertools
import re as stdre
import sys
import warnings

import pytest

import rurex
from support import assert_error

X = stdre.VERBOSE

# `re` reads `{m,n}+` as possessive from Python 3.11; before that it is
# `multiple repeat`.
POSSESSIVE_IN_RE = sys.version_info >= (3, 11)


def both_types(pattern, haystacks):
    """The pattern and its haystacks as `str`, then as `bytes`."""
    yield pattern, haystacks
    yield pattern.encode(), [hay.encode() for hay in haystacks]


def compiled(module, pattern, flags):
    """The compiled pattern, or the error's attributes."""
    try:
        return module.compile(pattern, flags), None
    except module.error as err:
        assert err.pattern == pattern
        return None, (err.msg, err.pos, err.lineno, err.colno)


def spans(compiled_pattern, hay):
    search = compiled_pattern.search(hay)
    full = compiled_pattern.fullmatch(hay)
    return (
        search and search.span(),
        full and full.span(),
        [m.span() for m in compiled_pattern.finditer(hay)],
    )


def possessive_in_re(pattern, flags):
    """Whether `re`'s parse of `pattern` holds a possessive repeat."""
    from re import _parser

    return "POSSESSIVE_REPEAT" in repr(list(_parser.parse(pattern, flags)))


# --- spaced braces, a missing minimum, and stray braces (lorien/rurex#39) ---

# The haystacks hold every pattern's literal text, with and without the
# space that `VERBOSE` drops. No run of `a` is longer than three, so that a
# possessive `{,3}+`, which rurex reads as nested repetition, can give the
# answer of `re` (`test_possessive_braces_stay_nested_repetition`).
HAYSTACKS = [
    "", "a", "aa", "aaa", "b", "xaaay", "{", "}", "{{", "}}", "a{", "a{}", "a{1", "a{1,", "a{x}", "a{1x}",
    "a{2,3}", "a{2, 3}", "a{2 ,3}", "a{2}", "a{ 2}", "a{2 }", "a{,3}", "a{,2}", "a{0,3}", "a{2,3}}",
    "a{2,3}}}", "a{2,3", "a{2, 3", "a{x}}", "{2}", "{,}", "a,3", "a 2", "aaa{", "aaa{x",
    "a{2, 1}", "a{2 ,1}", "a{ 2,1}", "a{2,1}",
]

FORMS = [
    # spaces in the braces, and no minimum
    "a{2, 3}", "a{ 2}", "a{2 }", "a{2, 3}+", "a{,3}", "a{,3}+",
    "a{2, 1}", "a{2 ,1}", "a{ 2,1}",
    # lorien/rurex#39
    "a{", "{", "a{1", "a{1,", "a{}", "a{,2}", "a{x}", "a{1x}", "{{",
    # more forms
    "a{ ,3}", "a{, 3}", "a{2,3 }", "a{,}", "a{,}?", "a{,3}?", "a{+", "a{*", "a{?", "a{x}+", "a{x}*",
    "{{2}", "a{{2}", "a{2}{", "a{2,3}{", "}{", "{|a", "a|{", "({)", "(?:{)", "(a){", "^{", "{$",
    "a{2,3}}", "a{a{1}", "{a{1}", "a{2#}",
]


@pytest.mark.parametrize("pattern", FORMS)
@pytest.mark.parametrize("flags", [0, X])
def test_form_matches_like_re(pattern, flags):
    if pattern == "a{,3}+" and not POSSESSIVE_IN_RE:
        pytest.skip("possessive quantifiers are Python 3.11+")
    for typed, haystacks in both_types(pattern, HAYSTACKS):
        theirs = stdre.compile(typed, flags)
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", rurex.PossessiveQuantifierWarning)
            ours = rurex.compile(typed, flags)
        assert ours.pattern == typed
        for hay in haystacks:
            assert spans(ours, hay) == spans(theirs, hay), (typed, flags, hay)


@pytest.mark.parametrize(
    ("pattern", "flags", "hay", "matches"),
    [
        ("a{2, 3}", X, "aaa", False),
        ("a{2, 3}", X, "a{2,3}", True),
        ("a{2, 3}", 0, "a{2, 3}", True),
        ("a{ 2}", X, "a{2}", True),
        ("a{2 }", 0, "aa", False),
        ("a{,3}", 0, "aaa", True),
        ("(?x)a{2, 3}", 0, "a{2,3}", True),
        ("(?x:a{2, 3})", 0, "a{2,3}", True),
        ("(?-x:a{2, 3})", X, "a{2, 3}", True),
        # A comment inside the braces is a comment, after a literal `{`.
        ("a{2 # two}\n}", X, "a{2}", True),
        ("a{ # {,\n}", X, "a{}", True),
    ],
)
def test_search(pattern, flags, hay, matches):
    assert (stdre.search(pattern, hay, flags) is not None) == matches
    assert (rurex.search(pattern, hay, flags) is not None) == matches


# Braces that the rewrite must not touch: in a class, after a backslash and
# in a verbose comment. And non-ASCII text next to braces.
UNTOUCHED = [
    "[{]", "[{,3}]", "[^{}]", "[]{,]", "[a{2, 3}]", r"\{", r"\{,3}", r"a\{2}", r"\\{", r"\\{,3}",
    r"[\]{,3}]", "a # {,3} {\nb", "a{2} # {\n{", "(?-x:# {,3})", "é{", "é{,3}", "é{2, 3}", "☃{,2}x",
    "é{é}", "{é", "a{١}", "a{2,٣}",
]


@pytest.mark.parametrize("pattern", UNTOUCHED)
@pytest.mark.parametrize("flags", [0, X])
def test_braces_in_other_constructs(pattern, flags):
    haystacks = ["{", "}", ",", "3", "a", "b", "ab", "a{", "a{2}", "a{2,3}", "\\", "\\{", "\\\\{"]
    haystacks += ["{,3}", "a # {,3} {\nb", "ab{", "aa{", "é", "é{", "éé", "é{é}", "{é", "a{١}", "a{2,٣}"]
    haystacks += ["☃☃x", "é{2, 3}", "é{2,3}", pattern]
    theirs = stdre.compile(pattern, flags)
    ours = rurex.compile(pattern, flags)
    assert ours.pattern == pattern
    for hay in haystacks:
        assert spans(ours, hay) == spans(theirs, hay), (pattern, flags, hay)


# --- generated patterns ---


def check_like_re(pattern, flags, haystacks):
    """rurex gives `re`'s verdict, errors and matches for `pattern`.

    A possessive pattern is compared up to the matches: rurex reads it as
    nested repetition and warns. The errors are compared on Python 3.13
    and later, whose wording rurex gives; below that, both must reject. A
    stacked quantifier that follows another error differs with or without
    braces (`api.md`). Returns the kind of the pattern.
    """
    theirs, their_error = compiled(stdre, pattern, flags)
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always", rurex.PossessiveQuantifierWarning)
        ours, our_error = compiled(rurex, pattern, flags)
    warned = any(w.category is rurex.PossessiveQuantifierWarning for w in caught)
    if not POSSESSIVE_IN_RE and warned:
        assert their_error is not None, pattern
        return "possessive"
    text = pattern if isinstance(pattern, str) else pattern.decode()
    if their_error is not None and our_error is not None:
        if our_error[0] == "multiple repeat" != their_error[0]:
            return "rejected"
    if sys.version_info >= (3, 13):
        assert our_error == their_error, (pattern, flags)
    else:
        assert (our_error is None) == (their_error is None), (pattern, flags)
    if theirs is None:
        return "rejected"
    if POSSESSIVE_IN_RE:
        assert warned == possessive_in_re(pattern, flags), (pattern, flags)
    if warned:
        return "possessive"
    literal = [text, text.replace(" ", ""), "a" + text, text + text]
    if not isinstance(pattern, str):
        literal = [hay.encode() for hay in literal]
    for hay in haystacks + literal:
        assert spans(ours, hay) == spans(theirs, hay), (pattern, flags, hay)
    return "accepted"


SHORT_HAYSTACKS = ["", "a", "aa", "aaa", "aaaa", "a{", "}", "{}", "a,", "a 2", "a{2}", "a{,2}"]


@pytest.mark.parametrize("flags", [0, X])
@pytest.mark.parametrize("kind", [str, bytes])
def test_every_short_pattern(flags, kind):
    """Every pattern of up to five of these characters that holds a `{`."""
    kinds = {"accepted": 0, "rejected": 0, "possessive": 0}
    haystacks = [h if kind is str else h.encode() for h in SHORT_HAYSTACKS]
    for length in range(1, 6):
        for chars in itertools.product("a{},2 +", repeat=length):
            pattern = "".join(chars)
            if "{" not in pattern:
                continue
            typed = pattern if kind is str else pattern.encode()
            kinds[check_like_re(typed, flags, haystacks)] += 1
    assert kinds["accepted"] > 5000, kinds
    assert kinds["rejected"] > 100, kinds


@pytest.mark.parametrize("flags", [0, X])
def test_every_brace_body(flags):
    """`{`, a minimum, a separator, a maximum and `}`, then a second operator."""
    numbers = ["", "0", "1", "2", "03", " ", " 2", "2 ", "x", "#", "\n"]
    separators = ["", ",", " ,", ", ", ",,"]
    tails = ["", "?", "+", "*", "{", "{2}", "{,2}", "{ 2}"]
    kinds = {"accepted": 0, "rejected": 0, "possessive": 0}
    for head, lo, sep, hi, close in itertools.product(["", "a"], numbers, separators, numbers, ["}", ""]):
        body = f"{head}{{{lo}{sep}{hi}{close}"
        for tail in tails:
            kinds[check_like_re(body + tail, flags, SHORT_HAYSTACKS)] += 1
    assert kinds["accepted"] > 10000, kinds
    assert kinds["rejected"] > 500, kinds


# --- the pattern text, errors and other entry points ---

# A pattern that holds a rewritten brace and an error elsewhere, with the
# message and the character position that Python 3.13 `re` gives, with or
# without `VERBOSE`.
NOTHING = "nothing to repeat"
UNCLOSED = "missing ), unterminated subpattern"
ERRORS = [
    ("a{,3}(", UNCLOSED, 5),
    ("a{(", UNCLOSED, 2),
    ("{ )", "unbalanced parenthesis", 2),
    ("a{,3}[", "unterminated character set", 5),
    (r"a{x}\q", r"bad escape \q", 4),
    ("a{,3}{2}", "multiple repeat", 5),
    ("a{,}**", "multiple repeat", 4),
    ("a{2, 3}(?P<1>)", "bad character in group name '1'", 11),
    ("a{,3}[z-a]", "bad character range z-a", 6),
    ("{[z-a]", "bad character range z-a", 2),
    ("{[z-a\\", "bad escape (end of pattern)", 5),
    ("{a{3,2}", "min repeat greater than max repeat", 3),
    ("a{,3}a{3,2}", "min repeat greater than max repeat", 7),
    ("a{,3}\\", "bad escape (end of pattern)", 5),
    ("{}|*", NOTHING, 3),
    ("a{,3}|{2}", NOTHING, 6),
    ("({,3})", NOTHING, 1),
    ("|{,}", NOTHING, 1),
    ("{,3}", NOTHING, 0),
    ("a{ 2}\n{,3}(", UNCLOSED, 10),
    ("a{,3}\n  a{x\n)", "unbalanced parenthesis", 12),
    ("é{,3}é{(", UNCLOSED, 7),
    ("{{{,1}(", UNCLOSED, 6),
    ("a{,3}(?{", "unknown extension ?{", 6),
    (r"{\p", r"bad escape \p", 1),
    (r"{,3}\x4", NOTHING, 0),
    ("a{,3}(?#x", "missing ), unterminated comment", 5),
    ("a{,3}(?P<a{>)", "bad character in group name 'a{'", 9),
    # A brace rewrite together with the moves of the leading flag groups,
    # the leading verbose text and `(?a:`.
    ("(?i)a{,3}(", UNCLOSED, 9),
    ("(?i)é{,3}(", UNCLOSED, 9),
    ("(?a:a{)b(", UNCLOSED, 8),
    ("(?x) a{2, 3}**", "multiple repeat", 13),
    ("(?a:{a)é{,}{2}", "multiple repeat", 11),
    ("(?x) # {\n(?a:é{ 2}){,3}[", "unterminated character set", 23),
    (" a{,3}(", UNCLOSED, 6),
    ("# c\n a{x}[", "unterminated character set", 9),
]


@pytest.mark.parametrize(("pattern", "msg", "pos"), ERRORS)
@pytest.mark.parametrize("flags", [0, X])
@pytest.mark.parametrize("encode", [str, str.encode], ids=["str", "bytes"])
def test_errors_report_re_positions_in_the_users_text(pattern, msg, pos, flags, encode):
    # The position counts characters in a `str` and bytes in `bytes`.
    assert_error(encode(pattern), msg, len(encode(pattern[:pos])), flags)


@pytest.mark.parametrize("flags", [0, X])
@pytest.mark.parametrize("pattern", ["a{2, 3}", "a{,3}b", "a{", "a{2,3}b{x}"])
def test_set_and_module_functions(pattern, flags):
    haystacks = ["aaab", "a{2, 3}", "a{2,3}", "a{", "aab{x}", "b", "a"]
    for typed, texts in both_types(pattern, haystacks):
        rset = rurex.compile_set([typed, typed[:1]], flags)
        for text in texts:
            want = [stdre.search(p, text, flags) is not None for p in (typed, typed[:1])]
            assert rset.matches(text) == want, (typed, flags, text)
            assert rurex.findall(typed, text, flags) == stdre.findall(typed, text, flags)
            empty = text[:0]
            assert rurex.sub(typed, empty, text, flags=flags) == stdre.sub(typed, empty, text, flags=flags)
            assert rurex.split(typed, text, flags=flags) == stdre.split(typed, text, flags=flags)


def test_set_reports_the_error_of_a_pattern_with_a_rewritten_brace():
    assert_error(
        "a{,3}(",
        "missing ), unterminated subpattern",
        5,
        compile_=lambda pattern, flags: rurex.compile_set(["a{", pattern], flags),
    )


def test_scanner_reads_braces_like_re():
    lexicon = [("a{,3}b", lambda s, t: ("counted", t)), (r"\{", lambda s, t: ("brace", t))]
    lexicon += [("x{ 1}", lambda s, t: ("literal", t)), ("{", None)]
    text = "aabx{ 1}{{b{"
    assert rurex.Scanner(lexicon).scan(text) == stdre.Scanner(lexicon).scan(text)


# --- possessive modifiers ---


@pytest.mark.parametrize(("pattern", "warns"), [("a{,3}+", True), ("a{,}+", True), ("a{2, 3}+", False), ("a{x}+", False)])
@pytest.mark.parametrize("flags", [0, X])
def test_possessive_warning(pattern, warns, flags):
    for typed, _ in both_types(pattern, []):
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            rurex.compile(typed, flags)
        assert [w.category for w in caught] == ([rurex.PossessiveQuantifierWarning] if warns else [])
        if warns:
            assert f"'{pattern[1:]}' at position 1 " in str(caught[0].message)


@pytest.mark.filterwarnings("ignore::rurex.PossessiveQuantifierWarning")
def test_possessive_braces_stay_nested_repetition():
    # The documented difference: a possessive `{,3}+` takes at most three.
    assert rurex.search("a{,3}+", "aaaa").span() == (0, 4)
    assert rurex.fullmatch("a{,3}+", "aaaa")
    if POSSESSIVE_IN_RE:
        assert stdre.search("a{,3}+", "aaaa").span() == (0, 3)


# --- engine syntax that takes braces, which `re` does not have ---


@pytest.mark.parametrize(
    ("pattern", "flags", "hay", "span"),
    [
        (r"\x{41}", 0, "A", (0, 1)),
        (r"\u{2603}{,2}", 0, "☃☃☃", (0, 2)),
        (r"\U{1F600}", 0, "\U0001f600", (0, 1)),
        (r"\p{Greek}{,3}", 0, "αβγδ", (0, 3)),
        (r"\P{Greek}{", 0, "a{", (0, 2)),
        (r"\x {41}", X, "A", (0, 1)),
        ("\\x # {\n{ 4 1 }", X, "A", (0, 1)),
        (r"\p {Greek}", X, "α", (0, 1)),
        (r"\x{41}{2, 3}", 0, "A{2, 3}", (0, 7)),
        (r"\b{start}a", 0, " a", (1, 2)),
        (r"a\b{end}", 0, "a ", (0, 1)),
        (r"\b{start-half}a", 0, " a", (1, 2)),
        (r"a\b{end-half}", 0, "a ", (0, 1)),
        (r"\b{ start }a", X, " a", (1, 2)),
    ],
)
def test_engine_braced_escapes_keep_their_meaning(pattern, flags, hay, span):
    assert rurex.search(pattern, hay, flags).span() == span


@pytest.mark.parametrize(
    "pattern",
    [r"\b{x}", r"\b{}", r"\b{", r"\b{ 2}", r"\b{starts}", r"\b{start", r"\b{ start }", r"\b {start}", r"\B{start}"],
)
@pytest.mark.parametrize("flags", [0, X])
def test_other_braces_after_a_word_boundary_are_literal(pattern, flags):
    if flags == X and pattern == r"\b{ start }":
        pytest.skip("the engine reads this one as its word boundary")
    theirs = stdre.compile(pattern, flags)
    ours = rurex.compile(pattern, flags)
    haystacks = ["a{x}", "a{}", "a{", "a{2}", "a{ 2}", "a{starts}", "a{start", "a{ start }", "a{start}"]
    haystacks += ["a {start}", "ab{start}", "{start}"]
    for hay in haystacks:
        assert spans(ours, hay) == spans(theirs, hay), (pattern, flags, hay)


@pytest.mark.filterwarnings("error::rurex.PossessiveQuantifierWarning")
def test_the_braces_of_an_escape_are_no_quantifier_under_verbose():
    # `{41}` is part of the escape, so `{2}` is the only quantifier.
    assert rurex.fullmatch(r"\x {41}{2}", "AA", X)
