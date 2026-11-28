"""Materialize FLOSSI0ULLK shared agent memory.

Canonical source of truth:
  - `FLOSS/shared-agent-memory-surface.json`
  - `FLOSS/docs/agent-memory/{feedback,user,project,reference}/*.md`

Generated artifacts:
  - `.agent-surface/memory/memory-registry.json`
  - `.agent-surface/memory/AGENT_MEMORY.md`
  - `FLOSS/docs/agent-memory/MEMORY.md`
  - configured agent-native projections, currently Claude memory files
"""

from __future__ import annotations

import argparse
import json
import re
from dataclasses import dataclass
from datetime import datetime, timezone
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

import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent
WORKSPACE_ROOT = REPO_ROOT.parent
DEFAULT_MANIFEST_PATH = REPO_ROOT / "shared-agent-memory-surface.json"
DEFAULT_OUTPUT_DIR = WORKSPACE_ROOT / ".agent-surface" / "memory"
MEMORY_TYPES = {"feedback", "user", "project", "reference"}


class AgentMemoryError(Exception):
    """Raised for manifest, canonical memory, or projection errors."""


@dataclass
class ImportedMemory:
    path: Path
    memory_id: str
    memory_type: str


@dataclass
class MemoryEntry:
    memory_id: str
    memory_type: str
    status: str
    title: str
    path: Path
    relative_path: str
    applies_to: list[str]
    body: str

    @property
    def projection_filename(self) -> str:
        slug = self.memory_id.removeprefix(f"{self.memory_type}-")
        return f"{self.memory_type}_{slug.replace('-', '_')}.md"


def utc_date() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


def load_json(path: Path) -> dict[str, Any]:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise AgentMemoryError(f"Missing manifest: {path}") from exc
    # ValueError, not only JSONDecodeError: invalid UTF-8 and an integer past
    # the digit limit raise other ValueErrors, and deep nesting raises
    # RecursionError.
    except (ValueError, RecursionError) as exc:
        raise AgentMemoryError(f"Invalid JSON in {path}: {exc}") from exc
    if not isinstance(payload, dict):
        raise AgentMemoryError(f"Expected JSON object in {path}")
    return payload


def normalized_json(payload: dict[str, Any]) -> str:
    return json.dumps(
        payload, sort_keys=True, ensure_ascii=False, separators=(",", ":")
    )


def slugify(text: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9]+", "-", text.lower()).strip("-")
    return cleaned or "memory"


def split_legacy_name(path: Path) -> tuple[str, str]:
    stem = path.stem
    if "_" not in stem:
        return "project", slugify(stem)
    prefix, rest = stem.split("_", 1)
    if prefix not in MEMORY_TYPES:
        return "project", slugify(stem)
    return prefix, slugify(rest)


def extract_title(body: str, fallback: str) -> str:
    for line in body.splitlines():
        stripped = line.strip()
        if stripped.startswith("#"):
            title = stripped.lstrip("#").strip()
            if title:
                return title
    return fallback.replace("-", " ").title()


def split_optional_frontmatter(text: str) -> tuple[dict[str, Any], str]:
    if not text.startswith("---\n"):
        return {}, text
    parts = text.split("---\n", 2)
    if len(parts) < 3:
        return {}, text
    raw_metadata = parts[1]
    body = parts[2].lstrip("\n")
    try:
        metadata = yaml.safe_load(raw_metadata) or {}
    except yaml.YAMLError:
        metadata = {}
        for line in raw_metadata.splitlines():
            if ":" not in line:
                continue
            key, value = line.split(":", 1)
            key = key.strip()
            if key in {"name", "title", "description", "type", "originSessionId"}:
                metadata[key] = value.strip()
    if not isinstance(metadata, dict):
        metadata = {}
    return metadata, body


def frontmatter_for_import(
    memory_id: str,
    memory_type: str,
    legacy_filename: str,
    legacy_metadata: dict[str, Any],
) -> str:
    metadata: dict[str, Any] = {
        "id": memory_id,
        "type": memory_type,
        "created": utc_date(),
        "status": "active",
        "applies_to": ["any-agent"],
        "source": "legacy_claude_memory",
        "legacy_filename": legacy_filename,
    }
    title = legacy_metadata.get("name") or legacy_metadata.get("title")
    if isinstance(title, str) and title.strip():
        metadata["title"] = title.strip()
    description = legacy_metadata.get("description")
    if isinstance(description, str) and description.strip():
        metadata["legacy_description"] = description.strip()
    origin_session_id = legacy_metadata.get("originSessionId") or legacy_metadata.get(
        "origin_session_id"
    )
    if isinstance(origin_session_id, str) and origin_session_id.strip():
        metadata["origin_session_id"] = origin_session_id.strip()
    return (
        "---\n"
        + yaml.safe_dump(metadata, sort_keys=False, allow_unicode=True)
        + "---\n\n"
    )


def import_legacy_claude_memory(
    legacy_dir: Path, canonical_root: Path, *, dry_run: bool = False
) -> list[ImportedMemory]:
    """Import existing Claude memory files into the canonical memory tree.

    With `dry_run` (main() passes it for both --check and --dry-run) nothing is
    written; the returned entries name the files an import would create.
    """
    if not legacy_dir.exists():
        raise AgentMemoryError(f"Legacy Claude memory dir not found: {legacy_dir}")

    imported: list[ImportedMemory] = []
    for source in sorted(legacy_dir.glob("*.md")):
        if source.name == "MEMORY.md":
            continue
        memory_type, slug = split_legacy_name(source)
        memory_id = f"{memory_type}-{slug}"
        dest = canonical_root / memory_type / f"{slug}.md"
        legacy_metadata, body = split_optional_frontmatter(
            source.read_text(encoding="utf-8")
        )
        if dry_run:
            imported.append(ImportedMemory(dest, memory_id, memory_type))
            continue
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(
            frontmatter_for_import(
                memory_id,
                memory_type,
                source.name,
                legacy_metadata,
            )
            + body,
            encoding="utf-8",
        )
        imported.append(ImportedMemory(dest, memory_id, memory_type))
    return imported


def split_frontmatter(text: str, path: Path) -> tuple[dict[str, Any], str]:
    if not text.startswith("---\n"):
        raise AgentMemoryError(f"Missing YAML frontmatter: {path}")
    parts = text.split("---\n", 2)
    if len(parts) < 3:
        raise AgentMemoryError(f"Unclosed YAML frontmatter: {path}")
    try:
        metadata = yaml.safe_load(parts[1]) or {}
    except yaml.YAMLError as exc:
        raise AgentMemoryError(f"Invalid YAML frontmatter in {path}: {exc}") from exc
    if not isinstance(metadata, dict):
        raise AgentMemoryError(f"Frontmatter must be a mapping: {path}")
    return metadata, parts[2].lstrip("\n")


def collect_memory_entries(
    workspace_root: Path, canonical_root: Path
) -> list[MemoryEntry]:
    """Validate every memory file, then fail on all of them at once.

    Raising on the first bad file cost three days in 2026-08-29..09-01: one
    file added without frontmatter stopped the whole 62-memory projection, and
    the error named that one file, so it read as one file's problem rather than
    as a dead surface. Failing closed is right; failing closed silently about
    everything after the first problem is not.
    """
    entries: list[MemoryEntry] = []
    problems: list[str] = []
    examined = 0
    if not canonical_root.exists():
        return entries
    for path in sorted(canonical_root.glob("*/*.md")):
        if path.parent.name not in MEMORY_TYPES:
            continue
        examined += 1
        try:
            entries.append(_memory_entry(workspace_root, path))
        except AgentMemoryError as exc:
            problems.append(str(exc))
    if problems:
        raise AgentMemoryError(
            f"rejected {len(problems)} of {examined} memory file(s):\n"
            + "\n".join(f"  - {problem}" for problem in problems)
        )
    return entries


def _memory_entry(workspace_root: Path, path: Path) -> MemoryEntry:
    metadata, body = split_frontmatter(path.read_text(encoding="utf-8"), path)
    memory_type = str(metadata.get("type") or path.parent.name)
    if memory_type not in MEMORY_TYPES:
        raise AgentMemoryError(f"Invalid memory type {memory_type!r} in {path}")
    memory_id = str(metadata.get("id") or f"{memory_type}-{path.stem}")
    applies_to = metadata.get("applies_to", ["any-agent"])
    if isinstance(applies_to, str):
        applies_to = [applies_to]
    if not isinstance(applies_to, list):
        raise AgentMemoryError(f"`applies_to` must be a list in {path}")
    metadata_title = metadata.get("title")
    if isinstance(metadata_title, str) and metadata_title.strip():
        title = metadata_title.strip()
    else:
        title = extract_title(body, path.stem)
    return MemoryEntry(
        memory_id=memory_id,
        memory_type=memory_type,
        status=str(metadata.get("status", "active")),
        title=title,
        path=path,
        relative_path=path.relative_to(workspace_root).as_posix(),
        applies_to=[str(item) for item in applies_to],
        body=body,
    )


def build_registry(
    manifest: dict[str, Any], workspace_root: Path, entries: list[MemoryEntry]
) -> dict[str, Any]:
    return {
        "manifest_version": manifest.get("manifest_version", "?"),
        "workspace_id": manifest.get("workspace_id", "workspace"),
        "workspace_name": manifest.get("workspace_name", "workspace"),
        "canonical_root": manifest.get("canonical_root", "FLOSS/docs/agent-memory"),
        "rules": manifest.get("rules", []),
        "entries": [
            {
                "id": entry.memory_id,
                "type": entry.memory_type,
                "status": entry.status,
                "title": entry.title,
                "path": entry.relative_path,
                "applies_to": entry.applies_to,
            }
            for entry in entries
        ],
        "targets": manifest.get("targets", {}),
    }


def build_shared_index(entries: list[MemoryEntry]) -> str:
    lines = [
        "# Shared Agent Memory",
        "",
        "Canonical source: `FLOSS/docs/agent-memory/`",
        "Generated projection: `.agent-surface/memory/AGENT_MEMORY.md`",
        "",
    ]
    for memory_type in ("feedback", "user", "project", "reference"):
        typed = [entry for entry in entries if entry.memory_type == memory_type]
        if not typed:
            continue
        lines.extend([f"## {memory_type.title()}", ""])
        for entry in typed:
            gist = first_sentence(entry.body)
            suffix = f" — {gist}" if gist else ""
            lines.append(f"- `{entry.memory_id}`: {entry.title}{suffix}")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


_SENTENCE_END = re.compile(r"(?<=[.!?])\s")
_INDEX_GIST_MAX_CHARS = 400


def first_sentence(body: str) -> str:
    """One COMPLETE sentence of an entry's body, for the index line.

    This used to take the first physical LINE. The canonical memory files are
    hard-wrapped at ~80 columns, so that produced index entries ending
    mid-sentence -- "does not gate on the full pytest suite," -- which is worse
    than no gist at all: it reads as the whole rule while omitting the half that
    carries the reason.

    The first paragraph is unwrapped, then cut at the first sentence boundary.
    A first paragraph that is one very long sentence is capped, and only then
    does an ellipsis appear -- so an ellipsis in the index always means
    "genuinely longer", never "the author happened to wrap here".
    """
    paragraph: list[str] = []
    for line in body.splitlines():
        stripped = line.strip()
        if not stripped:
            if paragraph:
                break
            continue
        if stripped.startswith("#"):
            if paragraph:
                break
            continue
        paragraph.append(stripped)
    if not paragraph:
        return ""

    text = " ".join(paragraph)
    match = _SENTENCE_END.search(text)
    if match:
        sentence = text[: match.start()].strip()
    else:
        sentence = text.strip()
    if len(sentence) > _INDEX_GIST_MAX_CHARS:
        sentence = sentence[:_INDEX_GIST_MAX_CHARS].rstrip() + "…"
    return sentence


def build_claude_memory_index(entries: list[MemoryEntry]) -> str:
    lines = [
        "# Claude Memory Index",
        "",
        "Generated from `FLOSS/docs/agent-memory/`. Do not hand-edit this projection.",
        "Rewritten by `materialize_shared_agent_memory.py --include-user-scope`: "
        "hand-added lines are dropped. Add a memory under `FLOSS/docs/agent-memory/` instead.",
        "",
    ]
    for entry in entries:
        lines.append(f"- `{entry.memory_id}` -> `{entry.projection_filename}`")
    return "\n".join(lines).rstrip() + "\n"


def build_claude_memory_file(entry: MemoryEntry) -> str:
    return "\n".join(
        [
            "---",
            f"id: {entry.memory_id}",
            f"type: {entry.memory_type}",
            f"status: {entry.status}",
            "source: FLOSS/docs/agent-memory",
            "---",
            "",
            entry.body.rstrip(),
            "",
        ]
    )


def check_or_write_text(
    path: Path, content: str, *, check: bool, dry_run: bool
) -> tuple[str, bool]:
    changed = True
    if path.exists():
        changed = path.read_text(encoding="utf-8") != content
    return guarded(path, content, changed, check=check, dry_run=dry_run)


def check_or_write_json(
    path: Path, payload: dict[str, Any], *, check: bool, dry_run: bool
) -> tuple[str, bool]:
    content = json.dumps(payload, indent=2, ensure_ascii=False) + "\n"
    changed = True
    if path.exists():
        try:
            changed = normalized_json(load_json(path)) != normalized_json(payload)
        except AgentMemoryError:
            changed = True
    return guarded(path, content, changed, check=check, dry_run=dry_run)


def resolve_path(workspace_root: Path, raw_path: str) -> Path:
    path = Path(raw_path).expanduser()
    if path.is_absolute():
        return path
    return (workspace_root / path).resolve()


def _is_inside(path: Path, root: Path) -> bool:
    try:
        path.resolve().relative_to(root.resolve())
    except ValueError:
        return False
    return True


def lines_a_write_would_drop(path: Path, new_content: str) -> list[str]:
    """Index lines present on disk that the regenerated content would drop."""
    if not path.exists():
        return []
    keep = set(new_content.splitlines())
    return [
        line
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip() and line not in keep
    ]


def write_summary(messages: list[str]) -> list[str]:
    """Trailing list of every file this run would write (or wrote).

    A summary block at the end survives an operator who only reads the tail
    of the output, which is how the 2026-11-20 out-of-repo write went unseen.
    """
    # A message may carry indented note/diff lines (surface_write_guard);
    # the summary lists only each message's first line.
    messages = [m.split("\n", 1)[0] for m in messages]
    pending = [m.split(None, 2)[2] for m in messages if m.startswith("CHECK DRIFT")]
    pending += [m.split(None, 2)[2] for m in messages if m.startswith("PLAN  WRITE")]
    wrote = [m.split(None, 1)[1] for m in messages if m.startswith("WROTE")]
    lines: list[str] = []
    if pending or not wrote:
        lines.append(f"WOULD WRITE {len(pending)}:")
        lines.extend(f"  {path}" for path in pending)
    if wrote:
        lines.append(f"WROTE {len(wrote)}:")
        lines.extend(f"  {path}" for path in wrote)
    skipped = [m for m in messages if m.startswith(("SKIP", "WARN", "REFUSED", "KEEP", "FAILED", "CONFLICT", "UNSUPPORTED", "PENDING", "UPDATE_DEFERRED", "PRUNE_DEFERRED", "RESTORE_DEFERRED"))]
    if skipped:
        lines.append(f"NOT WRITTEN / WARNINGS {len(skipped)}:")
        lines.extend(f"  {m}" for m in skipped)
    return lines


def materialize(
    *,
    workspace_root: Path,
    manifest_path: Path,
    output_dir: Path,
    check: bool,
    dry_run: bool,
    include_user_scope: bool = False,
) -> list[str]:
    manifest = load_json(manifest_path)
    canonical_raw = manifest.get("canonical_root", "FLOSS/docs/agent-memory")
    if not isinstance(canonical_raw, str):
        raise AgentMemoryError("Manifest `canonical_root` must be a string")
    canonical_root = resolve_path(workspace_root, canonical_raw)
    entries = collect_memory_entries(workspace_root, canonical_root)
    registry = build_registry(manifest, workspace_root, entries)

    messages: list[str] = []
    writers = [
        check_or_write_json(
            output_dir / "memory-registry.json",
            registry,
            check=check,
            dry_run=dry_run,
        ),
        check_or_write_text(
            output_dir / "AGENT_MEMORY.md",
            build_shared_index(entries),
            check=check,
            dry_run=dry_run,
        ),
        check_or_write_text(
            canonical_root / "MEMORY.md",
            build_shared_index(entries),
            check=check,
            dry_run=dry_run,
        ),
        check_or_write_text(
            canonical_root / "CHATGPT_MEMORY_EXPORT.md",
            build_shared_index(entries),
            check=check,
            dry_run=dry_run,
        ),
    ]
    messages.extend(message for message, _changed in writers)

    targets = manifest.get("targets", {})
    if not isinstance(targets, dict):
        raise AgentMemoryError("Manifest `targets` must be an object")
    claude_cfg = targets.get("claude", {})
    if isinstance(claude_cfg, dict) and claude_cfg.get("enabled"):
        memory_dir_raw = claude_cfg.get("memory_dir")
        if not isinstance(memory_dir_raw, str) or not memory_dir_raw.strip():
            raise AgentMemoryError("Claude target requires `memory_dir`")
        memory_dir = resolve_path(workspace_root, memory_dir_raw)
        scope = str(claude_cfg.get("scope", "repo"))
        if scope not in {"repo", "user"}:
            raise AgentMemoryError(
                f"Claude target `scope` must be 'repo' or 'user', got {scope!r}"
            )
        if scope == "repo" and not _is_inside(memory_dir, workspace_root):
            raise AgentMemoryError(
                f"Claude target declares scope 'repo' but memory_dir resolves to "
                f"{memory_dir}, outside {workspace_root}. Writing outside the "
                "workspace is user scope: declare `\"scope\": \"user\"` and pass "
                "--include-user-scope."
            )
        if scope == "user" and not include_user_scope:
            messages.append(
                f"SKIP  claude memory {memory_dir} (user scope; pass --include-user-scope)"
            )
            return messages
        index_path = memory_dir / "MEMORY.md"
        index_content = build_claude_memory_index(entries)
        dropped = lines_a_write_would_drop(index_path, index_content)
        if dropped:
            messages.append(
                f"WARN  {index_path}: a write drops {len(dropped)} line(s) not "
                "generated from FLOSS/docs/agent-memory/: " + " | ".join(dropped)
            )
        message, _changed = check_or_write_text(
            index_path,
            index_content,
            check=check,
            dry_run=dry_run,
        )
        messages.append(message)
        for entry in entries:
            message, _changed = check_or_write_text(
                memory_dir / entry.projection_filename,
                build_claude_memory_file(entry),
                check=check,
                dry_run=dry_run,
            )
            messages.append(message)

    return messages


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Materialize shared agent memory")
    parser.add_argument("--workspace-root", type=Path, default=WORKSPACE_ROOT)
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST_PATH)
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=None,
        help="default: <workspace-root>/.agent-surface/memory",
    )
    parser.add_argument("--import-claude-dir", type=Path)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--check", action="store_true")
    parser.add_argument(
        "--include-user-scope",
        action="store_true",
        help=(
            'also write targets declaring `"scope": "user"`, which live outside '
            "the workspace (the Claude memory dir under ~/.claude/projects/)"
        ),
    )
    add_cli_flags(parser)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    apply_cli_flags(args)
    workspace_root = args.workspace_root.resolve()
    manifest_path = args.manifest
    if not manifest_path.is_absolute():
        manifest_path = (workspace_root / manifest_path).resolve()
    # Derived from --workspace-root, not from this script's location, so a run
    # against a disposable workspace copy cannot write the real workspace.
    output_dir = args.output_dir or Path(".agent-surface") / "memory"
    if not output_dir.is_absolute():
        output_dir = (workspace_root / output_dir).resolve()

    if args.import_claude_dir:
        manifest = load_json(manifest_path)
        canonical_root = resolve_path(
            workspace_root,
            str(manifest.get("canonical_root", "FLOSS/docs/agent-memory")),
        )
        no_write = args.check or args.dry_run
        imported = import_legacy_claude_memory(
            legacy_dir=args.import_claude_dir.resolve(),
            canonical_root=canonical_root,
            dry_run=no_write,
        )
        for entry in imported:
            print(f"{'PLAN  IMPORT' if no_write else 'IMPORTED'} {entry.path}")

    messages = materialize(
        workspace_root=workspace_root,
        manifest_path=manifest_path,
        output_dir=output_dir,
        check=args.check,
        dry_run=args.dry_run,
        include_user_scope=args.include_user_scope,
    )
    for message in messages:
        print(message)
    for line in write_summary(messages):
        print(line)
    if guard_failed(messages):
        return 1
    if args.check and any(m.startswith("CHECK DRIFT") for m in messages):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
