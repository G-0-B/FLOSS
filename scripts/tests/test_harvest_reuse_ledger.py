"""fetch_upstream_metadata and `gh api` output `except json.JSONDecodeError`
did not cover.

The metadata comes from the GitHub API, input the repository does not
control. The function returns `{"error": ...}` for output it cannot use, and
its caller reads the result with `.get`. An integer past CPython's 4300-digit
limit (a plain ValueError) and nesting past the recursion limit
(RecursionError) escaped the handler, and output that parses to a non-object
was returned and then failed at the caller's `.get`. Invalid UTF-8 is not a
case here: `subprocess.run(text=True)` decodes before json.loads sees a str.
"""

from __future__ import annotations

import importlib.util
import subprocess
import sys
from pathlib import Path

import pytest

FLOSS_ROOT = Path(__file__).resolve().parents[2]


def load_harvest_module():
    spec = importlib.util.spec_from_file_location(
        "harvest_reuse_ledger_under_test",
        FLOSS_ROOT / "scripts" / "harvest_reuse_ledger.py",
    )
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules["harvest_reuse_ledger_under_test"] = module
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize(
    "stdout",
    [
        '{"n": ' + "9" * 5000 + "}",
        "[" * 100_000 + "]" * 100_000,
        "[]",
        "null",
        '"a string"',
    ],
    ids=[
        "integer-past-the-digit-limit",
        "nesting-past-the-recursion-limit",
        "list",
        "null",
        "string",
    ],
)
def test_unusable_gh_output_is_an_error_record(monkeypatch, stdout):
    harvest = load_harvest_module()
    monkeypatch.setattr(
        harvest.subprocess,
        "run",
        lambda *a, **k: subprocess.CompletedProcess(a, 0, stdout=stdout, stderr=""),
    )

    metadata = harvest.fetch_upstream_metadata(
        harvest.ForkTarget(owner="owner", repo="repo", url="https://example.invalid")
    )

    assert "error" in metadata


def test_valid_gh_metadata_is_returned(monkeypatch):
    harvest = load_harvest_module()
    stdout = '{"name": "fixture", "license": "MIT"}'
    monkeypatch.setattr(
        harvest.subprocess,
        "run",
        lambda *a, **k: subprocess.CompletedProcess(a, 0, stdout=stdout, stderr=""),
    )
    target = harvest.ForkTarget(owner="owner", repo="fixture", url="https://example.invalid")

    assert harvest.fetch_upstream_metadata(target) == {"name": "fixture", "license": "MIT"}
