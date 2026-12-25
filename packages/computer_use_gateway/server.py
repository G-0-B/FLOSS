"""FastMCP server for the computer-use gateway.

Router, not controller. SendInput stays default-deny. Snapshot is observe-only
behind a lease ticket. Binds 127.0.0.1:7333.

Usage:
    python -m packages.computer_use_gateway.server
"""

from __future__ import annotations

import os
from pathlib import Path

from packages.computer_use_gateway.gateway import ComputerUseTools

_THIS_DIR = Path(__file__).resolve().parent
_REPO_ROOT = _THIS_DIR.parent.parent
_WORKSPACE_ROOT = _REPO_ROOT.parent


def _audit_sink_path(filename: str) -> str:
    override = os.environ.get("FLOSS_AUDIT_DIR")
    base = (
        Path(override).expanduser()
        if override
        else _WORKSPACE_ROOT / ".agent-surface" / "heartbeat"
    )
    return str(base / filename)

_tools = ComputerUseTools()
_SERVER_INSTRUCTIONS = (
    "FLOSSI0ULLK computer-use gateway. Router, not controller. "
    "Acquire a lease before any desktop observation. "
    "SendInput and screenshot are default-deny. "
    "uia.invoke is leased but unwired until operator probe. "
    "Human-priority: call preempt_human when real input is detected."
)


def acquire_lease(agent_id: str, surface: str = "desktop", mode: str = "observe-only") -> str:
    """Acquire a surface lease. mode: observe-only | exclusive."""
    return _tools.acquire_lease(agent_id=agent_id, surface=surface, mode=mode)


def release_lease(lease_id: str, agent_id: str) -> str:
    """Release a lease you hold."""
    return _tools.release_lease(lease_id=lease_id, agent_id=agent_id)


def snapshot(lease_id: str) -> str:
    """Observe-only visible window inventory. No input injection."""
    return _tools.snapshot(lease_id=lease_id)


def invoke(lease_id: str, automation_id: str) -> str:
    """Named UIA invoke. Requires exclusive lease. Actuator not wired yet."""
    return _tools.invoke(lease_id=lease_id, automation_id=automation_id)


def sendinput(lease_id: str, keys: str) -> str:
    """Always default-deny. Exists so callers get an explicit error."""
    return _tools.sendinput(lease_id=lease_id, keys=keys)


def preempt_human() -> str:
    """Freeze exclusive leases after real keyboard/mouse activity."""
    return _tools.preempt_human()


_AUDIT_SINK = _audit_sink_path("janus-computer-use-audit.jsonl")


def _create_mcp():
    try:
        from mcp.server.fastmcp import FastMCP
    except ImportError:
        return None

    app = FastMCP(
        "FLOSSI0ULLK Computer-Use Gateway",
        instructions=_SERVER_INSTRUCTIONS,
    )
    from packages.mcp_daemon import register_audited_tools

    register_audited_tools(
        app,
        (
            acquire_lease,
            release_lease,
            snapshot,
            invoke,
            sendinput,
            preempt_human,
        ),
        _AUDIT_SINK,
    )
    return app


mcp = _create_mcp()


if __name__ == "__main__":
    if mcp is None:
        raise ImportError("MCP SDK not installed. Run: pip install mcp")
    from packages.mcp_daemon import run_http_daemon

    os.chdir(_REPO_ROOT)
    run_http_daemon(mcp, pid_filename="computer_use.pid", port=7333)
