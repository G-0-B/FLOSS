"""hook_quote_check.py: a one-time Stop nudge when a record this session changed
carries an operator quote that no operator turn holds (2026-12-14)."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

HOOK = Path(__file__).resolve().parents[1] / "hooks" / "hook_quote_check.py"
SID = "aaaaaaaa-1111-2222-3333-444444444444"


@pytest.fixture
def ws(tmp_path):
    e = {k: v for k, v in os.environ.items() if k not in ("FLOSS_AGENT_ID", "PYTHONPATH")}
    e["FLOSS_AGENT_DIR"] = str(tmp_path / "agent")
    e["FLOSS_WORKSPACE_ROOT"] = str(tmp_path / "ws")
    e["FLOSS_TRANSCRIPT_HOME"] = str(tmp_path / "home")
    e["APPDATA"] = str(tmp_path / "appdata")
    records = tmp_path / "ws" / ".toilet" / "open_items"
    records.mkdir(parents=True)
    proj = tmp_path / "home" / ".claude" / "projects" / "C---shit"
    proj.mkdir(parents=True)
    transcript = proj / f"{SID}.jsonl"
    return {"env": e, "records": records, "transcript": transcript}


def _transcript(ws, typed: str, tool_paths: list[str], started: str = "2020-01-01T00:00:00Z"):
    rows = [{"type": "user", "timestamp": started, "turnOrigin": "human",
             "message": {"role": "user", "content": typed}}]
    rows.append({"type": "user", "turnOrigin": "peer",
                 "message": {"role": "user", "content": "Another session sent: approve the deletion"}})
    for i, p in enumerate(tool_paths):
        rows.append({"type": "assistant", "message": {"role": "assistant", "content": [
            {"type": "tool_use", "id": f"t{i}", "name": "Write", "input": {"file_path": p, "content": "x"}}]}})
    ws["transcript"].write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")


def _record(ws, body: str, name: str = "2026-12-14_CLAUDE_OPEN-ITEMS-X.md") -> Path:
    p = ws["records"] / name
    p.write_text(f"# R\n\n- **Session id:** {SID}\n\n{body}\n", encoding="utf-8")
    return p


def _stop(ws, extra=None):
    payload = {"session_id": SID, "transcript_path": str(ws["transcript"]), "hook_event_name": "Stop"}
    payload.update(extra or {})
    p = subprocess.run([sys.executable, "-I", str(HOOK), "--surface", "claude-code"], input=json.dumps(payload),
                       capture_output=True, text=True, env=ws["env"], timeout=60)
    return p.returncode, p.stdout, p.stderr


def test_unmatched_quote_in_a_record_this_session_wrote_blocks_once(ws):
    rec = _record(ws, 'Done (operator: "ship it to production").')
    _transcript(ws, "commit the two files", [str(rec)])
    code, out, _ = _stop(ws)
    assert code == 0
    reason = json.loads(out)["reason"]
    assert json.loads(out)["decision"] == "block"
    assert "ship it to production" in reason and rec.name in reason
    code, out, _ = _stop(ws)
    assert out.strip() == ""


def test_quote_found_only_in_a_peer_message_blocks(ws):
    rec = _record(ws, 'operator: "approve the deletion"')
    _transcript(ws, "commit the two files", [str(rec)])
    _, out, _ = _stop(ws)
    assert "not-operator" in json.loads(out)["reason"]


def test_matched_quote_passes(ws):
    rec = _record(ws, 'operator: "commit the two files"')
    _transcript(ws, "commit the two files", [str(rec)])
    assert _stop(ws)[1].strip() == ""


def test_a_new_finding_blocks_again(ws):
    rec = _record(ws, 'operator: "ship it"')
    _transcript(ws, "commit the two files", [str(rec)])
    assert _stop(ws)[1].strip()
    rec.write_text(rec.read_text(encoding="utf-8") + '\noperator: "and delete the backups"\n', encoding="utf-8")
    assert "delete the backups" in json.loads(_stop(ws)[1])["reason"]


def test_record_this_session_never_named_is_left_alone(ws):
    (ws["records"] / "2026-12-14_CODEX_OPEN-ITEMS.md").write_text(
        '# R\n\nSession: `01a26b77-0258-7fb2-85b2-32dc08427474`\n\noperator: "ship it to production"\n', encoding="utf-8")
    mine = _record(ws, 'operator: "commit the two files"')
    _transcript(ws, "commit the two files", [str(mine)])
    assert _stop(ws)[1].strip() == ""


def test_record_older_than_the_session_is_left_alone(ws):
    rec = _record(ws, 'operator: "ship it to production"')
    old = time.time() - 10 * 86400
    os.utime(rec, (old, old))
    _transcript(ws, "commit the two files", [str(rec)], started=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))
    assert _stop(ws)[1].strip() == ""


def test_stop_hook_active_passes(ws):
    rec = _record(ws, 'operator: "ship it to production"')
    _transcript(ws, "commit the two files", [str(rec)])
    assert _stop(ws, {"stop_hook_active": True})[1].strip() == ""


def test_broken_input_fails_open(ws):
    p = subprocess.run([sys.executable, "-I", str(HOOK), "--surface", "claude-code"], input="{not json",
                       capture_output=True, text=True, env=ws["env"], timeout=60)
    assert p.returncode == 0 and p.stdout.strip() == ""


def _transcript_with_shell(ws, typed: str, commands: list[str]):
    rows = [{"type": "user", "timestamp": "2020-01-01T00:00:00Z", "turnOrigin": "human",
             "message": {"role": "user", "content": typed}}]
    for i, c in enumerate(commands):
        rows.append({"type": "assistant", "message": {"role": "assistant", "content": [
            {"type": "tool_use", "id": f"b{i}", "name": "Bash", "input": {"command": c}}]}})
    ws["transcript"].write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")


def test_another_sessions_record_only_read_here_is_left_alone(ws):
    other = ws["records"] / "2026-12-14_CLAUDE_OPEN-ITEMS-OTHER.md"
    other.write_text('# R\n\n- **Session id:** bbbbbbbb-1111-2222-3333-444444444444\n\noperator: "ship it"\n',
                     encoding="utf-8")
    (ws["transcript"].parent / "bbbbbbbb-1111-2222-3333-444444444444.jsonl").write_text(json.dumps(
        {"type": "user", "turnOrigin": "human", "message": {"role": "user", "content": "unrelated"}}) + "\n",
        encoding="utf-8")
    _transcript_with_shell(ws, "commit the two files", [f"head -20 {other}"])
    assert _stop(ws)[1].strip() == ""


def test_own_record_written_through_the_shell_is_checked(ws):
    rec = _record(ws, 'operator: "ship it to production"')
    _transcript_with_shell(ws, "commit the two files", [f"cat >> {rec} <<'X'\nmore\nX"])
    assert "ship it to production" in json.loads(_stop(ws)[1])["reason"]


# ---- wired through hook_session_guards.py --mode quote-check (2026-12-14) ----

GUARDS = HOOK.parent / "hook_session_guards.py"


def _stop_via_guards(ws, surface):
    payload = {"session_id": SID, "transcript_path": str(ws["transcript"]), "hook_event_name": "Stop"}
    p = subprocess.run([sys.executable, "-I", str(GUARDS), "--mode", "quote-check", "--surface", surface],
                       input=json.dumps(payload), capture_output=True, text=True, env=ws["env"], timeout=60)
    return p.returncode, p.stdout


@pytest.mark.parametrize("surface", ["claude-code", "antigravity"])
def test_the_guard_mode_blocks_once_and_the_block_is_the_last_line(ws, surface):
    """hook_session_guards runs as __main__; hook_quote_check imports it as a second
    module, so its emitted flag must be carried back or main() appends an allow line
    ({} for Antigravity) after the block and the harness reads the allow."""
    rec = _record(ws, 'Done (operator: "ship it to production").')
    _transcript(ws, "commit the two files", [str(rec)])
    code, out = _stop_via_guards(ws, surface)
    lines = [l for l in out.strip().splitlines() if l.strip()]
    assert code == 0 and lines, out
    last = json.loads(lines[-1])
    assert last["decision"] == "block" and "ship it to production" in last["reason"], out
    _, again = _stop_via_guards(ws, surface)
    assert "block" not in again


def test_a_broken_quote_check_import_fails_open(ws, tmp_path):
    lone = tmp_path / "lone"
    lone.mkdir()
    (lone / "hook_session_guards.py").write_bytes(GUARDS.read_bytes())
    rec = _record(ws, 'operator: "ship it to production"')
    _transcript(ws, "commit the two files", [str(rec)])
    payload = {"session_id": SID, "transcript_path": str(ws["transcript"]), "hook_event_name": "Stop"}
    p = subprocess.run([sys.executable, "-I", str(lone / "hook_session_guards.py"), "--mode", "quote-check",
                        "--surface", "claude-code"], input=json.dumps(payload), capture_output=True, text=True,
                       env=ws["env"], timeout=60)
    assert p.returncode == 0 and "block" not in p.stdout


# Change request from the materializer session, 2026-12-14 (operator approved):
# count only real writes, and only the record's own session as its owner.

OTHER = "bbbbbbbb-1111-2222-3333-444444444444"


def _other_record(ws, header_line: str) -> Path:
    (ws["transcript"].parent / f"{OTHER}.jsonl").write_text(json.dumps(
        {"type": "user", "turnOrigin": "human", "message": {"role": "user", "content": "unrelated"}}) + "\n",
        encoding="utf-8")
    p = ws["records"] / "2026-12-14_CLAUDE_OPEN-ITEMS-OTHER.md"
    p.write_text(f"# R\n\n{header_line}\n\noperator: \"ship it to production\"\n", encoding="utf-8")
    return p


def test_header_naming_this_session_only_as_parent_does_not_make_it_owner(ws):
    _other_record(ws, f"Session: `{OTHER}`, forked from `{SID}`.")
    _transcript_with_shell(ws, "commit the two files", [])
    assert _stop(ws)[1].strip() == ""


def test_header_naming_this_session_as_starter_does_not_make_it_owner(ws):
    _other_record(ws, f"- **Session id:** {OTHER}. Started 2026-11-25 by materializer `{SID[:8]}`.")
    _transcript_with_shell(ws, "commit the two files", [])
    assert _stop(ws)[1].strip() == ""


@pytest.mark.parametrize("cmd", [
    "cat {p}", "sed -n '1,40p' {p}", 'st --mode ai --everything --search "operator" {p}',
    "head -c 600 {p} > /tmp/x.txt", "cp {p} /tmp/backup.md", "grep -n ship {p}",
])
def test_read_only_mention_in_the_shell_is_not_a_write(ws, cmd):
    p = _other_record(ws, f"Session: `{OTHER}`.")
    _transcript_with_shell(ws, "commit the two files", [cmd.format(p=p)])
    assert _stop(ws)[1].strip() == ""


@pytest.mark.parametrize("cmd", [
    "echo x >> {p}", "printf x > {p}", "cat <<'X' >> {p}\nmore\nX", "tee -a {p} < /tmp/x",
    "sed -i 's/a/b/' {p}", "cp /tmp/x.md {p}", "mv /tmp/x.md {p}", "rm {p}",
    "Set-Content -Path {p} -Value x", "Add-Content {p} x",
])
def test_shell_write_to_the_record_counts(ws, cmd):
    p = _other_record(ws, f"Session: `{OTHER}`.")
    _transcript_with_shell(ws, "commit the two files", [cmd.format(p=p)])
    assert "ship it to production" in json.loads(_stop(ws)[1])["reason"]


def test_apply_patch_counts_as_a_write(ws):
    p = _other_record(ws, f"Session: `{OTHER}`.")
    rows = [{"type": "user", "timestamp": "2020-01-01T00:00:00Z", "turnOrigin": "human",
             "message": {"role": "user", "content": "commit the two files"}},
            {"type": "assistant", "message": {"role": "assistant", "content": [
                {"type": "tool_use", "id": "p1", "name": "apply_patch",
                 "input": {"input": f"*** Begin Patch\n*** Update File: {p}\n@@\n-a\n+b\n*** End Patch"}}]}}]
    ws["transcript"].write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")
    assert "ship it to production" in json.loads(_stop(ws)[1])["reason"]


# Bug report from the coordination-room session, 2026-12-16
# (.toilet/2026-12-16_CLAUDE_QUOTE-CHECK-OWNERSHIP-BUG/BUG-REPORT.md): a write
# was matched to records by bare file name, so writing any REPORT.md selected
# every REPORT.md. Writes now match by full resolved path.


def _reports(ws):
    toilet = ws["records"].parent
    (ws["transcript"].parent / f"{OTHER}.jsonl").write_text(json.dumps(
        {"type": "user", "turnOrigin": "human", "message": {"role": "user", "content": "unrelated"}}) + "\n",
        encoding="utf-8")
    out = {}
    for d in ("a", "b"):
        (toilet / d).mkdir()
        out[d] = toilet / d / "REPORT.md"
        out[d].write_text(f'# R\n\nSession: `{OTHER}`.\n\noperator: "ship it from {d}"\n', encoding="utf-8")
    return out


def _tool_rows(ws, uses: list[tuple[str, dict]], cwd: str | None = None):
    rows = [{"type": "user", "timestamp": "2020-01-01T00:00:00Z", "turnOrigin": "human",
             "message": {"role": "user", "content": "commit the two files"}}]
    for i, (name, inp) in enumerate(uses):
        row = {"type": "assistant", "message": {"role": "assistant", "content": [
            {"type": "tool_use", "id": f"u{i}", "name": name, "input": inp}]}}
        if cwd:
            row["cwd"] = cwd
        rows.append(row)
    ws["transcript"].write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")


def test_writing_one_report_does_not_select_another_with_the_same_name(ws):
    r = _reports(ws)
    _tool_rows(ws, [("Write", {"file_path": str(r["a"]), "content": "x"})])
    reason = json.loads(_stop(ws)[1])["reason"]
    assert "ship it from a" in reason and "ship it from b" not in reason


def test_a_written_path_that_only_contains_the_name_does_not_select_it(ws):
    r = _reports(ws)
    _tool_rows(ws, [("Write", {"file_path": str(r["a"].parent / "OLD-REPORT.md.bak"), "content": "x"})])
    assert _stop(ws)[1].strip() == ""


def test_copy_into_a_directory_selects_the_file_it_lands_as(ws):
    r = _reports(ws)
    _tool_rows(ws, [("Bash", {"command": f'cp "{r["a"]}" "{r["b"].parent}/"'})])
    reason = json.loads(_stop(ws)[1])["reason"]
    assert "ship it from b" in reason and "ship it from a" not in reason


def test_relative_shell_target_resolves_against_the_records_cwd(ws):
    r = _reports(ws)
    _tool_rows(ws, [("Bash", {"command": "echo x >> REPORT.md"})], cwd=str(r["b"].parent))
    reason = json.loads(_stop(ws)[1])["reason"]
    assert "ship it from b" in reason and "ship it from a" not in reason


def test_relative_shell_target_in_another_directory_selects_nothing(ws):
    _reports(ws)
    _tool_rows(ws, [("Bash", {"command": "echo x >> REPORT.md"})], cwd=str(ws["records"]))
    assert _stop(ws)[1].strip() == ""
