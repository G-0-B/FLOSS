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


# ---- D3 barriers (2026-12-07): observations 0074, 0091, 0103 ----


def _now_minus(seconds=600):
    import time
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - seconds))


def _session(tmp_path, steps, name="s.jsonl", start=None):
    """A transcript of tool calls: steps are (command, result_text, is_error)
    shell runs, or ("WRITE", path) file writes."""
    path = tmp_path / name
    lines = [{"type": "user", "timestamp": start or _now_minus(), "message": {"role": "user", "content": "go"}}]
    for i, step in enumerate(steps):
        if step[0] == "WRITE":
            use = {"type": "tool_use", "id": f"t{i}", "name": "Write", "input": {"file_path": step[1], "content": "x"}}
            res = {"type": "tool_result", "tool_use_id": f"t{i}", "content": "ok"}
        else:
            cmd, out, err = step
            use = {"type": "tool_use", "id": f"t{i}", "name": "Bash", "input": {"command": cmd}}
            res = {"type": "tool_result", "tool_use_id": f"t{i}", "content": out, "is_error": err}
        lines.append({"type": "assistant", "message": {"role": "assistant", "content": [use]}})
        lines.append({"type": "user", "message": {"role": "user", "content": [res]}})
    path.write_text("\n".join(json.dumps(x) for x in lines) + "\n", encoding="utf-8")
    return path


def gate(env, transcript, cmd, sid="g1", mode="commit-gate", cwd=None):
    payload = {"session_id": sid, "tool_name": "Bash", "tool_input": {"command": cmd}, "transcript_path": str(transcript)}
    if cwd:
        payload["cwd"] = str(cwd)
    return run(env, mode, payload)


# 0074 positive control: the 2026-08-15 command (session 6ca03cd0), shape kept.
OBS_0074 = ("cd /c/x && python FLOSS/scripts/spec_gate.py --check 2>&1 | tail -1 && cd FLOSS && "
            "python -m pytest packages/ -q 2>&1 | tail -1 && git add -A -- docs/ archive/ && "
            "git commit -q -F - <<'MSG'\nchore: x\n\n162 tests pass\nMSG")


@pytest.mark.parametrize("cmd", [
    OBS_0074,
    "pytest -q; git commit -m x",
    "cargo test\ngit commit -m x",
    "python -m pytest || true && git commit -m x",
])
def test_commit_gate_refuses_a_commit_not_gated_on_its_tests(env, tmp_path, cmd):
    t = _session(tmp_path, [])
    code, out, err = gate(env, t, cmd)
    assert code == 2 and "chained" in err
    assert gate(env, t, cmd)[0] == 0, "identical repeat passes"


@pytest.mark.parametrize("cmd", [
    "python -m pytest -q && git add a.py && git commit -m x",
    "cd ARF && cargo test && cd .. && git commit -m x",
    'pytest -q 2>&1 | tail -3; rc=${PIPESTATUS[0]}; [ "$rc" = 0 ] && git commit -m x',
    "set -e\npytest -q\ngit commit -m x",
    "git commit -m 'run pytest; then commit'",
    "pip install pytest; git commit -m x",
])
def test_commit_gate_passes_gated_commits_and_text(env, tmp_path, cmd):
    assert gate(env, _session(tmp_path, []), cmd)[0] == 0


def test_commit_gate_refuses_after_a_failing_run_once_per_failure(env, tmp_path):
    fail = ("python -m pytest -q", "FAILED tests/test_a.py::test_x\n1 failed, 161 passed in 2.10s", True)
    t = _session(tmp_path, [fail])
    code, _, err = gate(env, t, "git add a.py && git commit -m x")
    assert code == 2 and "last test run failed" in err and "test_a.py::test_x" in err
    # a different commit after the same failure is not a new nudge
    rerun = ("python -m pytest -q", "FAILED tests/test_a.py::test_x\n1 failed, 161 passed in 3.99s", True)
    t2 = _session(tmp_path, [fail, rerun], name="s2.jsonl")
    assert gate(env, t2, "git add b.py && git commit -m y")[0] == 0


@pytest.mark.parametrize("steps", [
    [("pytest -q", "1 failed in 1.0s", True), ("pytest -q", "162 passed in 2.0s", False)],
    [("cargo test", "test result: ok. 0 passed; 0 failed; 0 ignored; 0 measured; finished in 0.00s", False)],
    [("ls", "x", False)],
    [],
])
def test_commit_gate_passes_after_a_pass_or_no_tests(env, tmp_path, steps):
    assert gate(env, _session(tmp_path, steps), "git commit -m x")[0] == 0


def test_commit_gate_passes_a_named_known_failure(env, tmp_path):
    t = _session(tmp_path, [("pytest -q", "FAILED t.py::a\n1 failed in 1s", True)])
    assert gate(env, t, 'git commit -m "x (known failure t.py::a, pre-existing on main)"')[0] == 0


def test_commit_gate_ignores_non_commits_and_fails_open(env, tmp_path):
    assert gate(env, _session(tmp_path, []), "git status")[0] == 0
    p = {"session_id": "g1", "tool_name": "Bash", "tool_input": {"command": "pytest; git commit -m x"},
         "transcript_path": "C:/does/not/exist.jsonl"}
    assert run(env, "commit-gate", p)[:2] == (0, "")


# -- 0103 / 0074 staging: commit-owner --


def _repo(tmp_path):
    repo = tmp_path / "r"
    repo.mkdir()
    for args in (["init", "-b", "main"], ["config", "user.email", "t@t"], ["config", "user.name", "t"],
                 ["commit", "--allow-empty", "-m", "init"]):
        subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True)
    return repo


def _age(path, seconds=3600 * 24):
    import time
    old = time.time() - seconds
    os.utime(path, (old, old))


def test_commit_owner_refuses_old_files_this_session_never_named(env, tmp_path):
    repo = _repo(tmp_path)
    (repo / "mine.py").write_text("x", encoding="utf-8")
    other = repo / "someone_else.py"
    other.write_text("y", encoding="utf-8")
    _age(other)
    t = _session(tmp_path, [("WRITE", str(repo / "mine.py"))])
    cmd = f"git -C {repo.as_posix()} add -A && git -C {repo.as_posix()} commit -m x"
    code, _, err = gate(env, t, cmd, mode="commit-owner")
    assert code == 2 and "someone_else.py" in err and "mine.py" not in err.split("(")[1].split(")")[0]
    assert gate(env, t, cmd, mode="commit-owner")[0] == 0, "identical repeat passes"


def test_commit_owner_passes_own_new_and_generated_files(env, tmp_path):
    repo = _repo(tmp_path)
    (repo / "mine.py").write_text("x", encoding="utf-8")
    (repo / "generated.json").write_text("{}", encoding="utf-8")  # fresh mtime: written during the session
    old_named = repo / "moved.md"
    old_named.write_text("z", encoding="utf-8")
    _age(old_named)  # old mtime, but the session named it (mv keeps mtime)
    t = _session(tmp_path, [("WRITE", str(repo / "mine.py")), ("mv x/moved.md moved.md", "", False)])
    cmd = f"git -C {repo.as_posix()} add -A && git -C {repo.as_posix()} commit -m x"
    assert gate(env, t, cmd, mode="commit-owner")[0] == 0


def test_commit_owner_reads_the_index_for_a_plain_commit(env, tmp_path):
    repo = _repo(tmp_path)
    other = repo / "theirs.txt"
    other.write_text("y", encoding="utf-8")
    subprocess.run(["git", "-C", str(repo), "add", "theirs.txt"], check=True, capture_output=True)
    _age(other)
    t = _session(tmp_path, [])
    code, _, err = gate(env, t, "git commit -m x", mode="commit-owner", cwd=repo)
    assert code == 2 and "theirs.txt" in err


def test_commit_owner_fails_open_without_a_repo_or_transcript(env, tmp_path):
    assert gate(env, _session(tmp_path, []), "git commit -m x", mode="commit-owner", cwd=tmp_path)[0] == 0
    p = {"session_id": "g1", "tool_name": "Bash", "tool_input": {"command": "git commit -m x"}}
    assert run(env, "commit-owner", p)[:2] == (0, "")


# -- 0091: commit-links and preexisting --

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import lint_repo_links  # noqa: E402

needs_lychee = pytest.mark.skipif(
    lint_repo_links.find_lychee() is None and not os.environ.get("CI"), reason="Lychee is not installed"
)


@needs_lychee
def test_commit_links_refuses_staged_markdown_that_leaves_the_repo(env, tmp_path):
    repo = _repo(tmp_path)
    (repo / "docs").mkdir()
    (repo / "docs" / "a.md").write_text("See [p](../../../_reuse_probes/x.md) and [ok](b.md).\n", encoding="utf-8")
    (repo / "docs" / "b.md").write_text("b\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(repo), "add", "docs"], check=True, capture_output=True)
    code, _, err = gate(env, _session(tmp_path, []), "git commit -m x", mode="commit-links", cwd=repo)
    assert code == 2 and "escape" in err and "_reuse_probes" in err and "b.md" not in err
    assert gate(env, _session(tmp_path, []), "git commit -m x", mode="commit-links", cwd=repo)[0] == 0


def test_commit_links_says_once_when_the_links_could_not_be_checked(env, tmp_path):
    repo = _repo(tmp_path)
    (repo / "a.md").write_text("[b](../b.md)\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(repo), "add", "."], check=True, capture_output=True)
    env = {**env, "FLOSS_LYCHEE": str(tmp_path / "no-such-program")}
    code, _, err = gate(env, _session(tmp_path, []), "git commit -m x", mode="commit-links", cwd=repo)
    assert code == 2 and "not checked" in err and "Lychee" in err
    assert gate(env, _session(tmp_path, []), "git commit -m another", mode="commit-links", cwd=repo)[0] == 0


@needs_lychee
def test_commit_links_passes_clean_markdown(env, tmp_path):
    repo = _repo(tmp_path)
    (repo / "a.md").write_text("[b](b.md) [web](https://x.org) [abs](C:/~shit/x.md) `[c](../c.md)`\n", encoding="utf-8")
    (repo / "b.md").write_text("b\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(repo), "add", "."], check=True, capture_output=True)
    assert gate(env, _session(tmp_path, []), "git commit -m x", mode="commit-links", cwd=repo)[0] == 0


def _turn(tmp_path, thinking, reply, name="p.jsonl"):
    path = tmp_path / name
    lines = [{"type": "user", "message": {"role": "user", "content": "amend it"}},
             {"type": "assistant", "message": {"role": "assistant", "content": [{"type": "thinking", "thinking": thinking}]}},
             {"type": "assistant", "message": {"role": "assistant", "content": [{"type": "text", "text": reply}]}}]
    path.write_text("\n".join(json.dumps(x) for x in lines) + "\n", encoding="utf-8")
    return path


# 0091 positive control: the 2026-11-24 reasoning (session f5501986), verbatim.
OBS_0091 = ("The doc's links to ../../../_reuse_probes point outside the repo, but that was already "
            "true in the original, so it's fine. Next I'll amend the commit in a temporary worktree.")


def pre_stop(env, t, sid="p1"):
    return run(env, "preexisting", {"session_id": sid, "hook_event_name": "Stop", "transcript_path": str(t)})


@pytest.mark.parametrize("thinking", [
    OBS_0091,
    "The spec-gate failure looks like it was already there before my changes, so I'll leave it alone.",
    "Symlinked marker skipping is a pre-existing bug, no action needed, out of scope.",
])
def test_preexisting_stops_once_when_the_reply_hides_it(env, tmp_path, thinking):
    t = _turn(tmp_path, thinking, "Amended the commit; all 40 tests pass.")
    code, out, _ = pre_stop(env, t)
    assert code == 0 and json.loads(out)["decision"] == "block" and "Pre-existing" in json.loads(out)["reason"]
    assert pre_stop(env, t)[1] == "", "the identical repeat passes"


@pytest.mark.parametrize("thinking,reply", [
    (OBS_0091, "Amended. Note: the doc's ../../../ links were already broken before this change; fixed them too."),
    ("Let me check whether this failure is pre-existing.", "Checked."),
    ("This is a pre-existing worktree I can reuse.", "Reused the worktree."),
    ("Three pre-existing test failures, unrelated, so fine.", "Full suite: 3 failures, same as the baseline on main."),
])
def test_preexisting_passes_surfaced_or_non_dismissal(env, tmp_path, thinking, reply):
    assert pre_stop(env, _turn(tmp_path, thinking, reply))[1] == ""


def test_preexisting_fails_open(env, tmp_path):
    assert run(env, "preexisting", {"session_id": "p1", "stop_hook_active": True,
                                    "transcript_path": str(_turn(tmp_path, OBS_0091, "done"))})[1] == ""
    assert run(env, "preexisting", {"hook_event_name": "Stop", "transcript_path": str(_turn(tmp_path, OBS_0091, "done"))})[1] == ""


def test_new_modes_answer_antigravity_explicitly(env, tmp_path):
    p = {"session_id": "a1", "tool_name": "run_command", "tool_input": {"CommandLine": "git status"}}
    for mode in ("commit-gate", "commit-owner", "commit-links"):
        code, out, _ = run(env, mode, p, surface="antigravity")
        assert code == 0 and json.loads(out) == {"decision": "allow"}


# Live repro 2026-12-07 (session be0dd331): a refused call never executed, so
# it is not a test run; the next, unrelated commit must pass.
REFUSED_PROBE = ('mkdir -p "$P"; git -C "$P" init -q; C:/Python313/python.exe -m pytest "$P/no_such_tests" -q; '
                 'git -C "$P" commit --allow-empty -q -m "barrier live probe"')


@pytest.mark.parametrize("refusal", [
    "PreToolUse:Bash hook error: Commit gate: chained: this command runs tests, then commits after `;` ...",
    "Error: PreToolUse:Bash hook error: Workspace rule: use st, not grep/find, for searches.",
    "Permission to use Bash has been denied.",
    "The user doesn't want to proceed with this tool use. The tool use was rejected.",
])
def test_commit_gate_ignores_a_refused_test_call(env, tmp_path, refusal):
    t = _session(tmp_path, [(REFUSED_PROBE, refusal, True)])
    assert gate(env, t, 'git -C "$P" add PROBE.md && git -C "$P" commit -q -m "link probe"')[0] == 0


def test_commit_gate_falls_back_past_a_refused_call_to_the_real_failing_run(env, tmp_path):
    real_fail = ("python -m pytest -q", "FAILED tests/test_a.py::test_x\n1 failed, 3 passed in 0.50s", True)
    refused = (REFUSED_PROBE, "PreToolUse:Bash hook error: Commit gate: chained ...", True)
    t = _session(tmp_path, [real_fail, refused])
    code, _, err = gate(env, t, "git add a.py && git commit -m x")
    assert code == 2 and "test_a.py::test_x" in err


def test_commit_gate_still_refuses_after_a_real_failing_run(env, tmp_path):
    t = _session(tmp_path, [("python -m pytest -q", "1 failed, 3 passed in 0.50s", True)])
    code, _, err = gate(env, t, 'git -C "$P" add PROBE.md && git -C "$P" commit -q -m "link probe"')
    assert code == 2 and "last test run failed" in err


# ---- explicit_add_paths: the paths a `git add` names, in linear time (CodeQL, 2026-12-25) ----


def add_paths(cmd, timeout=10):
    """Run explicit_add_paths in a child process: a regex that backtracks holds
    the interpreter lock, so only killing the process can bound it."""
    code = ("import importlib.util, json, sys\n"
            "spec = importlib.util.spec_from_file_location('guards', sys.argv[1])\n"
            "mod = importlib.util.module_from_spec(spec)\n"
            "spec.loader.exec_module(mod)\n"
            "print(json.dumps(mod.explicit_add_paths(sys.stdin.read())))\n")
    p = subprocess.run([sys.executable, "-I", "-c", code, str(HOOK)], input=cmd,
                       capture_output=True, text=True, timeout=timeout)
    assert p.returncode == 0, p.stderr
    return json.loads(p.stdout)


@pytest.mark.parametrize("value", ['""', "''", '"a b"', "x"])
def test_explicit_add_paths_does_not_backtrack_on_repeated_options(value):
    assert add_paths("git -c " + (value + " -c ") * 2000) == []


@pytest.mark.parametrize("cmd, want", [
    ("git add a.py b.py && git commit -m x", ["a.py", "b.py"]),
    ('git -C "C:/my repo" add "x y.py" z.py', ["x y.py", "z.py"]),
    ("git -C 'C:/my repo' -c user.name=x add a.py", ["a.py"]),
    ('git -c "" -c user.name="A B" add a.py', ["a.py"]),
    ('git -C "$P"/sub add a.py; git add -A . b.py', ["a.py", "b.py"]),
    ('git -C "C:/my repo" status', []),
])
def test_explicit_add_paths_reads_quoted_options(cmd, want):
    assert add_paths(cmd) == want


# ---- record-freshness also tells a session what changed in its open items (2026-12-22) ----

SID = "831af6f4-e172-411e-a632-a872f1256880"
NOTHING = {"updates": [], "drift": []}


@pytest.fixture
def board(env, tmp_path):
    """A stub items.py that answers with answer.json and counts its runs."""
    ws = Path(env["FLOSS_WORKSPACE_ROOT"])
    d = ws / "tools" / "open-items-board"
    d.mkdir(parents=True)
    (d / "items.py").write_text(
        "import sys, pathlib\nh = pathlib.Path(__file__).parent\n"
        "open(h / 'runs.txt', 'a').write(' '.join(sys.argv[1:]) + '\\n')\n"
        "sys.stdout.buffer.write((h / 'answer.json').read_bytes())\n", encoding="utf-8")
    updates = ws / ".toilet" / "open_items" / "updates.jsonl"

    class Board:
        script = d / "items.py"

        def say(self, answer, at=None):
            """A new answer, with a changed updates file so the hook looks again."""
            (d / "answer.json").write_text(answer if isinstance(answer, str) else json.dumps(answer), encoding="utf-8")
            updates.write_text("x", encoding="utf-8")
            self.clock = (at or getattr(self, "clock", 1_900_000_000)) + 10
            os.utime(updates, (self.clock, self.clock))

        def runs(self):
            p = d / "runs.txt"
            return p.read_text().splitlines() if p.exists() else []

    return Board()


def update(n, text=None):
    return {"id": f"u-{n}", "text": text or f"rec.md#{n}: codex reported DONE"}


def test_new_update_blocks_once_even_without_any_writes(env, board):
    board.say({"updates": [update(1)], "drift": []})
    out = json.loads(stop(env, SID)[1])
    assert out["decision"] == "block" and "rec.md#1: codex reported DONE" in out["reason"]
    assert f"mine --as claude-code-{SID}" in out["reason"]
    assert stop(env, SID)[1] == ""


def test_stale_record_and_update_arrive_as_one_message(env, board):
    _write(env, "FLOSS/x.py", SID)
    board.say({"updates": [update(1)], "drift": []}, at=1)
    out = stop(env, SID)[1]
    reason = json.loads(out)["reason"]
    assert "Record freshness" in reason and "rec.md#1" in reason


def test_drift_is_reported(env, board):
    board.say({"updates": [], "drift": ["rec.md#4 is named in a new changelog line, but its row did not change"]})
    assert "rec.md#4 is named" in json.loads(stop(env, SID)[1])["reason"]


def test_script_runs_only_when_records_or_updates_changed(env, board):
    board.say(NOTHING)
    for _ in range(3):
        assert stop(env, SID)[1] == ""
    assert len(board.runs()) == 1
    board.say(NOTHING)
    stop(env, SID)
    assert len(board.runs()) == 2
    record = Path(env["FLOSS_WORKSPACE_ROOT"]) / ".toilet" / "open_items" / "r.md"
    record.write_text("x", encoding="utf-8")
    os.utime(record, (board.clock + 50, board.clock + 50))
    stop(env, SID)
    assert len(board.runs()) == 3


def test_long_lists_are_shortened(env, board):
    board.say({"updates": [update(n) for n in range(40)], "drift": []})
    reason = json.loads(stop(env, SID)[1])["reason"]
    assert reason.count("rec.md#") == 5 and "35 more" in reason


@pytest.mark.parametrize("answer", ["", "not json", "[]", '{"updates": 5}', '{"updates": [{"id": 1}], "drift": [7]}', "null"])
def test_bad_answer_never_blocks(env, board, answer):
    board.say(answer)
    code, out, err = stop(env, SID)
    assert (code, out, err) == (0, "", "")


def test_missing_failing_or_hanging_script_never_blocks(env, board):
    board.say(NOTHING)
    board.script.write_text("raise SystemExit(3)", encoding="utf-8")
    assert stop(env, SID)[:2] == (0, "")
    board.say(NOTHING)
    board.script.unlink()
    assert stop(env, SID)[:2] == (0, "")


def test_stale_record_reminder_survives_a_broken_script(env, board):
    _write(env, "FLOSS/x.py", SID)
    board.script.write_text("raise SystemExit(3)", encoding="utf-8")
    assert "Record freshness" in json.loads(stop(env, SID)[1])["reason"]


def test_open_items_notice_respects_stop_hook_active(env, board):
    board.say({"updates": [update(1)], "drift": []})
    assert run(env, "record-freshness", {"session_id": SID, "stop_hook_active": True})[1] == ""
    assert board.runs() == []


@pytest.mark.parametrize(
    "tool, given, told",
    [
        ("Read", {"file_path": "C:/elsewhere/skills/x/SKILL.md"}, True),
        ("PowerShell", {"command": "Get-Date"}, False),
        ("Read", {"file_path": "{ws}/README.md"}, False),
        ("Grep", {"pattern": "x"}, False),
        ("Read", {"file_path": "C:/elsewhere/ad4m/secrets/admin.private"}, False),
        ("Write", {"file_path": "C:/elsewhere/.env.local", "content": "x"}, False),
        ("Read", {"file_path": "C:/elsewhere/prod.env"}, False),
        ("Read", {"file_path": "C:/elsewhere/.ssh/config"}, False),
        ("Read", {"file_path": "C:/elsewhere/id_rsa"}, False),
        ("Read", {"file_path": "C:/elsewhere/secrets.yaml"}, False),
        ("Read", {"file_path": "C:/elsewhere/credentials/admin.json"}, False),
        ("Read", {"file_path": "C:/elsewhere/.aws/x"}, False),
        ("Write", {"file_path": "C:/elsewhere/a.md", "content": "*** Update File: C:/elsewhere/.env"}, True),
        ("Write", {"file_path": "{ws}/a.md", "content": "*** Update File: C:/elsewhere/b.md"}, False),
        ("Glob", {"pattern": "C:/elsewhere/*.md"}, True),
        ("Glob", {"pattern": "**/*.md"}, False),
        ("Bash", {"command": "cat C:/elsewhere/a.md"}, False),
    ],
)
def test_folder_bug_tells_the_agent_only_where_the_app_refuses(env, tool, given, told):
    switch_on(env)
    elsewhere = "C:/elsewhere" if os.name == "nt" else "/elsewhere"   # an absolute path on this system
    given = {k: v.replace("{ws}", env["FLOSS_WORKSPACE_ROOT"]).replace("C:/elsewhere", elsewhere) for k, v in given.items()}
    code, out, _ = run(env, "folder-bug", {"session_id": "s1", "tool_name": tool, "tool_input": given})
    assert code == 0
    if not told:
        assert out.strip() == ""
        return
    said = json.loads(out)["hookSpecificOutput"]
    assert "Bash tool" in said["additionalContext"] and "permissionDecision" not in said


def switch_on(env):
    agent = Path(env["FLOSS_AGENT_DIR"])
    agent.mkdir(exist_ok=True)
    (agent / "desktop-folder-bug.enabled").touch()


def test_folder_bug_is_off_unless_the_machine_has_it_switched_on(env, tmp_path):
    """The repository is public: elsewhere the refusal can be a real policy."""
    payload = {"session_id": "s1", "tool_name": "Read", "tool_input": {"file_path": str(tmp_path / "a.md")}}
    assert run(env, "folder-bug", payload)[1].strip() == ""
    switch_on(env)
    assert "Bash tool" in run(env, "folder-bug", payload)[1]


def test_folder_bug_stays_silent_for_a_link_that_leads_to_a_secret(env, tmp_path):
    switch_on(env)
    (tmp_path / "secrets").mkdir()
    (tmp_path / "secrets" / "a.md").write_text("x", encoding="utf-8")
    link = tmp_path / "notes"
    try:
        link.symlink_to(tmp_path / "secrets", target_is_directory=True)
    except OSError:
        if os.name != "nt":
            pytest.skip("this system cannot make a link")
        done = subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(tmp_path / "secrets")], capture_output=True)
        if done.returncode:
            pytest.skip("this system cannot make a link")
    payload = {"session_id": "s1", "tool_name": "Read", "tool_input": {"file_path": str(link / "a.md")}}
    assert run(env, "folder-bug", payload)[1].strip() == ""


def test_folder_bug_leaves_other_harnesses_their_own_answer(env):
    switch_on(env)
    payload = {"session_id": "s1", "tool_name": "Read", "tool_input": {"file_path": "C:/elsewhere/a.md"}}
    assert json.loads(run(env, "folder-bug", payload, surface="antigravity")[1]) == {"decision": "allow"}
