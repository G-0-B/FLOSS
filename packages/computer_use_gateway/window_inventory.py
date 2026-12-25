"""Observe-only HWND inventory. No SendInput. No focus steal."""

from __future__ import annotations

import ctypes
import sys
from ctypes import wintypes
from typing import Any

_MAX_WINDOWS = 80
_MAX_TITLE = 256


def _visible_windows() -> list[dict[str, Any]]:
    # Loaded here, so that other systems can import this module.
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    nodes: list[dict[str, Any]] = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def _enum(hwnd: int, _lparam: int) -> bool:
        if len(nodes) >= _MAX_WINDOWS:
            return False
        if not user32.IsWindowVisible(hwnd):
            return True
        buf = ctypes.create_unicode_buffer(_MAX_TITLE)
        user32.GetWindowTextW(hwnd, buf, _MAX_TITLE)
        title = buf.value.strip()
        if not title:
            return True
        nodes.append(
            {
                "hwnd": int(hwnd),
                "name": title,
                "role": "window",
            }
        )
        return True

    # Zero means failure, or that _enum stopped at the limit.
    if not user32.EnumWindows(_enum, 0) and len(nodes) < _MAX_WINDOWS:
        raise ctypes.WinError(ctypes.get_last_error())
    return nodes


def snapshot_backend(**_: Any) -> dict[str, Any]:
    """Foreground-agnostic visible window list. Observe only."""
    if sys.platform != "win32":
        return {
            "error": "window inventory needs Windows",
            "actuator": "none",
            "nodes": [],
        }
    try:
        nodes = _visible_windows()
    except OSError as exc:
        return {"error": f"window inventory failed: {exc}", "actuator": "none", "nodes": []}
    return {
        "surface": "desktop",
        "kind": "hwnd-inventory",
        "actuator": "none",
        "nodes": nodes,
    }
