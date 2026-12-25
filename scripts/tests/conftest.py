"""Keep the materializer write-guard ledger out of the user's home in tests.

`surface_write_guard` records baselines under `~/.floss_agent/` by default.
Every test gets its own empty ledger directory, so a test can never read a
real baseline or write one, and the guard's process-wide options are reset,
so a test that runs a CLI `main()` cannot leak them into the next test.

Baselines are ADOPTED by default here. The tests that predate the guard start
from a hand-made config file with no baseline and check the merge logic, not
the guard; without adoption every such write would be refused as having no
baseline. Guard behaviour itself is tested in tests/test_surface_write_guard.py,
which turns adoption off.
"""

from pathlib import Path
import sys

import pytest

_SCRIPTS = next(
    p / "scripts" for p in Path(__file__).resolve().parents if (p / "scripts" / "surface_write_guard.py").is_file()
)
if str(_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS))

import surface_write_guard  # noqa: E402


@pytest.fixture(autouse=True)
def _isolated_materializer_ledger(tmp_path_factory, monkeypatch):
    monkeypatch.setenv(
        "FLOSS_MATERIALIZER_LEDGER", str(tmp_path_factory.mktemp("materializer-ledger"))
    )
    surface_write_guard.configure(adopt_baseline=True, show_diff=False)
    yield
    surface_write_guard.configure(adopt_baseline=False, show_diff=False)
