from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pytest


FLOSS_ROOT = Path(__file__).resolve().parents[2]


def load_memory_module():
    script_path = FLOSS_ROOT / "scripts" / "materialize_shared_agent_memory.py"
    spec = importlib.util.spec_from_file_location("shared_agent_memory", script_path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules["shared_agent_memory"] = module
    spec.loader.exec_module(module)
    return module


def test_imports_legacy_claude_memory_into_canonical_tree(tmp_path):
    memory = load_memory_module()
    legacy_dir = tmp_path / "legacy"
    legacy_dir.mkdir()
    (legacy_dir / "MEMORY.md").write_text("# Memory Index\n", encoding="utf-8")
    (legacy_dir / "feedback_pressure_helps.md").write_text(
        "\n".join(
            [
                "---",
                "name: Pressure Helps",
                "description: Direct pressure: useful context.",
                "type: feedback",
                "originSessionId: test-session",
                "---",
                "# Pressure Helps",
                "",
                "The user benefits from direct pressure.",
            ]
        )
        + "\n",
        encoding="utf-8",
    )

    imported = memory.import_legacy_claude_memory(
        legacy_dir=legacy_dir,
        canonical_root=tmp_path / "FLOSS" / "docs" / "agent-memory",
    )

    assert [entry.path.as_posix() for entry in imported] == [
        (
            tmp_path
            / "FLOSS"
            / "docs"
            / "agent-memory"
            / "feedback"
            / "pressure-helps.md"
        ).as_posix()
    ]
    text = imported[0].path.read_text(encoding="utf-8")
    assert "id: feedback-pressure-helps" in text
    assert "type: feedback" in text
    assert "title: Pressure Helps" in text
    assert "legacy_description: 'Direct pressure: useful context.'" in text
    assert "origin_session_id: test-session" in text
    assert text.splitlines().count("---") == 2
    assert "# Pressure Helps" in text


def test_materializes_registry_shared_index_and_claude_projection(tmp_path):
    memory = load_memory_module()
    workspace = tmp_path
    canonical_root = workspace / "FLOSS" / "docs" / "agent-memory"
    feedback_dir = canonical_root / "feedback"
    feedback_dir.mkdir(parents=True)
    (feedback_dir / "pressure-helps.md").write_text(
        "\n".join(
            [
                "---",
                "id: feedback-pressure-helps",
                "type: feedback",
                "status: active",
                "applies_to:",
                "  - any-agent",
                "---",
                "",
                "# Pressure Helps",
                "",
                "Direct pressure helps avoid analysis paralysis.",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    manifest = workspace / "FLOSS" / "shared-agent-memory-surface.json"
    manifest.parent.mkdir(parents=True, exist_ok=True)
    manifest.write_text(
        json.dumps(
            {
                "manifest_version": "0.1.0",
                "workspace_id": "flossi0ullk",
                "workspace_name": "FLOSSI0ULLK",
                "canonical_root": "FLOSS/docs/agent-memory",
                "targets": {
                    "claude": {
                        "enabled": True,
                        "memory_dir": ".claude/projects/C---shit/memory",
                    }
                },
            }
        ),
        encoding="utf-8",
    )

    messages = memory.materialize(
        workspace_root=workspace,
        manifest_path=manifest,
        output_dir=workspace / ".agent-surface" / "memory",
        check=False,
        dry_run=False,
    )

    assert any(message.startswith("WROTE") for message in messages)
    registry = json.loads(
        (workspace / ".agent-surface" / "memory" / "memory-registry.json").read_text(
            encoding="utf-8"
        )
    )
    assert registry["entries"][0]["id"] == "feedback-pressure-helps"
    shared_index = (
        workspace / ".agent-surface" / "memory" / "AGENT_MEMORY.md"
    ).read_text(encoding="utf-8")
    assert "Pressure Helps" in shared_index
    claude_memory = (
        workspace
        / ".claude"
        / "projects"
        / "C---shit"
        / "memory"
        / "feedback_pressure_helps.md"
    ).read_text(encoding="utf-8")
    assert "Direct pressure helps" in claude_memory
    assert "feedback-pressure-helps" in (
        workspace / ".claude" / "projects" / "C---shit" / "memory" / "MEMORY.md"
    ).read_text(encoding="utf-8")


def test_index_gists_are_complete_sentences():
    """The index line must not stop where the source file happened to wrap.

    Canonical memory files are hard-wrapped at ~80 columns and the index used to
    take the first physical LINE, so entries ended mid-sentence -- "does not gate
    on the full pytest suite," -- which reads as the whole rule while dropping
    the half that carries the reason.
    """
    module = load_memory_module()

    body = (
        "`.github/workflows/python-ci.yml` (PR #44) does not gate on the full\n"
        "pytest suite, because the full suite is red and gating on red produces\n"
        "a required check everyone learns to ignore.\n"
        "\nA second paragraph that must not appear.\n"
    )
    gist = module.first_sentence(body)

    assert gist.endswith("learns to ignore.")
    assert "second paragraph" not in gist
    assert "\n" not in gist


def test_index_gists_skip_headings_and_blank_leaders():
    module = load_memory_module()
    body = "\n# A heading\n\nThe first real sentence. And a second one.\n"
    assert module.first_sentence(body) == "The first real sentence."


def test_a_very_long_single_sentence_is_capped_with_an_ellipsis():
    """An ellipsis must mean 'genuinely longer', never 'the author wrapped here'."""
    module = load_memory_module()
    body = "word " * 200
    gist = module.first_sentence(body)

    assert len(gist) <= module._INDEX_GIST_MAX_CHARS + 1
    assert gist.endswith("…")


def test_an_empty_body_produces_no_gist():
    module = load_memory_module()
    assert module.first_sentence("") == ""
    assert module.first_sentence("\n\n# only a heading\n") == ""


# --- R3: aggregate validators must not hide failures behind the first one ----
#
# 2026-08-29: commit 726d568 added one memory file with no frontmatter.
# collect_memory_entries raised on it and the whole 62-memory projection
# stopped. Nobody noticed for three days, because the error named one file and
# therefore read as one file's problem rather than as a dead surface. Failing
# closed is correct; failing closed on the FIRST problem while staying silent
# about the rest is what cost the three days.


def _valid_memory(name: str) -> str:
    return "\n".join(
        [
            "---",
            f"id: project-{name}",
            "type: project",
            "status: active",
            f"title: {name}",
            "---",
            "",
            f"# {name}",
            "",
            "Body sentence.",
            "",
        ]
    )


def _canonical_tree(tmp_path):
    canonical = tmp_path / "agent-memory"
    (canonical / "project").mkdir(parents=True)
    return canonical


def test_every_rejected_memory_file_is_named_not_just_the_first(tmp_path):
    memory = load_memory_module()
    canonical = _canonical_tree(tmp_path)
    (canonical / "project" / "aaa-good.md").write_text(
        _valid_memory("aaa-good"), encoding="utf-8"
    )
    (canonical / "project" / "bbb-no-frontmatter.md").write_text(
        "# no frontmatter here\n", encoding="utf-8"
    )
    (canonical / "project" / "ccc-unclosed.md").write_text(
        "---\nid: x\n", encoding="utf-8"
    )

    try:
        memory.collect_memory_entries(tmp_path, canonical)
    except memory.AgentMemoryError as exc:
        message = str(exc)
    else:
        raise AssertionError("collect_memory_entries accepted invalid memory files")

    assert "bbb-no-frontmatter.md" in message
    # The load-bearing assertion: a failure AFTER the first one still reaches
    # the reader. Sorted order puts bbb first, so ccc is only present if the
    # walk continued past a raise.
    assert "ccc-unclosed.md" in message


def test_the_rejection_reports_how_much_it_examined(tmp_path):
    """A validator that says what it rejected but not what it looked at leaves
    the reader unable to tell one bad file from a dead surface."""
    memory = load_memory_module()
    canonical = _canonical_tree(tmp_path)
    for name in ("aaa-good", "bbb-good"):
        (canonical / "project" / f"{name}.md").write_text(
            _valid_memory(name), encoding="utf-8"
        )
    (canonical / "project" / "ccc-bad.md").write_text(
        "no frontmatter\n", encoding="utf-8"
    )

    try:
        memory.collect_memory_entries(tmp_path, canonical)
    except memory.AgentMemoryError as exc:
        message = str(exc)
    else:
        raise AssertionError("collect_memory_entries accepted an invalid memory file")

    assert "1 of 3" in message, message


def test_a_clean_tree_still_returns_every_entry(tmp_path):
    memory = load_memory_module()
    canonical = _canonical_tree(tmp_path)
    for name in ("aaa", "bbb", "ccc"):
        (canonical / "project" / f"{name}.md").write_text(
            _valid_memory(name), encoding="utf-8"
        )
    entries = memory.collect_memory_entries(tmp_path, canonical)
    assert [entry.memory_id for entry in entries] == [
        "project-aaa",
        "project-bbb",
        "project-ccc",
    ]


# --- Write-scope safety (2026-11-20 instruction-reset incident) -------------
#
# A routine repo-scope run of materialize_shared_agent_surface.py rewrote the
# operator's Claude memory index under ~/.claude without --include-user-scope,
# dropping two hand-added lines. These tests pin the fix: a Claude memory dir
# outside the workspace is user scope, skipped (and named) unless the operator
# opts in; a repo-scope declaration that resolves outside the workspace fails
# closed; and --check / --dry-run never write, including the legacy import.


def _write_entry(canonical_root: Path) -> None:
    feedback_dir = canonical_root / "feedback"
    feedback_dir.mkdir(parents=True, exist_ok=True)
    (feedback_dir / "pressure-helps.md").write_text(
        "---\nid: feedback-pressure-helps\ntype: feedback\nstatus: active\n"
        "applies_to:\n  - any-agent\n---\n\n# Pressure Helps\n\n"
        "Direct pressure helps avoid analysis paralysis.\n",
        encoding="utf-8",
    )


def _scoped_workspace(tmp_path: Path, claude_target: dict) -> tuple[Path, Path]:
    workspace = tmp_path / "ws"
    _write_entry(workspace / "FLOSS" / "docs" / "agent-memory")
    manifest = workspace / "FLOSS" / "shared-agent-memory-surface.json"
    manifest.write_text(
        json.dumps(
            {
                "manifest_version": "0.1.0",
                "canonical_root": "FLOSS/docs/agent-memory",
                "targets": {"claude": {"enabled": True, **claude_target}},
            }
        ),
        encoding="utf-8",
    )
    return workspace, manifest


def _run(memory, workspace, manifest, **kwargs):
    return memory.materialize(
        workspace_root=workspace,
        manifest_path=manifest,
        output_dir=workspace / ".agent-surface" / "memory",
        **{"check": False, "dry_run": False, **kwargs},
    )


def test_user_scope_claude_memory_dir_is_skipped_and_named_without_opt_in(tmp_path):
    memory = load_memory_module()
    home_memory = tmp_path / "home" / ".claude" / "memory"
    workspace, manifest = _scoped_workspace(
        tmp_path, {"memory_dir": str(home_memory), "scope": "user"}
    )

    messages = _run(memory, workspace, manifest)

    assert not home_memory.exists(), "wrote outside the workspace without opt-in"
    assert any(
        m.startswith("SKIP") and str(home_memory) in m for m in messages
    ), messages
    # Repo-scope projections still run.
    assert (workspace / ".agent-surface" / "memory" / "AGENT_MEMORY.md").exists()


def test_user_scope_claude_memory_dir_is_written_with_opt_in(tmp_path):
    memory = load_memory_module()
    home_memory = tmp_path / "home" / ".claude" / "memory"
    workspace, manifest = _scoped_workspace(
        tmp_path, {"memory_dir": str(home_memory), "scope": "user"}
    )

    _run(memory, workspace, manifest, include_user_scope=True)

    assert (home_memory / "MEMORY.md").exists()
    assert (home_memory / "feedback_pressure_helps.md").exists()


def test_repo_scope_claude_target_resolving_outside_workspace_fails_closed(tmp_path):
    memory = load_memory_module()
    home_memory = tmp_path / "home" / ".claude" / "memory"
    workspace, manifest = _scoped_workspace(
        tmp_path, {"memory_dir": str(home_memory)}  # no scope -> repo
    )

    try:
        _run(memory, workspace, manifest, include_user_scope=True)
    except memory.AgentMemoryError as exc:
        assert "scope" in str(exc)
    else:  # pragma: no cover - the assertion below explains the failure
        raise AssertionError("a repo-scope target outside the workspace was accepted")
    assert not home_memory.exists()


def test_check_names_hand_added_lines_a_write_would_drop(tmp_path):
    memory = load_memory_module()
    home_memory = tmp_path / "home" / ".claude" / "memory"
    workspace, manifest = _scoped_workspace(
        tmp_path, {"memory_dir": str(home_memory), "scope": "user"}
    )
    _run(memory, workspace, manifest, include_user_scope=True)
    index = home_memory / "MEMORY.md"
    hand_line = "- `feedback-hand-added` -> `feedback_hand_added.md` (hand-added)"
    index.write_text(index.read_text(encoding="utf-8") + hand_line + "\n", encoding="utf-8")
    before = index.read_bytes()

    messages = _run(memory, workspace, manifest, check=True, include_user_scope=True)

    assert index.read_bytes() == before
    # Since d994c33 the write guard keeps a hand edit while the generated output is
    # unchanged, so --check reports KEEP for this file instead of drift.
    assert any(m.startswith("KEEP") and str(index) in m for m in messages), messages
    assert not any(m.startswith("CHECK DRIFT") and str(index) in m for m in messages), messages
    assert any(m.startswith("WARN") and "feedback-hand-added" in m for m in messages), messages


def test_claude_index_banner_says_hand_added_lines_are_dropped(tmp_path):
    memory = load_memory_module()
    home_memory = tmp_path / "home" / ".claude" / "memory"
    workspace, manifest = _scoped_workspace(
        tmp_path, {"memory_dir": str(home_memory), "scope": "user"}
    )
    _run(memory, workspace, manifest, include_user_scope=True)
    text = (home_memory / "MEMORY.md").read_text(encoding="utf-8")
    assert "--include-user-scope" in text
    assert "hand-added lines are dropped" in text


def test_legacy_import_writes_nothing_in_dry_run(tmp_path):
    memory = load_memory_module()
    legacy_dir = tmp_path / "legacy"
    legacy_dir.mkdir()
    (legacy_dir / "feedback_pressure_helps.md").write_text(
        "---\nname: Pressure Helps\ntype: feedback\n---\n# Pressure Helps\n",
        encoding="utf-8",
    )
    canonical_root = tmp_path / "FLOSS" / "docs" / "agent-memory"

    planned = memory.import_legacy_claude_memory(
        legacy_dir=legacy_dir, canonical_root=canonical_root, dry_run=True
    )

    assert [p.path.name for p in planned] == ["pressure-helps.md"]
    assert not canonical_root.exists()


def test_main_check_ends_with_a_would_write_summary(tmp_path, monkeypatch, capsys):
    memory = load_memory_module()
    workspace, manifest = _scoped_workspace(
        tmp_path, {"memory_dir": str(tmp_path / "home" / "m"), "scope": "user"}
    )
    monkeypatch.setattr(
        sys,
        "argv",
        ["x", "--workspace-root", str(workspace), "--manifest", str(manifest), "--check"],
    )

    exit_code = memory.main()

    out = capsys.readouterr().out.splitlines()
    assert exit_code == 1
    header = [i for i, line in enumerate(out) if line.startswith("WOULD WRITE ")]
    assert header, out
    count = int(out[header[-1]].split()[2].rstrip(":"))
    listed = out[header[-1] + 1 : header[-1] + 1 + count]
    assert count == 4 and all(line.startswith("  ") for line in listed), out
    assert not (workspace / ".agent-surface").exists()


# ---------------------------------------------------------------------------
# `except json.JSONDecodeError` missed three shapes: invalid UTF-8
# (UnicodeDecodeError from read_text), an integer past CPython's 4300-digit
# limit (a plain ValueError) and nesting past the recursion limit
# (RecursionError). 5df214c closed the same gap in the agent-surface and skill
# materializers. Non-object JSON was already refused; it is here as a guard.
# ---------------------------------------------------------------------------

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
def test_an_unreadable_manifest_is_an_agent_memory_error(tmp_path, payload):
    module = load_memory_module()
    path = tmp_path / "manifest.json"
    path.write_bytes(payload)

    with pytest.raises(module.AgentMemoryError):
        module.load_json(path)


@pytest.mark.parametrize("payload", _BAD_JSON, ids=_BAD_JSON_IDS)
def test_an_unreadable_projection_is_drift_to_rewrite(tmp_path, payload):
    """The consequence, not just the type: check_or_write_json catches
    AgentMemoryError to treat an unreadable existing projection as changed and
    rewrite it. A raw UnicodeDecodeError went straight through that handler
    and aborted the run instead of repairing the file."""
    module = load_memory_module()
    path = tmp_path / "memory-registry.json"
    path.write_bytes(payload)

    message, changed = module.check_or_write_json(
        path, {"memories": []}, check=True, dry_run=False
    )

    assert changed is True
    assert message.startswith("CHECK DRIFT")
