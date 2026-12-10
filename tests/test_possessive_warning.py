"""A possessive quantifier compiles as nested repetition, so it warns
(ADR-0041). Compile results and errors stay as they were."""

import os
import re as stdre
import subprocess
import sys
import warnings
from pathlib import Path

import pytest

import rurex

MODIFIERS = [
    ("a*+", "*+", 1, "X*"),
    ("a++", "++", 1, "X+"),
    ("a?+", "?+", 1, "X?"),
    ("a{2,3}+", "{2,3}+", 1, "X{2,3}"),
    ("a{2}+", "{2}+", 1, "X{2}"),
    ("(?:ab)*+", "*+", 6, "X*"),
    ("é*+", "*+", 1, "X*"),
]

# `bytes` positions are byte offsets, as in `re.error.pos`.
BYTES_POSITIONS = {"é*+": 2}

MODULE_FUNCTIONS = [
    ("search", ("aa",)),
    ("match", ("aa",)),
    ("prefixmatch", ("aa",)),
    ("fullmatch", ("aa",)),
    ("findall", ("aa",)),
    ("finditer", ("aa",)),
    ("split", ("aa",)),
    ("sub", ("-", "aa")),
    ("subn", ("-", "aa")),
]

# `re` reads `*+` as possessive from Python 3.11; before that it is
# `multiple repeat`, so a comparison with `re` has no answer to compare.
POSSESSIVE_IN_RE = sys.version_info >= (3, 11)

# `-W` resolves its category when the interpreter starts, before
# site-packages is on the path, so the subprocess is given rurex's
# install directory.
IMPORT_PATH = {**os.environ, "PYTHONPATH": str(Path(rurex.__file__).parent.parent)}


@pytest.fixture(autouse=True)
def fresh_cache():
    rurex.purge()


def caught(fn):
    with warnings.catch_warnings(record=True) as record:
        warnings.simplefilter("always")
        result = fn()
    return result, [w for w in record if w.category is rurex.PossessiveQuantifierWarning]


def test_warning_is_a_user_warning():
    assert issubclass(rurex.PossessiveQuantifierWarning, UserWarning)


@pytest.mark.parametrize(("pattern", "operator", "position", "nested"), MODIFIERS)
@pytest.mark.parametrize("as_bytes", [False, True])
def test_compile_warns_once_naming_operator_position_and_nesting(
    pattern, operator, position, nested, as_bytes
):
    if as_bytes:
        position = BYTES_POSITIONS.get(pattern, position)
        pattern = pattern.encode()
    _, found = caught(lambda: rurex.compile(pattern))
    assert len(found) == 1
    message = str(found[0].message)
    assert f"'{operator}'" in message
    assert f"position {position}" in message
    assert f"'(?:{nested})+'" in message


def test_message_names_the_nesting_and_does_not_read_as_a_rejection():
    _, found = caught(lambda: rurex.compile("a*+"))
    assert str(found[0].message) == (
        "possessive quantifier '*+' at position 1 is read as the nested "
        "repetition '(?:X*)+'; rurex has no possessive semantics, so it can "
        "match differently from re"
    )
    assert "not supported" not in str(found[0].message)


def test_each_modifier_warns():
    _, found = caught(lambda: rurex.compile("a*+b++c?+d{1,2}+"))
    assert [str(w.message).split("'")[1] for w in found] == ["*+", "++", "?+", "{1,2}+"]


def test_verbose_warns_and_skips_whitespace_and_comments_elsewhere():
    pattern = "a   # comment\n *+  b"
    _, found = caught(lambda: rurex.compile(pattern, rurex.VERBOSE))
    assert len(found) == 1
    assert "'*+'" in str(found[0].message)
    assert f"position {pattern.index('*+')} " in str(found[0].message)


@pytest.mark.parametrize("pattern", [r"a*\+", "[*+]", "a*?", "a+?", "a??", "a{1,2}?", "a*", "a+b"])
def test_no_warning_without_a_possessive_modifier(pattern):
    _, found = caught(lambda: rurex.compile(pattern))
    assert found == []


@pytest.mark.parametrize(
    ("possessive", "nested"),
    [
        ("a*+a", "(?:a*)+a"),
        ("a++a", "(?:a+)+a"),
        ("a?+a", "(?:a?)+a"),
        ("a{1,2}+a", "(?:a{1,2})+a"),
    ],
)
def test_compile_result_is_nested_repetition(possessive, nested):
    # `re` gives characters back to nothing here and finds no match in
    # "aa"; the nested repetition does.
    compiled, _ = caught(lambda: rurex.compile(possessive))
    assert compiled.pattern == possessive
    expected = rurex.compile(nested)
    for text in ("aa", "aaa", "ba", "a"):
        ours, theirs = compiled.search(text), expected.search(text)
        assert (ours and ours.span()) == (theirs and theirs.span())
    assert compiled.search("aa").span() == (0, 2)


@pytest.mark.parametrize(
    ("pattern", "message"),
    [
        ("a**+", "multiple repeat at position 2"),
        ("a*+*", "multiple repeat at position 3"),
        ("(?>a)", "unknown extension ?> at position 1"),
        ("a*+(", "missing ), unterminated subpattern at position 3"),
    ],
)
def test_errors_do_not_change_and_do_not_warn(pattern, message):
    def attempt():
        with pytest.raises(rurex.PatternError) as raised:
            rurex.compile(pattern)
        assert str(raised.value) == message

    _, found = caught(attempt)
    assert found == []


@pytest.mark.parametrize("pattern", [r"\x{41}+", r"\u{2603}+", r"\U{1F600}+", r"\x{41}*", r"\x{41}{2}"])
def test_braced_escape_is_not_a_quantifier(pattern):
    # The engine's `\x{..}` escape is one atom, so its braces are no
    # counted repetition: no warning and no false `multiple repeat`.
    _, found = caught(lambda: rurex.compile(pattern))
    assert found == []


@pytest.mark.parametrize("pattern", ["a{2}1+", "a{2}}+", "a{2}1*", "a{2}}*", "a{2,3}1+"])
def test_counted_quantifier_ends_at_its_first_brace(pattern):
    # `re` reads the text after `}` as ordinary characters.
    _, found = caught(lambda: rurex.compile(pattern))
    assert found == []


def test_counted_quantifier_still_warns_before_its_modifier():
    _, found = caught(lambda: rurex.compile("a{2}+b}"))
    assert len(found) == 1
    assert "'{2}+'" in str(found[0].message)


@pytest.mark.parametrize(
    ("pattern", "outcome"),
    [
        ("(?x:a *+)", "warns"),
        ("(?x)(?-x:a* +)", "compiles"),
        ("(?x)(?-x:a* *)", "compiles"),
        ("(?x)a(?-x:b* +)", "compiles"),
        ("(?x:a)* +", "compiles"),
        ("(?x:a)(?-x:b* +)", "compiles"),
    ],
)
def test_scoped_verbose_decides_whether_a_modifier_warns(pattern, outcome):
    _, found = caught(lambda: rurex.compile(pattern))
    assert len(found) == (1 if outcome == "warns" else 0)


def test_warning_reports_the_caller_of_compile():
    _, found = caught(lambda: rurex.compile("a*+"))
    assert found[0].filename == __file__
    line = found[0].lineno
    with open(__file__) as source:
        assert 'rurex.compile("a*+")' in source.read().splitlines()[line - 1]


@pytest.mark.parametrize(("name", "args"), MODULE_FUNCTIONS)
def test_warning_reports_the_caller_of_module_functions(name, args):
    function = getattr(rurex, name)
    _, found = caught(lambda: function("a*+", *args))
    assert len(found) == 1
    assert found[0].filename == __file__
    with open(__file__) as source:
        assert 'function("a*+", *args)' in source.read().splitlines()[found[0].lineno - 1]


def test_cached_module_compile_does_not_warn_again():
    _, first = caught(lambda: rurex.search("a*+", "aa"))
    _, second = caught(lambda: rurex.search("a*+", "aa"))
    _, other_function = caught(lambda: rurex.findall("a*+", "aa"))
    assert (len(first), len(second), len(other_function)) == (1, 0, 0)
    rurex.purge()
    _, after_purge = caught(lambda: rurex.search("a*+", "aa"))
    assert len(after_purge) == 1


def test_warning_as_error_propagates_and_does_not_poison_the_cache():
    with warnings.catch_warnings():
        warnings.simplefilter("error", rurex.PossessiveQuantifierWarning)
        with pytest.raises(rurex.PossessiveQuantifierWarning, match=r"'\*\+'"):
            rurex.compile("a*+")
        for _ in range(2):
            with pytest.raises(rurex.PossessiveQuantifierWarning):
                rurex.search("a*+", "aa")
        # Other patterns and other warnings are unaffected.
        assert rurex.search("a*", "aa").span() == (0, 2)
    result, found = caught(lambda: rurex.search("a*+", "aa"))
    assert result.span() == (0, 2)
    assert len(found) == 1


@pytest.mark.parametrize(
    "code",
    ["rurex.compile('a*+')", "rurex.search('a++', 'aa')"],
)
def test_dash_w_error_raises_from_the_command_line(code):
    run = subprocess.run(
        [
            sys.executable,
            "-W",
            "error::rurex.PossessiveQuantifierWarning",
            "-c",
            f"import rurex\n{code}",
        ],
        capture_output=True,
        text=True,
        env=IMPORT_PATH,
    )
    assert run.returncode != 0
    assert "rurex.PossessiveQuantifierWarning" in run.stderr
    assert 'File "<string>", line 2' in run.stderr


def test_default_filter_prints_the_caller_location():
    run = subprocess.run(
        [sys.executable, "-c", "import rurex\nrurex.compile('a*+')"],
        capture_output=True,
        text=True,
        env=IMPORT_PATH,
    )
    assert run.returncode == 0
    assert "<string>:2: PossessiveQuantifierWarning" in run.stderr


def test_inline_verbose_warns():
    _, found = caught(lambda: rurex.compile("(?x)a *+"))
    assert len(found) == 1


# The position is in the pattern as written, not in the text the compile
# step hands the engine after it strips leading flag groups and verbose
# space and rewrites `(?a:` to `(?-u:`.
POSITIONED = [
    ("(?i)a*+", 0),
    ("(?ims)a*+", 0),
    ("(?a)a*+", 0),
    ("(?i)(?m)a*+", 0),
    ("  a*+", rurex.VERBOSE),
    ("\n  a*+", rurex.VERBOSE),
    ("# note\na*+", rurex.VERBOSE),
    ("(?x)  # note\n  a*+", 0),
    ("(?i)  a*+", rurex.VERBOSE),
    ("( a*+)", rurex.VERBOSE),
    ("(?a:b)a*+", 0),
    ("(?a:a*+)", 0),
    ("(?a:b)(?a:c)d*+", 0),
    ("(?i)(?a:é)b*+", 0),
    ("(?i)é*+", 0),
    ("é(?a:b)c*+", 0),
]


@pytest.mark.parametrize(("pattern", "flags"), POSITIONED)
@pytest.mark.parametrize("as_bytes", [False, True])
def test_position_is_in_the_pattern_as_written(pattern, flags, as_bytes):
    chars = pattern.index("*+")
    expected = len(pattern[:chars].encode()) if as_bytes else chars
    given = pattern.encode() if as_bytes else pattern
    _, found = caught(lambda: rurex.compile(given, flags))
    assert len(found) == 1
    assert f"at position {expected} " in str(found[0].message)


def test_vertical_tab_before_a_modifier_warns_under_verbose():
    _, found = caught(lambda: rurex.compile("a\x0b*+", rurex.VERBOSE))
    assert len(found) == 1
    assert "position 2 " in str(found[0].message)


@pytest.mark.parametrize("as_bytes", [False, True])
def test_compile_set_warns_per_modifier_across_patterns(as_bytes):
    patterns = ["a*+b", "c", "é++d?+", "(?:ab){2,3}+"]
    if as_bytes:
        patterns = [p.encode() for p in patterns]
    _, found = caught(lambda: rurex.compile_set(patterns))
    messages = [str(w.message) for w in found]
    assert [m.split("'")[1] for m in messages] == ["*+", "++", "?+", "{2,3}+"]
    # Each position is in its own pattern, a byte offset for `bytes`.
    accent = 2 if as_bytes else 1
    assert [m.split(" at position ")[1].split(" ")[0] for m in messages] == [
        "1",
        str(accent),
        str(accent + 3),
        "6",
    ]
    assert "'(?:X{2,3})+'" in messages[3]


def test_compile_set_warning_names_the_pattern_by_its_index():
    _, found = caught(lambda: rurex.compile_set(["a", "bb", "c*+", "d", "e{2}+"]))
    assert [str(w.message) for w in found] == [
        "possessive quantifier '*+' at position 1 of the pattern at index 2 is "
        "read as the nested repetition '(?:X*)+'; rurex has no possessive "
        "semantics, so it can match differently from re",
        "possessive quantifier '{2}+' at position 1 of the pattern at index 4 "
        "is read as the nested repetition '(?:X{2})+'; rurex has no possessive "
        "semantics, so it can match differently from re",
    ]


def test_compile_warning_has_no_pattern_index():
    _, found = caught(lambda: rurex.compile("a*+"))
    assert "index" not in str(found[0].message)


def test_compile_set_warning_names_the_caller_of_compile_set():
    _, found = caught(lambda: rurex.compile_set(["a*+"]))
    assert len(found) == 1
    assert found[0].filename == __file__
    with open(__file__) as source:
        assert 'rurex.compile_set(["a*+"])' in source.read().splitlines()[found[0].lineno - 1]


def test_compile_set_without_possessive_modifier_does_not_warn():
    _, found = caught(lambda: rurex.compile_set([r"a*?", r"a\*+", "[+]+", "a+?"]))
    assert found == []


def test_compile_set_result_is_nested_repetition():
    possessive, _ = caught(lambda: rurex.compile_set(["a*+a", "b"]))
    nested = rurex.compile_set(["(?:a*)+a", "b"])
    assert [possessive.is_match(t) for t in ("aa", "b", "c")] == [
        nested.is_match(t) for t in ("aa", "b", "c")
    ]


@pytest.mark.parametrize(
    ("patterns", "flags"),
    [
        (["b", "a**"], 0),
        (["a*{1,2}"], 0),
        ([b"a**"], 0),
        (["a* *"], rurex.VERBOSE),
        (["(?x:a* +)"], 0),
        (["(?:a|b)*{2}"], 0),
    ],
)
def test_compile_set_stacked_quantifier_error_warns_nothing(patterns, flags):
    def attempt():
        with pytest.raises(rurex.PatternError, match="multiple repeat"):
            rurex.compile_set(patterns, flags)

    _, found = caught(attempt)
    assert found == []


def test_compile_set_error_does_not_warn_for_the_possessive_modifiers_before_it():
    _, found = caught(lambda: pytest.raises(rurex.PatternError, rurex.compile_set, ["a*+", "b**"]))
    assert found == []


def test_compile_set_verbose_follows_the_flag_and_scoped_groups():
    assert caught(lambda: rurex.compile_set(["a *+"], rurex.VERBOSE))[1].__len__() == 1
    assert caught(lambda: rurex.compile_set(["(?x:a *+)"]))[1].__len__() == 1
    _, found = caught(lambda: rurex.compile_set(["(?x)(?-x:a* *)"]))
    assert found == []


def test_compile_set_warning_as_error_raises_every_time():
    with warnings.catch_warnings():
        warnings.simplefilter("error", rurex.PossessiveQuantifierWarning)
        for _ in range(2):
            with pytest.raises(rurex.PossessiveQuantifierWarning):
                rurex.compile_set(["a", "b*+"])
        # Only the possessive category is an error: a set without a
        # possessive modifier still compiles.
        assert rurex.compile_set(["a", "b*"]).is_match("a")


@pytest.mark.parametrize(
    "patterns", [["a*+", "("], ["a*+", "b++", "(?>c)"], ["a*+", "(", "b**"], [b"a*+", b"("]]
)
def test_compile_set_rejected_by_the_engine_warns_for_no_pattern(patterns):
    # The engine rejects the set after the scan passed every pattern, so
    # the possessive modifiers before the failure must not warn.
    def attempt():
        with pytest.raises(rurex.PatternError):
            rurex.compile_set(patterns)

    _, found = caught(attempt)
    assert found == []


@pytest.mark.parametrize(
    ("pattern", "outcome"),
    [
        ("(?x)a *+", "warns"),
        ("(?x)a # *+ note\n b", "compiles"),
    ],
)
def test_compile_set_leading_inline_verbose_is_read_like_re(pattern, outcome):
    # A leading `(?x)` turns verbose mode on for the scan: it skips the
    # space and the comment.
    _, found = caught(lambda: rurex.compile_set([pattern]))
    assert len(found) == (1 if outcome == "warns" else 0)
    if outcome == "compiles" or POSSESSIVE_IN_RE:
        stdre.compile(pattern)


def test_compile_set_position_after_a_leading_flag_group_is_as_written():
    # A set does not strip `(?i)`, so the position is in the text given.
    # `compile` maps back to the same one.
    _, found = caught(lambda: rurex.compile_set(["(?i)a*+"]))
    assert len(found) == 1
    assert "'*+' at position 5 of the pattern at index 0 " in str(found[0].message)
    _, single = caught(lambda: rurex.compile("(?i)a*+"))
    assert "'*+' at position 5 is read" in str(single[0].message)



def positions_and_indexes(found):
    """(operator, position, index) of each warning, from its message."""
    parsed = []
    for w in found:
        message = str(w.message)
        operator = message.split("'")[1]
        position = int(message.split(" at position ")[1].split(" ")[0])
        index = int(message.split(" of the pattern at index ")[1].split(" ")[0])
        parsed.append((operator, position, index))
    return parsed


def test_scanner_warning_names_the_entry_and_the_position_in_it():
    # The compound pattern is `(a)|(b*+)`, where `*+` is at 6.
    _, found = caught(lambda: rurex.Scanner([(r"a", None), (r"b*+", None)]))
    assert [str(w.message) for w in found] == [
        "possessive quantifier '*+' at position 1 of the pattern at index 1 is "
        "read as the nested repetition '(?:X*)+'; rurex has no possessive "
        "semantics, so it can match differently from re",
    ]


def test_scanner_warns_once_per_modifier_in_lexicon_order():
    lexicon = [("a++b", None), ("c", None), ("d?+e{2,3}+", None), ("f*+", None)]
    _, found = caught(lambda: rurex.Scanner(lexicon))
    assert positions_and_indexes(found) == [
        ("++", 1, 0),
        ("?+", 1, 2),
        ("{2,3}+", 4, 2),
        ("*+", 1, 3),
    ]


def test_scanner_position_is_a_character_index():
    _, found = caught(lambda: rurex.Scanner([("éé", None), ("é*+", None)]))
    assert positions_and_indexes(found) == [("*+", 1, 1)]


# Each entry has at most one `*+`; the warning's position is its index in the
# entry text, the entries that warn are listed in `warned`.
@pytest.mark.parametrize(
    ("lexicon", "flags", "warned"),
    [
        ([("a", None), (" b *+", None)], rurex.VERBOSE, [1]),
        ([("a # note\n *+", None)], rurex.VERBOSE, [0]),
        ([("a", None), ("b # note\n c*+", None)], rurex.VERBOSE, [1]),
        ([("(?x:a *+)", None), ("(?a:b)c*+", None)], 0, [0, 1]),
        ([("(?a:b*+)", None)], 0, [0]),
        ([("(?a:b)(?a:c)d*+", None), ("(?a:e)f*+", None)], 0, [0, 1]),
        ([("é", None), ("(?a:é)b*+", None)], rurex.ASCII, [1]),
        ([("a", None), ("b*+", None)], rurex.IGNORECASE, [1]),
    ],
)
def test_scanner_position_follows_flags_and_scoped_groups(lexicon, flags, warned):
    _, found = caught(lambda: rurex.Scanner(lexicon, flags))
    assert positions_and_indexes(found) == [
        ("*+", lexicon[index][0].index("*+"), index) for index in warned
    ]


@pytest.mark.parametrize(
    "lexicon",
    [
        [("a*+", None), ("(", None)],
        [("a*+", None), ("b**", None)],
        [("a*+", None), ("(?>c)", None)],
        [("a*+", None), ("(?i)b", None)],
    ],
)
def test_rejected_scanner_lexicon_warns_nothing(lexicon):
    def attempt():
        with pytest.raises(rurex.PatternError):
            rurex.Scanner(lexicon)

    _, found = caught(attempt)
    assert found == []


def test_scanner_without_possessive_modifier_does_not_warn():
    _, found = caught(lambda: rurex.Scanner([(r"a*?", None), (r"a\*+", None), ("[+]+", None)]))
    assert found == []


def test_scanner_result_is_nested_repetition():
    possessive, _ = caught(lambda: rurex.Scanner([("a*+a", None), ("b", None)]))
    nested = rurex.Scanner([("(?:a*)+a", None), ("b", None)])
    assert possessive.scan("aab") == nested.scan("aab")


def test_scanner_warning_names_the_caller_of_scanner():
    _, found = caught(lambda: rurex.Scanner([("a*+", None)]))
    assert len(found) == 1
    assert found[0].filename == __file__


def test_scanner_warning_as_error_raises_every_time():
    with warnings.catch_warnings():
        warnings.simplefilter("error", rurex.PossessiveQuantifierWarning)
        for _ in range(2):
            with pytest.raises(rurex.PossessiveQuantifierWarning):
                rurex.Scanner([("a", None), ("b*+", None)])
        assert rurex.Scanner([("a", None), ("b*", None)]).scan("ab")[0] == []
