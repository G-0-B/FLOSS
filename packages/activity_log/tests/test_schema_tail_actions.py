"""tail_actions and activity-log rows `except json.JSONDecodeError` did not
cover.

tail_actions skips a line it cannot parse, so one bad row costs one row. Four
shapes got past that: invalid UTF-8 (UnicodeDecodeError from read_text), an
integer past CPython's 4300-digit limit (a plain ValueError) and nesting past
the recursion limit (RecursionError) escaped the handler, and a row that parses
to a non-object failed at `.get` under a kind filter, or was returned to a
caller promised a list of dicts without one.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

FLOSS_ROOT = Path(__file__).resolve().parents[3]
if str(FLOSS_ROOT) not in sys.path:
    sys.path.insert(0, str(FLOSS_ROOT))

from packages.activity_log import schema  # noqa: E402


@pytest.mark.parametrize("kind_filter", [None, "router_decision"])
@pytest.mark.parametrize(
    "bad_row",
    [
        b'{"n": ' + b"9" * 5000 + b"}",
        b"[" * 100_000 + b"]" * 100_000,
        b"[]",
        b"null",
        b'"a string"',
    ],
    ids=[
        "integer-past-the-digit-limit",
        "nesting-past-the-recursion-limit",
        "list",
        "null",
        "string",
    ],
)
def test_a_malformed_row_is_skipped(tmp_path, monkeypatch, bad_row, kind_filter):
    good = {"kind": "router_decision", "action_id": "good"}
    log = tmp_path / "activity.jsonl"
    log.write_bytes(b"\n".join([bad_row, json.dumps(good).encode(), bad_row, b""]))
    monkeypatch.setattr(schema, "ACTIVITY_LOG", log)

    assert schema.tail_actions(kind_filter=kind_filter) == [good]


@pytest.mark.parametrize(
    "separator", [" ", " ", "\x85"], ids=["U+2028", "U+2029", "U+0085"]
)
def test_a_row_with_a_unicode_line_separator_round_trips(
    tmp_path, monkeypatch, separator
):
    """append_action writes with ensure_ascii=False, so these three reach the
    file raw. str.splitlines() breaks a row on them as well as on newline, and
    both halves then fail to parse, which dropped a recorded action."""
    plain = {"kind": "router_decision", "action_id": "plain"}
    split_prone = {
        "kind": "router_decision",
        "action_id": "split-prone",
        "inputs": {"prompt": f"a{separator}b"},
    }
    log = tmp_path / "activity.jsonl"
    log.write_text(
        "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in [plain, split_prone]),
        encoding="utf-8",
    )
    monkeypatch.setattr(schema, "ACTIVITY_LOG", log)

    assert schema.tail_actions() == [plain, split_prone]


def test_a_log_with_invalid_utf8_reads_as_no_log(tmp_path, monkeypatch):
    """read_text decodes the whole file, so one bad byte makes all of it
    unreadable -- the case tail_actions already returns `[]` for on OSError."""
    log = tmp_path / "activity.jsonl"
    log.write_bytes(b'{"kind": "x"}\n\xff\xfe\n')
    monkeypatch.setattr(schema, "ACTIVITY_LOG", log)

    assert schema.tail_actions() == []
