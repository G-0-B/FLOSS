"""Tests for fail-closed Git-REF claim enforcement in hooks/hook_pre_write.py (Task 4)."""

from __future__ import annotations

import importlib.util
import io
import json
import subprocess
import sys
from pathlib import Path

import pytest

FLOSS_ROOT = Path(__file__).resolve().parents[2]


def load(name: str, rel: str):
    spec = importlib.util.spec_from_file_location(name, FLOSS_ROOT / rel)
    module = importlib.util.module_from_spec(spec)
    assert spec is not None and spec.loader is not None
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


hp = load("hook_pre_write_under_test", "hooks/hook_pre_write.py")
cc = load("coord_claim_under_test2", "scripts/coord_claim.py")


def git(repo, *args, **kwargs):
    r = subprocess.run(
        ["git", "-C", str(repo), *args],
        capture_output=True,
        text=True,
        **kwargs,
    )
    assert r.returncode == 0, r.stderr
    return r


@pytest.fixture
def tmp_repo(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir(exist_ok=True)
    subprocess.run(["git", "init", "-b", "main", str(repo)], check=True, capture_output=True)
    subprocess.run(["git", "-C", str(repo), "config", "user.email", "t@t"], check=True, capture_output=True)
    subprocess.run(["git", "-C", str(repo), "config", "user.name", "t"], check=True, capture_output=True)
    subprocess.run(["git", "-C", str(repo), "commit", "--allow-empty", "-m", "init"], check=True, capture_output=True)
    return repo


def init_repo(path):
    path.mkdir(parents=True, exist_ok=True)
    subprocess.run(["git", "init", "-b", "main", str(path)], check=True, capture_output=True)
    return path


def invoke(payload, monkeypatch):
    monkeypatch.setattr(hp.sys, "stdin", io.StringIO(json.dumps(payload)))
    return hp.main()


def write_payload(path, tool_name="write"):
    return {"tool_name": tool_name, "tool_input": {"file_path": str(path)}}


def test_resolve_floss_worktree_reaches_sibling_not_unrelated(tmp_repo, tmp_path):
    sibling = tmp_path / "sibling-wt"
    git(tmp_repo, "worktree", "add", "-b", "test/sibling", str(sibling))
    unrelated = init_repo(tmp_path / "unrelated")
    assert hp.resolve_floss_worktree(sibling / "docs/x.md", tmp_repo) == sibling.resolve()
    assert hp.resolve_floss_worktree(unrelated / "x.md", tmp_repo) is None


def test_hook_resolves_sibling_worktree_scopes_not_hook_checkout(tmp_repo, tmp_path):
    sibling = tmp_path / "sibling-wt"
    git(tmp_repo, "worktree", "add", "-b", "test/sibling-scope", str(sibling))
    (sibling / "docs").mkdir(exist_ok=True)
    target = sibling / "docs/x.md"
    target.write_text("x", encoding="utf-8")
    assert cc.claim("branch", "test/sibling-scope", "alice", 3600, sibling)[0]
    authenticity = hp.resolve_floss_worktree(str(target), tmp_repo)
    assert authenticity == sibling.resolve()
    blocked, holder = hp.is_claim_blocked(str(target), "bob", authenticity)
    assert blocked and holder == "alice"


def test_is_write_allowed_negates_blocked(tmp_repo, monkeypatch):
    target = tmp_repo / "docs/z.md"
    target.parent.mkdir(exist_ok=True)
    target.write_text("z", encoding="utf-8")
    monkeypatch.setattr(hp, "resolve_floss_worktree", lambda *a, **k: tmp_repo)
    assert hp.is_write_allowed(str(target), "alice") is True
    assert cc.claim("path", str(target), "alice", 3600, tmp_repo)[0]
    assert hp.is_write_allowed(str(target), "alice") is True
    assert hp.is_write_allowed(str(target), "bob") is False


def test_relative_tool_path_resolves_against_cwd_not_root(tmp_repo, monkeypatch):
    pkg = tmp_repo / "packages"
    pkg.mkdir(exist_ok=True)
    target = pkg / "prod.py"
    target.write_text("x", encoding="utf-8")
    assert cc.claim("path", str(target), "alice", 3600, tmp_repo)[0]
    monkeypatch.chdir(pkg)
    blocked, holder = hp.is_claim_blocked("prod.py", "bob", tmp_repo)
    assert blocked and holder == "alice"


def test_null_holder_blob_is_data_error_not_absent(tmp_repo):
    ref = cc.claim_ref("path", "docs/null.md", tmp_repo)
    bad = cc._run("hash-object", "-w", "--stdin", repo_root=tmp_repo, input='{"holder": null}')
    cc._run("update-ref", ref, bad.stdout.strip(), cc.ZERO, repo_root=tmp_repo)
    assert hp.is_claim_blocked(str(tmp_repo / "docs/null.md"), "bob", tmp_repo) == (True, "E_CLAIM_DATA")


def test_hook_and_claim_use_same_canonical_id(tmp_repo):
    mixed = str(tmp_repo / "Docs" / "X Y.lock")
    lower = str(tmp_repo / "docs" / "x y.lock")
    assert hp._repo_relative(mixed, tmp_repo) == cc.repo_relative_path(lower, tmp_repo)
    assert cc.claim_ref("path", mixed, tmp_repo) == cc.claim_ref("path", lower, tmp_repo)


def test_rebased_substantive_semantics_survive_shared_normalizer(tmp_repo, monkeypatch):
    (tmp_repo / "nested").mkdir(exist_ok=True)
    monkeypatch.chdir(tmp_repo / "nested")
    assert hp._repo_relative("../packages/prod.py", tmp_repo) == "packages/prod.py"
    assert hp.is_substantive(str(tmp_repo / "packages" / "prod.py"), tmp_repo)
    assert hp.is_substantive(str(tmp_repo / "packages" / "tests" / ".." / "prod.py"), tmp_repo)
    assert not hp.is_substantive(str(tmp_repo / "packages" / "tests" / "x.py"), tmp_repo)


@pytest.mark.parametrize(
    "kind,raw",
    [
        ("worktree", "C:/Users/A B/repo.lock"),
        ("branch", "feature/a b..lock"),
    ],
)
def test_non_path_claim_refs_are_legal_and_injective(kind, raw, tmp_repo):
    first = cc.claim_ref(kind, raw, tmp_repo)
    second = cc.claim_ref(kind, raw + "%", tmp_repo)
    assert first != second
    assert cc._run("check-ref-format", first, repo_root=tmp_repo).returncode == 0


def test_worktree_trailing_separator_is_same_checkout(tmp_repo):
    assert cc.claim_ref("worktree", "C:/wt/", tmp_repo) == cc.claim_ref("worktree", "C:/wt", tmp_repo)
    assert cc.claim_ref("worktree", "C:/wt/./x", tmp_repo) == cc.claim_ref("worktree", "C:/wt/x", tmp_repo)


def test_relative_worktree_id_is_illegal_not_dead_claim(tmp_repo):
    assert cc.claim("worktree", "docs/x", "alice", 60, tmp_repo) == (False, "E_ILLEGAL_ID")


def test_lower_not_casefold_avoids_unicode_collision(tmp_repo):
    assert cc.claim_ref("branch", "Straße", tmp_repo) != cc.claim_ref("branch", "Strasse", tmp_repo)
    assert cc.claim_ref("branch", "Feature/X", tmp_repo) != cc.claim_ref("branch", "feature/x", tmp_repo)
    assert cc.claim_ref("path", "Docs/X.md", tmp_repo) == cc.claim_ref("path", "docs/x.md", tmp_repo)


def test_hook_blocks_path_branch_and_worktree_claims(tmp_repo, monkeypatch):
    monkeypatch.setattr(hp, "current_branch", lambda root: "main")
    monkeypatch.setattr(hp, "current_worktree", lambda root: str(root.resolve()))
    target = tmp_repo / "docs/specs/spec-registry.json"
    for kind, raw in [("path", str(target)), ("branch", "main"), ("worktree", str(tmp_repo))]:
        assert cc.claim(kind, raw, "alice", 3600, tmp_repo)[0]
        blocked, holder = hp.is_claim_blocked(str(target), "bob", tmp_repo)
        assert blocked and holder == "alice"
        assert cc.release(kind, raw, "alice", tmp_repo)


def test_hook_fails_closed_outside_repo_and_on_lookup_exception(tmp_repo, monkeypatch):
    assert hp.is_claim_blocked("C:/other/foo.py", "bob", tmp_repo) == (True, "E_ILLEGAL_ID")
    monkeypatch.setattr(hp.subprocess, "run", lambda *a, **k: (_ for _ in ()).throw(OSError("spawn failed")))
    assert hp.is_claim_blocked(str(tmp_repo / "docs/x.md"), "bob", tmp_repo) == (True, "E_CLAIM_LOOKUP")


def test_missing_agent_identity_fails_closed_for_in_repo_write(tmp_repo, monkeypatch):
    monkeypatch.delenv("FLOSS_AGENT_ID", raising=False)
    monkeypatch.setattr(hp, "REPO_ROOT", tmp_repo)
    monkeypatch.setattr(hp, "EMIT_STDOUT_JSON", True)
    assert invoke(write_payload(tmp_repo / "docs/x.md"), monkeypatch) == 2


def test_main_allows_unrelated_project_without_ref_lookup(tmp_repo, monkeypatch):
    monkeypatch.setattr(hp, "resolve_floss_worktree", lambda *a, **k: None)
    monkeypatch.setattr(hp, "_claim_holder", lambda *a, **k: pytest.fail("ref lookup must not run"))
    assert invoke(write_payload("C:/other-project/packages/x.py"), monkeypatch) == 0


def test_main_sibling_worktree_bypass_closed(tmp_repo, tmp_path, monkeypatch):
    sibling = tmp_path / "sibling-main"
    git(tmp_repo, "worktree", "add", "-b", "test/sibling-main", str(sibling))
    (sibling / "docs").mkdir(exist_ok=True)
    target = sibling / "docs/y.md"
    target.write_text("y", encoding="utf-8")
    monkeypatch.setenv("FLOSS_AGENT_ID", "bob")
    monkeypatch.setattr(hp, "REPO_ROOT", tmp_repo)
    monkeypatch.setattr(hp, "EMIT_STDOUT_JSON", True)
    assert cc.claim("path", str(target), "alice", 3600, sibling)[0]
    assert invoke(write_payload(target), monkeypatch) == 2


def test_main_claim_deny_is_exit_2_and_json(tmp_repo, monkeypatch, capsys):
    monkeypatch.setenv("FLOSS_AGENT_ID", "bob")
    monkeypatch.setattr(hp, "REPO_ROOT", tmp_repo)
    monkeypatch.setattr(hp, "EMIT_STDOUT_JSON", True)
    target = tmp_repo / "docs/x.md"
    assert cc.claim("path", str(target), "alice", 3600, tmp_repo)[0]
    assert invoke(write_payload(target), monkeypatch) == 2
    payload = json.loads(capsys.readouterr().out)
    assert payload["hookSpecificOutput"]["permissionDecision"] == "deny"


@pytest.mark.parametrize(
    "tool_name",
    [
        "write_file",
        "edit_file",
        "write_to_file",
        "replace_file_content",
        "multi_replace_file_content",
    ],
)
def test_antigravity_mutating_tools_enforce_claims(tmp_repo, monkeypatch, capsys, tool_name):
    monkeypatch.setattr(hp, "REPO_ROOT", tmp_repo)
    monkeypatch.setattr(hp, "EMIT_STDOUT_JSON", True)
    target = tmp_repo / "docs/agy.md"
    assert cc.claim("path", str(target), "alice", 3600, tmp_repo)[0]

    monkeypatch.setenv("FLOSS_AGENT_ID", "bob")
    assert invoke(write_payload(target, tool_name=tool_name), monkeypatch) == 2
    denied = json.loads(capsys.readouterr().out)
    assert denied["hookSpecificOutput"]["permissionDecision"] == "deny"

    monkeypatch.setenv("FLOSS_AGENT_ID", "alice")
    assert invoke(write_payload(target, tool_name=tool_name), monkeypatch) == 0
    capsys.readouterr()


def test_non_mutating_tool_returns_0_without_claim(tmp_repo, monkeypatch):
    monkeypatch.delenv("FLOSS_AGENT_ID", raising=False)
    monkeypatch.setattr(hp, "REPO_ROOT", tmp_repo)
    monkeypatch.setattr(hp, "EMIT_STDOUT_JSON", True)
    assert invoke(write_payload(tmp_repo / "docs/x.md", tool_name="read_file"), monkeypatch) == 0


def test_harness_plus_session_id_derives_identity_and_enforces(tmp_repo, monkeypatch, capsys):
    monkeypatch.delenv("FLOSS_AGENT_ID", raising=False)
    monkeypatch.delenv("FLOSS_HARNESS_NAME", raising=False)
    monkeypatch.setattr(hp, "HARNESS_NAME", "claude")
    monkeypatch.setattr(hp, "REPO_ROOT", tmp_repo)
    monkeypatch.setattr(hp, "EMIT_STDOUT_JSON", True)
    target = tmp_repo / "docs/derived.md"
    assert cc.claim("path", str(target), "claude-sess-a", 3600, tmp_repo)[0]

    assert invoke({**write_payload(target), "session_id": "sess-a"}, monkeypatch) == 0
    capsys.readouterr()

    assert invoke({**write_payload(target), "session_id": "sess-b"}, monkeypatch) == 2
    denied = json.loads(capsys.readouterr().out)
    assert denied["holder"] == "claude-sess-a"
    assert denied["hookSpecificOutput"]["permissionDecision"] == "deny"


def test_antigravity_checkpoint_and_conversation_id_derives_identity(tmp_repo, monkeypatch, capsys):
    monkeypatch.delenv("FLOSS_AGENT_ID", raising=False)
    monkeypatch.setattr(hp, "HARNESS_NAME", "antigravity")
    monkeypatch.setattr(hp, "REPO_ROOT", tmp_repo)
    monkeypatch.setattr(hp, "EMIT_STDOUT_JSON", True)
    target = tmp_repo / "docs/agy-derived.md"
    assert cc.claim("path", str(target), "antigravity-agy-1", 3600, tmp_repo)[0]

    # Exact shape seen in live Antigravity pre_write checkpoints (empty hook_event_name + session_id)
    assert (
        invoke(
            {
                "hook_event_name": "",
                "tool_name": "write_to_file",
                "session_id": "agy-1",
                "tool_input": {"TargetFile": str(target)},
            },
            monkeypatch,
        )
        == 0
    )
    capsys.readouterr()

    assert (
        invoke(
            {
                "hook_event_name": "PreToolUse",
                "tool_name": "edit_file",
                "conversation_id": "agy-1",
                "tool_input": {"file_path": str(target)},
            },
            monkeypatch,
        )
        == 0
    )
    capsys.readouterr()

    assert (
        invoke(
            {
                "hook_event_name": "PreToolUse",
                "tool_name": "edit_file",
                "conversation_id": "agy-2",
                "tool_input": {"file_path": str(target)},
            },
            monkeypatch,
        )
        == 2
    )
    denied = json.loads(capsys.readouterr().out)
    assert denied["holder"] == "antigravity-agy-1"
    assert denied["decision"] == "deny"
    assert "hookSpecificOutput" not in denied


def test_explicit_floss_agent_id_is_parent_of_a_different_session(tmp_repo, monkeypatch):
    # Operator decision 2026-11-27: an inherited FLOSS_AGENT_ID plus a different
    # payload session names a delegated child `<parent>/<surface>-<sid>`; the
    # parent's claims do not block it (scripts/tests/test_parent_child_agent_id.py).
    monkeypatch.setenv("FLOSS_AGENT_ID", "custom-alice")
    monkeypatch.setattr(hp, "HARNESS_NAME", "claude")
    monkeypatch.setattr(hp, "REPO_ROOT", tmp_repo)
    target = tmp_repo / "docs/override.md"
    assert cc.claim("path", str(target), "custom-alice", 3600, tmp_repo)[0]
    payload = {**write_payload(target), "session_id": "other-session"}
    assert hp.extract_agent_id(payload) == "custom-alice/claude-other-session"
    assert invoke(payload, monkeypatch) == 0
    assert hp.extract_agent_id(write_payload(target)) == "custom-alice"


def test_tool_use_id_only_fails_closed_even_with_harness(tmp_repo, monkeypatch, capsys):
    monkeypatch.delenv("FLOSS_AGENT_ID", raising=False)
    monkeypatch.setattr(hp, "HARNESS_NAME", "claude")
    monkeypatch.setattr(hp, "REPO_ROOT", tmp_repo)
    monkeypatch.setattr(hp, "EMIT_STDOUT_JSON", True)
    payload = {
        **write_payload(tmp_repo / "docs/x.md"),
        "tool_use_id": "call-1",
        "toolUseId": "call-2",
    }
    assert hp.extract_session_id(payload) == "call-1"
    assert hp.extract_durable_session_id(payload) == ""
    assert hp.extract_agent_id(payload) is None
    assert invoke(payload, monkeypatch) == 2
    denied = json.loads(capsys.readouterr().out)
    assert denied["holder"] == "E_AGENT_ID_MISSING"


def test_session_id_without_harness_or_env_fails_closed(tmp_repo, monkeypatch, capsys):
    monkeypatch.delenv("FLOSS_AGENT_ID", raising=False)
    monkeypatch.delenv("FLOSS_HARNESS_NAME", raising=False)
    monkeypatch.setattr(hp, "HARNESS_NAME", None)
    monkeypatch.setattr(hp, "REPO_ROOT", tmp_repo)
    monkeypatch.setattr(hp, "EMIT_STDOUT_JSON", True)
    payload = {**write_payload(tmp_repo / "docs/x.md"), "session_id": "abc-123"}
    assert invoke(payload, monkeypatch) == 2
    denied = json.loads(capsys.readouterr().out)
    assert denied["holder"] == "E_AGENT_ID_MISSING"


def test_invalid_harness_or_malformed_session_id_fails_closed(tmp_repo, monkeypatch, capsys):
    monkeypatch.delenv("FLOSS_AGENT_ID", raising=False)
    monkeypatch.setattr(hp, "HARNESS_NAME", None)
    monkeypatch.setattr(hp, "REPO_ROOT", tmp_repo)
    monkeypatch.setattr(hp, "EMIT_STDOUT_JSON", True)

    assert hp._parse_harness_arg(["--harness", "../bad"]) is None
    assert hp._parse_harness_arg(["--harness=claude space"]) is None
    assert hp._parse_harness_arg(["--harness", "Claude"]) == "claude"
    assert hp.extract_agent_id({"session_id": "ok"}, harness="../bad") is None
    assert hp.extract_agent_id({"session_id": "ok"}, harness="claude space") is None
    assert hp.extract_agent_id({"session_id": "sid\nspoof"}, harness="claude") is None
    assert hp.extract_agent_id({"session_id": "bad sid"}, harness="claude") is None
    assert hp.extract_agent_id({"session_id": "x" * 129}, harness="claude") is None

    monkeypatch.setattr(hp, "HARNESS_NAME", "claude")
    assert invoke({**write_payload(tmp_repo / "docs/x.md"), "session_id": "bad\nsid"}, monkeypatch) == 2
    denied = json.loads(capsys.readouterr().out)
    assert denied["holder"] == "E_AGENT_ID_MISSING"

    sub_env = {k: v for k, v in hp._clean_git_env().items() if k != "FLOSS_AGENT_ID"}
    sub_env["FLOSS_HARNESS_NAME"] = "claude"
    proc = subprocess.run(
        [
            sys.executable,
            str(FLOSS_ROOT / "hooks" / "hook_pre_write.py"),
            "--stdout-json",
            "--harness",
            "../bad",
        ],
        input=json.dumps({**write_payload(FLOSS_ROOT / "docs/x.md"), "session_id": "ok"}),
        text=True,
        capture_output=True,
        env=sub_env,
    )
    assert proc.returncode == 2
    assert json.loads(proc.stdout)["holder"] == "E_AGENT_ID_MISSING"


def test_floss_harness_name_env_fallback(tmp_repo, monkeypatch):
    monkeypatch.delenv("FLOSS_AGENT_ID", raising=False)
    monkeypatch.setattr(hp, "HARNESS_NAME", None)
    monkeypatch.setattr(hp, "_HAS_CLI_HARNESS_FLAG", False)
    monkeypatch.setenv("FLOSS_HARNESS_NAME", "opencode")
    monkeypatch.setattr(hp, "REPO_ROOT", tmp_repo)
    target = tmp_repo / "docs/oc.md"
    assert cc.claim("path", str(target), "opencode-oc-77", 3600, tmp_repo)[0]

    assert hp.extract_agent_id({"sessionId": "oc-77"}) == "opencode-oc-77"
    assert invoke({**write_payload(target), "sessionId": "oc-77"}, monkeypatch) == 0
    assert invoke({**write_payload(target), "sessionId": "oc-88"}, monkeypatch) == 2


def test_surface_alias_and_conflict_fail_closed(tmp_repo, monkeypatch):
    assert hp._parse_harness_arg(["--surface", "claude"]) == "claude"
    assert hp._parse_harness_arg(["--surface=Codex"]) == "codex"
    assert hp._parse_harness_arg(["--harness", "claude", "--surface", "Claude"]) == "claude"
    assert hp._parse_harness_arg(["--harness", "claude", "--surface", "codex"]) is None
    assert hp._parse_harness_arg(["--surface"]) is None
    assert hp._parse_harness_arg(["--surface", "../bad"]) is None

    assert hp._has_harness_flag(["--surface", "claude"]) is True
    assert hp._has_harness_flag(["--surface=claude"]) is True

    sub_env = {k: v for k, v in hp._clean_git_env().items() if k != "FLOSS_AGENT_ID"}
    sub_env["FLOSS_HARNESS_NAME"] = "claude"

    bad_proc = subprocess.run(
        [
            sys.executable,
            str(FLOSS_ROOT / "hooks" / "hook_pre_write.py"),
            "--stdout-json",
            "--surface",
            "../bad",
        ],
        input=json.dumps({**write_payload(FLOSS_ROOT / "docs/x.md"), "session_id": "ok"}),
        text=True,
        capture_output=True,
        env=sub_env,
    )
    assert bad_proc.returncode == 2
    assert json.loads(bad_proc.stdout)["holder"] == "E_AGENT_ID_MISSING"

    conflict_proc = subprocess.run(
        [
            sys.executable,
            str(FLOSS_ROOT / "hooks" / "hook_pre_write.py"),
            "--stdout-json",
            "--harness",
            "claude",
            "--surface",
            "codex",
        ],
        input=json.dumps({**write_payload(FLOSS_ROOT / "docs/x.md"), "session_id": "ok"}),
        text=True,
        capture_output=True,
        env=sub_env,
    )
    assert conflict_proc.returncode == 2
    assert json.loads(conflict_proc.stdout)["holder"] == "E_AGENT_ID_MISSING"

    target = tmp_repo / "docs/surface.md"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("s\n", encoding="utf-8")
    assert cc.claim("path", str(target), "claude-s1", 3600, tmp_repo)[0]

    monkeypatch.delenv("FLOSS_AGENT_ID", raising=False)
    monkeypatch.setattr(hp, "HARNESS_NAME", hp._parse_harness_arg(["--surface", "claude"]))
    monkeypatch.setattr(hp, "REPO_ROOT", tmp_repo)
    monkeypatch.setattr(hp, "EMIT_STDOUT_JSON", True)
    assert invoke({**write_payload(target), "session_id": "s1"}, monkeypatch) == 0
    assert invoke({**write_payload(target), "session_id": "s2"}, monkeypatch) == 2

    monkeypatch.setattr(
        hp, "HARNESS_NAME", hp._parse_harness_arg(["--harness", "claude", "--surface", "codex"])
    )
    monkeypatch.setattr(hp, "_HAS_CLI_HARNESS_FLAG", True)
    monkeypatch.setenv("FLOSS_HARNESS_NAME", "claude")
    assert invoke({**write_payload(target), "session_id": "s1"}, monkeypatch) == 2


def test_antigravity_2_capital_path_hook_event_and_native_decision(
    tmp_repo, monkeypatch, capsys
):
    pkg = tmp_repo / "packages"
    pkg.mkdir(parents=True, exist_ok=True)
    target = pkg / "agy2_mod.py"
    target.write_text("x = 1\n", encoding="utf-8")
    cp_dir = tmp_repo / ".tmp_cp"

    monkeypatch.delenv("FLOSS_AGENT_ID", raising=False)
    monkeypatch.setattr(hp, "HARNESS_NAME", "antigravity")
    monkeypatch.setattr(hp, "REPO_ROOT", tmp_repo)
    monkeypatch.setattr(hp, "EMIT_STDOUT_JSON", True)
    monkeypatch.setattr(hp, "PRE_WRITE_CHECKPOINT_DIR", cp_dir)
    assert cc.claim("path", str(target), "antigravity-agy2-1", 3600, tmp_repo)[0]

    allow_payload = {
        "hookEventName": "PreToolUse",
        "conversationId": "agy2-1",
        "toolCall": {
            "id": "call-agy-1",
            "name": "write_file",
            "args": {"Path": str(target), "Content": "x = 2\n", "Overwrite": True},
        },
    }
    assert invoke(allow_payload, monkeypatch) == 0
    allowed = json.loads(capsys.readouterr().out)
    assert allowed == {"decision": "allow"}

    cp_files = list(cp_dir.glob("*.json"))
    assert len(cp_files) == 1
    cp_data = json.loads(cp_files[0].read_text(encoding="utf-8"))
    assert cp_data["hook_event_name"] == "PreToolUse"
    assert cp_data["file_path"] == str(target)
    assert cp_data["session_id"] == "agy2-1"

    deny_payload = {
        "hookEventName": "PreToolUse",
        "conversationId": "agy2-2",
        "toolCall": {
            "id": "call-agy-2",
            "name": "edit_file",
            "args": {"Path": str(target), "Target": "x = 2", "Replacement": "x = 3"},
        },
    }
    assert invoke(deny_payload, monkeypatch) == 2
    denied = json.loads(capsys.readouterr().out)
    assert denied["decision"] == "deny"
    assert denied["holder"] == "antigravity-agy2-1"
    assert "reason" in denied
    assert "hookSpecificOutput" not in denied

    monkeypatch.setattr(hp, "HARNESS_NAME", "claude")
    assert invoke(write_payload(target), monkeypatch) == 2
    claude_denied = json.loads(capsys.readouterr().out)
    assert claude_denied["decision"] == "block"
    assert claude_denied["hookSpecificOutput"]["permissionDecision"] == "deny"


def test_surface_allowlist_rejects_unknown_surfaces_fail_closed(tmp_repo, monkeypatch):
    monkeypatch.delenv("FLOSS_AGENT_ID", raising=False)
    monkeypatch.setattr(hp, "HARNESS_NAME", None)
    monkeypatch.setattr(hp, "REPO_ROOT", tmp_repo)
    monkeypatch.setattr(hp, "EMIT_STDOUT_JSON", True)

    assert hp._parse_harness_arg(["--surface", "codexx"]) is None
    assert hp._parse_harness_arg(["--harness", "gemini-cli"]) is None
    assert hp.extract_agent_id({"session_id": "ok"}, harness="bogus") is None

    for args, harness_env in (
        (["--surface", "codexx"], "claude"),
        ([], "unknown"),
    ):
        sub_env = {k: v for k, v in hp._clean_git_env().items() if k != "FLOSS_AGENT_ID"}
        sub_env["FLOSS_HARNESS_NAME"] = harness_env
        proc = subprocess.run(
            [
                sys.executable,
                str(FLOSS_ROOT / "hooks" / "hook_pre_write.py"),
                "--stdout-json",
                *args,
            ],
            input=json.dumps({**write_payload(FLOSS_ROOT / "docs/x.md"), "session_id": "ok"}),
            text=True,
            capture_output=True,
            env=sub_env,
        )
        assert proc.returncode == 2
        assert json.loads(proc.stdout)["holder"] == "E_AGENT_ID_MISSING"


def test_grok_camelcase_search_replace_enforces_claims(tmp_repo, monkeypatch, capsys):
    monkeypatch.delenv("FLOSS_AGENT_ID", raising=False)
    monkeypatch.setattr(hp, "HARNESS_NAME", "grok")
    monkeypatch.setattr(hp, "REPO_ROOT", tmp_repo)
    monkeypatch.setattr(hp, "EMIT_STDOUT_JSON", True)
    (tmp_repo / "docs").mkdir(exist_ok=True)
    target = tmp_repo / "docs/grok.md"
    target.write_text("before\n", encoding="utf-8")
    assert cc.claim("path", str(target), "grok-g1", 3600, tmp_repo)[0]

    for path_key in ("file_path", "filePath", "path"):
        allow_payload = {
            "hookEventName": "pre_tool_use",
            "sessionId": "g1",
            "toolName": "search_replace",
            "toolInput": {
                path_key: str(target),
                "old_string": "before",
                "new_string": "after",
            },
        }
        assert invoke(allow_payload, monkeypatch) == 0
        assert json.loads(capsys.readouterr().out) == {}

    deny_payload = {
        "hookEventName": "pre_tool_use",
        "sessionId": "g2",
        "toolName": "search_replace",
        "toolInput": {
            "filePath": str(target),
            "oldString": "before",
            "newString": "after",
        },
    }
    assert invoke(deny_payload, monkeypatch) == 2
    denied = json.loads(capsys.readouterr().out)
    assert denied["holder"] == "grok-g1"
    assert denied["hookSpecificOutput"]["permissionDecision"] == "deny"


def test_apply_patch_enforces_claims_across_multi_file_and_relative_cwd(
    tmp_repo, monkeypatch, capsys
):
    monkeypatch.delenv("FLOSS_AGENT_ID", raising=False)
    monkeypatch.setattr(hp, "HARNESS_NAME", "codex")
    monkeypatch.setattr(hp, "REPO_ROOT", tmp_repo)
    monkeypatch.setattr(hp, "EMIT_STDOUT_JSON", True)
    (tmp_repo / "docs").mkdir(exist_ok=True)
    a = tmp_repo / "docs/a.md"
    b = tmp_repo / "docs/b.md"
    a.write_text("a\n", encoding="utf-8")
    assert cc.claim("path", str(b), "codex-c1", 3600, tmp_repo)[0]

    patch_text = (
        "*** Begin Patch\n"
        "*** Update File: docs/a.md\n"
        "@@\n-a\n+a2\n"
        "*** Add File: docs/b.md\n"
        "+b\n"
        "*** End Patch\n"
    )
    # Any claimed file in multi-file patch blocks contending session
    assert (
        invoke(
            {
                "hook_event_name": "PreToolUse",
                "session_id": "c2",
                "cwd": str(tmp_repo),
                "tool_name": "apply_patch",
                "tool_input": {"input": patch_text},
            },
            monkeypatch,
        )
        == 2
    )
    denied = json.loads(capsys.readouterr().out)
    assert denied["holder"] == "codex-c1"

    # Holder is allowed via both dict input and command-list payload forms
    for tool_input in ({"input": patch_text}, {"command": ["apply_patch", patch_text]}):
        assert (
            invoke(
                {
                    "hook_event_name": "PreToolUse",
                    "session_id": "c1",
                    "cwd": str(tmp_repo),
                    "tool_name": "apply_patch",
                    "tool_input": tool_input,
                },
                monkeypatch,
            )
            == 0
        )
        capsys.readouterr()

    # Patch touching only outside-FLOSS files is allowed even without agent id
    outside_dir = tmp_repo.parent / "unrelated-patch-dir"
    outside_dir.mkdir(exist_ok=True)
    assert (
        invoke(
            {
                "hook_event_name": "PreToolUse",
                "cwd": str(outside_dir),
                "tool_name": "apply_patch",
                "tool_input": {"input": "*** Begin Patch\n*** Add File: out.txt\n+x\n*** End Patch\n"},
            },
            monkeypatch,
        )
        == 0
    )
    capsys.readouterr()

    # Non-empty apply_patch with no parseable file headers fails closed
    assert (
        invoke(
            {
                "hook_event_name": "PreToolUse",
                "session_id": "c1",
                "cwd": str(tmp_repo),
                "tool_name": "apply_patch",
                "tool_input": {"input": "unparseable garbage patch"},
            },
            monkeypatch,
        )
        == 2
    )
    assert json.loads(capsys.readouterr().out)["holder"] == "E_BAD_PAYLOAD"
