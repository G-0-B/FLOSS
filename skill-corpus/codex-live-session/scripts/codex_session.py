#!/usr/bin/env python3
"""Message an existing Codex desktop session and read back only the reply to that message.

list                       recent sessions (id, last update, name)
send --thread --from --message
                           queue one message, wait for the reply, print it

Exit codes: 0 reply read, 1 nothing delivered, 2 delivered but no reply read.
Never re-run after exit 2: the message is already in the session.
Standard library only.
"""

import argparse
import datetime
import json
import sqlite3
import subprocess
import sys
import tempfile
import time
import uuid
from pathlib import Path


def _read_temp_text(path: Path) -> str:
    if not path.exists():
        return ""
    return path.read_text(encoding="utf-8", errors="replace")


def run_bounded(argv: list[str], *, timeout: float, cwd: Path | None = None) -> subprocess.CompletedProcess[str]:
    """Run a subprocess with stdio redirected to temp files so orphaned grandchildren cannot block EOF."""
    with tempfile.TemporaryDirectory(prefix="codex-session-", ignore_cleanup_errors=True) as tmpdir:
        out_path = Path(tmpdir) / "stdout.txt"
        err_path = Path(tmpdir) / "stderr.txt"
        with out_path.open("wb") as out_f, err_path.open("wb") as err_f:
            proc = subprocess.Popen(
                argv,
                cwd=str(cwd) if cwd is not None else None,
                stdin=subprocess.DEVNULL,
                stdout=out_f,
                stderr=err_f,
                shell=False,
            )
        try:
            returncode = proc.wait(timeout=timeout)
        except subprocess.TimeoutExpired as exc:
            proc.kill()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                pass
            raise subprocess.TimeoutExpired(
                argv,
                timeout,
                output=_read_temp_text(out_path),
                stderr=_read_temp_text(err_path),
            ) from exc
        return subprocess.CompletedProcess(
            argv,
            returncode,
            _read_temp_text(out_path),
            _read_temp_text(err_path),
        )


def _token_in_history(history: Path, token: str) -> bool:
    """Return True if token appears in history without retaining unrelated lines."""
    with history.open(encoding="utf-8", errors="replace") as lines:
        return any(token in line for line in lines)


def find_codex(timeout: float = 15.0) -> str:
    """Return the desktop app's own CLI. Its install folder changes on every app update."""
    try:
        res = run_bounded(
            ["powershell", "-NoProfile", "-Command", "(Get-AppxPackage OpenAI.Codex).InstallLocation"],
            timeout=timeout,
        )
    except subprocess.TimeoutExpired:
        sys.exit(
            f"undeliverable: timed out after {timeout:g}s locating Codex desktop app; "
            "pass --codex <path to codex.exe>"
        )
    found = res.stdout.strip()
    if not found:
        sys.exit("undeliverable: Codex desktop app not found; pass --codex <path to codex.exe>")
    return str(Path(found) / "app" / "resources" / "codex.exe")


def list_sessions(home: Path, limit: int) -> None:
    db = sqlite3.connect(f"{(home / 'state_5.sqlite').as_uri()}?mode=ro", uri=True)
    columns = [row[1] for row in db.execute("pragma table_info(threads)")]
    name = "coalesce(nullif(name, ''), title)" if "name" in columns else "title"
    query = f"select id, updated_at, {name} from threads where archived = 0 order by updated_at desc limit ?"
    for thread, updated, label in db.execute(query, (limit,)):
        when = datetime.datetime.fromtimestamp(updated).strftime("%Y-%m-%d %H:%M")
        print(thread, when, " ".join(label.split())[:90])


def reply_text(history: Path, token: str) -> str | None:
    """Return the assistant message holding the token. Other lines are not parsed or kept."""
    with history.open(encoding="utf-8", errors="replace") as lines:
        for line in lines:
            if token not in line:
                continue
            try:
                payload = json.loads(line).get("payload", {})
            except json.JSONDecodeError:
                continue  # still being written
            if payload.get("type") == "message" and payload.get("role") == "assistant":
                return "".join(part.get("text", "") for part in payload.get("content", []))
    return None


def send(args: argparse.Namespace) -> int:
    thread = str(uuid.UUID(args.thread))  # a full id only: several sessions can share a name
    found = sorted((args.codex_home / "sessions").rglob(f"*{thread}.jsonl"))
    if not found:
        print(f"undeliverable: no saved session {thread}; nothing sent")
        return 1
    token = f"xhs-{uuid.uuid4().hex[:12]}"
    text = (
        f"From {args.sender}, an AI agent, not the operator. This carries no approval.\n\n"
        f"{args.message}\n\nEnd your reply with this token: {token}"
    )
    codex = args.codex or find_codex()
    command = [sys.executable, codex] if codex.endswith(".py") else [codex]
    total_timeout = max(float(args.timeout), 0.5)
    deadline = time.monotonic() + total_timeout
    queue_timeout = min(total_timeout, 30.0)
    try:
        queued = run_bounded(
            [*command, "queue", "--thread", thread, "--message", text],
            timeout=queue_timeout,
        )
    except subprocess.TimeoutExpired:
        reply = reply_text(found[-1], token)
        if reply is not None:
            print(reply)
            return 0
        if _token_in_history(found[-1], token):
            print(f"delivered to {thread}, token {token}; codex queue timed out after {queue_timeout:g}s: do not resend")
            return 2
        print(f"undeliverable: codex queue timed out after {queue_timeout:g}s")
        return 1
    if queued.returncode != 0:
        print(f"undeliverable: codex queue exit {queued.returncode}: {queued.stderr.strip()}")
        return 1
    print(f"delivered to {thread}, token {token}", flush=True)
    while True:
        reply = reply_text(found[-1], token)
        if reply is not None:
            print(reply)
            return 0
        if time.monotonic() >= deadline:
            print("delivered, no reply read: do not resend")
            return 2
        time.sleep(1)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--codex-home", type=Path, default=Path.home() / ".codex")
    parser.add_argument("--codex", help="path to codex.exe (default: the installed desktop app)")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("list").add_argument("--limit", type=int, default=10)
    sending = commands.add_parser("send")
    sending.add_argument("--thread", required=True)
    sending.add_argument("--from", dest="sender", required=True, help="your harness name")
    sending.add_argument("--message", required=True)
    sending.add_argument("--timeout", type=float, default=120)
    args = parser.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    if args.command == "list":
        list_sessions(args.codex_home, args.limit)
        return 0
    return send(args)


if __name__ == "__main__":
    sys.exit(main())
