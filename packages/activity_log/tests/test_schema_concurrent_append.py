"""append_action with several programs writing at once.

Found 2026-12-22: `open("a")` seeks to the end and then writes, which are two
steps on Windows. Four writers lost 2 to 10 rows in 100 and left broken rows,
and every writer was told it had succeeded.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path

FLOSS_ROOT = Path(__file__).resolve().parents[3]
if str(FLOSS_ROOT) not in sys.path:
    sys.path.insert(0, str(FLOSS_ROOT))

from packages.activity_log import anchor_lock, schema  # noqa: E402

WRITERS, ROWS = 4, 50

_WRITER = """
import sys, time
sys.path.insert(0, sys.argv[1])
from packages.activity_log.schema import Action, append_action
name, start = sys.argv[2], float(sys.argv[3])
time.sleep(max(0.0, start - time.time()))
for i in range(int(sys.argv[4])):
    ok = append_action(Action(f"{name}-{i}", "k", name, "s", "e", 0.0, True, {"t": "é" * 200}, {}))
    print(int(ok))
"""


def _action(action_id: str = "x") -> schema.Action:
    return schema.Action(action_id, "k", "h", "s", "e", 0.0, True, {}, {})


def test_no_row_is_lost_or_broken_when_programs_write_at_once(tmp_path):
    env = {**os.environ, "FLOSS_WORKSPACE_ROOT": str(tmp_path)}
    start = str(time.time() + 1.5)
    writers = [
        subprocess.Popen(
            [sys.executable, "-c", _WRITER, str(FLOSS_ROOT), f"w{n}", start, str(ROWS)],
            env=env,
            stdout=subprocess.PIPE,
        )
        for n in range(WRITERS)
    ]
    said_ok = sum(w.communicate(timeout=60)[0].split().count(b"1") for w in writers)

    raw = (tmp_path / ".agent-surface" / "activity.jsonl").read_bytes()
    ids = [json.loads(line)["action_id"] for line in raw.split(b"\n") if line]
    assert said_ok == WRITERS * ROWS
    assert sorted(ids) == sorted(f"w{n}-{i}" for n in range(WRITERS) for i in range(ROWS))


def test_a_held_lock_is_reported_and_does_not_hold_up_the_caller(tmp_path, monkeypatch):
    log = tmp_path / "activity.jsonl"
    monkeypatch.setattr(schema, "ACTIVITY_LOG", log)
    with anchor_lock.hold_file_lock(schema.lock_path(), timeout_seconds=1):
        began = time.monotonic()
        assert schema.append_action(_action()) is False
        assert time.monotonic() - began < 1
    assert not log.exists()
    assert schema.append_action(_action()) is True


def test_a_row_cut_off_by_a_crash_costs_only_itself(tmp_path, monkeypatch):
    log = tmp_path / "activity.jsonl"
    log.write_bytes(b'{"action_id": "cut')
    monkeypatch.setattr(schema, "ACTIVITY_LOG", log)
    assert schema.append_action(_action("next")) is True
    assert [r["action_id"] for r in schema.tail_actions()] == ["next"]
