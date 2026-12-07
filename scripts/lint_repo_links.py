"""Markdown link lint: relative links that leave the repository, and links to
files the repository does not hold (observation 0091, 2026-12-07).

A link such as ``../../../_reuse_probes/x.md`` in a committed document resolves
on the author's machine and nowhere else: not in a clone, not on the forge.
The same goes for a link to an untracked file. This lint finds both.

Kinds:
  escape   a relative link whose target resolves outside the repository root
  missing  a relative link inside the repository to a path the index (or, for a
           historical tree, that commit's tree) does not hold
Absolute local paths (``C:/...``, ``/home/...``) and URLs are not checked.

Usage:
  lint_repo_links.py [--repo DIR] --staged      lint the staged .md files (index content)
  lint_repo_links.py [--repo DIR] --all         lint every tracked .md file (index content)
  lint_repo_links.py [--repo DIR] FILE...       lint these files (working-tree content)
Exit 1 when any escape or missing link is found, 0 otherwise.
"""

from __future__ import annotations

import argparse
import posixpath
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Iterable
from urllib.parse import unquote

LINK = re.compile(r"\[[^\]\n]*\]\(\s*<?([^)\s>]+)>?(?:\s+\"[^\"]*\")?\s*\)")
FENCE = re.compile(r"^(```|~~~).*?^\1", re.S | re.M)
INLINE = re.compile(r"`[^`\n]*`")
SCHEME = re.compile(r"^[a-zA-Z][a-zA-Z0-9+.-]+:")
DRIVE = re.compile(r"^[a-zA-Z]:[/\\]")
LINE_SUFFIX = re.compile(r"(?::\d+(?:[-:]\d+)?|#L\d+(?:-L?\d+)?)$")


@dataclass(frozen=True)
class Finding:
    path: str
    line: int
    kind: str
    target: str


def _blank(match: re.Match[str]) -> str:
    return re.sub(r"[^\n]", " ", match.group(0))


def check_text(text: str, rel_path: str, holds: Callable[[str], bool]) -> list[Finding]:
    """Findings for one markdown file. `rel_path` is its repo-relative posix
    path; `holds(rel)` says whether the repository has that path (file or dir)."""
    body = INLINE.sub(_blank, FENCE.sub(_blank, text))
    base = posixpath.dirname(rel_path)
    out = []
    for m in LINK.finditer(body):
        target = m.group(1)
        if target.startswith("#") or DRIVE.match(target) or target.startswith(("/", "\\")):
            continue
        if SCHEME.match(target):
            continue
        clean = LINE_SUFFIX.sub("", unquote(target.split("#", 1)[0].split("?", 1)[0])).replace("\\", "/")
        if not clean:
            continue
        resolved = posixpath.normpath(posixpath.join(base, clean))
        line = body.count("\n", 0, m.start()) + 1
        if resolved == ".." or resolved.startswith("../"):
            out.append(Finding(rel_path, line, "escape", target))
        elif resolved != "." and not holds(resolved):
            out.append(Finding(rel_path, line, "missing", target))
    return out


def holder(paths: Iterable[str]) -> Callable[[str], bool]:
    """A `holds` function over a set of repo-relative file paths (dirs implied)."""
    files = set(paths)
    dirs = {posixpath.dirname(p) for p in files}
    for d in list(dirs):
        while d:
            d = posixpath.dirname(d)
            dirs.add(d)
    return lambda rel: rel in files or rel in dirs


def _git(repo: Path, *args: str) -> str:
    p = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, timeout=30)
    if p.returncode != 0:
        raise RuntimeError(p.stderr.decode("utf-8", "replace").strip())
    return p.stdout.decode("utf-8", "replace")


def repo_root(repo: Path) -> Path:
    return Path(_git(repo, "rev-parse", "--show-toplevel").strip())


def lint_staged(repo: Path) -> list[Finding]:
    """Findings in the staged (added/modified) .md files, read from the index."""
    try:
        root = repo_root(repo)
        names = [n for n in _git(root, "diff", "--cached", "--name-only", "--diff-filter=ACMR", "-z").split("\0") if n.endswith(".md")]
        if not names:
            return []
        holds = holder(n for n in _git(root, "ls-files", "-z").split("\0") if n)
    except (RuntimeError, OSError, subprocess.TimeoutExpired):
        return []
    out: list[Finding] = []
    for name in names:
        try:
            out += check_text(_git(root, "show", f":{name}"), name, holds)
        except RuntimeError:
            continue
    return out


def lint_tree(repo: Path, rev: str | None = None) -> list[Finding]:
    """Findings in every .md file of the index (rev None) or of commit `rev`."""
    root = repo_root(repo)
    if rev is None:
        names = [n for n in _git(root, "ls-files", "-z").split("\0") if n]
        read = lambda n: _git(root, "show", f":{n}")  # noqa: E731
    else:
        names = [n for n in _git(root, "ls-tree", "-r", "--name-only", "-z", rev).split("\0") if n]
        read = lambda n: _git(root, "show", f"{rev}:{n}")  # noqa: E731
    holds = holder(names)
    out: list[Finding] = []
    for name in names:
        if name.endswith(".md"):
            out += check_text(read(name), name, holds)
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--repo", default=".")
    ap.add_argument("--staged", action="store_true")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("files", nargs="*")
    args = ap.parse_args(argv)
    repo = Path(args.repo)
    if args.staged:
        findings = lint_staged(repo)
    elif args.all:
        findings = lint_tree(repo)
    else:
        root = repo_root(repo)
        holds = holder(n for n in _git(root, "ls-files", "-z").split("\0") if n)
        findings = []
        for f in args.files:
            p = Path(f).resolve()
            rel = p.relative_to(root.resolve()).as_posix()
            findings += check_text(p.read_text(encoding="utf-8", errors="replace"), rel, holds)
    for f in findings:
        print(f"{f.path}:{f.line}: {f.kind}: {f.target}")
    print(f"{len(findings)} finding(s)", file=sys.stderr)
    return 1 if findings else 0


if __name__ == "__main__":
    raise SystemExit(main())
