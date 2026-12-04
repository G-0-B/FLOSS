"""One-time session guards for agents: use st for searches, keep the record fresh.

Both guards stop the agent ONCE, tell it why, and let the identical next
attempt through. They are nudges for the agent, not hard gates: the operator
asked for "a one time blocker which passes on next call of the same" (2026-11-28).

Modes (``--mode``), each with ``--surface <harness>``:

``search-nudge``  (PreToolUse on shell/search tools)
    A grep/rg/find/findstr/Select-String/Get-ChildItem -Recurse style search
    (or a Grep/Glob tool call) is refused the first time, with the st
    command to use instead. The same call repeated is allowed: the agent
    may still need grep when st cannot do the job. Pipe filters
    (``git log | grep x``) are not searches of files and are never refused.

``note-write``  (PostToolUse on write tools)
    Appends each written path to this session's ledger. Never blocks.

``record-freshness``  (Stop)
    If this session wrote files in the workspace after its last write under
    ``.toilet/open_items/`` (or never wrote there), the stop is blocked once
    with a reason telling the agent to update its open-items record. The
    next stop passes; a later batch of new writes can trigger it again.

``relative-links``  (Stop)
    If the last turn's reply holds a markdown link whose target starts with
    ``../`` or ``..\\`` (code fences and inline code ignored), the stop is
    blocked once and the agent is asked for absolute paths: a reply is read
    from other sessions and folders, where ``../`` points somewhere else.
    The identical next stop passes. A nudge, not a gate: the desktop app
    itself asks for working-directory-relative links (audit P5, observation
    0092; replay 2026-12-04: 23 of 5,142 reply blocks, all real).

State lives in user scope: ``$FLOSS_AGENT_DIR/session-guards/<agent>.json``
(default ``~/.floss_agent``). The agent identity is the one the FLOSS write
hooks use (``<surface>-<session id>``, or ``FLOSS_AGENT_ID``). Without an
identity a guard cannot remember its first refusal, so it never blocks.

Any internal error fails OPEN (exit 0, no output): these are nudges, and a
broken nudge must not stop an agent working.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import sys
import time
from pathlib import Path
from typing import Any

HOOKS_DIR = Path(__file__).resolve().parent
WORKSPACE_ROOT = Path(
    os.environ.get("FLOSS_WORKSPACE_ROOT") or HOOKS_DIR.parent.parent
).resolve()
AGENT_DIR = Path(os.environ.get("FLOSS_AGENT_DIR") or Path.home() / ".floss_agent")
STATE_DIR = AGENT_DIR / "session-guards"
RECORD_DIR_REL = ".toilet/open_items/"

ST_HINT = (
    'Search with st instead: st --mode ai --everything --search "PATTERN" C:/path '
    '(file contents) or st --mode ai --everything --find "REGEX" C:/path (file names); '
    "use C:/ style paths, or the smart-tree MCP (smart-tree__search). If st cannot "
    "do this search, repeat the exact same call and it will be allowed."
)

# A search command at command position: start of the line or after ; && || (
# not after a pipe, so `cmd | grep x` (filtering output) is never matched.
_SEARCH_CMD = re.compile(
    r"""(?ix)
    (?:^|[;&(]\s*|\&\&\s*|\|\|\s*|\$\(\s*)
    (?:sudo\s+)?
    (?:
        (?:e|f)?grep\b | rg\b | ag\b | ack\b | findstr\b | find\s | find$
      | select-string\b | sls\s
      | (?:get-childitem|gci|dir|ls)\b[^|;&]*?\s-r(?:ecurse)?\b
      | dir\b[^|;&]*?\s/s\b
    )
    """
)
SHELL_TOOLS = {"bash", "powershell", "shell", "exec", "local_shell", "unified_exec",
               "run_terminal_cmd", "run_terminal_command", "run_command", "terminal"}
SEARCH_TOOLS = {"grep", "glob", "search", "find", "search_files", "grep_search", "find_by_name"}


def _arg(name: str) -> str | None:
    argv = sys.argv[1:]
    for i, item in enumerate(argv):
        if item == name and i + 1 < len(argv):
            return argv[i + 1]
        if item.startswith(name + "="):
            return item.split("=", 1)[1]
    return None


def read_payload() -> dict[str, Any]:
    raw = sys.stdin.read()
    if not raw.strip():
        return {}
    data = json.loads(raw)
    return data if isinstance(data, dict) else {}


def tool_name(payload: dict[str, Any]) -> str:
    return str(payload.get("tool_name") or payload.get("toolName") or "")


def tool_input(payload: dict[str, Any]) -> dict[str, Any]:
    raw = payload.get("tool_input", payload.get("toolInput"))
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except ValueError:
            return {"command": raw}
    return raw if isinstance(raw, dict) else {}


def agent_id(payload: dict[str, Any], surface: str) -> str | None:
    explicit = os.environ.get("FLOSS_AGENT_ID", "").strip()
    if explicit:
        return explicit
    try:
        sys.path.insert(0, str(HOOKS_DIR))
        import hook_pre_write  # noqa: PLC0415

        return hook_pre_write.extract_agent_id(payload, harness=surface)
    except Exception:  # noqa: BLE001 - identity lookup must not break the hook
        for key in ("session_id", "sessionId", "conversation_id", "conversationId"):
            value = payload.get(key)
            if isinstance(value, str) and value.strip():
                return f"{surface}-{value.strip()}"
        return None


def _state_path(agent: str) -> Path:
    safe = re.sub(r"[^A-Za-z0-9._-]", "_", agent)[:120]
    digest = hashlib.sha256(agent.encode("utf-8")).hexdigest()[:10]
    return STATE_DIR / f"{safe}-{digest}.json"


def load_state(agent: str) -> dict[str, Any]:
    path = _state_path(agent)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def save_state(agent: str, state: dict[str, Any]) -> None:
    path = _state_path(agent)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, path)


def command_text(payload: dict[str, Any]) -> str:
    inp = tool_input(payload)
    cmd = inp.get("command", inp.get("cmd", inp.get("CommandLine", "")))
    if isinstance(cmd, list):
        cmd = " ".join(str(part) for part in cmd)
    return str(cmd or "")


_HEREDOC = re.compile(r"<<-?\s*(['\"]?)(\w+)\1[^\n]*\n.*?^\s*\2\s*$", re.S | re.M)
_QUOTED = re.compile(r"'[^']*'|\"(?:[^\"\\]|\\.)*\"")


def strip_literals(cmd: str) -> str:
    """Blank out heredoc bodies and quoted strings: a `grep` inside an echo,
    a printf argument or a commit message is text, not a search (false
    positive seen 2026-11-29: `printf '... rows; grep -n found ...'`)."""
    cmd = _HEREDOC.sub(" ", cmd)
    return _QUOTED.sub("''", cmd)


def is_search(payload: dict[str, Any]) -> bool:
    name = tool_name(payload).lower()
    if name in SEARCH_TOOLS:
        return True
    if name and name not in SHELL_TOOLS:
        return False
    return bool(_SEARCH_CMD.search(strip_literals(command_text(payload))))


_VOLATILE_INPUT_KEYS = {"description", "timeout", "run_in_background", "dangerouslyDisableSandbox"}


def call_key(payload: dict[str, Any]) -> str:
    """What makes two calls "the same": the command text for a shell tool,
    the search arguments for a search tool. Harnesses add fields that vary
    between otherwise identical calls (a description, ids, timeouts), so the
    whole tool_input cannot be the key (seen live in Claude Code 2026-11-28)."""
    name = tool_name(payload).lower()
    if name in SHELL_TOOLS:
        what: Any = " ".join(command_text(payload).split())
    else:
        what = {k: v for k, v in tool_input(payload).items() if k not in _VOLATILE_INPUT_KEYS}
    body = json.dumps({"tool": name, "what": what}, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(body.encode("utf-8")).hexdigest()[:20]


_EMITTED = False


def emit_block_pre(reason: str, surface: str = "") -> int:
    """PreToolUse refusal, understood by Claude Code, Codex, Grok, Hermes
    (exit 2 + stderr) and, in its own contract, Antigravity."""
    global _EMITTED
    _EMITTED = True
    if surface == "antigravity":
        print(json.dumps({"decision": "deny", "reason": reason}))
        return 0
    print(
        json.dumps(
            {
                "decision": "block",
                "reason": reason,
                "hookSpecificOutput": {
                    "hookEventName": "PreToolUse",
                    "permissionDecision": "deny",
                    "permissionDecisionReason": reason,
                },
            }
        )
    )
    print(reason, file=sys.stderr)
    return 2


def emit_block_stop(reason: str) -> int:
    """Stop block: the agent keeps working with `reason` as its instruction."""
    global _EMITTED
    _EMITTED = True
    print(json.dumps({"decision": "block", "reason": reason}))
    return 0


def mode_search_nudge(payload: dict[str, Any], surface: str) -> int:
    if not is_search(payload):
        return 0
    agent = agent_id(payload, surface)
    if not agent:
        return 0
    state = load_state(agent)
    seen = state.setdefault("nudged", [])
    key = call_key(payload)
    if key in seen:
        return 0
    seen.append(key)
    del seen[:-200]
    save_state(agent, state)
    return emit_block_pre("Workspace rule: use st, not grep/find, for searches. " + ST_HINT, surface)


_PATH_KEYS = ("file_path", "filePath", "path", "Path", "target_file", "TargetFile", "targetFile")
_PATCH_PATH = re.compile(r"^\*\*\* (?:Add|Update|Delete) File: (.+)$", re.M)


def written_paths(payload: dict[str, Any]) -> list[str]:
    inp = tool_input(payload)
    paths = [str(inp[k]) for k in _PATH_KEYS if isinstance(inp.get(k), str) and inp[k].strip()]
    for value in inp.values():
        if isinstance(value, str) and "*** " in value:
            paths.extend(m.strip() for m in _PATCH_PATH.findall(value))
    cwd = payload.get("cwd")
    out = []
    for raw in paths:
        p = Path(raw)
        if not p.is_absolute() and isinstance(cwd, str) and cwd:
            p = Path(cwd) / p
        out.append(str(p))
    return out


def _workspace_rel(path_str: str) -> str | None:
    try:
        rel = Path(path_str).resolve().relative_to(WORKSPACE_ROOT)
    except (ValueError, OSError):
        return None
    return rel.as_posix()


def mode_note_write(payload: dict[str, Any], surface: str) -> int:
    agent = agent_id(payload, surface)
    if not agent:
        return 0
    rels = [r for r in (_workspace_rel(p) for p in written_paths(payload)) if r]
    if not rels:
        return 0
    state = load_state(agent)
    seq = int(state.get("seq", 0))
    for rel in rels:
        if rel.startswith(".git/") or "/.git/" in rel:
            continue
        seq += 1
        if rel.startswith(RECORD_DIR_REL):
            state["last_record_seq"] = seq
        else:
            state["last_write_seq"] = seq
            state["last_write_ts"] = time.time()
            state["writes"] = int(state.get("writes", 0)) + 1
    state["seq"] = seq
    save_state(agent, state)
    return 0


def newest_record_mtime() -> float:
    try:
        return max(
            (p.stat().st_mtime for p in (WORKSPACE_ROOT / RECORD_DIR_REL).glob("*.md")),
            default=0.0,
        )
    except OSError:
        return 0.0


def mode_record_freshness(payload: dict[str, Any], surface: str) -> int:
    if payload.get("stop_hook_active") or payload.get("stopHookActive"):
        return 0
    agent = agent_id(payload, surface)
    if not agent:
        return 0
    state = load_state(agent)
    last_write = int(state.get("last_write_seq", 0))
    last_record = int(state.get("last_record_seq", 0))
    last_block = int(state.get("blocked_at_seq", 0))
    if last_write == 0 or last_record > last_write or last_block >= last_write:
        return 0
    if newest_record_mtime() >= float(state.get("last_write_ts", float("inf"))):
        # A record file changed after this session's last counted write. It
        # may have been written through a shell, which note-write cannot see
        # (false positive reported 2026-11-29 by the open-items board
        # session). Coarse: any session's record counts. Fine for a nudge.
        return 0
    state["blocked_at_seq"] = last_write
    save_state(agent, state)
    return emit_block_stop(
        "Record freshness: this session changed workspace files since it last "
        f"updated an open-items record under C:/~shit/{RECORD_DIR_REL}. Update "
        "this session's record (item rows and changelog) with what changed, or "
        "say in your reply why no record is needed. This check fires once per "
        "batch of writes; stopping again will be allowed."
    )


_REL_LINK = re.compile(r"\]\((\.\.[/\\][^)\s]*)\)")
_FENCE = re.compile(r"```.*?```", re.S)
_INLINE = re.compile(r"`[^`\n]*`")
TRANSCRIPT_TAIL_BYTES = 4 * 1024 * 1024


def _is_prompt(content: Any) -> bool:
    """A user turn typed (or injected) as text, not a tool result."""
    if isinstance(content, str):
        return True
    return isinstance(content, list) and any(
        isinstance(c, dict) and c.get("type") == "text" for c in content
    )


def last_turn_text(payload: dict[str, Any]) -> str:
    """The reply text of the turn that is stopping."""
    direct = payload.get("last_assistant_message", payload.get("lastAssistantMessage"))
    if isinstance(direct, str):
        return direct
    path = payload.get("transcript_path") or payload.get("transcriptPath")
    if not isinstance(path, str) or not path:
        return ""
    with open(path, "rb") as handle:
        handle.seek(0, os.SEEK_END)
        handle.seek(max(0, handle.tell() - TRANSCRIPT_TAIL_BYTES))
        lines = handle.read().decode("utf-8", "replace").splitlines()
    texts: list[str] = []
    for line in reversed(lines):
        try:
            record = json.loads(line)
        except ValueError:
            continue
        if not isinstance(record, dict):
            continue
        message = record.get("message") if isinstance(record.get("message"), dict) else {}
        role = message.get("role") or record.get("type")
        content = message.get("content")
        if role == "user":
            if _is_prompt(content):
                break
            continue
        if role == "assistant" and isinstance(content, list):
            texts.extend(
                c["text"] for c in reversed(content)
                if isinstance(c, dict) and c.get("type") == "text" and isinstance(c.get("text"), str)
            )
    return "\n".join(reversed(texts))


def mode_relative_links(payload: dict[str, Any], surface: str) -> int:
    if payload.get("stop_hook_active") or payload.get("stopHookActive"):
        return 0
    agent = agent_id(payload, surface)
    if not agent:
        return 0
    text = last_turn_text(payload)
    links = sorted(set(_REL_LINK.findall(_INLINE.sub("", _FENCE.sub("", text)))))
    if not links:
        return 0
    key = hashlib.sha256(text.encode("utf-8", "replace")).hexdigest()
    state = load_state(agent)
    if state.get("relative_links_blocked") == key:
        return 0
    state["relative_links_blocked"] = key
    save_state(agent, state)
    shown = ", ".join(f"`{link}`" for link in links[:5]) + (" and more" if len(links) > 5 else "")
    return emit_block_stop(
        f"Relative links: your last reply links {shown}. A `../` link resolves "
        "against wherever it is read (another session, a handoff, a record), not "
        "where you wrote it. Rewrite those links as absolute paths (C:/~shit/...), "
        "or as paths from the working directory without `../`, then finish. This "
        "check fires once per reply; stopping again is allowed."
    )


FLOSS_ROOT = Path(os.environ.get("FLOSS_GUARD_REPO_ROOT") or HOOKS_DIR.parent).resolve()

# Write-ish verbs in a shell command. Deliberately broad: a match only costs
# one repeat (B is a one-time refusal), and C catches what B misses.
_WRITE_VERBS = re.compile(
    r"""(?ix)
    write_bytes | write_text | \.write\( | \bopen\([^)]*['"](?:w|a|x|wb|ab|r\+|w\+)['"]
  | \bset-content\b | \badd-content\b | \bout-file\b | \bnew-item\b | \bclear-content\b
  | \bremove-item\b | \bmove-item\b | \bcopy-item\b | \brename-item\b
  | (?:^|[\s;&|])(?:rm|del|mv|cp|ren|tee|truncate)\s
  | \bsed\s+-i | \bos\.(?:remove|replace|rename|unlink)\b | \bshutil\. | \bunlink\(
  | (?<![<>=!-])>>?(?![=&])
    """
)


def claimed_by_others(agent: str) -> list[tuple[Path, str]]:
    """(absolute path, holder) for each live path claim not held by `agent`.
    Resolved the way the pre-write hook resolves them."""
    sys.path.insert(0, str(HOOKS_DIR.parent / "scripts"))  # the tool, not the repo
    import coord_claim  # noqa: PLC0415

    out = []
    for c in coord_claim.list_claims(FLOSS_ROOT):
        if c.get("kind") != "path" or c.get("expired") or c.get("holder") == agent:
            continue
        rel = coord_claim.repo_relative_path(c["raw_id"], FLOSS_ROOT)
        out.append(((FLOSS_ROOT / rel).resolve(), str(c.get("holder"))))
    return out


def _path_forms(path: Path) -> set[str]:
    forms = {path.as_posix().lower()}
    for base in (WORKSPACE_ROOT, FLOSS_ROOT):
        try:
            forms.add(path.relative_to(base).as_posix().lower())
        except ValueError:
            pass
    return {f for f in forms if len(f) >= 4}


def _digest(path: Path) -> str | None:
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest()
    except OSError:
        return None


def mode_shell_claims(payload: dict[str, Any], surface: str) -> int:
    """B, plus the snapshot C needs. PreToolUse on shell tools."""
    if tool_name(payload).lower() not in SHELL_TOOLS:
        return 0
    agent = agent_id(payload, surface)
    if not agent:
        return 0
    claims = claimed_by_others(agent)
    state = load_state(agent)
    state["shell_snapshot"] = {str(p): [holder, _digest(p)] for p, holder in claims}
    hit = None
    cmd = command_text(payload).replace(chr(92), "/").lower()
    if claims and _WRITE_VERBS.search(cmd):
        for path, holder in claims:
            if any(form in cmd for form in _path_forms(path)):
                hit = (path, holder)
                break
    if hit:
        key = "claim:" + call_key(payload)
        seen = state.setdefault("nudged", [])
        if key not in seen:
            seen.append(key)
            del seen[:-200]
            save_state(agent, state)
            return emit_block_pre(
                f"claim blocked: {hit[0]} is held by {hit[1]}, and this shell "
                "command names it next to a write. Leave that file to its holder, "
                "or coordinate with them. If your command does not write that "
                "file, repeat the exact same call and it will be allowed.",
                surface,
            )
    save_state(agent, state)
    return 0


def emit_post_message(message: str, surface: str) -> int:
    global _EMITTED
    _EMITTED = True
    if surface == "hermes":
        print(json.dumps({"context": message}))
    elif surface == "antigravity":
        print(json.dumps({}))
    else:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": message}}))
    return 0


def mode_shell_claims_after(payload: dict[str, Any], surface: str) -> int:
    """C. PostToolUse on shell tools: never reverts, only tells the caller."""
    if tool_name(payload).lower() not in SHELL_TOOLS:
        return 0
    agent = agent_id(payload, surface)
    if not agent:
        return 0
    state = load_state(agent)
    snap = state.pop("shell_snapshot", None) or {}
    save_state(agent, state)
    changed = [(p, h) for p, (h, d) in snap.items() if _digest(Path(p)) != d]
    if not changed:
        return 0
    names = "; ".join(f"{p} (claimed by {h})" for p, h in changed)
    return emit_post_message(
        f"Claimed file changed while your shell command ran: {names}. If your "
        "command changed it, undo that change and leave the file to its holder. "
        "If it did not, ignore this: the holder may have written it meanwhile. "
        "Nothing was reverted.",
        surface,
    )


MODES = {
    "search-nudge": mode_search_nudge,
    "note-write": mode_note_write,
    "record-freshness": mode_record_freshness,
    "relative-links": mode_relative_links,
    "shell-claims": mode_shell_claims,
    "shell-claims-after": mode_shell_claims_after,
}


def _allow(mode: str, surface: str) -> int:
    """Antigravity expects an explicit answer on stdout; others take silence."""
    if surface == "antigravity":
        print(json.dumps({"decision": "allow"} if mode in ("search-nudge", "shell-claims") else {}))
    return 0


def main() -> int:
    mode = _arg("--mode") or ""
    surface = (_arg("--surface") or "").strip()
    handler = MODES.get(mode)
    if handler is None or not surface:
        return 0
    try:
        code = handler(read_payload(), surface)
    except Exception:  # noqa: BLE001 - nudges fail open
        return _allow(mode, surface)
    if not _EMITTED:
        return _allow(mode, surface)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
