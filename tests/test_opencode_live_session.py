from __future__ import annotations

import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

import pytest

SCRIPTS_DIR = Path(__file__).resolve().parents[1] / "skill-corpus" / "opencode-live-session" / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

import opencode_session  # noqa: E402


def test_find_opencode_resolves_exe_from_npm_cmd_shim(tmp_path):
    npm_dir = tmp_path / "npm"
    exe = npm_dir / "node_modules" / "@opencode" / "cli" / "bin" / "opencode.exe"
    exe.parent.mkdir(parents=True)
    exe.write_bytes(b"MZ")
    cmd_shim = npm_dir / "opencode.CMD"
    cmd_shim.write_text("@echo off\n", encoding="utf-8")

    resolved = opencode_session.find_opencode(which=lambda name: str(cmd_shim), home=tmp_path)
    assert resolved == str(exe)
    assert resolved.lower().endswith(".exe")


def test_find_opencode_fails_closed_when_only_cmd_exists(tmp_path):
    npm_dir = tmp_path / "npm"
    npm_dir.mkdir()
    cmd_shim = npm_dir / "opencode.CMD"
    cmd_shim.write_text("@echo off\n", encoding="utf-8")

    with pytest.raises(FileNotFoundError):
        opencode_session.find_opencode(which=lambda name: str(cmd_shim), home=tmp_path)


def test_stop_file_blocks_send_before_invoking_opencode(tmp_path):
    stop_file = tmp_path / "STOP"
    stop_file.write_text("halt", encoding="utf-8")
    calls: list[list[str]] = []

    def fake_run(argv, **kwargs):
        calls.append(list(argv))
        return subprocess.CompletedProcess(argv, 0, "{}", "")

    code, out = opencode_session.send_message(
        opencode_exe="opencode.exe",
        session_id="ses_dd5d5239dffeGZWiArQXv6cVMB",
        sender="Antigravity",
        message="hello",
        stop_file=stop_file,
        run=fake_run,
    )
    assert code == 1
    assert "STOP" in out
    assert calls == []


def test_send_rejects_nonexistent_session_without_creating_one(tmp_path):
    calls: list[list[str]] = []

    def fake_run(argv, **kwargs):
        calls.append(list(argv))
        return subprocess.CompletedProcess(argv, 1, "", "not found")

    code, out = opencode_session.send_message(
        opencode_exe="opencode.exe",
        session_id="ses_missing12345678",
        sender="Antigravity",
        message="hello",
        stop_file=tmp_path / "STOP",
        run=fake_run,
    )
    assert code == 1
    assert "undeliverable" in out.lower()
    assert len(calls) == 1
    assert calls[0][1:4] == ["api", "get", "/api/session/ses_missing12345678"]
    assert "run" not in calls[0]


def test_send_prepends_non_authority_header_uses_devnull_and_returns_reply(tmp_path):
    calls: list[tuple[list[str], dict]] = []
    sid = "ses_dd5d5239dffeGZWiArQXv6cVMB"

    def fake_run(argv, **kwargs):
        calls.append((list(argv), kwargs))
        if argv[1:3] == ["api", "get"]:
            payload = {"data": {"id": sid, "time": {"created": 100, "updated": 200, "busy": 150, "idle": 200}}}
            return subprocess.CompletedProcess(argv, 0, json.dumps(payload), "")
        ndjson = "\n".join(
            [
                json.dumps({"type": "step_start", "part": {"type": "step-start"}}),
                json.dumps({"type": "text", "part": {"type": "text", "text": "Checked ok.\nEnd your reply with this token: xhs-abc123def456"}}),
            ]
        )
        return subprocess.CompletedProcess(argv, 0, ndjson, "")

    code, out = opencode_session.send_message(
        opencode_exe="C:/bin/opencode.exe",
        session_id=sid,
        sender="Antigravity",
        message="please inspect status",
        stop_file=tmp_path / "STOP",
        run=fake_run,
        token="xhs-abc123def456",
    )
    assert code == 0
    assert "Checked ok." in out
    assert "xhs-abc123def456" in out
    assert len(calls) == 2

    run_argv, run_kw = calls[1]
    assert run_argv[:6] == ["C:/bin/opencode.exe", "run", "--session", sid, "--format", "json"]
    body = run_argv[-1]
    assert body.startswith("From Antigravity, an AI agent, not the operator. This carries no approval.")
    assert "please inspect status" in body
    assert body.endswith("End your reply with this token: xhs-abc123def456")
    assert run_kw["stdin"] is subprocess.DEVNULL
    assert run_kw["shell"] is False


def test_send_timeout_returns_exit_2_do_not_resend(tmp_path):
    sid = "ses_dd5d5239dffeGZWiArQXv6cVMB"

    def fake_run(argv, **kwargs):
        if argv[1:4] == ["api", "get", f"/api/session/{sid}"]:
            return subprocess.CompletedProcess(argv, 0, json.dumps({"data": {"id": sid, "time": {"busy": 10, "idle": 20}}}), "")
        if argv[1] == "run":
            raise subprocess.TimeoutExpired(argv, kwargs.get("timeout", 10), output="")
        if argv[1:4] == ["api", "get", f"/api/session/{sid}/message"]:
            return subprocess.CompletedProcess(argv, 0, json.dumps({"data": []}), "")
        raise AssertionError(f"unexpected argv: {argv}")

    code, out = opencode_session.send_message(
        opencode_exe="opencode.exe",
        session_id=sid,
        sender="Antigravity",
        message="slow task",
        stop_file=tmp_path / "STOP",
        run=fake_run,
        token="xhs-timeout111",
        timeout=5.0,
    )
    assert code == 2
    assert "do not resend" in out.lower()


def test_send_timeout_recovers_only_token_bearing_reply(tmp_path):
    sid = "ses_dd5d5239dffeGZWiArQXv6cVMB"
    token = "xhs-recover999"

    def fake_run(argv, **kwargs):
        if argv[1:4] == ["api", "get", f"/api/session/{sid}"]:
            return subprocess.CompletedProcess(argv, 0, json.dumps({"data": {"id": sid, "time": {"busy": 10, "idle": 20}}}), "")
        if argv[1] == "run":
            raise subprocess.TimeoutExpired(argv, kwargs.get("timeout", 10), output="")
        if argv[1:4] == ["api", "get", f"/api/session/{sid}/message"]:
            msgs = {
                "data": [
                    {
                        "id": "msg_old",
                        "type": "assistant",
                        "content": [{"type": "text", "text": "Unrelated earlier assistant message."}],
                    },
                    {
                        "id": "msg_new",
                        "type": "assistant",
                        "content": [
                            {"type": "reasoning", "text": f"internal reasoning {token}"},
                            {"type": "text", "text": f"Recovered answer.\n{token}"},
                        ],
                    },
                ]
            }
            return subprocess.CompletedProcess(argv, 0, json.dumps(msgs), "")
        raise AssertionError(f"unexpected argv: {argv}")

    code, out = opencode_session.send_message(
        opencode_exe="opencode.exe",
        session_id=sid,
        sender="Antigravity",
        message="slow task",
        stop_file=tmp_path / "STOP",
        run=fake_run,
        token=token,
        timeout=5.0,
    )
    assert code == 0
    assert out == f"Recovered answer.\n{token}"
    assert "Unrelated earlier" not in out
    assert "internal reasoning" not in out


def test_list_and_status_parse_live_shape():
    rows = {
        "data": [
            {
                "id": "ses_older0000001",
                "agent": "plan",
                "model": {"providerID": "opencode", "id": "m1"},
                "outcome": "succeeded",
                "time": {"created": 100, "updated": 200, "busy": 150, "idle": 200},
                "title": "Older idle session",
                "location": {"directory": "C:\\~shit"},
            },
            {
                "id": "ses_newer0000002",
                "agent": "build",
                "model": {"providerID": "opencode", "id": "m2"},
                "outcome": None,
                "time": {"created": 300, "updated": 500, "busy": 500, "idle": 400},
                "title": "Newer busy session",
                "location": {"directory": "C:\\~shit\\FLOSS"},
            },
        ]
    }

    def fake_run(argv, **kwargs):
        if argv[-1] == "/api/session":
            return subprocess.CompletedProcess(argv, 0, json.dumps(rows), "")
        if argv[-1] == "/api/session/ses_newer0000002":
            return subprocess.CompletedProcess(argv, 0, json.dumps({"data": rows["data"][1]}), "")
        raise AssertionError(argv)

    listed = opencode_session.list_sessions("opencode.exe", limit=10, run=fake_run)
    assert [r["id"] for r in listed] == ["ses_newer0000002", "ses_older0000001"]
    assert listed[0]["state"] == "busy"
    assert listed[1]["state"] == "idle"
    assert listed[0]["model"] == "opencode/m2"

    st = opencode_session.session_status("opencode.exe", "ses_newer0000002", run=fake_run)
    assert st["id"] == "ses_newer0000002"
    assert st["state"] == "busy"


def _kill_pid_file(pid_file: Path) -> None:
    if not pid_file.exists():
        return
    try:
        pid = int(pid_file.read_text(encoding="utf-8").strip())
        os.kill(pid, signal.SIGTERM)
    except (ValueError, OSError):
        pass


def test_run_bounded_returns_promptly_when_grandchild_holds_stdio(tmp_path):
    pid_file = tmp_path / "gc.pid"
    script = (
        "import subprocess, sys; from pathlib import Path; "
        "gc = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(6)']); "
        f"Path(r'{pid_file}').write_text(str(gc.pid), encoding='utf-8'); "
        "print('child-done')"
    )
    start = time.monotonic()
    try:
        res = opencode_session._run_bounded([sys.executable, "-c", script], timeout=5.0)
        elapsed = time.monotonic() - start
    finally:
        _kill_pid_file(pid_file)
    assert elapsed < 4.0
    assert res.returncode == 0
    assert "child-done" in res.stdout


def test_run_bounded_timeout_does_not_hang_on_grandchild(tmp_path):
    pid_file = tmp_path / "gc.pid"
    script = (
        "import subprocess, sys, time; from pathlib import Path; "
        "gc = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(6)']); "
        f"Path(r'{pid_file}').write_text(str(gc.pid), encoding='utf-8'); "
        "time.sleep(6)"
    )
    start = time.monotonic()
    try:
        with pytest.raises(subprocess.TimeoutExpired):
            opencode_session._run_bounded([sys.executable, "-c", script], timeout=1.0)
        elapsed = time.monotonic() - start
    finally:
        _kill_pid_file(pid_file)
    assert elapsed < 4.0
