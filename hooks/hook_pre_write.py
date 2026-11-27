"""
Pre-write hook for agent-native file edit tools.

Enforces Git-REF exclusive claims (`coordination-v1`) fail-closed before any
file edit in a FLOSS checkout, and captures deterministic pre-write
checkpoints for substantive edits.

Invoked with hook JSON on stdin from surfaces such as:
    - Claude Code `PreToolUse` on `Write|Edit|MultiEdit`
    - Codex `PreToolUse` on `Write|Edit|MultiEdit`
    - Gemini CLI `BeforeTool` on `write_file|replace`
    - Hermes `pre_tool_call` on `write_file|patch`
    - OpenCode plugin (`execute.before`) on `write|edit|patch|multiedit`
    - Antigravity `PreToolUse` on `write_file|edit_file|write_to_file|replace_file_content|multi_replace_file_content`

Behavior:
    1. Parse stdin JSON (fail closed exit 2 on corrupt non-empty payload)
    2. Ignore non-mutating tools
    3. Resolve target FLOSS worktree via common-dir identity (outside FLOSS -> allow)
    4. Enforce per-session identity (`FLOSS_AGENT_ID`) and Git-REF claim checks
       across worktree -> branch -> path (fail closed exit 2 on conflict/error)
    5. Capture pre-write checkpoint when `is_substantive(file_path, target_root)`
    6. Exit 0 on allow
"""

from __future__ import annotations

import importlib.util
import json
import os
import re
import subprocess
import sys
import traceback
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
AGENT_DIR = Path(os.environ.get("FLOSS_AGENT_DIR", Path.home() / ".floss_agent"))
LOG_FILE = AGENT_DIR / "hook.log"
PRE_WRITE_CHECKPOINT_DIR = AGENT_DIR / "checkpoints" / "pre_write"
EMIT_STDOUT_JSON = "--stdout-json" in sys.argv[1:]

_CC_PATH = Path(__file__).resolve().parents[1] / "scripts" / "coord_claim.py"
try:
    _CC_SPEC = importlib.util.spec_from_file_location("coord_claim_for_hook", _CC_PATH)
    if _CC_SPEC is None or _CC_SPEC.loader is None:
        raise ImportError(f"Could not build module spec for {_CC_PATH}")
    _CC = importlib.util.module_from_spec(_CC_SPEC)
    sys.modules[_CC_SPEC.name] = _CC
    _CC_SPEC.loader.exec_module(_CC)
except Exception as _cc_exc:  # noqa: BLE001
    _CC = None
    _CC_LOAD_ERR = str(_cc_exc)
else:
    _CC_LOAD_ERR = ""

SUBSTANTIVE_PATH_SEGMENTS = ("/packages/",)
SUBSTANTIVE_EXTENSIONS = (".py", ".rs", ".toml")
CANON_PATH_SEGMENTS = ("/docs/adr/", "/docs/specs/", "/docs/governance/")
CANON_EXTENSIONS = (".md", ".json")
CANON_ROOT_PREFIX = "flossi0ullk_master_metaprompt"
CANON_ROOT_SUFFIX = "_kernel.md"
SKIP_SEGMENTS = ("/tests/", "/__pycache__/", "/.venv/", "/venv/", "/archive/")
MUTATING_TOOL_NAMES = {
    # Claude Code / Codex / Grok
    "write",
    "edit",
    "multiedit",
    "search_replace",
    "apply_patch",
    # Gemini
    "write_file",
    "replace",
    # Hermes
    "patch",
    # Antigravity (AGY)
    "edit_file",
    "write_to_file",
    "replace_file_content",
    "multi_replace_file_content",
}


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


_HAS_CLI_HARNESS_FLAG: bool = _has_harness_flag(sys.argv[1:])
HARNESS_NAME: str | None = _parse_harness_arg(sys.argv[1:])


class ClaimLookupError(RuntimeError):
    """Raised when Git claim resolution or blob parsing fails."""


def log(msg: str) -> None:
    try:
        LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
        with LOG_FILE.open("a", encoding="utf-8") as f:
            f.write(msg.rstrip() + "\n")
    except Exception:
        pass


def _active_surface() -> str | None:
    if HARNESS_NAME:
        return _normalize_harness(HARNESS_NAME)
    if _HAS_CLI_HARNESS_FLAG:
        return None
    return _normalize_harness(os.environ.get("FLOSS_HARNESS_NAME"))


def finish() -> int:
    if EMIT_STDOUT_JSON:
        try:
            if _active_surface() == "antigravity":
                sys.stdout.write(json.dumps({"decision": "allow"}) + "\n")
            else:
                sys.stdout.write("{}\n")
            sys.stdout.flush()
        except Exception:
            pass
    return 0


def _clean_git_env() -> dict[str, str]:
    return {k: v for k, v in os.environ.items() if not k.upper().startswith("GIT_")}


def _git(*args: str, repo_root: Path | str = REPO_ROOT) -> subprocess.CompletedProcess[str]:
    try:
        return subprocess.run(
            ["git", "-C", str(repo_root), *args],
            env=_clean_git_env(),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise ClaimLookupError(str(exc)) from exc


def resolve_floss_worktree(path_str: str | Path, hook_root: Path) -> Path | None:
    """Return target FLOSS worktree root if path sits inside a checkout sharing hook_root's common-dir."""
    if not path_str or not str(path_str).strip():
        return None
    candidate = Path(path_str).expanduser()
    if not candidate.is_absolute():
        candidate = Path.cwd() / candidate
    start = candidate if candidate.is_dir() else candidate.parent
    hook_common = _git(
        "rev-parse",
        "--path-format=absolute",
        "--git-common-dir",
        repo_root=hook_root,
    )
    if hook_common.returncode != 0:
        raise ClaimLookupError(hook_common.stderr)
    hook_common_p = Path(hook_common.stdout.strip()).resolve()
    for d in [start, *start.parents]:
        if not d.exists():
            continue
        top = _git("rev-parse", "--show-toplevel", repo_root=d)
        if top.returncode != 0:
            continue
        common = _git(
            "rev-parse",
            "--path-format=absolute",
            "--git-common-dir",
            repo_root=d,
        )
        if common.returncode != 0:
            continue
        if Path(common.stdout.strip()).resolve() == hook_common_p:
            return Path(top.stdout.strip())
        return None
    return None


def _repo_relative(path_str: str, repo_root: Path = REPO_ROOT) -> str | None:
    if _CC is None:
        return None
    candidate = Path(path_str).expanduser()
    if not candidate.is_absolute():
        candidate = Path.cwd() / candidate
    return _CC.repo_relative_path(candidate, repo_root)


def _is_inside_repo(path_str: str) -> bool:
    return _repo_relative(path_str, REPO_ROOT) is not None


def _is_root_kernel(path_str: str, repo_root: Path = REPO_ROOT) -> bool:
    try:
        candidate = Path(path_str).expanduser()
        if not candidate.is_absolute():
            candidate = Path(repo_root) / candidate
        resolved = candidate.resolve()
    except (OSError, ValueError):
        return False
    if resolved.parent != Path(repo_root).resolve():
        return False
    name = resolved.name.lower()
    return name.startswith(CANON_ROOT_PREFIX) and name.endswith(CANON_ROOT_SUFFIX)


def is_substantive(path_str: str, target_root: Path = REPO_ROOT) -> bool:
    if not path_str:
        return False
    rel = _repo_relative(path_str, target_root)
    if rel is None:
        return False
    norm = "/" + rel.lstrip("/")
    if any(skip in norm for skip in SKIP_SEGMENTS):
        return False
    if norm.endswith(SUBSTANTIVE_EXTENSIONS) and any(
        part in norm for part in SUBSTANTIVE_PATH_SEGMENTS
    ):
        return True
    if norm.endswith(CANON_EXTENSIONS) and any(
        part in norm for part in CANON_PATH_SEGMENTS
    ):
        return True
    return _is_root_kernel(path_str, target_root)


def is_mutating_tool(tool_name: str) -> bool:
    return (tool_name or "").strip().lower() in MUTATING_TOOL_NAMES


def _clean_durable_session_id(raw: object) -> str:
    if not isinstance(raw, str):
        return ""
    val = raw.strip()
    if not val or len(val) > 128:
        return ""
    if any(ord(c) < 32 or ord(c) == 127 or c.isspace() for c in val):
        return ""
    return val


def extract_durable_session_id(payload: dict) -> str:
    if not isinstance(payload, dict):
        return ""
    for key in _DURABLE_SESSION_KEYS:
        cleaned = _clean_durable_session_id(payload.get(key))
        if cleaned:
            return cleaned
    return ""


def extract_session_id(payload: dict) -> str:
    durable = extract_durable_session_id(payload)
    if durable:
        return durable
    if not isinstance(payload, dict):
        return ""
    for key in ("tool_use_id", "toolUseId"):
        value = payload.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return ""


_PARENT_SESSION_KEYS = ("parent_session_id", "parentSessionId")


def _resolve_harness(harness: str | None) -> str | None:
    if harness is not None:
        return _normalize_harness(harness)
    if HARNESS_NAME:
        return _normalize_harness(HARNESS_NAME)
    if _HAS_CLI_HARNESS_FLAG:
        return None
    return _normalize_harness(os.environ.get("FLOSS_HARNESS_NAME"))


def extract_agent_id(payload: dict, harness: str | None = None) -> str | None:
    """Writer identity; a delegated subagent is `<parent>/<surface>-<sid>`.

    See `coord_claim.derive_agent_id` (operator decision 2026-11-27).
    """
    explicit = os.environ.get("FLOSS_AGENT_ID", "").strip()
    resolved_harness = _resolve_harness(harness)
    sid = extract_durable_session_id(payload)
    if _CC is None:
        # Claims fail closed without coord_claim; keep the pre-2026-11-27 name.
        if explicit:
            return explicit
        return f"{resolved_harness}-{sid}" if resolved_harness and sid else None
    parent_sid = ""
    if isinstance(payload, dict):
        for key in _PARENT_SESSION_KEYS:
            parent_sid = _clean_durable_session_id(payload.get(key))
            if parent_sid:
                break
    return _CC.derive_agent_id(explicit, resolved_harness, sid, parent_sid)


def current_worktree(repo_root: Path = REPO_ROOT) -> str:
    r = _git("rev-parse", "--show-toplevel", repo_root=repo_root)
    if r.returncode != 0:
        raise ClaimLookupError(r.stderr)
    return r.stdout.strip()


def current_branch(repo_root: Path = REPO_ROOT) -> str | None:
    r = _git("symbolic-ref", "--quiet", "--short", "HEAD", repo_root=repo_root)
    if r.returncode == 1:
        return None
    if r.returncode != 0:
        raise ClaimLookupError(r.stderr)
    return r.stdout.strip()


def _claim_holder(kind: str, raw_id: str, repo_root: Path = REPO_ROOT) -> str | None:
    assert _CC is not None
    ref = _CC.claim_ref(kind, raw_id, repo_root)
    r = _git("show-ref", "--verify", "--quiet", ref, repo_root=repo_root)
    if r.returncode == 1:
        return None
    if r.returncode != 0:
        raise ClaimLookupError(r.stderr)
    blob = _git("cat-file", "-p", ref, repo_root=repo_root)
    if blob.returncode != 0:
        raise ClaimLookupError(blob.stderr)
    try:
        data = json.loads(blob.stdout)
    except json.JSONDecodeError as exc:
        raise ClaimLookupError("E_CLAIM_DATA") from exc
    holder = data.get("holder") if isinstance(data, dict) else None
    if not isinstance(holder, str) or not holder.strip():
        raise ClaimLookupError("E_CLAIM_DATA")
    return holder.strip()


def is_claim_blocked(path: str, agent_id: str, repo_root: Path) -> tuple[bool, str]:
    if _CC is None:
        return True, "E_CLAIM_LOOKUP"
    candidate = Path(path).expanduser()
    if not candidate.is_absolute():
        candidate = Path.cwd() / candidate
    resolved_path = str(candidate)
    try:
        scopes: list[tuple[str, str]] = [("worktree", current_worktree(repo_root))]
        branch = current_branch(repo_root)
        if branch is not None:
            scopes.append(("branch", branch))
        scopes.append(("path", resolved_path))
        for kind, raw_id in scopes:
            holder = _claim_holder(kind, raw_id, repo_root)
            if holder is not None and not _CC.holder_permits(holder, agent_id):
                return True, holder
        return False, ""
    except _CC.ClaimIdError:
        return True, "E_ILLEGAL_ID"
    except ClaimLookupError as exc:
        code = str(exc) or "E_CLAIM_LOOKUP"
        return True, code if code.startswith("E_") else "E_CLAIM_LOOKUP"
    except (OSError, subprocess.SubprocessError):
        return True, "E_CLAIM_LOOKUP"


def is_write_allowed(path: str, agent_id: str) -> bool:
    target_root = resolve_floss_worktree(path, REPO_ROOT)
    if target_root is None:
        return True
    blocked, _ = is_claim_blocked(path, agent_id, target_root)
    return not blocked


def deny_payload(holder: str, surface: str | None = None) -> dict:
    reason = (
        f"claim blocked ({holder})"
        if holder.startswith("E_")
        else f"claim blocked: held by {holder}"
    )
    effective_surface = surface if surface is not None else _active_surface()
    if effective_surface == "antigravity":
        return {
            "decision": "deny",
            "reason": reason,
            "holder": holder,
        }
    return {
        "decision": "block",
        "reason": reason,
        "holder": holder,
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": reason,
        },
    }


def _emit_deny(holder: str) -> int:
    payload = deny_payload(holder)
    if EMIT_STDOUT_JSON:
        sys.stdout.write(json.dumps(payload) + "\n")
        sys.stdout.flush()
    else:
        sys.stderr.write(payload["reason"] + "\n")
        sys.stderr.flush()
    return 2


_APPLY_PATCH_PATH_PREFIXES = (
    "*** Update File:",
    "*** Add File:",
    "*** Delete File:",
    "*** Move to:",
)


def _extract_apply_patch_paths(tool_input: object) -> list[str]:
    """Extract target file paths from a Codex/Grok apply_patch payload."""
    texts: list[str] = []
    if isinstance(tool_input, str):
        texts.append(tool_input)
    elif isinstance(tool_input, dict):
        for key in ("input", "patch", "patch_text", "raw_input"):
            val = tool_input.get(key)
            if isinstance(val, str) and val.strip():
                texts.append(val)
        cmd = tool_input.get("command")
        if isinstance(cmd, list):
            for item in cmd:
                if isinstance(item, str) and item.strip():
                    texts.append(item)
        elif isinstance(cmd, str) and cmd.strip():
            texts.append(cmd)
    paths: list[str] = []
    seen: set[str] = set()
    for text in texts:
        for line in text.splitlines():
            stripped = line.strip()
            for prefix in _APPLY_PATCH_PATH_PREFIXES:
                if stripped.startswith(prefix):
                    candidate = stripped[len(prefix):].strip()
                    if candidate and candidate not in seen:
                        seen.add(candidate)
                        paths.append(candidate)
                    break
    return paths


def _resolve_relative_path(path_str: str, base_cwd: Path | None) -> str:
    if not path_str or base_cwd is None:
        return path_str
    p = Path(path_str).expanduser()
    if p.is_absolute():
        return path_str
    return str(base_cwd / p)


def main() -> int:
    if _CC is None:
        log(f"[hook-pre] coord_claim load failed ({_CC_LOAD_ERR}); fail closed")
    try:
        payload_raw = sys.stdin.read()
        payload = json.loads(payload_raw) if payload_raw.strip() else {}
    except Exception as exc:  # noqa: BLE001
        log(f"[hook-pre] stdin parse error: {exc}")
        return _emit_deny("E_BAD_PAYLOAD")

    tool_call = payload.get("toolCall") or {}
    tool_name = (
        payload.get("tool_name")
        or payload.get("toolName")
        or tool_call.get("name")
        or ""
    )
    raw_tool_input = payload.get("tool_input")
    if raw_tool_input is None:
        raw_tool_input = payload.get("toolInput")
    if raw_tool_input is None:
        raw_tool_input = tool_call.get("args")
    tool_input = raw_tool_input if isinstance(raw_tool_input, dict) else {}
    hook_event_name = (
        payload.get("hook_event_name") or payload.get("hookEventName") or ""
    )
    raw_cwd = payload.get("cwd")
    base_cwd = (
        Path(raw_cwd.strip())
        if isinstance(raw_cwd, str) and raw_cwd.strip()
        else None
    )

    if not is_mutating_tool(tool_name):
        return finish()

    if (tool_name or "").strip().lower() == "apply_patch":
        patch_paths = _extract_apply_patch_paths(raw_tool_input)
        if not patch_paths:
            has_payload = bool(
                (isinstance(raw_tool_input, str) and raw_tool_input.strip())
                or (isinstance(raw_tool_input, dict) and raw_tool_input)
            )
            if has_payload:
                return _emit_deny("E_BAD_PAYLOAD")
            return finish()

        resolved_targets: list[tuple[str, Path]] = []
        for raw_p in patch_paths:
            resolved_p = _resolve_relative_path(raw_p, base_cwd)
            try:
                target_root = resolve_floss_worktree(resolved_p, REPO_ROOT)
            except Exception:  # noqa: BLE001
                log(f"[hook-pre] worktree resolve crashed:\n{traceback.format_exc()}")
                return _emit_deny("E_CLAIM_WORKTREE")
            if target_root is not None:
                resolved_targets.append((resolved_p, target_root))

        if not resolved_targets:
            return finish()

        agent_id = extract_agent_id(payload)
        if not agent_id:
            return _emit_deny("E_AGENT_ID_MISSING")

        for resolved_p, target_root in resolved_targets:
            try:
                blocked, holder = is_claim_blocked(resolved_p, agent_id, target_root)
            except Exception:  # noqa: BLE001
                log(f"[hook-pre] claim lookup crashed:\n{traceback.format_exc()}")
                blocked, holder = True, "E_CLAIM_INTERNAL"
            if blocked:
                return _emit_deny(holder)
        return finish()

    file_path = (
        tool_input.get("file_path")
        or tool_input.get("filePath")
        or tool_input.get("path")
        or tool_input.get("Path")
        or tool_input.get("target_file")
        or tool_input.get("TargetFile")
        or tool_input.get("targetFile")
        or ""
    )
    if file_path:
        file_path = _resolve_relative_path(file_path, base_cwd)

    try:
        target_root = resolve_floss_worktree(file_path, REPO_ROOT)
    except Exception:  # noqa: BLE001
        log(f"[hook-pre] worktree resolve crashed:\n{traceback.format_exc()}")
        return _emit_deny("E_CLAIM_WORKTREE")

    if target_root is None:
        return finish()

    agent_id = extract_agent_id(payload)
    if not agent_id:
        return _emit_deny("E_AGENT_ID_MISSING")

    try:
        blocked, holder = is_claim_blocked(file_path, agent_id, target_root)
    except Exception:  # noqa: BLE001
        log(f"[hook-pre] claim lookup crashed:\n{traceback.format_exc()}")
        blocked, holder = True, "E_CLAIM_INTERNAL"

    if blocked:
        return _emit_deny(holder)

    if not is_substantive(file_path, target_root):
        return finish()

    if str(REPO_ROOT) not in sys.path:
        sys.path.insert(0, str(REPO_ROOT))

    try:
        from packages.metacoordinator_mcp.hashline import (
            build_pre_write_checkpoint,
            write_pre_write_checkpoint,
        )
    except Exception:  # noqa: BLE001
        log(f"[hook-pre] hashline import failed:\n{traceback.format_exc()}")
        return finish()

    path = Path(file_path)
    if not path.is_absolute():
        path = Path.cwd() / path
    try:
        pre_text = path.read_text(encoding="utf-8", errors="replace")
        source_exists = True
    except FileNotFoundError:
        pre_text = None
        source_exists = False
    except Exception as exc:  # noqa: BLE001
        log(f"[hook-pre] file read failed for {file_path}: {type(exc).__name__}: {exc}")
        return finish()

    try:
        checkpoint = build_pre_write_checkpoint(
            file_path,
            tool_name,
            tool_input,
            pre_text=pre_text,
            source_exists=source_exists,
            hook_event_name=hook_event_name,
            session_id=extract_session_id(payload),
        )
        checkpoint_path = write_pre_write_checkpoint(
            PRE_WRITE_CHECKPOINT_DIR, checkpoint
        )
    except Exception:  # noqa: BLE001
        log(f"[hook-pre] checkpoint build/write failed:\n{traceback.format_exc()}")
        return finish()

    rel_path = file_path
    try:
        rel_path = str(path.resolve().relative_to(target_root.resolve()))
    except (ValueError, OSError):
        pass

    log(
        f"[hook-pre] checkpointed {rel_path} "
        f"→ {checkpoint.get('signature', 'unknown')} "
        f"({checkpoint_path})"
    )
    return finish()


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:  # noqa: BLE001
        log(f"[hook-pre] top-level crash:\n{traceback.format_exc()}")
        sys.exit(_emit_deny("E_CLAIM_INTERNAL"))
