"""Normalize room-root-relative file paths to posix form, and compare them."""

from __future__ import annotations

from os.path import normcase
from pathlib import Path, PurePosixPath


class PathEscape(ValueError):
    """Path is empty or escapes the room root."""


def same_file_key(path: str) -> str:
    """What two normalized paths are compared by. Never shown and never logged.

    Windows ignores case, but resolve() can only correct the capitals of a file
    that exists. normcase() folds case there and changes nothing elsewhere.
    """
    return normcase(path)


def normalize_path(root: Path, path: str) -> str:
    if not isinstance(path, str) or not path.strip():
        raise PathEscape("empty path")
    root_resolved = root.resolve()
    # A backslash is a separator here on every platform, as it already is on
    # Windows. On POSIX it is otherwise an ordinary filename character, which
    # made `a\b.py` and `a/b.py` two claim keys for one file.
    raw = Path(path.strip().replace("\\", "/"))
    candidate = raw if raw.is_absolute() else (root_resolved / raw)
    resolved = candidate.resolve()
    try:
        relative = resolved.relative_to(root_resolved)
    except ValueError as exc:
        raise PathEscape(f"path escapes room root: {path}") from exc
    key = PurePosixPath(*relative.parts).as_posix()
    if key in {"", "."}:
        raise PathEscape("path resolves to room root")
    return key
