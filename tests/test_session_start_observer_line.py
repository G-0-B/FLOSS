"""session_start_inject.py names task-observer at session start (audit P7, operator-approved 2026-12-04).

Until now activation rested on CLAUDE.md / AGENTS.md text alone (observation 16, Codex observation 0001).
"""
from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pytest

HOOK = Path(__file__).resolve().parents[1] / "hooks" / "session_start_inject.py"


def load(monkeypatch, tmp_path):
    spec = importlib.util.spec_from_file_location("ssi_observer_subject", HOOK)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    contract = tmp_path / "STARTUP_CONTRACT.md"
    contract.write_text("# contract\n", encoding="utf-8")
    monkeypatch.setattr(mod, "CONTRACT", contract)
    monkeypatch.setattr(mod, "recall_recent_memories", lambda: [])
    monkeypatch.setattr(mod, "export_agent_id_to_env_file", lambda agent: True)
    monkeypatch.setattr(mod, "_read_stdin_payload", lambda: {"session_id": "abc"})
    return mod


def context(mod, capsys, surface):
    assert mod.main(["--surface", surface]) == 0
    out = json.loads(capsys.readouterr().out)
    if surface == "antigravity":
        return out["injectSteps"][0]["systemMessage"]["systemMessage"]
    return out["hookSpecificOutput"]["additionalContext"]


@pytest.mark.parametrize("surface", ["claude-code", "claude"])
def test_claude_session_start_names_task_observer_and_its_workspace(monkeypatch, tmp_path, capsys, surface):
    mod = load(monkeypatch, tmp_path)
    monkeypatch.setattr(mod, "WORKSPACE_ROOT", Path("C:/~shit"))
    text = context(mod, capsys, surface)
    assert "task-observer" in text and "before your first tool call" in text
    assert str(Path.home() / ".claude" / "projects" / "C---shit") in text


def test_codex_gets_its_own_log_never_claudes(monkeypatch, tmp_path, capsys):
    mod = load(monkeypatch, tmp_path)
    text = context(mod, capsys, "codex")
    assert "task-observer" in text
    assert str(Path.home() / ".codex" / "skill-observations") in text
    assert ".claude" not in text.split("task-observer", 1)[1]


@pytest.mark.parametrize("surface", ["antigravity", "grok", "hermes"])
def test_harnesses_without_task_observer_get_no_line(monkeypatch, tmp_path, capsys, surface):
    mod = load(monkeypatch, tmp_path)
    if mod._normalize_harness(surface) is None:
        pytest.skip(f"{surface} is not a known surface here")
    assert "task-observer" not in context(mod, capsys, surface)


# ---- byte budget (incident 2026-12-07, observation 0107) ----
# Claude Code saves a hook's additionalContext over ~10KB to a file and gives the
# model a 2KB preview. Observed: 10,038 bytes reached the model whole; 10,323 bytes
# (356a8ea) was persisted, so the contract, memory, identity and this line were lost.

PREVIEW_BYTES = 2048
REAL_CONTRACT = Path(__file__).resolve().parents[2] / ".agent-surface" / "STARTUP_CONTRACT.md"
LONG_MEMORY = ["m" * 400, "n" * 400, "o" * 400]


def test_budget_stays_below_the_largest_size_seen_to_reach_the_model(monkeypatch, tmp_path):
    mod = load(monkeypatch, tmp_path)
    assert mod.CONTEXT_BUDGET_BYTES < 10038


@pytest.mark.parametrize("surface", ["claude-code", "codex"])
def test_real_contract_with_every_section_fits_the_budget(monkeypatch, tmp_path, capsys, surface):
    if not REAL_CONTRACT.is_file():
        pytest.skip("workspace startup contract not present")
    mod = load(monkeypatch, tmp_path)
    monkeypatch.setattr(mod, "CONTRACT", REAL_CONTRACT)
    monkeypatch.setattr(mod, "recall_recent_memories", lambda: LONG_MEMORY)
    monkeypatch.setattr(mod, "resolve_session_agent_id", lambda payload, harness=None: "claude-code-" + "x" * 36)
    text = context(mod, capsys, surface)
    assert len(text.encode("utf-8")) <= mod.CONTEXT_BUDGET_BYTES
    assert "# FLOSSI0ULLK Startup Contract" in text, "the contract itself is never dropped"


def test_short_sections_land_inside_the_preview(monkeypatch, tmp_path, capsys):
    mod = load(monkeypatch, tmp_path)
    (tmp_path / "STARTUP_CONTRACT.md").write_text("# contract\n" + "c" * 12000, encoding="utf-8")
    monkeypatch.setattr(mod, "resolve_session_agent_id", lambda payload, harness=None: "claude-code-abc")
    data = context(mod, capsys, "claude-code").encode("utf-8")
    for marker in (b"## Coordination identity", b"## Task observer"):
        assert 0 <= data.find(marker) < PREVIEW_BYTES, marker


def test_memory_is_trimmed_first_when_over_budget(monkeypatch, tmp_path, capsys):
    mod = load(monkeypatch, tmp_path)
    without = len(context(mod, capsys, "claude-code").encode("utf-8"))   # the short sections alone
    monkeypatch.setattr(mod, "recall_recent_memories", lambda: LONG_MEMORY)
    room = mod.CONTEXT_BUDGET_BYTES - without - 200
    (tmp_path / "STARTUP_CONTRACT.md").write_text("# contract\n" + "c" * room, encoding="utf-8")
    text = context(mod, capsys, "claude-code")
    assert len(text.encode("utf-8")) <= mod.CONTEXT_BUDGET_BYTES
    assert "c" * room in text and "## Task observer" in text
    assert "m" * 100 not in text or "o" * 100 not in text, "memory lines dropped from the end"


def test_session_start_recalls_durable_memories_and_requires_the_server(monkeypatch, tmp_path):
    """2026-12-08: a down server answered from a local fallback as an empty success,
    and raw prompt observations came back as 'memories'."""
    import sys as _sys
    import types
    spec = importlib.util.spec_from_file_location("ssi_recall_subject", HOOK)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    seen = {}

    def fake_recall_status(query, limit=3, timeout=5.0, **kwargs):
        seen.update(kwargs)
        return True, []

    monkeypatch.setitem(_sys.modules, "agentmemory_client", types.SimpleNamespace(recall_status=fake_recall_status))
    assert mod.recall_recent_memories() == []
    assert seen == {"target_layer": "memory", "require_server": True, "newest_first": True}


def test_a_down_server_names_itself_in_the_warning(monkeypatch, tmp_path):
    mod = load(monkeypatch, tmp_path)
    text = mod.render_memory_section(mod.RECALL_FAILED)
    assert "server" in text and "agentmemory" in text


@pytest.mark.parametrize("surface, switched_on, told", [("claude-code", True, True), ("claude-code", False, False), ("codex", True, False)])
def test_only_claude_is_told_what_a_powershell_refusal_means(monkeypatch, tmp_path, capsys, surface, switched_on, told):
    mod = load(monkeypatch, tmp_path)
    monkeypatch.setenv("FLOSS_AGENT_DIR", str(tmp_path))
    if switched_on:
        (tmp_path / "desktop-folder-bug.enabled").touch()
    assert ("Strict sandbox mode is on" in context(mod, capsys, surface)) is told
