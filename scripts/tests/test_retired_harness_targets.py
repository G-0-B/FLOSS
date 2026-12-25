"""Retired harnesses have no target in any shipped surface manifest.

Gemini CLI and Mistral Vibe were retired on 2026-11-22. A manifest target
for either keeps writing their config files (`.gemini/settings.json`,
`.gemini/skills/`, `.vibe/`, `vibe-floss.ps1`, `.agent-surface/VIBE_STARTUP.md`)
on every refresh, so a retired harness never actually stops being fed.

Antigravity stores its configs under `~/.gemini/` too, so the check is on
target KEYS, not on paths: the `antigravity` targets must survive.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]

RETIRED = ("gemini", "vibe")
MANIFESTS = (
    "shared-agent-surface.json",
    "shared-skill-surface.json",
    "shared-hook-surface.json",
    "shared-agent-memory-surface.json",
)


def targets(name: str) -> dict:
    return json.loads((ROOT / name).read_text(encoding="utf-8"))["targets"]


@pytest.mark.parametrize("manifest", MANIFESTS)
def test_no_retired_harness_target(manifest):
    assert not set(RETIRED) & set(targets(manifest))


def test_agent_surface_drops_the_vibe_startup_pointer():
    data = json.loads((ROOT / "shared-agent-surface.json").read_text(encoding="utf-8"))
    assert ".agent-surface/VIBE_STARTUP.md" not in data["context_pointers"]


def test_antigravity_targets_are_kept():
    assert "antigravity" in targets("shared-agent-surface.json")
    assert "antigravity" in targets("shared-hook-surface.json")


# Files released on 2026-12-07 (List A: root 1e2eb4b, FLOSS 40d7db8). A manifest that
# still names one crashes the context and agent-surface steps ("Missing context view
# source") or lists it as "(missing)" in generated packets.
RELEASED = ("AGENTMEMORY.md", "GEMINI.md", "AGENTIC_OPERATING_MODEL.md", "VIBE_STARTUP.md")


@pytest.mark.parametrize("manifest", sorted(p.name for p in ROOT.glob("shared-*.json")))
def test_no_manifest_names_a_released_file(manifest):
    text = (ROOT / manifest).read_text(encoding="utf-8")
    assert not [name for name in RELEASED if name in text]
