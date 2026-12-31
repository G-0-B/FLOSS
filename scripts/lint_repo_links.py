"""Markdown link check: relative links that leave the repository, and links to
files the repository does not hold (observation 0091, 2026-12-07).

A link such as ``../../../_reuse_probes/x.md`` in a committed document resolves
on the author's machine and nowhere else: not in a clone, not on the forge.
The same goes for a link to an untracked file. This finds both.

Lychee (https://github.com/lycheeverse/lychee, Apache-2.0) finds the links, and
Git says what the repository holds. Lychee replaced our own link pattern on
2026-12-28, after a trial in which it found everything ours did and more.
It runs offline: no web address is opened.

Kinds:
  escape      a relative link whose target resolves outside the repository root
  missing     a relative link to a path the index does not hold
  unreadable  an address nobody can open, such as one with a hidden character
Absolute local paths (``C:/...``, ``/home/...``, ``file:///...``) are not reported,
and web addresses are not opened.

Lychee is looked for in $FLOSS_LYCHEE, on the PATH, and in ~/.floss_agent/bin.
Get version 0.25.0 or newer from its releases page and check the published sha256.

Usage:
  lint_repo_links.py [--repo DIR] --staged      check the staged .md files (index content)
  lint_repo_links.py [--repo DIR] --all         check every tracked .md file (index content)
  lint_repo_links.py [--repo DIR] FILE...       check these files (working-tree content)
Exit 1 when anything is found, 3 when the links could not be checked, 0 otherwise.
"""

from __future__ import annotations

import argparse
import json
import os
import posixpath
import re
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Iterable
from urllib.parse import unquote

# Every local link is sent to a place that does not exist, so Lychee reports all of them and
# Git decides. This also drops "?query", "#anchor" and the ":12" or ":12-15" of a link to a line.
NOWHERE = "file:///Z:/nowhere/"
REMAP = r"^file:///(.*?)(?::\d+(?:[-:]\d+)?)?(?:\?[^#]*)?(?:#.*)?$ " + NOWHERE + "$1"
# The copy sits deeper in a temporary folder than any link in it climbs, so a link that
# leaves the repository still ends inside that folder and is recognised.
# Counted per word, and "%2e" is a dot in an address.
WORD = re.compile(rb"[^\s()<>\"']+")
CLIMB = re.compile(rb"(?:\.|%2e){2}(?=[/\\])", re.IGNORECASE)


class NotChecked(RuntimeError):
    """The links could not be checked. Never the same as "nothing found"."""


@dataclass(frozen=True)
class Finding:
    path: str
    line: int
    kind: str
    target: str


def find_lychee() -> Path | None:
    named = os.environ.get("FLOSS_LYCHEE")
    if named:
        return Path(named) if Path(named).is_file() else None
    on_path = shutil.which("lychee")
    if on_path:
        return Path(on_path)
    for name in ("lychee.exe", "lychee"):
        own = Path.home() / ".floss_agent" / "bin" / name
        if own.is_file():
            return own
    return None


def _git(repo: Path, *args: str, stdin: str | None = None) -> str:
    p = subprocess.run(
        ["git", "-C", str(repo), "-c", "core.longpaths=true", *args],
        capture_output=True, timeout=60, input=None if stdin is None else stdin.encode("utf-8"),
    )
    if p.returncode != 0:
        raise RuntimeError(p.stderr.decode("utf-8", "replace").strip())
    return p.stdout.decode("utf-8", "replace")


def repo_root(repo: Path) -> Path:
    return Path(_git(repo, "rev-parse", "--show-toplevel").strip())


def _tracked(root: Path) -> list[str]:
    return [n for n in _git(root, "ls-files", "-z").split("\0") if n]


def holder(paths: Iterable[str]) -> Callable[[str], bool]:
    """A `holds` function over a set of repo-relative file paths (dirs implied)."""
    files = set(paths)
    dirs = {"."}
    for path in files:
        parent = posixpath.dirname(path)
        while parent and parent not in dirs:
            dirs.add(parent)
            parent = posixpath.dirname(parent)
    return lambda rel: rel in files or rel in dirs


def _ask_lychee(copy: Path, names: list[str]) -> dict[str, list[dict]]:
    """Every local link and unreadable address in these files of `copy`, by file name."""
    program = find_lychee()
    if program is None:
        raise NotChecked("Lychee is not installed (see scripts/lint_repo_links.py)")
    # "./" because Lychee takes a line that starts with "#" for a comment.
    # --root-dir gives "/etc/x" a meaning; what it points to is not ours, so it is never reported.
    command = [str(program), "--offline", "--no-progress", "--format", "json", "--root-dir", "/",
               "--remap", REMAP, "--files-from", "-"]
    try:
        p = subprocess.run(command, cwd=copy, input="".join(f"./{n}\n" for n in names).encode("utf-8"), capture_output=True, timeout=60)
        errors = json.loads(p.stdout)["error_map"]
    except (OSError, subprocess.TimeoutExpired, ValueError, KeyError, TypeError) as exc:
        raise NotChecked(f"Lychee gave no usable answer ({type(exc).__name__})") from exc
    return {name.replace("\\", "/").removeprefix("./"): found for name, found in errors.items()}


def _findings(top: Path, copy: Path, names: list[str], holds: Callable[[str], bool]) -> list[Finding]:
    prefix = copy.as_posix().strip("/") + "/"
    outside = top.as_posix().strip("/") + "/"
    out = []
    for name, links in _ask_lychee(copy, names).items():
        for link in links:
            line = (link.get("span") or {}).get("line") or 0
            url = unquote(str(link["url"]))
            if not url.startswith(NOWHERE):
                out.append(Finding(name, line, "unreadable", str((link.get("status") or {}).get("text", url))[:200]))
                continue
            path = url.removeprefix(NOWHERE).strip("/")
            if (path + "/").startswith(prefix):
                rel = path.removeprefix(prefix.rstrip("/")).strip("/") or "."
                if holds(rel):
                    continue
                kind = "missing"
            elif (path + "/").startswith(outside):
                kind = "escape"
            else:
                continue    # an absolute path on this machine
            shown = posixpath.relpath("/" + path, "/" + posixpath.dirname(prefix + name))
            out.append(Finding(name, line, kind, shown))
    return sorted(out, key=lambda f: (f.path, f.line, f.target))


def _check(root: Path, names: list[str], fill: Callable[[Path], None]) -> list[Finding]:
    """`fill` writes the files to check into an otherwise empty copy of the repository."""
    if not names:
        return []
    with tempfile.TemporaryDirectory(prefix="links-", ignore_cleanup_errors=True) as tmp:
        top = Path(tmp).resolve()
        first = top / "c"
        first.mkdir()
        fill(first)
        climbs = 0
        for name in names:
            text = (first / name).read_bytes()
            climbs = max(climbs, *(len(CLIMB.findall(word)) for word in WORD.findall(text)), 0)
            # Lychee leaves out a file that is not UTF-8, with a warning only.
            (first / name).write_bytes(text.decode("utf-8", "replace").encode("utf-8"))
        copy = top.joinpath(*["d"] * (climbs + 1))
        copy.parent.mkdir(parents=True, exist_ok=True)
        first.rename(copy)
        return _findings(top, copy, names, holder(_tracked(root)))


def _from_index(root: Path, names: list[str]) -> Callable[[Path], None]:
    return lambda copy: _git(
        root, "checkout-index", "-f", "-z", "--stdin", f"--prefix={copy.as_posix()}/", stdin="\0".join(names)
    ) and None


def lint_staged(repo: Path) -> list[Finding]:
    """Findings in the staged (added/modified) .md files, read from the index."""
    try:
        root = repo_root(repo)
    except (RuntimeError, OSError, subprocess.TimeoutExpired):
        return []    # not in a repository, so nothing is staged
    try:
        staged = _git(root, "diff", "--cached", "--name-only", "--diff-filter=ACMR", "-z").split("\0")
        names = [n for n in staged if n.endswith(".md")]
        return _check(root, names, _from_index(root, names))
    except NotChecked:
        raise
    except (RuntimeError, OSError, subprocess.TimeoutExpired) as exc:
        raise NotChecked(f"Git or the temporary copy failed: {exc}") from exc


def lint_tree(repo: Path) -> list[Finding]:
    """Findings in every .md file of the index."""
    root = repo_root(repo)
    names = [n for n in _tracked(root) if n.endswith(".md")]
    return _check(root, names, _from_index(root, names))


def lint_files(repo: Path, files: Iterable[str]) -> list[Finding]:
    """Findings in these files as they are on disk."""
    root = repo_root(repo).resolve()
    names = {Path(f).resolve().relative_to(root).as_posix(): Path(f) for f in files}

    def fill(copy: Path) -> None:
        for name, source in names.items():
            (copy / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, copy / name)

    return _check(root, list(names), fill)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--repo", default=".")
    ap.add_argument("--staged", action="store_true")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("files", nargs="*")
    args = ap.parse_args(argv)
    repo = Path(args.repo)
    try:
        findings = lint_staged(repo) if args.staged else lint_tree(repo) if args.all else lint_files(repo, args.files)
    except NotChecked as exc:
        print(f"NOT CHECKED: {exc}", file=sys.stderr)
        return 3
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    for f in findings:
        print(f"{f.path}:{f.line}: {f.kind}: {f.target}")
    print(f"{len(findings)} finding(s)", file=sys.stderr)
    return 1 if findings else 0


if __name__ == "__main__":
    raise SystemExit(main())
