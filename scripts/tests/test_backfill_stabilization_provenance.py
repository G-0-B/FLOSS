"""existing_commit_activity_ids and packets `except json.JSONDecodeError` did
not cover.

The backfill skips any provenance packet it cannot read, so one bad packet
costs one packet. Four shapes got past that: invalid UTF-8 (UnicodeDecodeError
from read_text), an integer past CPython's 4300-digit limit (a plain
ValueError) and nesting past the recursion limit (RecursionError) escaped the
handler, and a packet that parses to a non-object failed at `.get`. Any of them
aborted the backfill before it wrote anything.
"""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pytest

FLOSS_ROOT = Path(__file__).resolve().parents[2]


def load_backfill_module():
    spec = importlib.util.spec_from_file_location(
        "backfill_stabilization_provenance_under_test",
        FLOSS_ROOT / "scripts" / "backfill_stabilization_provenance.py",
    )
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules["backfill_stabilization_provenance_under_test"] = module
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize(
    "payload",
    [
        b"\xff\xfe not utf-8",
        b'{"n": ' + b"9" * 5000 + b"}",
        b"[" * 100_000 + b"]" * 100_000,
        b"[]",
        b"null",
        b'"a string"',
    ],
    ids=[
        "invalid-utf8",
        "integer-past-the-digit-limit",
        "nesting-past-the-recursion-limit",
        "list",
        "null",
        "string",
    ],
)
def test_an_unreadable_packet_is_skipped(tmp_path, monkeypatch, payload):
    backfill = load_backfill_module()
    good = {"a": [{"prov_o_activity_id": "commit:abc123"}]}
    (tmp_path / "good.json").write_text(json.dumps(good), encoding="utf-8")
    (tmp_path / "bad.json").write_bytes(payload)
    monkeypatch.setattr(backfill, "PROVENANCE_ROOT", tmp_path)

    assert backfill.existing_commit_activity_ids() == {"commit:abc123"}
