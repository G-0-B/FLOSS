from __future__ import annotations

import hashlib
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "skill-corpus" / "flossi0ullk-orient" / "SKILL.md"
CHANGELOG = ROOT / "skill-corpus" / "flossi0ullk-orient" / "CHANGELOG.md"
# Pin on the reviewed evidence copy of the orient skill. It exists so the skill
# cannot drift silently -- an edit here has to be a deliberate act with a new pin,
# not a side effect of some sweep passing through.
#
# Re-pinned 2026-08-21. The previous value (491A2B37...) was the copy promoted in
# 5de8bb0 "feat: promote orient skill v0.3.4". e648c7a "docs: rename the canonical
# kernel to match its version (v1.3.1 -> v1.4.0)" then swept two lines of this file
# without updating the pin, so the contract has been red ever since. The diff is
# exactly those two kernel-filename references and nothing else; every content
# assertion below still passes, and FLOSSI0ULLK_Master_Metaprompt_v1_4_0_Kernel.md
# is the file that actually exists. The rename was right; the pin was stale.
#
# Re-pinned 2026-11-28. d5e909f "docs: keep truth status to capability claims
# across Kernel, primer, memory, spec and orient skill" (2026-11-24, operator
# correction) bumped the skill to v0.3.5 without re-pinning. Its diff is the
# truth-status slot (`Blocked` -> `Unverified`, capability claims only), the
# durable-write outcome moved to the action axis, and the 0.3.5 changelog entry.
#
# Re-pinned 2026-12-01 to v0.3.6 on chore/skill-upstream-sync-2026-12-01: ports the
# 2026-10-12 and 2026-11-06 observation reviews (archived observations 33, 45, 48):
# Step 0 resolves the main checkout from a root-repo worktree, Step 0.5 plan intake,
# one commit line per repository, and the ref-identity block. The 0.3.5 truth-status
# change is kept; the reviews' own "0.3.5" label became 0.3.6 because the corpus had
# already used 0.3.5 for that change.
#
# Re-pinned again 2026-12-01 to v0.3.7, same branch: adds "Working rules from
# observations", drafted text for open observations 0063-0091, for operator review.
#
# Re-pinned 2026-12-03, still v0.3.7: the operator-approved draft review drops the
# working rules the shared core already states (observations 0079, 0080, 0085, 0090,
# 0091) and trims the st rule. Branch chore/skill-draft-review-2026-12-03.
#
# Re-pinned 2026-12-12 to v0.3.8: Step 2.6 stops counting model families as
# independent votes (observation 0112, operator-approved). CONSENSUS needs three
# attempts through distinct harnesses meeting a stated quality floor; otherwise
# SINGLE STRONG REVIEWER PREFERRED or BLOCKED. The skeleton slot "successful
# independent families" became "successful attempts", plus harness/tool access
# and quality-floor slots.
#
# Re-pinned 2026-12-14 to v0.3.9 on chore/skill-reconcile-2026-12-14: the Git Bash
# `C:/` path rule (observation 0105) and the prior_work_search.py pointer
# (observation 0063), with their changelog entries.
#
# To re-pin deliberately:
#   python -c "import hashlib,pathlib;print(hashlib.sha256(pathlib.Path(
#     'skill-corpus/flossi0ullk-orient/SKILL.md').read_bytes()).hexdigest().upper())"
# Re-pinned 2026-12-21 to v0.3.10 for the approved upload-only intake route.
EXPECTED_SHA256 = "E5790F07AC7267EFABC3CA2C5A7B57466047135B43C41FA633699495E343CACB"


def test_canonical_orient_skill_matches_approved_copy() -> None:
    skill_bytes = SKILL.read_bytes()
    skill_text = skill_bytes.decode("utf-8")

    assert hashlib.sha256(skill_bytes).hexdigest().upper() == EXPECTED_SHA256
    assert "version: 0.3.10" in skill_text

    for required_text in (
        "Mandatory response/output skeleton",
        "Fact: <observed artifact or output>",
        "documentation examples: <excluded list | none>",
        "Durable-write disposition",
        "OmniRoute attempt (repeat only for each actual request)",
        "successful attempts:",
        "quality floor:",
        "SINGLE STRONG REVIEWER PREFERRED",
        "CONFLICT — human resolution",
        "Step 0.5 — Plan intake",
        "Ref identity is part of freshness",
        "Working rules from observations",
    ):
        assert required_text in skill_text


def test_orient_skill_changelog_records_each_tested_v03_evolution() -> None:
    changelog = CHANGELOG.read_text(encoding="utf-8")

    for version in ("0.3.0", "0.3.1", "0.3.2", "0.3.3", "0.3.4", "0.3.5", "0.3.6", "0.3.7", "0.3.8", "0.3.9", "0.3.10"):
        assert f"## {version}" in changelog
