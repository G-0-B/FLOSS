"""The context-surface manifest loader and input `except json.JSONDecodeError`
did not cover.

Invalid UTF-8 (UnicodeDecodeError from read_text), an integer past CPython's
4300-digit limit (a plain ValueError) and nesting past the recursion limit
(RecursionError) escaped load_manifest instead of becoming the module's
ContextSurfaceError. 5df214c closed the same gap in the agent-surface and
skill materializers. Non-object JSON was already refused; it is here as a
guard.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest

FLOSS_ROOT = Path(__file__).resolve().parents[2]


def load_context_module():
    script_path = FLOSS_ROOT / "scripts" / "materialize_shared_context_surface.py"
    spec = importlib.util.spec_from_file_location("shared_context_surface", script_path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules["shared_context_surface"] = module
    spec.loader.exec_module(module)
    return module


_BAD_JSON = [
    b"\xff\xfe not utf-8",
    b'{"n": ' + b"9" * 5000 + b"}",
    b"[" * 100_000 + b"]" * 100_000,
    b"[]",
    b"null",
    b'"a string"',
]
_BAD_JSON_IDS = [
    "invalid-utf8",
    "integer-past-the-digit-limit",
    "nesting-past-the-recursion-limit",
    "list",
    "null",
    "string",
]


@pytest.mark.parametrize("payload", _BAD_JSON, ids=_BAD_JSON_IDS)
def test_an_unreadable_manifest_is_a_context_surface_error(tmp_path, payload):
    module = load_context_module()
    path = tmp_path / "shared-context-surface.json"
    path.write_bytes(payload)

    with pytest.raises(module.ContextSurfaceError):
        module.load_manifest(path)
