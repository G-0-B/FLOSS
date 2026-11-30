import json
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts import consume_digest_queue as consumer


@pytest.fixture
def queue(tmp_path, monkeypatch):
    events = tmp_path / "events" / "processed"
    events.mkdir(parents=True)
    output = tmp_path / "digests"
    monkeypatch.setattr(consumer, "EVENT_ROOT", events.parent)
    monkeypatch.setattr(consumer, "DIGEST_OUTPUT_DIR", output)
    monkeypatch.setattr(consumer, "RETRY_STATE_FILE", output / "retry_state.json", raising=False)
    monkeypatch.setattr(consumer, "WORKSPACE_ROOT", tmp_path, raising=False)

    def add(name):
        artifact = tmp_path / f"{name}.md"
        artifact.write_text("Synthetic intake.", encoding="utf-8")
        (events / f"{name}.json").write_text(
            json.dumps(
                {
                    "event_id": name,
                    "abs_path": str(artifact),
                    "recommended_actions": ["digest_artifact"],
                }
            ),
            encoding="utf-8",
        )

    return add, output


def set_clock(monkeypatch, *ticks):
    monkeypatch.setattr(
        consumer, "time", SimpleNamespace(monotonic=iter(ticks).__next__), raising=False
    )


def test_leaves_artifact_queued_when_worker_cannot_fit(queue, monkeypatch):
    add, output = queue
    add("paper")
    set_clock(monkeypatch, 0.0, 165.01)

    def unexpected_worker(*_args, **_kwargs):
        pytest.fail("Started a worker without a full timeout left in the tick")

    monkeypatch.setattr(consumer.subprocess, "run", unexpected_worker)

    assert consumer.main() == 0
    assert not list(output.glob("*_digest.json"))


def test_launches_with_exactly_one_worker_budget_left(queue, monkeypatch):
    add, output = queue
    add("paper")
    set_clock(monkeypatch, 0.0, 165.0)

    def worker(args, **kwargs):
        assert kwargs["timeout"] == 75.0
        return subprocess.CompletedProcess(args, 0, stdout='{"status": "PROCESSED"}', stderr="")

    monkeypatch.setattr(consumer.subprocess, "run", worker)

    assert consumer.main() == 0
    assert json.loads((output / "paper_digest.json").read_bytes()) == {"status": "PROCESSED"}


def test_worker_timeout_keeps_artifact_retryable_and_lets_next_run(queue, monkeypatch):
    add, output = queue
    add("001-older")
    add("002-newer")
    set_clock(monkeypatch, 0.0, 0.0, 75.0)
    names = []

    def worker(args, **kwargs):
        names.append(Path(args[-1]).stem)
        if names[-1] == "002-newer":
            raise subprocess.TimeoutExpired(args, 75.0)
        assert kwargs["timeout"] == 75.0
        return subprocess.CompletedProcess(args, 0, stdout='{"status": "PROCESSED"}', stderr="")

    monkeypatch.setattr(consumer.subprocess, "run", worker)

    assert consumer.main() == 0
    assert names == ["002-newer", "001-older"]
    assert not (output / "002-newer_digest.json").exists()
    assert (output / "001-older_digest.json").is_file()


@pytest.mark.parametrize("artifact_kind", ["outside", "relative", "directory", "missing"])
def test_skips_ineligible_path_and_processes_workspace_file(queue, monkeypatch, artifact_kind):
    add, output = queue
    events = consumer.EVENT_ROOT / "processed"
    root = consumer.WORKSPACE_ROOT
    workspace = root / "workspace"
    workspace.mkdir()
    monkeypatch.setattr(consumer, "WORKSPACE_ROOT", workspace)
    monkeypatch.chdir(workspace)

    add("001-eligible")
    artifact = workspace / "001-eligible.md"
    (root / artifact.name).replace(artifact)
    eligible_event = events / "001-eligible.json"
    payload = json.loads(eligible_event.read_bytes())
    payload["abs_path"] = str(artifact.resolve())
    eligible_event.write_text(json.dumps(payload), encoding="utf-8")

    outside = root / "outside.md"
    outside.write_text("Synthetic outside input.", encoding="utf-8")
    paths = {
        "outside": str(outside),
        "relative": artifact.name,
        "directory": str(workspace),
        "missing": str(workspace / "missing.md"),
    }
    (events / "002-ineligible.json").write_text(
        json.dumps({**payload, "event_id": "002-ineligible", "abs_path": paths[artifact_kind]}),
        encoding="utf-8",
    )
    set_clock(monkeypatch, 0.0, 0.0, 0.0)
    launched = []

    def worker(args, **_kwargs):
        launched.append(args[-1])
        return subprocess.CompletedProcess(args, 0, stdout='{"status": "PROCESSED"}', stderr="")

    monkeypatch.setattr(consumer.subprocess, "run", worker)

    assert consumer.main() == 0
    assert launched == [str(artifact.resolve())]
    assert not (output / "002-ineligible_digest.json").exists()
    assert (output / "001-eligible_digest.json").is_file()


@pytest.mark.parametrize("invalid_result", ["worker diagnostic", "[]", "null"])
def test_invalid_worker_result_leaves_event_for_retry(queue, monkeypatch, invalid_result):
    add, output = queue
    add("paper")
    set_clock(monkeypatch, 0.0, 0.0, 0.0, 0.0)
    valid_result = '{"status": "PROCESSED", "claims": []}'
    results = iter([invalid_result, valid_result])

    def worker(args, **_kwargs):
        return subprocess.CompletedProcess(args, 0, stdout=next(results), stderr="")

    monkeypatch.setattr(consumer.subprocess, "run", worker)

    assert consumer.main() == 0
    result_file = output / "paper_digest.json"
    assert not result_file.exists()
    assert consumer.main() == 0
    assert json.loads(result_file.read_bytes()) == json.loads(valid_result)


def test_failed_digest_write_does_not_mark_event_complete(queue, monkeypatch):
    from packages.activity_log import atomic_replace

    add, output = queue
    add("paper")
    result_path = output / "paper_digest.json"
    set_clock(monkeypatch, 0.0, 0.0, 0.0, 0.0)
    result = '{"status": "PROCESSED", "claims": []}'
    monkeypatch.setattr(
        consumer.subprocess,
        "run",
        lambda args, **kwargs: subprocess.CompletedProcess(args, 0, result, ""),
    )
    original_write = Path.write_text
    original_replace = atomic_replace.replace_with_retry

    def fail_direct_write(path, data, *args, **kwargs):
        if path == result_path:
            original_write(path, data[:1], *args, **kwargs)
            raise OSError("injected digest write failure")
        return original_write(path, data, *args, **kwargs)

    def fail_replace(source, destination):
        assert destination == result_path
        assert json.loads(source.read_bytes()) == json.loads(result)
        raise OSError("injected digest write failure")

    with monkeypatch.context() as writes:
        writes.setattr(Path, "write_text", fail_direct_write)
        writes.setattr(atomic_replace, "replace_with_retry", fail_replace)
        try:
            consumer.main()
        except OSError as error:
            assert str(error) == "injected digest write failure"

    assert not result_path.exists()
    assert not list(output.glob("*.tmp"))
    assert atomic_replace.replace_with_retry is original_replace
    assert consumer.main() == 0
    assert json.loads(result_path.read_bytes()) == json.loads(result)


def test_digest_identity_comes_from_the_processed_filename(queue, monkeypatch):
    add, output = queue
    events = consumer.EVENT_ROOT / "processed"
    for name in ("first", "second"):
        add(name)
        path = events / f"{name}.json"
        data = json.loads(path.read_bytes())
        data["event_id"] = "same-advisory-id"
        path.write_text(json.dumps(data), encoding="utf-8")

    calls = []

    def worker(args, **kwargs):
        name = Path(args[-1]).stem
        calls.append(name)
        result = json.dumps({"status": "PROCESSED", "source": name})
        return subprocess.CompletedProcess(args, 0, stdout=result, stderr="")

    monkeypatch.setattr(consumer.subprocess, "run", worker)
    set_clock(monkeypatch, 0.0, 0.0, 0.0, 0.0)
    assert consumer.main() == 0
    assert consumer.main() == 0
    assert sorted(calls) == ["first", "second"]
    assert {path.name for path in output.glob("*_digest.json")} == {
        "first_digest.json", "second_digest.json",
    }
    for name in ("first", "second"):
        result = json.loads((output / f"{name}_digest.json").read_bytes())
        assert result["source"] == name
