"""Shared write guard for the FLOSS file materializers.

Every file a materializer manages (MCP configs, hook files, the context pack,
roster and memory projections) goes through `guarded()` instead of being
written directly. The guard keeps, per managed file, a copy of what the
materializer last wrote (the *baseline*), and compares three versions before
any write:

    base     what the materializer last wrote to the file
    current  what is on disk now
    desired  what the materializer would write now

and classifies the file:

    OK                 current already matches desired.
    new                the file does not exist; written.
    drift              current == base (nobody touched it); written.
    drift, edits kept  someone edited it, but the write keeps every edited
                       line; written, with a note.
    local edit         someone edited it and the desired output has not
                       changed since the last write; NOT written (`KEEP`).
    conflict           someone edited it and the write would drop or revert
                       an edited line; NOT written (`CONFLICT`).
    no baseline        there is no record of a previous write. A write that
                       only adds lines goes ahead; one that would change or
                       drop existing lines is refused until the operator
                       runs with `--adopt-baseline`, which records the file
                       as it is now as the baseline.

`--check` and `--dry-run` never write files or the ledger. With diffs enabled
(the CLI default) they print a unified diff of current vs desired under each
changed file, with secret-looking values masked.

The ledger lives in user scope (`~/.floss_agent/materializer-ledger/`, or
`$FLOSS_MATERIALIZER_LEDGER`), never in a repository: a baseline is a copy of
a config file, and some of those (Hermes, Grok, Codex) hold credentials.

The line comparison is a multiset comparison of normalized lines (stripped,
trailing comma removed), so a pure addition to a JSON object, which adds a
comma to the line before it, still counts as an addition. It does not look at
line order: a reorder is never reported as a conflict.

The skill materializer is not routed through this module: it already does
its own three-way check against `.flossi0ullk-managed.json` baselines.
"""

from __future__ import annotations

from collections import Counter
from datetime import datetime, timezone
import difflib
import hashlib
import json
import math
import os
from pathlib import Path
import re
from typing import Any

LEDGER_ENV = "FLOSS_MATERIALIZER_LEDGER"
DEFAULT_LEDGER_DIR = Path.home() / ".floss_agent" / "materializer-ledger"
MAX_DIFF_LINES = 120

_config: dict[str, Any] = {"adopt_baseline": False, "show_diff": False}


def configure(*, adopt_baseline: bool | None = None, show_diff: bool | None = None) -> None:
    """Set process-wide options. A CLI main calls this once from its flags."""
    if adopt_baseline is not None:
        _config["adopt_baseline"] = bool(adopt_baseline)
    if show_diff is not None:
        _config["show_diff"] = bool(show_diff)


def ledger_dir() -> Path:
    raw = os.environ.get(LEDGER_ENV)
    return Path(raw).expanduser() if raw else DEFAULT_LEDGER_DIR


def _key(path: Path) -> str:
    resolved = str(Path(path).expanduser().resolve())
    if os.name == "nt":
        resolved = resolved.lower()
    return hashlib.sha256(resolved.encode("utf-8")).hexdigest()


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def load_baseline(path: Path) -> str | None:
    entry = ledger_dir() / f"{_key(path)}.json"
    if not entry.is_file():
        return None
    try:
        data = json.loads(entry.read_text(encoding="utf-8"))
        content = data["content"]
        if not isinstance(content, str) or _sha(content) != data.get("sha256"):
            return None
        return content
    except (OSError, ValueError, KeyError, TypeError):
        return None


def record_baseline(path: Path, content: str) -> None:
    directory = ledger_dir()
    directory.mkdir(parents=True, exist_ok=True)
    entry = directory / f"{_key(path)}.json"
    payload = {
        "path": str(Path(path).expanduser().resolve()),
        "sha256": _sha(content),
        "recorded_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "content": content,
    }
    tmp = entry.with_suffix(".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(tmp, entry)


_UNPARSED = object()


def _parsed(path: Path, text: str) -> Any:
    """The data a structured file holds, or `_UNPARSED`.

    Only `.json`, `.toml`, `.yaml` and `.yml` are parsed; anything else, or a
    file that does not parse (a `.jsonc` with comments, a half-written file),
    is `_UNPARSED` and keeps the line comparison below.
    """
    suffix = Path(path).suffix.lower()
    try:
        if suffix == ".json":
            return json.loads(text)
        if suffix == ".toml":
            import tomllib

            return tomllib.loads(text)
        if suffix in (".yaml", ".yml"):
            import yaml

            return yaml.safe_load(text)
    except Exception:  # noqa: BLE001 -- unparseable means "compare as text"
        return _UNPARSED
    return _UNPARSED


def _same_meaning(path: Path, left: str | None, right: str | None) -> bool:
    """True when both texts parse to equal data: they differ in formatting only.

    A harness may re-save its own config in its own style (Hermes rewrote its
    config.yaml with long strings wrapped at ~80 columns, 2026-12-09). Line
    comparison read that as 65 hand edits and refused every write, and the next
    shutdown or regeneration would reformat it again. Equal data is not an edit.
    """
    if left is None or right is None:
        return False
    a = _parsed(path, left)
    if a is _UNPARSED:
        return False
    b = _parsed(path, right)
    return b is not _UNPARSED and a == b


_ABSENT = object()


def _edited_paths_lost(base: Any, current: Any, desired: Any, at: str = "") -> list[str]:
    """Key paths edited on disk (base -> current) whose edited value `desired` drops.

    A data-level three-way check for structured files: every value someone
    changed, added or removed since the last write must come through the write
    unchanged. Only key paths are reported, never values (they can be secrets).
    """
    if current == base:
        return []
    if isinstance(base, dict) and isinstance(current, dict) and isinstance(desired, dict):
        lost: list[str] = []
        for key in set(base) | set(current):
            b, c = base.get(key, _ABSENT), current.get(key, _ABSENT)
            if c == b:
                continue
            d = desired.get(key, _ABSENT)
            if c is _ABSENT or b is _ABSENT or not (isinstance(c, dict) and isinstance(b, dict)):
                if d != c:
                    lost.append(f"{at}/{key}")
            else:
                lost.extend(_edited_paths_lost(b, c, d if d is not _ABSENT else {}, f"{at}/{key}"))
        return lost
    return [] if desired == current else [at or "/"]


def _norm_lines(text: str) -> Counter[str]:
    return Counter(
        stripped
        for line in text.splitlines()
        if (stripped := line.strip().rstrip(","))
    )


_SECRET_KEY = re.compile(
    r"(?i)(token|secret|passw(or)?d|api[_-]?key|authorization|bearer|cookie|"
    r"credential|private[_-]?key|client[_-]?secret)"
)
# Token-like runs: 32+ characters with no path separator. Paths (which contain
# `/`, `\`, `.` or `:`) never match, so diffs of hook commands stay readable.
_SECRET_VALUE = re.compile(r"[A-Za-z0-9_\-+=]{32,}")
_KEY_VALUE = re.compile(r"""^(\s*["']?[^"':=]*["']?\s*[:=]\s*)(.+)$""")


def _entropy(text: str) -> float:
    counts = Counter(text)
    total = len(text)
    return -sum(n / total * math.log2(n / total) for n in counts.values())


def mask_line(line: str) -> str:
    """Hide values that look like credentials. Errs toward masking."""
    match = _KEY_VALUE.match(line)
    if match and _SECRET_KEY.search(match.group(1)):
        return f"{match.group(1)}<masked>"
    return _SECRET_VALUE.sub(
        lambda m: "<masked>" if _entropy(m.group(0)) >= 3.5 else m.group(0), line
    )


def render_diff(current: str, desired: str, path: Path) -> list[str]:
    diff = list(
        difflib.unified_diff(
            current.splitlines(),
            desired.splitlines(),
            fromfile=f"{path} (on disk)",
            tofile=f"{path} (would write)",
            lineterm="",
            n=1,
        )
    )
    shown = [f"      | {mask_line(line)}" for line in diff[:MAX_DIFF_LINES]]
    if len(diff) > MAX_DIFF_LINES:
        shown.append(f"      | ... {len(diff) - MAX_DIFF_LINES} more diff line(s)")
    return shown


def _join(head: str, notes: list[str], diff: list[str]) -> str:
    return "\n".join([head, *(f"      note: {n}" for n in notes), *diff])


def _existing_newline(path: Path) -> str | None:
    """The line ending an existing file uses, or None for a new file.

    Path.write_text translates "\\n" to the platform line ending, which turned
    an LF ~/.codex/config.toml into CRLF on Windows (2026-12-01). A write
    keeps the file's own line endings instead.
    """
    try:
        raw = path.read_bytes()
    except OSError:
        return None
    if b"\r\n" in raw:
        return "\r\n"
    if b"\n" in raw:
        return "\n"
    return None


def _write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    newline = _existing_newline(path)
    with path.open("w", encoding="utf-8", newline=newline) as handle:
        handle.write(content)
    record_baseline(path, content)


def guarded(
    path: Path,
    desired: str,
    changed: bool,
    *,
    check: bool,
    dry_run: bool,
) -> tuple[str, bool]:
    """Decide, report and (outside --check/--dry-run) perform one file write.

    `changed` is the caller's own verdict (semantic for JSON targets). The
    returned bool is the drift flag the callers already aggregate: True for a
    pending/performed write, a conflict or a refusal; False for OK and KEEP.
    The first line of the message keeps the historical `PREFIX path` shape;
    notes and the diff follow on indented lines.
    """
    path = Path(path)
    readonly = check or dry_run
    current: str | None = None
    if path.is_file():
        try:
            current = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            # Not text this materializer could have written: nothing to diff
            # or protect line by line, so it is rewritten (the callers already
            # treat an unreadable projection as drift).
            current = None

    if changed and _same_meaning(path, current, desired):
        # Same data, other formatting: nothing to write. Not rewriting is what
        # stops a harness's reformat and this materializer's output from
        # replacing each other on every run.
        changed = False

    if not changed:
        if not readonly and current is not None and load_baseline(path) != current:
            # On disk already equals the desired output (semantically):
            # that is what this materializer would have written.
            record_baseline(path, current)
        head = f"CHECK OK {path}" if check else (
            f"PLAN  KEEP {path}" if dry_run else f"OK    {path}"
        )
        return head, False

    pending = f"CHECK DRIFT {path}" if check else f"PLAN  WRITE {path}"
    show = readonly and _config["show_diff"] and current is not None
    diff = render_diff(current, desired, path) if show else []

    if current is None:
        if readonly:
            return pending, True
        _write(path, desired)
        return f"WROTE {path}", True

    base = load_baseline(path)
    notes: list[str] = []
    if base is None and _config["adopt_baseline"]:
        # The operator's explicit acceptance of the file as it is now.
        if not readonly:
            record_baseline(path, current)
        base = current

    cur_lines, new_lines = _norm_lines(current), _norm_lines(desired)
    write_removes = cur_lines - new_lines

    if base is None:
        if write_removes:
            count = sum(write_removes.values())
            reason = (
                f"no baseline recorded for this file and a write would change or "
                f"drop {count} existing line(s); review the diff in --check, then "
                "rerun with --adopt-baseline to accept it"
            )
            if readonly:
                return _join(pending, [reason], diff), True
            return f"REFUSED {path}: {reason}", True
        notes.append("no baseline recorded; this write only adds lines")
    elif _sha(current) != _sha(base) and _same_meaning(path, current, base):
        notes.append(
            "reformatted on disk since the last write, same content; not a hand edit"
        )
    elif _sha(current) != _sha(base):
        if _sha(desired) == _sha(base):
            return (
                _join(
                    f"KEEP  {path}: hand-edited since the last materializer write, "
                    "and the materializer output has not changed, so the edit stays",
                    [],
                    diff,
                ),
                False,
            )
        parsed = [_parsed(path, text) for text in (base, current, desired)]
        if all(p is not _UNPARSED for p in parsed):
            # Structured file with real edits: judge them by data, not by
            # lines, which a reformat would make all differ.
            lost = _edited_paths_lost(*parsed)
            if lost:
                return (
                    _join(
                        f"CONFLICT {path}: hand-edited since the last materializer write, "
                        f"and a write would drop or revert {len(lost)} edited value(s); "
                        "not written",
                        [f"edited keys involved: {', '.join(sorted(lost)[:5])}"],
                        diff,
                    ),
                    True,
                )
            notes.append(
                "hand-edited since the last write; this write keeps every edited line "
                "(compared by content: every edited value is kept)"
            )
            if readonly:
                return _join(pending, notes, diff), True
            _write(path, desired)
            return _join(f"WROTE {path}", notes, []), True
        base_lines = _norm_lines(base)
        user_added = cur_lines - base_lines
        user_removed = base_lines - cur_lines
        write_adds = new_lines - cur_lines
        clash = (user_added & write_removes) + (user_removed & write_adds)
        if clash:
            count = sum(clash.values())
            sample = ", ".join(mask_line(line)[:60] for line in list(clash)[:3])
            return (
                _join(
                    f"CONFLICT {path}: hand-edited since the last materializer write, "
                    f"and a write would drop or revert {count} edited line(s); "
                    "not written",
                    [f"edited lines involved: {sample}"],
                    diff,
                ),
                True,
            )
        notes.append("hand-edited since the last write; this write keeps every edited line")

    if readonly:
        return _join(pending, notes, diff), True
    _write(path, desired)
    return _join(f"WROTE {path}", notes, []), True


def add_cli_flags(parser: Any) -> None:
    """Flags every materializer CLI shares."""
    group = parser.add_argument_group(
        "write guard",
        "Hand edits to managed files are kept or refused, never silently "
        "overwritten; see surface_write_guard.py.",
    )
    group.add_argument(
        "--adopt-baseline",
        action="store_true",
        help=(
            "For a managed file with no recorded baseline, record the file as it "
            "is on disk now as the baseline, so this run may change it. Review "
            "the --check diff first."
        ),
    )
    group.add_argument(
        "--no-diff",
        action="store_true",
        help="Do not print diffs under changed files in --check/--dry-run",
    )


def apply_cli_flags(args: Any) -> None:
    configure(
        adopt_baseline=getattr(args, "adopt_baseline", False),
        show_diff=not getattr(args, "no_diff", False),
    )


def guard_failed(messages: list[str]) -> bool:
    """A conflict or a refusal is a failure to converge: exit non-zero."""
    return any(m.startswith(("CONFLICT", "REFUSED")) for m in messages)
