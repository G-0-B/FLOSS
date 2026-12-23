# Shared updates for open items: design

- **Date:** 2026-12-19
- **Status:** approved by the operator on 2026-12-22. Built and in use since 2026-12-22, except the notices in section 4 and the changelog check in section 5, which wait for the operator's yes to the hook changes. Changes found while building are listed at the end. Plan: `docs/superpowers/plans/2026-12-22-open-items-shared-updates.md`.
- **Author:** Claude Code, Opus 5.5 (self-reported), session `831af6f4-e172-411e-a632-a872f1256880`
- **Measured against:** root repo `810c811`, FLOSS `e34c5d5`, and the 52 records in `C:/~shit/.toilet/open_items/` on 2026-12-19
- **Related item:** `2026-11-26_CLAUDE_OPEN-ITEMS-OPERATOR-VIEW-AND-BACKFILL.md#2` already lists "following cross-file SUPERSEDED pointers, and collapsing duplicates" as not done. The operator moved that item to this work on 2026-12-22.

## Why

The operator works across many sessions in several harnesses. Each session keeps its own list of open items, and the lists drift apart. The goal is one current state per item, whichever session did the work.

The cause is a rule. A session may not edit another session's record, so it writes corrections in its own (`README.md`, "Updating"). That rule prevents overwrites and should stay, but nothing carries a correction back to the original item.

| Measured on 2026-12-19 | Result |
|---|---|
| Items not closed | 350 of 613 |
| Of those, from the 2026-11-17 crosswalk file | 127, of which 111 were never checked |
| Rows its own changelog had already overtaken | 4 in that day's commit-readiness record: 1, 4 and 13 are finished but shown as `OPEN` or `UNKNOWN`, and 3 was answered by the operator but is shown as `BLOCKED` |
| Same work tracked in two records | About 13 pairs, by one reader's judgement. None are linked in the Relations column |
| `SUPERSEDED` rows that name no readable successor | 45 of 57 |

## Goals

1. Any session can report a change to any item without editing another session's record.
2. The board shows one current state per piece of work, and shows disagreements as conflicts.
3. A session learns that its items changed without having to ask.
4. New duplicates are caught when they are written.

**Not goals:** a new message channel (AD4M notes remain the way to message another harness), a replacement for the records, automatic assignment of work, or closing items without evidence.

**It has failed if** finished-looking items hide unfinished work, or agents have to keep up another list by hand.

## Approaches considered

| Approach | Trade-off | Outcome |
|---|---|---|
| **A. Shared updates file, combined by the board** | Small. Keeps the records and the no-editing rule. Needs one new command | **Chosen by the operator** |
| B. Let sessions edit each other's records | No new parts. Overwrites and lost context, which the current rule exists to prevent | Rejected |
| C. Move all items to a tracker such as [Beads](https://github.com/steveyegge/beads) or [Backlog.md](https://github.com/MrLesk/Backlog.md) | Gives shared ids and a ready-made tool. Every harness changes how it writes, and 613 rows with their evidence must be migrated | Not chosen. A cost judgement, not a finding that they don't work. Correction, 2026-12-22: Beads was half-tested here in November (installed, clean set-up; import, links, viewer and two writers not tested) and is on hold by the operator until the AD4M trial, see `2026-11-26_CLAUDE_OPEN-ITEMS-OPERATOR-VIEW-AND-BACKFILL.md#12`. Backlog.md was not tried |
| D. Keep items in AD4M, the coordination room or agentmemory | Already running. ADR-23 (proposed) keeps open-items records and plans to retire the room. The local AD4M bridge does not expose `instance_update`. The startup contract keeps task state out of agentmemory | Rejected |

In reuse-gate terms the verdict is **extend**: it extends the existing board, hook and records. If approach A fails its two-week review (below), try Beads before building anything more.

## Design

### 1. The updates file

`C:/~shit/.toilet/open_items/updates.jsonl` holds one JSON object per line and is only ever added to. An item's address stays `<record file>#<item number>`, which is already unique in all 52 records.

| Field | Meaning |
|---|---|
| `id`, `ts`, `by` | Update id, UTC time, and the reporting agent's `FLOSS_AGENT_ID` (self-reported) |
| `kind` | `report`, `confirm`, `reject` or `under` |
| `item` | The item it is about |
| `state`, `evidence`, `note` | For `report`: the new state, paths or commits, and one sentence |
| `row_sha` | For `report`: hash of the item's table row at the time |
| `target` | For `confirm` and `reject`: the update being answered. For `under`: the main item |
| `operator_quote` | For `confirm` and `reject` relayed from the operator: their exact words |

**All writes go through the command, which takes a lock.** In a test with 8 writers adding 200 lines each, plain appends left 1,355 valid lines of 1,600. With a lock file, all 1,600 survived and the longest wait was 0.07 seconds.

### 2. The command

`C:/~shit/tools/open-items-board/items.py`, Python standard library only, so any harness with a shell can use it.

| Command | Use |
|---|---|
| `find "<words>"` | Look for an existing item before adding one |
| `report <item> --state DONE --evidence <path or commit> --note "..."` | Say that someone's item changed |
| `under <item> <main item>` | Say that one item is tracked under another |
| `confirm <update>` / `reject <update> --note "..."` | Answer an update |
| `mine` | Unanswered updates and conflicts on this session's items |

It refuses unknown items, unknown states, links that form a loop, and a `confirm` from anyone but the session that owns the record, unless `--operator-quote` gives the operator's words. A `reject` follows the same rule, except that agents may withdraw their own updates. Agents whose shell lacks `FLOSS_AGENT_ID` pass `--as <id>`.

### 3. How the board works out the current state

| Situation | What the board shows |
|---|---|
| No updates | The row's own state |
| Reported closed (`DONE`, `SUPERSEDED`, `ABANDONED`), the evidence exists, and the row is unchanged since | **Reported done.** Leaves the open list and is counted separately, with the reporter's name |
| Reported closed, but no cited path or commit exists | Stays open, marked "reported without evidence" |
| Reported as another open state | Stays open and shows the reported state |
| Closed row reported as open again | Conflict, in the open list |
| Two unanswered reports disagree | Conflict, in the open list |
| Row changed after the report and now agrees | Settled |
| Row changed after the report and still disagrees | Conflict, in the open list |
| Report confirmed | The reported state |
| Report rejected | The row's own state, with the rejection visible |

Any doubt puts the item back in the open list. "The evidence exists" means a cited path is on disk or a cited commit is in the root or FLOSS repository. It does not show that the work is correct, which is why the item keeps the "reported" label until its owner or the operator confirms it.

**Items tracked under another** appear inside the main item and are not counted separately. If the main item is closed while one under it is still open, that is a conflict. Existing `supersedes` links are read the same way.

`ready_router.py` must use this combined state too, so it stops offering work that is already reported done.

### 4. Telling sessions

- **At startup** (`session_start_inject.py`): up to five lines naming this session's changed items and conflicts, or one line pointing to `items.py find` when there are none. It is capped at 600 bytes and placed before recalled memory, because about 1,790 bytes remain in the startup limit.
- **At the end of a turn** (the existing `record-freshness` reminder): the same list, once per new update. Several sessions stay open for weeks, so a startup notice alone would miss them.
- A record belongs to a session if its first 15 lines contain the session id. Two records with items contain none: the crosswalk and `2026-11-25_CODEX_OPEN-ITEMS-RECONCILIATION.md`. The Codex session should add its id.

Coverage follows the hooks each harness has today:

| Harness | Startup notice | End-of-turn notice |
|---|---|---|
| Claude, Codex, Antigravity | Yes | Yes |
| Grok | No | Yes |
| Hermes, OpenCode, OpenHuman | No | No. They run `items.py mine` |

### 5. Catching drift and duplicates when they are written

The end-of-turn reminder also checks the session's own record:

- **Changelog and table disagree:** a new changelog line names an item, but that row's text has not changed since the last check. Comparing rows avoids guessing from prose. A search for closing words in the changelogs was tried: several of its 15 hits were wrong (one read "#6 is NOT done"), and it missed item 3 above.
- **Possible duplicate:** a new row closely matches an item in another record and links to nothing. The reminder names the match and asks the agent to link it or say why it differs.

Both fire once and then let the session stop, like the current reminder. The current reminder skips sessions that wrote no files and accepts any session's record as fresh, so these checks need their own conditions. If any check fails internally, it stays silent and never blocks work.

`find` ranks by shared uncommon words. It placed the known twin in the top two for all 26 lookups across 13 pairs. That test flatters it, because the same scoring found those pairs. The build needs a second set of pairs chosen by reading.

### 6. Cleanup pass

1. Put the crosswalk's 127 open rows under `2026-11-22_CLAUDE_OPEN-ITEMS-INSTRUCTION-RESET.md#52`, which already tracks checking them. They stay readable and unchecked, but stop counting as 127 separate items.
2. Read each of the 13 likely duplicate pairs, then link the real ones.
3. Report commit-readiness items 1, 4 and 13 as done and item 3 as `OPEN`, after checking each one's evidence again.

No record is edited, so every step can be undone with a `reject`.

## Limits

- Agent names are not authenticated. An agent could confirm its own report under another name.
- The file exists only on this machine and is not in git, like the records beside it.
- It shows what was reported, not what is true.

## Done when

1. A report made in one harness appears on the board and in the owning session's next notice, shown live for Claude and one other harness.
2. Every row of the table in section 3 has a test, including the cases that must stay open.
3. The 8-writer test passes with no lost or broken lines.
4. On a copy of the commit-readiness record, adding its changelog lines without touching the rows flags items 1, 3, 4 and 13. Updating those rows clears the flags.
5. With the updates file missing, empty or damaged, the board still shows every record and says what is wrong.
6. Startup text stays within its 9,800-byte limit for every harness, with the startup contract uncut.
7. After cleanup, the board's open count is reported with each removed item traceable to an update.

**Two-week review:** keep it if sessions in at least two harnesses have used it and no finished-looking item turned out to be hiding open work. Otherwise remove it and try Beads.

## Build order

1. `items.py`, the combining rules and their tests.
2. Board page, `board.py --check` and `ready_router.py`.
3. Cleanup pass, which tests the rules on real data before any hook depends on them.
4. Hook changes in FLOSS. These affect every running session, so **they need a separate yes from the operator**.
5. One-line pointers in `README.md`, `SESSION-PROMPT.md` and the startup contract.

## Calls made while writing, for the operator to check

- The end-of-turn notice, added because long-running sessions never see a startup notice.
- The lock, added after the append test.
- `under` as the single way to link duplicates, replaced items and the crosswalk rows.
- Cleanup before hooks.

**Left to the builder:** internal code layout, the match threshold for duplicates (tuned on the second set of pairs), and the board's visual treatment of conflicts.

## Changes found while building (2026-12-22)

- **No automatic duplicate reminder.** No cut-off worked: one that caught 12 of 13 known pairs also flagged 53% of open rows. Goal 4 now depends on sessions running `find` first. `find` uses standard search ranking (BM25), which put the twin in the top 3 for all 14 pairs chosen by reading. Numbers: `C:/~shit/.toilet/2026-12-22_open-items-updates/MATCH-TUNING.md`.
- **A rejected "done" stays rejected.** If an owner rejects a closed report, another report that the item is closed shows as a conflict until the owner confirms it or changes the row.
- **Links can be answered.** Owners can confirm or reject a link, including one that comes from another record's Relations cell. Rejecting it covers every link to the same main item.
- **Evidence must be a file or a commit.** Folders, network paths and devices do not count.
- **Sessions that share a name** (for example `hermes`) do not replace or withdraw each other's reports. Use an agent id that contains the session id.
- **Work that depends on an item waits** until its closure is confirmed, not only reported.
