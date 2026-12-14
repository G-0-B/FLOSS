"""Stop nudge: operator quotes in the records this session changed must match a
turn the operator actually typed (2026-12-14).

Records under ``.toilet/`` quote the operator as plain markdown
(``operator: "commit the two files"``), and later sessions read those lines as
the operator's words. Anything that writes the file can forge or drift one
(compaction laundering; ``docs/research/2026-12-14-provenance-audit-prior-art.md``,
NOW 1). At the end of a turn this hook checks the quotes in every record this
session changed with ``scripts/quote_check.py``. If one matches no operator
turn, or matches only a turn the operator did not type (a compaction summary,
a peer session's message, a launch brief), the stop is blocked ONCE with the
list. The identical next stop passes, as with the other session guards: the
operator asked for "a one time blocker which passes on next call of the same"
(2026-11-28). A new set of findings blocks again.

Which records: open-items records, and handoffs and reports one or two levels
under ``.toilet/`` (``quote_check.default_record_paths``), modified since the
session began, whose file name appears in this session's file-tool writes or
shell commands. When the transcript cannot be read for tool calls (another
harness's payload), the modification time alone decides.

Speed: transcripts are cached in ``$FLOSS_AGENT_DIR/quote-check/index.json``
by size and modification time; a cold full scan of every transcript on this
machine took 6.7 s on 2026-12-14 and a warm one 1.1 s. The search of other
sessions stops at ``FLOSS_QUOTE_CHECK_BUDGET`` seconds (default 4); a quote
not reached by then is ``deferred`` and never blocks.

Not wired. Registering it as a mode of ``hook_session_guards.py`` and adding it
to ``shared-hook-surface.json`` is the materializer session's job (operator,
2026-12-14). Until then it runs only by hand:
``python hook_quote_check.py --surface claude-code < payload.json``.

Any internal error fails OPEN (exit 0, no output): a broken nudge must not stop
an agent working.

Limit: transcripts are agent-writable too, so this catches drift and casual
forgery, not an agent that also edits the transcript.
"""

from __future__ import annotations

import hashlib
import json
import os
import sys
import time
from pathlib import Path
from typing import Any

HOOKS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(HOOKS_DIR))
sys.path.insert(0, str(HOOKS_DIR.parent / "scripts"))

import hook_session_guards as guards  # noqa: E402
import quote_check  # noqa: E402

DEFAULT_BUDGET_S = 4.0
MTIME_SLACK_S = 60
SHOWN = 5


def _budget() -> float:
    try:
        return float(os.environ.get("FLOSS_QUOTE_CHECK_BUDGET") or DEFAULT_BUDGET_S)
    except ValueError:
        return DEFAULT_BUDGET_S


def _payload_session(payload: dict[str, Any]) -> str:
    for key in ("session_id", "sessionId", "conversation_id", "conversationId"):
        value = payload.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip().lower()
    return ""


def _file_tool_paths(payload: dict[str, Any]) -> str:
    """Lower-cased text of every path this session wrote with a file tool (not the shell:
    a shell command that only reads a record names it too)."""
    try:
        events = guards.tool_events(guards.read_records(payload))
    except OSError:
        return ""
    parts = []
    for ev in events:
        if ev.get("name", "").lower() in guards.SHELL_TOOLS:
            continue
        inp = ev.get("input") or {}
        parts += [inp[k] for k in guards._PATH_KEYS if isinstance(inp.get(k), str)]  # noqa: SLF001
    return "\n".join(parts).replace("\\", "/").lower()


def _owned(path: Path, sid: str, index: quote_check.SessionIndex) -> bool:
    """The record's header names this session (full id, 8-hex prefix or desktop local_ id)."""
    try:
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return False
    for h in quote_check.header_session_ids(lines):
        if h == sid or (len(h) == 8 and sid.startswith(h)):
            return True
        if h.startswith("local_") and index.local_to_cli(h) == sid:
            return True
    return False


def changed_records(payload: dict[str, Any], start: float, index: quote_check.SessionIndex) -> list[Path]:
    """Records modified since `start` that belong to this session: the header names it,
    or it wrote the file with a file tool. With no session id at all, the time alone decides."""
    recent = []
    for p in quote_check.default_record_paths(guards.WORKSPACE_ROOT):
        try:
            if p.stat().st_mtime >= start - MTIME_SLACK_S:
                recent.append(p)
        except OSError:
            continue
    sid = _payload_session(payload)
    if not recent or not sid:
        return recent
    written = _file_tool_paths(payload)
    return [p for p in recent if p.name.lower() in written or _owned(p, sid, index)]


def mode_quote_check(payload: dict[str, Any], surface: str) -> int:
    if payload.get("stop_hook_active") or payload.get("stopHookActive"):
        return 0
    agent = guards.agent_id(payload, surface)
    if not agent:
        return 0
    state = guards.load_state(agent)
    start = guards.session_start_ts(payload)
    if start is None:
        start = float(state.setdefault("quote_check_first_seen", time.time()))
        guards.save_state(agent, state)
    index = quote_check.SessionIndex(cache_path=quote_check.default_cache_path())
    paths = changed_records(payload, start, index)
    if not paths:
        return 0
    results = quote_check.check_files(paths, index, deadline=time.monotonic() + _budget())
    index.save()
    flagged = [r for r in results if r.outcome in quote_check.FLAGGED]
    if not flagged:
        return 0
    key = hashlib.sha256(
        "\n".join(sorted(f"{r.quote.file}\0{r.quote.line}\0{r.quote.text}\0{r.outcome}" for r in flagged)).encode(
            "utf-8", "replace"
        )
    ).hexdigest()
    if state.get("quote_check_blocked") == key:
        return 0
    state["quote_check_blocked"] = key
    guards.save_state(agent, state)
    shown = "; ".join(quote_check.flagged_line(r) for r in flagged[:SHOWN])
    more = f" and {len(flagged) - SHOWN} more" if len(flagged) > SHOWN else ""
    return guards.emit_block_stop(
        f"Quote check: {len(flagged)} operator quote(s) in records this session changed match no turn "
        f"the operator typed ({shown}{more}). 'unmatched': no operator turn holds the words. "
        "'not-operator': only a compaction summary, a peer session's message, a launch brief or other "
        "injected text holds them. Quote the operator's own turn exactly and name its session id on the "
        "line, or drop the quote marks and write it as a paraphrase. Do not edit another session's "
        "record: name its quote in your reply instead. Check by hand with "
        "C:/Python313/python.exe C:/~shit/FLOSS/scripts/quote_check.py <record>. This check fires once "
        "per set of findings; stopping again is allowed."
    )


def main() -> int:
    surface = (guards._arg("--surface") or "").strip()  # noqa: SLF001 - shared CLI helper
    if not surface:
        return 0
    try:
        return mode_quote_check(guards.read_payload(), surface)
    except Exception:  # noqa: BLE001 - nudges fail open
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
