"""scripts/lint_repo_links.py: links that leave the repository (observation 0091).

Lychee finds the links, Git says what the repository holds. The tests need the program; CI
installs it, so there a missing program is a failure and not a skip.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
import lint_repo_links as L  # noqa: E402

CLI = [sys.executable, "-I", str(SCRIPTS / "lint_repo_links.py")]
needs_lychee = pytest.mark.skipif(L.find_lychee() is None and not os.environ.get("CI"), reason="Lychee is not installed")


def git(repo, *args):
    subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True)


@pytest.fixture
def repo(tmp_path):
    root = tmp_path / "r"
    root.mkdir()
    for args in (["init", "-b", "main"], ["config", "user.email", "t@t"], ["config", "user.name", "t"]):
        git(root, *args)
    for name in ("docs/research/b.md", "docs/with space.md", "README.md", "scripts/x.py", ".hidden/n.md"):
        put(root, name, "x\n")
    git(root, "add", "-A")
    return root


def put(root, name, text):
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


def kinds(repo, text, name="docs/research/a.md"):
    put(repo, name, text)
    git(repo, "add", "-A")
    return sorted((f.kind, f.target) for f in L.lint_staged(repo) if f.path == name)


@needs_lychee
def test_escape_and_missing_are_found(repo):
    text = "[p](../../../_reuse_probes/v1/REPORT.md)\n[m](nope.md)\n[ok](b.md)\n[up](../../README.md)\n"
    assert kinds(repo, text) == [("escape", "../../../_reuse_probes/v1/REPORT.md"), ("missing", "nope.md")]


@needs_lychee
@pytest.mark.parametrize("text", [
    "[web](https://example.org/x) [mail](mailto:a@b.c) [anchor](#top)",
    "[abs](C:/~shit/FLOSS/x.md) [root](/etc/x) [file](file:///path/to/x)",
    "`[c](../../../x.md)`",
    "```md\n[c](../../../x.md)\n```",
    "[line](../../scripts/x.py:12) [lines](../../scripts/x.py:12-14) [range](b.md#L3-L9) [dir](../research/) [repo](../..)",
    "[angle](<b.md>) [escaped](../with%20space.md) [hidden](../../.hidden/n.md)",
])
def test_not_findings(repo, text):
    assert kinds(repo, text) == []


@needs_lychee
def test_links_our_own_pattern_did_not_see(repo):
    text = "[![badge](https://x.org/a.svg)](LICENSE)\n<a href=\"html.md\">x</a>\n[r]\n\n[r]: ref.md\n"
    assert kinds(repo, text) == [("missing", "LICENSE"), ("missing", "html.md"), ("missing", "ref.md")]


@needs_lychee
def test_capitals_count_as_in_git_also_on_windows(repo):
    assert kinds(repo, "[b](B.MD)\n") == [("missing", "B.MD")]


@needs_lychee
def test_an_address_nobody_can_read_is_reported(repo):
    ((kind, target),) = kinds(repo, "[x](https://replika.com\ue201)\n")
    assert kind == "unreadable" and "\ue201" in target   # the message shows the character nobody can see


@needs_lychee
def test_a_name_that_starts_with_a_hash_is_read(repo):
    """Lychee takes a line that starts with # for a comment."""
    assert kinds(repo, "[x](nope.md)\n", name="#draft.md") == [("missing", "nope.md")]


@needs_lychee
def test_a_file_that_is_not_utf8_is_read(repo):
    """Lychee skips such a file with a warning only."""
    (repo / "a.md").write_bytes(b"\xff [x](nope.md)\n")
    git(repo, "add", "-A")
    assert [(f.kind, f.target) for f in L.lint_staged(repo)] == [("missing", "nope.md")]


@needs_lychee
@pytest.mark.parametrize("link", ["%2e%2e/%2E./y.md", "../../x/../../../x/../../../y.md"])
def test_an_escape_is_found_however_it_climbs(repo, link):
    assert [kind for kind, _ in kinds(repo, f"[x]({link})\n", name="top.md")] == ["escape"]


@needs_lychee
def test_line_numbers_survive_fences(repo):
    put(repo, "docs/a.md", "intro\n```\n[x](../../a.md)\n```\n[y](../../b.md)\n")
    git(repo, "add", "-A")
    (f,) = L.lint_staged(repo)
    assert (f.path, f.line, f.kind) == ("docs/a.md", 5, "escape")


@needs_lychee
def test_staged_reads_the_index_and_flags_untracked_targets(repo):
    put(repo, "a.md", "[t](README.md) [u](untracked.md) [e](../outside.md)\n")
    git(repo, "add", "a.md")
    put(repo, "a.md", "fixed on disk only\n")
    put(repo, "untracked.md", "u\n")
    put(repo.parent, "outside.md", "exists here\n")
    assert {(f.kind, f.target) for f in L.lint_staged(repo)} == {("missing", "untracked.md"), ("escape", "../outside.md")}


@needs_lychee
def test_cli_exit_codes_and_the_three_ways_to_choose_files(repo):
    put(repo, "a.md", "[e](../x.md)\n")
    git(repo, "add", "a.md")
    for choice in (["--staged"], ["--all"], [str(repo / "a.md")]):
        p = subprocess.run([*CLI, "--repo", str(repo), *choice], capture_output=True, text=True)
        assert p.returncode == 1 and "a.md:1: escape: ../x.md" in p.stdout, (choice, p.stdout, p.stderr)
    put(repo, "a.md", "fixed\n")
    git(repo, "add", "a.md")
    assert subprocess.run([*CLI, "--repo", str(repo), "--staged"], capture_output=True).returncode == 0


def test_without_lychee_it_says_not_checked_and_never_no_findings(repo, monkeypatch):
    put(repo, "a.md", "[e](../x.md)\n")
    git(repo, "add", "a.md")
    monkeypatch.setenv("FLOSS_LYCHEE", str(repo / "no-such-program"))
    with pytest.raises(L.NotChecked, match="Lychee"):
        L.lint_staged(repo)
    p = subprocess.run([*CLI, "--repo", str(repo), "--staged"], capture_output=True, text=True)
    assert p.returncode == 3 and "NOT CHECKED" in p.stderr and "0 finding" not in p.stderr


def test_a_lychee_that_fails_is_not_checked(repo, monkeypatch):
    put(repo, "a.md", "[e](../x.md)\n")
    git(repo, "add", "a.md")
    monkeypatch.setattr(L, "find_lychee", lambda: Path(sys.executable))   # answers with an error, not JSON
    with pytest.raises(L.NotChecked):
        L.lint_staged(repo)


@needs_lychee
def test_a_link_can_climb_as_far_as_it_likes(repo):
    far = "../" * 30 + "outside.md"
    ((kind, target),) = kinds(repo, f"[x]({far})\n")
    assert kind == "escape" and target.endswith("outside.md")


@needs_lychee
def test_a_question_mark_after_a_file_is_not_part_of_its_name(repo):
    assert kinds(repo, "[a](b.md?plain=1) [b](b.md?plain=1#L3) [c](nope.md?raw=true)\n") == [("missing", "nope.md")]


@pytest.mark.parametrize("step", ["diff", "ls-files", "checkout-index"])
def test_a_git_call_that_fails_is_not_checked(repo, monkeypatch, step):
    put(repo, "a.md", "[e](../x.md)\n")
    git(repo, "add", "a.md")
    real = L._git

    def broken(where, *args, **kwargs):
        if args[0] == step:
            raise RuntimeError("index file corrupt")
        return real(where, *args, **kwargs)

    monkeypatch.setattr(L, "_git", broken)
    with pytest.raises(L.NotChecked, match="index file corrupt"):
        L.lint_staged(repo)


def test_nothing_to_check_needs_no_lychee(repo, tmp_path, monkeypatch):
    monkeypatch.setenv("FLOSS_LYCHEE", "no-such-program")
    git(repo, "commit", "-qm", "x")
    assert L.lint_staged(repo) == []
    assert L.lint_staged(tmp_path) == []
