"""agentmemory_client recall: a down server must look down, and session start reads durable memories.

Found 2026-12-08: the agentmemory server (:3111) was not running. The MCP child the
hook spawns then answers from a small local fallback store with "ok, 0 results", so
the session-start outage warning (2026-08-18) never fired, and the raw observations
it did return (prompt JSON fragments) were not memories at all.
"""
from __future__ import annotations

import http.server
import importlib.util
import socket
import threading
from pathlib import Path

import pytest

HOOKS = Path(__file__).resolve().parents[1] / "hooks"


def load():
    spec = importlib.util.spec_from_file_location("agentmemory_client_subject", HOOKS / "agentmemory_client.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture
def health_server():
    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802
            self.send_response(200 if self.path == "/agentmemory/health" else 404)
            self.end_headers()
            self.wfile.write(b'{"status":"healthy"}')

        def log_message(self, *args):
            pass

    server = http.server.HTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{server.server_address[1]}"
    server.shutdown()


def test_server_reachable_is_false_when_nothing_listens():
    mod = load()
    assert mod.server_reachable(f"http://127.0.0.1:{free_port()}", timeout=0.5) is False


def test_server_reachable_is_true_for_a_healthy_server(health_server):
    mod = load()
    assert mod.server_reachable(health_server, timeout=2) is True


def test_required_server_down_is_a_failure_and_spawns_nothing(monkeypatch):
    mod = load()
    monkeypatch.setenv("AGENTMEMORY_URL", f"http://127.0.0.1:{free_port()}")
    monkeypatch.setattr(mod, "_call_tool", lambda *a, **k: pytest.fail("spawned the MCP child anyway"))
    assert mod.recall_status("anything", require_server=True, timeout=1) == (False, [])


def test_target_layer_is_passed_to_the_tool(monkeypatch, health_server):
    mod = load()
    monkeypatch.setenv("AGENTMEMORY_URL", health_server)
    seen = {}

    def call(tool, arguments, timeout):
        seen.update(tool=tool, arguments=arguments)
        return {"result": {"content": [{"type": "text", "text": '{"results": []}'}]}}

    monkeypatch.setattr(mod, "_call_tool", call)
    assert mod.recall_status("q", limit=2, target_layer="memory", require_server=True) == (True, [])
    assert seen == {"tool": "memory_recall", "arguments": {"query": "q", "limit": 2, "targetLayer": "memory"}}


def test_default_call_is_unchanged_for_other_callers(monkeypatch):
    mod = load()
    seen = {}
    monkeypatch.setattr(mod, "_call_tool", lambda tool, arguments, timeout: seen.update(arguments=arguments) or None)
    assert mod.recall_status("q", limit=3) == (False, [])
    assert seen["arguments"] == {"query": "q", "limit": 3}


def test_newest_first_fetches_wider_and_returns_the_most_recent(monkeypatch, health_server):
    """Matches come back ranked by keyword fit, so a 2026-07 test marker beat the
    2026-11 decisions; session start wants the most recent durable ones."""
    mod = load()
    monkeypatch.setenv("AGENTMEMORY_URL", health_server)
    seen = {}
    rows = [{"observation": {"timestamp": ts, "narrative": text}}
            for ts, text in [("2026-07-26T00:00:00Z", "old marker"), ("2026-11-21T00:00:00Z", "newest"),
                             ("2026-10-14T00:00:00Z", "middle"), ("2026-11-15T00:00:00Z", "second")]]

    def call(tool, arguments, timeout):
        seen.update(arguments)
        import json as _json
        return {"result": {"content": [{"type": "text", "text": _json.dumps({"results": rows})}]}}

    monkeypatch.setattr(mod, "_call_tool", call)
    ok, items = mod.recall_status("q", limit=2, target_layer="memory", require_server=True, newest_first=True)
    assert ok and items == ["newest", "second"]
    assert seen["limit"] >= 15
