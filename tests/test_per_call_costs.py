"""Fixed per-call costs: RegexSet GIL release, module-cache hits, templates."""

import re
import sys
import threading
import time

import pytest

import rurex
from support import gil_enabled

# Past the 4 KB threshold above which a scan releases the GIL.
LONG = "ab " * 4000


def _calls_keep_the_gil(call, calls=20_000):
    """Whether up to `calls` back-to-back invocations of `call` never gave the
    GIL up.

    A helper thread waits for the GIL, and the check is whether it ever gets
    it. The switch interval is far longer than the loop is allowed to run,
    so the helper cannot take the GIL by force: it gets it only when `call`
    releases it. That makes the result independent of how fast the build is.
    """
    interval = 5.0
    budget = 1.0  # well under `interval`, even on a slow debug build
    saved = sys.getswitchinterval()
    parked = threading.Event()
    go = threading.Event()
    got_the_gil = threading.Event()

    def helper():
        parked.set()
        go.wait()  # returns only once this thread holds the GIL
        got_the_gil.set()

    spinner = threading.Thread(target=helper)
    spinner.start()
    try:
        parked.wait()
        time.sleep(0.01)  # the helper is now blocked in `go.wait()`
        sys.setswitchinterval(interval)
        go.set()  # the helper now queues for the GIL, which this thread holds
        start = time.perf_counter()
        for _ in range(calls // 100):
            for _ in range(100):
                call()
            if got_the_gil.is_set() or time.perf_counter() - start > budget:
                break
        return not got_the_gil.is_set()
    finally:
        spinner.join()
        sys.setswitchinterval(saved)


SETS = {
    "str": (rurex.compile_set([r"\d+", r"zz", r"b"]), "ab 12"),
    "bytes": (rurex.compile_set([rb"\d+", rb"zz", rb"b"]), b"ab 12"),
}


@pytest.mark.skipif(not gil_enabled(), reason="the GIL is off: nothing to release")
@pytest.mark.parametrize("method", ["is_match", "matches"])
@pytest.mark.parametrize("kind", ["str", "bytes"])
def test_regex_set_scan_of_a_short_haystack_keeps_the_gil(kind, method):
    rs, hay = SETS[kind]
    assert _calls_keep_the_gil(lambda: getattr(rs, method)(hay))


@pytest.mark.skipif(not gil_enabled(), reason="the GIL is off: nothing to release")
def test_probe_sees_a_call_that_releases_the_gil():
    # The probe has to tell the two apart: a scan of a long haystack
    # releases the GIL (see also `test_gil_handling_of_a_regex_set_scan` in
    # `tests/test_one_shot_bytes_like.py`).
    rs, _ = SETS["str"]
    assert not _calls_keep_the_gil(lambda: rs.is_match(LONG), calls=2_000)


# Replacement templates

BAD_TEMPLATES = [
    r"\q",
    r"\2",
    r"\g<x>",
    r"\g<1",
    r"\g",
    r"\g<100>",
    r"\777",
    "line one\n\\q",
    "é\\q",
]


def _failure(call):
    """The exception a call raises, as a comparable tuple (`re.error` and
    `rurex.error` are different classes, so the class is reduced to a kind)."""
    with pytest.raises(Exception) as info:
        call()
    exc = info.value
    return (
        IndexError if isinstance(exc, IndexError) else "pattern error",
        getattr(exc, "msg", None) or str(exc),
        getattr(exc, "pos", None),
        getattr(exc, "lineno", None),
        getattr(exc, "colno", None),
    )


@pytest.mark.parametrize("template", BAD_TEMPLATES)
@pytest.mark.parametrize("method", ["sub", "subn", "expand"])
def test_template_errors_match_re_on_every_call(method, template):
    # A failing template is never cached: the second call raises the same
    # error as the first, and both are the error `re` raises.
    def call(module, tpl):
        if method == "expand":
            return module.search(r"(a)", "xa").expand(tpl)
        return getattr(module, method)(r"(a)", tpl, "xa")

    expected = _failure(lambda: call(re, template))
    ours = _failure(lambda: call(rurex, template))
    assert ours == expected
    assert _failure(lambda: call(rurex, template)) == ours


@pytest.mark.parametrize("template", [rb"\q", rb"\2", rb"\g<x>", rb"\777"])
@pytest.mark.parametrize("method", ["sub", "expand"])
def test_bytes_template_errors_match_re(method, template):
    def call(module):
        if method == "expand":
            return module.search(rb"(a)", b"xa").expand(template)
        return module.sub(rb"(a)", template, b"xa")

    expected = _failure(lambda: call(re))
    ours = _failure(lambda: call(rurex))
    assert ours == expected
    assert _failure(lambda: call(rurex)) == ours


def test_repeated_templates_give_the_same_result_as_re():
    text = "ab12 cd34 ef56"
    pattern = r"(?P<w>[a-z]+)(\d+)"
    templates = [r"\2\g<w>", r"[\g<0>]", r"\1-\2", "plain", r"\n\t\\", r"\141\0"]
    for _ in range(3):
        for tpl in templates:
            assert rurex.sub(pattern, tpl, text) == re.sub(pattern, tpl, text)
            assert rurex.subn(pattern, tpl, text) == re.subn(pattern, tpl, text)
            m, n = rurex.search(pattern, text), re.search(pattern, text)
            assert m.expand(tpl) == n.expand(tpl)


def test_many_distinct_templates_stay_correct_past_the_cache_bound():
    pattern = rurex.compile(r"(\d)")
    for i in range(200):
        tpl = f"<{i}:\\1>"
        assert rurex.sub(pattern, tpl, "a1") == f"a<{i}:1>"
    # The oldest templates were evicted; they parse and expand again.
    assert rurex.sub(pattern, "<0:\\1>", "a1") == "a<0:1>"


def test_templates_are_resolved_per_pattern():
    # The same template text means different things for two patterns.
    assert rurex.sub(r"(?P<a>x)", r"\g<a>!", "x") == "x!"
    with pytest.raises(IndexError):
        rurex.sub(r"(?P<b>x)", r"\g<a>!", "x")
    assert rurex.sub(r"(x)(y)", r"\2\1", "xy") == "yx"
    with pytest.raises(rurex.error, match="invalid group reference 2"):
        rurex.sub(r"(x)", r"\2\1", "xy")
