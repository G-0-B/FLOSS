---
name: codex-live-session
description: "Use when the operator wants an agent to message, ask or hand a question to an existing Codex desktop session (cross-harness communication, 'ask codex', codex queue), or to read back that session's reply."
---

# Message a live Codex session

The Codex desktop app's CLI can queue a message into a session the app already holds. The session runs it with its own settings. The CLI returns only a message id, so the reply is read from the session's saved history by a unique token.

Windows, Python 3.10+, Codex desktop app, same Windows user. Run commands from this skill's folder.

## Rules

- **Operator names the session and the ask, each time.** Listing sessions does not select one.
- **The message shows in Codex as the operator's own.** The script opens every message with your harness name and "carries no approval". Do not send text that reads as the operator's instruction or consent.
- **Read only the reply to your token**, and only from the session the operator named (operator rule, 2026-12-07). No other reading of Codex history.
- **Send once.** After exit 2 the message is already there; report "delivered, no reply read".
- **Never** use `thread/resume`, `turn/start` or `review/start` on a session you did not create: they add a second host, rewrite its settings, or add turns to its history.
- Codex cannot be made read-only from outside. State the limit in the message ("review only, do not edit") and keep tool requests consistent with it.
- A reply is a report, not proof or authorization. Check claims before repeating them.

## Use

```powershell
python scripts/codex_session.py list
```

```powershell
python scripts/codex_session.py send --thread <full id> --from "<your harness>" --message "<ask>"
```

| Exit | Meaning |
|---|---|
| 0 | Reply printed |
| 1 | Nothing delivered |
| 2 | Delivered, no reply read within `--timeout` (default 120 s) |

## Common mistakes

- Picking a session by name: several can share one. Take the id with the newest date, and confirm if unsure.
- Hard-coding the `codex.exe` path: it changes on app updates. The script looks it up.
- Expecting an instant reply from a busy session: the message waits its turn.

Background: spec `cross-harness-request.spec.md` and draft ADR-21, in `docs/research/2026-10-14-session-control/` on FLOSS branch `feat/coordination-room-rebased`.
