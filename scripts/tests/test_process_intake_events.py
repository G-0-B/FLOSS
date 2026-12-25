"""The intake consolidator's summary read and input `except json.JSONDecodeError`
did not cover.

recent_processed skips a processed event it cannot read, so one bad file costs
one row of the summary. Four shapes got past that: invalid UTF-8
(UnicodeDecodeError from read_text), an integer past CPython's 4300-digit
limit (a plain ValueError) and nesting past the recursion limit
(RecursionError) escaped the handler, and valid JSON that is not an object
was returned and then failed at build_summary's `.get`. Either way the summary
for every other event was lost.
"""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pytest

FLOSS_ROOT = Path(__file__).resolve().parents[2]


def load_intake_module():
    spec = importlib.util.spec_from_file_location(
        "process_intake_events_under_test",
        FLOSS_ROOT / "scripts" / "process_intake_events.py",
    )
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules["process_intake_events_under_test"] = module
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
def test_an_unreadable_processed_event_is_skipped_in_the_summary(tmp_path, payload):
    intake = load_intake_module()
    good = {"event_type": "modified", "watch_domain": "docs"}
    (tmp_path / "a-good.json").write_text(json.dumps(good), encoding="utf-8")
    (tmp_path / "b-bad.json").write_bytes(payload)

    recent = intake.recent_processed(tmp_path, limit=10)
    summary, _markdown = intake.build_summary(recent)

    assert recent == [good]
    assert summary["by_domain"] == {"docs": 1}


def test_process_once_publishes_summary_when_a_processed_file_disappears(tmp_path, monkeypatch):
    intake = load_intake_module()
    intake.ensure_dirs(tmp_path)
    paths = intake.queue_paths(tmp_path)
    good = {"event_type": "modified", "watch_domain": "docs"}
    intake.write_json(paths["processed"] / "a-good.json", good)
    intake.write_json(paths["processed"] / "b-gone.json", good)
    original_load = intake.load_json

    def load_with_disappearing_file(path):
        if path.name == "b-gone.json":
            path.unlink()
        return original_load(path)

    monkeypatch.setattr(intake, "load_json", load_with_disappearing_file)

    assert intake.process_once(tmp_path, limit=1, summary_depth=10) == 0
    summary = original_load(paths["summary_json"])
    assert summary["recent"] == [good]
    assert summary["by_domain"] == {"docs": 1}
    assert paths["summary_md"].read_text(encoding="utf-8")


@pytest.mark.parametrize("kind", ["json", "markdown"])
def test_failed_output_replace_keeps_prior_snapshot(tmp_path, monkeypatch, kind):
    intake = load_intake_module()
    from packages.activity_log import atomic_replace

    path = tmp_path / f"summary.{kind}"
    original_write = Path.write_text
    original_write(path, "previous snapshot", encoding="utf-8")

    def fail_direct_write(destination, text, *args, **kwargs):
        assert destination == path
        original_write(destination, text[:1], *args, **kwargs)
        raise OSError("injected output failure")

    def fail_replace(source, destination):
        assert destination == path
        assert "next snapshot" in source.read_text(encoding="utf-8")
        raise OSError("injected output failure")

    monkeypatch.setattr(Path, "write_text", fail_direct_write)
    monkeypatch.setattr(atomic_replace, "replace_with_retry", fail_replace)
    with pytest.raises(OSError, match="injected output failure"):
        if kind == "json":
            intake.write_json(path, {"contents": "next snapshot"})
        else:
            intake.write_text(path, "next snapshot")

    assert path.read_text(encoding="utf-8") == "previous snapshot"
    assert list(tmp_path.iterdir()) == [path]


@pytest.mark.parametrize("failure", ["input", "output"])
def test_failed_event_retains_original_bytes(tmp_path, monkeypatch, failure):
    intake = load_intake_module()
    intake.ensure_dirs(tmp_path)
    paths = intake.queue_paths(tmp_path)
    raw = b"{invalid" if failure == "input" else b'{"watch_domain":"docs"}'
    event = paths["incoming"] / "sample.json"
    event.write_bytes(raw)
    original_write = intake.write_json

    def write_with_failed_output(path, payload):
        if failure == "output" and path.parent == paths["processed"]:
            raise OSError("injected processed write failure")
        return original_write(path, payload)

    monkeypatch.setattr(intake, "write_json", write_with_failed_output)

    assert intake.process_once(tmp_path, limit=1, summary_depth=10) == 0
    failure_record = intake.load_json(paths["failed"] / event.name)
    preserved = Path(failure_record["source_file"])
    assert preserved.is_relative_to(paths["failed"])
    assert preserved.read_bytes() == raw
    assert not list(paths["processed"].glob("*.json"))
    assert not list(paths["processing"].glob("*.json"))
