"""Concurrency smoke tests: the GIL-release (detach) paths must not
deadlock or corrupt results under threads."""

import random
import re as stdre
from concurrent.futures import ThreadPoolExecutor

import rurex


def test_concurrent_findall_shared_regex():
    text = "abc123 " * 2000
    rx = rurex.compile(r"(\w+)(\d+)")
    expected = rx.findall(text)
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(lambda _: rx.findall(text), range(8)))
    assert all(r == expected for r in results)


def test_concurrent_module_functions_share_cache():
    text = "abc123 " * 2000
    expected = rurex.findall(r"(\w+)(\d+)", text)
    with ThreadPoolExecutor(max_workers=4) as pool:
        futures = [
            pool.submit(rurex.findall, r"(\w+)(\d+)", text) for _ in range(8)
        ]
        results = [f.result() for f in futures]
    assert all(r == expected for r in results)


def test_concurrent_long_scan_is_parallelizable():
    # A long scan releases the GIL; other threads must make progress
    # while it runs.
    big = "x" * 2_000_000 + "needle"
    with ThreadPoolExecutor(max_workers=2) as pool:
        scan = pool.submit(rurex.search, r"needle", big)
        spinner = pool.submit(rurex.findall, r"\d+", "1 " * 10_000)
        assert scan.result().span() == (2_000_000, 2_000_006)
        assert len(spinner.result()) == 10_000


# The engine cache (ADR-0029): more live patterns than a thread's busy-path
# table holds, a shared pattern used by more threads than it has slots, and
# patterns dropped while other threads search.


def _same_results(rx, ref, text):
    for method in ("search", "match", "fullmatch"):
        got, want = getattr(rx, method)(text), getattr(ref, method)(text)
        assert (got is None) == (want is None)
        if got is not None:
            assert (got.span(), got.groups()) == (want.span(), want.groups())
    assert [m.span(1) for m in rx.finditer(text)] == [
        m.span(1) for m in ref.finditer(text)
    ]
    assert rx.findall(text) == ref.findall(text)
    assert rx.sub("-", text) == ref.sub("-", text)
    assert rx.subn("-", text) == ref.subn("-", text)


def _rotating_patterns(count):
    words = [f"w{i}" for i in range(count)]
    pairs = [
        (rurex.compile(rf"(\w*?){w}(\d*)"), stdre.compile(rf"(\w*?){w}(\d*)"))
        for w in words
    ]
    return pairs, [f"aa {w} bb{w}77 {w}" for w in words]


def test_rotating_through_more_patterns_than_the_cache_holds():
    # 40 patterns, each with up to three engines, rotated in an order that
    # defeats any small fixed-size cache.
    pairs, texts = _rotating_patterns(40)
    for round_ in range(3):
        for i, (rx, ref) in enumerate(pairs):
            _same_results(rx, ref, texts[i])
            _same_results(rx, ref, texts[(i * 7 + round_) % 40])


def test_rotating_patterns_build_each_cache_once(counted):
    # The work the cache handoff removes: a thread that rotates through
    # more patterns than the old four-entry table rebuilt a cold lazy DFA
    # on nearly every call. Now each pattern builds its state once.
    pairs, texts = _rotating_patterns(40)

    def rotate():
        for _ in range(3):
            for (rx, _ref), text in zip(pairs, texts):
                rx.search(text)

    assert counted(rotate)["caches"] == 40
    assert counted(rotate)["caches"] == 0


def test_shared_pattern_beyond_its_cache_slots_matches_re():
    # Long haystacks release the GIL, so more threads than a pattern has
    # cache slots search it at once on a free-threaded build, and the
    # extra ones take the fallback path.
    text = "abc123 " * 4000
    rx, ref = rurex.compile(r"(\w+?)(\d+)"), stdre.compile(r"(\w+?)(\d+)")
    expected = ref.findall(text)
    with ThreadPoolExecutor(max_workers=12) as pool:
        futures = [pool.submit(rx.findall, text) for _ in range(48)]
        assert all(f.result() == expected for f in futures)
        futures = [pool.submit(rx.sub, "-", text) for _ in range(24)]
        assert all(f.result() == ref.sub("-", text) for f in futures)


def test_rotating_patterns_on_many_threads_match_re():
    pairs, texts = _rotating_patterns(40)

    def work(seed):
        rng = random.Random(seed)
        for _ in range(300):
            i, j = rng.randrange(40), rng.randrange(40)
            _same_results(*pairs[i], texts[j])

    with ThreadPoolExecutor(max_workers=8) as pool:
        for f in [pool.submit(work, seed) for seed in range(8)]:
            f.result()


def test_dropping_patterns_while_other_threads_search():
    text = " ".join(f"w{i}" for i in range(8))
    shared = [
        (rurex.compile(rf"(\w*w{i}\w*)"), stdre.compile(rf"(\w*w{i}\w*)"))
        for i in range(8)
    ]

    def work(n):
        for i in range(n):
            rx = rurex.compile(rf"(\w+)x{i}\d?")
            assert rx.search(f"abx{i}5").group(1) == "ab"
            assert rx.fullmatch(f"abx{i}") is not None
            assert rx.findall(f"abx{i} cdx{i}") == ["ab", "cd"]
            del rx
            _same_results(*shared[i % 8], text)

    with ThreadPoolExecutor(max_workers=12) as pool:
        for f in [pool.submit(work, 80) for _ in range(12)]:
            f.result()
