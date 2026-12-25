"""Operator-run skill maintenance (C04 owner's terms, 2026-12-04): synthetic workspaces only."""
import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[1]
WINDOWS = pytest.mark.skipif(os.name != "nt", reason="publication backend qualified on Windows only")


def load():
    sys.path.insert(0, str(SCRIPTS))
    spec = importlib.util.spec_from_file_location("maintenance_subject", SCRIPTS / "skill_maintenance_publish.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture
def ws(tmp_path):
    mod = load()
    mss = mod.mss
    workspace = tmp_path / "workspace"
    source = workspace / "corpus" / "s"
    source.mkdir(parents=True)
    (source / "SKILL.md").write_bytes(b"version two\n")
    roots = workspace / "installed"
    roots.mkdir()
    skill = {"skill_name": "s", "resolved_path": str(source)}
    return dict(mod=mod, mss=mss, w=workspace, source=source, roots=roots, skill=skill,
                private=workspace / mod.PRIVATE_REL)


def install_copy(ws, body=b"version one\n", *, marker="baseline", extra=None, name="s"):
    mss = ws["mss"]
    target = ws["roots"] / name
    target.mkdir()
    (target / "SKILL.md").write_bytes(body)
    for rel, data in (extra or {}).items():
        (target / rel).write_bytes(data)
    skill = {"skill_name": name, "resolved_path": str(ws["w"] / "corpus" / name)}
    if marker == "baseline":
        content = mss.serialize_marker(skill, "test", ws["w"], installed_files=mss.payload_digests(target))
    elif marker == "legacy":
        content = json.dumps({"managed_by": mss.MANAGED_BY, "skill_name": name, "source_path": skill["resolved_path"]})
    elif marker == "foreign":
        content = mss.serialize_marker(skill, "test", ws["w"].parent / "elsewhere", installed_files=mss.payload_digests(target))
    else:
        content = None
    if content is not None:
        (target / mss.MANAGED_MARKER).write_text(content, encoding="utf-8")
    return target


def history_of(*trees):
    return lambda rel: [(f"c{i}", t) for i, t in enumerate(trees)]


def classify(ws, target, *, history=None, removed=False):
    mod, mss = ws["mod"], ws["mss"]
    source = None if removed else mss.payload_digests(ws["source"])
    item = mod.classify("test", target, workspace_root=ws["w"], history=history or history_of(),
                        corpus_rel="skill-corpus/s", skill=None if removed else ws["skill"], source=source)
    if item["kind"] in ("UPDATE", "LEGACY"):
        item["source"] = {"commit": "head", "source_path": str(ws["source"]),
                          "inventory": mod._inventory(ws["source"]), "payload": source}
    return item


def apply(ws, item, fault=None):
    return ws["mod"].apply_item(item, workspace_root=ws["w"], private=ws["private"],
                                discovery_roots=(ws["roots"],), manifest_version="test",
                                qualification_cache={}, fault=fault)


def ordinary_check(ws):
    mss = ws["mss"]
    return mss.install_skill_projection("test", ws["skill"], ws["roots"], "test", workspace_root=ws["w"],
                                        check=True, dry_run=False)


def records(ws):
    return [json.loads(p.read_text()) for p in ws["private"].glob("install-*/transaction.json")]


# ------------------------------------------------------------ classification (read-only)


def test_unchanged_managed_copy_with_new_source_is_update(ws):
    item = classify(ws, install_copy(ws))
    assert item["kind"] == "UPDATE" and item["basis"] == "baseline"
    for key in ("identity", "expected_inventory", "expected_payload", "marker_sha256"):
        assert item[key], key


def test_copy_equal_to_source_is_current(ws):
    assert classify(ws, install_copy(ws, b"version two\n"))["kind"] == "CURRENT"


def test_copy_changed_since_baseline_is_kept(ws):
    target = install_copy(ws)
    (target / "learned.md").write_bytes(b"harness learning")
    item = classify(ws, target)
    assert item["kind"] == "KEEP" and "since its baseline" in item["reason"]


def test_legacy_copy_needs_a_whole_tree_match(ws):
    mss = ws["mss"]
    target = install_copy(ws, marker="legacy")
    old = mss.payload_digests(target)
    assert classify(ws, target, history=history_of(old))["kind"] == "LEGACY"
    (target / "local.md").write_bytes(b"one extra file the commit never had")
    item = classify(ws, target, history=history_of(old))
    assert item["kind"] == "KEEP" and "whole installed tree" in item["reason"]


def test_line_ending_only_difference_is_not_a_match(ws):
    mss = ws["mss"]
    target = install_copy(ws, b"version one\r\n", marker="legacy")
    committed = {"SKILL.md": __import__("hashlib").sha256(b"version one\n").hexdigest()}
    assert mss.payload_digests(target) != committed
    assert classify(ws, target, history=history_of(committed))["kind"] == "KEEP"


def test_removed_skill_is_prune_only_while_unchanged(ws):
    target = install_copy(ws)
    assert classify(ws, target, removed=True)["kind"] == "PRUNE"
    (target / "learned.md").write_bytes(b"x")
    assert classify(ws, target, removed=True)["kind"] == "KEEP"


@pytest.mark.parametrize("marker", ["foreign", None])
def test_foreign_or_unmanaged_copy_is_kept(ws, marker):
    assert classify(ws, install_copy(ws, marker=marker))["kind"] == "KEEP"


def test_git_history_reads_every_committed_tree(tmp_path):
    mod = load()
    repo = tmp_path / "repo"
    skill = repo / "skill-corpus" / "s"
    skill.mkdir(parents=True)
    git = lambda *a: subprocess.run(["git", "-C", str(repo), *a], check=True, capture_output=True)
    git("init", "-q")
    git("config", "user.email", "t@example.invalid")
    git("config", "user.name", "t")
    for body in (b"one\n", b"two\n"):
        (skill / "SKILL.md").write_bytes(body)
        git("add", "-A")
        git("commit", "-qm", body.decode().strip())
    versions = mod.git_history(repo, "HEAD")("skill-corpus/s")
    assert len(versions) == 2
    assert [sorted(t) for _, t in versions] == [["SKILL.md"], ["SKILL.md"]]
    assert versions[0][1] != versions[1][1]


# ------------------------------------------------------------ apply


@WINDOWS
def test_update_publishes_staged_payload_and_marker_and_keeps_backup(ws):
    mss = ws["mss"]
    target = install_copy(ws)
    item = classify(ws, target)
    out = apply(ws, item)
    assert out["outcome"] == "WROTE", out
    assert (target / "SKILL.md").read_bytes() == b"version two\n"
    marker = json.loads((target / mss.MANAGED_MARKER).read_text())
    assert marker["installed_files"] == mss.payload_digests(ws["source"])
    assert (Path(out["backup"]) / "SKILL.md").read_bytes() == b"version one\n"
    assert not Path(out["backup"]).is_relative_to(ws["roots"])
    assert [r["phase"] for r in records(ws)] == ["COMMITTED"]
    lines, drift = ordinary_check(ws)
    assert not drift and not any("PENDING" in line for line in lines), lines


@WINDOWS
def test_legacy_adoption_writes_a_baseline_marker(ws):
    mss = ws["mss"]
    target = install_copy(ws, marker="legacy")
    item = classify(ws, target, history=history_of(mss.payload_digests(target)))
    assert apply(ws, item)["outcome"] == "WROTE"
    assert json.loads((target / mss.MANAGED_MARKER).read_text())["workspace_root"] == str(ws["w"].resolve())


@WINDOWS
def test_prune_moves_aside_and_deletes_nothing(ws):
    target = install_copy(ws)
    out = apply(ws, classify(ws, target, removed=True))
    assert out["outcome"] == "RETIRED", out
    assert not os.path.lexists(target)
    assert (Path(out["backup"]) / "SKILL.md").read_bytes() == b"version one\n"


@WINDOWS
@pytest.mark.parametrize("change", ["edit", "marker", "replaced", "source"])
def test_any_change_since_the_plan_refuses_before_anything_moves(ws, change):
    mss = ws["mss"]
    target = install_copy(ws)
    item = classify(ws, target)
    if change == "edit":
        (target / "SKILL.md").write_bytes(b"edited after plan\n")
    elif change == "marker":
        (target / mss.MANAGED_MARKER).write_text("{}", encoding="utf-8")
    elif change == "replaced":
        moved = target.with_name("s-old")
        target.rename(moved)
        target.mkdir()
        (target / "SKILL.md").write_bytes(b"version one\n")
        (target / mss.MANAGED_MARKER).write_bytes((moved / mss.MANAGED_MARKER).read_bytes())
    else:
        (ws["source"] / "SKILL.md").write_bytes(b"source moved\n")
    before = mss.payload_digests(target)
    out = apply(ws, item)
    assert out["outcome"] == "REFUSED" and not out["live_moved"], out
    assert mss.payload_digests(target) == before
    assert records(ws) == []


@WINDOWS
@pytest.mark.parametrize("failure", ["copy", "marker"])
def test_failed_preparation_leaves_live_untouched_and_record_pending(ws, monkeypatch, failure):
    mss = ws["mss"]
    target = install_copy(ws)
    item = classify(ws, target)
    def broken(*args):
        raise OSError(f"synthetic {failure} failure")
    monkeypatch.setattr(mss, "_copy_payload" if failure == "copy" else "publish_marker", broken)
    out = apply(ws, item)
    assert out["outcome"] == "FAILED" and out["live_present"] and not out["backup_present"], out
    assert (target / "SKILL.md").read_bytes() == b"version one\n"
    assert [r["phase"] for r in records(ws)] == ["FAILED"]


@WINDOWS
def test_live_edit_after_preparation_is_caught_by_the_recheck(ws):
    target = install_copy(ws)
    item = classify(ws, target)
    def edit(point):
        if point == "after_prepare":
            (target / "late.md").write_bytes(b"independent edit during staging")
    out = apply(ws, item, fault=edit)
    assert out["outcome"] == "FAILED" and out["live_present"] and out["stage_present"], out
    assert (target / "late.md").exists()


@WINDOWS
def test_target_reappearing_between_renames_is_a_conflict_retaining_both(ws):
    target = install_copy(ws)
    item = classify(ws, target)
    def appear(point):
        if point == "after_live_moved":
            target.mkdir()
            (target / "foreign.md").write_bytes(b"appeared between renames")
    out = apply(ws, item, fault=appear)
    assert out["outcome"] == "CONFLICT", out
    assert (target / "foreign.md").exists() and out["backup_present"] and out["stage_present"]


@WINDOWS
@pytest.mark.parametrize("point", ["after_prepare", "after_live_moved", "after_publish", "before_ack"])
def test_abrupt_stop_loses_nothing_and_ordinary_check_reports_it(ws, point):
    mod, mss = ws["mod"], ws["mss"]
    target = install_copy(ws)
    item = classify(ws, target)
    def cut(at):
        if at == point:
            raise mod.Interrupted(at)
    with pytest.raises(mod.Interrupted):
        apply(ws, item, fault=cut)
    container = next(ws["private"].glob("install-*"))
    copies = [p for p in (target, container / "previous", container / "payload") if p.is_dir()]
    bodies = {(p / "SKILL.md").read_bytes() for p in copies}
    assert b"version one\n" in bodies, (point, copies)
    if point != "after_prepare":
        assert b"version two\n" in bodies
    lines, drift = ordinary_check(ws)
    assert drift and any("PENDING" in line for line in lines), (point, lines)


def test_apply_refuses_without_quiescence_statement(ws):
    with pytest.raises(ws["mod"].MaintenanceError, match="assume-quiesced"):
        ws["mod"].apply({"schema": 1}, [], assume_quiesced=False)


@WINDOWS
def test_apply_refuses_ineligible_selection_and_writes_receipt(ws):
    mod = ws["mod"]
    target = install_copy(ws, b"version two\n")
    doc = {"schema": 1, "workspace_root": str(ws["w"]), "discovery_roots": [str(ws["roots"])],
           "manifest_version": "test", "floss_head": "h", "created": "c",
           "items": [classify(ws, target)]}
    receipt = mod.apply(doc, [("test", "s"), ("test", "absent")], assume_quiesced=True, private=ws["private"])
    assert [r["outcome"] for r in receipt["results"]] == ["REFUSED", "REFUSED"]
    assert Path(receipt["path"]).is_file()


def test_cli_refusal_reaches_the_parent_process_as_nonzero(tmp_path):
    plan = tmp_path / "plan.json"
    plan.write_text(json.dumps({"schema": 1, "items": []}), encoding="utf-8")
    result = subprocess.run([sys.executable, "-I", str(SCRIPTS / "skill_maintenance_publish.py"), "apply",
                             str(plan), "--select", "test:s"], capture_output=True, text=True)
    assert result.returncode == 1 and "assume-quiesced" in result.stderr


@WINDOWS
def test_a_race_inside_the_move_is_caught_and_the_stage_is_not_published(ws, monkeypatch):
    """The rename protects the destination, not the source (no compare-and-swap):
    an edit landing between the last recheck and the move must be detected after it."""
    mod = ws["mod"]
    target = install_copy(ws)
    item = classify(ws, target)
    original = mod.staging.publish_no_replace
    def racing(src, dst):
        if Path(src) == target:
            (target / "raced.md").write_bytes(b"edit inside the race window")
        return original(src, dst)
    monkeypatch.setattr(mod.staging, "publish_no_replace", racing)
    out = apply(ws, item)
    assert out["outcome"] == "RECOVERY_NEEDED", out
    assert not out["live_present"] and out["backup_present"] and out["stage_present"]
    lines, drift = ordinary_check(ws)
    assert drift and any("PENDING" in line for line in lines), lines


def test_apply_refuses_an_unqualified_platform(ws, monkeypatch):
    monkeypatch.setattr(sys, "platform", "linux")
    with pytest.raises(ws["mod"].MaintenanceError, match="UNSUPPORTED"):
        ws["mod"].apply({"schema": 1}, [], assume_quiesced=True)


def test_a_linked_or_special_copy_is_kept(ws):
    real = install_copy(ws, name="real")
    link = ws["roots"] / "s"
    try:
        os.symlink(str(real), link, target_is_directory=True)
    except OSError as exc:
        pytest.skip(f"symlink capability unavailable: {exc}")
    item = classify(ws, link)
    assert item["kind"] == "KEEP" and "plain directory" in item["reason"]


def test_a_link_inside_the_copy_is_kept(ws):
    target = install_copy(ws)
    try:
        os.symlink(str(ws["source"] / "SKILL.md"), target / "linked.md")
    except OSError as exc:
        pytest.skip(f"symlink capability unavailable: {exc}")
    item = classify(ws, target)
    assert item["kind"] == "KEEP" and "unsupported node" in item["reason"], item


@WINDOWS
@pytest.mark.parametrize("which", [1, 2])
def test_a_phase_record_failure_never_moves_the_live_copy_silently(ws, monkeypatch, which):
    mod = ws["mod"]
    target = install_copy(ws)
    item = classify(ws, target)
    original, calls = mod.staging._write_record, []
    def failing(path, payload):
        if path.name == "transaction.json":
            calls.append(payload.get("maintenance_phase"))
            if len(calls) == which:
                raise PermissionError(13, "synthetic record failure")
        return original(path, payload)
    monkeypatch.setattr(mod.staging, "_write_record", failing)
    out = apply(ws, item)
    assert out["outcome"] in ("REFUSED", "FAILED"), out
    assert (target / "SKILL.md").read_bytes() == b"version one\n"


@WINDOWS
@pytest.mark.parametrize("move", ["live", "stage"])
def test_a_sharing_violation_on_either_rename_retains_every_operand(ws, monkeypatch, move):
    mod = ws["mod"]
    target = install_copy(ws)
    item = classify(ws, target)
    original = mod.staging.publish_no_replace
    def sharing(src, dst):
        if (move == "live" and Path(src) == target) or (move == "stage" and Path(dst) == target):
            err = PermissionError(13, "The process cannot access the file because it is being used by another process")
            err.winerror = 32
            raise err
        return original(src, dst)
    monkeypatch.setattr(mod.staging, "publish_no_replace", sharing)
    out = apply(ws, item)
    if move == "live":
        assert out["outcome"] == "FAILED" and out["live_present"] and out["stage_present"], out
    else:
        assert out["outcome"] == "RECOVERY_NEEDED" and out["backup_present"] and out["stage_present"], out


@WINDOWS
def test_delivery_refuses_a_prune_selection_at_process_level(ws, tmp_path):
    """C04 owner, 2026-12-04: no PRUNE inside delivery; the copy stays where it is."""
    target = install_copy(ws)
    item = classify(ws, target, removed=True)
    assert item["kind"] == "PRUNE"
    plan = tmp_path / "plan.json"
    plan.write_text(json.dumps({"schema": 1, "workspace_root": str(ws["w"]), "discovery_roots": [str(ws["roots"])],
                                "manifest_version": "test", "floss_head": "h", "created": "c", "items": [item]}),
                    encoding="utf-8")
    result = subprocess.run([sys.executable, "-I", str(SCRIPTS / "skill_maintenance_publish.py"), "apply", str(plan),
                             "--select", "test:s", "--assume-quiesced"], capture_output=True, text=True)
    assert result.returncode == 1, result.stderr
    outcome = json.loads(result.stdout)["results"][0]
    assert outcome["outcome"] == "REFUSED" and "PRUNE_HELD" in outcome["detail"]
    assert (target / "SKILL.md").read_bytes() == b"version one\n" and records(ws) == []
