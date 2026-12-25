"""Verify the snapshot checks without loading an identity or signing."""

import json
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

REPO = Path(__file__).resolve().parents[3]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from scripts import provenance_anchor as cli


@pytest.mark.parametrize(
    "change", ["missing-leaf", "missing-copy", "changed-damage", "unchanged"]
)
def test_publish_checks_the_snapshot_after_preflight(monkeypatch, tmp_path, change, capsys):
    anchor_path = tmp_path / "anchor.json"
    anchor_path.write_text("fixture predecessor")
    identity = {"aid": "fixture", "leaf_saids": [[0, "prior-leaf"]]}
    damage = {"path": "damaged.json", "sha256": "prior-hash"}
    previous = {
        "v": cli.anchor_lib.ANCHOR_VERSION,
        "merkle_root": "prior-root",
        "packet_count": 1,
        "identities": [identity],
        "unreadable": [damage],
    }
    built = dict(previous)
    if change == "missing-leaf":
        built.update(identities=[], packet_count=0, merkle_root="new-root")
    elif change == "missing-copy":
        previous["identities"] = [{"aid": "fixture", "leaf_saids": [[0, "prior-leaf"]] * 2}]
        previous["packet_count"] = 2
        built.update(identities=[identity], merkle_root="new-root")
    elif change == "changed-damage":
        built["unreadable"] = [{"path": damage["path"], "sha256": "new-hash"}]

    monkeypatch.setattr(cli.anchor_lib, "load_anchor", lambda path: previous)
    monkeypatch.setattr(
        cli.anchor_lib, "verify_anchor", lambda *a, **k: {"status": "VERIFIED"}
    )
    monkeypatch.setattr(cli.anchor_lib, "build_anchor", lambda *a: built)

    def must_not_sign(*args):
        raise AssertionError("A rejected or unchanged snapshot reached identity resolution")

    monkeypatch.setattr(cli, "_resolve_identity", must_not_sign)
    args = SimpleNamespace(
        anchor=anchor_path, provenance_root=tmp_path, force=False,
        identity_dir=tmp_path / "id", allow_new_identity=False, allow_signer_change=False,
    )

    assert cli._publish(args) == (0 if change == "unchanged" else 2)
    assert ("unchanged" if change == "unchanged" else "after preflight") in capsys.readouterr().out
    assert anchor_path.read_text() == "fixture predecessor"


@pytest.mark.parametrize(
    "label",
    ["missing_anchored_leaves", "unreadable_appeared", "unreadable_vanished"],
)
def test_publish_reports_the_findings_that_caused_refusal(monkeypatch, tmp_path, capsys, label):
    anchor_path = tmp_path / "anchor.json"
    anchor_path.write_bytes(b"fixture predecessor")
    previous = {"v": cli.anchor_lib.ANCHOR_VERSION}
    finding = {"path": "fixture.json", "sha256": "fixture-hash"}
    if label == "missing_anchored_leaves":
        finding = {"aid": "fixture", "sequence": 0, "said": "fixture-leaf"}
    monkeypatch.setattr(cli.anchor_lib, "load_anchor", lambda path: previous)
    monkeypatch.setattr(
        cli.anchor_lib,
        "verify_anchor",
        lambda *a, **k: {"status": cli.anchor_lib.ANCHOR_MISMATCH, "findings": {label: [finding]}},
    )

    def must_not_build(*args):
        pytest.fail("A refused anchor reached the snapshot builder")

    monkeypatch.setattr(cli.anchor_lib, "build_anchor", must_not_build)
    args = SimpleNamespace(anchor=anchor_path, provenance_root=tmp_path, force=False)

    assert cli._publish(args) == 2
    assert f"{label}: {json.dumps([finding])}" in capsys.readouterr().out
    assert anchor_path.read_bytes() == b"fixture predecessor"


def _publish_cmd(tmp_path, *publish_args):
    return subprocess.run(
        [
            sys.executable,
            "-B",
            str(REPO / "scripts" / "provenance_anchor.py"),
            "--provenance-root",
            str(tmp_path / "prov"),
            "--identity-dir",
            str(tmp_path / "id"),
            "--anchor",
            str(tmp_path / "anchors" / "anchor.json"),
            "publish",
            *publish_args,
        ],
        text=True,
        capture_output=True,
        check=False,
    )


@pytest.fixture
def published_anchor(tmp_path):
    from packages.activity_log import provenance

    provenance.create_packet(
        [{"kind": "note", "detail": "fixture"}],
        identity_dir=tmp_path / "id",
        output_root=tmp_path / "prov",
    )
    first = _publish_cmd(tmp_path)
    assert first.returncode == 0, first.stdout + first.stderr
    pointer = tmp_path / "anchors" / "anchor.json"
    assert cli.anchor_lib.load_anchor(pointer)
    return pointer


@pytest.mark.parametrize("unreadable", [b"\xff\xfe", b"{invalid", b"[]", b"null"])
def test_publish_keeps_unreadable_predecessor(tmp_path, published_anchor, unreadable):
    series = published_anchor.parent / cli.anchor_lib.SERIES_DIRNAME
    retained = {path.name: path.read_bytes() for path in series.glob("*.json")}
    assert retained
    published_anchor.write_bytes(unreadable)

    result = _publish_cmd(tmp_path)

    assert result.returncode == 2, result.stdout + result.stderr
    assert "unreadable anchor" in result.stdout
    assert "retained anchors" in result.stdout
    assert published_anchor.read_bytes() == unreadable
    assert {path.name: path.read_bytes() for path in series.glob("*.json")} == retained


@pytest.mark.parametrize("inspectable", [True, False])
def test_publish_refuses_when_pointer_absence_is_unproven(
    tmp_path, monkeypatch, capsys, inspectable
):
    anchor_path = tmp_path / "anchor.json"
    anchor_path.write_bytes(b"fixture predecessor")
    original_exists = Path.exists
    original_lstat = Path.lstat

    def exists(path, *args, **kwargs):
        return False if path == anchor_path else original_exists(path, *args, **kwargs)

    def lstat(path, *args, **kwargs):
        if path == anchor_path and not inspectable:
            raise PermissionError("fixture access denied")
        return original_lstat(path, *args, **kwargs)

    def must_not_build(*args):
        pytest.fail("Unproven pointer absence reached the snapshot builder")

    monkeypatch.setattr(Path, "exists", exists)
    monkeypatch.setattr(Path, "lstat", lstat)
    monkeypatch.setattr(cli.anchor_lib, "load_anchor", lambda path: None)
    monkeypatch.setattr(cli.anchor_lib, "build_anchor", must_not_build)
    args = SimpleNamespace(anchor=anchor_path, provenance_root=tmp_path, force=False)

    assert cli._publish(args) == 2
    assert "unreadable anchor" in capsys.readouterr().out
    assert anchor_path.read_bytes() == b"fixture predecessor"


@pytest.mark.parametrize("predecessor", [b"[]", b'{"v":"legacy-fixture"}'])
def test_force_can_replace_unverified_predecessor(tmp_path, published_anchor, predecessor):
    published_anchor.write_bytes(predecessor)

    result = _publish_cmd(tmp_path, "--force")

    assert result.returncode == 0, result.stdout + result.stderr
    assert cli.anchor_lib.load_anchor(published_anchor)


@pytest.fixture
def failed_proof_commit(monkeypatch):
    original_write = Path.write_bytes

    def fail_old_write(path, data):
        if path.suffix == ".ots":
            original_write(path, data[:1])
            raise OSError("injected proof write failure")
        return original_write(path, data)

    def fail_replace(source, destination):
        assert source.read_bytes() == b"new-proof"
        assert destination.suffix == ".ots"
        raise OSError("injected proof write failure")

    monkeypatch.setattr(Path, "write_bytes", fail_old_write)
    from packages.activity_log import atomic_replace

    monkeypatch.setattr(atomic_replace, "replace_with_retry", fail_replace)


def test_publish_commits_proof_before_anchor_records(monkeypatch, tmp_path, failed_proof_commit):
    pointer = tmp_path / "anchor.json"
    root = "E" + "a" * 43
    monkeypatch.setattr(cli, "_resolve_identity", lambda *args: object())
    monkeypatch.setattr(cli.anchor_lib, "build_anchor", lambda *args: {"merkle_root": root})
    monkeypatch.setattr(cli.anchor_lib, "sign_anchor", lambda built, _identity: built)
    monkeypatch.setattr(cli.anchor_lib, "anchor_signature_problem", lambda signed: None)
    monkeypatch.setattr(cli.witness_lib, "stamp_root", lambda *args, **kwargs: {
        "proof": b"new-proof", "digest": "fixture", "attested": [],
    })
    args = SimpleNamespace(
        anchor=pointer, provenance_root=tmp_path, identity_dir=tmp_path / "id",
        force=False, allow_new_identity=False, witness=True, witness_timeout=1.0,
    )

    with pytest.raises(OSError, match="injected proof"):
        cli._publish(args)

    assert not pointer.exists()
    assert not (tmp_path / cli.anchor_lib.SERIES_DIRNAME).exists()
    assert not list(tmp_path.rglob("*.tmp"))


def test_upgrade_failure_keeps_previous_proof(monkeypatch, tmp_path, failed_proof_commit):
    pointer = tmp_path / "anchor.json"
    root = "E" + "a" * 43
    monkeypatch.setattr(cli.anchor_lib, "load_anchor", lambda _: {"merkle_root": root})
    proof = cli.witness_lib.proof_path(tmp_path, root)
    proof.parent.mkdir(parents=True, exist_ok=True)
    with proof.open("wb") as handle:
        handle.write(b"old-proof")
    monkeypatch.setattr(
        cli.witness_lib, "upgrade_proof", lambda *a, **kw: {"proof": b"new-proof"}
    )

    with pytest.raises(OSError, match="injected proof"):
        cli._witness_upgrade(SimpleNamespace(anchor=pointer, witness_timeout=1.0))

    assert proof.read_bytes() == b"old-proof"
    assert not list(tmp_path.rglob("*.tmp"))


def _anchor_command(tmp_path, pointer, command):
    return subprocess.run(
        [
            sys.executable,
            "-B",
            str(REPO / "scripts" / "provenance_anchor.py"),
            "--provenance-root",
            str(tmp_path / "prov"),
            "--anchor",
            str(pointer),
            command,
        ],
        text=True,
        capture_output=True,
        check=False,
    )


@pytest.mark.parametrize("payload", [None, b"\xff", b"{invalid", b"[]", b"null", "directory"])
def test_verify_distinguishes_missing_from_unreadable_anchor(tmp_path, payload):
    pointer = tmp_path / "anchor.json"
    if isinstance(payload, bytes):
        pointer.write_bytes(payload)
    elif payload == "directory":
        pointer.mkdir()

    process = _anchor_command(tmp_path, pointer, "verify")

    assert process.returncode == 3, process.stdout + process.stderr
    verdict = json.loads(process.stdout)
    assert verdict["status"] == cli.anchor_lib.ANCHOR_UNAVAILABLE
    assert verdict["witness"]["status"] == cli.witness_lib.WITNESS_ABSENT
    if payload is None:
        assert verdict["reason"] == "no anchor found"
        assert not pointer.exists()
    else:
        assert "could not read anchor" in verdict["reason"]
        assert pointer.name in verdict["reason"]
        if isinstance(payload, bytes):
            assert pointer.read_bytes() == payload
        else:
            assert pointer.is_dir()


@pytest.mark.parametrize("witnesses", [1, "pending", {"kind": "ots"}])
def test_verify_keeps_store_verdict_with_malformed_witness_claims(tmp_path, witnesses):
    pointer = tmp_path / "anchor.json"
    pointer.write_text(json.dumps({
        "v": cli.anchor_lib.ANCHOR_VERSION,
        "merkle_root": cli.anchor_lib.merkle_root([]),
        "witnesses": witnesses,
    }), encoding="utf-8")

    process = _anchor_command(tmp_path, pointer, "verify")

    assert process.returncode == 3, process.stdout + process.stderr
    verdict = json.loads(process.stdout)
    assert verdict["status"] == cli.anchor_lib.ANCHOR_UNAVAILABLE
    assert verdict["witness"]["status"] == cli.witness_lib.WITNESS_UNAVAILABLE


def test_verify_keeps_store_verdict_with_unreadable_proof(tmp_path, published_anchor):
    anchor = cli.anchor_lib.load_anchor(published_anchor)
    proof = cli.witness_lib.proof_path(published_anchor.parent, anchor["merkle_root"])
    absent = _anchor_command(tmp_path, published_anchor, "verify")
    assert absent.returncode == 0, absent.stdout + absent.stderr
    assert json.loads(absent.stdout)["witness"]["status"] == cli.witness_lib.WITNESS_ABSENT
    proof.mkdir(parents=True)

    result = _anchor_command(tmp_path, published_anchor, "verify")

    assert result.returncode == 0, result.stdout + result.stderr
    document = json.loads(result.stdout)
    assert document["status"] == cli.anchor_lib.VERIFIED
    assert document["witness"]["status"] == cli.witness_lib.WITNESS_UNAVAILABLE
    assert document["witness"]["proof"] == proof.name


def test_witness_upgrade_reports_unreadable_proof(tmp_path, published_anchor):
    anchor = cli.anchor_lib.load_anchor(published_anchor)
    proof = cli.witness_lib.proof_path(published_anchor.parent, anchor["merkle_root"])
    proof.mkdir(parents=True)

    result = _anchor_command(tmp_path, published_anchor, "witness-upgrade")

    assert result.returncode == 3, result.stdout + result.stderr
    assert "cannot read" in result.stdout
    assert not result.stderr
    assert proof.is_dir()


@pytest.mark.parametrize("limit", [1, 200, 8000, 0])
def test_verify_prints_complete_json_under_output_budget(monkeypatch, tmp_path, capsys, limit):
    pointer = tmp_path / "anchor.json"
    anchor = {"signer": "fixture"}
    verdict = {
        "status": cli.anchor_lib.ANCHOR_MISMATCH,
        "anchored_root": "E" + "a" * 43,
        "current_root": "E" + "b" * 43,
        "anchored_packets": 300,
        "current_packets": 295,
        "findings": {"missing_anchored_leaves": [[i, "E" + "a" * 43] for i in range(300)]},
    }
    monkeypatch.setattr(cli.anchor_lib, "load_anchor", lambda _: anchor)
    monkeypatch.setattr(cli.anchor_lib, "verify_anchor", lambda *a, **kw: dict(verdict))
    monkeypatch.setattr(cli, "_witness_state", lambda *a: {"status": "ABSENT"})

    code = cli._verify(SimpleNamespace(
        anchor=pointer, provenance_root=tmp_path, expect_signer=None, no_pin=False,
        identity_dir=tmp_path / "id",
        max_output=limit,
    ))

    output = capsys.readouterr().out.rstrip("\n")
    result = json.loads(output)
    assert code == cli.anchor_lib.EXIT_CODES[cli.anchor_lib.ANCHOR_MISMATCH]
    assert result["status"] == verdict["status"]
    if limit >= 200:
        assert len(output) <= limit
        assert result["anchored_packets"] == verdict["anchored_packets"]
    if limit:
        assert result["truncated"]
    else:
        assert result["findings"] == verdict["findings"]
        assert "truncated" not in result


def test_same_root_migration_preserves_retained_anchor(tmp_path, published_anchor):
    from packages.activity_log import provenance

    current = cli.anchor_lib.load_anchor(published_anchor)
    root = current["merkle_root"]
    series = published_anchor.parent / cli.anchor_lib.SERIES_DIRNAME
    original_file = series / f"{root}.json"
    identity = provenance.load_or_create_identity(tmp_path / "id")
    legacy = cli.anchor_lib.sign_anchor(dict(current, v="fixture-legacy"), identity)
    legacy_bytes = json.dumps(legacy).encode()
    published_anchor.write_bytes(legacy_bytes)
    original_file.write_bytes(legacy_bytes)

    result = _publish_cmd(tmp_path)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "anchor format migration" in result.stdout
    assert original_file.read_bytes() == legacy_bytes
    migrated = cli.anchor_lib.load_anchor(published_anchor)
    assert migrated["merkle_root"] == root
    assert migrated["prev_root"] is None
    assert cli.anchor_lib.load_anchor(series / f"{root}.2.json") == migrated
    assert cli.anchor_lib.load_series(series)[root] == migrated

    provenance.create_packet(
        [{"kind": "note", "detail": "after migration"}],
        identity_dir=tmp_path / "id",
        output_root=tmp_path / "prov",
    )
    growth = _publish_cmd(tmp_path)
    assert growth.returncode == 0, growth.stdout + growth.stderr
    assert cli.anchor_lib.load_anchor(published_anchor)["prev_root"] == root
    check = _anchor_command(tmp_path, published_anchor, "verify")
    assert check.returncode == 0, check.stdout + check.stderr


def test_retained_anchor_ties_use_numeric_suffix(tmp_path):
    root = "E" + "a" * 43
    document = {"merkle_root": root, "v": "test", "generated_at": "2026-11-30T00:00:00Z"}
    for suffix in (".2", ".10", ""):
        (tmp_path / f"{root}{suffix}.json").write_text(
            json.dumps(dict(document, suffix=suffix)), encoding="utf-8"
        )
    assert cli.anchor_lib.load_series(tmp_path)[root]["suffix"] == ".10"


@pytest.mark.parametrize("status", ["ATTESTED_UNVERIFIED", "UNAVAILABLE"])
def test_same_root_publication_keeps_existing_proof(
    tmp_path, published_anchor, monkeypatch, capsys, status,
):
    from packages.activity_log import provenance

    current = cli.anchor_lib.load_anchor(published_anchor)
    root = current["merkle_root"]
    digest = cli.witness_lib.root_digest(root)
    identity = provenance.load_or_create_identity(tmp_path / "id")
    legacy = cli.anchor_lib.sign_anchor(dict(current, v="fixture-legacy"), identity)
    published_anchor.write_text(json.dumps(legacy), encoding="utf-8")
    proof_file = cli.witness_lib.proof_path(published_anchor.parent, root)
    proof_file.parent.mkdir(parents=True, exist_ok=True)
    proof_file.write_bytes(b"existing proof")
    stamp_calls = []

    def stamp(merkle_root, *, timeout):
        stamp_calls.append(merkle_root)
        return {
            "proof": b"fresh pending proof", "digest": digest.hex(),
            "attested": ["fixture calendar"], "failed": [],
        }

    def inspect(proof, *, expected_digest):
        assert expected_digest == digest
        return {
            "status": status if proof == b"existing proof" else "PENDING",
            "reason": "fixture parse error" if status == "UNAVAILABLE" else None,
        }

    monkeypatch.setattr(cli.witness_lib, "stamp_root", stamp)
    monkeypatch.setattr(cli.witness_lib, "inspect_proof", inspect)
    assert cli.main([
        "publish", "--witness", "--anchor", str(published_anchor),
        "--identity-dir", str(tmp_path / "id"),
        "--provenance-root", str(tmp_path / "prov"),
    ]) == 0
    assert proof_file.read_bytes() == b"existing proof"
    assert stamp_calls == []
    new_anchor = cli.anchor_lib.load_anchor(published_anchor)
    assert new_anchor["merkle_root"] == root
    assert new_anchor["v"] == cli.anchor_lib.ANCHOR_VERSION
    assert not new_anchor.get("witnesses")
    assert f"witness: {status}" in capsys.readouterr().out


def test_witness_publication_with_no_sidecar_stamps_and_signs(
    tmp_path, published_anchor, monkeypatch,
):
    from packages.activity_log import provenance

    provenance.create_packet(
        [{"kind": "note", "detail": "trigger new root"}],
        identity_dir=tmp_path / "id",
        output_root=tmp_path / "prov",
    )
    old_root = cli.anchor_lib.load_anchor(published_anchor)["merkle_root"]
    sent = []

    def stamp(root, *, timeout):
        sent.append(root)
        return {
            "proof": b"pending proof", "digest": cli.witness_lib.root_digest(root).hex(),
            "attested": ["fixture calendar"], "failed": [],
        }

    monkeypatch.setattr(cli.witness_lib, "stamp_root", stamp)
    monkeypatch.setattr(cli.witness_lib, "inspect_proof", lambda *a, **k: {"status": "PENDING"})
    assert cli.main([
        "publish", "--witness", "--anchor", str(published_anchor),
        "--identity-dir", str(tmp_path / "id"),
        "--provenance-root", str(tmp_path / "prov"),
    ]) == 0
    head = cli.anchor_lib.load_anchor(published_anchor)
    root = head["merkle_root"]
    assert root != old_root and sent == [root]
    assert cli.anchor_lib.anchor_signature_problem(head) is None
    assert head["witnesses"][0]["calendars"] == ["fixture calendar"]
    assert cli.witness_lib.proof_path(published_anchor.parent, root).read_bytes() == b"pending proof"


@pytest.mark.parametrize("growth", [False, True])
def test_authorized_signer_rotation_starts_a_verifiable_series(
    tmp_path, published_anchor, growth,
):
    from packages.activity_log import provenance

    old = cli.anchor_lib.load_anchor(published_anchor)
    old_bytes = published_anchor.read_bytes()
    series = published_anchor.parent / cli.anchor_lib.SERIES_DIRNAME
    original_file = series / f"{old['merkle_root']}.json"
    new_key_dir = tmp_path / "rotation-key"
    new_key = provenance.load_or_create_identity(new_key_dir)
    if growth:
        provenance.create_packet(
            [{"kind": "note", "detail": "growth before rotation"}],
            identity_dir=tmp_path / "id",
            output_root=tmp_path / "prov",
        )
        refusal = _publish_cmd(tmp_path, "--identity-dir", str(new_key_dir))
        assert refusal.returncode == 3, refusal.stdout + refusal.stderr
        assert published_anchor.read_bytes() == old_bytes

    result = _publish_cmd(tmp_path, "--identity-dir", str(new_key_dir), "--allow-signer-change")
    assert result.returncode == 0, result.stdout + result.stderr
    head = cli.anchor_lib.load_anchor(published_anchor)
    assert head["signer"] == new_key.aid
    assert head["prev_root"] is None and head["prev_generated_at"] is None
    assert (head["merkle_root"] != old["merkle_root"]) is growth
    assert original_file.read_bytes() == old_bytes
    assert cli.anchor_lib.verify_anchor(
        tmp_path / "prov", head, series_dir=series, expected_signer=new_key.aid,
    )["status"] == cli.anchor_lib.VERIFIED
    assert cli.anchor_lib.verify_anchor(
        tmp_path / "prov", head, series_dir=series, expected_signer=old["signer"],
    )["status"] == cli.anchor_lib.ANCHOR_UNAVAILABLE

    repeated = _publish_cmd(tmp_path, "--identity-dir", str(new_key_dir), "--allow-signer-change")
    assert repeated.returncode == 0, repeated.stdout + repeated.stderr
    assert json.loads(repeated.stdout)["status"] == "unchanged"
    assert cli.anchor_lib.load_anchor(published_anchor) == head

    provenance.create_packet(
        [{"kind": "note", "detail": "growth after rotation"}],
        identity_dir=tmp_path / "id",
        output_root=tmp_path / "prov",
    )
    appended = _publish_cmd(tmp_path, "--identity-dir", str(new_key_dir))
    assert appended.returncode == 0, appended.stdout + appended.stderr
    latest = cli.anchor_lib.load_anchor(published_anchor)
    assert latest["prev_root"] == head["merkle_root"]
    assert cli.anchor_lib.verify_anchor(
        tmp_path / "prov", latest, series_dir=series, expected_signer=new_key.aid,
    )["status"] == cli.anchor_lib.VERIFIED

@pytest.mark.parametrize("settles", [True, False])
def test_publish_requires_agreeing_packet_scans(monkeypatch, tmp_path, capsys, settles):
    anchor_path = tmp_path / "anchor.json"
    previous = {
        "v": cli.anchor_lib.ANCHOR_VERSION,
        "merkle_root": cli.anchor_lib._root_of([]),
        "packet_count": 0,
        "identities": [],
        "unreadable": [],
    }
    anchor_path.write_text("fixture predecessor", encoding="utf-8")
    monkeypatch.setattr(cli.anchor_lib, "load_anchor", lambda path: previous)
    monkeypatch.setattr(
        cli.anchor_lib, "verify_anchor", lambda *a, **k: {"status": "VERIFIED"}
    )

    first = ([], [])
    damaged = ([], [{"path": "damaged.json", "sha256": "new-hash"}])
    reads = [first, damaged, first] if not settles else [damaged, first, first]
    readings = iter(reads)
    consumed = []

    def scan(root):
        assert root == tmp_path
        reading = next(readings)
        consumed.append(reading)
        return reading

    def must_not_resolve_identity(*args):
        pytest.fail("Unchanged or unconfirmed snapshot reached identity resolution")

    monkeypatch.setattr(cli.anchor_lib, "scan_packets", scan)
    monkeypatch.setattr(cli, "_resolve_identity", must_not_resolve_identity)
    args = SimpleNamespace(
        anchor=anchor_path, provenance_root=tmp_path, force=False,
        identity_dir=tmp_path / "id", allow_new_identity=False, allow_signer_change=False,
    )

    assert cli._publish(args) == (0 if settles else 4)
    assert consumed == reads
    assert ("unchanged" if settles else "refusing to anchor") in capsys.readouterr().out
    assert anchor_path.read_text(encoding="utf-8") == "fixture predecessor"
    assert not (tmp_path / cli.anchor_lib.SERIES_DIRNAME).exists()

@pytest.mark.parametrize("local_signer", [None, "local-signer"])
def test_legacy_migration_requires_local_authentication(
    monkeypatch, tmp_path, capsys, local_signer,
):
    anchor_path = tmp_path / "anchor.json"
    original = b'{"v":"legacy-fixture"}'
    anchor_path.write_bytes(original)
    identity_dir = tmp_path / "id"
    if local_signer is not None:
        identity_dir.mkdir()
        (identity_dir / "aid").write_text(local_signer, encoding="utf-8")

    checked = []

    def check_signature(anchor, *, expected_signer):
        checked.append((anchor["v"], expected_signer))
        return "signature is unavailable in this legacy fixture"

    def unexpected_build(*args):
        pytest.fail("An unverified legacy anchor reached the build step")

    monkeypatch.setattr(cli.anchor_lib, "anchor_signature_problem", check_signature)
    monkeypatch.setattr(cli.anchor_lib, "build_anchor", unexpected_build)
    args = SimpleNamespace(
        anchor=anchor_path, provenance_root=tmp_path, force=False,
        identity_dir=identity_dir, allow_new_identity=True, allow_signer_change=False,
    )

    assert cli._publish(args) == 2
    assert "refusing to migrate" in capsys.readouterr().out
    assert checked == ([("legacy-fixture", local_signer)] if local_signer else [])
    assert anchor_path.read_bytes() == original
    assert not (identity_dir / "private.key").exists()
    assert not (tmp_path / cli.anchor_lib.SERIES_DIRNAME).exists()


def test_legacy_migration_refuses_identity_change_after_preflight(
    monkeypatch, tmp_path, capsys,
):
    anchor_path = tmp_path / "anchor.json"
    original = b'{"v":"legacy-fixture"}'
    anchor_path.write_bytes(original)
    identity_dir = tmp_path / "id"
    identity_dir.mkdir()
    (identity_dir / "aid").write_text("local-signer", encoding="utf-8")

    def check_signature(anchor, *, expected_signer):
        assert expected_signer == "local-signer"
        return None

    monkeypatch.setattr(cli.anchor_lib, "anchor_signature_problem", check_signature)
    monkeypatch.setattr(cli, "_resolve_identity", lambda *a: SimpleNamespace(aid="changed"))
    args = SimpleNamespace(
        anchor=anchor_path, provenance_root=tmp_path, force=False,
        identity_dir=identity_dir, allow_new_identity=False, allow_signer_change=True,
    )

    assert cli._publish(args) == 2
    assert "differs from the pinned signer" in capsys.readouterr().out
    assert anchor_path.read_bytes() == original
    assert not (tmp_path / cli.anchor_lib.SERIES_DIRNAME).exists()


@pytest.mark.parametrize(
    ("has_local", "explicit", "no_pin", "expected"),
    [
        (True, None, False, "local-signer"),
        (False, None, False, "stored-signer"),
        (True, "explicit-signer", False, "explicit-signer"),
        (True, None, True, None),
        (True, "explicit-signer", True, "explicit-signer"),
    ],
)
def test_verify_signer_precedence(
    monkeypatch, tmp_path, has_local, explicit, no_pin, expected,
):
    pointer = tmp_path / "anchor.json"
    identity_dir = tmp_path / "id"
    if has_local:
        identity_dir.mkdir()
        (identity_dir / "aid").write_text("local-signer\n", encoding="utf-8")
    stored = {"signer": "stored-signer"}
    monkeypatch.setattr(cli.anchor_lib, "load_anchor", lambda path: stored)
    monkeypatch.setattr(cli, "_witness_state", lambda *a: {})

    def verify(root, anchor, *, expected_signer, series_dir):
        assert anchor is stored
        assert expected_signer == expected
        return {"status": cli.anchor_lib.VERIFIED}

    monkeypatch.setattr(cli.anchor_lib, "verify_anchor", verify)
    assert cli._verify(SimpleNamespace(
        anchor=pointer, provenance_root=tmp_path, identity_dir=identity_dir,
        expect_signer=explicit, no_pin=no_pin, max_output=0,
    )) == 0
    assert not (identity_dir / "private.key").exists()
    assert identity_dir.exists() == has_local


@pytest.mark.parametrize("selection", ["default", "custom", "explicit"])
def test_verify_cli_scopes_workspace_pin(monkeypatch, tmp_path, selection):
    pointer = tmp_path / "anchor.json"
    store = tmp_path / "store"
    identity_dir = tmp_path / "workspace-id"
    identity_dir.mkdir()
    (identity_dir / "aid").write_text("workspace-signer", encoding="utf-8")
    selected = tmp_path / "selected-id"
    selected.mkdir()
    (selected / "aid").write_text("selected-signer", encoding="utf-8")
    monkeypatch.setattr(cli, "DEFAULT_ANCHOR_PATH", pointer)
    monkeypatch.setattr(cli, "DEFAULT_PROVENANCE_ROOT", store)
    monkeypatch.setattr(cli, "DEFAULT_IDENTITY_DIR", identity_dir)
    monkeypatch.setattr(cli.anchor_lib, "load_anchor", lambda path: {"signer": "stored"})
    monkeypatch.setattr(cli, "_witness_state", lambda *a: {})
    expected = {"default": "workspace-signer", "custom": "stored", "explicit": "selected-signer"}

    def verify(root, anchor, *, expected_signer, series_dir):
        assert expected_signer == expected[selection]
        return {"status": cli.anchor_lib.VERIFIED}

    monkeypatch.setattr(cli.anchor_lib, "verify_anchor", verify)
    args = ["verify"]
    if selection != "default":
        args += ["--anchor", str(tmp_path / "other.json")]
    if selection == "explicit":
        args += ["--identity-dir", str(selected)]
    assert cli.main(args) == 0


@pytest.mark.parametrize("settles", [True, False])
def test_publish_preflight_requires_agreeing_scans(
    monkeypatch, tmp_path, published_anchor, capsys, settles,
):
    store = tmp_path / "prov"
    clean = cli.anchor_lib.scan_packets(store)
    changed = (clean[0], [{"path": "transient.json", "sha256": "different"}])
    reads = [changed, clean, clean, clean, clean] if settles else [changed, clean, changed]
    snapshots = iter(reads)
    observed = []
    before = published_anchor.read_bytes()

    def scan(root):
        assert root == store
        snapshot = next(snapshots)
        observed.append(snapshot)
        return snapshot

    def must_not_sign(*args):
        pytest.fail("Preflight disagreement or unchanged input reached signing")

    monkeypatch.setattr(cli.anchor_lib, "scan_packets", scan)
    monkeypatch.setattr(cli, "_resolve_identity", must_not_sign)
    args = SimpleNamespace(
        anchor=published_anchor, provenance_root=store, force=False,
        identity_dir=tmp_path / "id", allow_new_identity=False, allow_signer_change=False,
    )

    assert cli._publish(args) == (0 if settles else 2)
    output = capsys.readouterr().out
    assert ("unchanged" if settles else "no two consecutive packet scans agreed") in output
    assert observed == reads
    assert published_anchor.read_bytes() == before
