"""Search for prior work before designing: git refs, worktrees, commit history and intake corpora.

Read-only. Built for observation 0063 ("Search branches, worktrees and intake folders for
prior work before designing"), which failed four times while it was only a written rule.

Every root carries a built-in positive control: a phrase known to be present there (the first
line of that root's README.md, else AGENTS.md, CLAUDE.md or INDEX.md). A root whose control is
not found reports CONTROL FAIL and the
script exits 2, because an empty result from a search that cannot see its target is not a
negative. Every result states what was searched (files examined, files skipped as too large or
binary), so a reader can tell "no prior work" from "not looked at".

Usage:
  python scripts/prior_work_search.py TERM [TERM ...] [--repo PATH ...] [--corpus PATH ...]
                                      [--max-file-bytes N] [--limit N] [--seconds N] [--json]

Defaults: repos are the workspace root and this FLOSS checkout; corpora are `<workspace>/.toilet`.
Terms match case-insensitively; a hit needs any one term.
Each root is printed as soon as it is done. A corpus is read newest folder first and stops after
--seconds; the folders it did not reach are named (observation 0118: it used to die silently).
Folders and files that could not be read are named too. With --json everything is printed at the end.
Exit: 0 searched with every control passing (hits or not), 2 a control failed (also when a corpus was not
finished), 3 a corpus was not finished or not all readable (its missing hits prove nothing), 1 a usage error.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
WORKSPACE_ROOT = REPO_ROOT.parent
SKIP_DIRS = {".git", "node_modules", "__pycache__", ".venv", "venv", "target", ".worktrees", "worktrees"}
TEXT_SUFFIXES = {".md", ".txt", ".json", ".jsonl", ".py", ".toml", ".yaml", ".yml", ".csv", ".sh", ".ts", ".js",
                 ".rs", ".ps1", ".mjs", ".tsx", ".html", ".xml", ".ini", ".rst", ".bat", ".cmd"}


GIT_SECONDS = 60
TIMED_OUT: list[str] = []   # git calls that were cut off or could not run; their missing hits prove nothing


def _git(repo: Path, *args: str) -> str:
    try:
        r = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=GIT_SECONDS)
    except subprocess.TimeoutExpired:
        TIMED_OUT.append(f"git {args[0]} in {repo}, after {GIT_SECONDS} s")
        return ""
    except OSError as exc:
        TIMED_OUT.append(f"git {args[0]} in {repo}, not run ({exc.__class__.__name__})")
        return ""
    if r.returncode not in (0, 1):   # 1 is git's "no match"
        TIMED_OUT.append(f"git {args[0]} in {repo}, failed with {r.returncode}")
    return r.stdout if r.returncode == 0 else ""


CONTROL_FILES = ("README.md", "AGENTS.md", "CLAUDE.md", "INDEX.md")


def control_phrase(root: Path) -> str | None:
    """First substantial line of the root's README.md (else AGENTS.md, CLAUDE.md, INDEX.md),
    stripped of markdown heading marks. None when the root has none of them."""
    for name in CONTROL_FILES:
        f = root / name
        if not f.is_file():
            continue
        for line in f.read_text(encoding="utf-8", errors="replace").splitlines():
            line = line.strip().lstrip("#").strip()
            if len(line) >= 6:
                return line[:60]
    return None


def search_repo(repo: Path, terms: list[str], limit: int) -> dict:
    low = [t.lower() for t in terms]
    out: dict = {"root": str(repo), "kind": "git"}
    if not (repo / ".git").exists():
        out["error"] = "not a git checkout"
        return out
    wt = [l[len("worktree "):] for l in _git(repo, "worktree", "list", "--porcelain").splitlines()
          if l.startswith("worktree ")]
    branches = [b.strip().lstrip("* ").strip() for b in _git(repo, "branch", "-a", "--format=%(refname:short)").splitlines()]
    out["worktrees_total"] = len(wt)
    out["branches_total"] = len(branches)
    out["worktree_hits"] = [w for w in wt if any(t in w.lower() for t in low)][:limit]
    out["branch_hits"] = [b for b in branches if any(t in b.lower() for t in low)][:limit]
    commits: list[str] = []
    for t in terms:
        commits += _git(repo, "log", "--all", "-i", "--fixed-strings", f"--grep={t}",
                        "--format=%h %ad %s", "--date=short", "-n", str(limit)).splitlines()
    out["commit_hits"] = sorted(set(commits), reverse=True)[:limit]
    files: list[str] = []
    for t in terms:
        files += _git(repo, "grep", "-l", "-i", "-I", "-F", "-e", t, "HEAD").splitlines()
    out["head_file_hits"] = sorted({f.split(":", 1)[-1] for f in files})[:limit]
    ctrl = control_phrase(repo)
    out["control"] = ctrl
    out["control_found"] = bool(ctrl) and bool(_git(repo, "grep", "-l", "-F", "-e", ctrl, "HEAD").strip())
    return out


def _newest_first(root: Path) -> list[Path]:
    """The root's own files (as the root itself), then its folders, newest first."""
    with os.scandir(root) as entries:   # its stat comes with the listing, so a folder that vanishes cannot break it
        folders = [(e.stat(follow_symlinks=False).st_mtime, e.path) for e in entries
                   if e.is_dir(follow_symlinks=False) and e.name not in SKIP_DIRS]
    return [root, *(Path(p) for _, p in sorted(folders, reverse=True))]


def search_corpus(root: Path, terms: list[str], limit: int, max_bytes: int, seconds: float = 45.0) -> dict:
    low = [t.lower() for t in terms]
    ctrl = control_phrase(root)
    out: dict = {"root": str(root), "kind": "corpus", "control": ctrl}
    if not root.is_dir():
        out["error"] = "not a directory"
        return out
    examined = skipped_large = skipped_binary = 0
    hits: list[str] = []
    control_found = False
    deadline = time.monotonic() + seconds
    not_reached: list[str] = []
    unreadable: list[str] = []
    try:
        starts = _newest_first(root)
    except OSError as exc:
        out["error"] = f"cannot be read ({exc.__class__.__name__})"
        return out

    def files():
        for i, start in enumerate(starts):
            for dirpath, dirnames, filenames in os.walk(start, onerror=lambda e: unreadable.append(str(e.filename))):
                dirnames[:] = [] if start == root else [d for d in dirnames if d not in SKIP_DIRS]
                for name in [None, *filenames]:   # None: look at the clock in a folder without files too
                    if time.monotonic() > deadline:
                        not_reached.extend(p.name if p != root else "(files at the top)" for p in starts[i:])
                        return
                    if name is not None:
                        yield Path(dirpath) / name

    for p in files():
        name = p.name
        if p.suffix.lower() not in TEXT_SUFFIXES:
            skipped_binary += 1
            continue
        try:
            size = p.stat().st_size
        except OSError:
            unreadable.append(str(p))
            continue
        if size > max_bytes:
            skipped_large += 1
            continue
        try:
            text = p.read_text(encoding="utf-8", errors="replace")
        except OSError:
            unreadable.append(str(p))
            continue
        examined += 1
        lt = text.lower()
        if ctrl and not control_found and ctrl in text:
            control_found = True
        if any(t in lt for t in low) or any(t in name.lower() for t in low):
            if len(hits) < limit:
                hits.append(str(p))
            else:
                out["truncated"] = True
    out.update(files_examined=examined, skipped_too_large=skipped_large, skipped_not_text=skipped_binary,
               max_file_bytes=max_bytes, hits=hits, control_found=bool(ctrl) and control_found,
               not_finished=not_reached, unreadable=unreadable)
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("terms", nargs="+")
    ap.add_argument("--repo", action="append", type=Path)
    ap.add_argument("--corpus", action="append", type=Path)
    ap.add_argument("--max-file-bytes", type=int, default=2_000_000)
    ap.add_argument("--limit", type=int, default=25)
    ap.add_argument("--seconds", type=float, default=45.0, help="time limit for each corpus")
    ap.add_argument("--json", action="store_true")
    try:
        a = ap.parse_args(argv)
    except SystemExit as stop:
        return 1 if stop.code else 0
    TIMED_OUT.clear()
    repos = a.repo or [WORKSPACE_ROOT, REPO_ROOT]
    corpora = a.corpus or [WORKSPACE_ROOT / ".toilet"]
    results: list[dict] = []
    if not a.json:
        print(f"prior-work search for {a.terms} (case-insensitive, any term)", flush=True)
    for search in [*(lambda r=r: search_repo(r, a.terms, a.limit) for r in repos),
                   *(lambda c=c: search_corpus(c, a.terms, a.limit, a.max_file_bytes, a.seconds) for c in corpora)]:
        results.append(search())
        if not a.json:
            print_root(results[-1])
    failed = [r for r in results if not r.get("control_found")]
    unfinished = [r for r in results if r.get("not_finished") or r.get("unreadable")]
    if a.json:
        print(json.dumps({"terms": a.terms, "results": results, "controls_failed": len(failed),
                          "not_finished": len(unfinished), "git_timed_out": TIMED_OUT}, indent=1))
    else:
        if failed:
            print(f"\n{len(failed)} root(s) failed their positive control: their empty results prove nothing.")
        if unfinished:
            print(f"\n{len(unfinished)} corpus not finished: raise --seconds. (A folder named above works with --corpus only if it has a README.md, AGENTS.md, CLAUDE.md or INDEX.md for the control.)")
        for call in TIMED_OUT:
            print(f"\nCUT OFF: {call}")
    return 2 if failed else 3 if unfinished or TIMED_OUT else 0


def print_root(r: dict) -> None:
    ok = "CONTROL ok" if r.get("control_found") else "CONTROL FAIL"
    print(f"\n== {r['kind']} {r['root']}  [{ok}: {r.get('control')!r}]")
    if "error" in r:
        print(f"   ERROR: {r['error']}")
    elif r["kind"] == "git":
        print(f"   worktrees {len(r['worktree_hits'])}/{r['worktrees_total']}, branches "
              f"{len(r['branch_hits'])}/{r['branches_total']}, commits {len(r['commit_hits'])}, "
              f"files at HEAD {len(r['head_file_hits'])}")
        for k in ("worktree_hits", "branch_hits", "commit_hits", "head_file_hits"):
            for h in r[k]:
                print(f"   {k[:-5]}: {h}")
    else:
        print(f"   files examined {r['files_examined']}, skipped >{r['max_file_bytes']} bytes "
              f"{r['skipped_too_large']}, skipped not text {r['skipped_not_text']}, hits {len(r['hits'])}"
              + (" (truncated)" if r.get("truncated") else ""))
        for h in r["hits"]:
            print(f"   file: {h}")
        if r["not_finished"]:
            names = r["not_finished"]
            print(f"   NOT FINISHED, {len(names)} folder(s) not fully searched: {', '.join(names)}")
        for path in r["unreadable"]:
            print(f"   NOT READABLE: {path}")
    sys.stdout.flush()


if __name__ == "__main__":
    sys.exit(main())
