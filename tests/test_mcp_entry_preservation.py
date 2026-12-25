"""Antigravity and OpenCode keep hand-added fields on shared MCP servers.

Before 2026-11-28 both rebuilt each shared server's entry from scratch, so a
key added by hand or by the harness (`disabled`, `disabledTools`, `timeout`,
`enabled`) vanished on the next write. Codex and Hermes already kept them.

Run from repo root:  python -m pytest FLOSS/tests/test_mcp_entry_preservation.py -v
"""

from __future__ import annotations

import inspect
import sys
from pathlib import Path

import pytest

SCRIPTS_DIR = Path(__file__).resolve().parents[1] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import materialize_shared_agent_surface as mas  # noqa: E402

HTTP = {"ad4m": {"type": "http", "url": "http://127.0.0.1:7335/mcp"}}
STDIO = {"mem": {"command": "node", "args": ["server.js"]}}


def test_antigravity_keeps_unmanaged_keys_and_other_servers():
    existing = {
        "mcpServers": {
            "ad4m": {"serverUrl": "http://old", "disabled": True, "disabledTools": ["x"]},
            "local-only": {"command": "mine"},
        },
        "other": 1,
    }
    out = mas.build_antigravity_payload(existing, HTTP)
    assert out["mcpServers"]["ad4m"] == {
        "serverUrl": "http://127.0.0.1:7335/mcp",
        "disabled": True,
        "disabledTools": ["x"],
    }
    assert out["mcpServers"]["local-only"] == {"command": "mine"}
    assert out["other"] == 1


def test_antigravity_drops_stale_transport_keys_on_a_transport_switch():
    existing = {"mcpServers": {"ad4m": {"command": "old", "args": [], "env": {"K": "v"}, "disabled": True}}}
    out = mas.build_antigravity_payload(existing, HTTP)
    assert out["mcpServers"]["ad4m"] == {"serverUrl": "http://127.0.0.1:7335/mcp", "disabled": True}


def test_antigravity_keeps_a_local_env_on_stdio_when_shared_sets_none():
    existing = {"mcpServers": {"mem": {"command": "old", "args": [], "env": {"K": "v"}}}}
    out = mas.build_antigravity_payload(existing, STDIO)
    assert out["mcpServers"]["mem"] == {"command": "node", "args": ["server.js"], "env": {"K": "v"}}


def test_opencode_v1_keeps_unmanaged_keys():
    existing = {"mcp": {"ad4m": {"type": "remote", "url": "http://old", "enabled": False, "timeout": 9}}}
    out = mas.build_opencode_payload(existing, HTTP)
    assert out["mcp"]["ad4m"] == {
        "type": "remote",
        "url": "http://127.0.0.1:7335/mcp",
        "enabled": False,
        "timeout": 9,
    }


@pytest.mark.skipif(
    "payload_shape" not in inspect.signature(mas.build_opencode_payload).parameters,
    reason="OpenCode V2 payload shape is not in this checkout",
)
def test_opencode_v2_keeps_unmanaged_keys():
    existing = {"mcp": {"servers": {"ad4m": {"type": "remote", "url": "http://old", "enabled": False}}}}
    out = mas.build_opencode_payload(existing, HTTP, payload_shape="v2")
    assert out["mcp"]["servers"]["ad4m"] == {
        "type": "remote",
        "url": "http://127.0.0.1:7335/mcp",
        "enabled": False,
    }


@pytest.mark.skipif(
    "payload_shape" not in inspect.signature(mas.build_opencode_payload).parameters,
    reason="OpenCode V2 payload shape is not in this checkout",
)
def test_opencode_v2_keeps_non_server_mcp_keys_and_folds_only_servers():
    """Review 2026-11-28: the V2 rebuild kept only `servers` and a dict
    `timeout`, dropping every other `mcp` key, and folded any dict as if it
    were a server."""
    existing = {
        "mcp": {
            "servers": {"kept": {"type": "remote", "url": "http://kept"}},
            "legacy": {"type": "local", "command": ["run"]},
            "timeout": 30,
            "tuning": {"retries": 2},
        }
    }
    out = mas.build_opencode_payload(existing, HTTP, payload_shape="v2")["mcp"]
    assert out["timeout"] == 30
    assert out["tuning"] == {"retries": 2}
    assert "tuning" not in out["servers"], "a non-server object was folded in as a server"
    assert out["servers"]["legacy"] == {"type": "local", "command": ["run"]}
    assert out["servers"]["kept"] == {"type": "remote", "url": "http://kept"}
    assert out["servers"]["ad4m"]["url"] == "http://127.0.0.1:7335/mcp"


def test_roster_counts_leftover_flat_servers_beside_mcp_servers(tmp_path):
    import json
    import materialize_shared_ai_roster as roster

    (tmp_path / "opencode.jsonc").write_text(
        json.dumps(
            {
                "mcp": {
                    "servers": {"a": {"type": "remote", "url": "http://a"}},
                    "b": {"type": "local", "command": ["b"]},
                    "timeout": {"startup": 5},
                }
            }
        ),
        encoding="utf-8",
    )
    servers = roster.collect_mcp_sources(
        tmp_path, [{"id": "oc", "kind": "opencode", "path": "opencode.jsonc"}]
    )
    assert {s["name"] for s in servers} == {"a", "b"}
