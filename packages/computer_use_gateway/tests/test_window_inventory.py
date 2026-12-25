"""Observe-only window inventory. Must not raise. Must not inject input."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

_THIS_DIR = Path(__file__).parent
_REPO_ROOT = _THIS_DIR.parent.parent.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from packages.computer_use_gateway import window_inventory  # noqa: E402
from packages.computer_use_gateway.window_inventory import snapshot_backend  # noqa: E402


def test_inventory_returns_nodes_list():
    tree = snapshot_backend()
    assert "nodes" in tree
    assert isinstance(tree["nodes"], list)
    assert tree.get("actuator") == "none"
    assert "error" not in tree or tree["nodes"] == []


class FakeUser32:
    """Offers `windows` titled windows, then reports `result`, as EnumWindows would."""

    def __init__(self, windows, result):
        self.windows, self.result = windows, result

    def IsWindowVisible(self, hwnd):
        return True

    def GetWindowTextW(self, hwnd, buf, size):
        buf.value = f"window {hwnd}"

    def EnumWindows(self, callback, _):
        for hwnd in range(1, self.windows + 1):
            if not callback(hwnd, 0):
                return 0
        return self.result


@pytest.mark.skipif(sys.platform != "win32", reason="needs the Windows callback type")
@pytest.mark.parametrize("windows, result, nodes, failed", [(3, 1, 3, False), (0, 1, 0, False), (3, 0, 0, True), (200, 1, 80, False)])
def test_a_failed_listing_is_an_error_and_not_a_short_list(monkeypatch, windows, result, nodes, failed):
    monkeypatch.setattr(window_inventory.ctypes, "WinDLL", lambda *a, **k: FakeUser32(windows, result))
    tree = snapshot_backend()
    assert len(tree["nodes"]) == nodes and ("error" in tree) is failed and tree["actuator"] == "none"
