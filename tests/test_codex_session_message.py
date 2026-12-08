"""Tests for the codex-live-session skill script, against a fake Codex home and CLI."""

import json
import subprocess
import sys
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "skill-corpus/codex-live-session/scripts/codex_session.py"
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
