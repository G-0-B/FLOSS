"""Refuse an `actioned` observation whose fix has no place where it runs.

Read-only. Built for observation 0049: entries were marked `actioned` when the change only sat
in a staged copy (`skill-updates/...`) or in the cross-cutting principles file, which nothing
reads at the moment of the mistake. 48 of 51 such entries in one log had never reached an
installed skill.

An `actioned` entry PASSES when both hold:
  1. its `resolution:` names at least one place that is neither a staged copy (`skill-updates/`)
     nor the principles file (`cross-cutting-principles.md`). A place is a file path or a
     commit hash; a bare word such as "hook" or "test" is not.
  2. it carries command evidence: `commands_verified:` starting with `run`, or a backticked
     command in `resolution:`.

The script never runs the commands it finds; it checks that the evidence is stated.

Usage:
  python scripts/verify_observation_actioned.py LOG_DIR      check every actioned entry in a
                                                             task-observer observation-log dir
  python scripts/verify_observation_actioned.py --plan PLAN  check the `actioned` resolutions a
                                                             set-fields.sh plan would write
Exit: 0 all pass, 1 at least one FAIL, 2 usage error.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

STAGED = re.compile(r"skill-updates[/\\]", re.I)
PRINCIPLES = re.compile(r"cross-cutting-principles\.md", re.I)
PATH = re.compile(r"[A-Za-z]:[/\\][^\s`\"',;)]+|(?:\.{0,2}/)?[\w.-]+(?:/[\w.@-]+)+\.\w+|[\w.-]+\.(?:md|py|sh|json|ts|toml)\b")
COMMIT = re.compile(r"`[0-9a-f]{7,40}`|\b[0-9a-f]{7,40}\b")
BACKTICK_CMD = re.compile(r"`(?:grep|git|python|bash|st|rg|pytest|cmp|sha256sum|node)\b[^`]*`")


def frontmatter(text: str) -> dict[str, str]:
    lines = text.replace("\r\n", "\n").split("\n")
    if not lines or lines[0].strip() != "---":
        return {}
    out: dict[str, str] = {}
    for line in lines[1:]:
        if line.strip() == "---":
            break
        m = re.match(r"^([A-Za-z_]+):\s?(.*)$", line)
        if m:
            out[m.group(1)] = m.group(2).strip().strip('"')
    return out


def judge(resolution: str, commands_verified: str = "") -> list[str]:
    """Return the reasons an actioned resolution fails; empty means it passes."""
    reasons = []
    location_text = BACKTICK_CMD.sub("", resolution)
    places = PATH.findall(location_text)
    running = [p for p in places if not STAGED.search(p) and not PRINCIPLES.search(p)]
    has_place = bool(running) or bool(COMMIT.search(location_text))
    if not resolution.strip():
        return ["empty resolution"]
    if not has_place:
        if STAGED.search(resolution) or PRINCIPLES.search(resolution):
            reasons.append("only names a staged copy or the principles file, not a place where the change runs")
        else:
            reasons.append("names no place where the change now runs")
    has_cmd = commands_verified.lower().startswith("run") or bool(BACKTICK_CMD.search(resolution))
    if not has_cmd:
        reasons.append("no command evidence (commands_verified: run ..., or a backticked command in resolution)")
    return reasons


def check_log(log_dir: Path) -> int:
    files = sorted(p for p in log_dir.glob("[0-9]*.md"))
    if not files:
        print(f"ERROR: no observation files in {log_dir}")
        return 2
    examined = actioned = failed = 0
    for p in files:
        fm = frontmatter(p.read_text(encoding="utf-8", errors="replace"))
        examined += 1
        if fm.get("status") != "actioned":
            continue
        actioned += 1
        why = judge(fm.get("resolution", ""), fm.get("commands_verified", ""))
        if why:
            failed += 1
            print(f"FAIL {p.name}: " + "; ".join(why))
        else:
            print(f"PASS {p.name}")
    print(f"examined {examined}, actioned {actioned}, failed {failed}")
    return 1 if failed else 0


def check_plan(plan: Path) -> int:
    rows = [l.rstrip("\n").split("\t") for l in plan.read_text(encoding="utf-8").splitlines()
            if l.strip() and not l.startswith("#")]
    by_file: dict[str, dict[str, str]] = {}
    for r in rows:
        if len(r) == 4 and r[0] == "set":
            by_file.setdefault(r[1], {})[r[2]] = r[3].strip().strip('"')
    targets = {f: kv for f, kv in by_file.items() if kv.get("status") == "actioned"}
    failed = 0
    for f, kv in sorted(targets.items()):
        why = judge(kv.get("resolution", ""), kv.get("commands_verified", ""))
        if why:
            failed += 1
            print(f"FAIL {f}: " + "; ".join(why))
        else:
            print(f"PASS {f}")
    print(f"plan entries set to actioned {len(targets)}, failed {failed}")
    return 1 if failed else 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("log_dir", nargs="?", type=Path)
    ap.add_argument("--plan", type=Path)
    a = ap.parse_args(argv)
    if a.plan:
        return check_plan(a.plan)
    if a.log_dir:
        return check_log(a.log_dir)
    ap.print_usage()
    return 2


if __name__ == "__main__":
    sys.exit(main())
