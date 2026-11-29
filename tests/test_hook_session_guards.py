"""hook_session_guards.py: one-time blockers for agents (2026-11-28)."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

HOOK = Path(__file__).resolve().parents[1] / "hooks" / "hook_session_guards.py"


@pytest.fixture
def env(tmp_path):
    e = {k: v for k, v in os.environ.items() if k not in ("FLOSS_AGENT_ID", "PYTHONPATH")}
    e["FLOSS_AGENT_DIR"] = str(tmp_path / "agent")
    e["FLOSS_WORKSPACE_ROOT"] = str(tmp_path / "ws")
    (tmp_path / "ws" / ".toilet" / "open_items").mkdir(parents=True)
    return e


def run(env, mode, payload, surface="claude-code", script=HOOK):
    args = [sys.executable, "-I", str(script)]
    if script == HOOK:
        args += ["--mode", mode, "--surface", surface]
    p = subprocess.run(args, input=json.dumps(payload), capture_output=True, text=True, env=env, timeout=30)
    return p.returncode, p.stdout, p.stderr


def bash(cmd, sid="s1"):
    return {"session_id": sid, "tool_name": "Bash", "tool_input": {"command": cmd}}


def test_search_is_blocked_once_then_allowed(env):
    code, out, err = run(env, "search-nudge", bash("grep -rn foo FLOSS/scripts"))
    assert code == 2 and "use st" in err
    assert json.loads(out)["hookSpecificOutput"]["permissionDecision"] == "deny"
    code, out, _ = run(env, "search-nudge", bash("grep -rn foo FLOSS/scripts"))
    assert (code, out) == (0, ""), "the identical repeat must pass"


def test_a_different_search_is_blocked_again(env):
    assert run(env, "search-nudge", bash("grep -rn foo ."))[0] == 2
    assert run(env, "search-nudge", bash("find . -name '*.py'"))[0] == 2


@pytest.mark.parametrize(
    "cmd",
    [
        "git log --oneline | grep fix",
        "git status --short",
        "st --mode ai --everything --search foo C:/~shit",
        "echo findings",
        "python -c \"print('grep')\"",
    ],
)
def test_non_searches_pass(env, cmd):
    assert run(env, "search-nudge", bash(cmd))[0] == 0


@pytest.mark.parametrize(
    "cmd",
    ["rg foo", "cd x && grep -r foo .", "Get-ChildItem -Recurse -Filter *.py", "Select-String -Path *.md -Pattern x", "findstr /s foo *"],
)
def test_search_shapes_are_caught(env, cmd):
    assert run(env, "search-nudge", bash(cmd))[0] == 2


def test_grep_tool_and_grok_camelcase(env):
    payload = {"sessionId": "g1", "toolName": "Grep", "toolInput": {"pattern": "x", "path": "."}}
    assert run(env, "search-nudge", payload, surface="grok")[0] == 2
    assert run(env, "search-nudge", payload, surface="grok")[0] == 0


def test_no_identity_never_blocks(env):
    assert run(env, "search-nudge", {"tool_name": "Bash", "tool_input": {"command": "grep -r x ."}})[0] == 0


def _write(env, rel, sid="s1"):
    path = str(Path(env["FLOSS_WORKSPACE_ROOT"]) / rel)
    return run(env, "note-write", {"session_id": sid, "tool_name": "Write", "tool_input": {"file_path": path}})


def stop(env, sid="s1"):
    return run(env, "record-freshness", {"session_id": sid, "hook_event_name": "Stop"})


def test_stop_blocked_once_after_writes_without_record(env):
    assert _write(env, "FLOSS/x.py")[0] == 0
    code, out, _ = stop(env)
    assert code == 0 and json.loads(out)["decision"] == "block"
    assert stop(env)[1] == "", "second stop passes"
    _write(env, "FLOSS/y.py")
    assert json.loads(stop(env)[1])["decision"] == "block", "a new batch triggers it again"


def test_record_write_satisfies_it(env):
    _write(env, "FLOSS/x.py")
    _write(env, ".toilet/open_items/2026-11-28_X.md")
    assert stop(env)[1] == ""


def test_no_writes_or_outside_workspace_never_blocks(env, tmp_path):
    assert stop(env)[1] == ""
    run(env, "note-write", {"session_id": "s1", "tool_name": "Write", "tool_input": {"file_path": str(tmp_path / "elsewhere.txt")}})
    assert stop(env)[1] == ""


def test_stop_hook_active_never_blocks(env):
    _write(env, "FLOSS/x.py")
    assert run(env, "record-freshness", {"session_id": "s1", "stop_hook_active": True})[1] == ""


def test_repeat_with_a_different_description_still_passes(env):
    first = {"session_id": "s9", "tool_name": "Bash", "tool_input": {"command": "grep -c x f.py", "description": "a"}}
    again = {"session_id": "s9", "tool_name": "Bash", "tool_input": {"command": "grep -c x f.py", "description": "b", "timeout": 5}}
    assert run(env, "search-nudge", first)[0] == 2
    assert run(env, "search-nudge", again)[0] == 0
