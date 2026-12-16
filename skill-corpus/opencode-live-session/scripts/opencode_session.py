#!/usr/bin/env python3
"""Message an existing OpenCode session via opencode.exe and read back its reply.

list                          recent sessions (id, state, updated, agent, model, title)
status --session <id>         check one session's metadata and busy/idle state
send --session --from --message
                              deliver one message via `opencode run --session` and print the reply

Exit codes: 0 reply read, 1 nothing delivered / STOP-gated, 2 delivered but no reply read.
Never re-run after exit 2: the message is already in the session.
Standard library only.
"""
from __future__ import annotations

import argparse
import datetime
import json
import re
import shutil
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path
from typing import Any, Callable

DEFAULT_STOP_FILE = Path("C:/~shit/.agent-surface/heartbeat/STOP")
SESSION_ID_RE = re.compile(r"^ses_[A-Za-z0-9_-]{8,}$")


def _read_temp_text(path: Path, *, encoding: str = "utf-8", errors: str = "replace") -> str:
    if not path.exists():
        return ""
    return path.read_text(encoding=encoding, errors=errors)


def _run_bounded(
    argv: list[str],
    *,
    cwd: str | Path | None = None,
    stdin: Any = subprocess.DEVNULL,
    capture_output: bool = True,
    text: bool = True,
    encoding: str = "utf-8",
    errors: str = "replace",
    timeout: float | None = None,
    check: bool = False,
    shell: bool = False,
) -> subprocess.CompletedProcess[str]:
    """Run a subprocess via temp files so orphaned grandchildren holding pipes cannot block EOF."""
    with tempfile.TemporaryDirectory(prefix="opencode-session-", ignore_cleanup_errors=True) as tmpdir:
        out_path = Path(tmpdir) / "stdout.txt"
        err_path = Path(tmpdir) / "stderr.txt"
        if capture_output:
            with out_path.open("wb") as out_f, err_path.open("wb") as err_f:
                proc = subprocess.Popen(
                    argv,
                    cwd=str(cwd) if cwd is not None else None,
                    stdin=stdin,
                    stdout=out_f,
                    stderr=err_f,
                    shell=shell,
                )
        else:
            proc = subprocess.Popen(
                argv,
                cwd=str(cwd) if cwd is not None else None,
                stdin=stdin,
                shell=shell,
            )
        try:
            returncode = proc.wait(timeout=timeout)
        except subprocess.TimeoutExpired as exc:
            proc.kill()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                pass
            stdout_text = _read_temp_text(out_path, encoding=encoding, errors=errors) if capture_output else ""
            stderr_text = _read_temp_text(err_path, encoding=encoding, errors=errors) if capture_output else ""
            raise subprocess.TimeoutExpired(argv, timeout or 0.0, output=stdout_text, stderr=stderr_text) from exc
        stdout_text = _read_temp_text(out_path, encoding=encoding, errors=errors) if capture_output else ""
        stderr_text = _read_temp_text(err_path, encoding=encoding, errors=errors) if capture_output else ""
        if check and returncode != 0:
            raise subprocess.CalledProcessError(returncode, argv, output=stdout_text, stderr=stderr_text)
        return subprocess.CompletedProcess(argv, returncode, stdout_text, stderr_text)


def find_opencode(
    override: str | None = None,
    *,
    which: Callable[[str], str | None] = shutil.which,
    home: Path | None = None,
) -> str:
    """Resolve the native opencode.exe binary dynamically; refuse .CMD/.ps1 wrappers."""
    if override:
        p = Path(override)
        if p.suffix.lower() != ".exe":
            raise FileNotFoundError(f"opencode override must point to opencode.exe, got {override!r}")
        if not p.exists():
            raise FileNotFoundError(f"opencode.exe not found at {override!r}")
        return str(p)

    found = which("opencode")
    if found:
        found_path = Path(found)
        if found_path.suffix.lower() == ".exe" and found_path.exists():
            return str(found_path)
        candidate = found_path.parent / "node_modules" / "@opencode" / "cli" / "bin" / "opencode.exe"
        if candidate.exists():
            return str(candidate)

    fallback = (home or Path.home()) / "AppData" / "Roaming" / "npm" / "node_modules" / "@opencode" / "cli" / "bin" / "opencode.exe"
    if fallback.exists():
        return str(fallback)
    raise FileNotFoundError("opencode.exe not found; pass --opencode <path to opencode.exe>")


def validate_session_id(session_id: str) -> str:
    """Ensure session_id matches OpenCode's `ses_...` identifier format."""
    cleaned = (session_id or "").strip()
    if not SESSION_ID_RE.match(cleaned):
        raise ValueError(f"invalid OpenCode session id: {session_id!r}")
    return cleaned


def api_get(
    opencode_exe: str,
    path: str,
    *,
    server: str | None = None,
    timeout: float = 15.0,
    run: Callable[..., subprocess.CompletedProcess[str]] | None = None,
) -> dict[str, Any]:
    """Query the running OpenCode server API via `opencode.exe api get`."""
    run_fn = _run_bounded if run is None else run
    argv = [opencode_exe, *(["--server", server] if server else []), "api", "get", path]
    res = run_fn(
        argv,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
        check=False,
        shell=False,
    )
    if res.returncode != 0:
        raise RuntimeError(f"opencode api get {path} exited {res.returncode}: {(res.stderr or '').strip()}")
    try:
        data = json.loads(res.stdout or "")
    except ValueError as exc:
        raise RuntimeError(f"invalid JSON from opencode api get {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise RuntimeError(f"unexpected payload type from opencode api get {path}: {type(data).__name__}")
    return data


def session_summary(row: dict[str, Any]) -> dict[str, Any]:
    """Normalize one OpenCode `/api/session` record into compact operator fields."""
    times = row.get("time") if isinstance(row.get("time"), dict) else {}
    busy = times.get("busy")
    idle = times.get("idle")
    updated = times.get("updated") or times.get("created") or 0
    state = "busy" if (isinstance(busy, (int, float)) and (not isinstance(idle, (int, float)) or busy > idle)) else "idle"

    model_info = row.get("model")
    if isinstance(model_info, dict):
        prov = str(model_info.get("providerID") or "").strip()
        mid = str(model_info.get("id") or "").strip()
        model = f"{prov}/{mid}" if prov and mid else (mid or prov)
    else:
        model = str(model_info or "")

    loc = row.get("location") if isinstance(row.get("location"), dict) else {}
    return {
        "id": row.get("id"),
        "state": state,
        "updated": updated,
        "agent": row.get("agent"),
        "model": model,
        "outcome": row.get("outcome"),
        "title": " ".join(str(row.get("title") or "").split())[:90],
        "directory": loc.get("directory"),
        "busy": busy,
        "idle": idle,
    }


def list_sessions(
    opencode_exe: str,
    *,
    limit: int = 10,
    server: str | None = None,
    run: Callable[..., subprocess.CompletedProcess[str]] | None = None,
) -> list[dict[str, Any]]:
    """List OpenCode sessions sorted newest-updated first."""
    payload = api_get(opencode_exe, "/api/session", server=server, run=run)
    rows = payload.get("data")
    if not isinstance(rows, list):
        raise RuntimeError("missing 'data' list from /api/session")
    summaries = [session_summary(r) for r in rows if isinstance(r, dict)]
    summaries.sort(key=lambda r: float(r.get("updated") or 0), reverse=True)
    return summaries[: max(0, limit)]


def session_status(
    opencode_exe: str,
    session_id: str,
    *,
    server: str | None = None,
    run: Callable[..., subprocess.CompletedProcess[str]] | None = None,
) -> dict[str, Any]:
    """Fetch and verify a single OpenCode session by id."""
    sid = validate_session_id(session_id)
    payload = api_get(opencode_exe, f"/api/session/{sid}", server=server, run=run)
    data = payload.get("data")
    if not isinstance(data, dict) or data.get("id") != sid:
        raise RuntimeError(f"session {sid} not found in server response")
    return session_summary(data)


def extract_reply_from_stream(raw: str | bytes | None, token: str | None = None) -> str | None:
    """Extract assistant text parts from `opencode run --format json` NDJSON stdout."""
    if raw is None:
        return None
    text_str = raw.decode("utf-8", "replace") if isinstance(raw, bytes) else str(raw)
    chunks: list[str] = []
    for line in text_str.splitlines():
        line = line.strip()
        if not line or not line.startswith("{"):
            continue
        try:
            obj = json.loads(line)
        except ValueError:
            continue
        if not isinstance(obj, dict) or obj.get("type") != "text":
            continue
        part = obj.get("part")
        if isinstance(part, dict) and isinstance(part.get("text"), str) and part.get("type", "text") == "text":
            chunks.append(part["text"])
    joined = "".join(chunks).strip()
    if not joined:
        return None
    if token and token not in joined:
        return None
    return joined


def extract_reply_from_messages(payload: dict[str, Any], token: str) -> str | None:
    """Return ONLY the assistant text message whose visible text contains `token`."""
    rows = payload.get("data")
    if not isinstance(rows, list):
        return None
    for msg in rows:
        if not isinstance(msg, dict) or msg.get("type") != "assistant":
            continue
        parts = msg.get("content")
        if not isinstance(parts, list):
            continue
        visible = [
            p["text"]
            for p in parts
            if isinstance(p, dict) and p.get("type") == "text" and isinstance(p.get("text"), str)
        ]
        joined = "".join(visible).strip()
        if joined and token in joined:
            return joined
    return None


def _recover_reply(
    opencode_exe: str,
    session_id: str,
    token: str,
    raw_stdout: str | bytes | None,
    *,
    server: str | None,
    run: Callable[..., subprocess.CompletedProcess[str]] | None,
) -> str | None:
    reply = extract_reply_from_stream(raw_stdout, token)
    if reply is not None:
        return reply
    try:
        msgs = api_get(opencode_exe, f"/api/session/{session_id}/message", server=server, run=run)
    except RuntimeError:
        return None
    return extract_reply_from_messages(msgs, token)


def send_message(
    *,
    opencode_exe: str,
    session_id: str,
    sender: str,
    message: str,
    stop_file: Path = DEFAULT_STOP_FILE,
    server: str | None = None,
    agent: str | None = None,
    cwd: Path = Path("C:/~shit"),
    timeout: float = 180.0,
    run: Callable[..., subprocess.CompletedProcess[str]] | None = None,
    token: str | None = None,
) -> tuple[int, str]:
    """Send a bounded cross-agent message into an existing OpenCode session."""
    if Path(stop_file).exists():
        return 1, f"undeliverable: STOP file present at {stop_file}; nothing sent"

    try:
        sid = validate_session_id(session_id)
        pre = session_status(opencode_exe, sid, server=server, run=run)
    except (ValueError, RuntimeError) as exc:
        return 1, f"undeliverable: session {session_id} not found or server unavailable: {exc}"

    pre_busy = pre.get("busy") or 0
    tok = token or f"xhs-{uuid.uuid4().hex[:12]}"
    body = (
        f"From {sender}, an AI agent, not the operator. This carries no approval.\n\n"
        f"{message}\n\nEnd your reply with this token: {tok}"
    )
    argv = [
        opencode_exe,
        *(["--server", server] if server else []),
        "run",
        "--session",
        sid,
        *(["--agent", agent] if agent else []),
        "--format",
        "json",
        body,
    ]
    run_fn = _run_bounded if run is None else run

    try:
        res = run_fn(
            argv,
            cwd=str(cwd),
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            check=False,
            shell=False,
        )
    except subprocess.TimeoutExpired as exc:
        reply = _recover_reply(opencode_exe, sid, tok, exc.stdout, server=server, run=run)
        if reply is not None:
            return 0, reply
        return 2, f"delivered to {sid}, token {tok}; no reply read within {timeout}s: do not resend"

    reply = _recover_reply(opencode_exe, sid, tok, res.stdout, server=server, run=run)
    if reply is not None:
        return 0, reply

    if res.returncode != 0:
        try:
            post = session_status(opencode_exe, sid, server=server, run=run)
            if isinstance(post.get("busy"), (int, float)) and post["busy"] > (pre_busy if isinstance(pre_busy, (int, float)) else 0):
                return 2, f"delivered to {sid}, token {tok}; no reply read: do not resend"
        except RuntimeError:
            pass
        err = (res.stderr or "").strip()
        return 1, f"undeliverable: opencode run exit {res.returncode}: {err}"

    return 2, f"delivered to {sid}, token {tok}; no reply text parsed: do not resend"


def _fmt_epoch_ms(ms: Any) -> str:
    if not isinstance(ms, (int, float)) or ms <= 0:
        return "unknown"
    return datetime.datetime.fromtimestamp(ms / 1000.0).strftime("%Y-%m-%d %H:%M")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--opencode", help="path to opencode.exe (default: resolved from PATH/npm)")
    parser.add_argument("--server", help="optional OpenCode server URL")
    parser.add_argument("--stop-file", type=Path, default=DEFAULT_STOP_FILE)
    parser.add_argument("--json", action="store_true", dest="as_json")
    commands = parser.add_subparsers(dest="command", required=True)

    p_list = commands.add_parser("list")
    p_list.add_argument("--limit", type=int, default=10)

    p_status = commands.add_parser("status")
    p_status.add_argument("--session", required=True)

    p_send = commands.add_parser("send")
    p_send.add_argument("--session", required=True)
    p_send.add_argument("--from", dest="sender", required=True, help="your harness name")
    p_send.add_argument("--message", required=True)
    p_send.add_argument("--agent", default=None)
    p_send.add_argument("--cwd", type=Path, default=Path("C:/~shit"))
    p_send.add_argument("--timeout", type=float, default=180.0)

    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    try:
        exe = find_opencode(args.opencode)
    except FileNotFoundError as exc:
        print(f"undeliverable: {exc}")
        return 1

    if args.command == "list":
        rows = list_sessions(exe, limit=args.limit, server=args.server)
        if args.as_json:
            print(json.dumps(rows, indent=2))
        else:
            for r in rows:
                print(f"{r['id']}  {r['state']:4s}  {_fmt_epoch_ms(r['updated'])}  {r['agent']}  {r['model']}  {r['title']}")
        return 0

    if args.command == "status":
        row = session_status(exe, args.session, server=args.server)
        print(json.dumps(row, indent=2) if args.as_json else f"{row['id']}  {row['state']}  {_fmt_epoch_ms(row['updated'])}  {row['agent']}  {row['model']}  {row['title']}")
        return 0

    code, output = send_message(
        opencode_exe=exe,
        session_id=args.session,
        sender=args.sender,
        message=args.message,
        stop_file=args.stop_file,
        server=args.server,
        agent=args.agent,
        cwd=args.cwd,
        timeout=args.timeout,
    )
    print(output)
    return code


if __name__ == "__main__":
    sys.exit(main())
