"""`Match` group reads on bytes-like haystacks copy only the slice they return.

A bytearray, memoryview, array or other buffer is read through the buffer
protocol, so `group()`, `groups()`, `groupdict()`, `m[...]` and `expand()`
cost the size of the returned pieces, not the size of the haystack. Values
equal what stdlib `re` returns and are plain `bytes`; `Match.string` is the
original object. The haystack is a live buffer: a read after the match sees
its current contents, clamped to its current length, as `re` does.
"""

import array
import re as stdre
import sys

import pytest

import rurex

PATTERN = rb"(?P<word>[a-z]+)(?P<digits>\d+)?(x)?"
TEXT = b"..abc123.. zz ..q.. end"


class BytesSub(bytes):
    pass


def _views():
    padded = memoryview(b"JUNK" + TEXT + b"JUNK")[4:-4]
    yield "bytes", TEXT
    yield "bytes subclass", BytesSub(TEXT)
    yield "bytearray", bytearray(TEXT)
    yield "memoryview of bytes", memoryview(TEXT)
    yield "memoryview of bytearray", memoryview(bytearray(TEXT))
    yield "memoryview slice at an offset", padded
    yield "array b", array.array("b", TEXT)
    yield "array B", array.array("B", TEXT)
    wide = TEXT + b"\0" * (-len(TEXT) % 4)
    for code in "hi":
        items = array.array(code)
        items.frombytes(wide)
        yield f"array {code}", items
    yield "memoryview cast to h", memoryview(wide).cast("h")
    yield "memoryview 2-D", memoryview(wide).cast("B", (len(wide) // 4, 4))


HAYSTACKS = list(_views())
IDS = [name for name, _ in HAYSTACKS]
OBJECTS = [obj for _, obj in HAYSTACKS]


def _expand(module, m, hay, template):
    # Before 3.12 `re.Match.expand` runs in Python and calls
    # `match.string[:0].join`, which a memoryview or an array lacks. The
    # oracle then expands over a `bytes` copy, which matches at the same
    # byte offsets.
    if module is stdre and sys.version_info < (3, 12) and not isinstance(hay, (bytes, bytearray)):
        m = stdre.compile(PATTERN).search(bytes(hay))
    return m.expand(template)


def _groups(module, hay):
    ours = module.compile(PATTERN).search(hay)
    return ours, (
        ours.group(),
        ours.group(0, "word", 2),
        ours.groups(),
        ours.groups(b"-"),
        ours.groupdict(),
        ours[0],
        ours["word"],
        ours[2],
        _expand(module, ours, hay, rb"<\g<word>|\2|\g<0>>"),
        repr(ours.group()),
    )


@pytest.mark.parametrize("hay", OBJECTS, ids=IDS)
def test_group_values_equal_re(hay):
    m, got = _groups(rurex, hay)
    ref, want = _groups(stdre, hay)
    assert got == want
    assert m.span() == ref.span()
    assert m.string is hay
    for value in (m.group(), m.groups()[0], m[1], *m.groupdict().values()):
        assert type(value) in (bytes, type(None))


@pytest.mark.parametrize("hay", OBJECTS, ids=IDS)
def test_every_group_of_every_match_equals_re(hay):
    p, ref = rurex.compile(PATTERN), stdre.compile(PATTERN)
    ours = [(m.group(), m.groups(), m.span()) for m in p.finditer(hay)]
    theirs = [(m.group(), m.groups(), m.span()) for m in ref.finditer(hay)]
    assert ours == theirs
    assert len(ours) > 1


@pytest.mark.parametrize(
    "empty",
    [
        bytearray(),
        memoryview(b""),
        array.array("h"),
        memoryview(bytes(8)).cast("B", (2, 4))[:0],  # shape (0, 4)
    ],
    ids=["bytearray", "memoryview", "array", "zero-row 2-D memoryview"],
)
def test_group_of_a_match_on_an_empty_buffer(empty):
    assert rurex.search(b"x*", empty).group() == stdre.search(b"x*", empty).group() == b""


def test_non_contiguous_memoryview_is_still_read():
    # `re` rejects a non-contiguous buffer; rurex has always accepted it
    # and reads its logical bytes.
    view = memoryview(b"a1b2c3d4e5")[::2]
    with pytest.raises(TypeError):
        stdre.search(rb"b.d", view)
    m = rurex.search(rb"(b.)d", view)
    assert (m.span(), m.group(), m.group(1), m.string is view) == ((1, 4), b"bcd", b"bc", True)


# What a group read returns after the haystack changed. `re` and rurex
# agree: the read sees the current contents, clamped to the current
# length, and never touches memory outside the buffer.
def _mutations():
    yield "unchanged", lambda ba: None
    yield "shrunk to empty", lambda ba: ba.clear()
    yield "shrunk inside the match", lambda ba: ba.__delitem__(slice(5, None))
    yield "shrunk before the match", lambda ba: ba.__delitem__(slice(0, 2))
    yield "overwritten", lambda ba: ba.__setitem__(slice(None), b"x" * len(ba))
    yield "grown", lambda ba: ba.extend(b"y" * 4096)
    yield "reallocated and grown", lambda ba: ba.__iadd__(b"z" * 1_000_000)
    yield "shifted by a prefix", lambda ba: ba.__setitem__(slice(0, 0), b"__")


@pytest.mark.parametrize("mutate", [pytest.param(f, id=n) for n, f in _mutations()])
def test_bytearray_changed_after_the_match(mutate):
    results = []
    for module in (rurex, stdre):
        hay = bytearray(b"abc def1 ghi")
        m = module.compile(rb"(?P<w>d)(e)(f)(\d)").search(hay)
        mutate(hay)
        results.append((
            m.group(),
            m.group(1, 4),
            m.groups(),
            m.groupdict(),
            m[0],
            m.expand(rb"\1-\g<0>"),
            m.span(),
            m.string is hay,
        ))
    assert results[0] == results[1]


def test_memoryview_of_a_resized_bytearray_cannot_resize_it():
    # A live view blocks the resize (BufferError); a released view no
    # longer reads and fails like `re` does. Neither crashes.
    backing = bytearray(b"abc def")
    view = memoryview(backing)
    m = rurex.compile(rb"d(e)f").search(view)
    with pytest.raises(BufferError):
        backing.clear()
    assert m.group(1) == b"e"
    view.release()
    ref_view = memoryview(bytearray(b"abc def"))
    ref = stdre.compile(rb"d(e)f").search(ref_view)
    ref_view.release()
    with pytest.raises(TypeError) as theirs:
        ref.group()
    with pytest.raises(TypeError) as ours:
        m.group()
    assert str(ours.value) == str(theirs.value)
    assert m.span() == (4, 7)


@pytest.mark.parametrize(
    "read",
    [
        lambda m: m.group(),
        lambda m: m.group(1, "w"),
        lambda m: m[1],
        lambda m: m.groups(),
        lambda m: m.groupdict(),
        lambda m: m.expand(rb"\1-\g<0>"),
        lambda m: repr(m),
    ],
    ids=["group", "group-many", "getitem", "groups", "groupdict", "expand", "repr"],
)
def test_reading_a_group_leaves_the_bytearray_resizable(read):
    # A read that kept the buffer exported (a memoryview left alive) would
    # make the next resize raise BufferError.
    hay = bytearray(b"abc def")
    m = rurex.compile(rb"d(?P<w>e)f").search(hay)
    read(m)
    hay.extend(b" more")
    read(m)
    hay.clear()
    assert m.string is hay


def test_array_resized_after_the_match():
    for module in (rurex, stdre):
        a = array.array("h", [0x6261, 0x6463, 0x6665])
        m = module.compile(rb"(cd)e?").search(a)
        del a[1:]
        assert (m.group(), m.group(1), m.span()) == (b"", b"", (2, 5))


@pytest.mark.parametrize(
    "make",
    [bytearray, lambda data: memoryview(bytearray(data)), lambda data: array.array("B", data)],
    ids=["bytearray", "memoryview", "array"],
)
@pytest.mark.parametrize(
    "read",
    [
        lambda m: m.group(),
        lambda m: m.groups(),
        lambda m: m.expand(rb"<\g<0>>"),
    ],
    ids=["group", "groups", "expand"],
)
def test_group_read_per_finditer_match_copies_only_the_pieces(counted, make, read):
    # Each match has one group, so a read copies that group once: the total
    # is the sum of the group lengths. Copying the whole haystack per read
    # would count len(haystack) * matches.
    data = b"ab " * 20_000
    pattern = rb"(\w+)"
    matches = list(rurex.compile(pattern).finditer(make(data)))
    pieces = sum(len(m.group()) for m in stdre.finditer(pattern, data))
    assert len(matches) == 20_000
    counts = counted(lambda: [read(m) for m in matches])
    assert counts["copied"] == pieces, (
        "guards: a Match read copies only the bytes it returns out of a "
        "bytes-like haystack, so a loop over the matches is linear."
    )


def test_strided_memoryview_read_copies_the_whole_view(counted):
    # A strided view refuses cast("B"), so a read flattens it whole: the
    # one case that still costs the object's size.
    view = memoryview(bytearray(b"a1b2c3d4"))[::2]
    m = rurex.compile(rb"(\w+)").search(view)
    counts = counted(lambda: m.group())
    assert counts["copied"] == len(view)
