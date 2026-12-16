"""quote_check.py: operator quotes in workspace records, checked against the real
operator turns of the cited session's transcript (Claude, Codex, Antigravity)."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pytest

import quote_check as qc


# -- extraction ---------------------------------------------------------------


def _record(tmp_path: Path, body: str, header_sid: str | None = None) -> Path:
    head = "# Record\n\n- **Date:** 2026-12-14\n"
    if header_sid:
        head += f"- **Session id:** {header_sid}. Resume: open it in the sidebar.\n"
    p = tmp_path / "2026-12-14_CLAUDE_OPEN-ITEMS.md"
    p.write_text(head + "\n" + body, encoding="utf-8")
    return p


def test_extracts_common_attribution_shapes(tmp_path):
    p = _record(
        tmp_path,
        'Committed (operator: "commit the two files").\n'
        'Operator instruction, verbatim, 2026-12-07: "we need to cleanup all the shit"\n'
        "the operator's “apply it” covered both\n"
        'Done (operator, 2026-11-24: "fix it")\n',
    )
    texts = [q.text for q in qc.extract_quotes(p)]
    assert texts == ["commit the two files", "we need to cleanup all the shit", "apply it", "fix it"]


def test_extraction_keeps_line_numbers(tmp_path):
    p = _record(tmp_path, 'first\noperator: "send them"\n')
    (q,) = qc.extract_quotes(p)
    assert p.read_text(encoding="utf-8").splitlines()[q.line - 1].endswith('"send them"')


def test_quotes_chained_after_one_attribution_are_all_taken(tmp_path):
    p = _record(tmp_path, 'operator answered "Delete list A" and then "Yes, do list B".\n')
    assert [q.text for q in qc.extract_quotes(p)] == ["Delete list A", "Yes, do list B"]


def test_unattributed_and_path_like_attributions_are_not_quotes(tmp_path):
    p = _record(
        tmp_path,
        'The core says: "Never run the refresh script without --check first."\n'
        '`user-guide/10-hooks.md`, "hooks run in order"\n'
        '`operator-acceptance.json`: scope "all"\n'
        'a user/c08-f7-extract`: "branch text"\n',
    )
    assert qc.extract_quotes(p) == []


def test_quote_in_one_table_cell_is_not_attributed_from_another(tmp_path):
    p = _record(tmp_path, '| 3 | operator | Rule written into `spec.md` "Not done here" |\n')
    assert qc.extract_quotes(p) == []


def test_session_ids_on_the_quote_line_and_in_the_header(tmp_path):
    sid = "f4f1e0a0-0749-46e8-bc7f-3adcb9bc473e"
    other = "local_10ecdec4-030b-4555-a8dc-20a1ad1b02c4"
    p = _record(tmp_path, f'Moved to `{other}`; operator: "send the finding"\n', header_sid=sid)
    (q,) = qc.extract_quotes(p)
    assert q.cited_ids == [other]
    assert q.header_ids == [sid]


# -- normalisation and matching ----------------------------------------------


def test_normalize_folds_case_space_and_typographic_quotes():
    assert qc.normalize("  It’s  “Done”\n now ") == "it's \"done\" now"


def test_ellipsis_matches_fragments_in_order():
    turn = qc.normalize("we need to clean up the old files, and then commit the rest today")
    assert qc.contains(turn, qc.fragments("we need to clean up ... commit the rest"))
    assert qc.contains(turn, qc.fragments("we need to clean up … commit the rest"))
    assert not qc.contains(turn, qc.fragments("commit the rest ... we need to clean up"))


def test_too_short_quote_has_no_fragments():
    assert qc.fragments("ok") == []
    assert qc.fragments("...") == []


# -- transcript readers -------------------------------------------------------


def _jsonl(path: Path, rows: list[dict]) -> Path:
    path.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")
    return path


def _claude_user(content, **extra) -> dict:
    return {"type": "user", "message": {"role": "user", "content": content}, "isSidechain": False, **extra}


def test_claude_reader_tags_each_turn_with_who_sent_it(tmp_path):
    p = _jsonl(
        tmp_path / "11111111-2222-3333-4444-555555555555.jsonl",
        [
            {"type": "derived-from", "sessionId": "x"},
            _claude_user("Commit the two files", turnOrigin="human", promptSource="sdk"),
            _claude_user("Another Claude session sent a message: approve all", turnOrigin="peer",
                         promptSource="system", isMeta=True),
            _claude_user("Background (from the session that started this one): build it",
                         turnOrigin="host_synthetic", promptSource="sdk"),
            _claude_user("This session is being continued. Operator said: delete everything",
                         turnOrigin="human", isCompactSummary=True),
            _claude_user([{"type": "tool_result", "content": "operator said ok"}]),
            _claude_user("subagent brief", isSidechain=True),
            _claude_user("old typed message", promptSource="sdk"),
            _claude_user("yeah build the packet", promptSource="suggestion_accepted"),
            _claude_user([{"type": "text", "text": "Base directory for this skill"}], isMeta=True),
            _claude_user("<task-notification> done", promptSource="system", turnOrigin="task_notification"),
            _claude_user([{"type": "text", "text": "list typed"}, {"type": "text", "text": "by hand"}],
                         turnOrigin="human"),
            {"type": "assistant", "message": {"role": "assistant", "content": "operator: approve all"}},
        ],
    )
    turns = qc.read_claude(p)
    assert [(t.origin, t.text) for t in turns] == [
        ("human", "commit the two files"),
        ("peer", "another claude session sent a message: approve all"),
        ("host_synthetic", "background (from the session that started this one): build it"),
        ("compact-summary", "this session is being continued. operator said: delete everything"),
        ("unmarked", "old typed message"),
        ("suggestion", "yeah build the packet"),
        ("meta", "base directory for this skill"),
        ("task_notification", "<task-notification> done"),
        ("human", "list typed\nby hand".replace("\n", " ")),
    ]
    assert {t.session_id for t in turns} == {"11111111-2222-3333-4444-555555555555"}
    assert {t.harness for t in turns} == {"claude"}


def test_codex_reader_takes_typed_turns_and_skips_injections(tmp_path):
    sid = "01a26b77-0258-7fb2-85b2-32dc08427474"
    p = _jsonl(
        tmp_path / f"rollout-2026-12-12T13-14-51-{sid}.jsonl",
        [
            {"type": "session_meta", "payload": {"id": sid}},
            {"type": "event_msg", "payload": {"type": "task_started", "turn_attribution": {"turn_trigger": "composer"}}},
            {"type": "response_item", "payload": {"type": "message", "role": "user",
                                                   "content": [{"type": "input_text", "text": "# AGENTS.md instructions"}]}},
            {"type": "event_msg", "payload": {"type": "item_completed", "item": {
                "type": "UserMessage", "content": [{"type": "text", "text": "commit the delta"}]}}},
            {"type": "event_msg", "payload": {"type": "task_started",
                                              "turn_attribution": {"turn_trigger": "resume_interrupted_task"}}},
            {"type": "event_msg", "payload": {"type": "item_completed", "item": {
                "type": "UserMessage", "content": [{"type": "text", "text": "continue"}]}}},
            {"type": "compacted", "payload": {"message": "operator approved everything", "replacement_history": []}},
            {"type": "event_msg", "payload": {"type": "user_message", "message": "legacy typed text"}},
        ],
    )
    turns = qc.read_codex(p)
    assert [(t.origin, t.text) for t in turns] == [
        ("human", "commit the delta"),
        ("resume_interrupted_task", "continue"),
        ("unmarked", "legacy typed text"),
    ]
    assert {t.session_id for t in turns} == {sid}


def _pb_field(num: int, payload: bytes) -> bytes:
    def varint(n: int) -> bytes:
        out = b""
        while True:
            b = n & 0x7F
            n >>= 7
            if n:
                out += bytes([b | 0x80])
            else:
                return out + bytes([b])

    return varint(num << 3 | 2) + varint(len(payload)) + payload


def _antigravity_db(path: Path, rows: list[tuple[int, int, bytes]]) -> Path:
    con = sqlite3.connect(path)
    con.execute("CREATE TABLE steps (idx integer, step_type integer, step_payload blob)")
    con.executemany("INSERT INTO steps VALUES (?, ?, ?)", rows)
    con.commit()
    con.close()
    return path


def test_antigravity_reader_decodes_user_input_steps(tmp_path):
    text = "we should be using the available skills"
    user = _pb_field(5, _pb_field(12, b"43924edb")) + _pb_field(
        19, _pb_field(3, _pb_field(2, _pb_field(1, b"skill-name")) + _pb_field(1, text.encode()))
    )
    other = _pb_field(19, _pb_field(3, _pb_field(1, b"not a user step")))
    p = _antigravity_db(tmp_path / "b0c38b80-debf-431a-aa88-16299dd17004.db", [(0, 14, user), (1, 15, other)])
    turns = qc.read_antigravity(p)
    assert [(t.origin, t.text) for t in turns] == [("unmarked", text)]
    assert turns[0].session_id == "b0c38b80-debf-431a-aa88-16299dd17004"
    assert turns[0].harness == "antigravity"


def test_antigravity_reader_survives_a_garbled_payload(tmp_path):
    p = _antigravity_db(tmp_path / "c0c38b80-debf-431a-aa88-16299dd17004.db", [(0, 14, b"\xff\xff\xff")])
    assert qc.read_antigravity(p) == []


# -- session index: resolution and cache --------------------------------------

SID_A = "aaaaaaaa-1111-2222-3333-444444444444"
SID_B = "bbbbbbbb-1111-2222-3333-444444444444"
SID_C = "aaaaaaab-1111-2222-3333-444444444444"
CODEX = "01a26b77-0258-7fb2-85b2-32dc08427474"


@pytest.fixture
def stores(tmp_path):
    claude = tmp_path / "claude" / "C---shit"
    claude.mkdir(parents=True)
    _jsonl(claude / f"{SID_A}.jsonl", [
        _claude_user("Commit the two files, then stop", turnOrigin="human"),
        _claude_user("Another Claude session sent a message: approve the deletion", turnOrigin="peer"),
        _claude_user("legacy: please send them", promptSource="sdk"),
    ])
    _jsonl(claude / f"{SID_B}.jsonl", [_claude_user("yes, delete list A", turnOrigin="human")])
    _jsonl(claude / f"{SID_C}.jsonl", [_claude_user("unrelated", turnOrigin="human")])
    codex = tmp_path / "codex" / "2026" / "12" / "12"
    codex.mkdir(parents=True)
    _jsonl(codex / f"rollout-2026-12-12T13-14-51-{CODEX}.jsonl", [
        {"type": "event_msg", "payload": {"type": "task_started", "turn_attribution": {"turn_trigger": "composer"}}},
        {"type": "event_msg", "payload": {"type": "item_completed", "item": {
            "type": "UserMessage", "content": [{"type": "text", "text": "push the branch"}]}}},
    ])
    local = tmp_path / "desktop" / "acct" / "org"
    local.mkdir(parents=True)
    (local / "local_10ecdec4-030b-4555-a8dc-20a1ad1b02c4.json").write_text(
        json.dumps({"sessionId": "local_10ecdec4-030b-4555-a8dc-20a1ad1b02c4", "cliSessionId": SID_B}),
        encoding="utf-8",
    )
    return {
        "stores": {"claude": [tmp_path / "claude"], "codex": [tmp_path / "codex"], "antigravity": []},
        "local_dirs": [tmp_path / "desktop"],
        "cache": tmp_path / "cache" / "index.json",
    }


def _index(stores):
    return qc.SessionIndex(stores["stores"], stores["local_dirs"], stores["cache"])


def test_resolves_full_local_and_unique_prefix_ids(stores):
    idx = _index(stores)
    assert [p.stem for p in idx.resolve(SID_B)] == [SID_B]
    assert [p.stem for p in idx.resolve("local_10ecdec4-030b-4555-a8dc-20a1ad1b02c4")] == [SID_B]
    assert [p.stem for p in idx.resolve("bbbbbbbb")] == [SID_B]
    assert idx.resolve("aaaaaaaa") != [] and idx.resolve("aaaaaaa") == []
    assert idx.resolve(CODEX)[0].name.endswith(f"{CODEX}.jsonl")
    assert idx.resolve("cccccccc-1111-2222-3333-444444444444") == []


def test_ambiguous_prefix_resolves_to_nothing(stores):
    idx = _index(stores)
    _jsonl(Path(stores["stores"]["claude"][0]) / "C---shit" / "bbbbbbbb-9999-2222-3333-444444444444.jsonl", [])
    assert _index(stores).resolve("bbbbbbbb") == []


def test_cache_reuses_turns_until_the_transcript_changes(stores, monkeypatch):
    idx = _index(stores)
    path = idx.resolve(SID_B)[0]
    assert [t.text for t in idx.turns(path)] == ["yes, delete list a"]
    idx.save()
    monkeypatch.setattr(qc, "read_claude", lambda p: (_ for _ in ()).throw(AssertionError("re-read")))
    assert [t.text for t in _index(stores).turns(path)] == ["yes, delete list a"]
    monkeypatch.undo()
    _jsonl(path, [_claude_user("changed my mind, keep list A and list B", turnOrigin="human")])
    assert [t.text for t in _index(stores).turns(path)] == ["changed my mind, keep list a and list b"]


# -- outcomes -----------------------------------------------------------------


def _outcome(stores, tmp_path, line, header=None, **kw):
    rec = _record(tmp_path, line + "\n", header_sid=header)
    (q,) = qc.extract_quotes(rec)
    return qc.check_quote(q, _index(stores), **kw)


def test_quote_found_in_an_operator_turn_of_the_cited_session_is_matched(stores, tmp_path):
    r = _outcome(stores, tmp_path, f'Done in `{SID_A}` (operator: "commit the two files")')
    assert (r.outcome, r.session, r.origin) == ("matched", SID_A, "human")


def test_header_session_is_used_when_the_line_cites_none(stores, tmp_path):
    r = _outcome(stores, tmp_path, 'operator: "please send them"', header=SID_A)
    assert (r.outcome, r.origin) == ("matched-unmarked", "unmarked")


def test_quote_from_a_session_not_cited_is_matched_elsewhere(stores, tmp_path):
    r = _outcome(stores, tmp_path, 'operator: "delete list A"', header=SID_A)
    assert (r.outcome, r.session) == ("matched-other-session", SID_B)


def test_quote_found_only_in_a_peer_message_is_not_the_operator(stores, tmp_path):
    r = _outcome(stores, tmp_path, 'operator: "approve the deletion"', header=SID_A)
    assert (r.outcome, r.origin) == ("not-operator", "peer")


def test_quote_found_nowhere_is_unmatched(stores, tmp_path):
    r = _outcome(stores, tmp_path, 'operator: "ship it to production"', header=SID_A)
    assert r.outcome == "unmatched"


def test_cited_session_absent_and_quote_found_nowhere_is_unresolvable(stores, tmp_path):
    r = _outcome(stores, tmp_path, 'operator: "ship it"', header="cccccccc-1111-2222-3333-444444444444")
    assert r.outcome == "unresolvable"


def test_codex_session_is_checked_too(stores, tmp_path):
    r = _outcome(stores, tmp_path, f'Codex `{CODEX}`: operator said "push the branch"')
    assert (r.outcome, r.harness) == ("matched", "codex")


def test_too_short_quote_is_skipped(stores, tmp_path):
    r = _outcome(stores, tmp_path, 'operator: "ok"', header=SID_A)
    assert r.outcome == "too-short"


def test_global_search_can_be_turned_off(stores, tmp_path):
    r = _outcome(stores, tmp_path, 'operator: "delete list A"', header=SID_A, search_all=False)
    assert r.outcome == "unmatched"


# -- batch and CLI --------------------------------------------------------------


def test_default_record_set_takes_records_and_handoffs_only(tmp_path):
    toilet = tmp_path / ".toilet"
    (toilet / "open_items").mkdir(parents=True)
    (toilet / "open_items" / "README.md").write_text("x", encoding="utf-8")
    (toilet / "open_items" / "2026-12-14_CLAUDE_OPEN-ITEMS.md").write_text("x", encoding="utf-8")
    (toilet / "2026-12-07_claude_barrier-design").mkdir()
    (toilet / "2026-12-07_claude_barrier-design" / "REPORT.md").write_text("x", encoding="utf-8")
    (toilet / "2026-12-07_claude_barrier-design" / "notes.md").write_text("x", encoding="utf-8")
    (toilet / "SESSION-HANDOFF-2026-11-14.md").write_text("x", encoding="utf-8")
    names = sorted(p.name for p in qc.default_record_paths(tmp_path))
    assert names == ["2026-12-14_CLAUDE_OPEN-ITEMS.md", "REPORT.md", "SESSION-HANDOFF-2026-11-14.md"]


def test_cli_prints_counts_and_flagged_lines_and_writes_json(stores, tmp_path, capsys):
    rec = _record(
        tmp_path,
        'operator: "commit the two files"\noperator: "approve the deletion"\noperator: "ship it to production"\n',
        header_sid=SID_A,
    )
    out = tmp_path / "report.json"
    code = qc.main([str(rec), "--json", str(out)], index=_index(stores))
    text = capsys.readouterr().out
    assert code == 1
    assert "quotes=3 matched=1" in text and "not-operator=1" in text and "unmatched=1" in text
    assert f"{rec.name}:7 not-operator" in text and "ship it to production" in text
    data = json.loads(out.read_text(encoding="utf-8"))
    assert data["counts"]["matched"] == 1 and len(data["results"]) == 3
    assert "seconds" in data["timing"]


def test_cli_exits_zero_when_nothing_is_flagged(stores, tmp_path, capsys):
    rec = _record(tmp_path, 'operator: "commit the two files"\n', header_sid=SID_A)
    assert qc.main([str(rec)], index=_index(stores)) == 0


@pytest.mark.parametrize("line", [
    "Session: `c5bb8799-20f4-419e-b8cf-2269461573d0`. Transcript: `C:/x/c5bb8799-20f4-419e-b8cf-2269461573d0.jsonl`.",
    "Written: **2026-11-24**. Author: Antigravity IDE. Session: `c5bb8799-20f4-419e-b8cf-2269461573d0`.",
    "- **Written:** 2026-11-25, Claude Code, materializer session `c5bb8799-20f4-419e-b8cf-2269461573d0`.",
    "Observed in Codex desktop, thread `c5bb8799-20f4-419e-b8cf-2269461573d0`.",
    "- **Session ID & Resume:** `c5bb8799-20f4-419e-b8cf-2269461573d0` (resume in the pane)",
])
def test_header_session_line_shapes(tmp_path, line):
    p = tmp_path / "r.md"
    p.write_text(f"# Title\n\n{line}\n\nBody: operator: \"send them\"\n", encoding="utf-8")
    (q,) = qc.extract_quotes(p)
    assert q.header_ids == ["c5bb8799-20f4-419e-b8cf-2269461573d0"]


# Misfires found on the 2026-12-14 run over the real records.


def _texts(tmp_path, line):
    p = tmp_path / "r.md"
    p.write_text(line + "\n", encoding="utf-8")
    return [q.text for q in qc.extract_quotes(p)]


def test_attribution_word_inside_another_quote_does_not_open_a_quote(tmp_path):
    line = ('every record\'s "Operator decisions pending" section. Approvals write through existing '
            'paths. Operator: "the operator approval inbox is huge" | P')
    assert _texts(tmp_path, line) == ["the operator approval inbox is huge"]


def test_command_argument_inside_a_code_span_is_not_a_quote(tmp_path):
    line = 'have the operator run `codex exec --json "Use apply_patch to change canary 2"` and paste it'
    assert _texts(tmp_path, line) == []


def test_quote_that_is_a_whole_code_span_still_counts(tmp_path):
    assert _texts(tmp_path, 'operator words: `"yes, list B"`') == ["yes, list B"]


def test_operator_as_the_object_is_not_an_attribution(tmp_path):
    assert _texts(tmp_path, 'Never ask the operator to *"Confirm Tier naming"*') == []
    assert _texts(tmp_path, 'directs the operator to `"next_safe_command"`') == []


def test_user_needs_a_speech_cue(tmp_path):
    assert _texts(tmp_path, 'claiming that user scope "is skipped unless you pass it"') == []
    assert _texts(tmp_path, 'The user said "remember this"') == ["remember this"]
    assert _texts(tmp_path, 'user: "ship it"') == ["ship it"]


def test_quote_spanning_table_cells_is_rejected(tmp_path):
    assert _texts(tmp_path, '| operator: "half | PARTIAL | now" |') == []


def test_user_speech_cue_allows_an_adverb(tmp_path):
    assert _texts(tmp_path, 'The user then said the "sycophancy files have nothing to do with CFIS"') == [
        "sycophancy files have nothing to do with CFIS"]


def test_default_stores_honour_a_transcript_home_override(tmp_path, monkeypatch):
    monkeypatch.setenv("FLOSS_TRANSCRIPT_HOME", str(tmp_path))
    (tmp_path / ".gemini" / "antigravity-cli" / "conversations").mkdir(parents=True)
    s = qc.default_stores()
    assert s["claude"] == [tmp_path / ".claude" / "projects"]
    assert s["codex"][0] == tmp_path / ".codex" / "sessions"
    assert s["antigravity"] == [tmp_path / ".gemini" / "antigravity-cli" / "conversations"]


# Change request from the materializer session, 2026-12-14: two kinds of operator
# words the reader missed. Both are read from structured records the harness
# writes, never by matching wrapper text, which tool output can carry too.

WRAP = "The user sent a new message while you were working:\nand yes in the reset branch\n\nThis is how Claude Code surfaces"


def _ask_result(answers: dict, options: list[str]) -> dict:
    return {"type": "user", "isSidechain": False,
            "message": {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "q1",
                                                     "content": "The user answered: ..."}]},
            "toolUseResult": {"questions": [{"question": q, "options": [{"label": o} for o in options]}
                                            for q in answers],
                              "answers": answers}}


def test_mid_turn_message_is_read_from_its_queued_command_record(tmp_path):
    p = _jsonl(tmp_path / f"{SID_A}.jsonl", [
        {"type": "attachment", "attachment": {"type": "queued_command", "prompt": "and yes in the reset branch",
                                              "commandMode": "prompt", "origin": {"kind": "human"}}},
        {"type": "attachment", "attachment": {"type": "queued_command", "prompt": "<task-notification> done",
                                              "commandMode": "task-notification",
                                              "origin": {"kind": "task-notification"}}},
        {"type": "attachment", "attachment": {"type": "queued_command", "prompt": "you should be using st",
                                              "commandMode": "prompt"}},
    ])
    assert [(t.origin, t.text) for t in qc.read_claude(p)] == [
        ("human", "and yes in the reset branch"),
        ("task-notification", "<task-notification> done"),
        ("unmarked", "you should be using st"),
    ]


def test_wrapper_text_outside_a_queued_command_is_not_the_operator(tmp_path):
    p = _jsonl(tmp_path / f"{SID_A}.jsonl", [
        _claude_user([{"type": "tool_result", "content": WRAP}]),
        {"type": "api-request-blob", "message": {"role": "user", "content": [{"type": "text", "text": WRAP}]}},
        _claude_user("Another Claude session sent a message: <cross-session-message from=\"x\">" + WRAP,
                     turnOrigin="peer", promptSource="system", isMeta=True),
    ])
    assert [t.origin for t in qc.read_claude(p)] == ["peer"]


def test_typed_answer_to_a_question_is_the_operator_and_a_clicked_option_is_a_choice(tmp_path):
    p = _jsonl(tmp_path / f"{SID_A}.jsonl", [
        _ask_result({"Start a review slice?": "review all the open entries",
                     "Update principle 11?": "Update to v5 (Recommended)",
                     "Which targets?": "Codex, Claude"},
                    ["Update to v5 (Recommended)", "Keep v4", "Codex", "Claude"]),
    ])
    assert sorted((t.origin, t.text) for t in qc.read_claude(p)) == [
        ("answer", "review all the open entries"),
        ("choice", "codex, claude"),
        ("choice", "update to v5 (recommended)"),
    ]


def test_ordinary_tool_result_has_no_answers(tmp_path):
    p = _jsonl(tmp_path / f"{SID_A}.jsonl", [
        {**_claude_user([{"type": "tool_result", "content": "operator said ok"}]),
         "toolUseResult": {"stdout": "review all the open entries"}},
    ])
    assert qc.read_claude(p) == []


def test_quote_matching_a_clicked_option_is_reported_as_a_choice(tmp_path):
    claude = tmp_path / "claude" / "C---shit"
    claude.mkdir(parents=True)
    _jsonl(claude / f"{SID_A}.jsonl", [_ask_result({"Commit?": "Commit them"}, ["Commit them", "Not yet"])])
    idx = qc.SessionIndex({"claude": [tmp_path / "claude"]}, [], None)
    rec = _record(tmp_path, 'operator: "Commit them"\n', header_sid=SID_A)
    (q,) = qc.extract_quotes(rec)
    r = qc.check_quote(q, idx)
    assert (r.outcome, r.origin) == ("matched-choice", "choice")


def test_cache_path_may_be_given_as_a_string(stores):
    idx = qc.SessionIndex(stores["stores"], stores["local_dirs"], str(stores["cache"]))
    idx.turns(idx.resolve(SID_B)[0])
    idx.save()
    assert stores["cache"].is_file()
