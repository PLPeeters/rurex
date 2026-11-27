"""Run the benchmark suite (rurex vs re) and write results.json.

Usage:
    python benchmarks/run.py [--quick] [--test NAME]

For every test and every sweep point, times the operation for both
engines end to end (auto-calibrated iterations like timeit, median of
3 repeats). The pathological test is single-shot with a 2 s timeout
guard on `re`.

Must be run against a release build: `maturin develop --release`.
The whole matrix holds `/tmp/core4.lock` so another benchmark cannot use
the same cores.
"""

import functools
import hashlib
import importlib.machinery
import itertools
import json
import os
import pathlib
import platform
import signal
import statistics
import subprocess
import sys
import tempfile
import threading
import time
import timeit

import re as stdre

import rurex
from suite import TESTS

import corelock
import measurement

HERE = pathlib.Path(__file__).parent
REPEATS = 3
PATHO_TIMEOUT_S = 2.0

# A cold encoding-regime row must not speed up across its repeats; a
# warm row is expected to be far faster than the cold row it pairs with.
# The drift test is a coarse check. The exact one is `utf8_cached`.
COLD_DRIFT_MIN = 0.85
WARM_SLOWER_MAX = 1.10
RE_CONTROL_TOLERANCE = 0.25
WARMER_PROBE_CHARS = 100_000
# A cold row rotates over this many equal strings. rurex fills the UTF-8
# cache of a string that one thread reads through its end twice in a row
# (ADR-0034), so two consecutive calls must never get the same object.
COLD_COPIES = 2


def time_per_call(op, quick=False):
    timer = timeit.Timer(op)
    number, _ = timer.autorange()
    repeats = 2 if quick else REPEATS
    times = [t / number for t in timer.repeat(repeat=repeats, number=number)]
    return statistics.median(times)


def time_per_call_checked(op, quick=False):
    """Per-call median plus the first-to-last repeat ratio.

    A cold-row measurement must not warm CPython's UTF-8 cache while it
    runs, so a ratio far below 1 means something did, and the row no
    longer measures what it claims (ADR-0025). The ratio is a coarse
    check; `measure_point` also tests the cold strings themselves.
    """
    timer = timeit.Timer(op)
    number, _ = timer.autorange()
    repeats = 2 if quick else REPEATS
    times = [t / number for t in timer.repeat(repeat=repeats, number=number)]
    drift = times[-1] / times[0] if times[0] > 0 else 1.0
    return statistics.median(times), drift


_warmer_checked = False


def cold_copies(text, count=COLD_COPIES):
    """`count` distinct `str` objects equal to `text`, none with a UTF-8
    cache. Each concatenation allocates a new object, so a copy is cold
    whatever state `text` has. rurex's record of its last cold read is
    cleared too: a copy allocated at the address of a freed string would
    otherwise be filled by its first call."""
    copies = [text[:1] + text[1:] for _ in range(count)]
    measurement.forget_last_cold_read()
    return copies


def utf8_cached(text):
    """True when CPython holds a UTF-8 copy of the non-ASCII `str`.

    `sys.getsizeof` counts that copy, and a fresh equal copy has none,
    so the comparison needs no engine and no counters.
    """
    return sys.getsizeof(text) > sys.getsizeof(text[:1] + text[1:])


def check_warmer():
    """Prove the cold and warm regimes work once, before any row is trusted.

    A per-row "warm is faster than cold" rule cannot distinguish a
    broken warmer from an operation that is simply expensive on its own
    (a split that returns 40 000 parts hides a 0.5 ms encode), so the
    mechanism is verified once on a probe where the encode dominates.
    Both states are also read off the strings, so the proof does not
    rest on timing alone.
    """
    global _warmer_checked
    if _warmer_checked:
        return
    probe = "привет мир данные здесь и\n" * (
        WARMER_PROBE_CHARS // len("привет мир данные здесь и\n")
    )
    rx = rurex.compile(r"\S+")

    def best(texts):
        t0 = time.perf_counter()
        for text in itertools.islice(itertools.cycle(texts), 6):
            rx.search(text)
        return (time.perf_counter() - t0) / 6

    cold_texts = cold_copies(probe)
    cold = best(cold_texts)
    if any(utf8_cached(text) for text in cold_texts):
        raise SystemExit("warmer self-check failed: a cold probe was filled")
    (warm_text,) = cold_copies(probe, 1)
    warm_utf8(warm_text)
    if not utf8_cached(warm_text):
        raise SystemExit("warmer self-check failed: the warmer filled nothing")
    warm = best([warm_text])
    if not warm < cold * 0.5:
        raise SystemExit(
            f"warmer self-check failed: cold {fmt(cold)}, warm {fmt(warm)}"
        )
    print(f"    warmer self-check: {fmt(cold)} cold, {fmt(warm)} warm")
    _warmer_checked = True


def warm_utf8(obj):
    """Fill CPython's per-string UTF-8 cache.

    rurex fills it when one thread reads a string through its end twice
    in a row (ADR-0034), so two searches with a pattern that has no
    required first byte do it. It runs outside the timed region and is
    documented in ADR-0025; the `re` columns are the control that it
    worked, because `re` never encodes and must not change between the
    cold and warm rows.
    """
    measurement.forget_last_cold_read()
    rx = rurex.compile("(?s).")
    rx.search(obj)
    rx.search(obj)


def rotating(call, texts):
    """A zero-argument op that applies `call` to the next of `texts`.

    A `cold` row times this, so two consecutive calls never read the same
    object. Preparing the copies outside the timer keeps the copy cost
    out of the measurement; the rotation adds one `next()` to a call that
    costs hundreds of microseconds.
    """
    rotation = itertools.cycle(texts)
    return lambda: call(next(rotation))


def bound_call(rx, op_name, repl):
    """`rx`'s `op_name` method as a one-argument callable on the haystack."""
    if op_name == "sub":
        return functools.partial(rx.sub, repl)
    return getattr(rx, op_name)


def threaded_pile_point(pattern, text, nthreads, pile):
    """One threading benchmark point: a fixed pile of `pile` searches
    split across `nthreads` barrier-started workers; returns the
    wall-clock seconds to finish the whole pile (max of per-thread
    walls, which are equal by construction). One measurement per
    point — each is already an aggregate of thousands of ops."""
    import re as stdre

    import rurex

    rx = rurex.compile(pattern)
    rre = stdre.compile(pattern)
    iters = max(1, pile // nthreads)
    barrier = threading.Barrier(nthreads)

    def run_engine(engine):
        walls = [0.0] * nthreads
        thread_cpu = [0.0] * nthreads

        def work(i):
            barrier.wait()
            cpu0 = time.thread_time()
            t0 = time.perf_counter()
            for _ in range(iters):
                engine.search(text)
            walls[i] = time.perf_counter() - t0
            thread_cpu[i] = time.thread_time() - cpu0

        threads = [threading.Thread(target=work, args=(i,)) for i in range(nthreads)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        wall = max(walls)
        if measurement.gil_enabled():
            # GIL workers may legitimately wait on the lock; per-worker
            # efficiency would look like a stolen core. Use process CPU.
            eff = sum(thread_cpu) / wall if wall > 0 else 0.0
        else:
            eff, _ = measurement.efficiency(thread_cpu, walls, gil=False)
        return wall, eff

    re_wall, re_eff = run_engine(rre)
    ru_wall, ru_eff = run_engine(rx)
    return re_wall, ru_wall, re_eff, ru_eff


def guarded_once(op, timeout_s):
    """Run op once, returning seconds or None on timeout."""

    def handler(signum, frame):
        raise TimeoutError

    old = signal.signal(signal.SIGALRM, handler)
    signal.alarm(int(timeout_s) + 1)
    try:
        t0 = time.perf_counter()
        op()
        return time.perf_counter() - t0
    except TimeoutError:
        return None
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, old)


def measure_point(op_name, pattern, text, quick, value=None, pile=8000,
                  threads=None, repl=None, regime=None):
    # The `bytes` regime feeds UTF-8 bytes, so its pattern and template
    # must be bytes too; every other regime is a `str`.
    if isinstance(text, bytes):
        pattern = pattern.encode() if isinstance(pattern, str) else pattern
        if isinstance(repl, str):
            repl = repl.encode()
    re_rx = stdre.compile(pattern)
    rurex_rx = rurex.compile(pattern)

    # A warm row is warm before the timer starts. A cold row rotates over
    # equal copies so that none is read twice in a row, and the copies are
    # checked after the timing (below).
    cold_texts = None
    if regime is not None and regime.endswith("-warm"):
        warm_utf8(text)
        if not utf8_cached(text):
            raise SystemExit(f"warm row {regime}: the warmer filled nothing")
    elif regime is not None and regime.endswith("-cold"):
        cold_texts = cold_copies(text)

    if op_name == "threaded_search":
        nthreads = threads if threads is not None else value
        min_eff = measurement.min_efficiency()
        rejected = []
        for attempt in range(measurement.retries() + 1):
            re_s, ru_s, re_eff, ru_eff = threaded_pile_point(
                pattern, text, nthreads, pile
            )
            if min(re_eff, ru_eff) >= min_eff:
                return re_s, ru_s
            rejected.append((re_eff, ru_eff))
            print(
                f"    rejected threads={nthreads} "
                f"efficiency={re_eff:.2f}/{ru_eff:.2f} "
                f"< {min_eff:.2f}",
                flush=True,
            )
        raise SystemExit(
            f"threaded benchmark rejected after {measurement.retries() + 1} "
            f"attempts: {rejected[-1]}"
        )
    if op_name == "search":
        op_re = lambda: re_rx.search(text)
        op_ru = lambda: rurex_rx.search(text)
    elif op_name == "findall":
        op_re = lambda: re_rx.findall(text)
        op_ru = lambda: rurex_rx.findall(text)
    elif op_name == "split":
        op_re = lambda: re_rx.split(text)
        op_ru = lambda: rurex_rx.split(text)
    elif op_name == "sub":
        if repl is None:
            raise ValueError("op 'sub' needs a repl")
        op_re = lambda: re_rx.sub(repl, text)
        op_ru = lambda: rurex_rx.sub(repl, text)
    elif op_name == "guarded_search":
        # re explodes: single shot under a timeout guard.
        re_s = guarded_once(lambda: re_rx.search(text), PATHO_TIMEOUT_S)
        ru_s = time_per_call(lambda: rurex_rx.search(text), quick)
        return re_s, ru_s
    else:
        raise ValueError(op_name)

    if regime is None:
        return time_per_call(op_re, quick), time_per_call(op_ru, quick)
    if cold_texts is not None:
        op_re = rotating(bound_call(re_rx, op_name, repl), cold_texts)
        op_ru = rotating(bound_call(rurex_rx, op_name, repl), cold_texts)
    re_s, re_drift = time_per_call_checked(op_re, quick)
    ru_s, ru_drift = time_per_call_checked(op_ru, quick)
    if cold_texts is not None and any(map(utf8_cached, cold_texts)):
        raise SystemExit(
            f"cold row {regime} was filled while it ran; the row would "
            "not measure the transcode"
        )
    if not regime.endswith("-warm"):
        for who, drift in (("re", re_drift), ("rurex", ru_drift)):
            if drift < COLD_DRIFT_MIN:
                raise SystemExit(
                    f"cold row {regime} warmed up under {who}: last repeat "
                    f"is {drift:.2f} of the first; the row would not "
                    "measure the transcode"
                )
    return re_s, ru_s


def check_regimes(points, name):
    """Validate the cache manipulation of one regime sweep.

    rurex's warm row must be clearly faster than its cold row (that is
    the transcode), and `re`'s two rows must agree: `re` matches the UCS
    buffer directly, so it never encodes, and a difference means the
    harness warmed the object wrongly, not that rurex changed. See
    ADR-0025.
    """
    by = {p["value"]: p for p in points}
    for kind in ("latin1", "ucs2", "ucs4"):
        cold, warm = by.get(f"{kind}-cold"), by.get(f"{kind}-warm")
        if not cold or not warm:
            continue
        c, w = cold["rurex_s"], warm["rurex_s"]
        if c and w and w > c * WARM_SLOWER_MAX:
            raise SystemExit(
                f"{name}: {kind} warm row ({fmt(w)}) is slower than its "
                f"cold row ({fmt(c)}); a warm row cannot cost more than "
                "a cold one"
            )
        c, w = cold["re_s"], warm["re_s"]
        if not c or not w or min(c, w) < 5e-6:
            continue  # too small to be a control
        if abs(w - c) > RE_CONTROL_TOLERANCE * max(c, w):
            raise SystemExit(
                f"{name}: re's {kind} rows differ between cold "
                f"({fmt(c)}) and warm ({fmt(w)}); re never encodes, so "
                "the cache manipulation is wrong"
            )


def run_test(test, quick):
    regime_axis = bool(test.get("regime_axis"))
    result = {
        "name": test["name"],
        "title": test["title"],
        "description": test["description"],
        "pattern": test["pattern"],
        "repl": test.get("repl"),
        "regime_axis": regime_axis,
        "data_example": test["data_example"],
        "op": test["op"],
        "sweeps": [],
    }
    if regime_axis:
        check_warmer()
    for sweep in test["sweeps"]:
        points = []
        for value in sweep["values"]:
            text = sweep["make"](value)
            regime = value if regime_axis else None
            re_s, ru_s = measure_point(
                test["op"], test["pattern"], text, quick,
                value=value, pile=test.get("pile", 8000),
                threads=test.get("threads"), repl=test.get("repl"),
                regime=regime,
            )
            points.append(
                {
                    "value": value,
                    "re_s": re_s,
                    "rurex_s": ru_s,
                    "regime": regime,
                    "chars": len(text) if isinstance(text, str) else None,
                    "bytes": len(text) if isinstance(text, bytes) else None,
                }
            )
            re_txt = fmt(re_s) if re_s is not None else ">= 2s (timeout)"
            print(
                f"    {sweep['param']}={value:<8} re {re_txt:>10}   "
                f"rurex {fmt(ru_s):>10}"
            )
        # rurex may sweep a wider range for guarded tests
        extra_values = sweep.get("values_rurex")
        if extra_values:
            for value in extra_values:
                if value in sweep["values"]:
                    continue
                text = sweep["make"](value)
                _, ru_s = measure_point(test["op"], test["pattern"], text, quick)
                points.append({"value": value, "re_s": None, "rurex_s": ru_s})
                print(
                    f"    {sweep['param']}={value:<8} re {'-':>10}   "
                    f"rurex {fmt(ru_s):>10}"
                )
        if regime_axis:
            check_regimes(points, test["name"])
        points.sort(key=lambda p: p["value"])
        result["sweeps"].append(
            {
                "param": sweep["param"],
                "unit": sweep["unit"],
                "label": sweep["label"],
                # "str"/"bytes" when a test is measured on both forms
                # (ADR-0025); None for every other sweep.
                "form": sweep.get("form"),
                "points": points,
            }
        )
    return result


def stale_against_sources(info):
    """True when the loaded extension predates the Rust sources.

    `make bench` rebuilds before measuring, so a stale binary means
    someone bypassed it (or a build quietly failed); the run must say so
    instead of publishing numbers that do not belong to the tree.
    """
    if not info.get("mtime_ns"):
        return False
    newest = 0
    for path in (HERE.parent / "src").rglob("*.rs"):
        newest = max(newest, path.stat().st_mtime_ns)
    for name in ("Cargo.toml", "Cargo.lock"):
        path = HERE.parent / name
        if path.exists():
            newest = max(newest, path.stat().st_mtime_ns)
    return bool(newest) and info["mtime_ns"] < newest


def environment():
    cpu = ""
    try:
        with open("/proc/cpuinfo") as f:
            for line in f:
                if line.startswith("model name"):
                    cpu = line.split(":", 1)[1].strip()
                    break
    except OSError:
        cpu = platform.processor() or platform.machine()
    return {
        "cpu": cpu,
        "python": platform.python_implementation() + " " + platform.python_version(),
        "os": f"{platform.system()} {platform.release()}",
        "rurex": rurex.__version__,
        "rurex_extension": measurement.extension_identity(),
        "timeout_s": PATHO_TIMEOUT_S,
    }


def fmt(seconds):
    if seconds is None:
        return "-"
    if seconds < 1e-6:
        return f"{seconds * 1e9:.0f} ns"
    if seconds < 1e-3:
        return f"{seconds * 1e6:.1f} µs"
    if seconds < 1:
        return f"{seconds * 1e3:.2f} ms"
    return f"{seconds:.2f} s"


def free_python():
    """Interpreter for the free-threaded tests: env override first,
    then the conventional .venv-t."""
    cand = os.environ.get("RUREX_FREE_PYTHON")
    if cand and pathlib.Path(cand).exists():
        return cand
    cand = HERE.parent / ".venv-t" / "bin" / "python"
    if cand.exists():
        return str(cand)
    return None


def is_freethreaded():
    return not getattr(sys, "_is_gil_enabled", lambda: True)()


def main():
    quick = "--quick" in sys.argv
    only = None
    if "--test" in sys.argv:
        only = sys.argv[sys.argv.index("--test") + 1]

    measurement.require_plain_build()
    limit = measurement.max_load()
    if limit is not None:
        load = measurement.loadavg()
        if load and load[0] > limit:
            raise SystemExit(
                f"system load {load[0]:.2f} exceeds max load {limit:.2f}"
            )

    # Child mode: run ONLY the free-threaded tests (we ARE the
    # free-threaded interpreter) and write them to the given path.
    if "--free-child" in sys.argv:
        out_path = pathlib.Path(sys.argv[sys.argv.index("--free-child") + 1])
        child = {
            "environment": {
                "free_python": platform.python_version(),
                "rurex_extension": measurement.extension_identity(),
            },
            "tests": [],
        }
        if not is_freethreaded():
            raise SystemExit("--free-child requires a free-threaded interpreter")
        if stale_against_sources(child["environment"]["rurex_extension"]):
            print(
                "WARNING: the free-threaded rurex extension is older than the "
                "Rust sources; run `make build-free` before trusting this run."
            )
        for test in TESTS:
            if test.get("interpreter") != "freethreaded":
                continue
            if only and test["name"] != only:
                continue
            print(test["title"])
            child["tests"].append(run_test(test, quick))
            print()
        with open(out_path, "w") as f:
            json.dump(child, f, indent=2)
        print(f"wrote {out_path}")
        return

    results = {"environment": environment(), "tests": []}
    results["environment"]["cpus"] = os.cpu_count()
    if stale_against_sources(results["environment"]["rurex_extension"]):
        print(
            "WARNING: the rurex extension is older than the Rust sources; "
            "run `make build-release` before trusting this run."
        )
    print(f"environment: {results['environment']['cpu']}\n")

    # GIL tests run in-process.
    for test in TESTS:
        if test.get("interpreter") == "freethreaded":
            continue
        if only and test["name"] != only:
            continue
        print(test["title"])
        results["tests"].append(run_test(test, quick))
        print()

    # Free-threaded tests run in a free-threaded subprocess.
    free_tests = [
        t for t in TESTS if t.get("interpreter") == "freethreaded"
        and (only is None or t["name"] == only)
    ]
    if free_tests:
        fp = free_python()
        if fp is None:
            print(
                "skipping free-threaded tests: no free-threaded "
                "interpreter found. Prepare one with:\n"
                "  uv venv --python 3.14t .venv-t\n"
                "  VIRTUAL_ENV=.venv-t uv pip install maturin pytest\n"
                "  .venv-t/bin/maturin develop --release\n"
                "or point RUREX_FREE_PYTHON at a t-interpreter with "
                "rurex installed."
            )
        else:
            print(f"free-threaded interpreter: {fp}")
            with tempfile.NamedTemporaryFile(suffix=".json", delete=False) as tf:
                child_path = tf.name
            cmd = [fp, str(HERE / "run.py"), "--free-child", child_path]
            if quick:
                cmd.append("--quick")
            if only:
                cmd += ["--test", only]
            subprocess.run(cmd, check=True)
            child = json.loads(pathlib.Path(child_path).read_text())
            pathlib.Path(child_path).unlink()
            results["tests"].extend(child["tests"])
            results["environment"]["free_python"] = child["environment"][
                "free_python"
            ]
            results["environment"]["rurex_extension_free"] = child["environment"][
                "rurex_extension"
            ]

    out = HERE / "results.json"
    with open(out, "w") as f:
        json.dump(results, f, indent=2)
    print(f"wrote {out}")


def _main_with_lock():
    if os.environ.get(corelock.HELD_ENV):
        main()
        return
    with corelock.CoreLock(command=sys.argv):
        os.environ[corelock.HELD_ENV] = "1"
        main()


if __name__ == "__main__":
    _main_with_lock()
