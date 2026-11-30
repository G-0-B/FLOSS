"""Verify the snapshot checks without loading an identity or signing."""

import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

REPO = Path(__file__).resolve().parents[3]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from scripts import provenance_anchor as cli


@pytest.mark.parametrize("change", ["missing-leaf", "changed-damage", "unchanged"])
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
        identity_dir=tmp_path / "id", allow_new_identity=False,
    )

    assert cli._publish(args) == (0 if change == "unchanged" else 2)
    assert ("unchanged" if change == "unchanged" else "after preflight") in capsys.readouterr().out
    assert anchor_path.read_text() == "fixture predecessor"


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


def test_force_can_replace_unreadable_predecessor(tmp_path, published_anchor):
    published_anchor.write_bytes(b"[]")

    result = _publish_cmd(tmp_path, "--force")

    assert result.returncode == 0, result.stdout + result.stderr
    assert cli.anchor_lib.load_anchor(published_anchor)
