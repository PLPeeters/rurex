"""Release builds never enable the test-only `counters` feature (ADR-0028).

The feature adds a thread-local update to the per-call path and a private
`rurex._counters()`; only the test builds (`make build-test`, the CI python
job) turn it on.
"""

import pathlib
import sys

if sys.version_info >= (3, 11):
    import tomllib
else:
    import tomli as tomllib

ROOT = pathlib.Path(__file__).resolve().parent.parent


def test_maturin_does_not_enable_counters_by_default():
    config = tomllib.loads((ROOT / "pyproject.toml").read_text())
    assert "counters" not in config.get("tool", {}).get("maturin", {}).get("features", [])


def test_cargo_default_features_exclude_counters():
    features = tomllib.loads((ROOT / "Cargo.toml").read_text())["features"]
    assert "counters" in features  # the feature exists, and is opt-in
    assert "counters" not in features.get("default", [])


def test_release_workflow_never_mentions_counters():
    # Every wheel and sdist build in release.yml passes its features
    # explicitly (`--features abi3`), so the word appearing at all means a
    # release build could enable the counters.
    assert "counters" not in (ROOT / ".github/workflows/release.yml").read_text()
