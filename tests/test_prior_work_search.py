from __future__ import annotations

import importlib.util
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("pws", ROOT / "scripts" / "prior_work_search.py")
pws = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pws)


def _git(repo: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True)


def make_repo(tmp: Path) -> Path:
    repo = tmp / "repo"
    repo.mkdir()
    _git(repo, "init", "-q")
    _git(repo, "config", "user.email", "t@example.invalid")
    _git(repo, "config", "user.name", "t")
    (repo / "README.md").write_text("# Example repository for search\n", encoding="utf-8")
    (repo / "notes.md").write_text("the reminder spec lives here\n", encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "-q", "-m", "docs: add reminder spec notes")
    _git(repo, "branch", "feat/reminder-hook")
    return repo


def make_corpus(tmp: Path) -> Path:
    c = tmp / "corpus"
    (c / ".hidden").mkdir(parents=True)
    (c / "README.md").write_text("# Intake corpus readme\n", encoding="utf-8")
    (c / ".hidden" / "old-design.md").write_text("Reminder design draft\n", encoding="utf-8")
    (c / "big.md").write_text("reminder " * 10, encoding="utf-8")
    (c / "image.png").write_bytes(b"\x89PNG reminder")
    return c


def test_repo_finds_branch_commit_and_file(tmp_path):
    r = pws.search_repo(make_repo(tmp_path), ["reminder"], 10)
    assert r["control_found"] is True
    assert "feat/reminder-hook" in r["branch_hits"]
    assert any("reminder spec" in c for c in r["commit_hits"])
    assert "notes.md" in r["head_file_hits"]


def test_corpus_searches_hidden_dirs_and_reports_coverage(tmp_path):
    r = pws.search_corpus(make_corpus(tmp_path), ["reminder"], 10, max_bytes=50)
    assert r["control_found"] is True
    assert any("old-design.md" in h for h in r["hits"])
    assert r["skipped_too_large"] == 1 and r["skipped_not_text"] == 1


def test_nonsense_term_is_a_clean_negative_with_controls_passing(tmp_path):
    repo, corpus = make_repo(tmp_path), make_corpus(tmp_path)
    rc = pws.main(["zqxjv-not-a-term", "--repo", str(repo), "--corpus", str(corpus)])
    assert rc == 0


def test_root_without_control_fails_loudly(tmp_path):
    bare = tmp_path / "bare"
    bare.mkdir()
    (bare / "x.md").write_text("reminder\n", encoding="utf-8")
    rc = pws.main(["reminder", "--repo", str(make_repo(tmp_path)), "--corpus", str(bare)])
    assert rc == 2


def test_control_falls_back_to_agents_md(tmp_path):
    root = tmp_path / "ws"
    root.mkdir()
    (root / "AGENTS.md").write_text("# Shared operating core for agents\n", encoding="utf-8")
    assert pws.control_phrase(root) == "Shared operating core for agents"
    assert pws.control_phrase(tmp_path / "missing") is None


def test_searches_literal_term_beginning_with_hyphen(tmp_path):
    repo = make_repo(tmp_path)
    (repo / "notes.md").write_text("Status: -draft-marker\n", encoding="utf-8")
    _git(repo, "add", "notes.md")
    _git(repo, "commit", "-q", "-m", "docs: update notes")

    result = pws.search_repo(repo, ["-draft-marker"], 10)

    assert result["control_found"] is True
    assert result["head_file_hits"] == ["notes.md"]
