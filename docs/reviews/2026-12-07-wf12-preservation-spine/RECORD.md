# WF12 r8 independent reuse review

Four independent model families assessed the same preservation design and separately reviewed the r8 status correction through three provider routes. Each follow-up was recorded against its original reviewer session and counted once.

The panel supports the compose decision for local capture, authenticated inventory, and exact-ref Git history verification. Existing scope limits cover full worktree reconstruction, containment, publication, and older reflog-only stash entries. The August 17 prior-art search requires refresh on or after December 16.

| Family | Surface | Requested or reported model | Session | Registry / capsule / manifest | Receipt SHA-256 |
| --- | --- | --- | --- | --- | --- |
| Google Gemini | Antigravity CLI | Gemini 4 Neon High requested alias | c5b7d984-08a0-4aa6-8bbd-68b96954cd03 | SUPPORT / SUPPORT / SUPPORT | 73e6aba47fbf4f4b4ff749a762fac370bd948a7a412091a3cdb30890264846fc |
| NVIDIA Nemotron | OpenCode | nemotron-3.5-super-vl-free | ses_dad4ad7b4ffeTRJdDhr2I66uKX | SUPPORT / SUPPORT / SUPPORT | 958135ad0367152e12a9c22725b7e593a7e5126ee312ac08ffd63e80b084101c |
| DeepSeek | OpenCode | deepseek-v4.1-flash-free | ses_dad4ad7b6ffekijy6ofTSHf2W2 | CONDITIONAL / SUPPORT / SUPPORT | f16f2f5a8dbfe352d561a6be2d83ec15f3724a9dc6217c7d85ae8c923fc194e7 |
| xAI Grok | Hermes CLI | grok-4.7 | local-1de6264967e39e21b4187b76412a602b573c011186b448cfeaf3f27b00b8b3f3 | CONDITIONAL / SUPPORT / SUPPORT | 755a6538be86407fd65a68f3be4c0a0b6d9124ac2ae2977bbf8e2c0d437e31cf |

## Review evidence

Antigravity and DeepSeek identified that a verification digest mismatch still advertised a forward command in r7. The r8 change and a real CLI regression show that live evidence blockers suppress forward commands while workflow-only blockers retain ordinary next steps.
- Google Gemini. Changed capsule from CONDITIONAL to SUPPORT after checking the exact fix. Found no remaining code blocker in r8.
- NVIDIA Nemotron. Confirmed live failures suppress forward guidance and checkpoint workflow blockers retain it.
- DeepSeek. Recomputed 24 frame hashes, confirmed exact delta and CLI, and changed status to SUPPORT. Registry compose merits hold, with reviewer-record, baseline registration and freshness conditions.
- xAI Grok. Supports the compose merits and status fix. Leaves the reviewer record, dated search and broader scope as conditions.

Reviewers considered native Git bundles, BagIt as an outer envelope, and filesystem backups. The compose decision retains exact Git object scope and the native capsule seal, then adds separately represented mutable planes. BagIt remains a compatible envelope. The current seal authenticates stored split-index files. A semantic consumer check of sidecar declarations remains outside this review's capture and inventory changes.

## Exact candidate bindings

- Base parent 575aea2cecd2f16afa65839bdda67594ea2946c8
- Packet SHA-256 60aef94788cc354aeeead7f686fe27f1c533d09e91ab2016b8f99ad52c14d09d
- Review delta SHA-256 24c1dbb189ac13076f9f248eb88b11e256fc88c321cd7b46e61027bd93e02572
- docs/specs/spec-registry.json SHA-256 3f003faa286aa06d7081d2aee68d2b54e0e9d95e1f2603419ef8c59c5494211e
- docs/superpowers/specs/preservation-capsule.schema.json SHA-256 ed76ad91d996872926b4c9767a1aadf86cf3c299bac13997bbef96510cda8e67
- docs/superpowers/specs/preservation-manifest.schema.json SHA-256 cac0ef5c2c7025df540bc43c886472615b57fdc4b66d92112d9bdbfede5c8bd5
- packages/preservation_spine/cli.py SHA-256 5ec67d6e32509d6d0821865c5a9b5f6bb8b97c5c9e827920433adb33d5df96bc

The full registry hash binds the candidate before the reviewer record was inserted and before the working registry overlay. Both schemas and all r8 candidate code bytes were preserved in the landing preview.
