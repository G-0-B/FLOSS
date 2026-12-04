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
