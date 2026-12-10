"""`finditer` and the scanner's `search` scan ahead of the caller.

A step that finds its match also finds the next few and keeps them, so a
long scan releases the GIL once per batch instead of never. The answers must
not change: every result equals `re`'s, a pull that stops early scans only
what it needs, and a call that breaks the search sequence (the scanner's
`match`) throws the buffer away and goes on from where the caller is.
"""

import os
import random
import re as stdre
import subprocess
import sys
import threading

import pytest

import rurex

# 8 bytes a match, so a full batch covers more than the 4 KiB gate and a
# ramped-up iterator detaches.
DENSE = "abcdefg " * 20_000
DENSE_BYTES = DENSE.encode()
# 60 matches in 8 KB-spaced filler: every fill covers more than the gate.
SPARSE = ("lorem ipsum dolor sit amet " * 300 + " zxqab 2026 ") * 60
# Characters of every UTF-8 width, so the offset conversion runs.
WIDE = ("é日本🎉 ab cd  " * 700) + "tail"


def _view(m):
    return (m.span(), m.groups(), m.lastindex)


def _items(it):
    return [_view(m) for m in it]


CASES = [
    (r"\w+", DENSE),
    (r"(\w)(\w)?", DENSE),
    (r"\w+", WIDE),
    (r"[^\W\d_]+", WIDE),
    (r"[a-z]{5}\s+(\d+)", SPARSE),
    # Zero-width matches arm the must-advance retry between batches.
    (r"x*", DENSE),
    (r"\b", DENSE),
    (r"\B", WIDE),
    (r"(?m)^", ("ab\n" * 3000)),
    (r"a*?", ("aab" * 2000)),
    (r"(a)|b*", ("aab" * 2000)),
    (r"", "é" * 3000),
]


@pytest.mark.parametrize("as_bytes", [False, True], ids=["str", "bytes"])
@pytest.mark.parametrize(("pattern", "text"), CASES)
def test_finditer_equals_re(pattern, text, as_bytes):
    if as_bytes:
        pattern, text = pattern.encode(), text.encode()
    assert _items(rurex.compile(pattern).finditer(text)) == _items(
        stdre.compile(pattern).finditer(text)
    )


@pytest.mark.parametrize("as_bytes", [False, True], ids=["str", "bytes"])
@pytest.mark.parametrize(
    ("pos", "endpos"),
    [(0, sys.maxsize), (5, sys.maxsize), (1500, 90_000), (0, 4000), (123, 123), (700, 100), (-3, 40_000)],
)
@pytest.mark.parametrize("pattern", [r"\w+", r"x*", r"\b"])
def test_finditer_window_equals_re(pattern, pos, endpos, as_bytes):
    text = DENSE
    if as_bytes:
        pattern, text = pattern.encode(), text.encode()
    ours = rurex.compile(pattern).finditer(text, pos, endpos)
    theirs = stdre.compile(pattern).finditer(text, pos, endpos)
    assert _items(ours) == _items(theirs)


@pytest.mark.parametrize("make", [bytes, bytearray, memoryview])
def test_finditer_equals_re_on_every_bytes_like(make):
    pattern = rb"\w+"
    ours = rurex.compile(pattern).finditer(make(DENSE_BYTES))
    theirs = stdre.compile(pattern).finditer(DENSE_BYTES)
    assert _items(ours) == _items(theirs)


def test_a_partly_drained_iterator_yields_the_rest_in_order():
    ours = rurex.compile(r"\w+").finditer(WIDE)
    theirs = stdre.compile(r"\w+").finditer(WIDE)
    for pulled in (1, 2, 3, 10, 1, 500, 1, 1000):
        for _ in range(pulled):
            assert _view(next(ours)) == _view(next(theirs))
    assert _items(ours) == _items(theirs)
    assert next(ours, None) is None


def test_snapshot_is_not_disturbed_by_a_scan_that_ran_ahead():
    buf = bytearray(DENSE_BYTES)
    it = rurex.compile(rb"\w+").finditer(buf)
    first = [next(it).span() for _ in range(5)]
    # The batch holding the next matches is already scanned.
    buf[:] = b"zz " * 10
    rest = [m.span() for m in it]
    expected = [m.span() for m in stdre.compile(rb"\w+").finditer(DENSE_BYTES)]
    assert first + rest == expected


def test_scanner_snapshot_is_not_disturbed_by_a_scan_that_ran_ahead():
    buf = bytearray(DENSE_BYTES)
    sc = rurex.compile(rb"\w+").scanner(buf)
    first = [sc.search().span() for _ in range(5)]
    buf[:] = b"zz " * 10
    rest = []
    while (m := sc.search()) is not None:
        rest.append(m.span())
    expected = [m.span() for m in stdre.compile(rb"\w+").finditer(DENSE_BYTES)]
    assert first + rest == expected


# --- the scanner -----------------------------------------------------------


def _drain(sc):
    out = []
    while (m := sc.search()) is not None:
        out.append(_view(m))
    return out


@pytest.mark.parametrize("as_bytes", [False, True], ids=["str", "bytes"])
@pytest.mark.parametrize(("pattern", "text"), CASES)
def test_scanner_search_equals_re(pattern, text, as_bytes):
    if as_bytes:
        pattern, text = pattern.encode(), text.encode()
    ours = rurex.compile(pattern).scanner(text)
    theirs = stdre.compile(pattern).scanner(text)
    assert _drain(ours) == _drain(theirs)
    assert ours.search() is None and ours.match() is None


@pytest.mark.parametrize("as_bytes", [False, True], ids=["str", "bytes"])
@pytest.mark.parametrize(("pos", "endpos"), [(0, sys.maxsize), (7, 5000), (3000, sys.maxsize), (9, 9)])
def test_scanner_window_equals_re(pos, endpos, as_bytes):
    pattern, text = r"\w*", WIDE
    if as_bytes:
        pattern, text = pattern.encode(), text.encode()
    ours = rurex.compile(pattern).scanner(text, pos, endpos)
    theirs = stdre.compile(pattern).scanner(text, pos, endpos)
    assert _drain(ours) == _drain(theirs)


SEQUENCE_PATTERNS = [r"\w+", r"\w*", r"[a-z]", r"x*", r"\s|\w{2}", r"(\w)?"]


@pytest.mark.parametrize("as_bytes", [False, True], ids=["str", "bytes"])
@pytest.mark.parametrize("pattern", SEQUENCE_PATTERNS)
@pytest.mark.parametrize("seed", range(6))
def test_interleaved_scanner_search_and_match_equal_re(pattern, seed, as_bytes):
    rng = random.Random(seed)
    text = "ab cd  é日 ef12 gh\n" * 400
    if as_bytes:
        pattern, text = pattern.encode(), text.encode()
    ours = rurex.compile(pattern).scanner(text)
    theirs = stdre.compile(pattern).scanner(text)
    # Runs of one call, so a buffer builds up before each break.
    calls = []
    for _ in range(80):
        calls += [rng.choice(["search", "match"])] * rng.choice([1, 1, 2, 5, 40])
    for call in calls:
        a, b = getattr(ours, call)(), getattr(theirs, call)()
        assert (a and _view(a)) == (b and _view(b)), call


def test_match_after_buffered_searches_continues_from_the_last_pulled_match():
    sc = rurex.compile(r"\w+").scanner("ab cd ef gh ij")
    assert sc.search().span() == (0, 2)
    assert sc.search().span() == (3, 5)
    # "ef" is buffered; the cursor is after "cd", on a space.
    assert sc.match() is None
    assert sc.search() is None  # a failed match ended the scanner


def test_match_at_the_cursor_after_buffered_searches():
    sc = rurex.compile(r"\w+|\s").scanner("ab cd ef gh ij")
    assert [sc.search().span() for _ in range(2)] == [(0, 2), (2, 3)]
    # (3, 5) is buffered; `match` reads it again from the cursor.
    assert sc.match().span() == (3, 5)
    assert sc.search().span() == (5, 6)


# --- the work it does ------------------------------------------------------


def _loop_it(p, h):
    return sum(1 for _ in p.finditer(h))


def _loop_sc(p, h):
    sc = p.scanner(h)
    n = 0
    while sc.search() is not None:
        n += 1
    return n


LOOPS = [pytest.param(_loop_it, id="finditer"), pytest.param(_loop_sc, id="scanner")]


def _detached_refills(matches, bytes_per_match):
    """The refills that release the GIL, from the ramp and the 4 KB gate.

    A refill takes 1, 2, 4, ... up to 1024 matches. The first holds the GIL,
    and each later one detaches when the one before it covered 4 KB of text
    (and enough text is left to be worth it).
    """
    batch, covered, left, detached = 1, 0, matches, 0
    while left:
        if covered >= 4096 and left * bytes_per_match >= 4096:
            detached += 1
        take = min(batch, left)
        covered = take * bytes_per_match
        left -= take
        batch = min(batch * 2, 1024)
    return detached


@pytest.mark.parametrize("loop", LOOPS)
@pytest.mark.parametrize("data", [DENSE, DENSE_BYTES], ids=["str", "bytes"])
def test_a_long_loop_releases_the_gil_once_per_batch(counted, loop, data):
    matches = len(data) // 8
    p = rurex.compile(r"\w+" if isinstance(data, str) else rb"\w+")
    work = counted(lambda: loop(p, data))
    # 20,000 matches of 8 bytes: refills of 1 to 512 matches cover under
    # 4 KB or exactly 4096 and the next refill, the 11th, is the first to
    # detach; 19 refills of up to 1024 matches follow. One release each.
    assert _detached_refills(matches, 8) == 19
    assert work["detached"] == 19
    assert work["searched"] == matches + 1


@pytest.mark.parametrize("loop", LOOPS)
def test_sparse_matches_release_the_gil_once_per_batch(counted, loop):
    p = rurex.compile(rb"[a-z]{5}\s+\d+")
    data = SPARSE.encode()
    work = counted(lambda: loop(p, data))
    # 60 matches 8,112 bytes apart. Refills take 1, 2, 4 and 8 matches, then
    # 10 each (the first plus the nine that start within 64 KiB of its end),
    # then the last 5: nine refills, every one but the first detached, since
    # each covers more than 4 KB.
    assert work["searched"] == 61
    assert work["detached"] == 8


def test_short_haystacks_never_release_the_gil(counted):
    p = rurex.compile(rb"\w+")
    data = b"abcdefg " * 400  # 3.2 KB, under the gate
    assert counted(lambda: _loop_it(p, data))["detached"] == 0
    assert counted(lambda: _loop_sc(p, data))["detached"] == 0


@pytest.mark.parametrize("data", [DENSE, DENSE_BYTES], ids=["str", "bytes"])
def test_the_first_match_costs_one_search_and_no_release(counted, data):
    p = rurex.compile(r"\w+" if isinstance(data, str) else rb"\w+")
    work = counted(lambda: next(p.finditer(data)))
    assert work["detached"] == 0
    assert work["searched"] == 1
    sc = p.scanner(data)
    work = counted(lambda: sc.search())
    assert work["detached"] == 0
    assert work["searched"] == 1


def test_a_pull_scans_ahead_by_doubling(counted):
    it = rurex.compile(rb"\w+").finditer(DENSE_BYTES)
    # Fills hold 1, 2, 4, ... matches: a pull of a buffered match runs no
    # search, so a caller that stops early has paid for at most twice what
    # it took.
    searched = [counted(lambda: next(it))["searched"] for _ in range(10)]
    assert searched == [1, 2, 0, 4, 0, 0, 0, 8, 0, 0]


def test_a_match_call_discards_what_was_scanned_ahead(counted):
    p = rurex.compile(rb"\w+|\s")
    sc = p.scanner(DENSE_BYTES)
    for _ in range(2):
        sc.search()  # fills of 1 and 2: one match is buffered
    # `match` runs from the cursor, whatever is buffered, and the next
    # `search` starts again with a fill of one.
    work = counted(lambda: (sc.match(), sc.search()))
    assert work["anchored"] == 1
    assert work["searched"] == 1


# --- one iterator pulled from several threads ------------------------------

# `re`'s scanner is marked as executing while it scans and raises this for a
# second caller. Its scan holds the GIL, so that happens between threads only
# when the interpreter runs without one; with a GIL the second caller waits.
BUSY = "regular expression scanner already executing"


def _gil_enabled():
    return getattr(sys, "_is_gil_enabled", lambda: True)()


def _share(step, workers=4):
    """Pull `step` (a callable returning a match or None) in `workers`
    threads until it is exhausted. A pull that raises BUSY is retried and
    counted; any other exception is returned. Returns the spans taken, the
    number of BUSY errors, the number of times a pull waited (read from the
    counters of a counting build, else 0) and the other errors."""
    spans, errors = [], []
    busy = [0] * workers
    waited = [0] * workers
    start = threading.Barrier(workers)

    def work(i):
        start.wait()
        while True:
            try:
                m = step()
            except ValueError as exc:
                if str(exc) != BUSY:
                    errors.append(exc)
                    return
                busy[i] += 1
                continue
            except BaseException as exc:  # noqa: BLE001 - the test reports it
                errors.append(exc)
                return
            if m is None:
                break
            spans.append(m.span())
        if hasattr(rurex, "_counters"):
            waited[i] = rurex._counters()["waited"]

    threads = [threading.Thread(target=work, args=(i,)) for i in range(workers)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    return spans, sum(busy), sum(waited), errors


def _run_shared(shared, kind):
    """One shared iterator or scanner over a haystack large enough that it
    reaches refills that release the GIL: the spans taken (sorted), the
    BUSY count, the waits, the other errors and the spans `re` finds."""
    data = DENSE * 8
    pattern = r"\w+"
    if kind == "bytes":
        data, pattern = data.encode(), pattern.encode()
    p = rurex.compile(pattern)
    if shared == "finditer":
        it = p.finditer(data)
        step = lambda: next(it, None)  # noqa: E731
    else:
        step = p.scanner(data).search
    spans, busy, waited, errors = _share(step)
    expected = [m.span() for m in stdre.compile(pattern).finditer(data)]
    return sorted(spans), busy, waited, errors, expected


@pytest.mark.parametrize("kind", ["str", "bytes"])
@pytest.mark.parametrize("shared", ["finditer", "scanner"])
def test_threads_sharing_one_iterator_get_each_match_once(kind, shared):
    # Each match goes to exactly one caller on every build. With a GIL the
    # threads take turns and none raises; without one the second caller
    # raises BUSY, as `re` does, and the test retries it. Contention is
    # near certain with four threads on 160,000 matches; the loop only
    # keeps a lucky run from failing the free-threaded check.
    busy_total = waited_total = 0
    counting = hasattr(rurex, "_counters")
    for _ in range(20):
        spans, busy, waited, errors, expected = _run_shared(shared, kind)
        assert errors == []
        assert spans == expected
        busy_total += busy
        waited_total += waited
        if busy_total or (_gil_enabled() and (waited_total or not counting)):
            break
    if _gil_enabled():
        assert busy_total == 0
        if counting:
            assert waited_total > 0, "no pull ever waited for another"
    else:
        assert busy_total > 0, "no thread ever found the scanner executing"


def test_reading_pattern_never_makes_a_scan_raise():
    # `re`'s scanner exposes `pattern` as a plain attribute, so reading it
    # while another thread scans must neither raise nor make the scan raise.
    p = rurex.compile(rb"\w+")
    for _ in range(20):
        sc = p.scanner(DENSE_BYTES * 8)
        errors, taken = [], []
        stop = threading.Event()
        start = threading.Barrier(3)

        def read():
            start.wait()
            while not stop.is_set():
                try:
                    assert sc.pattern is p
                except BaseException as exc:  # noqa: BLE001
                    errors.append(exc)
                    return

        def scan():
            start.wait()
            while True:
                try:
                    m = sc.search()
                except BaseException as exc:  # noqa: BLE001
                    errors.append(exc)
                    return
                if m is None:
                    return
                taken.append(m)

        readers = [threading.Thread(target=read) for _ in range(2)]
        scanner = threading.Thread(target=scan)
        for t in [*readers, scanner]:
            t.start()
        scanner.join()
        stop.set()
        for t in readers:
            t.join()
        assert errors == []
        assert len(taken) == len(DENSE_BYTES.split()) * 8


@pytest.mark.skipif(
    _gil_enabled(), reason="needs a free-threaded build to turn the GIL back on"
)
def test_a_free_threaded_build_with_the_gil_enabled_serializes():
    # `re` raises BUSY only without a GIL, so with PYTHON_GIL=1 it waits.
    script = (
        "import sys; sys.path.insert(0, sys.argv[1]);"
        "import test_scan_ahead as t;"
        "assert t._gil_enabled();"
        "r = [t._run_shared(s, 'bytes') for s in ('finditer', 'scanner')];"
        "print([(x[0] == x[4], x[1], x[3]) for x in r])"
    )
    run = subprocess.run(
        [sys.executable, "-c", script, os.path.dirname(__file__)],
        env={**os.environ, "PYTHON_GIL": "1"},
        capture_output=True,
        text=True,
    )
    assert run.returncode == 0, run.stderr
    assert run.stdout.strip() == "[(True, 0, []), (True, 0, [])]", run.stderr
