"""get_recent_decisions and activity-log rows `except json.JSONDecodeError`
did not cover.

The tool reads the router's activity log back row by row. Four shapes got
past that handler: invalid UTF-8 (UnicodeDecodeError from read_text), an
integer past CPython's 4300-digit limit (a plain ValueError), nesting past the
recursion limit (RecursionError), and valid JSON that is not an object, which
parses and then fails at `.pop`. Each raised out of an MCP tool whose contract
is a JSON string.
"""

from __future__ import annotations

import importlib
import json
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[3]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))


@pytest.fixture
def mcp_server(monkeypatch, tmp_path):
    # Importing the server loads the checkout's `.env` into os.environ. Point
    # it at nothing so this test cannot change provider credentials for the
    # rest of the run.
    monkeypatch.setenv("FLOSS_ENV_PATH", str(tmp_path / "no.env"))
    module = importlib.import_module("packages.reasoning_ensemble.mcp_server")
    monkeypatch.setattr(module, "ACTIVITY_LOG", tmp_path / "activity.jsonl")
    return module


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
def test_a_malformed_activity_row_is_skipped(mcp_server, bad_row):
    good = {"prompt_hash": "good"}
    mcp_server.ACTIVITY_LOG.write_bytes(
        b"\n".join([bad_row, json.dumps(good).encode(), bad_row, b""])
    )

    assert json.loads(mcp_server.get_recent_decisions()) == [good]


@pytest.mark.parametrize(
    "separator", [" ", " ", "\x85"], ids=["U+2028", "U+2029", "U+0085"]
)
def test_a_row_with_a_unicode_line_separator_round_trips(mcp_server, separator):
    """The router writes with ensure_ascii=False, so these three reach the
    file raw. str.splitlines() breaks a row on them as well as on newline, and
    both halves then fail to parse, which dropped a decision from the tool."""
    plain = {"prompt_hash": "plain"}
    split_prone = {"prompt_hash": "split-prone", "reason": f"a{separator}b"}
    mcp_server.ACTIVITY_LOG.write_text(
        "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in [plain, split_prone]),
        encoding="utf-8",
    )

    assert json.loads(mcp_server.get_recent_decisions()) == [split_prone, plain]


def test_an_activity_log_with_invalid_utf8_is_a_read_error(mcp_server):
    """read_text decodes the whole file, so one bad byte makes all of it
    unreadable -- the case the tool already reports as a read failure."""
    mcp_server.ACTIVITY_LOG.write_bytes(b'{"prompt_hash": "good"}\n\xff\xfe\n')

    result = json.loads(mcp_server.get_recent_decisions())

    assert "activity log read failed" in result["error"]
