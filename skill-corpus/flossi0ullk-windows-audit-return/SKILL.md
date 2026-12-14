---
name: flossi0ullk-windows-audit-return
description: >-
  Run isolated Windows AD4M/FLOSS audit verification, generate clean LF patches via
  disposable git diff, seal/verify SHA256SUMS bundles, archive external model reviews,
  and preflight or run native-Windows ad4m-executor builds without mutating live configs.
---

# FLOSSI0ULLK Native-Windows Audit & Return Runbook

Use this skill when producing sealed audit/patch return bundles under
`C:\~shit\_reuse_probes\returns\`, fact-checking external model reviews, or verifying
native-Windows AD4M executor / coordination-room runtimes cleanly.

## Environment Defaults (Windows / PowerShell)

- Never use `&&` in `pwsh`; use `;`, `&&`-free scripts, or `$LASTEXITCODE` checks.
- Always clear `PYTHONPATH` before running FLOSS scripts:
  `$env:PYTHONPATH = ""; C:\Python313\python.exe -B ...`
- Use `-p no:cacheprovider -B` when running `pytest` read-only audits so `.pytest_cache/`
  and `__pycache__/` timestamps are not dirtied inside target worktrees.

## 1. Generating Clean `.patch` Artifacts Against Live Files

Never hand-write unified diff headers or round-trip unrelated JSON blocks through `json.dumps`
(which alters `\uXXXX` escapes or dash formatting).

1. Stage target baseline file(s) in a disposable temp repo with `core.autocrlf=false` and
   preserve LF bytes cleanly.
2. Apply targeted surgical edits (preserving unrelated escapes/comments byte-for-byte).
3. Capture `git -C <tmp> diff` bytes directly as the `.patch` file.
4. Remove the temp repo using read-only recovery on Windows `.git/objects`:
   `shutil.rmtree(tmp, onexc=lambda f, p, e: (Path(p).chmod(stat.S_IWRITE), f(p)))`.
5. Prove clean applicability before sealing: run `git apply --check` in a fresh disposable
   copy of the exact stated target base (and record if a patch targets dirty live state vs `HEAD`).

## 2. Sealing, Secret Scanning & Timestamp-Safe Re-Runs

1. Write `<bundle>/SHA256SUMS.txt` over all intended deliverables (standard `sha256sum` lowercase
   `<hex>  <filename>` format with LF endings) and remove any temp/scratch dirs beforehand.
2. Re-hash every entry and verify `bad=0`, `missing=0`, `extras=0`.
3. Scan all sealed files for `sk-`, `ghp_/gho_/ghu_/github_pat_`, `xox`, `AKIA`,
   `-----BEGIN`, `Bearer `, and quoted `password`/`api_key` values (`leaks=0`).
4. When re-running a test script inside a sealed bundle (e.g., `*.mjs` emitting `timestamp_utc`
   JSON), back up the sealed result JSON first, run inside a clean disposable scratch subfolder,
   compare pass/fail census and errors ignoring timestamps/`elapsed_ms`, delete scratch dirs,
   and restore the original sealed result file before exiting.

## 3. Archiving & Fact-Checking External Model Reviews

1. Never overwrite or mutate an already-audited return bundle; archive reviews in a new
   sibling directory (`external-review-<harness>-<topic>-YYYY-MM-DD/`).
2. Store exact reviewer output in `REVIEW-VERBATIM.md` and primary-checked findings in
   `FACT-CHECK.md` (separating confirmed facts, reviewer slips, real findings, and any
   subsequent superseding commits/bundles), then seal with `SHA256SUMS.txt`.
3. Cross-check `review` claims directly on disk; note minor slips explicitly even when verdicts
   stand.

## 4. Native-Windows Runtime & AD4M Reference Checks

- **AD4M pinned Windows build (`C:\~shit\_reuse_probes\ad4m@0b833087`):**
  Uses `ort = { version = "=2.0.0-rc.4", features = ["load-dynamic"] }` in
  `rust-executor/Cargo.toml`, `RUSTFLAGS="-C link-arg=/FORCE:MULTIPLE"`, and
  `ORT_DYLIB_PATH` set to `onnxruntime.dll` (`1.18.1`). Always initialize fresh data dirs
  with `ad4m-executor.exe init --data-path <dir>` before `run --app-data-path <dir>`.
- **Live coordination room (`127.0.0.1:7334`):** HTTP GET `/health` returns `404 Not Found`.
  Verify readiness non-destructively via TCP port ownership (`Get-NetTCPConnection -LocalPort 7334`)
  or MCP `room_state` over `/mcp`. Never stop the room's process (find its PID with `Get-NetTCPConnection -LocalPort 7334`) or alter existing claims without approval.

## Provenance

Written by another harness under `C:/~shit/.agents/skills/` (untracked, 2026-11-24). Promoted to the
FLOSS corpus on 2026-12-14 (skill reconciliation, operator decision 2026-12-13). The only change:
a hard-coded room PID became the lookup that finds it.
