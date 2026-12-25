"""Operator-run skill maintenance: publish reviewed UPDATEs and retire removed skills.

C04 Preservation A freezes automatic UPDATE and PRUNE in the ordinary refresh,
`--check` and `--dry-run`; this module does not change that. It is a separate,
explicitly selected maintenance operation, agreed with the C04 lane owner on
2026-12-04 (AD4M floss-handoff://2026-12-04/c04-skill-delivery-codex-reply).

Two commands:

  plan   read-only. Classifies every installed copy and binds what an apply
         will later re-check: target identity, the installed tree inventory,
         the marker bytes (or their absence), the source commit and the source
         payload inventory. Nothing is written in the workspace or any target,
         not even a private directory; git runs without optional index locks and
         history trees are rendered in the system temp folder only.
  apply  takes a plan file and an explicit selection. Refuses unless the
         operator states the targets are quiesced. Per item it re-checks every
         binding, then:
           UPDATE / LEGACY: stage the corpus skill privately, write the marker
             inside the stage from the verified staged digests, persist the
             phase record, move the live copy into a retained backup outside
             every discovery root, publish the stage with the no-replace
             rename, verify, acknowledge.
           PRUNE: persist the record, move the live copy into a retained
             backup, acknowledge. Nothing is ever deleted.

Eligibility (the C04 owner's rule): an installed copy without a usable
baseline qualifies only when its WHOLE tree equals one committed tree of that
skill, path for path, under the materializer's own payload digests. A managed
copy qualifies for UPDATE only when it equals its recorded baseline. Every
other copy is reported KEEP with its reason.

Limits, stated rather than solved: the Windows rename protects the destination
name, not the source's identity (no compare-and-swap), so apply requires
exclusive cooperating writers and quiesced targets. Between the two renames the
live name is absent; an interruption there leaves the backup and the stage in
place and is reported RECOVERY_NEEDED by the ordinary refresh, never cleaned up
or rolled back automatically. Records reuse the C04 `install-*` transaction
format so the ordinary `--check` surfaces them as pending.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import secrets
import subprocess
import sys
import tarfile
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

SCRIPTS = Path(__file__).resolve().parent
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import materialize_shared_skill_surface as mss  # noqa: E402
import skill_projection_staging as staging  # noqa: E402

PLAN_SCHEMA = 1
PRIVATE_REL = ".agent-surface/harvest/skill-preparation"
# `git status` refreshes the index stat cache unless told not to; a read-only plan must not.
GIT_ENV = {**os.environ, "GIT_OPTIONAL_LOCKS": "0"}

History = Callable[[str], list[tuple[str, dict[str, str]]]]


class MaintenanceError(OSError):
    """Refused before any live name moved; everything retained."""


class Interrupted(BaseException):
    """Test hook: an abrupt stop at a named point (no handler runs)."""


# ---------------------------------------------------------------- inspection


def _identity(path: Path) -> dict[str, int]:
    meta = path.lstat()
    return {"device": meta.st_dev, "inode": meta.st_ino}


def _marker_sha(target_dir: Path) -> str | None:
    marker = target_dir / mss.MANAGED_MARKER
    if not os.path.lexists(marker):
        return None
    return hashlib.sha256(marker.read_bytes()).hexdigest()


def _inventory(path: Path) -> dict:
    return mss._staging_inventory(path)


def git_history(floss_root: Path, ref: str) -> History:
    """Every committed tree of one corpus skill on `ref`, newest first, as payload digests."""
    cache: dict[str, list[tuple[str, dict[str, str]]]] = {}

    def versions(corpus_rel: str) -> list[tuple[str, dict[str, str]]]:
        if corpus_rel in cache:
            return cache[corpus_rel]
        commits = subprocess.run(
            ["git", "-C", str(floss_root), "log", "--format=%H", ref, "--", corpus_rel],
            capture_output=True, text=True, check=True, env=GIT_ENV).stdout.split()
        found = []
        for commit in commits:
            data = subprocess.run(["git", "-C", str(floss_root), "archive", "--format=tar", commit, corpus_rel],
                                  capture_output=True, check=False, env=GIT_ENV).stdout
            if not data:
                continue
            with tempfile.TemporaryDirectory() as scratch:
                tarfile.open(fileobj=io.BytesIO(data)).extractall(scratch, filter="data")
                tree = Path(scratch) / corpus_rel
                if tree.is_dir():
                    found.append((commit, mss.payload_digests(tree)))
        cache[corpus_rel] = found
        return found

    return versions


def classify(target_name: str, target_dir: Path, *, workspace_root: Path, history: History,
             corpus_rel: str, skill: dict[str, Any] | None, source: dict[str, str] | None) -> dict:
    """One installed copy -> an UPDATE / LEGACY / PRUNE item, a CURRENT row, or KEEP with a reason.

    `skill`/`source` are None for a skill no longer in the corpus (PRUNE candidates).
    """
    row: dict[str, Any] = {"target": target_name, "skill": target_dir.name, "target_dir": str(target_dir)}

    def keep(reason: str) -> dict:
        return {**row, "kind": "KEEP", "reason": reason}

    if mss._is_link(target_dir) or not target_dir.is_dir():
        return keep("not a plain directory")
    try:
        installed = mss.payload_digests(target_dir)
        inventory = _inventory(target_dir)
    except OSError as exc:
        return keep(f"unreadable or unsupported node: {exc}")
    marker = mss.read_managed_marker(target_dir)
    marker_sha = _marker_sha(target_dir)
    if marker_sha is not None and marker is None:
        return keep("marker unreadable or foreign")
    if marker is None:
        return keep("unmanaged: no marker")
    recorded = mss.recorded_workspace(marker)
    if "workspace_root" in marker and (recorded is None or not mss._same_workspace(recorded, workspace_root)):
        return keep(f"foreign or unusable owner: {marker.get('workspace_root')!r}")
    bound = {**row, "identity": _identity(target_dir), "expected_inventory": inventory,
             "expected_payload": installed, "marker_sha256": marker_sha, "corpus_rel": corpus_rel}
    baseline = mss._valid_baseline(marker.get("installed_files")) if "workspace_root" in marker else None
    if source is not None and installed == source:
        return {**row, "kind": "CURRENT"}
    if baseline is not None:
        if source is None:
            if installed != baseline:
                return keep("removed from the corpus and changed where installed")
            return {**bound, "kind": "PRUNE", "basis": "baseline"}
        if installed != baseline:
            return keep("changed where installed since its baseline (EVOLVED or CONFLICT)")
        return {**bound, "kind": "UPDATE", "basis": "baseline"}
    matches = [commit for commit, tree in history(corpus_rel) if tree == installed]
    if not matches:
        return keep("no baseline, and the whole installed tree equals no committed tree of this skill")
    kind = "PRUNE" if source is None else "LEGACY"
    return {**bound, "kind": kind, "basis": "committed-tree", "matched_commit": matches[0]}


def _corpus_rel(skill_name: str, corpus_dir: Path) -> str:
    for candidate in (skill_name, "superpowers-" + skill_name):
        if (corpus_dir / candidate).is_dir():
            return f"skill-corpus/{candidate}"
    return f"skill-corpus/{skill_name}"


def _git(floss_root: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(floss_root), *args], capture_output=True, text=True, check=True,
                          env=GIT_ENV).stdout


def plan(workspace_root: Path, manifest_path: Path, *, include_user_scope: bool,
         history: History | None = None, floss_root: Path | None = None) -> dict:
    """Read-only. Creates nothing."""
    floss_root = floss_root or workspace_root / "FLOSS"
    manifest = mss.load_manifest(manifest_path)
    skipped: list[str] = []
    roots = mss.build_target_roots(manifest, workspace_root, skipped=skipped)
    registry = mss.build_registry(manifest, workspace_root, roots)
    writable = mss.writable_targets(manifest, roots, include_user_scope=include_user_scope, skipped=skipped)
    head = _git(floss_root, "rev-parse", "HEAD").strip()
    history = history or git_history(floss_root, head)
    corpus_dir = floss_root / "skill-corpus"
    skills = {s["skill_name"]: s for s in registry["skills"]}
    sources: dict[str, dict] = {}
    for name, skill in skills.items():
        source_dir = Path(skill["resolved_path"])
        rel = source_dir.relative_to(floss_root).as_posix() if source_dir.is_relative_to(floss_root) else None
        dirty = bool(rel) and bool(_git(floss_root, "status", "--porcelain", "--", rel).strip())
        sources[name] = {"source_path": str(source_dir), "corpus_rel": rel, "dirty": dirty,
                         "payload": mss.payload_digests(source_dir), "inventory": _inventory(source_dir)}
    rows = []
    for target_name, root in writable.items():
        target_root = Path(root)
        if not target_root.is_dir():
            continue
        for child in sorted(target_root.iterdir()):
            if not child.is_dir() or child.name.startswith("."):
                continue
            src = sources.get(child.name)
            row = classify(target_name, child, workspace_root=workspace_root, history=history,
                           corpus_rel=src["corpus_rel"] if src else _corpus_rel(child.name, corpus_dir),
                           skill=skills.get(child.name), source=src["payload"] if src else None)
            if src and row["kind"] in ("UPDATE", "LEGACY") and src["dirty"]:
                row = {k: row[k] for k in ("target", "skill", "target_dir")} | {
                    "kind": "KEEP", "reason": "corpus source has uncommitted changes; bytes not frozen"}
            if row["kind"] in ("UPDATE", "LEGACY"):
                row["source"] = {"commit": head, **{k: sources[child.name][k] for k in ("source_path", "inventory", "payload")}}
            row["target_root"] = str(target_root)
            rows.append(row)
    return {"schema": PLAN_SCHEMA, "created": datetime.now(timezone.utc).isoformat(),
            "workspace_root": str(workspace_root.resolve()), "manifest": str(manifest_path),
            "manifest_version": registry["manifest_version"], "floss_head": head,
            "discovery_roots": sorted(roots.values()), "skipped": skipped, "items": rows}


# ---------------------------------------------------------------- apply


def _recheck(item: dict) -> None:
    target = Path(item["target_dir"])
    if mss._is_link(target) or not target.is_dir():
        raise MaintenanceError(f"TARGET_CHANGED: {target} is no longer a plain directory")
    if _identity(target) != item["identity"]:
        raise MaintenanceError(f"TARGET_CHANGED: {target} identity differs from the plan")
    if _inventory(target) != item["expected_inventory"] or mss.payload_digests(target) != item["expected_payload"]:
        raise MaintenanceError(f"TARGET_CHANGED: {target} contents differ from the plan")
    if _marker_sha(target) != item["marker_sha256"]:
        raise MaintenanceError(f"TARGET_CHANGED: {target} marker differs from the plan")
    source = item.get("source")
    if source is not None:
        src = Path(source["source_path"])
        if _inventory(src) != source["inventory"] or mss.payload_digests(src) != source["payload"]:
            raise MaintenanceError(f"SOURCE_MOVED: {src} differs from the plan")


def _write(path: Path, payload: dict) -> None:
    staging._write_record(path, payload)


def apply_item(item: dict, *, workspace_root: Path, private: Path, discovery_roots: tuple[Path, ...],
               manifest_version: str, qualification_cache: dict,
               fault: Callable[[str], None] | None = None) -> dict:
    """One selected item. Returns an outcome row; never deletes or restores."""
    fault = fault or (lambda point: None)
    target = Path(item["target_dir"])
    kind = item["kind"]
    source = item.get("source")
    forbidden = (*discovery_roots, Path(source["source_path"])) if source else discovery_roots
    outcome: dict[str, Any] = {"target": item["target"], "skill": item["skill"], "kind": kind, "target_dir": str(target)}
    try:
        private = staging.validate_private_root(private, forbidden)
        _recheck(item)
        private.mkdir(parents=True, exist_ok=True)
        key = (str(private), target.parent.stat().st_dev)
        if key not in qualification_cache:
            qualification_cache[key] = staging.qualify_publication(private, target.parent)
    except OSError as exc:
        return {**outcome, "outcome": "REFUSED", "detail": str(exc), "live_moved": False}

    container = private / (f"install-{kind.lower()}-" + secrets.token_hex(12))
    try:
        container.mkdir()
    except OSError as exc:
        return {**outcome, "outcome": "REFUSED", "detail": f"private container not created: {exc}", "live_moved": False}
    stage, backup, record_path = container / "payload", container / "previous", container / "transaction.json"
    marker_content = ""
    expected_new: dict = {}
    if source is not None:
        skill = {"skill_name": item["skill"], "resolved_path": source["source_path"]}
        marker_content = mss.serialize_marker(skill, manifest_version, workspace_root,
                                              installed_files=source["payload"])
        expected_new = source["inventory"]
    record = dict(schema_version=1, workspace_root=str(workspace_root.resolve()),
                  source_path=source["source_path"] if source else str(target),
                  target=str(target), expected_inventory=expected_new, marker_content=marker_content,
                  qualification=str(qualification_cache[key]), phase="PREPARING",
                  operation=f"MAINTENANCE_{kind}", maintenance_phase="PREPARING",
                  backup=str(backup), previous_inventory=item["expected_inventory"],
                  previous_identity=item["identity"], previous_marker_sha256=item["marker_sha256"],
                  source_commit=source["commit"] if source else None,
                  recovery=("If the live name is absent: the previous copy is retained at `backup`, the new "
                            "payload at `payload` in this folder. Nothing was deleted. Inspect both and move "
                            "one into place by hand; the ordinary refresh will not resume this."))
    try:
        _write(record_path, record)
    except OSError as exc:
        # Nothing moved; the empty container is retained for inspection, never removed.
        return {**outcome, "outcome": "REFUSED", "detail": f"phase record not persisted: {exc}",
                "live_moved": False, "container": str(container)}
    outcome["record"] = str(record_path)

    def fail(phase: str, detail: str, status: str = "FAILED") -> dict:
        record.update(phase="FAILED", maintenance_phase=phase, error=detail)
        try:
            _write(record_path, record)
        except OSError as exc:
            detail += f"; record update failed: {exc}"
        return {**outcome, "outcome": status, "detail": detail, "live_present": os.path.lexists(target),
                "backup_present": os.path.lexists(backup), "stage_present": os.path.lexists(stage)}

    if source is not None:
        try:
            mss._copy_payload(Path(source["source_path"]), stage)
            if _inventory(stage) != source["inventory"]:
                return fail("PREPARING", "staged representation differs from the planned source inventory")
            mss.publish_marker(stage, marker_content)
            if (stage / mss.MANAGED_MARKER).read_text(encoding="utf-8") != marker_content \
                    or _inventory(stage) != source["inventory"] \
                    or mss.payload_digests(stage) != source["payload"]:
                return fail("PREPARING", "marker or stage changed before publication")
        except OSError as exc:
            return fail("PREPARING", f"preparation failed: {exc}")
    record.update(phase="PREPARED", maintenance_phase="PREPARED")
    try:
        _write(record_path, record)
        fault("after_prepare")
        _recheck(item)
        staging.validate_private_root(private, forbidden)
        staging.publish_no_replace(target, backup)
    except FileExistsError as exc:
        return fail("PREPARED", f"backup name already present: {exc}", "CONFLICT")
    except OSError as exc:
        return fail("PREPARED", f"live copy not moved: {exc}")
    record["maintenance_phase"] = "LIVE_MOVED"
    try:
        _write(record_path, record)
    except OSError as exc:
        return fail("LIVE_MOVED", f"live copy moved to backup but the record update failed: {exc}", "RECOVERY_NEEDED")
    fault("after_live_moved")
    if _identity(backup) != item["identity"] or _inventory(backup) != item["expected_inventory"]:
        return fail("LIVE_MOVED", "the moved copy is not the planned copy (concurrent change); stage not published",
                    "RECOVERY_NEEDED")
    if source is not None:
        try:
            staging.publish_no_replace(stage, target)
        except FileExistsError as exc:
            return fail("LIVE_MOVED", f"target name reappeared before publication: {exc}", "CONFLICT")
        except OSError as exc:
            return fail("LIVE_MOVED", f"stage not published: {exc}", "RECOVERY_NEEDED")
        fault("after_publish")
        try:
            ok = (_inventory(target) == source["inventory"]
                  and (target / mss.MANAGED_MARKER).read_text(encoding="utf-8") == marker_content)
        except OSError:
            ok = False
        if not ok:
            return fail("PUBLISHED", "published copy does not match the stage", "RECOVERY_NEEDED")
    fault("before_ack")
    record.update(phase="COMMITTED", maintenance_phase="ACKNOWLEDGED")
    try:
        _write(record_path, record)
    except OSError as exc:
        return fail("PUBLISHED", f"done but acknowledgement failed: {exc}", "RECOVERY_NEEDED")
    return {**outcome, "outcome": "WROTE" if source else "RETIRED", "backup": str(backup)}


def apply(plan_doc: dict, selection: list[tuple[str, str]], *, assume_quiesced: bool,
          private: Path | None = None, fault: Callable[[str], None] | None = None) -> dict:
    if not assume_quiesced:
        raise MaintenanceError("REFUSED: pass --assume-quiesced only after stopping every harness and writer for the selected targets")
    if sys.platform != "win32":
        raise MaintenanceError(f"UNSUPPORTED: publication backend unqualified on {sys.platform}")
    if plan_doc.get("schema") != PLAN_SCHEMA:
        raise MaintenanceError("unsupported plan schema")
    workspace_root = Path(plan_doc["workspace_root"])
    private = private or workspace_root / PRIVATE_REL
    discovery = tuple(Path(p) for p in plan_doc["discovery_roots"])
    by_key = {(i["target"], i["skill"]): i for i in plan_doc["items"]}
    results, cache = [], {}
    for key in selection:
        item = by_key.get(key)
        if item is not None and item["kind"] == "PRUNE":
            # C04 owner, 2026-12-04 (floss-handoff://2026-12-04/c04-skill-delivery-codex-scratch-review):
            # no PRUNE as part of delivering reviewed skills. Exact equality establishes
            # eligibility, not authorization to retire a copy; that is a separate action.
            results.append({"target": key[0], "skill": key[1], "outcome": "REFUSED",
                            "detail": "PRUNE_HELD: retiring an installed copy is a separate operator-approved "
                                      "action, not part of delivery; the copy is left in place"})
            continue
        if item is None or item["kind"] not in ("UPDATE", "LEGACY"):
            results.append({"target": key[0], "skill": key[1], "outcome": "REFUSED",
                            "detail": f"not an eligible plan item ({item['kind'] if item else 'absent'})"})
            continue
        results.append(apply_item(item, workspace_root=workspace_root, private=private,
                                  discovery_roots=discovery, manifest_version=plan_doc["manifest_version"],
                                  qualification_cache=cache, fault=fault))
    receipt = {"created": datetime.now(timezone.utc).isoformat(), "floss_head": plan_doc["floss_head"],
               "plan_created": plan_doc["created"], "results": results}
    receipts = private / "maintenance-receipts"
    receipts.mkdir(parents=True, exist_ok=True)
    path = receipts / f"receipt-{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}-{secrets.token_hex(4)}.json"
    _write(path, receipt)
    receipt["path"] = str(path)
    return receipt


# ---------------------------------------------------------------- CLI


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("plan", help="read-only: classify installed copies and bind what apply re-checks")
    p.add_argument("--workspace-root", type=Path, default=SCRIPTS.parents[1])
    p.add_argument("--manifest", type=Path, default=None)
    p.add_argument("--include-user-scope", action="store_true")
    p.add_argument("--out", type=Path, help="write the plan JSON here (default: stdout)")
    a = sub.add_parser("apply", help="publish the selected plan items")
    a.add_argument("plan", type=Path)
    a.add_argument("--select", action="append", required=True, metavar="TARGET:SKILL")
    a.add_argument("--assume-quiesced", action="store_true")
    args = parser.parse_args(argv)
    if args.command == "plan":
        ws = args.workspace_root.resolve()
        doc = plan(ws, args.manifest or ws / "FLOSS/shared-skill-surface.json",
                   include_user_scope=args.include_user_scope)
        text = json.dumps(doc, indent=2) + "\n"
        if args.out:
            args.out.write_text(text, encoding="utf-8")
        else:
            sys.stdout.write(text)
        counts: dict[str, int] = {}
        for item in doc["items"]:
            counts[item["kind"]] = counts.get(item["kind"], 0) + 1
        print(json.dumps({"floss_head": doc["floss_head"], "counts": counts}), file=sys.stderr)
        return 0
    doc = json.loads(args.plan.read_text(encoding="utf-8"))
    selection = [tuple(s.split(":", 1)) for s in args.select]
    try:
        receipt = apply(doc, selection, assume_quiesced=args.assume_quiesced)
    except MaintenanceError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    print(json.dumps(receipt, indent=2))
    return 0 if all(r.get("outcome") in ("WROTE", "RETIRED") for r in receipt["results"]) else 1


if __name__ == "__main__":
    raise SystemExit(main())
