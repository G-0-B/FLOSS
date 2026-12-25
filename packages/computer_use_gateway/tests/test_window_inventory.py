"""Observe-only window inventory. Must not raise. Must not inject input."""

from __future__ import annotations

import sys
from pathlib import Path

_THIS_DIR = Path(__file__).parent
_REPO_ROOT = _THIS_DIR.parent.parent.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from packages.computer_use_gateway.window_inventory import snapshot_backend  # noqa: E402


def test_inventory_returns_nodes_list():
    tree = snapshot_backend()
    assert "nodes" in tree
    assert isinstance(tree["nodes"], list)
    assert tree.get("actuator") == "none"
    assert "error" not in tree or tree["nodes"] == []
