"""scripts/lint_repo_links.py: links that leave the repository (observation 0091)."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
import lint_repo_links as L  # noqa: E402

HOLDS = L.holder(["docs/research/a.md", "docs/research/b.md", "README.md", "scripts/x.py"])


def kinds(text, rel="docs/research/a.md"):
    return [(f.kind, f.target) for f in L.check_text(text, rel, HOLDS)]


def test_escape_and_missing_are_found():
    text = "[p](../../../_reuse_probes/v1/REPORT.md)\n[m](nope.md)\n[ok](b.md)\n[up](../../README.md)\n"
    assert kinds(text) == [("escape", "../../../_reuse_probes/v1/REPORT.md"), ("missing", "nope.md")]


@pytest.mark.parametrize("text", [
    "[web](https://example.org/x) [mail](mailto:a@b.c) [anchor](#top)",
    "[abs](C:/~shit/FLOSS/x.md) [root](/etc/x)",
    "`[c](../../../x.md)`",
    "```md\n[c](../../../x.md)\n```",
    "[line](../../scripts/x.py:12) [range](b.md#L3-L9) [dir](../research/)",
    "[spaced](<b.md>)",
])
def test_not_findings(text):
    assert kinds(text) == []


def test_line_numbers_survive_fences():
    text = "intro\n```\n[x](../../../a.md)\n```\n[y](../../../b.md)\n"
    (f,) = L.check_text(text, "docs/research/a.md", HOLDS)
    assert (f.line, f.kind) == (5, "escape")


def _repo(tmp_path):
    repo = tmp_path / "r"
    repo.mkdir()
    for args in (["init", "-b", "main"], ["config", "user.email", "t@t"], ["config", "user.name", "t"]):
        subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True)
    return repo


def test_staged_reads_the_index_and_flags_untracked_targets(tmp_path):
    repo = _repo(tmp_path)
    (repo / "a.md").write_text("[t](tracked.md) [u](untracked.md) [e](../outside.md)\n", encoding="utf-8")
    (repo / "tracked.md").write_text("t\n", encoding="utf-8")
    (repo / "untracked.md").write_text("u\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(repo), "add", "a.md", "tracked.md"], check=True, capture_output=True)
    found = {(f.kind, f.target) for f in L.lint_staged(repo)}
    assert found == {("missing", "untracked.md"), ("escape", "../outside.md")}


def test_cli_exit_codes(tmp_path):
    repo = _repo(tmp_path)
    (repo / "a.md").write_text("[e](../x.md)\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(repo), "add", "a.md"], check=True, capture_output=True)
    cli = [sys.executable, "-I", str(SCRIPTS / "lint_repo_links.py"), "--repo", str(repo)]
    p = subprocess.run(cli + ["--staged"], capture_output=True, text=True)
    assert p.returncode == 1 and "a.md:1: escape: ../x.md" in p.stdout
    (repo / "a.md").write_text("fixed\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(repo), "add", "a.md"], check=True, capture_output=True)
    assert subprocess.run(cli + ["--staged"], capture_output=True).returncode == 0


def test_lint_staged_outside_a_repo_is_empty(tmp_path):
    assert L.lint_staged(tmp_path) == []
