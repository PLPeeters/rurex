"""The stacked-quantifier scan reads a pattern the way `re` does
(ADR-0040): `VERBOSE` space, braced escapes, counted quantifiers and
flag groups."""

import re as stdre

import pytest

import rurex


@pytest.mark.parametrize(
    ("pattern", "flags", "position"),
    [
        ("a* +", rurex.VERBOSE, 3),
        ("a* ?", rurex.VERBOSE, 3),
        ("a+ +", rurex.VERBOSE, 3),
        ("a{2} +", rurex.VERBOSE, 5),
        ("a*   # comment\n +  b", rurex.VERBOSE, 16),
        ("(?x)a* +", 0, 3),
        ("(?x:a* +)", 0, 7),
        ("(?x)(?:a* +)", 0, 6),
    ],
)
def test_verbose_space_before_a_modifier_is_a_second_repeat(pattern, flags, position):
    # `re` reads the `+` or `?` modifier only as the character right after
    # the quantifier; whitespace or a comment in between makes it another
    # repeat. The position is the one `multiple repeat` always reports.
    with pytest.raises(rurex.PatternError) as raised:
        rurex.compile(pattern, flags)
    assert raised.value.msg == "multiple repeat"
    assert raised.value.pos == position
    with pytest.raises(stdre.error) as theirs:
        stdre.compile(pattern, int(flags))
    assert theirs.value.msg == "multiple repeat"


def test_verbose_skips_whitespace_and_comments_elsewhere():
    rurex.compile("a   # comment\n *+  b", rurex.VERBOSE)


@pytest.mark.parametrize("pattern", ["a* *", "a* # note\n *"])
def test_verbose_flag_rejects_stacked_quantifiers_like_re(pattern):
    # The VERBOSE argument reaches the repeat scan, as inline `(?x)` did.
    for text, flags in [(pattern, rurex.VERBOSE), ("(?x)" + pattern, 0)]:
        with pytest.raises(rurex.PatternError, match="multiple repeat"):
            rurex.compile(text, flags)
        with pytest.raises(stdre.error, match="multiple repeat"):
            stdre.compile(text, int(flags))


@pytest.mark.parametrize(
    ("pattern", "outcome"),
    [
        ("(?x:a *+)", "compiles"),
        ("(?x)(?-x:a* +)", "compiles"),
        ("(?x)(?-x:a* *)", "compiles"),
        ("(?x)a(?-x:b* +)", "compiles"),
        ("(?x)(?-x:a)* +", "multiple repeat"),
        ("(?x:a)* +", "compiles"),
        ("(?x:a)(?-x:b* +)", "compiles"),
        ("(?x:a* *)", "multiple repeat"),
    ],
)
def test_scoped_verbose_decides_whether_a_space_is_ignored(pattern, outcome):
    if outcome == "multiple repeat":
        with pytest.raises(rurex.PatternError, match="multiple repeat"):
            rurex.compile(pattern)
    else:
        rurex.compile(pattern)


def test_vertical_tab_is_verbose_space():
    rurex.compile("a\x0b*+", rurex.VERBOSE)
    for pattern in ["a*\x0b+", "a*\x0b?", "a*\x0b*"]:
        with pytest.raises(rurex.PatternError, match="multiple repeat"):
            rurex.compile(pattern, rurex.VERBOSE)
    with pytest.raises(rurex.PatternError, match="multiple repeat"):
        rurex.compile("(?x)a*\x0b*")
    # `re` ignores it before a leading global flag group too.
    assert rurex.compile("\x0b(?i)a", rurex.VERBOSE).flags & rurex.IGNORECASE


@pytest.mark.parametrize("pattern", [r"\x{41}+", r"\u{2603}+", r"\U{1F600}+", r"\x{41}*", r"\x{41}{2}"])
def test_braced_escape_is_not_a_quantifier(pattern):
    # The engine's `\x{..}` escape is one atom, so its braces are no
    # counted repetition and no false `multiple repeat`.
    rurex.compile(pattern)


@pytest.mark.parametrize("pattern", ["a{2}1+", "a{2}}+", "a{2}1*", "a{2}}*", "a{2,3}1+"])
def test_counted_quantifier_ends_at_its_first_brace(pattern):
    # `re` reads the text after `}` as ordinary characters.
    rurex.compile(pattern)
    stdre.compile(pattern)


@pytest.mark.parametrize(
    ("pattern", "message"),
    [
        ("(?i:**)", "multiple repeat at position 5"),
        ("(?:**)", "multiple repeat at position 4"),
        ("(?i:*)", "nothing to repeat at position 4"),
    ],
)
def test_flag_group_opener_keeps_its_repeat_errors(pattern, message):
    with pytest.raises(rurex.PatternError) as raised:
        rurex.compile(pattern)
    assert str(raised.value) == message


@pytest.mark.parametrize("pattern", ["(?i)**", "(?x)**", "(?u)**"])
def test_repeat_after_a_self_closed_flag_group_is_nothing_to_repeat(pattern):
    # `(?flags)` is no atom, so the first operator has nothing to repeat
    # and `re` does not call it a second repeat.
    with pytest.raises(stdre.error) as theirs:
        stdre.compile(pattern)
    assert theirs.value.msg == "nothing to repeat"
    with pytest.raises(rurex.PatternError) as single:
        rurex.compile(pattern)
    assert single.value.msg == "nothing to repeat"
