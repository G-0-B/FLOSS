"""Review report input filtering."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT = REPO_ROOT / "scripts" / "review_independence.py"


def load_module():
    if str(REPO_ROOT) not in sys.path:
        sys.path.insert(0, str(REPO_ROOT))
    spec = importlib.util.spec_from_file_location("review_independence", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize(
    "payload",
    [
        b"\xff\xfe not utf-8",
        b'{"reviewer": ' + b"9" * 5000 + b"}",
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
def test_an_unreadable_review_file_is_skipped_not_raised(tmp_path, capsys, payload):
    module = load_module()
    bad = tmp_path / "bad.json"
    bad.write_bytes(payload)

    assert module.main([str(bad)]) == 2
    assert "skipping" in capsys.readouterr().err


def test_a_valid_review_still_reaches_the_report(tmp_path, monkeypatch):
    module = load_module()
    good = tmp_path / "good.json"
    good.write_text('{"reviewer": {"model_selected": "fixture"}, "findings": []}')
    bad = tmp_path / "bad.json"
    bad.write_bytes(b"\xff")
    seen = []

    def report(reviews, adjudication):
        seen.extend(review["label"] for review in reviews)
        assert adjudication is None
        return 0

    monkeypatch.setattr(module, "report", report)

    assert module.main([str(bad), str(good)]) == 0
    assert seen == ["fixture"]
