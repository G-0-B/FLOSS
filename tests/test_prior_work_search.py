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


def test_an_unfinished_corpus_names_what_it_did_not_reach(tmp_path, monkeypatch, capsys):
    """Observation 0118: a search cut off by time printed nothing, which read as no prior work."""
    import os

    (tmp_path / "README.md").write_text("The control phrase\n", encoding="utf-8")
    for age, name in enumerate(["newest", "older", "oldest"]):
        (tmp_path / name).mkdir()
        (tmp_path / name / "a.md").write_text("needle", encoding="utf-8")
        os.utime(tmp_path / name, (1_000_000 - age, 1_000_000 - age))
    clock = iter([0, 1, 1, 2, 2, *[99] * 9])   # start; the top and README; newest and its a.md; then out of time
    monkeypatch.setattr(pws.time, "monotonic", lambda: next(clock))
    monkeypatch.setattr(pws, "search_repo", lambda *a: {"root": "r", "kind": "git", "error": "none", "control_found": True})
    code = pws.main(["needle", "--corpus", str(tmp_path), "--seconds", "10"])
    out = capsys.readouterr().out
    assert code == 3 and "CONTROL ok" in out
    assert str(tmp_path / "newest" / "a.md") in out
    assert "NOT FINISHED, 2 folder(s) not fully searched: older, oldest" in out


def test_a_folder_or_file_that_cannot_be_read_is_named(tmp_path, monkeypatch, capsys):
    (tmp_path / "README.md").write_text("The control phrase\n", encoding="utf-8")
    (tmp_path / "open").mkdir()
    (tmp_path / "open" / "locked.md").write_text("needle", encoding="utf-8")
    real_walk, real_read = pws.os.walk, Path.read_text

    def walk(top, onerror=None):
        yield from real_walk(top)
        if Path(top).name == "open":
            onerror(PermissionError(13, "denied", str(tmp_path / "open" / "private")))

    def read(self, *a, **k):
        if self.name == "locked.md":
            raise PermissionError(13, "denied", str(self))
        return real_read(self, *a, **k)

    monkeypatch.setattr(pws.os, "walk", walk)
    monkeypatch.setattr(Path, "read_text", read)
    monkeypatch.setattr(pws, "search_repo", lambda *a: {"root": "r", "kind": "git", "error": "none", "control_found": True})
    assert pws.main(["needle", "--corpus", str(tmp_path)]) == 3
    out = capsys.readouterr().out
    assert f"NOT READABLE: {tmp_path / 'open' / 'locked.md'}" in out and f"NOT READABLE: {tmp_path / 'open' / 'private'}" in out


def test_a_usage_error_is_not_mistaken_for_a_failed_control(capsys):
    assert pws.main([]) == 1
    assert pws.main(["x", "--seconds", "soon"]) == 1


def test_a_git_call_that_hangs_is_reported(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(pws, "GIT_SECONDS", 0)
    repo = make_repo(tmp_path)
    code = pws.main(["reminder", "--repo", str(repo), "--corpus", str(make_corpus(tmp_path))])
    assert code == 2 and "CUT OFF after" in capsys.readouterr().out
