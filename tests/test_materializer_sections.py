"""Per-section selection for materialize_shared_agent_surface.py.

`--mcp`, `--context`, `--roster`, `--memory`, `--hooks`, `--skills` each run
one section; with none of them every section runs. Added 2026-11-27 so the
AD4M MCP server could be projected without also running the memory, roster,
context and skill writes (open item 51).

Run from repo root:  python -m pytest FLOSS/tests/test_materializer_sections.py -v
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

SCRIPTS_DIR = Path(__file__).resolve().parents[1] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import materialize_shared_agent_surface as mas  # noqa: E402


DOWNSTREAM = {
    # section: (manifest-path attribute, sub-materializer attribute, return value)
    "roster": ("DEFAULT_AI_ROSTER_MANIFEST_PATH", "materialize_ai_roster_surface", ([], False)),
    "memory": ("DEFAULT_MEMORY_MANIFEST_PATH", "materialize_memory_surface", []),
    "context": ("DEFAULT_CONTEXT_MANIFEST_PATH", "materialize_context_surface", ([], False)),
    "hooks": ("DEFAULT_HOOK_MANIFEST_PATH", "materialize_hook_surface", ([], False)),
    "skills": ("DEFAULT_SKILL_MANIFEST_PATH", "materialize_skill_surface", ([], False)),
}


@pytest.fixture
def workspace(tmp_path, monkeypatch):
    """A synthetic workspace whose downstream manifests EXIST, with every
    sub-materializer replaced by a recorder, so a skipped section is proven
    skipped by selection rather than by a missing manifest."""
    calls: list[str] = []
    for section, (path_attr, func_attr, ret) in DOWNSTREAM.items():
        manifest = tmp_path / f"{section}-manifest.json"
        manifest.write_text("{}", encoding="utf-8")
        monkeypatch.setattr(mas, path_attr, manifest)

        def recorder(*_args, _section=section, _ret=ret, **_kwargs):
            calls.append(_section)
            return _ret

        monkeypatch.setattr(mas, func_attr, recorder)

    manifest_path = tmp_path / "shared-agent-surface.json"
    manifest_path.write_text(
        json.dumps(
            {
                "manifest_version": "0.2.0",
                "workspace_id": "test",
                "workspace_name": "Test",
                "mcp_source": ".mcp.json",
                "mcp_mirrors": ["mirror/.mcp.json"],
                "context_pack_path": "pack/CONTEXT_POINTERS.md",
                "targets": {
                    "gemini": {"scope": "repo", "settings_path": "gem/settings.json"}
                },
            }
        ),
        encoding="utf-8",
    )
    (tmp_path / ".mcp.json").write_text(
        json.dumps({"mcpServers": {"agentmemory": {"command": "januscope", "args": []}}}),
        encoding="utf-8",
    )
    return tmp_path, manifest_path, calls


def _run(workspace, sections):
    root, manifest_path, calls = workspace
    results, drift = mas.materialize(
        root, manifest_path, check=False, dry_run=False, sections=sections
    )
    return root, results, drift, calls


def test_no_selection_runs_every_section(workspace):
    root, results, _drift, calls = _run(workspace, None)
    assert calls == ["roster", "memory", "context", "hooks", "skills"]
    assert (root / "mirror" / ".mcp.json").exists()
    assert (root / "gem" / "settings.json").exists()
    assert (root / "pack" / "CONTEXT_POINTERS.md").exists()
    assert not [r for r in results if r.startswith("SKIP  section")]


def test_mcp_only_writes_mcp_targets_and_nothing_downstream(workspace):
    root, results, _drift, calls = _run(workspace, ["mcp"])
    assert calls == []
    assert (root / "mirror" / ".mcp.json").exists()
    assert (root / "gem" / "settings.json").exists()
    assert not (root / "pack" / "CONTEXT_POINTERS.md").exists()
    skipped = {r for r in results if r.startswith("SKIP  section")}
    assert skipped == {
        f"SKIP  section {name} (not selected)"
        for name in ("context", "roster", "memory", "hooks", "skills")
    }


def test_hooks_only_leaves_every_mcp_target_alone(workspace):
    root, results, _drift, calls = _run(workspace, ["hooks"])
    assert calls == ["hooks"]
    assert not (root / "mirror" / ".mcp.json").exists()
    assert not (root / "gem" / "settings.json").exists()
    assert "SKIP  section mcp (not selected)" in results


def test_context_selection_covers_the_context_pack(workspace):
    root, _results, _drift, calls = _run(workspace, ["context"])
    assert calls == ["context"]
    assert (root / "pack" / "CONTEXT_POINTERS.md").exists()
    assert not (root / "gem" / "settings.json").exists()


def test_sections_combine(workspace):
    _root, _results, _drift, calls = _run(workspace, ["memory", "skills"])
    assert calls == ["memory", "skills"]


def test_unknown_section_is_refused_before_anything_runs(workspace):
    root, manifest_path, calls = workspace
    with pytest.raises(mas.SharedSurfaceError, match="Unknown materializer section"):
        mas.materialize(root, manifest_path, check=False, dry_run=False, sections=["hook"])
    assert calls == []
    assert not (root / "mirror" / ".mcp.json").exists()


def test_hermes_guard_still_runs_when_mcp_is_not_selected(workspace, monkeypatch):
    """The guard is read-only and watches `hooks_auto_accept`; deselecting MCP
    must not silence it. The Hermes write itself is MCP and must not run."""
    root, manifest_path, _calls = workspace
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["targets"]["hermes_workspace"] = {
        "scope": "repo",
        "config_path": "hermes/config.yaml",
        "name_map": {},
        "overrides": {},
    }
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    (root / "hermes").mkdir()
    (root / "hermes" / "config.yaml").write_text("mcp_servers: {}\n", encoding="utf-8")
    monkeypatch.setattr(
        mas, "guard_hermes_config", lambda *_a, **_k: ["GUARD hermes_workspace flipped"]
    )
    monkeypatch.setattr(
        mas,
        "hermes_gateway_alive",
        lambda *_a, **_k: pytest.fail("Hermes write path ran with MCP deselected"),
    )

    results, drift = mas.materialize(
        root, manifest_path, check=True, dry_run=False, sections=["hooks"]
    )

    assert "GUARD hermes_workspace flipped" in results
    assert drift is True


@pytest.mark.parametrize(
    "argv, expected",
    [
        ([], []),
        (["--mcp"], ["mcp"]),
        (["--skills", "--mcp"], ["mcp", "skills"]),
        (["--context", "--roster", "--memory", "--hooks"], ["context", "roster", "memory", "hooks"]),
    ],
)
def test_cli_flags_reach_materialize(monkeypatch, argv, expected):
    seen = {}

    def fake_materialize(*_args, sections=None, **_kwargs):
        seen["sections"] = sections
        return [], False

    monkeypatch.setattr(mas, "materialize", fake_materialize)
    monkeypatch.setattr(sys, "argv", ["materialize_shared_agent_surface.py", *argv])
    assert mas.main() == 0
    assert seen["sections"] == expected
