"""RED tests for ComputerUseTools JSON router.

Production change that would make these fail: SendInput tool succeeding,
or snapshot running without a lease ticket.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

_THIS_DIR = Path(__file__).parent
_REPO_ROOT = _THIS_DIR.parent.parent.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from packages.computer_use_gateway.gateway import ComputerUseTools  # noqa: E402


def _load(raw: str) -> dict:
    data = json.loads(raw)
    assert isinstance(data, dict)
    return data


def test_acquire_observe_then_snapshot_returns_tree():
    tools = ComputerUseTools(
        snapshot_backend=lambda **_: {"surface": "desktop", "nodes": [{"name": "Taskbar"}]}
    )
    acquired = _load(
        tools.acquire_lease(agent_id="grok", surface="desktop", mode="observe-only")
    )
    assert "lease_id" in acquired
    snapped = _load(tools.snapshot(lease_id=acquired["lease_id"]))
    assert snapped["nodes"][0]["name"] == "Taskbar"
    assert "error" not in snapped


def test_snapshot_without_lease_returns_error():
    tools = ComputerUseTools(snapshot_backend=lambda **_: {"nodes": []})
    snapped = _load(tools.snapshot(lease_id="missing"))
    assert "error" in snapped


def test_sendinput_tool_returns_error_json():
    tools = ComputerUseTools()
    acquired = _load(
        tools.acquire_lease(agent_id="grok", surface="desktop", mode="exclusive")
    )
    result = _load(
        tools.sendinput(lease_id=acquired["lease_id"], keys="hello")
    )
    assert "error" in result
    assert "default-deny" in result["error"].lower() or "denied" in result["error"].lower()


def test_invoke_without_exclusive_lease_errors():
    tools = ComputerUseTools()
    acquired = _load(
        tools.acquire_lease(agent_id="grok", surface="desktop", mode="observe-only")
    )
    result = _load(
        tools.invoke(lease_id=acquired["lease_id"], automation_id="btnSave")
    )
    assert "error" in result


def test_preempt_human_blocks_invoke():
    tools = ComputerUseTools()
    acquired = _load(
        tools.acquire_lease(agent_id="grok", surface="hwnd:notepad", mode="exclusive")
    )
    tools.preempt_human()
    result = _load(
        tools.invoke(lease_id=acquired["lease_id"], automation_id="btnSave")
    )
    assert "error" in result
