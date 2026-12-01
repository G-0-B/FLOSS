"""Materialize the shared FLOSSI0ULLK agent surface into native agent configs.

Canonical source of truth:
  - `FLOSS/shared-agent-surface.json` for workspace identity, targets, and context
  - workspace-root `.mcp.json` for the shared MCP registry

Current projections (each only when the manifest declares the target):
  - root `opencode.jsonc` (OpenCode V2, `opencode_desktop` target)
  - Codex and Grok `config.toml` (repo and user scope), Hermes `config.yaml`,
    Antigravity `mcp_config.json`
  - mirror `.mcp.json` copies declared by the manifest
  - `.agent-surface/context/*` when `shared-context-surface.json` is present
  - `.agent-surface/hooks/*` and configured native hook projections such as:
    - `.claude/settings.json`
    - `.codex/hooks.json`, `.grok/hooks/flossi0ullk.json`
    when `shared-hook-surface.json` is present
  - `.agent-surface/skills/*` and configured native skill projections such as:
    - `%USERPROFILE%/.codex/skills/flossi0ullk-*`
    - `.claude/skills/flossi0ullk-*`
    when `shared-skill-surface.json` is present

Design rules:
  - one-way projection only
  - preserve unrelated agent-native settings
  - plain JSON output even when a target supports JSONC

Exit codes (`main()`, non-`--doctor` path):
  - A `REFUSED` result (currently only a Hermes target blocked by a live
    gateway) always exits 1 -- on a plain run, under `--dry-run`, and under
    `--check` alike. A refused write is a failure to converge, not routine
    drift, and orchestrators such as `refresh_agent_surfaces.py` treat any
    non-zero exit as a hard failure rather than parsing per-line output, so
    this must not depend on which flags were passed. This check runs first,
    before the `--check`/drift check below.
  - Otherwise, `--check` exits 1 if any target drifted from canonical
    source; a plain run or `--dry-run` (with no refusals) exits 0.
"""

from __future__ import annotations

import argparse
import io
import json
import os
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
import re
import subprocess
import textwrap
from typing import Any
from urllib import error, request

from materialize_shared_context_surface import (
    materialize as materialize_context_surface,
)
from materialize_shared_hook_surface import materialize as materialize_hook_surface
from materialize_shared_skill_surface import materialize as materialize_skill_surface
from materialize_shared_agent_memory import materialize as materialize_memory_surface
from materialize_shared_agent_memory import write_summary
from materialize_shared_ai_roster import materialize as materialize_ai_roster_surface

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_WORKSPACE_ROOT = REPO_ROOT.parent
DEFAULT_MANIFEST_PATH = REPO_ROOT / "shared-agent-surface.json"
DEFAULT_CONTEXT_MANIFEST_PATH = REPO_ROOT / "shared-context-surface.json"
DEFAULT_HOOK_MANIFEST_PATH = REPO_ROOT / "shared-hook-surface.json"
DEFAULT_SKILL_MANIFEST_PATH = REPO_ROOT / "shared-skill-surface.json"
DEFAULT_MEMORY_MANIFEST_PATH = REPO_ROOT / "shared-agent-memory-surface.json"
DEFAULT_AI_ROSTER_MANIFEST_PATH = REPO_ROOT / "shared-ai-roster-surface.json"

# Sections of one materialize() run, in run order. Each has a CLI flag of the
# same name (`--mcp`, `--context`, ...); passing none runs every section.
#   mcp     -- `mcp_mirrors` and every native target in shared-agent-surface.json
#              (Antigravity, Gemini, OpenCode incl. its agent instruction, Vibe
#              incl. prompt/agents/launcher, Codex, Grok, Hermes)
#   context -- `context_pack_path` plus shared-context-surface.json
#   roster  -- shared-ai-roster-surface.json
#   memory  -- shared-agent-memory-surface.json
#   hooks   -- shared-hook-surface.json
#   skills  -- shared-skill-surface.json
# The read-only Hermes guard check runs in every run, whatever is selected: it
# writes nothing, and it watches `hooks_auto_accept`, which is not an MCP fact.
SECTIONS = ("mcp", "context", "roster", "memory", "hooks", "skills")


def resolve_sections(sections: Any) -> frozenset[str]:
    """None or empty means every section; an unknown name is refused."""
    if not sections:
        return frozenset(SECTIONS)
    chosen = frozenset(str(name) for name in sections)
    unknown = sorted(chosen - frozenset(SECTIONS))
    if unknown:
        raise SharedSurfaceError(
            f"Unknown materializer section(s) {unknown}; known: {list(SECTIONS)}"
        )
    return chosen


class SharedSurfaceError(Exception):
    """Raised for manifest, source, or target projection problems."""


def require_module(module_name: str, target: str) -> Any:
    """Import a round-trip serializer, failing loudly for one target only.

    Never fall back to a non-round-trip writer -- that would silently strip
    comments and reorder keys in large hand-maintained configs.
    """
    import importlib

    try:
        return importlib.import_module(module_name)
    except ImportError as exc:  # pragma: no cover - environment dependent
        raise SharedSurfaceError(
            f"Target {target!r} requires the {module_name!r} package "
            f"(pip install {module_name.split('.')[0]})"
        ) from exc


def load_json(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise SharedSurfaceError(f"Missing file: {path}") from exc
    # ValueError, not only JSONDecodeError: invalid UTF-8 and an integer past
    # the digit limit raise other ValueErrors, and deep nesting raises
    # RecursionError. The same gap as hermes_gateway_alive's, at every loader.
    except (ValueError, RecursionError) as exc:
        raise SharedSurfaceError(f"Invalid JSON in {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise SharedSurfaceError(f"Expected JSON object in {path}")
    return data


def strip_jsonc_comments(text: str) -> str:
    """Remove // and /* */ comments while preserving string literals."""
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
        raise SharedSurfaceError(f"Missing file: {path}") from exc
    except UnicodeDecodeError as exc:
        raise SharedSurfaceError(f"Invalid JSONC in {path}: {exc}") from exc
    try:
        data = json.loads(strip_jsonc_comments(text))
    except (ValueError, RecursionError) as exc:
        raise SharedSurfaceError(f"Invalid JSONC in {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise SharedSurfaceError(f"Expected JSON object in {path}")
    return data


def write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )


def write_text(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def normalized_json(payload: dict[str, Any]) -> str:
    return json.dumps(
        payload, sort_keys=True, ensure_ascii=False, separators=(",", ":")
    )


def deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    merged = dict(base)
    for key, value in override.items():
        if isinstance(merged.get(key), dict) and isinstance(value, dict):
            merged[key] = deep_merge(merged[key], value)
        else:
            merged[key] = value
    return merged


def substitute_templates(value: Any, replacements: dict[str, str]) -> Any:
    if isinstance(value, str):
        updated = value
        for key, replacement in replacements.items():
            updated = updated.replace(f"${{{key}}}", replacement)
        return updated
    if isinstance(value, list):
        return [substitute_templates(item, replacements) for item in value]
    if isinstance(value, dict):
        return {
            key: substitute_templates(item, replacements) for key, item in value.items()
        }
    return value


def toml_scalar(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return str(value)
    if isinstance(value, str):
        return json.dumps(value, ensure_ascii=False)
    raise SharedSurfaceError(f"Unsupported TOML scalar value: {value!r}")


def toml_list(values: list[Any]) -> str:
    return "[" + ", ".join(toml_scalar(value) for value in values) + "]"


def toml_inline_table(mapping: dict[str, Any]) -> str:
    rendered = ", ".join(
        f"{key} = {toml_scalar(value)}" for key, value in mapping.items()
    )
    return "{ " + rendered + " }"


# Every literal key `materialize()` dispatches on under manifest["targets"].
# Kept in sync manually with the dispatch code below -- an unrecognized
# target key (a typo, or a not-yet-wired 7th harness) must raise loudly here
# rather than silently materializing nothing for it and reporting clean.
KNOWN_TARGET_KEYS = frozenset(
    {
        "antigravity",
        "gemini",
        "opencode",
        "opencode_desktop",
        "vibe",
        "codex",
        "codex_user",
        "hermes_workspace",
        "hermes_user",
        "grok",
        "grok_user",
    }
)


def resolve_manifest(workspace_root: Path, manifest_path: Path) -> dict[str, Any]:
    manifest = load_json(manifest_path)
    if not isinstance(manifest.get("targets"), dict):
        raise SharedSurfaceError(
            f"{manifest_path} must contain an object-valued `targets` field"
        )
    unknown_target_keys = set(manifest["targets"]) - KNOWN_TARGET_KEYS
    if unknown_target_keys:
        raise SharedSurfaceError(
            f"{manifest_path} `targets` has unrecognized key(s) "
            f"{sorted(unknown_target_keys)!r}; known targets are "
            f"{sorted(KNOWN_TARGET_KEYS)!r}"
        )
    if (
        not isinstance(manifest.get("mcp_source"), str)
        or not manifest["mcp_source"].strip()
    ):
        raise SharedSurfaceError(
            f"{manifest_path} must contain a non-empty `mcp_source`"
        )
    if "context_pointers" in manifest and not isinstance(
        manifest["context_pointers"], list
    ):
        raise SharedSurfaceError(
            f"{manifest_path} field `context_pointers` must be a list"
        )

    source_path = workspace_root / manifest["mcp_source"]
    source_data = load_json(source_path)
    mcp_servers = source_data.get("mcpServers")
    if not isinstance(mcp_servers, dict):
        raise SharedSurfaceError(
            f"{source_path} must contain an object-valued `mcpServers` field"
        )

    manifest["_resolved_mcp_source_path"] = str(source_path)
    manifest["_resolved_mcp"] = source_data
    return manifest


def build_context_pack(manifest: dict[str, Any]) -> str:
    workspace_name = manifest.get(
        "workspace_name", manifest.get("workspace_id", "workspace")
    )
    workspace_id = manifest.get("workspace_id", workspace_name)
    manifest_version = manifest.get("manifest_version", "?")
    context_pointers = manifest.get("context_pointers", [])
    lines = [
        "# Shared Context Pointers",
        "",
        f"Workspace: `{workspace_name}`",
        f"Workspace ID: `{workspace_id}`",
        f"Manifest version: `{manifest_version}`",
        "",
        "Use these canonical entry points before expanding into deeper context.",
        "Retrieve selectively; do not bulk-load the entire workspace or `_reference/`.",
        "",
        "## Canonical Entry Points",
        "",
    ]
    for pointer in context_pointers:
        lines.append(f"- `{pointer}`")
    lines.extend(
        [
            "",
            "## Shared Surface Rules",
            "",
            "- `.mcp.json` is the canonical shared MCP registry for this workspace.",
            "- Agent-native configs are generated views, not the source of truth.",
            "- This file is generated by `FLOSS/scripts/materialize_shared_agent_surface.py`.",
        ]
    )
    return "\n".join(lines) + "\n"


def build_gemini_payload(
    existing: dict[str, Any], shared_mcp: dict[str, Any]
) -> dict[str, Any]:
    payload = dict(existing)
    payload["mcpServers"] = shared_mcp
    return payload


def classify_transport(name: str, server: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    """Classify a shared MCP server entry as `stdio` or `http`.

    Returns `(transport, spec)`. For stdio, `spec` has `command` (str),
    `args` (list[str]) and `env` (dict[str, str] | None). For http, `spec`
    has `url` (str) and `headers` (dict[str, str] | None).

    This is the single source of transport dispatch for every target. Do not
    reimplement it per target -- divergent copies are what broke the surface
    on 2026-07-17.

    Precedence when a server entry defines both `command` and `url`: stdio
    wins and `url` is silently ignored. This is intentional, existing
    behavior -- documented here so downstream targets (OpenCode, Codex,
    Hermes, ...) don't each reinvent a different tie-break.
    """
    if not isinstance(server, dict):
        raise SharedSurfaceError(f"Shared MCP server {name!r} must be a JSON object")

    command = server.get("command")
    url = server.get("url")

    if isinstance(command, str) and command.strip():
        args = server.get("args") or []
        if not isinstance(args, list) or not all(
            isinstance(item, str) for item in args
        ):
            raise SharedSurfaceError(
                f"Shared MCP server {name!r} stdio `args` must be a list of strings"
            )
        env = server.get("env")
        if env is not None and (
            not isinstance(env, dict)
            or not all(
                isinstance(key, str) and isinstance(value, str)
                for key, value in env.items()
            )
        ):
            raise SharedSurfaceError(
                f"Shared MCP server {name!r} stdio `env` must be a string map"
            )
        return "stdio", {
            "command": command,
            "args": list(args),
            "env": dict(env) if env else None,
        }

    if isinstance(url, str) and url.strip():
        headers = server.get("headers")
        if headers is not None and (
            not isinstance(headers, dict)
            or not all(
                isinstance(key, str) and isinstance(value, str)
                for key, value in headers.items()
            )
        ):
            raise SharedSurfaceError(
                f"Shared MCP server {name!r} HTTP `headers` must be a string map"
            )
        return "http", {"url": url, "headers": dict(headers) if headers else None}

    raise SharedSurfaceError(
        f"Shared MCP server {name!r} must define either `command` or `url`"
    )


# Transport keys each JSON target's projection owns. Any other key on a shared
# server's entry (`disabled`, `disabledTools`, `timeout`, `enabled`, ...) was
# added by hand or by the harness and is kept, as the Codex and Hermes writers
# already do.
ANTIGRAVITY_TRANSPORT_FIELDS = frozenset(
    {"serverUrl", "url", "command", "args", "env", "headers", "type"}
)
OPENCODE_TRANSPORT_FIELDS = frozenset(
    {"type", "url", "command", "environment", "headers"}
)


def resolve_disabled_servers(manifest: dict[str, Any]) -> frozenset[str]:
    """Shared MCP servers every harness must have switched off.

    `disabled_mcp_servers` in the manifest: a list of shared server names.
    Each projection writes its own native off switch (`enabled = false` for
    Codex, Grok, Hermes and OpenCode; `disabled: true` for Antigravity), so
    the server stays defined and can be switched back on by removing it from
    the list. It is applied after per-target `overrides`, so an override
    cannot switch a disabled server back on.
    """
    raw = manifest.get("disabled_mcp_servers") or []
    if not isinstance(raw, list) or not all(isinstance(n, str) and n for n in raw):
        raise SharedSurfaceError(
            "Manifest field `disabled_mcp_servers` must be a list of server names"
        )
    return frozenset(raw)


def switch_off(servers: Any, names: Any, key: str, value: Any) -> None:
    """Set the native off switch on each named entry that exists."""
    if not hasattr(servers, "items"):
        return
    for name in names:
        entry = servers.get(name)
        if entry is not None and hasattr(entry, "items"):
            entry[key] = value


def merge_managed_entry(
    existing: Any,
    managed: dict[str, Any],
    transport_fields: frozenset[str],
    env_key: str,
) -> dict[str, Any]:
    """Rebuild one shared server's entry without dropping unmanaged keys.

    Transport keys are replaced by `managed` (stale ones from another
    transport are dropped). A target-local env block survives only on a
    stdio entry whose shared definition sets no env, the same rule as
    `apply_codex_mcp`: an env (possibly credentials) never outlives a switch
    to an HTTP transport.
    """
    if not isinstance(existing, dict):
        return dict(managed)
    stdio = "command" in managed
    keep_env = stdio and env_key not in managed and env_key in existing
    entry = {
        key: value
        for key, value in existing.items()
        if key not in transport_fields or (keep_env and key == env_key)
    }
    entry.update(managed)
    return entry


def _apply_server_override(
    entry: dict[str, Any],
    overrides: dict[str, Any] | None,
    name: str,
) -> dict[str, Any]:
    if not overrides:
        return entry
    if not isinstance(overrides, dict):
        raise SharedSurfaceError("Target field `overrides` must be an object")
    override = overrides.get(name)
    if override is not None:
        if not isinstance(override, dict):
            raise SharedSurfaceError(f"Override entry for {name!r} must be an object")
        entry.update(override)
    return entry


def build_antigravity_payload(
    existing: dict[str, Any],
    shared_mcp: dict[str, Any],
    overrides: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Project shared MCP servers into Antigravity's mcp_config.json shape.

    Antigravity uses `{"serverUrl": ...}` for HTTP remote servers and
    `{"command": ..., "args": [...]}` for stdio local servers. Preserves
    existing unmanaged servers in `mcpServers`.
    """
    payload = dict(existing)
    servers: dict[str, Any] = dict(payload.get("mcpServers") or {})
    for name, raw_server in shared_mcp.items():
        transport, spec = classify_transport(name, raw_server)
        if transport == "http":
            reject_unsupported_headers(name, "Antigravity", spec)
            built = merge_managed_entry(
                servers.get(name), {"serverUrl": spec["url"]},
                ANTIGRAVITY_TRANSPORT_FIELDS, "env",
            )
        elif transport == "stdio":
            entry: dict[str, Any] = {
                "command": spec["command"],
                "args": spec["args"],
            }
            if spec.get("env"):
                entry["env"] = spec["env"]
            built = merge_managed_entry(
                servers.get(name), entry, ANTIGRAVITY_TRANSPORT_FIELDS, "env"
            )
        servers[name] = _apply_server_override(built, overrides, name)
    payload["mcpServers"] = servers
    return payload


def convert_mcp_server_to_opencode(name: str, server: dict[str, Any]) -> dict[str, Any]:
    """Project a shared MCP server into OpenCode's config shape.

    OpenCode uses `{"type": "local", "command": [...]}` for stdio and
    `{"type": "remote", "url": ...}` for HTTP (the shape its own
    `openwork-browser`/`chrome` entries already use).
    """
    transport, spec = classify_transport(name, server)

    if transport == "http":
        # HEADERS ARE CREDENTIALS, AND DROPPING THEM IS SILENT.
        #
        # classify_transport() validates and returns the header map; this
        # branch emitted only type and url, so an MCP whose auth lives in an
        # Authorization header was projected as an unauthenticated server. It
        # parses, it installs, and it fails at connect time against a config
        # that looks correct -- there is nothing in the generated file to
        # suggest anything was removed. OpenCode's remote MCP config supports
        # a `headers` map, so project it.
        remote: dict[str, Any] = {"type": "remote", "url": spec["url"]}
        if spec.get("headers"):
            remote["headers"] = dict(spec["headers"])
        return remote

    payload: dict[str, Any] = {
        "command": [spec["command"], *spec["args"]],
        "type": "local",
    }
    if spec["env"]:
        payload["environment"] = spec["env"]
    return payload


def build_opencode_payload(
    existing: dict[str, Any],
    shared_mcp: dict[str, Any],
    *,
    payload_shape: str = "v1",
    overrides: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Project shared MCP servers into an OpenCode config payload.

    `payload_shape` selects the OpenCode generation whose schema is targeted:

    - `v1` (default, backward compatible): servers live directly under the
      top-level `mcp` map (the retired OpenWork projection used this).
    - `v2`: servers live under `mcp.servers`, OpenCode 2.x's documented
      location (its migration notes keep V1 configs readable). Server-shaped
      flat entries already on disk (an object with `type`, `url` or
      `command`) are folded into `servers`, an existing `servers` entry
      winning on a name collision; every other key under `mcp` is kept.

    Unrelated keys (`model`, `permissions`, `plugins`, `provider`, ...) are
    preserved in both modes; only the managed MCP block is rebuilt.
    """
    shape = str(payload_shape or "v1").strip().lower()
    if shape not in {"v1", "v2"}:
        raise SharedSurfaceError(
            "OpenCode target `payload_shape` must be 'v1' or 'v2', "
            f"got {payload_shape!r}"
        )

    payload = dict(existing)
    existing_mcp = payload.get("mcp", {})
    if existing_mcp is None:
        existing_mcp = {}
    if not isinstance(existing_mcp, dict):
        raise SharedSurfaceError(
            "OpenCode config field `mcp` must be an object if present"
        )

    if shape == "v2":
        servers = existing_mcp.get("servers", {})
        if servers is None:
            servers = {}
        if not isinstance(servers, dict):
            raise SharedSurfaceError(
                "OpenCode config field `mcp.servers` must be an object if present"
            )
        merged_servers = dict(servers)
        # Other keys under `mcp`: a flat (V1-style) server entry is folded
        # into `servers` (an existing `servers` entry wins); anything that is
        # not server-shaped is carried through untouched, so a setting this
        # materializer does not know about is never dropped.
        other_mcp_keys: dict[str, Any] = {}
        for key, value in existing_mcp.items():
            if key == "servers":
                continue
            # `timeout` is OpenCode's own setting, never a server.
            server_shaped = (
                key != "timeout"
                and isinstance(value, dict)
                and any(field in value for field in ("type", "url", "command"))
            )
            if server_shaped:
                merged_servers.setdefault(key, value)
            else:
                other_mcp_keys[key] = value
        for name, server in shared_mcp.items():
            if not isinstance(server, dict):
                raise SharedSurfaceError(
                    f"Shared MCP server {name!r} must be a JSON object"
                )
            built = merge_managed_entry(
                merged_servers.get(name),
                convert_mcp_server_to_opencode(name, server),
                OPENCODE_TRANSPORT_FIELDS,
                "environment",
            )
            merged_servers[name] = _apply_server_override(built, overrides, name)
        mcp_block: dict[str, Any] = {**other_mcp_keys, "servers": merged_servers}
        payload["mcp"] = mcp_block
        return payload

    merged_mcp = dict(existing_mcp)
    for name, server in shared_mcp.items():
        if not isinstance(server, dict):
            raise SharedSurfaceError(
                f"Shared MCP server {name!r} must be a JSON object"
            )
        built = merge_managed_entry(
            merged_mcp.get(name),
            convert_mcp_server_to_opencode(name, server),
            OPENCODE_TRANSPORT_FIELDS,
            "environment",
        )
        merged_mcp[name] = _apply_server_override(built, overrides, name)
    payload["mcp"] = merged_mcp
    return payload


# Transport fields the propagator owns on a managed server. Everything else
# on that server (tools tables, timeouts, approval modes) is preserved.
# `http_headers` is MANAGED, not preserved: a target converted from http to
# stdio, or to an http entry that no longer carries credentials, must not keep
# the old header table. Same reasoning the `env` handling below already
# documents, in the other direction.
MANAGED_TRANSPORT_FIELDS = ("type", "command", "args", "url", "http_headers")


def reject_unsupported_headers(name: str, target: str, spec: dict[str, Any]) -> None:
    """Refuse to project an authenticated HTTP server onto a target that
    cannot carry its headers.

    classify_transport() validates and returns `headers`, and three of the four
    HTTP projections discarded it -- so an MCP authenticated by header was
    written out as an unauthenticated server: a config that parses, installs,
    and fails at connect time with nothing in the generated file to suggest
    anything was removed. OpenCode and Codex have documented header fields and
    now receive them. For the rest there is no verified field name, and
    inventing one would be the same silent failure with extra steps.

    Loud refusal is the honest option: it happens at materialization, names the
    server and the target, and leaves the operator to remove the credentials
    from the shared entry or drop the target. One definition, three callers --
    a per-target copy of this is how the OpenCode fix came to be applied to one
    projection out of four.
    """

    if spec.get("headers"):
        raise SharedSurfaceError(
            f"Shared MCP server {name!r} is an HTTP server with `headers`, and "
            f"the {target} projection has no field to carry them. Writing it "
            f"anyway would emit an unauthenticated server that fails at "
            f"connect time. Remove the headers from the shared entry, or "
            f"exclude {name!r} from the {target} target."
        )


def ensure_no_name_map_collisions(
    shared_mcp: dict[str, Any], name_map: dict[str, str], target: str
) -> None:
    """Raise if two shared servers would collide on one target name.

    Two shared servers silently colliding on one target name would
    last-write-win and lose a server's config with no warning -- and this
    comes from a manifest file, so that's silent data loss. Shared by every
    writer (Codex, Hermes, ...) that accepts a `name_map`.
    """
    target_to_shared: dict[str, list[str]] = {}
    for shared_name in shared_mcp:
        target_name = name_map.get(shared_name, shared_name)
        target_to_shared.setdefault(target_name, []).append(shared_name)
    for target_name, shared_names in target_to_shared.items():
        if len(shared_names) > 1:
            raise SharedSurfaceError(
                f"{target} name_map collision: shared servers {shared_names!r} "
                f"all map to target name {target_name!r}"
            )


def _strip_trailing_whitespace(table: Any, tomlkit: Any) -> None:
    """Drop the blank lines that end a parsed TOML table and its last sub-table.

    apply_codex_mcp re-attaches an entry's preserved sub-tables to a fresh
    table, and tomlkit then renders its own separator after the last one on
    top of the whitespace that sub-table already carried. Every write added
    one more blank line, so --check reported drift right after a write and
    ~/.codex/config.toml had grown nine of them (2026-12-01). Stripping the
    carried whitespace first makes the rebuild idempotent.
    """
    container = getattr(table, "value", None)
    body = getattr(container, "body", None)
    if not isinstance(body, list):
        return
    while body and body[-1][0] is None and isinstance(
        body[-1][1], tomlkit.items.Whitespace
    ):
        body.pop()
    if body and isinstance(body[-1][1], tomlkit.items.Table):
        _strip_trailing_whitespace(body[-1][1], tomlkit)


def apply_codex_mcp(
    doc: Any,
    shared_mcp: dict[str, Any],
    name_map: dict[str, str],
    overrides: dict[str, Any],
    headers_key: str = "http_headers",
) -> Any:
    """Merge shared MCP servers into a parsed Codex config.toml document.

    Also serves the Grok targets, which share the TOML shape except for the
    header table: Codex reads `http_headers`, Grok reads `headers`. The
    caller passes `headers_key`; both names are managed, so a table written
    under the other name by an earlier run is dropped, not kept.

    Codex infers the transport from command/args (stdio) or url (HTTP).
    The native TOML schema does not accept a `type` discriminator; discard
    stale discriminators when rebuilding managed entries.

    `env` is treated as managed only when the shared entry defines it, so a
    target-local templated env block survives -- but only for a target that
    stays on stdio. A target whose transport switches to http never carries
    its old `env` forward, even if the shared entry doesn't define one:
    an env block (which may hold credentials) must not survive a transport
    switch away from stdio.

    Precedence, low to high: managed transport fields, then whatever already
    existed on the target entry, then manifest `overrides` -- overrides beat
    everything, including pre-existing file content. This matches the
    contract the Hermes writer (Task 6) uses.

    Scalar transport keys are written into a fresh table before any preserved
    sub-tables are re-attached (overrides land last, per the precedence rule
    above, and may be scalars or tables). On tomlkit 0.15.0
    this ordering is not load-bearing -- `Container` reliably bubbles scalar
    keys ahead of sub-tables at render time regardless of assignment order
    (verified empirically: assigning a table then a scalar into the same
    `tomlkit.table()` still renders the scalar inside `[mcp_servers.<name>]`,
    not the sub-table). We keep the ordering anyway as cheap defense-in-depth
    against a future tomlkit behavior change, not because today's output
    depends on it.
    """
    tomlkit = require_module("tomlkit", "codex")

    # Detect name_map collisions up front (shared with the Hermes writer).
    ensure_no_name_map_collisions(shared_mcp, name_map, "Codex")

    if "mcp_servers" not in doc:
        doc["mcp_servers"] = tomlkit.table(is_super_table=True)
    servers = doc["mcp_servers"]

    for shared_name, server in shared_mcp.items():
        target_name = name_map.get(shared_name, shared_name)
        transport, spec = classify_transport(shared_name, server)

        existing = servers.get(target_name)
        preserved_scalars: dict[str, Any] = {}
        preserved_tables: dict[str, Any] = {}
        preserved_env: Any = None
        if existing is not None:
            if not hasattr(existing, "items"):
                raise SharedSurfaceError(
                    f"Codex mcp_servers.{target_name!r} exists but is not a "
                    f"table (got {type(existing).__name__}); refusing to "
                    "merge into it"
                )
            _strip_trailing_whitespace(existing, tomlkit)
            for key, value in existing.items():
                if key in MANAGED_TRANSPORT_FIELDS or key == headers_key:
                    continue
                if key == "env":
                    preserved_env = value
                elif isinstance(
                    value,
                    (tomlkit.items.Table, tomlkit.items.AoT, tomlkit.items.InlineTable),
                ):
                    preserved_tables[key] = value
                else:
                    preserved_scalars[key] = value

        entry = tomlkit.table()

        # 1. managed scalars
        if transport == "http":
            entry["url"] = spec["url"]
        else:
            entry["command"] = spec["command"]
            entry["args"] = spec["args"]

        # 2. preserved scalars (startup_timeout_sec, enabled, ...)
        for key, value in preserved_scalars.items():
            entry[key] = value

        # 2b. OVERRIDE SCALARS, BEFORE ANY TABLE.
        #
        # Overrides used to be applied wholesale at the very end, after the
        # tables -- which contradicts the ordering rule this function exists to
        # honour, because tomlkit can re-parent a scalar written after a table
        # into it. That was harmless while the only table was `env` on stdio
        # entries and overrides in practice set scalars; adding `http_headers`
        # put a table in front of the override loop for http entries too, which
        # is exactly the case that carries credentials. Split by shape instead:
        # scalars here, tables after the managed and preserved ones, so
        # overrides still beat everything of their own kind.
        override_items = (overrides.get(shared_name) or {}).items()
        override_scalars = {k: v for k, v in override_items if not isinstance(v, dict)}
        override_tables = {k: v for k, v in override_items if isinstance(v, dict)}
        for key, value in override_scalars.items():
            entry[key] = value

        # 3. tables, or TOML re-parents every later scalar into them.
        #    `env` is managed only when the shared entry defines one, and is
        #    only ever carried over for a stdio target: a target converted
        #    to http must not keep a stale (possibly credential-bearing)
        #    `env` table from its previous stdio configuration.
        if transport == "stdio":
            if spec["env"] is not None:
                entry["env"] = spec["env"]
            elif preserved_env is not None:
                entry["env"] = preserved_env
        elif spec.get("headers"):
            # `http_headers`, per Codex's documented config reference: "Map of
            # HTTP header names to static values." A table, so it belongs here
            # and not with the managed scalars above. It is also in
            # MANAGED_TRANSPORT_FIELDS, so a stale header table from a previous
            # configuration is dropped before this runs.
            entry[headers_key] = spec["headers"]
        for key, value in preserved_tables.items():
            entry[key] = value
        for key, value in override_tables.items():
            entry[key] = value

        # 5. A CREDENTIAL TABLE MUST NOT OUTLIVE ITS TRANSPORT.
        #
        # An override can set `type` to anything, including flipping an http
        # entry to stdio after http_headers was written -- leaving the headers
        # stranded on an entry that will never send them, in a file an operator
        # reads as current. Reconciled from the FINAL type rather than from
        # `transport`, because the override is what decides it.
        #
        # Codex and Grok no longer write a `type` discriminator, so the final
        # transport is read from the entry's shape: HTTP means a `url` and no
        # `command`. An override may still set `type`; a non-HTTP value wins.
        final_type = entry.get("type")
        is_http = (
            "url" in entry
            and "command" not in entry
            and final_type in (None, "streamable_http", "http", "sse")
        )
        if not is_http and headers_key in entry:
            del entry[headers_key]

        servers[target_name] = entry

    return doc


def _pid_alive(pid: int) -> bool:
    """Return True if `pid` is a live process, or if liveness cannot be
    determined.

    This is a liveness *guard*, not a liveness *report*: its only purpose is
    to stop a config write while a Hermes gateway might still be running and
    about to clobber the file on shutdown. So an inability to determine
    liveness (`tasklist` missing or blocked by policy, an unexpected
    non-zero exit, empty output) must fail CLOSED -- treated as "alive" so
    the caller refuses to write -- rather than fail open into the exact
    silent data loss this guard exists to prevent.
    """
    if os.name == "nt":
        try:
            completed = subprocess.run(
                ["tasklist", "/FI", f"PID eq {pid}", "/FO", "CSV", "/NH"],
                capture_output=True,
                text=True,
                check=False,
            )
        except OSError:
            return True  # could not even invoke tasklist -- fail closed
        if completed.returncode != 0 or not completed.stdout.strip():
            return True  # no usable output to judge liveness -- fail closed
        # `tasklist /FI "PID eq N"` does exact PID filtering server-side, so
        # this substring check is belt-and-suspenders, not the actual safety
        # mechanism (verified: "PID eq 122" does not match a running pid
        # 1220 -- tasklist's own filter already disambiguates that).
        return str(pid) in completed.stdout
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except OSError:
        return True  # e.g. PermissionError -- process exists, fail closed
    except (OverflowError, ValueError):
        # The OS could not even represent this id. Not "no such process" --
        # "cannot judge" -- so fail closed like every other unjudgeable case
        # here, rather than escaping as a type no caller handles. Callers
        # bound the id first; this is the guard for the next caller that
        # does not.
        return True
    return True


def hermes_gateway_alive(home: Path) -> int | None:
    """Return the PID of a live Hermes gateway for `home`, else None.

    A running gateway rewrites its own config.yaml on shutdown and would
    clobber anything written underneath it, so writes must be refused while
    it is alive.
    """
    pid_file = home / "gateway.pid"
    if not pid_file.exists():
        return None

    # INDETERMINATE IS NOT ABSENT.
    #
    # An unreadable or malformed gateway.pid returned None, and every caller
    # reads None as "no live gateway" and rewrites config.yaml -- which a
    # gateway that IS running then overwrites from memory on shutdown, losing
    # exactly the MCP and hook changes this guard exists to protect. A
    # PermissionError or a half-written file is the likeliest state during a
    # gateway's own startup, so the failure mode is worst when it matters most.
    #
    # `_pid_alive` already fails closed the same way for the same reason: it
    # returns True when liveness cannot be determined. The reader was the half
    # that did not.
    try:
        raw = pid_file.read_text(encoding="utf-8")
    # UnicodeDecodeError is a ValueError, not an OSError, so invalid UTF-8
    # used to escape as an unhandled type -- one of the shapes the external
    # audit reproduced against the claim that --check survives anything.
    except (OSError, UnicodeDecodeError) as exc:
        raise SharedSurfaceError(
            f"Hermes {pid_file} exists but could not be read "
            f"({type(exc).__name__}); refusing to write under a gateway whose "
            "state is unknown. Stop the gateway, or remove the file if you "
            "know it is stale."
        ) from exc
    try:
        payload = json.loads(raw)
    # Not just JSONDecodeError. Syntactically valid JSON can still fail inside
    # json.loads: an integer past CPython's digit limit raises a plain
    # ValueError, and nesting past the recursion limit raises RecursionError.
    # Both escaped every caller as unhandled types.
    except (ValueError, RecursionError) as exc:
        raise SharedSurfaceError(
            f"Hermes {pid_file} exists but is not readable JSON ({exc}); refusing "
            "to write under a gateway whose state is unknown. Stop the "
            "gateway, or remove the file if you know it is stale."
        ) from exc
    # `[]`, `null`, a bare string or a number all parse as JSON and then have
    # no `.get` -- they raised AttributeError, again not the handled type.
    if not isinstance(payload, dict):
        raise SharedSurfaceError(
            f"Hermes {pid_file} is JSON but not an object (got "
            f"{type(payload).__name__}); refusing to write under a gateway "
            "whose state is unknown. Stop the gateway, or remove the file if "
            "you know it is stale."
        )
    pid = payload.get("pid")
    # bool is an int subclass, and `true` is not a PID.
    if not isinstance(pid, int) or isinstance(pid, bool):
        raise SharedSurfaceError(
            f"Hermes {pid_file} carries no integer `pid` (got "
            f"{type(pid).__name__}); refusing to write under a gateway whose "
            "state is unknown. Stop the gateway, or remove the file if you "
            "know it is stale."
        )
    # NO PROCESS HAS THIS ID. Zero, negatives and anything past 32 bits all
    # reached _pid_alive, which fails closed -- so the write was already
    # refused, safely. But the caller then reported "gateway PID <n> is live;
    # stop it and re-run", which is false for every one of them, and for 0
    # (or 4 on Windows, the System process) directs an operator to kill a
    # system process. The state is unknown, and the refusal should say so.
    #
    # 2**31, not 2**32. The first version of this bound was set for Windows'
    # unsigned DWORD and forgot that POSIX pid_t is SIGNED 32-bit: ids from
    # 2**31 to 2**32-1 passed the bound and reached os.kill, which raises
    # OverflowError for them -- not an OSError, so it escaped every handler
    # above it. No real Windows process id reaches 2**31 either.
    if not 0 < pid < 2**31:
        raise SharedSurfaceError(
            f"Hermes {pid_file} names pid {pid}, which is not a possible "
            "process id; refusing to write under a gateway whose state is "
            "unknown. Stop the gateway, or remove the file if you know it is "
            "stale."
        )
    return pid if _pid_alive(pid) else None


def resolve_dotted_key(doc: Any, dotted_path: str) -> tuple[bool, Any]:
    """Resolve a dotted key path (e.g. `"approvals.mode"`) against a parsed
    mapping document.

    Returns `(found, value)`. `found` is `False` if any segment of the path
    is missing, or an intermediate segment resolves to something that is
    not itself a mapping. This is deliberately different from
    `dict.get(path, None)`: a guarded key that legitimately resolves to
    `None`/`False`/`0` must not be conflated with "the key does not exist
    at all" -- that distinction is exactly what lets the guard report
    "absent" separately from "expected X, found Y".
    """
    current = doc
    for segment in dotted_path.split("."):
        if not isinstance(current, dict) or segment not in current:
            return False, None
        current = current[segment]
    return True, current


def check_guarded_keys(
    target: str, doc: dict[str, Any], guarded_keys: dict[str, Any]
) -> list[str]:
    """Compare guarded key expectations against an already-parsed config doc.

    Emits one `GUARD DRIFT {target} {dotted_path}: ...` line per drifted
    key, in `guarded_keys` iteration order. A key whose live value equals
    its expectation produces no output at all -- this function is silent
    on a clean config.

    Read-only and side-effect-free: never mutates `doc`, never writes
    anything, never restores a drifted value. Auto-restoring a guarded key
    would silently override a deliberate operator change to their own
    config -- the same class of silent, unasked-for mutation this guard
    exists to detect, not repeat. Reporting drift loudly and leaving the
    decision to the operator is the entire point.
    """
    findings: list[str] = []
    for dotted_path, expected in guarded_keys.items():
        found, actual = resolve_dotted_key(doc, dotted_path)
        if not found:
            findings.append(
                f"GUARD DRIFT {target} {dotted_path}: expected {expected!r}, "
                "key is absent"
            )
        elif actual != expected:
            findings.append(
                f"GUARD DRIFT {target} {dotted_path}: expected {expected!r}, "
                f"found {actual!r}"
            )
    return findings


def guard_hermes_config(
    target: str, config_path: Path, guarded_keys: dict[str, Any]
) -> list[str]:
    """Read-only drift check for guarded Hermes approval/hook-gate keys.

    This MUST be called for a Hermes target regardless of `target_in_scope`
    and regardless of whether the config write path runs this call --
    see the call site in `materialize()`. A guard check never writes
    anything, so gating it behind `--include-user-scope` (a write-scope
    flag meant to protect writes outside the repo) would silently leave
    user-scope Hermes homes (e.g. the AppData `hermes_user` config)
    unguarded on every routine repo-scope `--check` run. That is exactly
    the hole that let a live `hooks_auto_accept` flip in that file go
    unnoticed: the flip happened in user scope, and nothing read-only was
    watching it.

    Uses plain `yaml.safe_load` (PyYAML) rather than the round-trip
    `ruamel.yaml` loader `apply_hermes_mcp` uses: guarding only ever reads a
    value for comparison and never re-serializes the document, so there is
    no comment/key-order fidelity to preserve here, and no reason to pull
    in the heavier round-trip parser (or its `require_module` hard-fail
    gate) just to look at a handful of scalars.

    Returns `[]` when there is nothing to guard: `guarded_keys` is empty,
    or no config file exists at `config_path` (an absent config has nothing
    to drift -- that is not itself a finding). A parse failure (invalid
    YAML, a non-mapping document, or a missing YAML dependency) is
    reported as a single finding line rather than raised: this function
    must never throw, since a broken Hermes config is precisely the kind
    of thing this guard exists to surface, not to crash `materialize()`
    over before the other sub-materializers get a chance to run.
    """
    if not guarded_keys:
        return []
    if not config_path.exists():
        return []
    try:
        import yaml as pyyaml

        doc = pyyaml.safe_load(config_path.read_text(encoding="utf-8"))
    except Exception as exc:  # guard must report, never crash materialize()
        return [
            f"GUARD DRIFT {target}: could not parse {config_path} for guard "
            f"check ({type(exc).__name__}); guarded keys unchecked"
        ]
    if not isinstance(doc, dict):
        return [
            f"GUARD DRIFT {target}: {config_path} did not parse to a mapping "
            "document; guarded keys unchecked"
        ]
    return check_guarded_keys(target, doc, guarded_keys)


def apply_hermes_mcp(
    data: Any,
    shared_mcp: dict[str, Any],
    name_map: dict[str, str],
    overrides: dict[str, Any],
) -> Any:
    """Merge shared MCP servers into a parsed Hermes config.yaml document.

    Hermes supports Streamable HTTP natively via `type: http` + `url`, and
    stdio via `command`/`args`/`env`.

    Precedence matches `apply_codex_mcp`: managed transport fields, then
    whatever already existed on the entry, then manifest `overrides` last --
    overrides beat everything. `env` follows the same rule as Codex: the
    shared entry's `env` replaces any existing `env` when it defines one;
    otherwise a target-local `env` block survives untouched for a stdio
    entry, and is dropped as stale if the entry is converted to http.

    Unlike the Codex writer this mutates the existing mapping in place. YAML
    mappings have no positional/header hazard, so there is no need to rebuild
    the node, and mutating in place is what lets ruamel preserve comments.

    Only the fields belonging to the transport being *vacated* are cleared
    before the managed fields are (re)assigned -- never every managed field
    unconditionally. `CommentedMap.__setitem__` preserves an existing key's
    position; it is `del` followed by re-add that moves a key to the end of
    the mapping. Deleting unconditionally therefore reordered every touched
    entry on every run, including a true no-op merge where nothing actually
    changed -- which breaks Task 9's fidelity gate (regenerating must
    produce no spurious diff against a verified-good config).

    A `target_name` that exists but isn't a mapping (including a YAML null,
    e.g. `serena:` with nothing after it) raises `SharedSurfaceError` rather
    than being silently coerced or merged into -- consistent with the
    non-mapping guard `apply_codex_mcp` applies to malformed TOML tables.

    Callers are responsible for checking `hermes_gateway_alive()` and
    importing `ruamel.yaml` (via `require_module`) before calling this --
    this function operates on an already-parsed document and needs neither.
    """
    ensure_no_name_map_collisions(shared_mcp, name_map, "Hermes")

    servers = data.get("mcp_servers")
    if servers is None:
        data["mcp_servers"] = {}
        servers = data["mcp_servers"]

    for shared_name, server in shared_mcp.items():
        target_name = name_map.get(shared_name, shared_name)
        transport, spec = classify_transport(shared_name, server)

        # `.get()` can't distinguish "key absent" from "key present with a
        # YAML null value" -- both come back None. Check membership
        # explicitly so a present-but-null entry hits the malformed-entry
        # guard instead of silently becoming `entry = None` and crashing
        # later with a TypeError.
        if target_name in servers:
            existing = servers[target_name]
            if not hasattr(existing, "items"):
                raise SharedSurfaceError(
                    f"Hermes mcp_servers.{target_name!r} exists but is not a "
                    f"mapping (got {type(existing).__name__}); refusing to "
                    "merge into it"
                )
        else:
            servers[target_name] = {}
        entry = servers[target_name]

        if transport == "http":
            reject_unsupported_headers(shared_name, "Hermes", spec)
            # `http_headers` in both lists: Hermes never writes one, but a hand
            # edit can, and a credential table that survives a transport change
            # is the same stranded-secret shape the Codex path reconciles.
            for key in ("command", "args", "env", "http_headers"):
                entry.pop(key, None)
            entry["type"] = "http"
            entry["url"] = spec["url"]
        else:
            for key in ("type", "url", "http_headers"):
                entry.pop(key, None)
            entry["command"] = spec["command"]
            entry["args"] = spec["args"]
            if spec["env"] is not None:
                entry["env"] = spec["env"]

        for key, value in (overrides.get(shared_name) or {}).items():
            entry[key] = value

    return data


def build_opencode_agent_instruction(opencode_cfg: dict[str, Any]) -> str:
    agent_name = (
        str(opencode_cfg.get("default_agent", "openwork")).strip() or "openwork"
    )
    display_name = (
        "OpenWork"
        if agent_name.lower() == "openwork"
        else agent_name[:1].upper() + agent_name[1:]
    )
    description = str(
        opencode_cfg.get(
            "agent_description",
            "OpenWork default FLOSSI0ULLK worker generated from the shared surface.",
        )
    )
    pointers = opencode_cfg.get("startup_context_pointers", [])
    if not isinstance(pointers, list) or not all(
        isinstance(item, str) for item in pointers
    ):
        raise SharedSurfaceError(
            "OpenCode target field `startup_context_pointers` must be a list of strings"
        )
    if not pointers:
        pointers = [
            ".agent-surface/context/CONTEXT_L0.md",
            ".agent-surface/harness/HARNESS_UPDATE_PACKET.md",
            ".agent-surface/memory/AGENT_MEMORY.md",
            "AGENTMEMORY.md",
        ]

    lines = [
        "---",
        f"description: {description}",
        "mode: primary",
        "temperature: 0.2",
        "---",
        "",
        f"You are {display_name}.",
        "",
        'When the user refers to "you", they mean the OpenWork app and the current workspace.',
        "",
        "## Mandatory Startup",
        "",
        "Load these surfaces first, selectively and in order:",
        "",
    ]
    for pointer in pointers:
        lines.append(f"- `{pointer}`")
    lines.extend(
        [
            "",
            "## Shared Invariants",
            "",
            "- Repository canon wins over generated projections, agentmemory recall, and pasted status reports.",
            "- agentmemory is a recall/federation surface; promote load-bearing conclusions through repo memory, working todo, specs, ADRs, or source-chain claims.",
            "- Every load-bearing cross-agent handoff should cite or generate provenance packet evidence.",
            "- Use `.agent-surface/harness/AI_ROSTER.md` for the current aggregated AI/provider/harness roster.",
            "- Do not hand-edit generated projections when the shared manifest can be updated instead.",
            "- Use one primary writer for a concrete change set; use other models as critics, voters, or evidence sources.",
            "",
            "## Work Loop",
            "",
            "- Route context before bulk-loading files.",
            "- Make the smallest useful change against canon.",
            "- Run focused verification before claiming success.",
            "- Append durable traces or update shared memory when a finding must survive this session.",
            "",
            "## Privacy Boundary",
            "",
            "- Never copy private memory, secrets, tokens, or credentials into repo files.",
            "- Store only redacted summaries, schemas, stable pointers, and reproducible commands.",
            "",
        ]
    )
    return "\n".join(lines)


# Matches a residual, unresolved environment-variable reference left behind
# by `os.path.expandvars` -- either Windows `%VAR%` or POSIX `$VAR`/`${VAR}`.
# `expandvars` silently leaves an undefined reference as a literal string
# rather than raising, so this is the only signal available that expansion
# didn't actually happen.
_UNRESOLVED_ENV_VAR_RE = re.compile(
    r"%[A-Za-z_][A-Za-z0-9_]*%|\$\{?[A-Za-z_][A-Za-z0-9_]*\}?"
)


def resolve_manifest_path(workspace_root: Path, raw_path: str) -> Path:
    """Resolve a manifest-declared path against the workspace root.

    Expands both `~` (user home, e.g. `~/.codex/config.toml`) and
    environment-variable references such as `%LOCALAPPDATA%` on Windows or
    `$HOME` on POSIX (e.g. `%LOCALAPPDATA%/hermes/config.yaml`). This is the
    single path resolver every target should route through -- do not
    hand-roll a second one for a new writer.

    An undefined variable is a loud `SharedSurfaceError`, not a silent
    pass-through: `os.path.expandvars` leaves an undefined `%VAR%`/`$VAR` as
    a literal string instead of raising, which would otherwise resolve to a
    bogus path nested inside the workspace tree (e.g.
    `<workspace_root>/%LOCALAPPDATA%/hermes/config.yaml`). A caller checking
    `.exists()` on that path sees the same "no config there" result as a
    legitimately-absent config, which would make a stripped-environment run
    (a scheduled task, a minimal CI shell, ...) silently skip a target
    instead of failing loudly.
    """
    expanded = os.path.expandvars(raw_path)
    unresolved = _UNRESOLVED_ENV_VAR_RE.search(expanded)
    if unresolved is not None:
        raise SharedSurfaceError(
            f"Manifest path {raw_path!r} references undefined environment "
            f"variable {unresolved.group()!r} (expands to {expanded!r}); "
            "set the variable or fix the manifest"
        )
    path = Path(expanded).expanduser()
    if path.is_absolute():
        return path
    return (workspace_root / path).resolve()


def build_vibe_server_spec(
    workspace_root: Path,
    name: str,
    server: dict[str, Any],
    override: dict[str, Any] | None,
) -> dict[str, Any]:
    replacements = {
        "workspace_root": workspace_root.as_posix(),
        "repo_root": (workspace_root / "FLOSS").resolve().as_posix(),
    }
    merged = deep_merge(server, override or {})
    merged = substitute_templates(merged, replacements)

    command = merged.get("command")
    url = merged.get("url")
    if isinstance(command, str) and command.strip():
        transport = str(merged.get("transport", "stdio")).strip() or "stdio"
    elif isinstance(url, str) and url.strip():
        transport = str(merged.get("transport", "http")).strip() or "http"
    else:
        raise SharedSurfaceError(
            f"Vibe MCP server {name!r} must define either `command` or `url`"
        )

    spec: dict[str, Any] = {"name": name, "transport": transport}
    if transport == "stdio":
        if not isinstance(command, str) or not command.strip():
            raise SharedSurfaceError(
                f"Vibe MCP server {name!r} requires a string `command` for stdio transport"
            )
        args = merged.get("args", [])
        if not isinstance(args, list) or not all(
            isinstance(item, str) for item in args
        ):
            raise SharedSurfaceError(
                f"Vibe MCP server {name!r} stdio args must be a list of strings"
            )
        env = merged.get("env")
        if env is not None and (
            not isinstance(env, dict)
            or not all(
                isinstance(key, str) and isinstance(value, str)
                for key, value in env.items()
            )
        ):
            raise SharedSurfaceError(
                f"Vibe MCP server {name!r} stdio env must be a string map"
            )
        spec["command"] = command
        spec["args"] = args
        if env:
            spec["env"] = env
    else:
        if not isinstance(url, str) or not url.strip():
            raise SharedSurfaceError(
                f"Vibe MCP server {name!r} requires a string `url` for HTTP transport"
            )
        spec["url"] = url
        headers = merged.get("headers")
        if headers is not None:
            if not isinstance(headers, dict) or not all(
                isinstance(key, str) and isinstance(value, str)
                for key, value in headers.items()
            ):
                raise SharedSurfaceError(
                    f"Vibe MCP server {name!r} HTTP headers must be a string map"
                )
            spec["headers"] = headers

    for field_name in (
        "startup_timeout_sec",
        "tool_timeout_sec",
        "sampling_enabled",
        "prompt",
        "api_key_env",
        "api_key_header",
        "api_key_format",
    ):
        if field_name in merged:
            spec[field_name] = merged[field_name]

    return spec


def build_vibe_config(
    workspace_root: Path,
    shared_mcp: dict[str, Any],
    vibe_cfg: dict[str, Any],
) -> str:
    skill_paths = [
        resolve_manifest_path(workspace_root, raw_path).as_posix()
        for raw_path in vibe_cfg.get("skill_paths", [])
    ]
    enabled_skills = vibe_cfg.get("enabled_skills", [])
    mcp_names = vibe_cfg.get("mcp_servers") or list(shared_mcp.keys())
    if not isinstance(mcp_names, list) or not all(
        isinstance(item, str) for item in mcp_names
    ):
        raise SharedSurfaceError(
            "Vibe target field `mcp_servers` must be a list of names"
        )
    overrides = vibe_cfg.get("server_overrides", {})
    if overrides and not isinstance(overrides, dict):
        raise SharedSurfaceError(
            "Vibe target field `server_overrides` must be an object"
        )

    server_specs: list[dict[str, Any]] = []
    for name in mcp_names:
        if name not in shared_mcp:
            raise SharedSurfaceError(
                f"Vibe target references unknown shared MCP server {name!r}"
            )
        override = overrides.get(name)
        if override is not None and not isinstance(override, dict):
            raise SharedSurfaceError(
                f"Vibe server override for {name!r} must be a JSON object"
            )
        server_specs.append(
            build_vibe_server_spec(workspace_root, name, shared_mcp[name], override)
        )

    lines = [
        f"active_model = {toml_scalar(vibe_cfg.get('active_model', 'devstral-small'))}",
        f"default_agent = {toml_scalar(vibe_cfg.get('default_agent', 'default'))}",
        f"include_project_context = {toml_scalar(bool(vibe_cfg.get('include_project_context', True)))}",
        f"context_warnings = {toml_scalar(bool(vibe_cfg.get('context_warnings', True)))}",
        f"enable_auto_update = {toml_scalar(bool(vibe_cfg.get('enable_auto_update', True)))}",
    ]

    agent_paths = [
        resolve_manifest_path(workspace_root, raw_path).as_posix()
        for raw_path in vibe_cfg.get("agent_paths", [])
    ]
    if agent_paths:
        lines.append(f"agent_paths = {toml_list(agent_paths)}")

    enabled_agents = vibe_cfg.get("enabled_agents", [])
    if enabled_agents:
        if not isinstance(enabled_agents, list) or not all(
            isinstance(item, str) for item in enabled_agents
        ):
            raise SharedSurfaceError(
                "Vibe target field `enabled_agents` must be a list of strings"
            )
        lines.append(f"enabled_agents = {toml_list(enabled_agents)}")

    disabled_agents = vibe_cfg.get("disabled_agents", [])
    if disabled_agents:
        if not isinstance(disabled_agents, list) or not all(
            isinstance(item, str) for item in disabled_agents
        ):
            raise SharedSurfaceError(
                "Vibe target field `disabled_agents` must be a list of strings"
            )
        lines.append(f"disabled_agents = {toml_list(disabled_agents)}")

    if skill_paths:
        lines.append(f"skill_paths = {toml_list(skill_paths)}")
    if enabled_skills:
        if not isinstance(enabled_skills, list) or not all(
            isinstance(item, str) for item in enabled_skills
        ):
            raise SharedSurfaceError(
                "Vibe target field `enabled_skills` must be a list of strings"
            )
        lines.append(f"enabled_skills = {toml_list(enabled_skills)}")

    for spec in server_specs:
        lines.extend(["", "[[mcp_servers]]"])
        lines.append(f"name = {toml_scalar(spec['name'])}")
        lines.append(f"transport = {toml_scalar(spec['transport'])}")
        if spec["transport"] == "stdio":
            lines.append(f"command = {toml_scalar(spec['command'])}")
            if spec.get("args"):
                lines.append(f"args = {toml_list(spec['args'])}")
            if spec.get("env"):
                lines.append(f"env = {toml_inline_table(spec['env'])}")
        else:
            lines.append(f"url = {toml_scalar(spec['url'])}")
            if spec.get("headers"):
                lines.append(f"headers = {toml_inline_table(spec['headers'])}")
        for field_name in (
            "startup_timeout_sec",
            "tool_timeout_sec",
            "sampling_enabled",
            "prompt",
            "api_key_env",
            "api_key_header",
            "api_key_format",
        ):
            if field_name in spec:
                value = spec[field_name]
                if field_name in {
                    "startup_timeout_sec",
                    "tool_timeout_sec",
                } and isinstance(value, int):
                    value = float(value)
                lines.append(f"{field_name} = {toml_scalar(value)}")

    return "\n".join(lines) + "\n"


def build_vibe_startup_prompt(vibe_cfg: dict[str, Any]) -> str:
    """Build the orientation prompt passed to new interactive Vibe sessions."""
    pointers = vibe_cfg.get("startup_context_pointers", [])
    if not isinstance(pointers, list) or not all(
        isinstance(item, str) for item in pointers
    ):
        raise SharedSurfaceError(
            "Vibe target field `startup_context_pointers` must be a list of strings"
        )
    if not pointers:
        pointers = [
            ".agent-surface/context/CONTEXT_L0.md",
            ".agent-surface/context/RESUMPTION.md",
            ".agent-surface/memory/AGENT_MEMORY.md",
            ".agent-surface/CONTEXT_POINTERS.md",
        ]

    lines = [
        "# FLOSSI0ULLK Vibe Startup",
        "",
        "Before proposing work, read the current shared surfaces below and align to them.",
        "",
        "## Current Hard Corrections",
        "",
        "- MVP Phase 0 substrate viability is complete. DNA/WASM/Tryorama are not the current gate.",
        "- Do not restart old Tryorama/Phase 0 work unless explicitly asked to audit evidence drift.",
        "- Current gate is orchestration substrate-bridge validation plus Phase 1 KnowledgeTriple/MVC work.",
        "- The heartbeat STOP file is intentionally present after the 2026-05-19 Groq token-burn fix.",
        "- Routine background consensus uses `balanced`; `diverse-max` is intentional spend, not default health checking.",
        "- Specs and tests lead code changes: update `FLOSS/docs/specs/` before runtime behavior changes.",
        "",
        "## Read First",
        "",
    ]
    lines.extend(f"- `{pointer}`" for pointer in pointers)
    lines.extend(
        [
            "",
            "After reading, answer with:",
            "",
            "1. current phase status in one sentence;",
            "2. any detected drift or uncertainty;",
            "3. one highest-leverage next action, if the user asks for action.",
            "",
            "This file is generated by `FLOSS/scripts/materialize_shared_agent_surface.py`.",
        ]
    )
    return "\n".join(lines) + "\n"


def build_vibe_agent(agent_spec: dict[str, Any]) -> str:
    if not isinstance(agent_spec.get("name"), str) or not agent_spec["name"].strip():
        raise SharedSurfaceError("Every Vibe agent spec must define a non-empty `name`")

    lines = [
        f"display_name = {toml_scalar(agent_spec.get('display_name', agent_spec['name']))}",
        f"description = {toml_scalar(agent_spec.get('description', ''))}",
        f"safety = {toml_scalar(agent_spec.get('safety', 'safe'))}",
    ]
    for field_name in (
        "agent_type",
        "auto_approve",
        "active_model",
        "system_prompt_id",
    ):
        if field_name in agent_spec:
            lines.append(f"{field_name} = {toml_scalar(agent_spec[field_name])}")

    enabled_tools = agent_spec.get("enabled_tools")
    if enabled_tools is not None:
        if not isinstance(enabled_tools, list) or not all(
            isinstance(item, str) for item in enabled_tools
        ):
            raise SharedSurfaceError(
                f"Vibe agent {agent_spec['name']!r} field `enabled_tools` must be a list of strings"
            )
        lines.append(f"enabled_tools = {toml_list(enabled_tools)}")

    disabled_tools = agent_spec.get("disabled_tools")
    if disabled_tools is not None:
        if not isinstance(disabled_tools, list) or not all(
            isinstance(item, str) for item in disabled_tools
        ):
            raise SharedSurfaceError(
                f"Vibe agent {agent_spec['name']!r} field `disabled_tools` must be a list of strings"
            )
        lines.append(f"disabled_tools = {toml_list(disabled_tools)}")

    return "\n".join(lines) + "\n"


def build_vibe_launcher(vibe_cfg: dict[str, Any]) -> str:
    """Build the PowerShell launcher for the local Vibe workspace projection."""
    env_rel = str(vibe_cfg.get("env_path", "FLOSS/.env"))
    python_exe = str(vibe_cfg.get("python_exe", "C:/Python313/python.exe"))
    startup_prompt_rel = str(
        vibe_cfg.get("startup_prompt_path", ".agent-surface/VIBE_STARTUP.md")
    )
    # Hoisted out of the f-string below: backslashes inside f-string
    # expressions are only legal on Python 3.12+ (PEP 701). The workspace
    # convention is C:\Python313\python.exe, but heartbeat/CI shells have
    # invoked this via a bare `python` (3.11) where the inline form is a
    # SyntaxError at import time — which took down every materializer that
    # imports this module (hook surface, refresh runner). Keep these hoisted.
    env_rel_win = env_rel.replace("/", "\\")
    startup_prompt_rel_win = startup_prompt_rel.replace("/", "\\")
    script = f"""
    $ErrorActionPreference = "Stop"

    $workspaceRoot = (Split-Path -Parent $PSCommandPath)
    $envFile = Join-Path $workspaceRoot "{env_rel_win}"
    $startupPromptPath = Join-Path $workspaceRoot "{startup_prompt_rel_win}"
    $vibeFallback = Join-Path $env:USERPROFILE ".local\\bin\\vibe.exe"
    $vibeCommand = Get-Command vibe.exe -ErrorAction SilentlyContinue
    if (-not $vibeCommand) {{
        $vibeCommand = Get-Command vibe -ErrorAction SilentlyContinue
    }}
    if ($vibeCommand) {{
        $vibeExe = $vibeCommand.Source
    }} elseif (Test-Path $vibeFallback) {{
        $vibeExe = $vibeFallback
    }} else {{
        throw "vibe executable not found. Install Vibe or add it to PATH."
    }}

    $pythonCandidates = @(
        "py.exe",
        "python.exe",
        "python3.exe",
        "{python_exe}"
    ) | Select-Object -Unique
    $pythonExe = $null
    foreach ($candidate in $pythonCandidates) {{
        if ($candidate -match "[\\\\/:]") {{
            if (Test-Path $candidate) {{
                $pythonExe = $candidate
                break
            }}
            continue
        }}
        $pythonCommand = Get-Command $candidate -ErrorAction SilentlyContinue
        if ($pythonCommand) {{
            $pythonExe = $pythonCommand.Source
            break
        }}
    }}

    if (Test-Path $envFile) {{
        foreach ($rawLine in Get-Content $envFile) {{
            $line = $rawLine.Trim()
            if (-not $line -or $line.StartsWith("#") -or -not $line.Contains("=")) {{
                continue
            }}
            $key, $value = $line.Split("=", 2)
            $key = $key.Trim()
            $value = $value.Trim()
            if ($key) {{
                [Environment]::SetEnvironmentVariable($key, $value, "Process")
            }}
        }}
    }}

    if ($pythonExe) {{
        $trustScript = @'
from pathlib import Path
import json
import tomllib

workspace = Path.cwd().resolve()
path = Path.home() / ".vibe" / "trusted_folders.toml"
trusted = []
untrusted = []
if path.exists():
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
    except Exception:
        data = {{}}
    trusted = [str(Path(item).expanduser().resolve()) for item in data.get("trusted", [])]
    untrusted = [str(Path(item).expanduser().resolve()) for item in data.get("untrusted", [])]
workspace_str = str(workspace)
if workspace_str not in trusted:
    trusted.append(workspace_str)
untrusted = [item for item in untrusted if item != workspace_str]
path.parent.mkdir(parents=True, exist_ok=True)
path.write_text(
    "trusted = " + json.dumps(trusted) + "\\n"
    + "untrusted = " + json.dumps(untrusted) + "\\n",
    encoding="utf-8",
)
'@
        Push-Location $workspaceRoot
        try {{
            $trustScript | & $pythonExe -
        }} finally {{
            Pop-Location
        }}
    }}

    $argList = [System.Collections.Generic.List[string]]::new()
    $hasWorkdir = $false
    $hasPromptArg = $false
    $promptValueOptions = @("-p", "--prompt")
    $valueOnlyOptions = @("--agent", "--workdir", "--add-dir", "--max-turns", "--max-price", "--enabled-tools", "--output")
    $utilityOptions = @("-h", "--help", "-v", "--version", "--setup", "--resume", "-c")
    $expectingValueOnly = $false
    foreach ($arg in $args) {{
        if ($expectingValueOnly) {{
            $expectingValueOnly = $false
            $argList.Add($arg)
            continue
        }}
        if ($arg -eq "--workdir") {{
            $hasWorkdir = $true
        }}
        if ($utilityOptions -contains $arg) {{
            $hasPromptArg = $true
        }} elseif ($promptValueOptions -contains $arg) {{
            $hasPromptArg = $true
        }} elseif ($valueOnlyOptions -contains $arg) {{
            $expectingValueOnly = $true
        }} elseif (-not $arg.StartsWith("-")) {{
            $hasPromptArg = $true
        }}
        $argList.Add($arg)
    }}
    if (-not $hasWorkdir) {{
        $argList.Add("--workdir")
        $argList.Add($workspaceRoot)
    }}
    if (-not $hasPromptArg -and (Test-Path $startupPromptPath)) {{
        $argList.Add((Get-Content $startupPromptPath -Raw))
    }}

    & $vibeExe @argList
    exit $LASTEXITCODE
    """
    return textwrap.dedent(script).strip() + "\n"


def count_audit_statuses(records: list[dict[str, Any]]) -> dict[str, int]:
    counts = {"valid": 0, "superseded": 0, "invalid": 0}
    for record in records:
        status = record.get("audit_status", "invalid")
        if status not in counts:
            status = "invalid"
        counts[status] += 1
    return counts


def read_roster_summary(workspace_root: Path) -> dict[str, Any]:
    roster_path = workspace_root / ".agent-surface" / "harness" / "ai-roster.json"
    try:
        roster = load_json(roster_path)
    except SharedSurfaceError:
        return {}
    summary = roster.get("summary")
    return summary if isinstance(summary, dict) else {}


def fetch_agentmemory_status(
    url: str = "http://localhost:3111/agentmemory/health",
) -> str:
    try:
        with request.urlopen(url, timeout=2) as response:
            payload = json.loads(response.read().decode("utf-8"))
    # A local service's reply, not a repo file: invalid UTF-8, an oversized
    # integer and deep nesting all fail with something other than
    # JSONDecodeError, and a probe must report a bad reply, not raise.
    except (OSError, error.URLError, TimeoutError, ValueError, RecursionError) as exc:
        return f"error:{type(exc).__name__}"
    if not isinstance(payload, dict):
        # `[]` and `null` parse, then have no `.get`.
        return f"error:{type(payload).__name__}-reply"
    status = payload.get("status")
    if isinstance(status, str) and status.strip():
        return status
    health = payload.get("health")
    if isinstance(health, dict) and isinstance(health.get("status"), str):
        return health["status"]
    return "unknown"


def build_doctor_report(
    *,
    workspace_root: Path,
    surface_drift: bool,
    roster_summary: dict[str, Any],
    agentmemory_status: str,
    heartbeat_stop_present: bool,
    audit_counts: dict[str, int],
) -> str:
    surface_status = "drift" if surface_drift else "clean"
    heartbeat_status = "present" if heartbeat_stop_present else "absent"
    provider_count = roster_summary.get("provider_count", "unknown")
    model_count = roster_summary.get("model_count", "unknown")
    mcp_count = roster_summary.get("mcp_server_count", "unknown")
    valid_count = audit_counts.get("valid", 0)
    superseded_count = audit_counts.get("superseded", 0)
    invalid_count = audit_counts.get("invalid", 0)

    lines = [
        "# Shared Agent Surface Doctor",
        "",
        f"Workspace: `{workspace_root.as_posix()}`",
        "",
        "## Status",
        "",
        f"- Shared surface: `{surface_status}`",
        f"- agentmemory: `{agentmemory_status}`",
        f"- Heartbeat STOP: `{heartbeat_status}`",
        "",
        "## Harness Roster",
        "",
        f"- Providers: `{provider_count}`",
        f"- Unique models: `{model_count}`",
        f"- MCP servers: `{mcp_count}`",
        "",
        "## Provenance",
        "",
        (
            f"- Provenance: `{valid_count} valid`, "
            f"`{superseded_count} superseded`, `{invalid_count} invalid`"
        ),
    ]
    return "\n".join(lines) + "\n"


def run_doctor(workspace_root: Path, manifest_path: Path) -> tuple[str, int]:
    surface_results, surface_drift = materialize(
        workspace_root,
        manifest_path,
        check=True,
        dry_run=False,
    )
    from audit_provenance_packets import audit_packets

    _invalid_count, audit_records, _audit_lines = audit_packets(
        workspace_root / ".agent-surface" / "provenance",
        workspace_root=workspace_root,
    )
    audit_counts = count_audit_statuses(audit_records)
    report = build_doctor_report(
        workspace_root=workspace_root,
        surface_drift=surface_drift,
        roster_summary=read_roster_summary(workspace_root),
        agentmemory_status=fetch_agentmemory_status(),
        heartbeat_stop_present=(
            workspace_root / ".agent-surface" / "heartbeat" / "STOP"
        ).exists(),
        audit_counts=audit_counts,
    )
    report += "\n## Shared Surface Check\n\n"
    report += "\n".join(f"- {line}" for line in surface_results) + "\n"

    exit_code = 1 if surface_drift or audit_counts.get("invalid", 0) else 0
    if not report:
        exit_code = 1
    return report, exit_code


def check_or_write(
    path: Path, payload: dict[str, Any], *, check: bool, dry_run: bool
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


def target_in_scope(target_cfg: dict[str, Any], include_user_scope: bool) -> bool:
    """Repo-scope targets always run; user-scope needs an explicit opt-in.

    User-scope targets write outside the repo (e.g. `~/.codex/config.toml`,
    `%LOCALAPPDATA%/hermes/config.yaml`), which affects every project on the
    machine, not just this workspace -- so they only run when the caller
    explicitly opts in via `--include-user-scope`.

    `scope` is required, not defaulted to `"repo"`. This function exists
    specifically to gate writes outside the repo; defaulting an *absent*
    scope to the affirmative ("repo", which always runs) would mean a
    future manifest entry that forgets to set `scope` on a user-scope
    target runs unconditionally, with this gate never actually consulted.
    A garbage value already raised -- absence is equally strict.
    """
    if "scope" not in target_cfg:
        raise SharedSurfaceError(
            "Target is missing required `scope` field (must be 'repo' or "
            "'user'); this gate does not default absence to 'repo'"
        )
    scope = str(target_cfg["scope"]).strip().lower()
    if scope not in {"repo", "user"}:
        raise SharedSurfaceError(
            f"Target `scope` must be 'repo' or 'user', got {scope!r}"
        )
    return scope == "repo" or include_user_scope


def assert_repo_scope_stays_inside(
    target_name: str, target_cfg: dict[str, Any], resolved: Path, workspace_root: Path
) -> None:
    """A `scope: "repo"` target must resolve inside the workspace.

    target_in_scope() trusts the declared scope, and resolve_manifest_path()
    deliberately returns an absolute or `~`-expanded path as it is. Together
    they let `scope: "repo"` plus an external path rewrite machine-wide
    configuration from a run that never passed --include-user-scope. The hook
    and skill materializers refuse this; so does this one (PR41 review, P2).
    """
    if str(target_cfg.get("scope", "")).strip().lower() != "repo":
        return
    root = workspace_root.resolve()
    try:
        resolved.resolve().relative_to(root)
    except ValueError:
        raise SharedSurfaceError(
            f"Target {target_name!r} declares scope 'repo' but its path "
            f"resolves to {resolved}, outside {root}. Writing outside the "
            'repository is user scope: declare `"scope": "user"` and pass '
            "--include-user-scope."
        ) from None


def assert_manifest_writes_stay_inside(
    manifest: dict[str, Any], workspace_root: Path
) -> None:
    """Refuse, before anything is written, every manifest path that leaves the workspace.

    Two gaps in one place (LSI-A1). A `scope: "repo"` target is checked against
    its resolved path, and the per-target checks run in the middle of the write
    sequence, so a refusal on the codex or hermes target came after the mirrors,
    the context pack, gemini, opencode and vibe had already been written. And
    the targets that carry no `scope` field at all (mirrors, the context pack,
    gemini, opencode, vibe) were `workspace_root / raw`, where an absolute raw
    replaces the base: they were never checked. Those are repo scope, since
    nothing declares them otherwise.

    A path that cannot be resolved refuses. It does not skip.
    """

    root = workspace_root.resolve()

    def inside(label: str, candidate: Path) -> None:
        try:
            candidate.resolve().relative_to(root)
        except ValueError:
            raise SharedSurfaceError(
                f"{label} resolves to {candidate}, outside the workspace {root}. "
                "Writing outside the repository is user scope: declare a target "
                'with `"scope": "user"` and pass --include-user-scope.'
            ) from None
        except (OSError, RuntimeError) as exc:
            raise SharedSurfaceError(
                f"{label} could not be resolved ({type(exc).__name__}: {exc}); "
                "refusing to write to a path whose location is unknown."
            ) from exc

    def text(value: Any) -> str | None:
        return value if isinstance(value, str) and value.strip() else None

    mirrors = manifest.get("mcp_mirrors", [])
    for mirror in mirrors if isinstance(mirrors, list) else []:
        if text(mirror):
            inside("mcp_mirrors entry", workspace_root / mirror)
    if text(manifest.get("context_pack_path")):
        inside("context_pack_path", workspace_root / manifest["context_pack_path"])

    targets = manifest.get("targets", {})
    if not isinstance(targets, dict):
        return

    for key, cfg in targets.items():
        if not isinstance(cfg, dict):
            continue
        # Targets that declare a scope: only repo scope is contained.
        if key in {"antigravity", "codex", "codex_user", "hermes_workspace", "hermes_user"}:
            raw = text(cfg.get("config_path"))
            if raw is None or str(cfg.get("scope", "")).strip().lower() != "repo":
                continue
            try:
                resolved = resolve_manifest_path(workspace_root, raw)
            except SharedSurfaceError:
                continue  # an undefined variable: the target's own block says so
            assert_repo_scope_stays_inside(key, cfg, resolved, workspace_root)

    gemini = targets.get("gemini")
    if isinstance(gemini, dict) and text(gemini.get("settings_path")):
        inside("gemini settings_path", workspace_root / gemini["settings_path"])

    opencode = targets.get("opencode")
    if isinstance(opencode, dict):
        if text(opencode.get("settings_path")):
            inside("opencode settings_path", workspace_root / opencode["settings_path"])
            if text(opencode.get("agent_instruction_path")):
                inside(
                    "opencode agent_instruction_path",
                    workspace_root / opencode["agent_instruction_path"],
                )

    vibe = targets.get("vibe")
    if isinstance(vibe, dict) and text(vibe.get("config_path")):
        inside("vibe config_path", workspace_root / str(vibe["config_path"]))
        for field in ("startup_prompt_path", "launcher_path"):
            if text(vibe.get(field)):
                inside(f"vibe {field}", workspace_root / vibe[field])
        agents_dir_raw = vibe.get("agents_dir")
        agents_dir = workspace_root / (
            agents_dir_raw if isinstance(agents_dir_raw, str) and agents_dir_raw else ".vibe/agents"
        )
        inside("vibe agents_dir", agents_dir)
        for spec in vibe.get("agents", []) if isinstance(vibe.get("agents"), list) else []:
            if isinstance(spec, dict) and str(spec.get("name", "")).strip():
                inside(
                    f"vibe agent {str(spec['name']).strip()!r}",
                    agents_dir / f"{str(spec['name']).strip()}.toml",
                )


def materialize(
    workspace_root: Path,
    manifest_path: Path,
    *,
    check: bool,
    dry_run: bool,
    include_user_scope: bool = False,
    sections: Any = None,
) -> tuple[list[str], bool]:
    selected = resolve_sections(sections)
    mcp_on = "mcp" in selected
    manifest = resolve_manifest(workspace_root, manifest_path)
    # Before any write: a refusal on a later target must not leave an earlier
    # one rewritten (LSI-A1 a).
    assert_manifest_writes_stay_inside(manifest, workspace_root)
    shared_mcp = manifest["_resolved_mcp"]["mcpServers"]
    disabled_servers = resolve_disabled_servers(manifest)
    results: list[str] = [
        f"SKIP  section {name} (not selected)"
        for name in SECTIONS
        if name not in selected
    ]
    drift_found = False

    for mirror_rel in (manifest.get("mcp_mirrors", []) if mcp_on else []):
        mirror_path = workspace_root / mirror_rel
        message, changed = check_or_write(
            mirror_path,
            manifest["_resolved_mcp"],
            check=check,
            dry_run=dry_run,
        )
        results.append(message)
        drift_found = drift_found or changed

    context_pack_path = manifest.get("context_pack_path")
    if (
        "context" in selected
        and isinstance(context_pack_path, str)
        and context_pack_path.strip()
    ):
        path = workspace_root / context_pack_path
        content = build_context_pack(manifest)
        message, changed = check_or_write_text(
            path, content, check=check, dry_run=dry_run
        )
        results.append(message)
        drift_found = drift_found or changed

    all_targets: dict[str, Any] = manifest["targets"]
    # Every native MCP target below reads `targets`; emptying it skips them all
    # without touching each block. The Hermes guard reads `all_targets`.
    targets: dict[str, Any] = all_targets if mcp_on else {}

    antigravity_cfg = targets.get("antigravity")
    if isinstance(antigravity_cfg, dict) and antigravity_cfg.get("config_path"):
        if target_in_scope(antigravity_cfg, include_user_scope):
            antigravity_path = resolve_manifest_path(
                workspace_root, str(antigravity_cfg["config_path"])
            )
            assert_repo_scope_stays_inside(
                "antigravity", antigravity_cfg, antigravity_path, workspace_root
            )
            existing = load_json(antigravity_path) if antigravity_path.exists() else {}
            payload = build_antigravity_payload(
                existing,
                shared_mcp,
                overrides=antigravity_cfg.get("overrides"),
            )
            switch_off(payload.get("mcpServers"), disabled_servers, "disabled", True)
            message, changed = check_or_write(
                antigravity_path, payload, check=check, dry_run=dry_run
            )
            results.append(message)
            drift_found = drift_found or changed
        else:
            results.append("SKIP  antigravity (user scope; pass --include-user-scope)")

    gemini_cfg = targets.get("gemini")
    if isinstance(gemini_cfg, dict) and gemini_cfg.get("settings_path"):
        gemini_path = workspace_root / gemini_cfg["settings_path"]
        existing = load_json(gemini_path) if gemini_path.exists() else {}
        payload = build_gemini_payload(existing, shared_mcp)
        message, changed = check_or_write(
            gemini_path, payload, check=check, dry_run=dry_run
        )
        results.append(message)
        drift_found = drift_found or changed

    for opencode_key in ("opencode", "opencode_desktop"):
        opencode_cfg = targets.get(opencode_key)
        if not (isinstance(opencode_cfg, dict) and opencode_cfg.get("settings_path")):
            continue
        opencode_path = workspace_root / opencode_cfg["settings_path"]
        existing = load_jsonc(opencode_path)
        payload = build_opencode_payload(
            existing,
            shared_mcp,
            payload_shape=str(opencode_cfg.get("payload_shape", "v1")),
            overrides=opencode_cfg.get("overrides"),
        )
        oc_mcp = payload.get("mcp") or {}
        switch_off(
            oc_mcp.get("servers") if isinstance(oc_mcp.get("servers"), dict) else oc_mcp,
            disabled_servers,
            "enabled",
            False,
        )

        # `instructions` is a managed list on a V2 target: the manifest is
        # canonical, so the exact declared list replaces whatever is on disk.
        # Leaving it unmanaged would let a hand-edited config silently stop
        # injecting the startup contract while `--check` still reported clean.
        instructions = opencode_cfg.get("instructions")
        if instructions is not None:
            if not isinstance(instructions, list) or not all(
                isinstance(item, str) and item.strip() for item in instructions
            ):
                raise SharedSurfaceError(
                    "OpenCode target field `instructions` must be a list of "
                    "non-empty strings"
                )
            payload["instructions"] = list(instructions)

        message, changed = check_or_write(
            opencode_path, payload, check=check, dry_run=dry_run
        )
        results.append(message)
        drift_found = drift_found or changed

        agent_instruction_raw = opencode_cfg.get("agent_instruction_path")
        if agent_instruction_raw is not None:
            if (
                not isinstance(agent_instruction_raw, str)
                or not agent_instruction_raw.strip()
            ):
                raise SharedSurfaceError(
                    "OpenCode target field `agent_instruction_path` must be a non-empty string"
                )
            agent_instruction_path = workspace_root / agent_instruction_raw
            message, changed = check_or_write_text(
                agent_instruction_path,
                build_opencode_agent_instruction(opencode_cfg),
                check=check,
                dry_run=dry_run,
            )
            results.append(message)
            drift_found = drift_found or changed

    vibe_cfg = targets.get("vibe")
    if isinstance(vibe_cfg, dict) and vibe_cfg.get("config_path"):
        vibe_config_path = workspace_root / str(vibe_cfg["config_path"])
        vibe_config = build_vibe_config(workspace_root, shared_mcp, vibe_cfg)
        message, changed = check_or_write_text(
            vibe_config_path, vibe_config, check=check, dry_run=dry_run
        )
        results.append(message)
        drift_found = drift_found or changed

        startup_prompt_raw = vibe_cfg.get("startup_prompt_path")
        if startup_prompt_raw is not None:
            if (
                not isinstance(startup_prompt_raw, str)
                or not startup_prompt_raw.strip()
            ):
                raise SharedSurfaceError(
                    "Vibe target field `startup_prompt_path` must be a non-empty string"
                )
            startup_prompt_path = workspace_root / startup_prompt_raw
            startup_prompt = build_vibe_startup_prompt(vibe_cfg)
            message, changed = check_or_write_text(
                startup_prompt_path, startup_prompt, check=check, dry_run=dry_run
            )
            results.append(message)
            drift_found = drift_found or changed

        agents_dir_raw = vibe_cfg.get("agents_dir")
        if agents_dir_raw is not None and not isinstance(agents_dir_raw, str):
            raise SharedSurfaceError("Vibe target field `agents_dir` must be a string")
        agents_dir = workspace_root / str(agents_dir_raw or ".vibe/agents")
        for agent_spec in vibe_cfg.get("agents", []):
            if not isinstance(agent_spec, dict):
                raise SharedSurfaceError("Vibe target `agents` entries must be objects")
            agent_name = str(agent_spec.get("name", "")).strip()
            if not agent_name:
                raise SharedSurfaceError(
                    "Vibe target agents require a non-empty `name`"
                )
            agent_path = agents_dir / f"{agent_name}.toml"
            content = build_vibe_agent(agent_spec)
            message, changed = check_or_write_text(
                agent_path, content, check=check, dry_run=dry_run
            )
            results.append(message)
            drift_found = drift_found or changed

        launcher_raw = vibe_cfg.get("launcher_path")
        if launcher_raw is not None:
            if not isinstance(launcher_raw, str) or not launcher_raw.strip():
                raise SharedSurfaceError(
                    "Vibe target field `launcher_path` must be a non-empty string"
                )
            launcher_path = workspace_root / launcher_raw
            launcher_content = build_vibe_launcher(vibe_cfg)
            message, changed = check_or_write_text(
                launcher_path, launcher_content, check=check, dry_run=dry_run
            )
            results.append(message)
            drift_found = drift_found or changed

    for codex_key in ("codex", "codex_user", "grok", "grok_user"):
        codex_cfg = targets.get(codex_key)
        if not (isinstance(codex_cfg, dict) and codex_cfg.get("config_path")):
            continue
        if not target_in_scope(codex_cfg, include_user_scope):
            results.append(f"SKIP  {codex_key} (user scope; pass --include-user-scope)")
            continue
        codex_path = resolve_manifest_path(
            workspace_root, str(codex_cfg["config_path"])
        )
        assert_repo_scope_stays_inside(
            codex_key, codex_cfg, codex_path, workspace_root
        )
        tomlkit = require_module("tomlkit", codex_key)
        # A malformed hand-edited config or a config_path that resolves to a
        # directory (`.exists()` is True for both a file and a directory, so
        # nothing upstream rules the latter out) must not raise a raw
        # traceback here: `results` is only printed by main() after
        # materialize() returns in full, so an unguarded crash mid-loop
        # would discard every result computed before it and silently skip
        # the five downstream sub-materializers (roster/memory/context/
        # hook/skill) that run later in this function.
        try:
            existing_text = (
                codex_path.read_text(encoding="utf-8") if codex_path.exists() else ""
            )
            doc = tomlkit.parse(existing_text)
        except SharedSurfaceError:
            raise
        except Exception as exc:
            # Refuse this one target instead of raising: a raise here discarded
            # every result in the step, so --check listed nothing at all
            # (observed 2026-11-20: tomlkit 0.15.0 rejects a config that the
            # strict stdlib tomllib parses). REFUSED exits non-zero in main().
            results.append(
                f"REFUSED {codex_key} {codex_path}: could not read/parse it "
                f"({exc}); this target was neither checked nor written"
            )
            continue
        codex_name_map = codex_cfg.get("name_map") or {}
        apply_codex_mcp(
            doc,
            shared_mcp,
            codex_name_map,
            codex_cfg.get("overrides") or {},
            headers_key="headers" if codex_key.startswith("grok") else "http_headers",
        )
        switch_off(
            doc.get("mcp_servers"),
            [codex_name_map.get(n, n) for n in disabled_servers],
            "enabled",
            False,
        )
        message, changed = check_or_write_text(
            codex_path, tomlkit.dumps(doc), check=check, dry_run=dry_run
        )
        results.append(message)
        drift_found = drift_found or changed

    # Whether a REFUSED Hermes write should also fire under `--check`:
    # decided YES. `--check` never writes either way, so refusing isn't
    # strictly necessary to prevent data loss here -- but `--check` exists
    # so an operator can learn about drift/blockers *before* attempting a
    # real write, and "a live gateway will clobber this on shutdown" is
    # exactly that kind of actionable, pre-write-discoverable fact. Reporting
    # it only during a real write attempt would mean the first time an
    # operator learns the gateway is blocking is when their write already
    # failed, which defeats the point of having a dry, inspectable `--check`
    # pass. So the liveness guard runs unconditionally, before the
    # check/dry_run branch, same as every other check in this block.
    for hermes_key in ("hermes_workspace", "hermes_user"):
        hermes_cfg = all_targets.get(hermes_key)
        if not (isinstance(hermes_cfg, dict) and hermes_cfg.get("config_path")):
            continue
        try:
            hermes_path = resolve_manifest_path(
                workspace_root, str(hermes_cfg["config_path"])
            )
        except SharedSurfaceError as exc:
            # A PLATFORM-SPECIFIC TARGET THAT CANNOT BE EXPRESSED ON THIS OS.
            #
            # `hermes_user` is `%LOCALAPPDATA%/hermes/config.yaml`, and POSIX
            # `os.path.expandvars` leaves `%VAR%` literal, so this raised on
            # Linux and macOS BEFORE the user-scope skip below could run --
            # taking an ordinary repo-scope materialization or `--check` down
            # with it while processing a Windows-only target.
            #
            # materialize_shared_hook_surface already solved exactly this and
            # says so in its own docstring; the guard loop here never got the
            # same treatment. Skipping keeps the surface refresh completable on
            # POSIX, and a target whose path cannot be resolved is a target
            # nothing can be guarding.
            print(
                f"[surface] {hermes_key}: skipping guard check -- path not "
                f"resolvable on this platform ({exc})"
            )
            continue

        # Guard check runs unconditionally, BEFORE the target_in_scope
        # write-gate below, and regardless of whether this target is about
        # to be scope-skipped. It is a read-only inspection -- it writes
        # nothing -- so gating it behind `--include-user-scope` would leave
        # exactly the hole that let a real `hooks_auto_accept` flip in the
        # user-scope (AppData) Hermes home go unnoticed. See
        # `guard_hermes_config` for the full rationale.
        guard_findings = guard_hermes_config(
            hermes_key, hermes_path, hermes_cfg.get("guarded_keys") or {}
        )
        if guard_findings:
            results.extend(guard_findings)
            drift_found = True

        if not mcp_on:
            continue
        if not target_in_scope(hermes_cfg, include_user_scope):
            results.append(
                f"SKIP  {hermes_key} (user scope; pass --include-user-scope)"
            )
            continue
        assert_repo_scope_stays_inside(
            hermes_key, hermes_cfg, hermes_path, workspace_root
        )
        if not hermes_path.exists():
            results.append(f"SKIP  {hermes_key} (no config at {hermes_path})")
            continue
        # A REFUSAL IS A RESULT, NOT A TRACEBACK.
        #
        # hermes_gateway_alive now raises rather than reporting an unreadable
        # gateway.pid as "no gateway" -- correct, because the caller writes on
        # that answer. But letting it escape here breaks the rule the block
        # below states in its own comment: an unusable file must become one
        # actionable line naming the path, not a raw traceback that discards
        # every result gathered so far and skips the downstream
        # sub-materializers. It also crashed `--check`, which must be
        # read-only and must survive anything it finds on disk.
        try:
            live_pid = hermes_gateway_alive(hermes_path.parent)
        except SharedSurfaceError as exc:
            results.append(f"REFUSED {hermes_key}: {exc}")
            drift_found = True
            continue
        if live_pid is not None:
            results.append(
                f"REFUSED {hermes_key}: gateway PID {live_pid} is live; "
                "stop it and re-run, or the config is clobbered on shutdown"
            )
            drift_found = True
            continue
        ruamel_yaml = require_module("ruamel.yaml", hermes_key)
        yaml_rt = ruamel_yaml.YAML()
        yaml_rt.preserve_quotes = True
        yaml_rt.indent(mapping=2, sequence=4, offset=2)
        yaml_rt.width = 4096
        # Same guard as the Codex block above: a malformed hand-edited
        # config, or `config_path` resolving to a directory (the `.exists()`
        # check above is True for a directory too), must become one
        # actionable refusal naming the path. Parser details can include
        # the raw config, so report the error type without its source excerpt.
        try:
            with hermes_path.open("r", encoding="utf-8") as handle:
                data = yaml_rt.load(handle)
        except Exception as exc:
            results.append(
                f"REFUSED {hermes_key} {hermes_path}: could not read/parse "
                f"Hermes config ({type(exc).__name__})"
            )
            drift_found = True
            continue
        hermes_name_map = hermes_cfg.get("name_map") or {}
        apply_hermes_mcp(
            data,
            shared_mcp,
            hermes_name_map,
            hermes_cfg.get("overrides") or {},
        )
        switch_off(
            data.get("mcp_servers"),
            [hermes_name_map.get(n, n) for n in disabled_servers],
            "enabled",
            False,
        )
        buffer = io.StringIO()
        yaml_rt.dump(data, buffer)
        message, changed = check_or_write_text(
            hermes_path, buffer.getvalue(), check=check, dry_run=dry_run
        )
        results.append(message)
        drift_found = drift_found or changed

    if "roster" in selected and DEFAULT_AI_ROSTER_MANIFEST_PATH.exists():
        roster_results, roster_drift = materialize_ai_roster_surface(
            workspace_root=workspace_root,
            manifest_path=DEFAULT_AI_ROSTER_MANIFEST_PATH,
            check=check,
            dry_run=dry_run,
        )
        results.extend(roster_results)
        drift_found = drift_found or roster_drift

    if "memory" in selected and DEFAULT_MEMORY_MANIFEST_PATH.exists():
        memory_results = materialize_memory_surface(
            workspace_root=workspace_root,
            manifest_path=DEFAULT_MEMORY_MANIFEST_PATH,
            output_dir=workspace_root / ".agent-surface" / "memory",
            check=check,
            dry_run=dry_run,
            include_user_scope=include_user_scope,
        )
        results.extend(memory_results)
        drift_found = drift_found or any(
            message.startswith(("WROTE", "PLAN  WRITE", "CHECK DRIFT"))
            for message in memory_results
        )

    if "context" in selected and DEFAULT_CONTEXT_MANIFEST_PATH.exists():
        context_results, context_drift = materialize_context_surface(
            workspace_root=workspace_root,
            manifest_path=DEFAULT_CONTEXT_MANIFEST_PATH,
            output_dir=workspace_root / ".agent-surface" / "context",
            check=check,
            dry_run=dry_run,
        )
        results.extend(context_results)
        drift_found = drift_found or context_drift

    if "hooks" in selected and DEFAULT_HOOK_MANIFEST_PATH.exists():
        hook_results, hook_drift = materialize_hook_surface(
            workspace_root=workspace_root,
            manifest_path=DEFAULT_HOOK_MANIFEST_PATH,
            output_dir=workspace_root / ".agent-surface" / "hooks",
            check=check,
            dry_run=dry_run,
            include_user_scope=include_user_scope,
        )
        results.extend(hook_results)
        drift_found = drift_found or hook_drift

    if "skills" in selected and DEFAULT_SKILL_MANIFEST_PATH.exists():
        skill_results, skill_drift = materialize_skill_surface(
            workspace_root=workspace_root,
            manifest_path=DEFAULT_SKILL_MANIFEST_PATH,
            output_dir=workspace_root / ".agent-surface" / "skills",
            check=check,
            dry_run=dry_run,
            # Forwarded, as it already is to the hook materializer six lines
            # above. Without it --include-user-scope updated the user-scoped MCP
            # and hook targets, silently skipped the manifest's user-scoped Codex
            # and Hermes SKILL directories, and exited successfully -- so the
            # command reported doing something it had only partly done.
            include_user_scope=include_user_scope,
        )
        results.extend(skill_results)
        drift_found = drift_found or skill_drift

    return results, drift_found


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Materialize the shared FLOSSI0ULLK agent surface into native configs",
    )
    parser.add_argument(
        "--workspace-root",
        type=Path,
        default=DEFAULT_WORKSPACE_ROOT,
        help=f"Workspace root containing .mcp.json (default: {DEFAULT_WORKSPACE_ROOT})",
    )
    parser.add_argument(
        "--manifest",
        type=Path,
        default=DEFAULT_MANIFEST_PATH,
        help=f"Shared manifest path (default: {DEFAULT_MANIFEST_PATH})",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print the write plan without changing files",
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="Exit non-zero if materialized files drift from the canonical source",
    )
    parser.add_argument(
        "--doctor",
        action="store_true",
        help="Read-only status report for shared surfaces, harness roster, agentmemory, heartbeat, and provenance",
    )
    parser.add_argument(
        "--include-user-scope",
        action="store_true",
        help=(
            "Also materialize user-scope targets (e.g. ~/.codex/config.toml, "
            "%%LOCALAPPDATA%%/hermes/config.yaml) that affect this machine "
            "beyond this repo. Repo-scope targets always run."
        ),
    )
    section_help = {
        "mcp": "MCP mirrors and native agent configs from the shared manifest",
        "context": "context pack and shared-context-surface.json",
        "roster": "shared-ai-roster-surface.json",
        "memory": "shared-agent-memory-surface.json",
        "hooks": "shared-hook-surface.json",
        "skills": "shared-skill-surface.json",
    }
    group = parser.add_argument_group(
        "sections",
        "Run only the named sections (combine freely). With none of these "
        "flags every section runs. Unselected sections print `SKIP  section`.",
    )
    for name in SECTIONS:
        group.add_argument(
            f"--{name}",
            dest=f"section_{name}",
            action="store_true",
            help=f"Run the {name} section: {section_help[name]}",
        )
    add_cli_flags(parser)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    apply_cli_flags(args)
    workspace_root = args.workspace_root.resolve()
    manifest_path = args.manifest.resolve()
    if args.doctor:
        report, exit_code = run_doctor(workspace_root, manifest_path)
        print(report, end="")
        return exit_code
    results, drift_found = materialize(
        workspace_root,
        manifest_path,
        check=args.check,
        dry_run=args.dry_run,
        include_user_scope=args.include_user_scope,
        sections=[name for name in SECTIONS if getattr(args, f"section_{name}")],
    )
    for line in results:
        print(line)
    for line in write_summary(results):
        print(line)
    # A refused write (a live-gateway-blocked Hermes target, or a Codex config
    # that could not be parsed)
    # is a failure to converge, not routine drift -- it must exit non-zero
    # regardless of --check/--dry-run, since orchestrators such as
    # refresh_agent_surfaces.py key their "ok"/"fail" summary off the
    # process exit code, not per-line text. Checked before the --check
    # drift branch below, and independent of it.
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
