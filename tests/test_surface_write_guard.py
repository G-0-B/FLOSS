"""The materializer write guard: hand edits are kept or refused, never lost.

Adoption is turned OFF in every test here (the shared conftest turns it on for
the older merge tests), so the no-baseline rules are exercised for real.

Run from repo root:  python -m pytest FLOSS/tests/test_surface_write_guard.py -v
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPTS_DIR = Path(__file__).resolve().parents[1] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import surface_write_guard as guard  # noqa: E402
import materialize_shared_agent_surface as mas  # noqa: E402


@pytest.fixture(autouse=True)
def _strict(monkeypatch, tmp_path):
    monkeypatch.setenv("FLOSS_MATERIALIZER_LEDGER", str(tmp_path / "ledger"))
    guard.configure(adopt_baseline=False, show_diff=False)
    yield
    guard.configure(adopt_baseline=False, show_diff=False)


def write(path: Path, text: str, *, changed: bool = True, check=False, dry_run=False):
    return guard.guarded(path, text, changed, check=check, dry_run=dry_run)


BASE = "alpha = 1\nbeta = 2\n"


def seed(path: Path) -> None:
    """A file the materializer wrote earlier: baseline recorded."""
    message, _ = write(path, BASE)
    assert message == f"WROTE {path}"


def test_new_file_is_written_and_baselined(tmp_path):
    path = tmp_path / "a.toml"
    message, drift = write(path, BASE)
    assert (message, drift) == (f"WROTE {path}", True)
    assert guard.load_baseline(path) == BASE


def test_untouched_file_is_updated(tmp_path):
    path = tmp_path / "a.toml"
    seed(path)
    message, drift = write(path, BASE + "gamma = 3\n")
    assert message == f"WROTE {path}" and drift
    assert path.read_text(encoding="utf-8").endswith("gamma = 3\n")


def test_hand_edit_with_unchanged_output_is_kept(tmp_path):
    path = tmp_path / "a.toml"
    seed(path)
    path.write_text(BASE + "mine = true\n", encoding="utf-8")
    message, drift = write(path, BASE)
    assert message.startswith(f"KEEP  {path}") and drift is False
    assert "mine = true" in path.read_text(encoding="utf-8")


def test_write_that_keeps_every_edited_line_goes_ahead(tmp_path):
    path = tmp_path / "a.toml"
    seed(path)
    path.write_text(BASE + "mine = true\n", encoding="utf-8")
    # A merge-style materializer carries the foreign line forward.
    message, drift = write(path, "alpha = 1\nbeta = 3\nmine = true\n")
    assert message.startswith(f"WROTE {path}") and drift
    assert "keeps every edited line" in message


def test_write_that_drops_an_edited_line_is_a_conflict(tmp_path):
    path = tmp_path / "a.toml"
    seed(path)
    path.write_text("alpha = 1\nbeta = 99\n", encoding="utf-8")  # hand edit
    message, drift = write(path, "alpha = 1\nbeta = 3\n")
    assert message.startswith(f"CONFLICT {path}") and drift
    assert path.read_text(encoding="utf-8") == "alpha = 1\nbeta = 99\n"
    assert guard.guard_failed([message])


def test_write_that_reverts_a_hand_deletion_is_a_conflict(tmp_path):
    path = tmp_path / "a.toml"
    seed(path)
    path.write_text("alpha = 1\n", encoding="utf-8")  # beta deleted by hand
    message, _ = write(path, "alpha = 1\nbeta = 2\ngamma = 3\n")
    assert message.startswith("CONFLICT")


def test_no_baseline_pure_addition_is_allowed(tmp_path):
    path = tmp_path / "servers.json"
    path.write_text('{\n  "a": 1\n}\n', encoding="utf-8")
    message, drift = write(path, '{\n  "a": 1,\n  "b": 2\n}\n')
    assert message.startswith(f"WROTE {path}") and drift
    assert "only adds lines" in message


def test_no_baseline_lossy_write_is_refused_until_adopted(tmp_path):
    path = tmp_path / "a.toml"
    path.write_text("alpha = 1\nbeta = 99\n", encoding="utf-8")
    message, drift = write(path, BASE)
    assert message.startswith(f"REFUSED {path}") and drift
    assert "--adopt-baseline" in message
    assert path.read_text(encoding="utf-8") == "alpha = 1\nbeta = 99\n"

    guard.configure(adopt_baseline=True)
    message, _ = write(path, BASE)
    assert message == f"WROTE {path}"
    assert path.read_text(encoding="utf-8") == BASE


@pytest.mark.parametrize("mode", ["check", "dry_run"])
def test_readonly_modes_write_neither_file_nor_ledger(tmp_path, mode):
    path = tmp_path / "a.toml"
    path.write_text("alpha = 1\n", encoding="utf-8")
    guard.configure(adopt_baseline=True)
    message, drift = write(path, BASE, **{mode: True})
    assert drift
    assert path.read_text(encoding="utf-8") == "alpha = 1\n"
    assert guard.load_baseline(path) is None
    assert not (tmp_path / "ledger").exists()


def test_check_reports_conflict_with_masked_diff(tmp_path):
    path = tmp_path / "config.yaml"
    guard.guarded(path, "url: http://x\napi_key: AAA\n", True, check=False, dry_run=False)
    path.write_text("url: http://mine\napi_key: AAA\n", encoding="utf-8")
    guard.configure(show_diff=True)
    message, drift = write(path, "url: http://y\napi_key: BBB\n", check=True)
    assert message.startswith(f"CONFLICT {path}") and drift
    assert "      | -url: http://mine" in message
    assert "api_key: <masked>" in message
    assert "BBB" not in message and "AAA" not in message


def test_mask_line_hides_tokens_but_keeps_paths():
    assert guard.mask_line('"Authorization": "Bearer abc"') == '"Authorization": <masked>'
    # Built at run time so no Stripe-shaped literal sits in the source: secret
    # scanners and GitHub push protection match the pattern, not the intent.
    token = "sk_" + "live_" + "9fQ2xLm7Pz3Rt8Vb1Kc5Wn0Yh4Jd6Gs2"
    assert token not in guard.mask_line(f"value = {token}")
    command = '"command": "& \\"C:/Python313/python.exe\\" \\"C:/~shit/FLOSS/hooks/hook_pre_write.py\\""'
    assert guard.mask_line(command) == command


def test_unchanged_file_records_its_baseline_on_a_write_run(tmp_path):
    path = tmp_path / "a.toml"
    path.write_text(BASE, encoding="utf-8")
    message, drift = write(path, BASE, changed=False)
    assert (message, drift) == (f"OK    {path}", False)
    assert guard.load_baseline(path) == BASE


def test_summary_lists_first_lines_only(tmp_path):
    from materialize_shared_agent_memory import write_summary

    lines = write_summary([f"CHECK DRIFT {tmp_path / 'x'}\n      | -a\n      | +b"])
    assert lines[1] == f"  {tmp_path / 'x'}"


def test_materializer_end_to_end_refuses_to_clobber_a_hand_edit(tmp_path, monkeypatch):
    """Through the real agent-surface materializer: a hand edit to a managed
    MCP server entry in a JSON target survives, and the run fails."""
    for attr in (
        "DEFAULT_AI_ROSTER_MANIFEST_PATH",
        "DEFAULT_MEMORY_MANIFEST_PATH",
        "DEFAULT_CONTEXT_MANIFEST_PATH",
        "DEFAULT_HOOK_MANIFEST_PATH",
        "DEFAULT_SKILL_MANIFEST_PATH",
    ):
        monkeypatch.setattr(mas, attr, tmp_path / "absent.json")
    manifest = tmp_path / "shared-agent-surface.json"
    manifest.write_text(
        json.dumps(
            {
                "manifest_version": "0.2.0",
                "workspace_id": "t",
                "workspace_name": "T",
                "mcp_source": ".mcp.json",
                "mcp_mirrors": ["mirror/.mcp.json"],
                "targets": {},
            }
        ),
        encoding="utf-8",
    )
    source = tmp_path / ".mcp.json"
    source.write_text(json.dumps({"mcpServers": {"a": {"command": "one", "args": []}}}), encoding="utf-8")
    mas.materialize(tmp_path, manifest, check=False, dry_run=False)
    mirror = tmp_path / "mirror" / ".mcp.json"
    mirror.write_text(mirror.read_text(encoding="utf-8").replace('"one"', '"mine"'), encoding="utf-8")
    source.write_text(json.dumps({"mcpServers": {"a": {"command": "two", "args": []}}}), encoding="utf-8")

    results, drift = mas.materialize(tmp_path, manifest, check=False, dry_run=False)

    assert drift and any(r.startswith(f"CONFLICT {mirror}") for r in results), results
    assert '"mine"' in mirror.read_text(encoding="utf-8")


def test_cli_exposes_guard_flags(monkeypatch):
    seen = {}

    def fake(*_a, **_k):
        seen["adopt"] = guard._config["adopt_baseline"]
        seen["diff"] = guard._config["show_diff"]
        return ["CONFLICT x: y"], True

    monkeypatch.setattr(mas, "materialize", fake)
    monkeypatch.setattr(sys, "argv", ["m", "--check", "--adopt-baseline", "--no-diff"])
    assert mas.main() == 1
    assert seen == {"adopt": True, "diff": False}


@pytest.mark.parametrize("newline", ["\n", "\r\n"])
def test_a_write_keeps_the_files_line_endings(tmp_path, newline):
    # 2026-12-01: writing ~/.codex/config.toml on Windows turned an LF file
    # into CRLF, because Path.write_text translates "\n" to the platform's
    # line ending. A write must keep whatever line endings the file has.
    path = tmp_path / "a.toml"
    path.write_bytes(BASE.replace("\n", newline).encode("utf-8"))
    guard.record_baseline(path, BASE)
    message, _ = write(path, BASE + "gamma = 3\n")
    assert message == f"WROTE {path}"
    raw = path.read_bytes()
    assert raw == (BASE + "gamma = 3\n").replace("\n", newline).encode("utf-8")


# ---- structured files compare by meaning (2026-12-09) ----
# Hermes re-saved its config.yaml in its own YAML style (long strings wrapped at
# ~80 columns). Line comparison called that 65 hand edits and refused every write,
# and each later shutdown or regeneration would reformat it again.

YAML_OURS = "personalities:\n  pirate: Arrr ye be talkin to Captain Hermes the most tech-savvy pirate\nhooks:\n  pre: run-pre\n"
YAML_THEIRS = "personalities:\n  pirate: Arrr ye be talkin to Captain Hermes the most\n    tech-savvy pirate\nhooks:\n  pre: run-pre\n"


def test_same_meaning_in_other_formatting_is_ok_and_not_rewritten(tmp_path):
    path = tmp_path / "config.yaml"
    write(path, YAML_OURS)
    path.write_text(YAML_THEIRS, encoding="utf-8")
    message, drift = write(path, YAML_OURS)
    assert (message, drift) == (f"OK    {path}", False)
    assert path.read_text(encoding="utf-8") == YAML_THEIRS, "a reformat alone is never rewritten"
    assert guard.load_baseline(path) == YAML_THEIRS


def test_check_reports_same_meaning_as_ok_and_records_nothing(tmp_path):
    path = tmp_path / "config.yaml"
    write(path, YAML_OURS)
    path.write_text(YAML_THEIRS, encoding="utf-8")
    message, drift = write(path, YAML_OURS, check=True)
    assert (message, drift) == (f"CHECK OK {path}", False)
    assert guard.load_baseline(path) == YAML_OURS


def test_a_reformat_is_not_a_hand_edit_so_a_real_change_goes_through(tmp_path):
    path = tmp_path / "config.yaml"
    write(path, YAML_OURS)
    path.write_text(YAML_THEIRS, encoding="utf-8")
    desired = YAML_OURS + "mcp_servers:\n  fastino:\n    url: https://example.invalid/mcp\n"
    message, drift = write(path, desired)
    assert message.startswith(f"WROTE {path}") and drift, message
    assert "fastino" in path.read_text(encoding="utf-8")


@pytest.mark.parametrize("name,ours,theirs", [
    ("a.json", '{"a": 1, "b": [1, 2]}\n', '{\n    "b": [1, 2],\n    "a": 1\n}\n'),
    ("a.toml", "a = 1\n[t]\nb = 'x'\n", "a=1\n\n[t]\nb = \"x\"\n"),
])
def test_json_and_toml_compare_by_meaning_too(tmp_path, name, ours, theirs):
    path = tmp_path / name
    write(path, ours)
    path.write_text(theirs, encoding="utf-8")
    assert write(path, ours) == (f"OK    {path}", False)


def test_a_real_value_edit_is_still_protected(tmp_path):
    path = tmp_path / "config.yaml"
    write(path, "a: 1\nb: 2\n")
    path.write_text("a: 9\nb: 2\n", encoding="utf-8")
    message, drift = write(path, "a: 1\nb: 3\n")
    assert message.startswith(f"CONFLICT {path}") and drift, message
    assert path.read_text(encoding="utf-8") == "a: 9\nb: 2\n"


def test_an_unparseable_or_unstructured_file_keeps_line_comparison(tmp_path):
    path = tmp_path / "opencode.jsonc"
    write(path, '{\n  "a": 1, // note\n  "b": 2\n}\n')
    path.write_text('{\n  "a": 1, // note\n  "b": 5\n}\n', encoding="utf-8")
    message, _ = write(path, '{\n  "a": 1, // note\n  "b": 3\n}\n')
    assert message.startswith(f"CONFLICT {path}"), message


def test_real_edits_plus_a_reformat_are_kept_when_the_write_preserves_them(tmp_path):
    """Hermes upgraded itself: reformatted, bumped a version, added keys. The
    MCP write only adds a server and carries those edits over, so it goes ahead."""
    path = tmp_path / "config.yaml"
    write(path, "version: 1\nproviders:\n  a: x\nmcp:\n  room: {}\n")
    path.write_text("version: 2\nproviders:\n  a: x\n  magnitude: y\nmcp:\n  room: {}\ntool_slimmer: true\n",
                    encoding="utf-8")
    desired = ("version: 2\nproviders: {a: x, magnitude: y}\nmcp:\n  room: {}\n  fastino: {url: u}\n"
               "tool_slimmer: true\n")
    message, drift = write(path, desired)
    assert message.startswith(f"WROTE {path}") and drift, message
    assert "edited value" in message


def test_a_write_that_would_revert_an_edited_value_names_the_key_not_the_value(tmp_path):
    path = tmp_path / "config.yaml"
    write(path, "version: 1\nsecret_key: old\n")
    path.write_text("version: 2\nsecret_key: hunter2\n", encoding="utf-8")
    message, drift = write(path, "version: 1\nsecret_key: hunter2\nextra: 1\n")
    assert message.startswith(f"CONFLICT {path}") and drift
    assert "/version" in message and "hunter2" not in message


def test_git_merge_file_would_silently_drop_an_edit_that_the_guard_refuses(tmp_path):
    """Why the guard refuses and does not merge with `git merge-file` (tried on 2026-12-28).

    The operator and the materializer each add a server with the same name, in different
    places. The merge is clean and the JSON is valid, but the name is there twice, and a
    reader keeps only the last one. If this test fails, the merge has become safe here.
    """
    base = '{\n  "servers": {\n    "a": {\n      "url": "1"\n    },\n    "b": {\n      "url": "2"\n    }\n  }\n}\n'
    current = base.replace('    "a": {', '    "new": {\n      "url": "operator"\n    },\n    "a": {')
    desired = base.replace('"url": "2"\n    }\n', '"url": "2"\n    },\n    "new": {\n      "url": "materializer"\n    }\n')
    versions = []
    for name, text in (("current", current), ("base", base), ("desired", desired)):
        versions.append(tmp_path / name)
        versions[-1].write_text(text, encoding="utf-8", newline="\n")
    merged = subprocess.run(["git", "merge-file", "-p", *map(str, versions)], capture_output=True, text=True, encoding="utf-8")
    assert merged.returncode == 0 and merged.stdout.count('"new"') == 2
    assert json.loads(merged.stdout)["servers"]["new"]["url"] == "materializer"

    target = tmp_path / "config.json"
    target.write_text(current, encoding="utf-8", newline="\n")
    guard.record_baseline(target, base)
    message, _ = guard.guarded(target, desired, True, check=False, dry_run=False)
    assert message.startswith("CONFLICT")
    assert target.read_text(encoding="utf-8") == current
