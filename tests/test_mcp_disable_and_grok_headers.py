"""Grok header table name, and manifest-level disabled MCP servers.

2026-11-28: Grok reads `headers`, Codex reads `http_headers`; apply_codex_mcp
wrote `http_headers` for both. And the operator switched consensus and
reasoning-ensemble off in every harness (`disabled_mcp_servers`).
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

SCRIPTS_DIR = Path(__file__).resolve().parents[1] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import materialize_shared_agent_surface as mas  # noqa: E402

tomlkit = pytest.importorskip("tomlkit")

AUTHED = {"authed": {"type": "http", "url": "https://x.invalid/mcp", "headers": {"Authorization": "Bearer t"}}}


def test_grok_gets_headers_and_codex_keeps_http_headers():
    grok = mas.apply_codex_mcp(tomlkit.parse(""), AUTHED, {}, {}, headers_key="headers")
    codex = mas.apply_codex_mcp(tomlkit.parse(""), AUTHED, {}, {})
    assert dict(grok["mcp_servers"]["authed"]["headers"]) == {"Authorization": "Bearer t"}
    assert "http_headers" not in grok["mcp_servers"]["authed"]
    assert dict(codex["mcp_servers"]["authed"]["http_headers"]) == {"Authorization": "Bearer t"}
    assert "headers" not in codex["mcp_servers"]["authed"]


def test_grok_drops_a_stale_http_headers_table_from_an_earlier_run():
    doc = tomlkit.parse(
        '[mcp_servers.authed]\nurl = "https://x.invalid/mcp"\n\n'
        '[mcp_servers.authed.http_headers]\nAuthorization = "Bearer old"\n'
    )
    out = mas.apply_codex_mcp(doc, AUTHED, {}, {}, headers_key="headers")
    entry = out["mcp_servers"]["authed"]
    assert "http_headers" not in entry
    assert dict(entry["headers"]) == {"Authorization": "Bearer t"}


def test_resolve_disabled_servers_validates_the_list():
    assert mas.resolve_disabled_servers({}) == frozenset()
    assert mas.resolve_disabled_servers({"disabled_mcp_servers": ["a"]}) == {"a"}
    with pytest.raises(mas.SharedSurfaceError):
        mas.resolve_disabled_servers({"disabled_mcp_servers": "a"})


def _workspace(tmp_path, monkeypatch, targets):
    for attr in ("DEFAULT_AI_ROSTER_MANIFEST_PATH", "DEFAULT_MEMORY_MANIFEST_PATH",
                 "DEFAULT_CONTEXT_MANIFEST_PATH", "DEFAULT_HOOK_MANIFEST_PATH",
                 "DEFAULT_SKILL_MANIFEST_PATH"):
        monkeypatch.setattr(mas, attr, tmp_path / "absent.json")
    (tmp_path / ".mcp.json").write_text(json.dumps({"mcpServers": {
        "broken": {"type": "http", "url": "http://127.0.0.1:1/mcp"},
        "fine": {"command": "ok", "args": []},
    }}), encoding="utf-8")
    manifest = tmp_path / "shared-agent-surface.json"
    manifest.write_text(json.dumps({
        "manifest_version": "0.2.0", "workspace_id": "t", "workspace_name": "T",
        "mcp_source": ".mcp.json", "disabled_mcp_servers": ["broken"], "targets": targets,
    }), encoding="utf-8")
    return manifest


def test_every_projection_switches_a_disabled_server_off(tmp_path, monkeypatch):
    targets = {
        "codex": {"scope": "repo", "config_path": "codex/config.toml", "name_map": {}, "overrides": {}},
        "grok": {"scope": "repo", "config_path": "grok/config.toml", "name_map": {},
                 "overrides": {"broken": {"enabled": True}}},
        "opencode_desktop": {"scope": "repo", "settings_path": "opencode.jsonc", "payload_shape": "v2"},
    }
    manifest = _workspace(tmp_path, monkeypatch, targets)
    (tmp_path / "opencode.jsonc").write_text("{}", encoding="utf-8")
    mas.materialize(tmp_path, manifest, check=False, dry_run=False, sections=["mcp"])

    codex = tomlkit.parse((tmp_path / "codex/config.toml").read_text(encoding="utf-8"))
    grok = tomlkit.parse((tmp_path / "grok/config.toml").read_text(encoding="utf-8"))
    oc = json.loads((tmp_path / "opencode.jsonc").read_text(encoding="utf-8"))
    assert codex["mcp_servers"]["broken"]["enabled"] is False
    assert grok["mcp_servers"]["broken"]["enabled"] is False, "an override switched it back on"
    assert oc["mcp"]["servers"]["broken"]["enabled"] is False
    assert "enabled" not in codex["mcp_servers"]["fine"]
    assert "enabled" not in oc["mcp"]["servers"]["fine"]


def test_antigravity_uses_disabled_true(tmp_path, monkeypatch):
    target = {"antigravity": {"scope": "repo", "config_path": "ag/mcp_config.json"}}
    manifest = _workspace(tmp_path, monkeypatch, target)
    mas.materialize(tmp_path, manifest, check=False, dry_run=False, sections=["mcp"])
    ag = json.loads((tmp_path / "ag/mcp_config.json").read_text(encoding="utf-8"))
    assert ag["mcpServers"]["broken"]["disabled"] is True
    assert "disabled" not in ag["mcpServers"]["fine"]
