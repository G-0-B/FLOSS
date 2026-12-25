"""Delegated subagents write as `<parent>/<child>` (operator decision 2026-11-27).

A child process (Grok, OpenCode, Hermes or Codex started from a Claude Code
parent) inherits the parent's `FLOSS_AGENT_ID`. When its hook payload carries
its own session id, the child's name is `<parent>/<surface>-<child sid>`.

Claim matching (`coord_claim.holder_permits`):
  - a holder equal to the name, or a `/`-boundary prefix ancestor of it, does
    not block;
  - a holder whose last segment is the same session (`<surface>-<sid>`) does
    not block;
  - siblings block each other;
  - a child's claim DOES block its parent (a claim exists to stop concurrent
    writers, and the parent is one);
  - each `<known surface>-<sid>` segment compares by session id, so the two
    copies of the pre hook Grok may run (`--surface grok` and
    `--surface claude-code`) are one agent.
"""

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


hp = load("hook_pre_write_parent_child", "hooks/hook_pre_write.py")
cc = load("coord_claim_parent_child", "scripts/coord_claim.py")

PARENT = "claude-code-0parent0-0000-7000-8000-000000000001"
CHILD_SID = "01a1ffff-0000-7000-8000-00000000d0d0"
SIBLING_SID = "01a1ffff-0000-7000-8000-00000000eeee"
CHILD = f"{PARENT}/grok-{CHILD_SID}"
SIBLING = f"{PARENT}/grok-{SIBLING_SID}"


# --------------------------------------------------------------------------
# derive_agent_id
# --------------------------------------------------------------------------


def test_unset_parent_gives_plain_surface_session_name():
    assert cc.derive_agent_id("", "grok", CHILD_SID) == f"grok-{CHILD_SID}"
    assert cc.derive_agent_id(None, "grok", CHILD_SID) == f"grok-{CHILD_SID}"


def test_unset_parent_without_session_or_surface_is_none():
    assert cc.derive_agent_id("", "grok", "") is None
    assert cc.derive_agent_id("", None, CHILD_SID) is None


def test_inherited_parent_with_same_session_keeps_parent_name():
    # The parent itself: session-start named it `claude-<sid>`, its pre hook
    # runs with `--surface claude-code`. Same session id -> same agent.
    assert cc.derive_agent_id("claude-P1", "claude-code", "P1") == "claude-P1"
    assert cc.derive_agent_id(PARENT, "claude-code", PARENT.split("claude-code-", 1)[1]) == PARENT


def test_inherited_parent_with_different_child_session_nests():
    assert cc.derive_agent_id(PARENT, "grok", CHILD_SID) == CHILD
    assert cc.derive_agent_id("claude-P1", "codex", "C1") == "claude-P1/codex-C1"


def test_already_derived_child_is_not_nested_twice():
    # A child whose env already holds its derived name (session-start export)
    # and the Grok `--surface claude-code` copy of the hook both stay put.
    assert cc.derive_agent_id(CHILD, "grok", CHILD_SID) == CHILD
    assert cc.derive_agent_id(CHILD, "claude-code", CHILD_SID) == CHILD


def test_inherited_parent_without_payload_session_keeps_parent():
    assert cc.derive_agent_id(PARENT, "grok", "") == PARENT
    assert cc.derive_agent_id(PARENT, None, CHILD_SID) == PARENT


def test_operator_pinned_name_nests_child_session():
    assert cc.derive_agent_id("custom-alice", "claude", "s9") == "custom-alice/claude-s9"


def test_hermes_parent_session_id_nests_when_no_env_parent():
    assert cc.derive_agent_id("", "hermes", "C1", parent_sid="P1") == "hermes-P1/hermes-C1"
    assert cc.derive_agent_id("", "hermes", "C1", parent_sid="C1") == "hermes-C1"
    assert cc.derive_agent_id("", "hermes", "C1", parent_sid="bad id") == "hermes-C1"
    # The inherited env parent wins over the payload's parent_session_id.
    assert cc.derive_agent_id(PARENT, "hermes", "C1", parent_sid="P1") == f"{PARENT}/hermes-C1"


# --------------------------------------------------------------------------
# holder_permits
# --------------------------------------------------------------------------


def test_holder_equal_to_name_permits():
    assert cc.holder_permits(CHILD, CHILD)
    assert cc.holder_permits("alice", "alice")


def test_parent_holder_permits_child():
    assert cc.holder_permits(PARENT, CHILD)
    assert cc.holder_permits(PARENT, f"{CHILD}/codex-grandchild")


def test_sibling_holder_blocks():
    assert not cc.holder_permits(SIBLING, CHILD)
    assert not cc.holder_permits(CHILD, SIBLING)


def test_child_holder_blocks_parent():
    assert not cc.holder_permits(CHILD, PARENT)


def test_ancestor_match_is_segment_bounded_not_string_prefix():
    assert not cc.holder_permits("claude-P", "claude-PX/grok-C")
    assert not cc.holder_permits("alice", "alice2")


def test_surface_alias_on_same_session_permits():
    assert cc.holder_permits(f"grok-{CHILD_SID}", f"claude-code-{CHILD_SID}")
    assert cc.holder_permits("claude-P1", "claude-code-P1/grok-C1")
    assert not cc.holder_permits(f"grok-{CHILD_SID}", f"claude-code-{SIBLING_SID}")


def test_same_session_leaf_permits_whatever_the_qualification():
    # A claim the child took under its plain name (no inherited parent at
    # claim time) is still its own claim once it writes as `<parent>/grok-<sid>`.
    assert cc.holder_permits(f"grok-{CHILD_SID}", CHILD)
    assert cc.holder_permits(CHILD, f"grok-{CHILD_SID}")
    assert cc.holder_permits(f"claude-code-{CHILD_SID}", CHILD)
    # Only a session-id leaf qualifies; a pinned name must match exactly or
    # as an ancestor.
    assert not cc.holder_permits("lane-x", "other/lane-x")
    assert not cc.holder_permits(f"grok-{SIBLING_SID}", CHILD)


def test_unrelated_holder_blocks():
    assert not cc.holder_permits("someone-else", CHILD)
    assert not cc.holder_permits("", CHILD)


# --------------------------------------------------------------------------
# coord_claim CLI default holder (a Grok child claiming from its shell)
# --------------------------------------------------------------------------


def test_default_holder_nests_grok_child_under_inherited_parent(monkeypatch):
    monkeypatch.setenv("FLOSS_AGENT_ID", PARENT)
    monkeypatch.setenv("GROK_SESSION_ID", CHILD_SID)
    assert cc.resolve_default_holder() == CHILD
    monkeypatch.setenv("FLOSS_AGENT_ID", CHILD)
    assert cc.resolve_default_holder() == CHILD
    monkeypatch.delenv("GROK_SESSION_ID", raising=False)
    monkeypatch.setenv("FLOSS_AGENT_ID", PARENT)
    assert cc.resolve_default_holder() == PARENT


# --------------------------------------------------------------------------
# hook_pre_write end to end (Grok-shaped payloads)
# --------------------------------------------------------------------------


@pytest.fixture
def tmp_repo(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    for args in (
        ["init", "-b", "main", str(repo)],
        ["-C", str(repo), "config", "user.email", "t@t"],
        ["-C", str(repo), "config", "user.name", "t"],
        ["-C", str(repo), "commit", "--allow-empty", "-m", "init"],
    ):
        subprocess.run(["git", *args], check=True, capture_output=True)
    return repo


def grok_payload(target: Path, sid: str) -> dict:
    return {
        "toolName": "search_replace",
        "toolInput": {"file_path": str(target), "old_string": "a", "new_string": "b"},
        "sessionId": sid,
    }


def run_hook(payload, surface, monkeypatch, capsys):
    monkeypatch.setattr(hp, "HARNESS_NAME", surface)
    monkeypatch.setattr(hp.sys, "stdin", io.StringIO(json.dumps(payload)))
    rc = hp.main()
    out = capsys.readouterr().out
    return rc, (json.loads(out) if out.strip() else {})


@pytest.fixture
def hook_env(tmp_repo, monkeypatch):
    monkeypatch.setattr(hp, "REPO_ROOT", tmp_repo)
    monkeypatch.setattr(hp, "EMIT_STDOUT_JSON", True)
    monkeypatch.delenv("FLOSS_HARNESS_NAME", raising=False)
    target = tmp_repo / "docs" / "dryrun.txt"
    target.parent.mkdir()
    target.write_text("a\n", encoding="utf-8")
    return tmp_repo, target


def test_hook_extract_agent_id_grok_child_under_inherited_parent(monkeypatch, hook_env):
    _, target = hook_env
    monkeypatch.setenv("FLOSS_AGENT_ID", PARENT)
    payload = grok_payload(target, CHILD_SID)
    assert hp.extract_agent_id(payload, harness="grok") == CHILD
    assert hp.extract_agent_id(payload, harness="claude-code") == f"{PARENT}/claude-code-{CHILD_SID}"


def test_hook_extract_agent_id_reads_hermes_parent_session_id(monkeypatch, hook_env):
    monkeypatch.delenv("FLOSS_AGENT_ID", raising=False)
    payload = {"tool_name": "patch", "session_id": "C1", "parent_session_id": "P1"}
    assert hp.extract_agent_id(payload, harness="hermes") == "hermes-P1/hermes-C1"


@pytest.mark.parametrize("surface", ["grok", "claude-code"])
def test_hook_child_not_blocked_by_parent_or_own_claim(surface, monkeypatch, capsys, hook_env):
    repo, target = hook_env
    monkeypatch.setenv("FLOSS_AGENT_ID", PARENT)
    for holder in (PARENT, CHILD):
        assert cc.claim("path", str(target), holder, 3600, repo)[0]
        rc, _ = run_hook(grok_payload(target, CHILD_SID), surface, monkeypatch, capsys)
        assert rc == 0, (surface, holder)
        assert cc.release("path", str(target), holder, repo)


@pytest.mark.parametrize("surface", ["grok", "claude-code"])
def test_hook_sibling_and_unrelated_claims_block_child(surface, monkeypatch, capsys, hook_env):
    repo, target = hook_env
    monkeypatch.setenv("FLOSS_AGENT_ID", PARENT)
    for holder in (SIBLING, "someone-else"):
        assert cc.claim("path", str(target), holder, 3600, repo)[0]
        rc, out = run_hook(grok_payload(target, CHILD_SID), surface, monkeypatch, capsys)
        assert rc == 2, (surface, holder)
        assert out["holder"] == holder
        assert cc.release("path", str(target), holder, repo)


def test_hook_child_claim_blocks_parent(monkeypatch, capsys, hook_env):
    repo, target = hook_env
    monkeypatch.setenv("FLOSS_AGENT_ID", PARENT)
    assert cc.claim("path", str(target), CHILD, 3600, repo)[0]
    parent_sid = PARENT.split("claude-code-", 1)[1]
    parent_payload = {
        "tool_name": "Edit",
        "tool_input": {"file_path": str(target)},
        "session_id": parent_sid,
    }
    rc, out = run_hook(parent_payload, "claude-code", monkeypatch, capsys)
    assert rc == 2
    assert out["holder"] == CHILD


@pytest.mark.parametrize("surface", ["grok", "claude-code"])
def test_hook_unset_parent_grok_dual_surface_is_one_agent(surface, monkeypatch, capsys, hook_env):
    repo, target = hook_env
    monkeypatch.delenv("FLOSS_AGENT_ID", raising=False)
    for holder in (f"grok-{CHILD_SID}", f"claude-code-{CHILD_SID}"):
        assert cc.claim("path", str(target), holder, 3600, repo)[0]
        rc, _ = run_hook(grok_payload(target, CHILD_SID), surface, monkeypatch, capsys)
        assert rc == 0, (surface, holder)
        assert cc.release("path", str(target), holder, repo)
    assert cc.claim("path", str(target), f"grok-{SIBLING_SID}", 3600, repo)[0]
    rc, out = run_hook(grok_payload(target, CHILD_SID), surface, monkeypatch, capsys)
    assert rc == 2 and out["holder"] == f"grok-{SIBLING_SID}"


# --------------------------------------------------------------------------
# session_start_inject: a child Claude/Codex session names itself the same way
# --------------------------------------------------------------------------


def test_session_start_nests_child_under_inherited_parent(monkeypatch):
    ss = load("session_start_parent_child", "hooks/session_start_inject.py")
    monkeypatch.delenv("FLOSS_HARNESS_NAME", raising=False)
    monkeypatch.setenv("FLOSS_AGENT_ID", "claude-P1")
    assert ss.resolve_session_agent_id({"session_id": "C1"}, harness="claude") == "claude-P1/claude-C1"
    assert ss.resolve_session_agent_id({"session_id": "P1"}, harness="claude") == "claude-P1"
    assert ss.resolve_session_agent_id({}, harness="claude") == "claude-P1"
    assert ss._SAFE_AGENT_ID_RE.fullmatch("claude-P1/claude-C1")


# --------------------------------------------------------------------------
# A parent drops its children's claims (operator, 2026-12-04)
#
# `may_drop_claim(actor, holder)`: the actor is the holder, an ancestor of it,
# or the same session. A child cannot drop its parent's claim, and siblings
# cannot drop each other's. `release` and `force_drop` both use it; a drop by
# an ancestor is written to the audit log.
# --------------------------------------------------------------------------


def test_may_drop_claim_parent_over_child_only():
    assert cc.may_drop_claim(PARENT, CHILD)
    assert cc.may_drop_claim(PARENT, f"{CHILD}/codex-grandchild")
    assert cc.may_drop_claim(CHILD, CHILD)
    assert not cc.may_drop_claim(CHILD, PARENT)
    assert not cc.may_drop_claim(SIBLING, CHILD)
    assert not cc.may_drop_claim("someone-else", CHILD)
    assert not cc.may_drop_claim("", CHILD)


def test_parent_releases_child_claim_and_it_is_audited(tmp_repo, tmp_path, monkeypatch):
    audit_log = tmp_path / "claims.jsonl"
    monkeypatch.setattr(cc, "AUDIT_LOG", audit_log)
    target = tmp_repo / "docs" / "child.md"
    assert cc.claim("path", str(target), CHILD, 3600, tmp_repo)[0]
    assert cc.release("path", str(target), PARENT, tmp_repo) is True
    assert cc.current_holder("path", str(target), tmp_repo) is None
    rows = [json.loads(line) for line in audit_log.read_text(encoding="utf-8").splitlines()]
    assert rows[-1]["event"] == "release_by_ancestor"
    assert rows[-1]["old_holder"] == CHILD and rows[-1]["actor"] == PARENT


def test_own_release_is_not_audited_as_ancestor(tmp_repo, tmp_path, monkeypatch):
    audit_log = tmp_path / "claims.jsonl"
    monkeypatch.setattr(cc, "AUDIT_LOG", audit_log)
    target = tmp_repo / "docs" / "own.md"
    assert cc.claim("path", str(target), CHILD, 3600, tmp_repo)[0]
    assert cc.release("path", str(target), CHILD, tmp_repo) is True
    assert not audit_log.exists()


@pytest.mark.parametrize("actor,holder", [(CHILD, PARENT), (SIBLING, CHILD), ("someone-else", CHILD)])
def test_non_ancestor_cannot_release(actor, holder, tmp_repo):
    target = tmp_repo / "docs" / "kept.md"
    assert cc.claim("path", str(target), holder, 3600, tmp_repo)[0]
    assert cc.release("path", str(target), actor, tmp_repo) is False
    assert cc.current_holder("path", str(target), tmp_repo) == holder


def test_parent_force_drops_live_child_claim(tmp_repo, tmp_path, monkeypatch):
    audit_log = tmp_path / "claims.jsonl"
    monkeypatch.setattr(cc, "AUDIT_LOG", audit_log)
    monkeypatch.delenv("FLOSS_CLAIM_FORCE_LIST", raising=False)
    target = tmp_repo / "docs" / "fd.md"
    assert cc.claim("path", str(target), CHILD, 3600, tmp_repo)[0]
    assert cc.force_drop("path", str(target), actor=SIBLING, force=True, repo_root=tmp_repo) is False
    assert cc.force_drop("path", str(target), actor=CHILD.split("/", 1)[1], force=True, repo_root=tmp_repo) is True
    assert cc.claim("path", str(target), CHILD, 3600, tmp_repo)[0]
    assert cc.force_drop("path", str(target), actor=PARENT, force=True, repo_root=tmp_repo) is True
    assert cc.current_holder("path", str(target), tmp_repo) is None
    assert cc.claim("path", str(target), PARENT, 3600, tmp_repo)[0]
    assert cc.force_drop("path", str(target), actor=CHILD, force=True, repo_root=tmp_repo) is False
    assert cc.current_holder("path", str(target), tmp_repo) == PARENT


def test_parent_release_via_cli(tmp_repo, monkeypatch, capsys):
    target = tmp_repo / "docs" / "cli.md"
    assert cc.claim("path", str(target), CHILD, 3600, tmp_repo)[0]
    monkeypatch.setenv("FLOSS_AGENT_ID", PARENT)
    monkeypatch.delenv("GROK_SESSION_ID", raising=False)
    monkeypatch.setattr(cc, "AUDIT_LOG", tmp_repo.parent / "claims.jsonl")
    assert cc.main(["--repo-root", str(tmp_repo), "release", "path", str(target)]) == 0
    assert json.loads(capsys.readouterr().out) == {"ok": True}
    assert cc.current_holder("path", str(target), tmp_repo) is None
