"""_load_dynamic_slate and slate shapes its handler did not cover.

The poller reads the same next_slate.json the heartbeat signs, and promises to
fall back to the static slate "on any read/parse/age failure". It caught
ValueError, which covers invalid UTF-8 and an integer past CPython's 4300-digit
limit, but not RecursionError from nesting past the recursion limit, and a
slate that parses to a non-object failed at `.get`. The heartbeat's reader of
the same file was fixed for both; this is the other reader.
"""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pytest

FLOSS_ROOT = Path(__file__).resolve().parents[2]


def load_poll_module():
    spec = importlib.util.spec_from_file_location(
        "poll_high_roi_actions_under_test",
        FLOSS_ROOT / "scripts" / "poll_high_roi_actions.py",
    )
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules["poll_high_roi_actions_under_test"] = module
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize(
    "payload",
    [
        b"\xff\xfe not utf-8",
        b'{"n": ' + b"9" * 5000 + b"}",
        b"[" * (sys.getrecursionlimit() + 100) + b"]" * (sys.getrecursionlimit() + 100),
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
def test_an_unreadable_slate_falls_back_to_static(tmp_path, monkeypatch, payload):
    poll = load_poll_module()
    slate = tmp_path / "next_slate.json"
    slate.write_bytes(payload)
    monkeypatch.setattr(poll, "DYNAMIC_SLATE_PATH", slate)

    assert poll.candidate_claims()[0]["slug"] == "provider-diversity-policy"


def test_fresh_object_overrides_static_slate(tmp_path, monkeypatch):
    poll = load_poll_module()
    slate = tmp_path / "next_slate.json"
    item = {
        "slug": "fixture-slate",
        "proposal_type": "ConfigChange",
        "summary": "Fixture",
        "body": "Synthetic eligible proposal",
        "evidence": [],
    }
    slate.write_text(json.dumps({"poll_compatible": [item]}), encoding="utf-8")
    monkeypatch.setattr(poll, "DYNAMIC_SLATE_PATH", slate)
    assert poll.candidate_claims() == [item]
