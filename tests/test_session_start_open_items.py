"""session_start_inject.py shows a session what others changed in its open items (operator-approved 2026-12-22).

Design: docs/superpowers/specs/2026-12-19-open-items-shared-updates-design.md, section 4.
"""
from __future__ import annotations

import importlib.util
import json
import sys
import time
from pathlib import Path

import pytest

HOOK = Path(__file__).resolve().parents[1] / "hooks" / "session_start_inject.py"
AGENT = "claude-code-831af6f4-e172-411e-a632-a872f1256880"


@pytest.fixture
def mod(monkeypatch, tmp_path):
    spec = importlib.util.spec_from_file_location("ssi_open_items_subject", HOOK)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    (tmp_path / "STARTUP_CONTRACT.md").write_text("# contract\n" + "x" * 7600 + "\nlast line\n", encoding="utf-8")
    monkeypatch.setattr(m, "WORKSPACE_ROOT", tmp_path)
    monkeypatch.setattr(m, "CONTRACT", tmp_path / "STARTUP_CONTRACT.md")
    monkeypatch.setattr(m, "recall_recent_memories", lambda: ["m" * 160] * 3)
    monkeypatch.setattr(m, "export_agent_id_to_env_file", lambda agent: True)
    monkeypatch.setattr(m, "resolve_session_agent_id", lambda payload, harness=None: AGENT)
    monkeypatch.setattr(m, "_read_stdin_payload", lambda: {})
    return m


def stub(tmp_path, body):
    d = tmp_path / "tools" / "open-items-board"
    d.mkdir(parents=True)
    (d / "items.py").write_text("import sys\nsys.stdout.reconfigure(encoding='utf-8')\n" + body, encoding="utf-8")


def context(mod, capsys, surface="claude-code"):
    assert mod.main(["--surface", surface]) == 0
    out = json.loads(capsys.readouterr().out)
    if surface == "antigravity":
        return out["injectSteps"][0]["systemMessage"]["systemMessage"]
    return out["hookSpecificOutput"]["additionalContext"]


@pytest.mark.parametrize("surface", ["claude-code", "codex", "antigravity"])
def test_notice_comes_before_the_contract(mod, tmp_path, capsys, surface):
    stub(tmp_path, "print('## Open items\\n- é changed', sys.argv[1:])")
    text = context(mod, capsys, surface)
    assert f"é changed ['mine', '--brief', '--as', '{AGENT}']" in text
    assert text.index("## Open items") < text.index("# contract")


def test_largest_notice_keeps_the_contract_whole_and_the_limit(mod, tmp_path, capsys):
    stub(tmp_path, "print('é' * 299)")
    text = context(mod, capsys)
    assert "é" * 299 in text and text.count("last line") == 1
    assert len(text.encode("utf-8")) <= mod.CONTEXT_BUDGET_BYTES


@pytest.mark.parametrize("body", [
    "print('é' * 301)",
    "print('half'); sys.exit(1)",
    "raise RuntimeError('broken')",
    "sys.stdout.buffer.write(b'\\xff\\xfe')",
    "print('   ')",
])
def test_bad_output_adds_nothing(mod, tmp_path, capsys, body):
    stub(tmp_path, body)
    assert mod.render_open_items_section(AGENT) == ""
    assert "last line" in context(mod, capsys)


def test_missing_script_or_agent_adds_nothing(mod, tmp_path):
    assert mod.render_open_items_section(AGENT) == ""
    stub(tmp_path, "print('x')")
    assert mod.render_open_items_section(None) == ""


def test_hanging_script_is_cut_off(mod, tmp_path, monkeypatch):
    stub(tmp_path, "import time; time.sleep(30)")
    monkeypatch.setattr(mod, "OPEN_ITEMS_TIMEOUT_SECONDS", 0.5)
    t = time.monotonic()
    assert mod.render_open_items_section(AGENT) == ""
    assert time.monotonic() - t < 5
