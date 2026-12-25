"""Router input that `except json.JSONDecodeError` did not cover.

Four shapes get past that handler: invalid UTF-8 (UnicodeDecodeError), an
integer past CPython's 4300-digit limit (a plain ValueError), nesting past the
recursion limit (RecursionError), and valid JSON that is not an object, which
parses and then raises AttributeError at the first `.get`. The materializers
closed this gap in 5df214c. These tests cover the activity log the Tier-4 bias reads.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[3]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from packages.reasoning_ensemble import router  # noqa: E402

_UNREADABLE_JSON = [
    b"\xff\xfe not utf-8",
    b'{"n": ' + b"9" * 5000 + b"}",
    b"[" * 100_000 + b"]" * 100_000,
]
_UNREADABLE_IDS = [
    "invalid-utf8",
    "integer-past-the-digit-limit",
    "nesting-past-the-recursion-limit",
]
_NOT_AN_OBJECT = [b"[]", b"null", b'"a string"']
_NOT_AN_OBJECT_IDS = ["list", "null", "string"]


@pytest.mark.parametrize(
    "bad_row",
    [*_UNREADABLE_JSON[1:], *_NOT_AN_OBJECT],
    ids=[*_UNREADABLE_IDS[1:], *_NOT_AN_OBJECT_IDS],
)
def test_a_malformed_activity_row_is_skipped(monkeypatch, tmp_path, bad_row):
    """check_tier4_similarity_bias calls `.get` on every row, so a row that is
    not an object must not reach it, and one bad row must not hide the rest."""
    good = {"prompt_hash": "good"}
    log = tmp_path / "activity.jsonl"
    log.write_bytes(b"\n".join([bad_row, json.dumps(good).encode(), bad_row, b""]))
    monkeypatch.setattr(router, "ACTIVITY_LOG", log)

    assert router._read_activity_tail() == [good]


@pytest.mark.parametrize(
    "separator", [" ", " ", "\x85"], ids=["U+2028", "U+2029", "U+0085"]
)
def test_a_row_with_a_unicode_line_separator_round_trips(
    monkeypatch, tmp_path, separator
):
    """append_activity writes with ensure_ascii=False, so these three reach the
    file raw. str.splitlines() breaks a row on them as well as on newline, and
    both halves then fail to parse, which dropped a row the router wrote."""
    plain = {"prompt_hash": "plain"}
    split_prone = {"prompt_hash": "split-prone", "reason": f"a{separator}b"}
    log = tmp_path / "activity.jsonl"
    log.write_text(
        "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in [plain, split_prone]),
        encoding="utf-8",
    )
    monkeypatch.setattr(router, "ACTIVITY_LOG", log)

    assert router._read_activity_tail() == [split_prone, plain]


def test_an_activity_log_with_invalid_utf8_reads_as_no_log(monkeypatch, tmp_path):
    """read_text decodes the whole file, so one bad byte makes all of it
    unreadable. The reader already treats an unreadable log (OSError) as no
    log; invalid UTF-8 is the same case, not a crash."""
    log = tmp_path / "activity.jsonl"
    log.write_bytes(json.dumps({"prompt_hash": "good"}).encode() + b"\n\xff\xfe\n")
    monkeypatch.setattr(router, "ACTIVITY_LOG", log)

    assert router._read_activity_tail() == []

class _Reply:
    def __init__(self, body: bytes):
        self._body = body

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def read(self) -> bytes:
        return self._body


@pytest.mark.parametrize(
    "body",
    [*_UNREADABLE_JSON, *_NOT_AN_OBJECT],
    ids=[*_UNREADABLE_IDS, *_NOT_AN_OBJECT_IDS],
)
@pytest.mark.parametrize("valid_embedding", [False, True])
def test_a_malformed_ollama_reply_falls_back_instead_of_raising(
    monkeypatch, tmp_path, body, valid_embedding
):
    """Both Ollama calls in classify() -- the embed step and the router model
    -- have a documented fallback for a bad reply. These shapes skipped both
    handlers and raised out of classify()."""
    replies = iter([b'{"embedding": [1.0]}' if valid_embedding else body, body])

    def reply(*_args, **_kwargs):
        return _Reply(next(replies))

    monkeypatch.setattr(router.urllib.request, "urlopen", reply)
    monkeypatch.setattr(router, "ACTIVITY_LOG", tmp_path / "activity.jsonl")
    monkeypatch.setattr(router, "append_activity", lambda *a, **k: None)

    decision = router.classify("route this prompt")

    assert decision.mode == "single_strong"
    assert decision.bias_applied == "fallback_on_error"
