# Review record: ADR-23, revision 14 (2026-12-25)

Artifact: `docs/adr/ADR-23-ad4m-first-semantic-layer.md` at commit `91f4f94`, SHA-256 `bce4668adfdf931e330f7654bf4f9b97b6253b817427c71c97783a233fabac63`. Author's harness: Claude Code.

The reviewers read a copy without the one header line that lists earlier reviews (SHA-256 `8d7a41c7f7a275b3c9fc6cf2ab89e46c4101eff02ad9d75cdead79a7c1c4678d`). Nothing else differed.

## Lane A

| Harness | Model | Verdict | Seen before |
|---|---|---|---|
| Antigravity, a fresh subagent | Gemini, "pro"; checked by the session that started it | APPROVE | No review or verdict. Its start-up context named some file names |
| Hermes, a fresh run | grok-4.7 (as reported) | APPROVE | No review or verdict |

Both say a reader who follows the page would do nothing unsafe, and that the direction is right: AD4M is tested first, the local room and activity log stay the record.

## Not counted

- **Codex: HOLD.** It asked not to be counted, because its start-up context held a summary of a review of revision 2. Its points: IPv6 had not been checked (done afterwards, below); the reviewed copy and the file differ by a line (stated above); the waiver in the Acceptance section goes beyond ADR-18 (not used).
- **Eight free OpenCode models** read the page with other changes. Seven called it sound; one misread "local only" in the evidence line. Author's harness started them.
- Earlier revisions: eighteen reviews of 1, 2, 5, 6 and 7, all hold; 9 to 13 were reviewed on 2026-12-25.

## Alternatives the reviewers weighed

A Holochain module of our own (better checks, far more to build), Oxigraph or rdflib with pySHACL (better for data that stays on one machine), Matrix (messaging, not assessed), KERI and Rekor (identity logs only). None displaces AD4M as the first to test. For schemas and links that never leave one machine, look at Oxigraph or rdflib first.

## Conditions in the page

The AD4M program is blocked in the operator's firewall. A second device got no answer over IPv4, and a control program answered. Over IPv6 the same holds from a Linux system on the same computer; no separate device was tried over IPv6. Reading, writing and wake-ups on the computer itself still work.

## Notes kept for the next revision

- Say that the firewall blocks the program, not two port numbers, and check again after a temporary unblock.
- "On one account" should read "on one copy". "Not only this machine's own" should read "not only loopback".
- Name something that a sender could not have written, such as the operator's own chat message.
- Say that the consensus gateway is switched off and that ADR-12 is still a draft.
- After a rotation, a device key stays valid unless the rotation names it.

## After the review

The status line, the review line and one sentence at the top of the Acceptance section were changed to record the decision. The decisions D1 to D6 are as reviewed.

Raw reviews are local only: `.toilet/publish-2026-12-24/antigravity-fresh-reviews-2026-12-25/` (SHA-256 `14ea0e0cbf2f5affd13fb69af9751cf2363295c9340eeae467e54483e5347989`) and `.toilet/publish-2026-12-24/adr23-rev14-blind/`.
