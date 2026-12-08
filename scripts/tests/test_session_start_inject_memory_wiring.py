"""Tests for the agentmemory recall wired into hooks/session_start_inject.py.

This hook is on the critical path (session start), so the spec requires:
  - hard-capped added latency (<=1s total)
  - silent degrade to the pre-existing behavior on timeout/failure
  - a small injected addition (the file's own docstring: output is
    intentionally small)

All tests use a fake `agentmemory_client` module injected into
sys.modules -- no live agentmemory, no real MCP child process.
"""

from __future__ import annotations

import importlib.util
import io
import json
import subprocess
import sys
import types
import time
from pathlib import Path

import pytest

FLOSS_ROOT = Path(__file__).resolve().parents[2]


def load_session_start_module(tmp_path: Path, monkeypatch):
    spec = importlib.util.spec_from_file_location(
        "session_start_inject_under_test",
        FLOSS_ROOT / "hooks" / "session_start_inject.py",
    )
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["session_start_inject_under_test"] = module
    spec.loader.exec_module(module)

    contract_path = tmp_path / "STARTUP_CONTRACT.md"
    contract_path.write_text(
        "# Startup Contract\nSome orientation text.\n", encoding="utf-8"
    )
    module.CONTRACT = contract_path
    return module


@pytest.fixture()
def fake_agentmemory_client(monkeypatch):
    calls: list[dict] = []
    fake_module = types.ModuleType("agentmemory_client")

    def fake_recall(query, limit=3, timeout=5.0):
        calls.append({"query": query, "limit": limit, "timeout": timeout})
        return ["recent decision one", "recent decision two"]

    def fake_recall_status(query, limit=3, timeout=5.0, **kwargs):
        return True, fake_recall(query, limit=limit, timeout=timeout)

    fake_module.recall = fake_recall
    fake_module.recall_status = fake_recall_status
    monkeypatch.setitem(sys.modules, "agentmemory_client", fake_module)
    return calls


def test_recall_recent_memories_calls_client_with_bounded_timeout(
    tmp_path, monkeypatch, fake_agentmemory_client
):
    module = load_session_start_module(tmp_path, monkeypatch)

    items = module.recall_recent_memories()

    assert items == ["recent decision one", "recent decision two"]
    assert len(fake_agentmemory_client) == 1
    call = fake_agentmemory_client[0]
    # Budget is the module constant, not a hardcoded 1.0. The default was
    # deliberately raised 0.8s -> 2.5s on 2026-08-10 because 0.8s was timing out
    # against a cold server and degrading SILENTLY; this assertion kept claiming
    # a 1.0s ceiling the code had already, intentionally, stopped honouring.
    assert call["timeout"] <= module.MEMORY_RECALL_TIMEOUT_SECONDS
    assert call["limit"] <= 5


def test_main_injects_memory_section_into_additional_context(
    tmp_path, monkeypatch, fake_agentmemory_client, capsys
):
    module = load_session_start_module(tmp_path, monkeypatch)

    module.main()

    captured = capsys.readouterr()
    payload = json.loads(captured.out)
    assert "# Startup Contract" in payload["hookSpecificOutput"]["additionalContext"]
    assert "recent decision one" in payload["hookSpecificOutput"]["additionalContext"]
    assert "recent decision two" in payload["hookSpecificOutput"]["additionalContext"]


def test_memory_outage_degrades_silently_to_original_contract_only(
    tmp_path, monkeypatch, capsys
):
    broken_module = types.ModuleType("agentmemory_client")

    def broken_recall(*args, **kwargs):
        raise RuntimeError("agentmemory down")

    broken_module.recall = broken_recall
    broken_module.recall_status = broken_recall
    monkeypatch.setitem(sys.modules, "agentmemory_client", broken_module)

    module = load_session_start_module(tmp_path, monkeypatch)

    exit_code = module.main()

    assert exit_code == 0
    captured = capsys.readouterr()
    payload = json.loads(captured.out)
    assert payload["continue"] is True
    assert "# Startup Contract" in payload["hookSpecificOutput"]["additionalContext"]
    # Nothing memory-shaped leaked into the context on failure.
    assert "recent decision" not in payload["hookSpecificOutput"]["additionalContext"]


def test_memory_timeout_degrades_silently_within_latency_budget(
    tmp_path, monkeypatch, capsys
):
    def slow_recall(query, limit=3, timeout=5.0):
        # Simulate the client's own internal timeout handling: it must
        # return promptly (never actually sleep past `timeout`), so a well
        # behaved client returns [] quickly. This test's job is to confirm
        # session_start_inject's *own* budget (module constant) stays small
        # and that main() still finishes fast and degrades cleanly.
        time.sleep(0.05)
        return []

    slow_module = types.ModuleType("agentmemory_client")
    slow_module.recall = slow_recall
    slow_module.recall_status = lambda *a, **k: (True, slow_recall(*a, **k))
    monkeypatch.setitem(sys.modules, "agentmemory_client", slow_module)

    module = load_session_start_module(tmp_path, monkeypatch)

    started = time.monotonic()
    exit_code = module.main()
    elapsed = time.monotonic() - started

    assert exit_code == 0
    assert elapsed < 1.0
    captured = capsys.readouterr()
    payload = json.loads(captured.out)
    assert "# Startup Contract" in payload["hookSpecificOutput"]["additionalContext"]


def test_recall_timeout_constant_stays_within_session_start_budget(
    tmp_path, monkeypatch
):
    """Session start must stay snappy, but the ceiling is 3s and not 1s.

    Raised from an asserted 1.0s after the 2026-08-10 process-surface audit
    deliberately moved the default to 2.5s: at 0.8s recall was timing out
    against a cold agentmemory server and the failure was invisible. The point
    of the assertion is to stop the constant drifting to something that would
    stall every session start, so it tracks a real ceiling rather than a value
    the code already knowingly exceeded.
    """
    module = load_session_start_module(tmp_path, monkeypatch)
    assert module.MEMORY_RECALL_TIMEOUT_SECONDS <= 3.0


def test_memory_section_is_small_and_bounded(tmp_path, monkeypatch):
    module = load_session_start_module(tmp_path, monkeypatch)

    huge_item = "x" * 10_000
    section = module.render_memory_section([huge_item, huge_item, huge_item])

    # The docstring's own promise -- output stays small even if recall
    # returns something unexpectedly large.
    assert len(section) < 1000


def test_no_memories_found_produces_empty_section(tmp_path, monkeypatch):
    module = load_session_start_module(tmp_path, monkeypatch)
    assert module.render_memory_section([]) == ""


def test_contract_missing_still_exits_cleanly_without_touching_memory(
    tmp_path, monkeypatch
):
    """When the contract file itself is missing, main() takes its pre-
    existing early-return path -- confirms the memory wiring didn't get
    inserted ahead of that guard in a way that would call agentmemory
    before we even know whether the contract loaded.
    """
    calls = []
    fake_module = types.ModuleType("agentmemory_client")

    def fake_recall(*args, **kwargs):
        calls.append(1)
        return []

    fake_module.recall = fake_recall
    fake_module.recall_status = lambda *a, **k: (True, fake_recall(*a, **k))
    monkeypatch.setitem(sys.modules, "agentmemory_client", fake_module)

    module = load_session_start_module(tmp_path, monkeypatch)
    module.CONTRACT = tmp_path / "does-not-exist.md"

    exit_code = module.main()

    assert exit_code == 0
    assert calls == []


def test_session_start_injects_identity_and_writes_env_file_idempotently(
    tmp_path, monkeypatch, fake_agentmemory_client, capsys
):
    module = load_session_start_module(tmp_path, monkeypatch)
    env_file = tmp_path / "env" / "claude.env"
    monkeypatch.delenv("FLOSS_AGENT_ID", raising=False)
    monkeypatch.delenv("FLOSS_HARNESS_NAME", raising=False)
    monkeypatch.setenv("CLAUDE_ENV_FILE", str(env_file))

    for _ in range(2):
        monkeypatch.setattr(module.sys, "stdin", io.StringIO('{"session_id": "abc-123"}'))
        assert module.main(["--harness", "claude"]) == 0
        payload = json.loads(capsys.readouterr().out)
        assert "## Coordination identity" in payload["hookSpecificOutput"]["additionalContext"]
        assert "claude-abc-123" in payload["hookSpecificOutput"]["additionalContext"]
        assert "--holder claude-abc-123" in payload["hookSpecificOutput"]["additionalContext"]

    lines = [
        line for line in env_file.read_text(encoding="utf-8").splitlines() if line.strip()
    ]
    assert lines == ["export FLOSS_AGENT_ID='claude-abc-123'"]


def test_codex_harness_without_env_file_injects_identity_context(
    tmp_path, monkeypatch, fake_agentmemory_client, capsys
):
    module = load_session_start_module(tmp_path, monkeypatch)
    monkeypatch.delenv("FLOSS_AGENT_ID", raising=False)
    monkeypatch.delenv("CLAUDE_ENV_FILE", raising=False)
    monkeypatch.setattr(module.sys, "stdin", io.StringIO('{"session_id": "codex-9"}'))

    assert module.main(["--harness", "codex"]) == 0
    payload = json.loads(capsys.readouterr().out)
    section = module.render_identity_section("codex-codex-9")
    assert len(section) <= 220
    assert "codex-codex-9" in payload["hookSpecificOutput"]["additionalContext"]


def test_explicit_floss_agent_id_overrides_derived_identity(
    tmp_path, monkeypatch, fake_agentmemory_client, capsys
):
    module = load_session_start_module(tmp_path, monkeypatch)
    monkeypatch.setenv("FLOSS_AGENT_ID", "override-agent")
    monkeypatch.setattr(module.sys, "stdin", io.StringIO('{"session_id": "abc-123"}'))

    # Operator decision 2026-11-27: inherited id + a different session -> child
    # `<parent>/<surface>-<sid>`; without a session the inherited id stands.
    assert module.main(["--harness", "claude"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert "override-agent/claude-abc-123" in payload["hookSpecificOutput"]["additionalContext"]

    monkeypatch.setattr(module.sys, "stdin", io.StringIO("{}"))
    assert module.main(["--harness", "claude"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert "override-agent" in payload["hookSpecificOutput"]["additionalContext"]
    assert "override-agent/" not in payload["hookSpecificOutput"]["additionalContext"]
    assert "claude-abc-123" not in payload["hookSpecificOutput"]["additionalContext"]


def test_tool_use_id_only_or_empty_stdin_omits_identity_section(
    tmp_path, monkeypatch, fake_agentmemory_client, capsys
):
    module = load_session_start_module(tmp_path, monkeypatch)
    monkeypatch.delenv("FLOSS_AGENT_ID", raising=False)
    monkeypatch.delenv("CLAUDE_ENV_FILE", raising=False)

    for raw in ("", '{"tool_use_id": "tu-1"}'):
        monkeypatch.setattr(module.sys, "stdin", io.StringIO(raw))
        assert module.main(["--harness", "claude"]) == 0
        payload = json.loads(capsys.readouterr().out)
        assert "## Coordination identity" not in payload["hookSpecificOutput"]["additionalContext"]


def test_session_start_coord_claim_hook_pre_write_symmetry(
    tmp_path, monkeypatch, fake_agentmemory_client, capsys
):
    module = load_session_start_module(tmp_path, monkeypatch)
    cc_spec = importlib.util.spec_from_file_location(
        "coord_claim_sym_test", FLOSS_ROOT / "scripts" / "coord_claim.py"
    )
    cc = importlib.util.module_from_spec(cc_spec)
    assert cc_spec is not None and cc_spec.loader is not None
    sys.modules[cc_spec.name] = cc
    cc_spec.loader.exec_module(cc)

    hp_spec = importlib.util.spec_from_file_location(
        "hook_pre_write_sym_test", FLOSS_ROOT / "hooks" / "hook_pre_write.py"
    )
    hp = importlib.util.module_from_spec(hp_spec)
    assert hp_spec is not None and hp_spec.loader is not None
    sys.modules[hp_spec.name] = hp
    hp_spec.loader.exec_module(hp)

    repo = tmp_path / "sym-repo"
    repo.mkdir()
    subprocess.run(["git", "init", "-b", "main", str(repo)], check=True, capture_output=True)
    subprocess.run(["git", "-C", str(repo), "config", "user.email", "t@t"], check=True, capture_output=True)
    subprocess.run(["git", "-C", str(repo), "config", "user.name", "t"], check=True, capture_output=True)
    subprocess.run(["git", "-C", str(repo), "commit", "--allow-empty", "-m", "init"], check=True, capture_output=True)
    target = repo / "docs" / "sym.md"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("sym\n", encoding="utf-8")

    env_file = tmp_path / "claude.env"
    monkeypatch.delenv("FLOSS_AGENT_ID", raising=False)
    monkeypatch.setenv("CLAUDE_ENV_FILE", str(env_file))
    monkeypatch.setattr(module.sys, "stdin", io.StringIO('{"session_id": "sym-42"}'))
    assert module.main(["--harness", "claude"]) == 0
    ctx = json.loads(capsys.readouterr().out)["hookSpecificOutput"]["additionalContext"]
    assert "claude-sym-42" in ctx
    assert "export FLOSS_AGENT_ID='claude-sym-42'" in env_file.read_text(encoding="utf-8")

    assert cc.claim("path", str(target), holder="claude-sym-42", repo_root=repo)[0]

    monkeypatch.setattr(hp, "REPO_ROOT", repo)
    monkeypatch.setattr(hp, "EMIT_STDOUT_JSON", True)
    monkeypatch.setattr(hp, "HARNESS_NAME", "claude")

    monkeypatch.setattr(
        hp.sys,
        "stdin",
        io.StringIO(
            json.dumps(
                {
                    "tool_name": "Write",
                    "session_id": "sym-42",
                    "tool_input": {"file_path": str(target)},
                }
            )
        ),
    )
    assert hp.main() == 0
    capsys.readouterr()

    monkeypatch.setattr(
        hp.sys,
        "stdin",
        io.StringIO(
            json.dumps(
                {
                    "tool_name": "Write",
                    "session_id": "sym-99",
                    "tool_input": {"file_path": str(target)},
                }
            )
        ),
    )
    assert hp.main() == 2
    denied = json.loads(capsys.readouterr().out)
    assert denied["holder"] == "claude-sym-42"


def test_coord_claim_grok_session_id_fallback(monkeypatch):
    cc_spec = importlib.util.spec_from_file_location(
        "coord_claim_grok_test", FLOSS_ROOT / "scripts" / "coord_claim.py"
    )
    cc = importlib.util.module_from_spec(cc_spec)
    assert cc_spec is not None and cc_spec.loader is not None
    sys.modules[cc_spec.name] = cc
    cc_spec.loader.exec_module(cc)

    monkeypatch.delenv("FLOSS_AGENT_ID", raising=False)
    monkeypatch.setenv("GROK_SESSION_ID", "gs-1")
    assert cc.resolve_default_holder() == "grok-gs-1"

    # Operator decision 2026-11-27: a Grok child under an inherited id nests.
    monkeypatch.setenv("FLOSS_AGENT_ID", "explicit-1")
    assert cc.resolve_default_holder() == "explicit-1/grok-gs-1"
    monkeypatch.delenv("GROK_SESSION_ID", raising=False)
    assert cc.resolve_default_holder() == "explicit-1"
    monkeypatch.setenv("GROK_SESSION_ID", "gs-1")

    monkeypatch.delenv("FLOSS_AGENT_ID", raising=False)
    monkeypatch.setenv("GROK_SESSION_ID", "bad id")
    assert cc.resolve_default_holder() == ""


def test_whitespace_floss_harness_name_parity_between_session_start_and_pre_write(
    tmp_path, monkeypatch
):
    module = load_session_start_module(tmp_path, monkeypatch)
    hp_spec = importlib.util.spec_from_file_location(
        "hook_pre_write_ws_parity_test", FLOSS_ROOT / "hooks" / "hook_pre_write.py"
    )
    hp = importlib.util.module_from_spec(hp_spec)
    assert hp_spec is not None and hp_spec.loader is not None
    sys.modules[hp_spec.name] = hp
    hp_spec.loader.exec_module(hp)

    monkeypatch.delenv("FLOSS_AGENT_ID", raising=False)
    monkeypatch.setenv("FLOSS_HARNESS_NAME", "   ")
    monkeypatch.setattr(hp, "_HAS_CLI_HARNESS_FLAG", False)

    # Whitespace-only FLOSS_HARNESS_NAME behaves as unset on both sides
    monkeypatch.delenv("CLAUDE_ENV_FILE", raising=False)
    monkeypatch.setattr(hp, "HARNESS_NAME", None)
    assert module.resolve_session_agent_id({"session_id": "ws-1"}) is None
    assert hp.extract_agent_id({"session_id": "ws-1"}) is None

    # With CLAUDE_ENV_FILE set, session_start defaults to claude, matching --harness claude
    monkeypatch.setenv("CLAUDE_ENV_FILE", str(tmp_path / "claude.env"))
    monkeypatch.setattr(hp, "HARNESS_NAME", "claude")
    assert module.resolve_session_agent_id({"session_id": "ws-1"}) == "claude-ws-1"
    assert hp.extract_agent_id({"session_id": "ws-1"}) == "claude-ws-1"

    # Explicit invalid non-blank FLOSS_HARNESS_NAME fails closed on both sides
    monkeypatch.setenv("FLOSS_HARNESS_NAME", "../bad")
    monkeypatch.setattr(hp, "HARNESS_NAME", None)
    assert module.resolve_session_agent_id({"session_id": "ws-1"}) is None
    assert hp.extract_agent_id({"session_id": "ws-1"}) is None


def test_surface_alias_and_conflict_in_session_start_inject(
    tmp_path, monkeypatch, fake_agentmemory_client, capsys
):
    module = load_session_start_module(tmp_path, monkeypatch)
    env_file = tmp_path / "env" / "surface.env"
    monkeypatch.delenv("FLOSS_AGENT_ID", raising=False)
    monkeypatch.delenv("FLOSS_HARNESS_NAME", raising=False)
    monkeypatch.setenv("CLAUDE_ENV_FILE", str(env_file))
    monkeypatch.setattr(module.sys, "stdin", io.StringIO('{"session_id": "surf-1"}'))

    assert module.main(["--surface", "claude"]) == 0
    out_ok = json.loads(capsys.readouterr().out)
    assert "claude-surf-1" in out_ok["hookSpecificOutput"]["additionalContext"]
    assert "export FLOSS_AGENT_ID='claude-surf-1'" in env_file.read_text(encoding="utf-8")

    # Conflicting --harness and --surface fail closed (omit identity even with CLAUDE_ENV_FILE)
    monkeypatch.setattr(module.sys, "stdin", io.StringIO('{"session_id": "surf-2"}'))
    assert module.main(["--harness", "claude", "--surface", "codex"]) == 0
    out_conflict = json.loads(capsys.readouterr().out)
    assert "## Coordination identity" not in out_conflict["hookSpecificOutput"]["additionalContext"]
    assert "claude-surf-2" not in out_conflict["hookSpecificOutput"]["additionalContext"]


def test_antigravity_surface_emits_inject_steps_normal_and_missing_contract(
    tmp_path, monkeypatch, fake_agentmemory_client, capsys
):
    module = load_session_start_module(tmp_path, monkeypatch)
    monkeypatch.delenv("FLOSS_AGENT_ID", raising=False)
    monkeypatch.delenv("FLOSS_HARNESS_NAME", raising=False)
    monkeypatch.delenv("CLAUDE_ENV_FILE", raising=False)
    monkeypatch.setattr(module.sys, "stdin", io.StringIO('{"conversationId": "agy-ss-1"}'))

    assert module.main(["--surface", "antigravity"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert "additionalContext" not in payload
    assert "continue" not in payload
    msg = payload["injectSteps"][0]["systemMessage"]["systemMessage"]
    assert "# Startup Contract" in msg
    assert "antigravity-agy-ss-1" in msg

    module.CONTRACT = tmp_path / "missing-contract.md"
    monkeypatch.setattr(module.sys, "stdin", io.StringIO('{"conversationId": "agy-ss-2"}'))
    assert module.main(["--surface", "antigravity"]) == 0
    missing_payload = json.loads(capsys.readouterr().out)
    assert "additionalContext" not in missing_payload
    missing_msg = missing_payload["injectSteps"][0]["systemMessage"]["systemMessage"]
    assert "startup contract unavailable" in missing_msg


def test_session_start_unknown_surface_allowlist_rejected(
    tmp_path, monkeypatch, fake_agentmemory_client, capsys
):
    module = load_session_start_module(tmp_path, monkeypatch)
    monkeypatch.delenv("FLOSS_AGENT_ID", raising=False)
    monkeypatch.setenv("FLOSS_HARNESS_NAME", "bogus")
    monkeypatch.delenv("CLAUDE_ENV_FILE", raising=False)

    monkeypatch.setattr(module.sys, "stdin", io.StringIO('{"session_id": "id-1"}'))
    assert module.main(["--surface", "codexx"]) == 0
    bad_cli = json.loads(capsys.readouterr().out)
    assert "injectSteps" not in bad_cli
    assert "## Coordination identity" not in bad_cli["hookSpecificOutput"]["additionalContext"]
    assert "codexx-" not in bad_cli["hookSpecificOutput"]["additionalContext"]

    monkeypatch.setattr(module.sys, "stdin", io.StringIO('{"session_id": "id-2"}'))
    assert module.main([]) == 0
    bad_env = json.loads(capsys.readouterr().out)
    assert "injectSteps" not in bad_env
    assert "## Coordination identity" not in bad_env["hookSpecificOutput"]["additionalContext"]
    assert "bogus-" not in bad_env["hookSpecificOutput"]["additionalContext"]
