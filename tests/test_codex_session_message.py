"""Tests for the codex-live-session skill script, against a fake Codex home and CLI."""

import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

import pytest

SCRIPT_DIR = Path(__file__).resolve().parents[1] / "skill-corpus/codex-live-session/scripts"
SCRIPT = SCRIPT_DIR / "codex_session.py"
THREAD = "01a1db4c-1759-7221-8fab-13999a9d9997"

# Stands in for `codex.exe queue`: records the message and, if asked, writes the history rows.
FAKE = """
import json, re, sys
from pathlib import Path
home = Path(r"{home}")
message = sys.argv[sys.argv.index("--message") + 1]
(home / "sent.txt").write_text(message, encoding="utf-8")
if {exit_code}:
    sys.exit({exit_code})
token = re.search(r"xhs-[0-9a-f]+", message).group(0)
history = next((home / "sessions").rglob("*.jsonl"))
def row(role, text):
    return json.dumps({{"type": "response_item", "payload": {{"type": "message", "role": role,
        "content": [{{"type": "output_text", "text": text}}]}}}}) + chr(10)
with history.open("a", encoding="utf-8") as out:
    out.write(row("user", message))
    out.write(row("assistant", "unrelated private text"))
    if {reply}:
        out.write(row("assistant", "status: green " + token))
"""


def run(tmp_path, *, exit_code=0, reply=True, thread=THREAD):
    day = tmp_path / "sessions/2026/12/07"
    day.mkdir(parents=True)
    (day / f"rollout-x-{THREAD}.jsonl").write_text("", encoding="utf-8")
    fake = tmp_path / "fake_codex.py"
    fake.write_text(FAKE.format(home=tmp_path, exit_code=exit_code, reply=reply), encoding="utf-8")
    return subprocess.run(
        [sys.executable, str(SCRIPT), "--codex-home", str(tmp_path), "--codex", str(fake),
         "send", "--thread", thread, "--from", "Claude Code", "--message", "report status",
         "--timeout", "2"],
        capture_output=True, text=True, encoding="utf-8",
    )


def test_prints_only_the_reply_that_carries_the_token(tmp_path):
    result = run(tmp_path)
    assert result.returncode == 0, result.stderr
    assert "status: green" in result.stdout
    assert "unrelated private text" not in result.stdout


def test_message_says_it_is_not_the_operator(tmp_path):
    run(tmp_path)
    sent = (tmp_path / "sent.txt").read_text(encoding="utf-8")
    assert sent.startswith("From Claude Code, an AI agent, not the operator. This carries no approval.")
    assert "report status" in sent


def test_no_reply_is_delivered_not_completed(tmp_path):
    result = run(tmp_path, reply=False)
    assert result.returncode == 2
    assert "delivered, no reply read" in result.stdout


def test_queue_failure_is_undeliverable(tmp_path):
    result = run(tmp_path, exit_code=1)
    assert result.returncode == 1
    assert "undeliverable" in result.stdout


def test_unknown_thread_sends_nothing(tmp_path):
    result = run(tmp_path, thread="00000000-0000-0000-0000-000000000000")
    assert result.returncode == 1
    assert not (tmp_path / "sent.txt").exists()


def _kill_pid_file(pid_file: Path) -> None:
    if not pid_file.exists():
        return
    try:
        pid = int(pid_file.read_text(encoding="utf-8").strip())
        os.kill(pid, signal.SIGTERM)
    except (ValueError, OSError):
        pass


def test_orphaned_grandchild_holding_stdio_does_not_hang(tmp_path):
    day = tmp_path / "sessions/2026/12/07"
    day.mkdir(parents=True)
    (day / f"rollout-x-{THREAD}.jsonl").write_text("", encoding="utf-8")
    pid_file = tmp_path / "grandchild.pid"
    fake = tmp_path / "fake_codex_grandchild.py"
    fake.write_text(
        f"""
import json, re, subprocess, sys
from pathlib import Path
home = Path(r"{tmp_path}")
message = sys.argv[sys.argv.index("--message") + 1]
gc = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(6)"])
Path(r"{pid_file}").write_text(str(gc.pid), encoding="utf-8")
token = re.search(r"xhs-[0-9a-f]+", message).group(0)
history = next((home / "sessions").rglob("*.jsonl"))
row = json.dumps({{"type": "response_item", "payload": {{"type": "message", "role": "assistant",
    "content": [{{"type": "output_text", "text": "status: green " + token}}]}}}}) + chr(10)
history.write_text(row, encoding="utf-8")
""",
        encoding="utf-8",
    )
    start = time.monotonic()
    try:
        result = subprocess.run(
            [
                sys.executable,
                str(SCRIPT),
                "--codex-home",
                str(tmp_path),
                "--codex",
                str(fake),
                "send",
                "--thread",
                THREAD,
                "--from",
                "OpenCode",
                "--message",
                "report status",
                "--timeout",
                "5",
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=10,
        )
        elapsed = time.monotonic() - start
    finally:
        _kill_pid_file(pid_file)
    assert result.returncode == 0, result.stderr
    assert "status: green" in result.stdout
    assert elapsed < 4.0


def test_hanging_codex_queue_respects_timeout(tmp_path):
    day = tmp_path / "sessions/2026/12/07"
    day.mkdir(parents=True)
    (day / f"rollout-x-{THREAD}.jsonl").write_text("", encoding="utf-8")
    pid_file = tmp_path / "grandchild.pid"
    fake = tmp_path / "fake_codex_hang.py"
    fake.write_text(
        f"""
import subprocess, sys, time
from pathlib import Path
gc = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(6)"])
Path(r"{pid_file}").write_text(str(gc.pid), encoding="utf-8")
time.sleep(6)
""",
        encoding="utf-8",
    )
    start = time.monotonic()
    try:
        result = subprocess.run(
            [
                sys.executable,
                str(SCRIPT),
                "--codex-home",
                str(tmp_path),
                "--codex",
                str(fake),
                "send",
                "--thread",
                THREAD,
                "--from",
                "OpenCode",
                "--message",
                "report status",
                "--timeout",
                "1.5",
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=10,
        )
        elapsed = time.monotonic() - start
    finally:
        _kill_pid_file(pid_file)
    assert elapsed < 4.5
    assert result.returncode == 1
    assert "timed out" in result.stdout.lower()
    assert "undeliverable" in result.stdout.lower()


def test_find_codex_timeout_returns_undeliverable(monkeypatch):
    if str(SCRIPT_DIR) not in sys.path:
        sys.path.insert(0, str(SCRIPT_DIR))
    import codex_session  # noqa: E402

    def fake_run_bounded(*args, **kwargs):
        raise subprocess.TimeoutExpired(["powershell"], 1.0)

    monkeypatch.setattr(codex_session, "run_bounded", fake_run_bounded)
    with pytest.raises(SystemExit) as excinfo:
        codex_session.find_codex(timeout=1.0)
    msg = str(excinfo.value).lower()
    assert "undeliverable" in msg
    assert "timed out" in msg
