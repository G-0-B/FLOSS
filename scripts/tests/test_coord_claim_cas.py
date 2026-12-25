"""Unit and concurrency tests for scripts/coord_claim.py (coordination-v1 Task 3)."""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from datetime import datetime, timedelta, timezone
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


cc = load("coord_claim_under_test", "scripts/coord_claim.py")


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


def test_claim_default_holder_missing_env_fails_closed(tmp_repo, monkeypatch):
    monkeypatch.delenv("FLOSS_AGENT_ID", raising=False)
    assert cc.claim("path", "docs/x.md", None, 60, tmp_repo) == (False, "E_AGENT_ID_MISSING")


def test_release_and_is_expired_on_missing_or_corrupt_are_false_not_stealable(tmp_repo):
    assert cc.release("path", "docs/absent.md", "alice", tmp_repo) is False
    assert cc.is_expired("path", "docs/absent.md", tmp_repo) is False
    ref = cc.claim_ref("path", "docs/corrupt.md", tmp_repo)
    bad = cc._run("hash-object", "-w", "--stdin", repo_root=tmp_repo, input="{nope")
    cc._run("update-ref", ref, bad.stdout.strip(), cc.ZERO, repo_root=tmp_repo)
    assert cc.release("path", "docs/corrupt.md", "alice", tmp_repo) is False
    assert cc.is_expired("path", "docs/corrupt.md", tmp_repo) is False


def test_create_is_exclusive_and_release_is_holder_only(tmp_repo):
    raw = "docs/specs/spec-registry.json"
    assert cc.claim("path", raw, "alice", 60, tmp_repo)[0]
    assert cc.claim("path", raw, "bob", 60, tmp_repo) == (False, "alice")
    assert not cc.release("path", raw, "bob", tmp_repo)
    assert cc.release("path", raw, "alice", tmp_repo)


@pytest.mark.parametrize(
    "raw",
    [
        "docs/specs/spec-registry.json",
        "scripts/foo.lock",
        "docs/a b.md",
        "docs/x..y.md",
    ],
)
def test_encoded_path_refs_pass_git_authority(raw, tmp_repo):
    ref = cc.claim_ref("path", raw, tmp_repo)
    assert cc._run("check-ref-format", ref, repo_root=tmp_repo).returncode == 0


def test_encoding_is_injective_and_encodes_dot_and_percent(tmp_repo):
    raw = ["scripts/foo.lock", "scripts/foo%2Elock", "docs/x..y.md", "docs/x.y.md"]
    encoded = [cc.encode_claim_id("path", p, tmp_repo) for p in raw]
    assert len(encoded) == len(set(encoded))
    assert "%2E" in encoded[0] and "%25" in encoded[1]


def test_outside_repo_path_is_illegal_not_conflict(tmp_repo):
    outside_path = tmp_repo.parent / "other" / "foo.py"
    assert cc.claim("path", str(outside_path), "alice", 60, tmp_repo) == (False, "E_ILLEGAL_ID")


def test_windows_reserved_names_are_illegal_not_conflict(tmp_repo):
    assert cc.claim("branch", "aux", "alice", 60, tmp_repo) == (False, "E_ILLEGAL_ID")
    assert cc.claim("path", "docs/con", "alice", 60, tmp_repo) == (False, "E_ILLEGAL_ID")
    assert cc.claim("path", "docs/con.md", "alice", 60, tmp_repo)[0]
    assert cc.claim("path", "docs/console.md", "alice", 60, tmp_repo)[0]


def test_malformed_blob_is_data_error_not_absent(tmp_repo):
    ref = cc.claim_ref("path", "docs/corrupt.md", tmp_repo)
    bad = cc._run("hash-object", "-w", "--stdin", repo_root=tmp_repo, input="{nope")
    cc._run("update-ref", ref, bad.stdout.strip(), cc.ZERO, repo_root=tmp_repo)
    assert cc.claim("path", "docs/corrupt.md", "bob", 60, tmp_repo) == (False, "E_CLAIM_DATA")


def test_force_drop_corrupt_blob_denied_and_audited(tmp_repo, tmp_path, monkeypatch):
    audit_log = tmp_path / "claims.jsonl"
    monkeypatch.setattr(cc, "AUDIT_LOG", audit_log)
    ref = cc.claim_ref("path", "docs/corrupt.md", tmp_repo)
    bad = cc._run("hash-object", "-w", "--stdin", repo_root=tmp_repo, input="{nope")
    cc._run("update-ref", ref, bad.stdout.strip(), cc.ZERO, repo_root=tmp_repo)
    assert cc.force_drop("path", "docs/corrupt.md", actor="bob", force=True, repo_root=tmp_repo) is False
    assert cc.audit_log_contains("docs/corrupt.md", "E_CLAIM_DATA", audit_log)


def test_lock_contention_retries_update_ref(tmp_repo, monkeypatch):
    real = cc._run
    n = {"update": 0}

    def scripted(*a, **k):
        if a and a[0] == "update-ref":
            n["update"] += 1
            if n["update"] <= 2:
                return subprocess.CompletedProcess(
                    a, 128, "", "fatal: Unable to create '.git/refs.lock': File exists"
                )
        return real(*a, **k)

    monkeypatch.setattr(cc, "_run", scripted)
    assert cc.claim("path", "docs/retry.md", "alice", 60, tmp_repo)[0]
    assert n["update"] == 3


def test_8way_cas_same_expected_old(tmp_repo):
    results = cc.race_claim("branch", "race-8", "racer", 60, 8, tmp_repo)
    assert sum(1 for ok, _ in results if ok) == 1


def test_unauthorized_force_true_is_denied_and_audited(tmp_repo, tmp_path, monkeypatch):
    audit_log = tmp_path / "claims.jsonl"
    monkeypatch.setattr(cc, "AUDIT_LOG", audit_log)
    monkeypatch.delenv("FLOSS_CLAIM_FORCE_LIST", raising=False)
    assert cc.claim("path", "docs/live.md", "alice", 3600, tmp_repo)[0]
    assert not cc.force_drop("path", "docs/live.md", actor="mallory", force=True, repo_root=tmp_repo)
    assert cc.current_holder("path", "docs/live.md", tmp_repo) == "alice"
    assert cc.audit_log_contains("docs/live.md", "force_drop_denied", audit_log)


def test_authorized_force_list_allows_non_holder_before_2x_ttl(tmp_repo, tmp_path, monkeypatch):
    audit_log = tmp_path / "claims.jsonl"
    monkeypatch.setattr(cc, "AUDIT_LOG", audit_log)
    monkeypatch.setenv("FLOSS_CLAIM_FORCE_LIST", " op ,,root ")
    assert cc.force_list() == ["op", "root"]
    assert cc.claim("path", "docs/live.md", "alice", 3600, tmp_repo)[0]
    assert cc.force_drop("path", "docs/live.md", actor="op", force=True, repo_root=tmp_repo)
    assert cc.current_holder("path", "docs/live.md", tmp_repo) is None


def test_stale_reclaimer_cannot_delete_concurrent_refresh(tmp_repo, monkeypatch):
    now = [datetime(2026, 9, 3, tzinfo=timezone.utc)]
    monkeypatch.setattr(cc, "_utc_now", lambda: now[0])
    assert cc.claim("path", "docs/live.md", "alice", 10, tmp_repo)[0]
    stale_sha = cc.current_sha("path", "docs/live.md", tmp_repo)
    now[0] += timedelta(seconds=21)
    assert cc.claim("path", "docs/live.md", "alice", 10, tmp_repo)[0]
    assert not cc.force_drop("path", "docs/live.md", actor="bob", expected_sha=stale_sha, repo_root=tmp_repo)
    assert cc.current_holder("path", "docs/live.md", tmp_repo) == "alice"


def test_reclaim_only_after_2x_ttl_is_audited(tmp_repo, tmp_path, monkeypatch):
    now = [datetime(2026, 9, 3, tzinfo=timezone.utc)]
    audit_log = tmp_path / "claims.jsonl"
    monkeypatch.setattr(cc, "_utc_now", lambda: now[0])
    monkeypatch.setattr(cc, "AUDIT_LOG", audit_log)
    assert cc.claim("path", "docs/stale.md", "alice", 10, tmp_repo)[0]
    now[0] += timedelta(seconds=11)
    assert cc.is_expired("path", "docs/stale.md", tmp_repo)
    assert cc.claim("path", "docs/stale.md", "bob", 10, tmp_repo) == (False, "alice")
    now[0] += timedelta(seconds=10)
    assert cc.claim("path", "docs/stale.md", "bob", 10, tmp_repo)[0]
    assert cc.audit_log_contains("docs/stale.md", "force_drop", audit_log)


def test_default_ttls_and_cli_smoke(tmp_repo):
    assert cc.DEFAULT_TTLS == {"path": 3600, "branch": 14400, "worktree": 14400}
    assert cc.main(["--repo-root", str(tmp_repo), "claim", "path", "docs/cli.md", "--holder", "cli-user"]) == 0
    assert cc.main(["--repo-root", str(tmp_repo), "list"]) == 0
    assert cc.main(["--repo-root", str(tmp_repo), "release", "path", "docs/cli.md", "--holder", "cli-user"]) == 0


@pytest.mark.parametrize("bad_ttl", [0, -5, True, False, "60"])
def test_non_positive_or_bool_ttl_rejected_before_writing_blob(tmp_repo, bad_ttl):
    assert cc.claim("path", "docs/badttl.md", "alice", bad_ttl, tmp_repo) == (False, "E_ILLEGAL_TTL")
    assert cc.current_sha("path", "docs/badttl.md", tmp_repo) is None

