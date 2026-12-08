"""The PEP 393 layout is detected while `rurex` imports.

Detection builds a class and `str` subclass instances, which allocate
GC-tracked objects, so a collection can start inside it and run a
finalizer. A finalizer that calls rurex then re-enters the detection
that is still running. PyO3 leaves the behaviour of a re-entrant
once-cell initialisation unspecified: it can hang or panic, or do
neither. Without the import-time call this case hangs on 3.15. On 3.11
and 3.14t it passes either way, so it discriminates on 3.15 only.
Detecting at import, before user code can call back into rurex, avoids
the re-entry (ADR-0032). The test runs in a subprocess because the
layout is detected once per process.
"""

import subprocess
import sys

# Garbage with a finalizer exists at every collection (each finalizer
# makes the next one), and a collection runs on every container
# allocation, so one lands inside the detection. The finalizer calls
# rurex on a `str`, which needs the layout. While rurex is importing the
# module is half built and the call raises AttributeError, which is
# expected; any other failure, including a PyO3 panic (a BaseException that
# reaches the unraisable hook), fails the script.
SCRIPT = """
import gc, sys

failures = []
sys.unraisablehook = lambda hook_args: failures.append(hook_args.exc_value)

class Garbage:
    def __del__(self):
        mod = sys.modules.get("rurex")
        try:
            mod.compile("c").search("abc")
        except AttributeError:
            pass
        make()

def make():
    g = Garbage()
    g.cycle = g

make()
gc.set_threshold(1)
import rurex
assert rurex.compile("c").search("abc").span() == (2, 3)
assert not failures, failures
print("ok")
"""


def test_finalizer_calling_rurex_during_first_use_does_not_hang():
    done = subprocess.run(
        [sys.executable, "-c", SCRIPT],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert done.returncode == 0, done.stderr[-2000:]
    assert done.stdout.strip() == "ok"
