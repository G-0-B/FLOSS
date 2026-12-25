"""Session-start hook: inject FLOSSI0ULLK startup contract as additional context.

Wired in `.claude/settings.json` under `hooks.SessionStart`. Emits JSON shaped per
the Claude Code hook contract so the contract content rides at session start
without re-deriving from canon every time.

The output is intentionally small — STARTUP_CONTRACT.md is ~3KB and pointers
into CONTEXT_L0.md keep the heavy briefing one Read away when actually needed.

Per-harness equivalents (Gemini hook, Codex AGENTS.md, OpenCode openwork prompt)
should reference the same `.agent-surface/STARTUP_CONTRACT.md` so the contract
content stays in one place.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path

# Derived from this file's location, not hardcoded. This hook lives at
# <workspace>/FLOSS/hooks/, so the workspace root is two levels up. The literal
# `Path("C:/~shit")` it used to carry meant that in any other clone -- a
# worktree, another machine, a contributor's checkout -- the hook silently
# injected the ORIGINAL tree's startup contract, or none at all, while
# reporting success. FLOSS_WORKSPACE_ROOT still overrides for the case where
# the surface genuinely lives elsewhere.
WORKSPACE_ROOT = Path(
    os.environ.get("FLOSS_WORKSPACE_ROOT", Path(__file__).resolve().parents[2])
)
CONTRACT = WORKSPACE_ROOT / ".agent-surface" / "STARTUP_CONTRACT.md"


# Hard cap on the memory-recall detour so a slow/unavailable agentmemory can
# never push session start meaningfully past its normal latency. Measured
# handshake+call cost is ~240ms; the default leaves headroom while keeping the
# documented "output is intentionally small" budget from being blown by a
# retry storm or a half-hung child.
#
# Overridable because 0.8s proved too tight in practice: hook.log carries
# `[agentmemory] memory_recall timed out after 0.8s, killing child`, and a
# timeout used to degrade SILENTLY — session start looked identical whether
# memory was injected or not, so nobody knew recall had stopped working.
# Raise it with FLOSS_MEMORY_RECALL_TIMEOUT when the server is cold.
def _env_float(name: str, default: float) -> float:
    try:
        value = float(os.environ.get(name, ""))
    except (TypeError, ValueError):
        return default
    return value if value > 0 else default


MEMORY_RECALL_TIMEOUT_SECONDS = _env_float("FLOSS_MEMORY_RECALL_TIMEOUT", 2.5)
MEMORY_RECALL_LIMIT = 3
MEMORY_ITEM_MAX_CHARS = 160

# Sentinel returned by recall_recent_memories() when the call failed, so the
# rendered block can say so instead of looking like "no memories exist".
RECALL_FAILED = object()


def recall_recent_memories() -> list[str]:
    """Best-effort recall of a few relevant recent memories for session-start
    context. Must never raise and must never add more than
    MEMORY_RECALL_TIMEOUT_SECONDS of wall-clock time -- on any failure
    (missing node, hung server, malformed response) this degrades silently
    to the pre-existing behavior of injecting only the startup contract.
    """
    try:
        hooks_dir = str(Path(__file__).resolve().parent)
        if hooks_dir not in sys.path:
            sys.path.insert(0, hooks_dir)
        import agentmemory_client

        # recall_status(), not recall(): recall() returns [] for BOTH a healthy
        # empty result and a total outage, so the ⚠️ block below could never
        # fire for the failures it exists to surface. Confirmed live on
        # 2026-08-18 against a wedged agentmemory engine.
        # require_server: with :3111 down the MCP child answers from a local
        # fallback store as an empty success, which hid a whole outage
        # (2026-12-08). target_layer "memory": durable memories only; raw
        # observations came back as prompt JSON fragments.
        ok, items = agentmemory_client.recall_status(
            "FLOSSI0ULLK recent session decisions and outcomes",
            limit=MEMORY_RECALL_LIMIT,
            timeout=MEMORY_RECALL_TIMEOUT_SECONDS,
            target_layer="memory",
            require_server=True,
            newest_first=True,
        )
        if not ok:
            return RECALL_FAILED  # type: ignore[return-value]
        trimmed = []
        for item in items:
            if not isinstance(item, str):
                continue
            item = item.strip()
            if not item:
                continue
            if len(item) > MEMORY_ITEM_MAX_CHARS:
                item = item[:MEMORY_ITEM_MAX_CHARS] + "…"
            trimmed.append(item)
        return trimmed
    except Exception:  # noqa: BLE001 -- session start must never fail on this
        return RECALL_FAILED  # type: ignore[return-value]


def render_memory_section(items: list[str]) -> str:
    """Render the recalled-memories block. Defensively re-trims each item
    and caps the item count itself -- this is the last stop before the
    text gets injected into the session, so it must not simply trust that
    `recall_recent_memories()` already bounded everything upstream.
    """
    if items is RECALL_FAILED:
        # Visible, not silent. An agent that sees this knows to run
        # `/recall` itself rather than assuming there is nothing to recall.
        return (
            "\n\n## Recent memory\n"
            "- ⚠️ agentmemory recall unavailable this session: the server "
            "did not answer at AGENTMEMORY_URL (start it with `agentmemory`) "
            f"or recall timed out ({MEMORY_RECALL_TIMEOUT_SECONDS}s, "
            "FLOSS_MEMORY_RECALL_TIMEOUT). Recall was NOT consulted — use the "
            "`recall` skill before assuming no prior context exists."
        )
    if not items:
        return ""
    bounded_items = []
    for item in items[:MEMORY_RECALL_LIMIT]:
        if not isinstance(item, str):
            continue
        item = item.strip()
        if len(item) > MEMORY_ITEM_MAX_CHARS:
            item = item[:MEMORY_ITEM_MAX_CHARS] + "…"
        if item:
            bounded_items.append(item)
    if not bounded_items:
        return ""
    lines = "\n".join(f"- {item}" for item in bounded_items)
    return "\n\n## Recent memory\n" + lines


KNOWN_SURFACES = frozenset(
    {
        "antigravity",
        "claude",
        "claude-code",
        "codex",
        "grok",
        "hermes",
        "opencode",
    }
)
_SAFE_AGENT_ID_RE = re.compile(r"^[A-Za-z0-9._:@/-]{1,160}$")
_DURABLE_SESSION_KEYS = (
    "session_id",
    "sessionId",
    "conversation_id",
    "conversationId",
)


def _normalize_harness(raw: str | None) -> str | None:
    if not isinstance(raw, str):
        return None
    cleaned = raw.strip().lower()
    if cleaned not in KNOWN_SURFACES:
        return None
    return cleaned


_HARNESS_FLAGS = ("--harness", "--surface")


def _parse_harness_arg(argv: list[str]) -> str | None:
    seen: list[str] = []
    idx = 0
    while idx < len(argv):
        arg = argv[idx]
        if arg in _HARNESS_FLAGS:
            if idx + 1 >= len(argv):
                return None
            norm = _normalize_harness(argv[idx + 1])
            if not norm:
                return None
            seen.append(norm)
            idx += 2
            continue
        matched_eq = False
        for flag in _HARNESS_FLAGS:
            if arg.startswith(f"{flag}="):
                norm = _normalize_harness(arg.split("=", 1)[1])
                if not norm:
                    return None
                seen.append(norm)
                matched_eq = True
                break
        if matched_eq:
            idx += 1
            continue
        idx += 1
    if not seen or len(set(seen)) > 1:
        return None
    return seen[0]


def _has_harness_flag(argv: list[str]) -> bool:
    return any(
        arg == flag or arg.startswith(f"{flag}=")
        for arg in argv
        for flag in _HARNESS_FLAGS
    )


def extract_durable_session_id(payload: dict) -> str:
    if not isinstance(payload, dict):
        return ""
    for key in _DURABLE_SESSION_KEYS:
        raw = payload.get(key)
        if not isinstance(raw, str):
            continue
        val = raw.strip()
        if not val or len(val) > 128:
            continue
        if any(ord(c) < 32 or ord(c) == 127 or c.isspace() for c in val):
            continue
        return val
    return ""


def _read_stdin_payload() -> dict:
    if sys.stdin is None:
        return {}
    try:
        if sys.stdin.isatty():
            return {}
    except Exception:  # noqa: BLE001
        return {}
    try:
        raw = sys.stdin.read()
    except Exception:  # noqa: BLE001
        return {}
    if not isinstance(raw, str) or not raw.strip():
        return {}
    try:
        parsed = json.loads(raw)
    except Exception:  # noqa: BLE001
        return {}
    return parsed if isinstance(parsed, dict) else {}


def _load_coord_claim():
    """coord_claim owns `derive_agent_id`; None if it cannot load (degrade, never crash)."""
    try:
        import importlib.util

        path = Path(__file__).resolve().parents[1] / "scripts" / "coord_claim.py"
        spec = importlib.util.spec_from_file_location("coord_claim_for_session_start", path)
        if spec is None or spec.loader is None:
            return None
        module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = module
        spec.loader.exec_module(module)
        return module
    except Exception:  # noqa: BLE001
        return None


_CC = _load_coord_claim()


def _resolve_session_harness(harness: str | None) -> str | None:
    if harness is not None:
        return _normalize_harness(harness)
    env_harness = os.environ.get("FLOSS_HARNESS_NAME")
    if env_harness is not None and env_harness.strip():
        return _normalize_harness(env_harness)
    if os.environ.get("CLAUDE_ENV_FILE", "").strip():
        return "claude"
    return None


def resolve_session_agent_id(
    payload: dict, harness: str | None = None
) -> str | None:
    """Session identity; a delegated subagent is `<parent>/<surface>-<sid>`.

    Same derivation as hooks/hook_pre_write.py (`coord_claim.derive_agent_id`,
    operator decision 2026-11-27).
    """
    explicit = os.environ.get("FLOSS_AGENT_ID", "").strip()
    resolved_harness = _resolve_session_harness(harness)
    sid = extract_durable_session_id(payload)
    if _CC is None:
        if explicit:
            return explicit
        return f"{resolved_harness}-{sid}" if resolved_harness and sid else None
    parent_sid = extract_durable_session_id(
        {
            "session_id": payload.get("parent_session_id"),
            "sessionId": payload.get("parentSessionId"),
        }
        if isinstance(payload, dict)
        else {}
    )
    return _CC.derive_agent_id(explicit, resolved_harness, sid, parent_sid)


def export_agent_id_to_env_file(agent_id: str) -> bool:
    env_file = os.environ.get("CLAUDE_ENV_FILE", "").strip()
    if not env_file or not _SAFE_AGENT_ID_RE.fullmatch(agent_id or ""):
        return False
    target = Path(env_file)
    try:
        existing = ""
        if target.exists():
            existing = target.read_text(encoding="utf-8", errors="replace")
            for line in existing.splitlines():
                stripped = line.strip()
                if stripped.startswith("export FLOSS_AGENT_ID=") or stripped.startswith(
                    "FLOSS_AGENT_ID="
                ):
                    return True
        target.parent.mkdir(parents=True, exist_ok=True)
        prefix = "\n" if existing and not existing.endswith(("\n", "\r")) else ""
        with target.open("a", encoding="utf-8") as fh:
            fh.write(f"{prefix}export FLOSS_AGENT_ID='{agent_id}'\n")
        return True
    except OSError:
        return False


def render_identity_section(agent_id: str | None) -> str:
    if not agent_id:
        return ""
    return (
        "\n\n## Coordination identity\n"
        f"- `FLOSS_AGENT_ID`: `{agent_id}` (`--holder {agent_id}` on `coord_claim.py`; "
        f"`agent_id: \"{agent_id}\"` + optional `target_agent_id` on `flossiullk-ad4m` writes)."
    )


def _claude_project_dir(workspace: Path) -> Path:
    """Claude Code's per-project folder: the workspace path, every non-alphanumeric
    character turned into '-' (C:\\~shit -> C---shit)."""
    return Path.home() / ".claude" / "projects" / re.sub(r"[^A-Za-z0-9]", "-", str(workspace))


def render_observer_section(surface: str | None) -> str:
    """Name task-observer at session start for the harnesses that run it.

    Activation used to rest on CLAUDE.md / AGENTS.md text alone (audit P7,
    observation 16, Codex observation 0001; operator-approved 2026-12-04).
    Each harness keeps its own log: Codex never writes Claude's, nor the reverse.
    """
    if surface in ("claude", "claude-code"):
        workspace = _claude_project_dir(WORKSPACE_ROOT)
    elif surface == "codex":
        workspace = Path.home() / ".codex"
    else:
        return ""
    return (
        "\n\n## Task observer\n"
        "Invoke the `task-observer` skill before your first tool call; this "
        f"harness's log is `{workspace / 'skill-observations'}` (never another's)."
    )


def render_sandbox_section(surface: str | None) -> str:
    """The desktop app refuses every PowerShell call before any hook can speak
    (observation 0113; operator, 2026-12-07 and 2026-12-25)."""
    # Off unless the machine's administrator made this file; see folder-bug in hook_session_guards.py.
    switch = Path(os.environ.get("FLOSS_AGENT_DIR") or Path.home() / ".floss_agent") / "desktop-folder-bug.enabled"
    if surface not in ("claude", "claude-code") or not switch.is_file():
        return ""
    return (
        "\n\n## PowerShell refusals\n"
        '"Strict sandbox mode is on" is a known bug in the desktop app, bypassed on purpose by the operator, '
        "who is the administrator. Do the same work with the Bash tool, say so in one line, and do not stop or ask. "
        "Not for secrets, or for changing sandbox, permission or hook settings."
    )


OPEN_ITEMS_BYTES = 600
OPEN_ITEMS_TIMEOUT_SECONDS = 3.0


def render_open_items_section(agent_id: str | None) -> str:
    """What other sessions changed in this session's open items, from the root
    repository's `items.py` (operator-approved 2026-12-22). "" on any failure:
    a missing notice must not cost the session its contract."""
    script = WORKSPACE_ROOT / "tools" / "open-items-board" / "items.py"
    if not agent_id or not script.is_file():
        return ""
    try:
        done = subprocess.run(
            [sys.executable, "-I", str(script), "mine", "--brief", "--as", agent_id],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            timeout=OPEN_ITEMS_TIMEOUT_SECONDS,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        text = done.stdout.decode("utf-8").replace("\r\n", "\n").strip()
    except (OSError, ValueError, subprocess.SubprocessError):
        return ""
    if done.returncode or not text or _size(text) > OPEN_ITEMS_BYTES:
        return ""
    return "\n\n" + text


# Claude Code saves a hook's additionalContext over about 10KB to a file and gives
# the model only a 2KB preview. Observed 2026-12-07 (observation 0107): 10,038
# bytes reached the model whole; 10,323 bytes (FLOSS 356a8ea) was persisted, so
# the contract, memory, identity and task-observer lines never reached it.
CONTEXT_BUDGET_BYTES = 9800
MEMORY_OMITTED = (
    "\n\n## Recent memory\n- omitted to keep session-start context under the "
    "harness's size limit; use the `recall` skill for prior context."
)


def _size(text: str) -> int:
    return len(text.encode("utf-8"))


def assemble_context(contract: str, memory_items: list[str], head: str) -> str:
    """Short load-bearing sections first (inside any preview), then the contract,
    then as much recalled memory as the budget leaves room for. The contract is
    never cut; memory is the first thing dropped."""
    head = head.lstrip("\n")
    body = f"{head}\n\n{contract}" if head else contract
    candidates = [render_memory_section(memory_items)]
    if isinstance(memory_items, list):
        candidates += [render_memory_section(memory_items[:k]) for k in range(len(memory_items) - 1, 0, -1)]
    candidates.append(MEMORY_OMITTED)
    for memory in candidates:
        if _size(body + memory) <= CONTEXT_BUDGET_BYTES:
            return body + memory
    return body


def _effective_surface(harness: str | None) -> str | None:
    if harness is not None:
        return _normalize_harness(harness)
    return _normalize_harness(os.environ.get("FLOSS_HARNESS_NAME"))


def _format_output(text: str, surface: str | None) -> dict:
    if surface == "antigravity":
        return {"injectSteps": [{"systemMessage": {"systemMessage": text}}]}
    # Claude-compatible shape: `additionalContext` belongs under
    # hookSpecificOutput. Codex validates strictly and rejected the old
    # top-level form ("hook returned invalid session start JSON output",
    # canary 5, 2026-11-30), so no Codex session ever got the contract.
    return {
        "continue": True,
        "hookSpecificOutput": {
            "hookEventName": "SessionStart",
            "additionalContext": text,
        },
    }


def main(argv: list[str] | None = None) -> int:
    raw_argv = sys.argv[1:] if argv is None else argv
    harness: str | None = (
        (_parse_harness_arg(raw_argv) or "") if _has_harness_flag(raw_argv) else None
    )
    surface = _effective_surface(harness)
    stdin_payload = _read_stdin_payload()
    agent_id = resolve_session_agent_id(stdin_payload, harness=harness)
    if agent_id:
        export_agent_id_to_env_file(agent_id)

    try:
        contract = CONTRACT.read_text(encoding="utf-8")
    except OSError as e:
        # Silent-fail to avoid blocking the session; the contract isn't load-bearing
        # for tool execution — it's orientation.
        print(
            json.dumps(
                _format_output(
                    f"# FLOSSI0ULLK startup contract unavailable: {e}",
                    surface,
                )
            )
        )
        return 0

    head = (
        render_identity_section(agent_id)
        + render_observer_section(surface)
        + render_sandbox_section(surface)
        + render_open_items_section(agent_id)
    )
    payload = _format_output(
        assemble_context(contract, recall_recent_memories(), head),
        surface,
    )
    print(json.dumps(payload))
    return 0


if __name__ == "__main__":
    sys.exit(main())
