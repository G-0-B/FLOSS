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


@pytest.mark.parametrize(
    "cmd",
    [
        "printf 'set\t%s\tnote\t\"rows; grep -n found the lines\"\n' x",
        'git commit -m "docs: run grep -rn over the specs"',
        "cat > f.py <<'EOF'\nimport os\nos.system('grep -r x .')\nEOF\necho done",
    ],
)
def test_grep_inside_quotes_or_heredoc_is_text_not_a_search(env, cmd):
    assert run(env, "search-nudge", bash(cmd))[0] == 0


def test_real_grep_after_a_quoted_string_is_still_caught(env):
    assert run(env, "search-nudge", bash('echo "start"; grep -rn foo .'))[0] == 2


def test_hermes_terminal_and_search_files(env):
    p = {"session_id": "h1", "tool_name": "terminal", "tool_input": {"command": "grep -rn x ."}}
    code, _, err = run(env, "search-nudge", p, surface="hermes")
    assert code == 2 and "use st" in err
    assert run(env, "search-nudge", {"session_id": "h1", "tool_name": "search_files", "tool_input": {"pattern": "x"}}, surface="hermes")[0] == 2


def test_antigravity_contract(env):
    p = {"session_id": "a1", "tool_name": "run_command", "tool_input": {"CommandLine": "grep -rn x ."}}
    code, out, _ = run(env, "search-nudge", p, surface="antigravity")
    assert code == 0 and json.loads(out)["decision"] == "deny"
    code, out, _ = run(env, "search-nudge", p, surface="antigravity")
    assert json.loads(out) == {"decision": "allow"}, "repeat is allowed, explicitly"
    code, out, _ = run(env, "note-write", {"session_id": "a1", "tool_name": "write_file", "tool_input": {}}, surface="antigravity")
    assert json.loads(out) == {}


def test_record_written_through_a_shell_counts(env):
    """A record file modified after the last counted write satisfies the
    check even though note-write never saw it (shell write)."""
    import time
    _write(env, "FLOSS/x.py")
    time.sleep(0.05)
    rec = Path(env["FLOSS_WORKSPACE_ROOT"]) / ".toilet" / "open_items" / "2026-11-29_X.md"
    rec.write_text("updated by a shell command", encoding="utf-8")
    assert stop(env)[1] == ""


# --- B and C: shell writes to files other agents have claimed (2026-11-30) ---

CC = Path(__file__).resolve().parents[1] / "scripts" / "coord_claim.py"


@pytest.fixture
def claimed(env, tmp_path):
    """A git repo with one file claimed by `other-holder`."""
    repo = tmp_path / "repo"
    repo.mkdir()
    for args in (["init", "-b", "main"], ["config", "user.email", "t@t"], ["config", "user.name", "t"],
                 ["commit", "--allow-empty", "-m", "init"]):
        subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True)
    target = repo / "notes" / "held.txt"
    target.parent.mkdir()
    target.write_text("v1", encoding="utf-8")
    subprocess.run([sys.executable, "-I", str(CC), "--repo-root", str(repo), "claim", "path", str(target),
                    "--holder", "other-holder"], check=True, capture_output=True, env=env)
    env["FLOSS_GUARD_REPO_ROOT"] = str(repo)
    return target


def sh(cmd, sid="b1"):
    return {"session_id": sid, "tool_name": "Bash", "tool_input": {"command": cmd}}


def test_b_refuses_a_shell_write_naming_a_claimed_file_once(env, claimed):
    cmd = f'python -c "from pathlib import Path; Path(r\'{claimed}\').write_text(\'x\')"'
    code, out, err = run(env, "shell-claims", sh(cmd))
    assert code == 2 and "held by other-holder" in err
    assert run(env, "shell-claims", sh(cmd))[0] == 0, "identical repeat passes"


def test_b_ignores_reads_and_unrelated_writes(env, claimed):
    assert run(env, "shell-claims", sh(f"Get-Content {claimed}"))[0] == 0
    assert run(env, "shell-claims", sh("echo hi > elsewhere.txt"))[0] == 0


def test_b_matches_a_repo_relative_path(env, claimed):
    assert run(env, "shell-claims", sh("Set-Content notes/held.txt v2"))[0] == 2


def test_b_never_refuses_the_holder(env, claimed):
    env["FLOSS_AGENT_ID"] = "other-holder"
    cmd = f"Set-Content {claimed} v2"
    assert run(env, "shell-claims", sh(cmd))[0] == 0


def test_c_warns_when_a_claimed_file_changed_and_never_reverts(env, claimed):
    assert run(env, "shell-claims", sh("python write_somewhere.py"))[0] == 0
    claimed.write_text("v2 written by the script", encoding="utf-8")
    code, out, _ = run(env, "shell-claims-after", sh("python write_somewhere.py"))
    msg = json.loads(out)["hookSpecificOutput"]["additionalContext"]
    assert code == 0 and "held.txt" in msg and "other-holder" in msg
    assert claimed.read_text(encoding="utf-8") == "v2 written by the script", "C must not revert"


def test_c_silent_when_nothing_changed(env, claimed):
    run(env, "shell-claims", sh("echo hi"))
    assert run(env, "shell-claims-after", sh("echo hi"))[1] == ""


def test_c_hermes_shape(env, claimed):
    run(env, "shell-claims", {"session_id": "h9", "tool_name": "terminal", "tool_input": {"command": "x"}}, surface="hermes")
    claimed.write_text("changed", encoding="utf-8")
    code, out, _ = run(env, "shell-claims-after", {"session_id": "h9", "tool_name": "terminal", "tool_input": {"command": "x"}}, surface="hermes")
    assert "held.txt" in json.loads(out)["context"]


def test_b_antigravity_shell_claims_pretool_contract(env, claimed):
    benign = {"session_id": "a9", "tool_name": "run_command", "tool_input": {"CommandLine": "git status"}}
    code, out, _ = run(env, "shell-claims", benign, surface="antigravity")
    assert code == 0 and json.loads(out) == {"decision": "allow"}

    write_claimed = {"session_id": "a9", "tool_name": "run_command", "tool_input": {"CommandLine": f"Set-Content {claimed} v2"}}
    code, out, _ = run(env, "shell-claims", write_claimed, surface="antigravity")
    body = json.loads(out)
    assert code == 0 and body["decision"] == "deny" and "other-holder" in body["reason"]

    code, out, _ = run(env, "shell-claims", write_claimed, surface="antigravity")
    assert code == 0 and json.loads(out) == {"decision": "allow"}, "identical repeat explicitly allows on Antigravity"



# ---- relative-links (Stop): audit P5, observation 0092, operator-approved 2026-12-04 ----


def _transcript(tmp_path, *texts, name="t.jsonl"):
    """A Claude Code transcript: a user prompt, then assistant text blocks."""
    path = tmp_path / name
    lines = [{"type": "user", "message": {"role": "user", "content": "do the thing"}}]
    for text in texts:
        lines.append({"type": "assistant", "message": {"role": "assistant", "content": [{"type": "text", "text": text}]}})
    path.write_text("\n".join(json.dumps(x) for x in lines) + "\n", encoding="utf-8")
    return path


def links_stop(env, transcript, sid="s1", **extra):
    payload = {"session_id": sid, "hook_event_name": "Stop", "transcript_path": str(transcript), **extra}
    return run(env, "relative-links", payload)


@pytest.mark.parametrize("link", ["](../x.md)", r"](..\x.md)", "](../../FLOSS/a.py:12)"])
def test_relative_up_link_blocks_the_stop_once(env, tmp_path, link):
    t = _transcript(tmp_path, f"Done. See [the file]{link} for details.")
    code, out, _ = links_stop(env, t)
    assert code == 0 and json.loads(out)["decision"] == "block"
    assert "absolute" in json.loads(out)["reason"]
    assert links_stop(env, t)[1] == "", "the identical repeat passes"


@pytest.mark.parametrize(
    "text",
    [
        "See [the file](scripts/x.py) and [abs](C:/~shit/FLOSS/x.md).",
        "Inline code is ignored: `[x](../y.md)`.",
        "Fenced code is ignored:\n```md\n[x](../y.md)\n```\nend",
        "A bare ../path in prose is not a markdown link.",
    ],
)
def test_other_links_and_code_never_block(env, tmp_path, text):
    assert links_stop(env, _transcript(tmp_path, text))[1] == ""


def test_only_the_last_turn_counts(env, tmp_path):
    path = tmp_path / "multi.jsonl"
    lines = [
        {"type": "user", "message": {"role": "user", "content": "first"}},
        {"type": "assistant", "message": {"role": "assistant", "content": [{"type": "text", "text": "old [x](../old.md)"}]}},
        {"type": "user", "message": {"role": "user", "content": "second"}},
        {"type": "assistant", "message": {"role": "assistant", "content": [{"type": "tool_use", "id": "t", "name": "Bash", "input": {}}]}},
        {"type": "user", "message": {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "t", "content": "ok"}]}},
        {"type": "assistant", "message": {"role": "assistant", "content": [{"type": "text", "text": "new [y](../new.md)"}]}},
    ]
    path.write_text("\n".join(json.dumps(x) for x in lines) + "\n", encoding="utf-8")
    out = json.loads(links_stop(env, path)[1])
    assert out["decision"] == "block" and "../new.md" in out["reason"] and "../old.md" not in out["reason"]
    lines[-1]["message"]["content"][0]["text"] = "new, fixed"
    path.write_text("\n".join(json.dumps(x) for x in lines) + "\n", encoding="utf-8")
    assert links_stop(env, path, sid="s2")[1] == "", "an older turn's link does not count"


def test_last_assistant_message_field_is_used_when_present(env, tmp_path):
    payload = {"session_id": "s3", "hook_event_name": "Stop", "last_assistant_message": "see [a](../a.md)"}
    assert json.loads(run(env, "relative-links", payload)[1])["decision"] == "block"


@pytest.mark.parametrize("payload", [
    {"session_id": "s1", "stop_hook_active": True},
    {"session_id": "s1", "transcript_path": "C:/does/not/exist.jsonl"},
    {"hook_event_name": "Stop", "last_assistant_message": "[a](../a.md)"},
])
def test_relative_links_fails_open(env, tmp_path, payload):
    if "stop_hook_active" in payload:
        payload["transcript_path"] = str(_transcript(tmp_path, "[a](../a.md)"))
    code, out, _ = run(env, "relative-links", payload)
    assert (code, out) == (0, "")
