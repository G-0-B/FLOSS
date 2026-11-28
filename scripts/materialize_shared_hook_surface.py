"""Materialize the shared FLOSSI0ULLK hook surface into generated artifacts.

Canonical source of truth:
  - `FLOSS/shared-hook-surface.json`
  - repo-owned hook scripts in `FLOSS/scripts/`

Generated artifacts:
  - `.agent-surface/hooks/HOOK_INDEX.md`
  - `.agent-surface/hooks/hook-registry.json`
  - native hook settings merged into configured agent settings
"""

from __future__ import annotations

import argparse
import io
import json
import os
import re
import sys
from collections.abc import Callable, Iterable, Mapping
from pathlib import Path

try:
    from surface_write_guard import (
        add_cli_flags,
        apply_cli_flags,
        guard_failed,
        guarded,
    )
except ModuleNotFoundError:  # imported from outside scripts/
    import sys as _sys

    _sys.path.insert(0, str(Path(__file__).resolve().parent))
    from surface_write_guard import (
        add_cli_flags,
        apply_cli_flags,
        guard_failed,
        guarded,
    )
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
WORKSPACE_ROOT = REPO_ROOT.parent
DEFAULT_MANIFEST_PATH = REPO_ROOT / "shared-hook-surface.json"
DEFAULT_OUTPUT_DIR = WORKSPACE_ROOT / ".agent-surface" / "hooks"


class HookSurfaceError(Exception):
    """Raised for manifest, target, or projection errors."""


class GatewayStateUnknown(HookSurfaceError):
    """A Hermes gateway.pid exists but cannot tell us whether a gateway is live.

    Raised by hermes_gateway_alive_for so apply_yaml_target can catch a LOCAL
    type. The underlying helper raises the agent-surface module's
    SharedSurfaceError, which this module only imports lazily -- so without a
    translation here the refusal had no type the caller could name, and it
    escaped as an exception instead of becoming a REFUSED line.
    """


def require_module(module_name: str, target: str) -> Any:
    """Import a round-trip serializer, failing loudly for one target only.

    Never fall back to a non-round-trip writer -- that would silently strip
    comments and reorder keys in large hand-maintained configs. Imported
    lazily (only when a `format: "yaml"` target is actually processed) so a
    missing package fails just that target, not every target -- mirrors
    `require_module` in `materialize_shared_agent_surface.py`.
    """
    import importlib

    try:
        return importlib.import_module(module_name)
    except ImportError as exc:  # pragma: no cover - environment dependent
        raise HookSurfaceError(
            f"Target {target!r} requires the {module_name!r} package "
            f"(pip install {module_name.split('.')[0]})"
        ) from exc


def load_json(path: Path) -> dict[str, Any]:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise HookSurfaceError(f"Missing file: {path}") from exc
    # ValueError, not only JSONDecodeError: invalid UTF-8 and an integer past
    # the digit limit raise other ValueErrors, and deep nesting raises
    # RecursionError.
    except (ValueError, RecursionError) as exc:
        raise HookSurfaceError(f"Invalid JSON in {path}: {exc}") from exc
    if not isinstance(payload, dict):
        raise HookSurfaceError(f"Expected JSON object in {path}")
    return payload


def strip_jsonc_comments(text: str) -> str:
    out: list[str] = []
    i = 0
    in_string = False
    escape = False
    while i < len(text):
        ch = text[i]
        nxt = text[i + 1] if i + 1 < len(text) else ""

        if in_string:
            out.append(ch)
            if escape:
                escape = False
            elif ch == "\\":
                escape = True
            elif ch == '"':
                in_string = False
            i += 1
            continue

        if ch == '"':
            in_string = True
            out.append(ch)
            i += 1
            continue

        if ch == "/" and nxt == "/":
            i += 2
            while i < len(text) and text[i] not in "\r\n":
                i += 1
            continue

        if ch == "/" and nxt == "*":
            i += 2
            while i + 1 < len(text) and not (text[i] == "*" and text[i + 1] == "/"):
                i += 1
            i += 2
            continue

        out.append(ch)
        i += 1

    return "".join(out)


def load_jsonc(path: Path) -> dict[str, Any]:
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError as exc:
        raise HookSurfaceError(f"Missing file: {path}") from exc
    except UnicodeDecodeError as exc:
        raise HookSurfaceError(f"Invalid JSONC in {path}: {exc}") from exc
    try:
        payload = json.loads(strip_jsonc_comments(text))
    except (ValueError, RecursionError) as exc:
        raise HookSurfaceError(f"Invalid JSONC in {path}: {exc}") from exc
    if not isinstance(payload, dict):
        raise HookSurfaceError(f"Expected JSON object in {path}")
    return payload


def normalized_json(payload: dict[str, Any]) -> str:
    return json.dumps(
        payload, sort_keys=True, ensure_ascii=False, separators=(",", ":")
    )


def write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )


def write_text(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def check_or_write_json(
    path: Path,
    payload: dict[str, Any],
    *,
    check: bool,
    dry_run: bool,
) -> tuple[str, bool]:
    changed = True
    if path.exists():
        current = load_jsonc(path) if path.suffix == ".jsonc" else load_json(path)
        changed = normalized_json(current) != normalized_json(payload)
    content = json.dumps(payload, indent=2, ensure_ascii=False) + "\n"
    return guarded(path, content, changed, check=check, dry_run=dry_run)


def check_or_write_text(
    path: Path, content: str, *, check: bool, dry_run: bool
) -> tuple[str, bool]:
    changed = True
    if path.exists():
        changed = path.read_text(encoding="utf-8") != content
    return guarded(path, content, changed, check=check, dry_run=dry_run)


def load_manifest(path: Path) -> dict[str, Any]:
    manifest = load_json(path)
    if not isinstance(manifest.get("targets"), dict):
        raise HookSurfaceError(f"{path} must contain an object-valued `targets` field")
    if not isinstance(manifest.get("rules"), list):
        raise HookSurfaceError(f"{path} must contain a list-valued `rules` field")
    hook_scripts = manifest.get("hook_scripts", [])
    if not isinstance(hook_scripts, list):
        raise HookSurfaceError(f"{path} field `hook_scripts` must be a list")
    return manifest


TEMPLATE_RE = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}")


def resolve_variables(
    manifest: dict[str, Any], workspace_root: Path | None = None
) -> dict[str, str]:
    """Resolve the manifest's `variables` block into concrete strings.

    Hook commands are plain strings handed to a shell, so before this existed
    every command had to spell out a machine-specific absolute path
    (`C:/Python313/python.exe`, the npm-global `@agentmemory` plugin root,
    ...). That made the manifest non-portable and, worse, made an upgrade or a
    relocated install a *silent* breakage: the generated settings still parse,
    the hook still "runs", and the harness just gets a nonzero exit nobody
    reads.

    Each entry is either a bare default string::

        "PYTHON": "C:/Python313/python.exe"

    or an object naming an environment variable that overrides that default::

        "AGENTMEMORY_PLUGIN_ROOT": {
            "env": "AGENTMEMORY_PLUGIN_ROOT",
            "default": "%APPDATA%/npm/node_modules/@agentmemory/agentmemory/plugin"
        }

    The resolved value additionally goes through `os.path.expandvars` +
    `~` expansion, so a default may itself reference `%APPDATA%`/`$HOME`.
    An undefined `%VAR%`/`$VAR` inside a resolved value is a loud error for
    exactly the reason `resolve_manifest_path` documents in the sibling
    agent-surface module: `expandvars` leaves an unknown variable as a literal
    rather than raising, which would bake a bogus path into every generated
    harness config.
    """
    # Defaults may be written relative to the workspace so the manifest does
    # not bake one machine's absolute path into every checkout. A default of
    # "${WORKSPACE_ROOT}/FLOSS/hooks" resolves against the tree actually being
    # materialized; without this a second clone silently generated hook
    # commands pointing back at the first one, which still "run" and just
    # exit nonzero where nobody looks.
    workspace_token = str(workspace_root) if workspace_root is not None else None
    raw = manifest.get("variables", {})
    if not isinstance(raw, dict):
        raise HookSurfaceError(
            "Manifest `variables` field must be an object if present"
        )

    resolved: dict[str, str] = {}
    for name, spec in raw.items():
        if isinstance(spec, str):
            value = spec
        elif isinstance(spec, dict):
            env_name = spec.get("env")
            default = spec.get("default")
            by_platform = spec.get("default_by_platform")
            value = None
            if isinstance(env_name, str) and env_name.strip():
                value = os.environ.get(env_name)
            # Platform-specific default beats the generic one, so a manifest
            # written on Windows does not hard-break a Linux/macOS checkout.
            # `sys.platform` keys: "win32", "linux", "darwin". Falls through to
            # `default` when the running platform is not listed, and `env`
            # still overrides everything above.
            if (value is None or not str(value).strip()) and isinstance(
                by_platform, dict
            ):
                candidate = by_platform.get(sys.platform)
                if isinstance(candidate, str) and candidate.strip():
                    value = candidate
            if value is None or not str(value).strip():
                value = default
            if not isinstance(value, str) or not value.strip():
                raise HookSurfaceError(
                    f"Variable {name!r} resolved to no value on platform "
                    f"{sys.platform!r} (env {env_name!r} unset, no matching "
                    "`default_by_platform` entry, and no usable `default`)"
                )
        else:
            raise HookSurfaceError(
                f"Variable {name!r} must be a string or an object with "
                "`env`/`default`"
            )

        if workspace_token is not None:
            value = value.replace("${WORKSPACE_ROOT}", workspace_token)
        expanded = os.path.expandvars(value)
        leftover = re.search(r"%[^%]+%|\$[A-Za-z_][A-Za-z0-9_]*", expanded)
        if leftover is not None:
            raise HookSurfaceError(
                f"Variable {name!r} references undefined environment variable "
                f"{leftover.group()!r} (expands to {expanded!r}); set it or fix "
                "the manifest"
            )
        resolved[name] = str(Path(expanded).expanduser().as_posix())
    return resolved


def expand_template(value: str, variables: dict[str, str], context: str) -> str:
    """Substitute `${NAME}` references in one string, failing loudly on unknowns.

    An unresolved `${NAME}` is never passed through: a command string carrying a
    literal `${AGENTMEMORY_PLUGIN_ROOT}` would be written into a real harness
    config and fail at hook-fire time, far from the edit that caused it.
    """

    def replace(match: re.Match[str]) -> str:
        name = match.group(1)
        if name not in variables:
            raise HookSurfaceError(
                f"{context} references undefined manifest variable "
                f"${{{name}}}; declare it under `variables` in the manifest"
            )
        return variables[name]

    return TEMPLATE_RE.sub(replace, value)


def expand_hook_commands(
    mapped_hooks: dict[str, Any], variables: dict[str, str]
) -> dict[str, Any]:
    """Return `mapped_hooks` with `${NAME}` expanded in every command string.

    Walks the nested Claude-Code-shaped structure
    (`{event: [{matcher, hooks: [{type, command}]}]}`) and rewrites only the
    `command` fields, leaving matchers, timeouts, descriptions, and any
    harness-specific keys untouched. Runs BEFORE `apply_entry_shape` so both
    the nested and flat writers see already-resolved commands.
    """
    if not variables:
        return mapped_hooks

    expanded: dict[str, Any] = {}
    for event_name, definitions in mapped_hooks.items():
        if not isinstance(definitions, list):
            expanded[event_name] = definitions
            continue
        new_definitions: list[Any] = []
        for definition in definitions:
            if not isinstance(definition, dict):
                new_definitions.append(definition)
                continue
            new_definition = dict(definition)
            inner_hooks = new_definition.get("hooks")
            if isinstance(inner_hooks, list):
                new_inner: list[Any] = []
                for inner in inner_hooks:
                    if isinstance(inner, dict) and isinstance(
                        inner.get("command"), str
                    ):
                        inner = dict(inner)
                        inner["command"] = expand_template(
                            inner["command"],
                            variables,
                            f"Hook event {event_name!r} command",
                        )
                    new_inner.append(inner)
                new_definition["hooks"] = new_inner
            new_definitions.append(new_definition)
        expanded[event_name] = new_definitions
    return expanded


class ForeignHooksInOwnedFile(HookSurfaceError):
    """A `hooks_only` file holds a hook entry the manifest does not own.

    Those files are rebuilt from the manifest alone, so writing would delete
    the entry. Surfaced as a REFUSED line, never written over.
    """


def _normalize_command(value: str) -> str:
    return value.replace("\\", "/").casefold()


def managed_command_tokens(
    manifest: dict[str, Any], workspace_root: Path, variables: dict[str, str]
) -> tuple[str, ...]:
    """Return the strings that mark a hook command as FLOSS-owned.

    THE MATERIALIZER MAY ONLY REPLACE HOOK ENTRIES IT OWNS.

    `merge_hook_payload` used to replace each managed event's whole array. The
    live user-scope Claude settings carry a third-party hook (Orca) on events
    the `claude_user` target also manages, so a user-scope write would have
    deleted it, and `--check` showed that only as DRIFT (open item 35,
    2026-11-24). Ownership is decided per hook entry instead: a command is
    owned when it contains one of these tokens (compared after
    `_normalize_command`), or equals a command the target itself renders.

    Tokens are each declared `hook_scripts` path, resolved against the
    workspace and the manifest variables, plus the workspace-relative spelling
    of an untemplated relative entry (e.g. `floss/hooks/hook_pre_write.py`).
    The second form also matches a stale copy pointing at another checkout,
    which the old whole-event replacement used to clean up and would otherwise
    double-fire. A templated absolute entry (the agentmemory plugin) matches
    only its resolved path.
    """
    tokens: set[str] = set()
    for raw_path in manifest.get("hook_scripts", []):
        if not isinstance(raw_path, str) or not raw_path.strip():
            continue
        expanded = expand_template(raw_path, variables, "Hook script path")
        candidate = Path(expanded).expanduser()
        absolute = candidate if candidate.is_absolute() else workspace_root / candidate
        tokens.add(_normalize_command(absolute.as_posix()))
        tokens.add(_normalize_command(str(absolute.resolve())))
        if "${" not in raw_path and not candidate.is_absolute():
            tokens.add(_normalize_command(candidate.as_posix()))
    return tuple(sorted(token for token in tokens if token))


def _entry_commands(entries: Any) -> list[str]:
    """Commands in one event's entry list, nested (`hooks: [...]`) or flat."""
    found: list[str] = []
    if not isinstance(entries, list):
        return found
    for entry in entries:
        if not isinstance(entry, Mapping):
            continue
        inner = entry.get("hooks")
        if isinstance(inner, list):
            for hook in inner:
                if isinstance(hook, Mapping) and isinstance(hook.get("command"), str):
                    found.append(hook["command"])
        elif isinstance(entry.get("command"), str):
            found.append(entry["command"])
    return found


def ownership_predicate(
    mapped_hooks: dict[str, Any], managed_tokens: Iterable[str] | None
) -> Callable[[str], bool]:
    """Build the owned-command test for one target.

    The target's own rendered commands are always owned, so a caller that
    passes no tokens still never deletes a hook it did not render.
    """
    tokens = {token for token in (managed_tokens or ()) if token}
    for entries in mapped_hooks.values():
        tokens.update(_normalize_command(c) for c in _entry_commands(entries) if c)

    def is_owned(command: str) -> bool:
        normalized = _normalize_command(command)
        return any(token in normalized for token in tokens)

    return is_owned


def merge_event_entries(
    existing_entries: Any,
    definitions: list[Any],
    is_owned: Callable[[str], bool],
) -> list[Any]:
    """Replace the owned hook entries of one event and keep the rest in place.

    Owned inner hooks are removed from each nested group; a group left empty is
    dropped, and a group that still holds a foreign hook is kept with only
    that hook. The new definitions go where the first owned entry was, or at
    the end when there was none, so a no-op merge is byte-stable. An empty
    `definitions` list therefore clears only the owned entries. A non-list
    existing value is replaced, as before.

    Two entries are owned without a command test: one equal to a definition
    being written (so a no-op stays a no-op), and a nested group whose `hooks`
    list is empty. That group runs nothing, so dropping it changes no
    behaviour, and the old whole-event replacement always dropped it.
    """
    if not isinstance(existing_entries, list):
        return list(definitions)
    kept: list[Any] = []
    insert_at: int | None = None
    for entry in existing_entries:
        if not isinstance(entry, Mapping):
            kept.append(entry)
            continue
        inner = entry.get("hooks")
        if entry in definitions or (isinstance(inner, list) and not inner):
            if insert_at is None:
                insert_at = len(kept)
            continue
        if isinstance(inner, list):
            foreign = [
                hook
                for hook in inner
                if not (
                    isinstance(hook, Mapping)
                    and isinstance(hook.get("command"), str)
                    and is_owned(hook["command"])
                )
            ]
            if len(foreign) == len(inner):
                kept.append(entry)
                continue
            if insert_at is None:
                insert_at = len(kept)
            if foreign:
                remainder = dict(entry)
                remainder["hooks"] = foreign
                kept.append(remainder)
            continue
        command = entry.get("command")
        if isinstance(command, str) and is_owned(command):
            if insert_at is None:
                insert_at = len(kept)
            continue
        kept.append(entry)
    if insert_at is None:
        insert_at = len(kept)
    return kept[:insert_at] + list(definitions) + kept[insert_at:]


def validate_hook_scripts(
    manifest: dict[str, Any], workspace_root: Path, variables: dict[str, str]
) -> list[dict[str, str]]:
    """Resolve and existence-check every declared hook script.

    Entries may use `${NAME}` templates and may be absolute (an out-of-tree
    script such as the npm-global agentmemory plugin) or workspace-relative.
    A missing script is a hard error: this is the check that turns "an upgrade
    silently removed a hook script" from a runtime mystery into a failed
    `--check`.
    """
    scripts: list[dict[str, str]] = []
    for raw_path in manifest.get("hook_scripts", []):
        if not isinstance(raw_path, str) or not raw_path.strip():
            raise HookSurfaceError("Each hook script path must be a non-empty string")
        expanded = expand_template(raw_path, variables, "Hook script path")
        candidate = Path(expanded).expanduser()
        resolved = (
            candidate.resolve()
            if candidate.is_absolute()
            else (workspace_root / candidate).resolve()
        )
        if not resolved.exists():
            raise HookSurfaceError(f"Hook script missing: {resolved}")
        scripts.append(
            {
                "path": raw_path,
                "resolved_path": str(resolved),
            }
        )
    return scripts


def resolve_target_hooks(target_cfg: dict[str, Any]) -> dict[str, Any]:
    """Return a target's hook block after applying its `event_map`, if any.

    A target may declare `event_map: {"PreToolUse": "pre_tool_call", ...}`
    to rename manifest event names into its own native vocabulary (e.g.
    Hermes's snake_case events vs. Claude/Codex's PascalCase). Events
    present in the manifest but ABSENT from a target's `event_map` are
    OMITTED for that target rather than passed through raw -- emitting an
    event name a harness doesn't understand is a silently broken hook, and
    omission is the honest behavior. When no `event_map` is declared,
    events pass through unchanged (existing behavior, preserved for every
    target that predates this capability).
    """
    target_hooks = target_cfg.get("hooks", {})
    if not isinstance(target_hooks, dict):
        raise HookSurfaceError("Target `hooks` field must be an object if present")
    for event_name, definitions in target_hooks.items():
        if not isinstance(definitions, list):
            raise HookSurfaceError(
                f"Hook event {event_name!r} must contain a list of definitions"
            )

    event_map = target_cfg.get("event_map")
    if event_map is None:
        return dict(target_hooks)
    if not isinstance(event_map, dict):
        raise HookSurfaceError("Target `event_map` field must be an object if present")

    mapped: dict[str, Any] = {}
    sources: dict[str, str] = {}
    for event_name, definitions in target_hooks.items():
        mapped_name = event_map.get(event_name)
        if mapped_name is None:
            continue
        if not definitions:
            # An event with no hooks takes no part in the collision check (LSI-A2):
            # it neither raises nor replaces hooks another event mapped here. It is
            # still emitted when nothing else claims the name, because generated
            # configs rely on empty arrays to clear an event.
            mapped.setdefault(mapped_name, definitions)
            continue
        if mapped_name in sources:
            # Assigning here would silently replace the first event's hooks
            # with the second's: materialization would succeed and one set of
            # hooks would be absent from the generated file with nothing
            # saying so. Two events landing on one native name is a manifest
            # error, so it is one.
            raise HookSurfaceError(
                f"Events {sources[mapped_name]!r} and {event_name!r} both map to "
                f"native event {mapped_name!r}; one would overwrite the other"
            )
        mapped[mapped_name] = definitions
        sources[mapped_name] = event_name
    return mapped


VALID_ENTRY_SHAPES = ("nested", "flat")


def apply_entry_shape(mapped_hooks: dict[str, Any], entry_shape: str) -> dict[str, Any]:
    """Convert manifest hook definitions into a target's on-disk entry shape.

    The manifest always authors each event's hook list in the
    Claude-Code-nested shape::

        [{"matcher": ..., "hooks": [{"type": "command", "command": ...}]}]

    Claude, Gemini, and Codex all consume that shape directly --
    `entry_shape: "nested"` (the default, so every target that predates this
    field and never sets it gets byte-identical output). Hermes's own
    `agent/shell_hooks.py::_parse_single_entry` reads a flat mapping per
    hook instead -- `{"command": <str>, "matcher"?: <regex str>, "timeout"?:
    <int seconds>}` -- and warns-and-skips (`"is missing a non-empty
    'command' field"`) on anything nested, which is exactly the bug this
    function exists to fix: the nested shape was being written into a
    target whose parser only understands the flat one, so every entry
    silently failed to parse and zero hooks ever fired.

    `entry_shape: "flat"` performs that flattening: each inner `hooks: [...]`
    command is lifted to a sibling of `matcher` on the outer definition, and
    a `matcher` of `None` or the nested convention's `"*"` (meaning "match
    everything") is omitted entirely -- Hermes already treats an absent
    `matcher` as match-everything (`ShellHookSpec.matches_tool` returns
    `True` when `self.matcher` is falsy), so `"*"` would otherwise be
    compiled as a literal (and invalid) regex.

    Driven entirely by the manifest's `entry_shape` field -- this function
    never special-cases a target name.
    """
    if entry_shape == "nested":
        return mapped_hooks
    if entry_shape != "flat":
        raise HookSurfaceError(
            f"Unsupported entry_shape {entry_shape!r} "
            f"(expected one of {VALID_ENTRY_SHAPES!r})"
        )

    flattened: dict[str, Any] = {}
    for event_name, definitions in mapped_hooks.items():
        if not isinstance(definitions, list):
            raise HookSurfaceError(
                f"Hook event {event_name!r} must contain a list of definitions"
            )
        flat_entries: list[dict[str, Any]] = []
        for definition in definitions:
            if not isinstance(definition, dict):
                raise HookSurfaceError(
                    f"Hook event {event_name!r} definitions must be objects "
                    "when entry_shape is 'flat'"
                )
            matcher = definition.get("matcher")
            inner_hooks = definition.get("hooks")
            if not isinstance(inner_hooks, list):
                raise HookSurfaceError(
                    f"Hook event {event_name!r} definition is missing a "
                    "`hooks` list required to flatten entry_shape 'flat'"
                )
            for inner in inner_hooks:
                if not isinstance(inner, dict):
                    raise HookSurfaceError(
                        f"Hook event {event_name!r} inner hook entries must "
                        "be objects when entry_shape is 'flat'"
                    )
                command = inner.get("command")
                if not isinstance(command, str) or not command.strip():
                    raise HookSurfaceError(
                        f"Hook event {event_name!r} inner hook entry is "
                        "missing a non-empty `command`"
                    )
                flat_entry: dict[str, Any] = {}
                if isinstance(matcher, str) and matcher.strip() and matcher != "*":
                    flat_entry["matcher"] = matcher
                flat_entry["command"] = command
                flat_entries.append(flat_entry)
        flattened[event_name] = flat_entries
    return flattened


def merge_hook_payload(
    existing: dict[str, Any],
    target_cfg: dict[str, Any],
    mapped_hooks: dict[str, Any],
    managed_tokens: Iterable[str] | None = None,
) -> dict[str, Any]:
    """Merge managed hook events into an existing settings payload.

    Per event, only FLOSS-owned entries are replaced (`merge_event_entries`,
    ownership per `managed_command_tokens`); foreign hooks such as Orca's stay.
    Events the manifest does not name are left untouched, and unrelated
    top-level keys are carried through.
    """
    payload = dict(existing)

    existing_hooks = payload.get("hooks", {})
    if existing_hooks is None:
        existing_hooks = {}
    if not isinstance(existing_hooks, dict):
        raise HookSurfaceError("Existing `hooks` field must be an object if present")
    merged_hooks = dict(existing_hooks)

    is_owned = ownership_predicate(mapped_hooks, managed_tokens)
    for event_name, definitions in mapped_hooks.items():
        merged_hooks[event_name] = merge_event_entries(
            existing_hooks.get(event_name, []), definitions, is_owned
        )
    payload["hooks"] = merged_hooks

    target_hooks_config = target_cfg.get("hooksConfig")
    if target_hooks_config is not None:
        if not isinstance(target_hooks_config, dict):
            raise HookSurfaceError(
                "Target `hooksConfig` field must be an object if present"
            )
        existing_hooks_config = payload.get("hooksConfig", {})
        if existing_hooks_config is None:
            existing_hooks_config = {}
        if not isinstance(existing_hooks_config, dict):
            raise HookSurfaceError(
                "Existing `hooksConfig` field must be an object if present"
            )
        merged_hooks_config = dict(existing_hooks_config)
        merged_hooks_config.update(target_hooks_config)
        payload["hooksConfig"] = merged_hooks_config

    return payload


def build_named_hook_payload(
    existing: dict[str, Any],
    target_cfg: dict[str, Any],
    mapped_hooks: dict[str, Any],
    managed_tokens: Iterable[str] | None = None,
) -> dict[str, Any]:
    """Build an Antigravity-style hooks file: a top-level map of NAMED hooks.

    Antigravity reads `{"<name>": {"enabled": bool, "<Event>": [...]}, ...}`
    with no `hooks` wrapper, and merges several named hooks from different
    owners (the user-scope `~/.gemini/config/hooks.json` carries Orca's
    `orca-status`). Its PreToolUse/PostToolUse lists are matcher-grouped like
    Claude's, but SessionStart, PreInvocation, PostInvocation and Stop are flat
    lists of hook objects. The target names those in `flat_events`; their
    definitions are flattened to the inner hook objects (matcher dropped).

    The target owns exactly one key, `hook_name`, and rebuilds that block from
    the manifest. Every other key is carried through untouched. An `enabled`
    value already on disk is kept, so an operator who switched the block off
    is not overridden. A foreign entry inside the owned block raises
    `ForeignHooksInOwnedFile` instead of being deleted (open items 40, 45).
    """
    hook_name = target_cfg.get("hook_name")
    if not isinstance(hook_name, str) or not hook_name.strip():
        raise HookSurfaceError(
            "A `payload_shape: \"named_hook\"` target must define a non-empty "
            "`hook_name`"
        )
    flat_events = target_cfg.get("flat_events", [])
    if not isinstance(flat_events, list) or not all(
        isinstance(name, str) for name in flat_events
    ):
        raise HookSurfaceError("Target `flat_events` must be a list of event names")
    if not isinstance(existing, dict):
        raise HookSurfaceError("Existing named-hook file must be a JSON object")

    current = existing.get(hook_name)
    if current is not None and not isinstance(current, dict):
        raise HookSurfaceError(f"Existing named hook {hook_name!r} must be an object")
    current = current or {}

    is_owned = ownership_predicate(mapped_hooks, managed_tokens)
    foreign = [
        f"{event_name}: {command}"
        for event_name, entries in current.items()
        for command in _entry_commands(entries)
        if not is_owned(command)
    ]
    if foreign:
        shown = "; ".join(foreign[:3])
        more = f" (+{len(foreign) - 3} more)" if len(foreign) > 3 else ""
        raise ForeignHooksInOwnedFile(
            f"named hook {hook_name!r} holds entries the manifest does not own, "
            f"which a write would delete: {shown}{more}"
        )

    enabled = current.get("enabled")
    block: dict[str, Any] = {"enabled": enabled if isinstance(enabled, bool) else True}
    for event_name, definitions in mapped_hooks.items():
        if event_name in flat_events:
            flat: list[Any] = []
            for definition in definitions:
                inner = definition.get("hooks") if isinstance(definition, dict) else None
                if isinstance(inner, list):
                    flat.extend(inner)
                else:
                    flat.append(definition)
            block[event_name] = flat
        else:
            block[event_name] = definitions

    payload = dict(existing)
    payload[hook_name] = block
    return payload


def build_target_payload(
    existing: dict[str, Any],
    target_cfg: dict[str, Any],
    variables: dict[str, str] | None = None,
    managed_tokens: Iterable[str] | None = None,
) -> dict[str, Any]:
    """Build the on-disk payload for a hook target.

    Most targets (`claude`, `gemini`) live in a settings file shared with
    unrelated agent-native keys, so their payload is produced by merging
    managed hook events into whatever already exists on disk.

    Targets marked `payload_shape: "hooks_only"` own a settings file whose
    *entire* content is the hook definitions (e.g. Codex's `.codex/hooks.json`,
    which Codex pins by content hash). For those, the payload is built fresh
    from the manifest only -- `existing` is intentionally ignored so no
    incidental keys ever get carried forward into a file Codex re-hashes.
    Ignoring `existing` would also silently delete a hook entry someone else
    put there, so a foreign entry raises `ForeignHooksInOwnedFile` instead
    (open item 35).
    """
    mapped_hooks = resolve_target_hooks(target_cfg)
    mapped_hooks = expand_hook_commands(mapped_hooks, variables or {})
    mapped_hooks = apply_entry_shape(
        mapped_hooks, target_cfg.get("entry_shape", "nested")
    )
    if target_cfg.get("payload_shape") == "named_hook":
        return build_named_hook_payload(
            existing, target_cfg, mapped_hooks, managed_tokens
        )
    if target_cfg.get("payload_shape") == "hooks_only":
        existing_hooks = existing.get("hooks") if isinstance(existing, dict) else None
        if isinstance(existing_hooks, dict):
            is_owned = ownership_predicate(mapped_hooks, managed_tokens)
            foreign = [
                f"{event_name}: {command}"
                for event_name, entries in existing_hooks.items()
                for command in _entry_commands(entries)
                if not is_owned(command)
            ]
            if foreign:
                shown = "; ".join(foreign[:3])
                more = f" (+{len(foreign) - 3} more)" if len(foreign) > 3 else ""
                raise ForeignHooksInOwnedFile(
                    "hooks_only file holds hook entries the manifest does not "
                    f"own, which a write would delete: {shown}{more}"
                )
        return {"hooks": mapped_hooks}
    return merge_hook_payload(existing, target_cfg, mapped_hooks, managed_tokens)


def resolve_target_path(workspace_root: Path, raw_path: str) -> Path:
    """Resolve a hook target's `settings_path`, expanding `~` and env vars.

    Delegates to `resolve_manifest_path` in the sibling
    `materialize_shared_agent_surface` module rather than reimplementing
    `~`/`%VAR%`/`$VAR` expansion a second time -- imported lazily via the
    same `sys.path` manipulation `hermes_gateway_alive_for` below already
    uses, for the same reason: `materialize_shared_agent_surface` imports
    *this* module at module load time (`from materialize_shared_hook_surface
    import materialize as materialize_hook_surface`), so a module-level
    `from materialize_shared_agent_surface import ...` here would be
    circular. A lazy, function-scoped import breaks that cycle while still
    giving every hook target (not just Hermes) exactly one place that knows
    how to expand a manifest path -- without this, a target whose
    `settings_path` is `%LOCALAPPDATA%/hermes/config.yaml` would resolve to
    a bogus path nested inside the workspace tree (`<workspace_root>/
    %LOCALAPPDATA%/hermes/config.yaml`), since `Path.__truediv__` does not
    expand environment variables.

    Raises `materialize_shared_agent_surface.SharedSurfaceError` (not
    `HookSurfaceError`) on an unresolved `%VAR%`/`$VAR` -- that exception
    type is already what `resolve_manifest_path` raises, and re-wrapping it
    here would just lose the underlying message for no benefit; callers in
    this module already let unexpected exceptions propagate as fatal errors
    (see `materialize()`, which raises loudly rather than swallowing).
    """
    scripts_dir = Path(__file__).resolve().parent
    if str(scripts_dir) not in sys.path:
        sys.path.insert(0, str(scripts_dir))
    # Deliberate lazy import -- flagged as a cyclic import by static analysis and
    # correct as written. materialize_shared_agent_surface imports THIS module at
    # load time, so a module-level import here is a genuine cycle; deferring it
    # into the function breaks that while keeping one shared path resolver. Do
    # not "fix" this by hoisting it.
    from materialize_shared_agent_surface import resolve_manifest_path

    return resolve_manifest_path(workspace_root, raw_path)


def hermes_gateway_alive_for(target_path: Path) -> int | None:
    """Return the PID of a live Hermes gateway guarding `target_path`, else None.

    Delegates to `hermes_gateway_alive` in the sibling
    `materialize_shared_agent_surface` module rather than reimplementing the
    liveness check -- a running Hermes gateway rewrites its own config.yaml
    on shutdown, which would clobber a write made underneath it, and both
    the MCP surface and this hook surface write into the same file for the
    `hermes_user` target (the real AppData Hermes home). Imported lazily,
    and only via `sys.path` manipulation (both scripts live in the same
    `scripts/` directory but this module is not part of a package), so a
    plain claude/gemini/codex JSON-only run never pays for importing the
    much larger agent-surface module.
    """
    scripts_dir = Path(__file__).resolve().parent
    if str(scripts_dir) not in sys.path:
        sys.path.insert(0, str(scripts_dir))
    # Same deliberate cycle-break as resolve_target_path above; additionally
    # keeps a JSON-only run from importing the much larger agent-surface module.
    from materialize_shared_agent_surface import (
        SharedSurfaceError,
        hermes_gateway_alive,
    )

    try:
        return hermes_gateway_alive(target_path.parent)
    except SharedSurfaceError as exc:
        raise GatewayStateUnknown(str(exc)) from exc


def merge_hook_payload_into_yaml_doc(
    doc: Any,
    target_cfg: dict[str, Any],
    mapped_hooks: dict[str, Any],
    managed_tokens: Iterable[str] | None = None,
) -> None:
    """Mutate a parsed YAML document in place, merging managed hook events.

    Same merge semantics as `merge_hook_payload` (within a managed event only
    FLOSS-owned entries are replaced and foreign entries are kept; unrelated
    keys are left untouched), but
    mutates the already-parsed ruamel node in place instead of returning a
    fresh dict. Mirrors `apply_hermes_mcp` in
    `materialize_shared_agent_surface.py`: YAML mappings have no
    positional/header hazard, so there is no need to rebuild the node, and
    mutating in place is what lets ruamel preserve comments, key order, and
    unrelated top-level content.

    An event (or `hooksConfig` key) whose incoming value already compares
    equal to what is on disk is left untouched rather than unconditionally
    reassigned. `CommentedSeq`/`CommentedMap` subclass `list`/`dict`, so `==`
    against a plain manifest-derived list/dict already compares structurally
    -- but a wholesale `existing_hooks[event_name] = definitions`
    reassignment, even to an equal value, can still drop ruamel's trailing
    blank-line/comment bookkeeping attached to the replaced node (observed
    empirically against the real AppData Hermes config: a genuine no-op
    dropped the blank line between the `hooks:` block and the next
    top-level key). Skipping the reassignment when nothing actually changed
    is what keeps a true no-op byte-identical, the same fidelity goal
    `apply_hermes_mcp` documents for its own field-clearing discipline.
    """
    existing_hooks = doc.get("hooks")
    if existing_hooks is None:
        doc["hooks"] = {}
        existing_hooks = doc["hooks"]
    if not hasattr(existing_hooks, "items"):
        raise HookSurfaceError("Existing `hooks` field must be a mapping if present")
    is_owned = ownership_predicate(mapped_hooks, managed_tokens)
    for event_name, definitions in mapped_hooks.items():
        current = existing_hooks.get(event_name) if event_name in existing_hooks else None
        merged = merge_event_entries(
            list(current) if isinstance(current, list) else current or [],
            definitions,
            is_owned,
        )
        if event_name in existing_hooks and existing_hooks[event_name] == merged:
            continue
        existing_hooks[event_name] = merged

    target_hooks_config = target_cfg.get("hooksConfig")
    if target_hooks_config is not None:
        if not isinstance(target_hooks_config, dict):
            raise HookSurfaceError(
                "Target `hooksConfig` field must be an object if present"
            )
        existing_hooks_config = doc.get("hooksConfig")
        if existing_hooks_config is None:
            doc["hooksConfig"] = {}
            existing_hooks_config = doc["hooksConfig"]
        if not hasattr(existing_hooks_config, "items"):
            raise HookSurfaceError(
                "Existing `hooksConfig` field must be a mapping if present"
            )
        for key, value in target_hooks_config.items():
            if key in existing_hooks_config and existing_hooks_config[key] == value:
                continue
            existing_hooks_config[key] = value


def apply_yaml_target(
    target_path: Path,
    target_cfg: dict[str, Any],
    *,
    check: bool,
    dry_run: bool,
    variables: dict[str, str] | None = None,
    managed_tokens: Iterable[str] | None = None,
) -> tuple[str, bool]:
    """Materialize a `format: "yaml"` hook target.

    A missing file is SKIPPED rather than fabricated -- mirroring how the
    MCP Hermes target guards with `.exists()` in
    `materialize_shared_agent_surface.py`. Round-tripping requires an
    existing document to preserve comments/structure against; nothing here
    owns creating a fresh YAML config from scratch.

    Before reading, this also refuses to write if a live Hermes gateway is
    guarding `target_path`'s directory (a `gateway.pid` naming a running
    process) -- a running gateway rewrites its own config.yaml on shutdown
    and would clobber anything written underneath it. This check runs
    unconditionally, even under `--check`/`--dry-run`, the same way and for
    the same reason `materialize_shared_agent_surface.py`'s Hermes MCP block
    does: `--check` exists so an operator learns about a blocker *before*
    attempting a real write. For a target whose directory has no
    `gateway.pid` at all (claude/gemini/codex today), this is a fast no-op.

    Uses the exact ruamel configuration established for Hermes's
    `config.yaml` (`apply_hermes_mcp`'s caller): `preserve_quotes = True`,
    `indent(mapping=2, sequence=4, offset=2)`, `width = 4096`. A bare
    `ruamel.yaml.YAML()` reflows an entire hand-maintained document on a
    no-op change (measured on the real Hermes config: a 398-line diff for
    zero semantic change); this configuration is required to keep a true
    no-op round-trip byte-identical.
    """
    if not target_path.exists():
        return (f"SKIP  {target_path} (no config at {target_path})", False)

    # A PARTIAL FUNCTION'S CONTRACT HAS TO REACH EVERY CALLER.
    #
    # hermes_gateway_alive began raising for an unreadable gateway.pid instead
    # of reporting it as "no gateway", and the MCP materializer was adapted --
    # but this module reaches the same helper through hermes_gateway_alive_for,
    # and this call site was not. The parent materializer runs this one AFTER
    # the MCP block, so handling the first caller did not protect the run:
    # --check still aborted here, discarding every result and skipping every
    # later target. Found by an external audit, not by the review that shipped
    # the first half.
    try:
        live_pid = hermes_gateway_alive_for(target_path)
    except GatewayStateUnknown as exc:
        return (f"REFUSED {target_path} ({exc})", True)
    if live_pid is not None:
        return (
            f"REFUSED {target_path} (gateway PID {live_pid} is live; "
            "stop it and re-run, or the config is clobbered on shutdown)",
            True,
        )

    ruamel_yaml = require_module("ruamel.yaml", str(target_path))
    yaml_rt = ruamel_yaml.YAML()
    yaml_rt.preserve_quotes = True
    yaml_rt.indent(mapping=2, sequence=4, offset=2)
    yaml_rt.width = 4096

    try:
        with target_path.open("r", encoding="utf-8") as handle:
            doc = yaml_rt.load(handle)
    except HookSurfaceError:
        raise
    except Exception as exc:  # noqa: BLE001 - surfaced as one actionable error
        raise HookSurfaceError(
            f"Could not read/parse YAML hook target at {target_path}: {exc}"
        ) from exc
    if doc is None:
        raise HookSurfaceError(f"YAML hook target at {target_path} is empty")
    if not hasattr(doc, "items"):
        raise HookSurfaceError(
            f"YAML hook target at {target_path} must parse to a mapping"
        )

    mapped_hooks = resolve_target_hooks(target_cfg)
    mapped_hooks = expand_hook_commands(mapped_hooks, variables or {})
    mapped_hooks = apply_entry_shape(
        mapped_hooks, target_cfg.get("entry_shape", "nested")
    )
    merge_hook_payload_into_yaml_doc(doc, target_cfg, mapped_hooks, managed_tokens)

    buffer = io.StringIO()
    yaml_rt.dump(doc, buffer)
    return check_or_write_text(
        target_path, buffer.getvalue(), check=check, dry_run=dry_run
    )


def apply_toml_target(
    target_path: Path,
    target_cfg: dict[str, Any],
    *,
    check: bool,
    dry_run: bool,
    variables: dict[str, str] | None = None,
    managed_tokens: Iterable[str] | None = None,
) -> tuple[str, bool]:
    """Materialize a `format: "toml"` hook target (Grok `~/.grok/config.toml`).

    Merges managed hook events into an existing TOML config under the top-level
    `hooks` key, preserving unrelated tables (`mcp_servers`, `skills`, `models`,
    ...). A missing file is SKIPPED rather than fabricated -- same stance as
    the YAML Hermes path: we do not invent a full Grok home config.

    Nested entry shape matches Grok's documented `[[hooks.<Event>]]` /
    `[[hooks.<Event>.hooks]]` tables (Claude-compat nested schema).
    """
    if not target_path.exists():
        return (f"SKIP  {target_path} (no config at {target_path})", False)

    scripts_dir = Path(__file__).resolve().parent
    if str(scripts_dir) not in sys.path:
        sys.path.insert(0, str(scripts_dir))
    from materialize_shared_agent_surface import require_module

    tomlkit = require_module("tomlkit", str(target_path))
    try:
        existing_text = target_path.read_text(encoding="utf-8")
        doc = tomlkit.parse(existing_text)
    except Exception as exc:  # noqa: BLE001 - surfaced as one actionable error
        raise HookSurfaceError(
            f"Could not read/parse TOML hook target at {target_path}: {exc}"
        ) from exc

    mapped_hooks = resolve_target_hooks(target_cfg)
    mapped_hooks = expand_hook_commands(mapped_hooks, variables or {})
    mapped_hooks = apply_entry_shape(
        mapped_hooks, target_cfg.get("entry_shape", "nested")
    )

    # Within each managed event, replace only FLOSS-owned entries and keep
    # foreign ones (open item 35); leave other events and top-level tables
    # untouched. Grok combines hook layers additively across files.
    hooks_table = doc.get("hooks")
    if hooks_table is None:
        hooks_table = tomlkit.table(is_super_table=True)
        doc["hooks"] = hooks_table
    elif not hasattr(hooks_table, "items"):
        raise HookSurfaceError(
            f"TOML hook target at {target_path} has non-table `hooks` value"
        )

    is_owned = ownership_predicate(mapped_hooks, managed_tokens)
    for event_name, entries in mapped_hooks.items():
        if not isinstance(entries, list):
            raise HookSurfaceError(
                f"Hook event {event_name!r} must be a list after entry_shape"
            )
        current = hooks_table.get(event_name)
        if current is not None and hasattr(current, "unwrap"):
            current = current.unwrap()
        entries = merge_event_entries(current or [], entries, is_owned)
        if current is not None and current == entries:
            continue
        arr = tomlkit.aot()
        for entry in entries:
            if not isinstance(entry, dict):
                raise HookSurfaceError(
                    f"Hook event {event_name!r} entries must be objects"
                )
            item = tomlkit.table()
            for key, value in entry.items():
                if key != "hooks" and value is not None:
                    item[key] = value
            inner = entry.get("hooks")
            if isinstance(inner, list):
                inner_aot = tomlkit.aot()
                for hook in inner:
                    if not isinstance(hook, dict):
                        raise HookSurfaceError(
                            f"Inner hooks for {event_name!r} must be objects"
                        )
                    ht = tomlkit.table()
                    for key, value in hook.items():
                        ht[key] = value
                    inner_aot.append(ht)
                item["hooks"] = inner_aot
            arr.append(item)
        hooks_table[event_name] = arr

    return check_or_write_text(
        target_path, tomlkit.dumps(doc), check=check, dry_run=dry_run
    )



def assert_repo_scope_stays_inside(
    target_name: str,
    target_cfg: dict[str, Any],
    target_path: Path,
    workspace_root: Path,
) -> None:
    """A `scope: "repo"` target must resolve inside the workspace.

    `hook_target_in_scope` checks the DECLARED scope. On its own that is not a
    protection: a target could declare `scope: "repo"` while its
    `settings_path` expands, via `%VAR%` or `~`, to somewhere else entirely --
    and then write there on an ordinary run with no `--include-user-scope`.
    This repository's own test suite contained exactly that shape
    (`env_target`, repo scope, `%HOOK_SURFACE_TEST_HOME%/settings.json`), which
    is what proved the gap.

    So the declared scope and the resolved path have to agree. Escaping the
    workspace is a user-scope act, and user scope needs the opt-in.
    """
    if str(target_cfg.get("scope", "")).strip().lower() != "repo":
        return
    try:
        resolved_root = workspace_root.resolve()
        resolved_target = target_path.resolve()
    except (OSError, ValueError, RuntimeError) as exc:
        # A check that cannot resolve a path REFUSES (LSI-A1 c). This returned,
        # which let the write go ahead to a path whose location was unknown,
        # while the skill and agent materializers refused the same case.
        raise HookSurfaceError(
            f"Target {target_name!r} declares scope 'repo' but its settings_path "
            f"{target_path} could not be resolved ({type(exc).__name__}: {exc}); "
            "refusing to write to a path whose location is unknown."
        ) from exc
    if resolved_root == resolved_target or resolved_root in resolved_target.parents:
        return
    raise HookSurfaceError(
        f"Target {target_name!r} declares scope 'repo' but its settings_path "
        f"resolves to {resolved_target}, outside the workspace "
        f"{resolved_root}. Writing outside the repository is user scope: "
        'declare `"scope": "user"` and pass --include-user-scope.'
    )


def hook_target_in_scope(
    target_name: str, target_cfg: dict[str, Any], include_user_scope: bool
) -> bool:
    """Gate hook targets that write outside the repository.

    This module previously had no scope gate at all, while the sibling
    agent-surface materializer -- called from the same runner, in the same pass
    -- gated `~/.codex/config.toml` and the Hermes AppData config carefully and
    documented why. The asymmetry meant a plain `refresh_agent_surfaces.py`
    with no `--include-user-scope` still rewrote `~/.claude/settings.json` and
    the Hermes config, i.e. machine-wide state, from a repo-scope run. Observed
    doing exactly that on 2026-08-21.

    Skipping out-of-scope targets *before* their `settings_path` is resolved
    also fixes a portability failure: `hermes_user` points at
    `%LOCALAPPDATA%/hermes/config.yaml`, and POSIX `os.path.expandvars` does
    not expand `%VAR%`, so `resolve_target_path` raised on Linux and macOS
    before the target could be skipped for any other reason. A repo-scope run
    now never touches it.

    `scope` is required rather than defaulted, for the reason the sibling
    module gives: defaulting an absent scope to the permissive value would mean
    a future target that forgets the field writes outside the repo with this
    gate never consulted.
    """
    if "scope" not in target_cfg:
        raise HookSurfaceError(
            f"Target {target_name!r} is missing required `scope` field "
            "(must be 'repo' or 'user'); this gate does not default absence"
        )
    scope = str(target_cfg["scope"]).strip().lower()
    if scope not in {"repo", "user"}:
        raise HookSurfaceError(
            f"Target {target_name!r} `scope` must be 'repo' or 'user', got {scope!r}"
        )
    return scope == "repo" or include_user_scope


def build_registry(
    manifest: dict[str, Any], workspace_root: Path, variables: dict[str, str]
) -> dict[str, Any]:
    """Describe every target, in scope or not.

    Deliberately independent of `include_user_scope`: the registry is the
    manifest's description, and `--check` compares against it. If its content
    changed with the opt-in flag, a repo-scope `--check` would report drift
    purely because the last write happened to use `--include-user-scope`.
    The gate belongs on the writes, not on the description.
    """
    # Same deliberate lazy import as `resolve_target_path` below: the sibling
    # module imports THIS one at load time, so a module-level import is a real
    # cycle. We need the exception type it raises in order to catch it.
    scripts_dir = Path(__file__).resolve().parent
    if str(scripts_dir) not in sys.path:
        sys.path.insert(0, str(scripts_dir))
    from materialize_shared_agent_surface import SharedSurfaceError

    registry_targets: dict[str, Any] = {}
    for target_name, target_cfg in manifest["targets"].items():
        if not isinstance(target_cfg, dict):
            raise HookSurfaceError(f"Target {target_name!r} must be a JSON object")
        resolved_cfg = dict(target_cfg)
        settings_path = target_cfg.get("settings_path")
        if isinstance(settings_path, str) and settings_path.strip():
            try:
                resolved_cfg["resolved_settings_path"] = str(
                    resolve_target_path(workspace_root, settings_path)
                )
            except SharedSurfaceError as exc:
                # A platform-specific target that cannot be expressed on this
                # OS -- `hermes_user` is `%LOCALAPPDATA%/...`, and POSIX
                # expandvars leaves `%VAR%` literal. Recording it as
                # unresolved keeps the registry honest and lets a Linux or
                # macOS run of the repo-scope surface succeed, which it could
                # not do while this raised.
                resolved_cfg["resolved_settings_path"] = None
                resolved_cfg["unresolved_reason"] = str(exc)
        hooks = resolved_cfg.get("hooks")
        if isinstance(hooks, dict):
            resolved_cfg["hooks"] = expand_hook_commands(hooks, variables)
        registry_targets[target_name] = resolved_cfg

    return {
        "manifest_version": manifest.get("manifest_version", "?"),
        "workspace_id": manifest.get("workspace_id", "workspace"),
        "workspace_name": manifest.get("workspace_name", "workspace"),
        "rules": manifest.get("rules", []),
        "variables": variables,
        "hook_scripts": validate_hook_scripts(manifest, workspace_root, variables),
        "targets": registry_targets,
    }


def build_index(registry: dict[str, Any]) -> str:
    lines = [
        "# Shared Hook Index",
        "",
        f"Workspace: `{registry['workspace_name']}`",
        f"Workspace ID: `{registry['workspace_id']}`",
        f"Manifest version: `{registry['manifest_version']}`",
        "",
        "## Operating Rules",
        "",
    ]
    for rule in registry.get("rules", []):
        lines.append(f"- {rule}")

    variables = registry.get("variables", {})
    if isinstance(variables, dict) and variables:
        lines.extend(
            [
                "",
                "## Resolved Variables",
                "",
                "Referenced from hook commands as `${NAME}`. Each may be "
                "overridden by its declared environment variable.",
                "",
            ]
        )
        for name in sorted(variables):
            lines.append(f"- `${{{name}}}` -> `{variables[name]}`")

    lines.extend(
        [
            "",
            "## Hook Scripts",
            "",
        ]
    )
    for script in registry.get("hook_scripts", []):
        lines.append(f"- `{script['path']}` -> `{script['resolved_path']}`")

    lines.extend(
        [
            "",
            "## Targets",
            "",
        ]
    )
    for target_name, target_cfg in registry.get("targets", {}).items():
        enabled = bool(target_cfg.get("enabled"))
        lines.append(f"### `{target_name}`")
        lines.append(f"- Enabled: `{str(enabled).lower()}`")
        if target_cfg.get("resolved_settings_path"):
            lines.append(f"- Settings: `{target_cfg['resolved_settings_path']}`")
        if target_cfg.get("plugin_path"):
            lines.append(f"- Plugin: `{target_cfg['plugin_path']}`")
        if target_cfg.get("surface"):
            lines.append(f"- Surface: `{target_cfg['surface']}`")
        if target_cfg.get("reason"):
            lines.append(f"- Reason: {target_cfg['reason']}")
        hooks = target_cfg.get("hooks", {})
        if isinstance(hooks, dict) and hooks:
            events = ", ".join(sorted(hooks.keys()))
            lines.append(f"- Managed events: `{events}`")
        hooks_config = target_cfg.get("hooksConfig")
        if isinstance(hooks_config, dict) and hooks_config:
            lines.append(
                f"- Hooks config keys: `{', '.join(sorted(hooks_config.keys()))}`"
            )
        lines.append("")

    lines.extend(
        [
            "## Generated By",
            "",
            "- `FLOSS/scripts/materialize_shared_hook_surface.py`",
            "",
        ]
    )
    return "\n".join(lines)


def materialize(
    workspace_root: Path,
    manifest_path: Path,
    output_dir: Path,
    *,
    check: bool,
    dry_run: bool,
    include_user_scope: bool = False,
) -> tuple[list[str], bool]:
    manifest = load_manifest(manifest_path)
    variables = resolve_variables(manifest, workspace_root)
    registry = build_registry(manifest, workspace_root, variables)
    index = build_index(registry)
    managed_tokens = managed_command_tokens(manifest, workspace_root, variables)

    # EVERY TARGET IS CHECKED BEFORE ANYTHING IS WRITTEN (LSI-A1 a). The registry,
    # the index and earlier targets were written first, so a refusal on a later
    # target left a half-written surface behind. A `hooks_only` file, or a
    # `named_hook` block, holding a foreign hook entry is refused here too, so
    # nothing at all is written.
    refusals: list[str] = []
    for target_name, target_cfg in manifest["targets"].items():
        if not isinstance(target_cfg, dict) or not target_cfg.get("enabled"):
            continue
        if not hook_target_in_scope(target_name, target_cfg, include_user_scope):
            continue
        raw_settings_path = target_cfg.get("settings_path")
        if not isinstance(raw_settings_path, str) or not raw_settings_path.strip():
            continue  # the write loop below refuses it with its own message
        precheck_path = resolve_target_path(workspace_root, raw_settings_path)
        assert_repo_scope_stays_inside(
            target_name,
            target_cfg,
            precheck_path,
            workspace_root,
        )
        if (
            target_cfg.get("format", "json") == "json"
            and target_cfg.get("payload_shape") in ("hooks_only", "named_hook")
            and precheck_path.exists()
        ):
            existing = (
                load_jsonc(precheck_path)
                if precheck_path.suffix == ".jsonc"
                else load_json(precheck_path)
            )
            try:
                build_target_payload(existing, target_cfg, variables, managed_tokens)
            except ForeignHooksInOwnedFile as exc:
                refusals.append(f"REFUSED {precheck_path} ({exc})")
    if refusals:
        return refusals, True

    results: list[str] = []
    drift_found = False

    registry_path = output_dir / "hook-registry.json"
    message, changed = check_or_write_json(
        registry_path, registry, check=check, dry_run=dry_run
    )
    results.append(message)
    drift_found = drift_found or changed

    index_path = output_dir / "HOOK_INDEX.md"
    message, changed = check_or_write_text(
        index_path, index, check=check, dry_run=dry_run
    )
    results.append(message)
    drift_found = drift_found or changed

    for target_name, target_cfg in manifest["targets"].items():
        if not isinstance(target_cfg, dict):
            raise HookSurfaceError(f"Target {target_name!r} must be a JSON object")
        if not target_cfg.get("enabled"):
            continue
        if not hook_target_in_scope(target_name, target_cfg, include_user_scope):
            results.append(
                f"SKIP  user-scope target {target_name!r} "
                "(pass --include-user-scope to write it)"
            )
            continue
        if target_cfg.get("surface") == "plugin":
            plugin_path = target_cfg.get("plugin_path")
            if not isinstance(plugin_path, str) or not plugin_path.strip():
                raise HookSurfaceError(
                    f"Plugin-surface target {target_name!r} must define "
                    "`plugin_path`"
                )
            resolved_plugin = (
                Path(plugin_path).expanduser()
                if Path(plugin_path).is_absolute()
                else workspace_root / plugin_path
            ).resolve()
            if not resolved_plugin.exists():
                raise HookSurfaceError(
                    f"Plugin-surface target {target_name!r} points at a "
                    f"missing plugin: {resolved_plugin}"
                )
            results.append(
                f"SKIP  plugin-surface target {target_name!r} "
                f"(hooks delivered by {plugin_path})"
            )
            continue
        settings_path = target_cfg.get("settings_path")
        if not isinstance(settings_path, str) or not settings_path.strip():
            raise HookSurfaceError(
                f"Enabled target {target_name!r} must define `settings_path`"
            )
        target_path = resolve_target_path(workspace_root, settings_path)
        assert_repo_scope_stays_inside(
            target_name, target_cfg, target_path, workspace_root
        )

        target_format = target_cfg.get("format", "json")
        if target_format not in ("json", "yaml", "toml"):
            raise HookSurfaceError(
                f"Target {target_name!r} has unsupported `format` "
                f"{target_format!r} (expected 'json', 'yaml', or 'toml')"
            )

        if target_format == "yaml":
            message, changed = apply_yaml_target(
                target_path,
                target_cfg,
                check=check,
                dry_run=dry_run,
                variables=variables,
                managed_tokens=managed_tokens,
            )
            results.append(message)
            drift_found = drift_found or changed
            continue

        if target_format == "toml":
            message, changed = apply_toml_target(
                target_path,
                target_cfg,
                check=check,
                dry_run=dry_run,
                variables=variables,
                managed_tokens=managed_tokens,
            )
            results.append(message)
            drift_found = drift_found or changed
            continue

        existing = (
            load_jsonc(target_path)
            if target_path.exists() and target_path.suffix == ".jsonc"
            else (load_json(target_path) if target_path.exists() else {})
        )
        payload = build_target_payload(existing, target_cfg, variables, managed_tokens)
        message, changed = check_or_write_json(
            target_path, payload, check=check, dry_run=dry_run
        )
        results.append(message)
        drift_found = drift_found or changed

    return results, drift_found


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Materialize the FLOSSI0ULLK shared hook surface"
    )
    parser.add_argument("--workspace-root", type=Path, default=WORKSPACE_ROOT)
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST_PATH)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--check", action="store_true")
    parser.add_argument(
        "--include-user-scope",
        action="store_true",
        help="Also write targets outside the repository (~/.claude, ~/.grok, Hermes AppData)",
    )
    add_cli_flags(parser)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    apply_cli_flags(args)
    results, drift_found = materialize(
        workspace_root=args.workspace_root.resolve(),
        manifest_path=args.manifest.resolve(),
        output_dir=args.output_dir.resolve(),
        check=args.check,
        dry_run=args.dry_run,
        include_user_scope=args.include_user_scope,
    )
    for line in results:
        print(line)
    # A REFUSED write (currently only a live-gateway-blocked Hermes target)
    # is a failure to converge, not routine drift -- it must exit non-zero
    # regardless of --check/--dry-run, mirroring
    # `materialize_shared_agent_surface.py`'s main(), whose orchestrator
    # (`refresh_agent_surfaces.py`) keys its ok/fail summary off the process
    # exit code alone.
    refused = [line for line in results if line.startswith("REFUSED")]
    if refused:
        return 1
    if guard_failed(results):
        return 1
    if args.check and drift_found:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
