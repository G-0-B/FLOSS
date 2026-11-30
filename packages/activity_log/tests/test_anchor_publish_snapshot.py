"""Verify the snapshot checks without loading an identity or signing."""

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
