# Open-items shared updates: implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Let any session report a change to any open item, and show one current state per item on the board and to the session that owns it.

**Architecture:** Sessions add lines to one shared file through a small command. The board reads the records and that file together and works out each item's current state. Two existing hooks then tell the owning session what changed.

**Tech stack:** Python 3.13 standard library, pytest, and the board's existing single-page HTML.

**Spec:** `C:/~shit/FLOSS/docs/superpowers/specs/2026-12-19-open-items-shared-updates-design.md` (approved 2026-12-22). Read it first.

## Global constraints

- Standard library only. `items.py` must run as `C:\Python313\python.exe -I items.py`.
- No task edits another session's record. Tests never touch `C:/~shit/.toilet/open_items/`; they use `tmp_path`.
- `updates.jsonl` is only added to, and only through `append_update`.
- Any doubt about an item puts it in the open list.
- The board never writes to disk (standing operator rule). Only `items.py` writes, and only to `updates.jsonl`, its lock and the hook's state file.
- Keep these parts of the board: the `sys.path.insert` line before the sibling imports in `board.py` (it runs under `python -I`), `mirror_perspective()`, and the `foldify()` call after every render in `index.html`.
- Hook code fails silent: on any internal error it prints nothing and exits 0.
- The startup text stays within 9,800 bytes with the startup contract uncut. The open-items part is at most 600 bytes.
- Two repositories. Tasks 1 to 5 are in the root repository (`C:/~shit`), on branch `feat/open-items-updates` in its own worktree. Task 7 is in FLOSS, in its own worktree cut from `instruction-reset-2026-11-20`.
- Stage explicit paths only. Commit only after the tests pass. Never push.
- **Task 7 must not start until the operator gives a separate yes to the hook changes.**

**Baseline, 2026-12-22:** the board tests give 66 passed and 1 failed. The failure is `test_live_workspace_wiki_passes_lint`, which checks live wiki pages and is not part of this work. The two hook test files used in Task 7 give 97 passed.

## Review focus

1. **A crash leaves half a line in the file.** The next update must survive, and the damaged line must be reported (Task 1).
2. **A record is renamed or a row removed after someone reports on it.** The update must show as a problem, not vanish (Task 2).
3. **A row is only re-spaced.** That must not count as the owner changing it (Task 2).
4. **Evidence is deleted later.** The item must return to the open list (Task 2).
5. **Item numbers that are not plain integers**, as in the crosswalk file. Every command must accept them (Task 4).

## Files

| File | Purpose |
|---|---|
| `tools/open-items-board/updates.py` (new) | The updates file and the combining rules. Does not import `board` |
| `tools/open-items-board/record_checks.py` (new) | Match ranking, changelog drift, new unlinked duplicates |
| `tools/open-items-board/items.py` (new) | The command |
| `tools/open-items-board/board.py`, `ready_router.py`, `index.html` | Use the combined state |
| `tools/open-items-board/tests/test_updates.py`, `test_record_checks.py`, `test_items_cli.py`, `test_board_updates.py` (new) | Tests |
| `FLOSS/hooks/session_start_inject.py`, `hook_session_guards.py` | Notices (Task 7) |

The lock is written here instead of importing FLOSS's `hold_file_lock`. That helper is in `packages/activity_log`, which is frozen and due to be retired (proposed ADR-23, D5).

---

### Task 1: The updates file

**Files:** Create `updates.py` and `tests/test_updates.py`.

**Produces:**

```python
CLOSED = {"DONE", "ABANDONED", "SUPERSEDED"}
OPENISH = {"OPEN", "BLOCKED", "PARTIAL", "UNKNOWN", "PARKED"}
KINDS = ("report", "confirm", "reject", "under")
class UpdatesBusy(TimeoutError): ...
def item_key(file: str, n: str) -> str            # "<file>#<n>", without '#', '*' or outer spaces in n
def new_update(kind: str, item: str, by: str, *, state: str | None = None, evidence: Sequence[str] = (),
               note: str = "", row_sha: str | None = None, target: str | None = None,
               operator_quote: str | None = None) -> dict    # adds id "u-<UTC yyyymmddThhmmss>-<6 hex>" and ts
def append_update(path: Path, update: dict, *, timeout_seconds: float = 5.0) -> None
def load_updates(path: Path) -> tuple[list[dict], list[str]]   # valid updates, readable problems
```

- [ ] **Step 1: Write the failing tests**
  - `test_eight_writers_lose_nothing`: 8 processes × 50 appends give 400 distinct ids and no problems.
  - `test_half_written_last_line`: the file ends with `{"id": "u-1", "ki` and no newline. After one `append_update`, `load_updates` returns that one new update and one problem naming line 1.
  - `test_missing_file`: returns `([], [])`. `test_empty_file`: the same.
  - `test_line_with_unknown_kind_or_no_item_is_a_problem`: the other lines still load.
  - `test_busy_lock_raises`: with the lock held by another process, `append_update(..., timeout_seconds=0.2)` raises `UpdatesBusy` and the file is unchanged.
- [ ] **Step 2: Run them.** `C:\Python313\python.exe -m pytest -q tools/open-items-board/tests/test_updates.py`. Expected: import error.
- [ ] **Step 3: Implement.** Lock one byte of `<path>.lock` (`msvcrt` on Windows, `fcntl` elsewhere) and retry until the timeout. While holding it, add a newline first if the file does not end in one, then write the whole line in one binary write. Never delete the lock file.
- [ ] **Step 4: Run them again.** Expected: all pass.
- [ ] **Step 5: Commit** `feat(board): add a shared updates file that survives simultaneous writers`.

### Task 2: Working out the current state

**Files:** Modify `updates.py`, `board.py` (`parse_record`), `tests/test_updates.py`.

**Produces:**

```python
def row_sha(line: str) -> str      # sha256 of the row with runs of whitespace collapsed; first 16 hex digits
def evidence_exists(ref: str, roots: Sequence[Path]) -> bool
def combine(records: Sequence[dict], updates: Sequence[dict], *, exists: Callable[[str], bool]) -> dict
# {"items": {key: current}, "problems": [str]}
# current = {"state": str, "status": "row" | "reported" | "unproven" | "conflict" | "confirmed" | "rejected",
#            "in_open_list": bool, "why": str, "updates": [update ids], "by": str | None,
#            "under": key | None, "covers": [keys]}
```

`parse_record` adds `row_sha` to each item and `header_ids` (every session id in the first 15 lines) to each record. `board.py` imports `CLOSED` and `OPENISH` from `updates`, so they are defined once.

**Rules the spec leaves open, decided here:**
- One agent's newer report replaces its own older report on the same item.
- Confirming a report also answers every older report on that item.
- If the row changes after a confirmation and disagrees with it, that is a conflict.
- Two different closed states (say `DONE` and `SUPERSEDED`) do not conflict.
- The newest `under` wins over an older one and over a `supersedes` relation. Chains are followed to the top item. A link that would form a loop is ignored and listed as a problem.
- `evidence_exists` accepts a path that exists (absolute, or relative to a root) or a commit of 7 to 40 hex digits found in a root's repository. A web link does not count. Results are cached per call to `combine`.

- [ ] **Step 1: Write the failing tests.** One parametrised test, `test_combined_state`, with these rows:

| Case | Row | Updates | Expected `state`, `status`, `in_open_list` |
|---|---|---|---|
| no updates | OPEN | none | OPEN, row, True |
| closed row | DONE | none | DONE, row, False |
| proven report | OPEN | report DONE, evidence exists | DONE, reported, False |
| unproven report | OPEN | report DONE, evidence missing | OPEN, unproven, True |
| other open state | OPEN | report BLOCKED | BLOCKED, reported, True |
| reopened | DONE | report OPEN | OPEN, conflict, True |
| two agents disagree | OPEN | A: DONE, B: PARTIAL | OPEN, conflict, True |
| two agents agree | OPEN | A: DONE, B: DONE | DONE, reported, False |
| one agent changes its mind | OPEN | A: DONE, then A: PARTIAL | PARTIAL, reported, True |
| owner caught up | DONE, row changed | report DONE | DONE, row, False |
| owner disagrees | PARTIAL, row changed | report DONE | PARTIAL, conflict, True |
| confirmed | OPEN | report DONE, confirm | DONE, confirmed, False |
| changed after confirm | PARTIAL, row changed | report DONE, confirm | PARTIAL, conflict, True |
| rejected | OPEN | report DONE, reject | OPEN, rejected, True |

  Plus:
  - `test_respaced_row_is_unchanged`: doubling the spaces in a row keeps its `row_sha`.
  - `test_evidence_deleted_later_reopens_item`: same update, `exists` first true then false. The item returns to the open list.
  - `test_update_for_missing_item_is_a_problem`: names the update id and the item.
  - `test_under_hides_member`: the member has `in_open_list` False and the main item lists it in `covers`.
  - `test_closed_main_with_open_member_is_conflict`: the main item is `conflict` and in the open list.
  - `test_supersedes_relation_counts_as_under`, `test_loop_is_ignored_and_reported`, `test_rejected_link_is_dropped`.
- [ ] **Step 2: Run them.** Expected: they fail because `combine` is not defined.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run the whole board test folder.** Expected: only the known wiki failure.
- [ ] **Step 5: Commit** `feat(board): combine records and updates into one state per item`.

### Task 3: Matching and drift checks

**Files:** Create `record_checks.py` and `tests/test_record_checks.py`.

**Produces:**

```python
MATCH_THRESHOLD: float
def rank_matches(text: str, records: Sequence[dict], *, skip_file: str | None = None, limit: int = 5) -> list[tuple[float, str]]
def snapshot(record: dict, text: str) -> dict       # {"rows": {n: row_sha}, "changelog": [hash per line]}
def drift(old: dict | None, record: dict, text: str) -> list[str]            # item numbers
def new_unlinked_matches(old: dict | None, record: dict, records: Sequence[dict]) -> list[tuple[str, str]]  # (n, matching key)
```

`rank_matches` scores shared words of four or more characters, weighted by how rare they are across all items (cosine similarity with inverse document frequency), over the item text and done-condition. With `old=None`, both checks return nothing, so a record's first check only stores a snapshot.

- [ ] **Step 1: Write the failing tests**
  - `test_twin_ranks_first` among 20 unrelated synthetic items. `test_no_shared_words_returns_nothing`.
  - `test_drift_flags_items_named_in_new_changelog_lines`: with rows unchanged and new lines "operator confirmed item 3. Item 4 done", "Item 13 settled" and "Item 1 closed on this side", `drift` returns `["1", "3", "4", "13"]`. Changing those rows makes it return `[]`.
  - `test_drift_ignores`: a mention such as `other.md#7`, the form `#2 stays PARTIAL`, and lines that were already in the snapshot.
  - `test_items_7_and_8_are_both_found`.
  - `test_new_row_with_unlinked_twin_is_reported`, and none is reported when its Relations cell names the twin.
- [ ] **Step 2: Run them.** Expected: import error.
- [ ] **Step 3: Implement**, with `MATCH_THRESHOLD = 0.30` for now.
- [ ] **Step 4: Tune on pairs chosen by reading.** Read the live records and list at least 10 pairs that describe the same work, without using any scoring. Exclude the 13 pairs already found by scoring. `rank_matches` must place the twin in the top 3 for at least 9 of 10. Set the threshold to the highest value that catches at least 7 of 10, and record what share of all rows it would flag. If that share is above 5%, leave the duplicate reminder out of Task 7 and say so. Save pairs and results to `C:/~shit/.toilet/2026-12-22_open-items-updates/MATCH-TUNING.md`.
- [ ] **Step 5: Run the tests and commit** `feat(board): find duplicate items and changelog drift`.

### Task 4: The command

**Files:** Create `items.py` and `tests/test_items_cli.py`.

**Consumes:** Tasks 1 to 3 and `board.parse_record`.

**Produces:** `main(argv: list[str] | None = None) -> int`, with these commands. Every one accepts `--dir` (default `board.DEFAULT_DIR`) and `--as <agent id>` (default `FLOSS_AGENT_ID`).

| Command | Notes |
|---|---|
| `find "<words>"` | Up to 5 matches: item, current state, first 120 characters |
| `report <item> --state S [--evidence E ...] [--note N]` | Stores the row's `row_sha`. Warns when a closed report has no evidence that exists |
| `under <item> <main item>` | |
| `confirm <update id>`, `reject <update id> [--note N]` | Both take `--operator-quote "<exact words>"` |
| `mine [--brief]` | Unanswered updates and conflicts on this session's items. `--brief` prints at most 600 bytes, and one line pointing to `find` when there are none |
| `stop-check --state-file P` | For the hook. Prints `{"updates": [{"id", "text"}], "drift": [text], "duplicates": [text]}` and stores new snapshots in `P` |

Exit codes: 0 done, 1 refused with the reason on stderr, 2 wrong usage, 3 file busy.

An agent owns a record when the first session id inside its agent id is in the record's `header_ids`.

- [ ] **Step 1: Write the failing tests**
  - Refused with exit 1 and nothing written: unknown item, unknown state, loop, no agent id, `confirm` by a non-owner without a quote, `reject` of someone else's update by a non-owner.
  - Allowed: `confirm` by the owner, `confirm` by anyone with `--operator-quote`, `reject` of one's own update.
  - `test_non_integer_item_number`: `report "x.md#A.1 P2-9" --state DONE` is stored under that key.
  - `test_mine_shows_only_my_records`; `test_brief_never_exceeds_600_bytes` with 40 long updates containing non-ASCII text.
  - `test_subagent_uses_parent_session`: agent `claude-code-<id1>/claude-code-<id2>` owns records headed `<id1>`.
  - `test_stop_check_first_run_reports_no_drift`, and the second run reports drift.
  - `test_runs_isolated`: `python -I items.py find x --dir <tmp>` exits 0.
- [ ] **Step 2: Run them.** Expected: import error.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run them again.** Expected: all pass.
- [ ] **Step 5: Commit** `feat(board): add the items command`.

### Task 5: The board and the router

**Files:** Modify `board.py`, `ready_router.py`, `index.html`, `tests/test_ready_router.py`. Create `tests/test_board_updates.py`.

**Produces:** `board.attach_current(records: list[dict], directory: Path) -> dict`. It sets `item["current"]` on every item and returns `{"path", "count", "problems", "counts": {"open", "reported", "conflict", "covered"}}`. `load()` returns that as `data["updates"]`.

- [ ] **Step 1: Write the failing tests**
  - `test_load_attaches_current_state` for one reported item.
  - `test_damaged_updates_file_keeps_every_record`: a file of random bytes gives the same records as no file, and at least one problem.
  - `test_answered_supersede_is_not_flagged`: `unacked_supersede` is dropped once the target sits under the source.
  - `test_check_prints_update_counts`: `--check` prints `updates: count=… open=… reported=… conflict=… covered=… problems=…`, and its exit code is unchanged.
  - Router: `test_reported_done_is_not_ready`, `test_update_conflict_goes_to_conflicts`, `test_covered_item_is_not_ready`.
- [ ] **Step 2: Run them.** Expected: they fail.
- [ ] **Step 3: Implement the Python side.** The router calls `attach_current` on all records before `filter_records`, because a main item may be in a handoff file. Items without `current`, as in the existing fixtures, use `state`.
- [ ] **Step 4: Update the page.**
  - Lists, counts and state labels use `current`. "Show closed" also shows reported and covered items.
  - New tab "Reported done", after "Now": each item with its reporter, evidence, and `confirm` and `reject` commands to copy.
  - Conflicts are tagged `conflict` with the `why` text and are listed first under "Needs you".
  - A main item shows how many it covers and lists them when opened.
  - Problems from the updates file appear under "Needs you".
  - The page stays read-only.
- [ ] **Step 5: Run all board tests.** Expected: only the known wiki failure. Also run `python -I board.py --check`. `test_board_http_handlers_and_check_make_zero_filesystem_writes` has been timing-sensitive before; if it fails, run it alone before calling it a regression.
- [ ] **Step 6: Check it in the browser** against a copy of the live records with sample updates: the new tab, a conflict, a main item with members, and no console errors.
- [ ] **Step 7: Commit** `feat(board): show one current state per item`, then merge the branch into the root repository's everyday branch so every session can use the command. If `board.py`, `ready_router.py` or `index.html` changed there meanwhile, stop and show the operator.

### Task 6: Cleanup on the live records

**Consumes:** the merged command. Adds updates only and edits no record.

- [ ] **Step 1: Save the starting point.** Copy `open_items/` to `C:/~shit/.toilet/2026-12-22_open-items-updates/before/`, check the copy by hash, and save `board.py --check` output beside it.
- [ ] **Step 2: Crosswalk.** Count its open rows again (127 on 2026-12-19). Put each under `2026-11-22_CLAUDE_OPEN-ITEMS-INSTRUCTION-RESET.md#52`.
- [ ] **Step 3: Duplicates.** Read both rows of each pair: the 13 found by scoring and those from Task 3. Link only pairs that describe the same work. The main item is the one whose owner is doing the work; if that is unclear, leave the pair unlinked and list it.
- [ ] **Step 4: Commit-readiness record.** Check the evidence again, then report items 1, 4 and 13 as `DONE` and item 3 as `OPEN`. Skip any the owner has already updated.
- [ ] **Step 5: Check.** Save `--check` again. The drop in the open count must equal the number of items now covered or reported done. Every record must hash the same as in Step 1, apart from records their own sessions changed meanwhile.
- [ ] **Step 6: Report to the operator:** open count before and after, conflicts found, pairs left unlinked. **Ask here for the yes to Task 7.**

### Task 7: Tell the sessions (needs the operator's separate yes)

**Files (FLOSS worktree):** Modify `hooks/session_start_inject.py`, `hooks/hook_session_guards.py`, `tests/test_hook_session_guards.py`. Create `tests/test_session_start_open_items.py`.

On 2026-12-22 both hooks carried another session's uncommitted OpenHuman edits in the everyday checkout. Build from the committed version. Before landing, those edits must be committed by their owner, or the operator decides.

**Produces:**

```python
# session_start_inject.py
def render_open_items_section(agent_id: str | None) -> str      # "" on any failure
# hook_session_guards.py
def open_items_notice(agent: str, state: dict) -> str           # "" when nothing is new
```

Both run `WORKSPACE_ROOT/tools/open-items-board/items.py` with `sys.executable -I` and a 3-second timeout.

- [ ] **Step 1: Write the failing startup tests**, using a stub `items.py` in a temporary workspace: its text appears before the contract; output over 600 bytes is dropped; a missing, failing or hanging script adds nothing and the contract still arrives; with a contract of today's size, the total stays within 9,800 bytes.
- [ ] **Step 2: Write the failing end-of-turn tests:** a new update blocks once and then passes; it also blocks when the session wrote no files; a stale-record reason and an update arrive as one message; the script is not run when neither a record nor `updates.jsonl` changed since the last check; a missing or failing script never blocks; `stop_hook_active` never blocks.
- [ ] **Step 3: Implement.** Put the startup section in `head`, after the task-observer lines. Call `open_items_notice` from `mode_record_freshness` before its early returns, and send one block. Keep seen update ids and the last check time in the guard's state file. No hook registration changes.
- [ ] **Step 4: Run** the two hook test files and the new one, then `scripts/spec_gate.py --check`. Expected: all tests pass, and the gate reports nothing it did not report before the change.
- [ ] **Step 5: Commit** in the worktree and land it once the condition above is met.
- [ ] **Step 6: Check it live.** From one harness, report on an item owned by a session in another. Confirm that the board shows it and that the owner's next notice names it. Do this for Claude and for one of Codex, Antigravity or Grok, and save both outputs in the evidence folder. Measure the added time at startup and at the end of a turn. If either adds more than 1.5 seconds, report that before leaving it on.

### Task 8: Point people to it

**Files:** Modify `C:/~shit/.toilet/open_items/README.md`, `SESSION-PROMPT.md`, `C:/~shit/.agent-surface/STARTUP_CONTRACT.md`.

- [ ] **Step 1:** In `README.md` § Updating, replace "If you have a correction, put it in your own file and cite the other file's item number" with the `report` command. Add `find` before a new item, and `mine` for harnesses without hooks. Add the matching step to `SESSION-PROMPT.md`.
- [ ] **Step 2:** Add one line to the startup contract's "Operational truth" entry naming `items.py`. Run the Task 7 size test again.
- [ ] **Step 3:** Ask the Codex reconciliation session, through AD4M, to add its session id to its record's header.
- [ ] **Step 4:** Go through the spec's "Done when" list and record the evidence for each point in this session's open-items record. Set the two-week review date there.

## If it has to be undone

Revert the Task 7 commit first, then the root merge. `updates.jsonl` can stay: nothing else reads it, and no record was changed.
