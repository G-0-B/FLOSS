"""Git expected-old CAS claim primitive for FLOSSI0ULLK coordination-v1."""

from __future__ import annotations

import argparse
import json
import os
import posixpath
import random
import re
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
ZERO = "0" * 40
DEFAULT_TTLS = {"path": 3600, "branch": 14400, "worktree": 14400}
AUDIT_LOG = REPO_ROOT.parent / ".agent-surface" / "coord" / "claims.jsonl"

_SAFE = frozenset(b"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_-")
_RESERVED = frozenset(
    ["CON", "PRN", "AUX", "NUL"]
    + [f"COM{i}" for i in range(1, 10)]
    + [f"LPT{i}" for i in range(1, 10)]
)
_LOCK_RETRY_RE = re.compile(r"File exists|Another git process", re.IGNORECASE)


class ClaimIdError(ValueError):
    """Raised when a claim identifier cannot be mapped to a safe Git ref."""


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _clean_git_env() -> dict[str, str]:
    return {k: v for k, v in os.environ.items() if not k.upper().startswith("GIT_")}


def _run(
    *git_args: str,
    repo_root: Path | str = REPO_ROOT,
    input: str | None = None,
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", "-C", str(repo_root), *git_args],
        env=_clean_git_env(),
        input=input,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )


def _update_ref(
    ref: str,
    new_sha: str | None,
    expected_old: str,
    repo_root: Path | str = REPO_ROOT,
) -> subprocess.CompletedProcess[str]:
    args = (
        ("update-ref", "-d", ref, expected_old)
        if new_sha is None
        else ("update-ref", ref, new_sha, expected_old)
    )
    last_res: subprocess.CompletedProcess[str] | None = None
    for attempt in range(4):
        res = _run(*args, repo_root=repo_root)
        last_res = res
        if res.returncode == 0:
            return res
        if not _LOCK_RETRY_RE.search(res.stderr or ""):
            return res
        if attempt < 3:
            time.sleep(0.05 + random.uniform(0.0, 0.02))
    assert last_res is not None
    return last_res


def force_list() -> list[str]:
    raw = os.environ.get("FLOSS_CLAIM_FORCE_LIST", "")
    return [part.strip() for part in raw.split(",") if part.strip()]


# --------------------------------------------------------------------------
# Agent identity: `<parent>/<child>` naming (operator decision 2026-11-27)
#
# A delegated subagent inherits its parent's FLOSS_AGENT_ID. When the child's
# own session id is known (hook payload, GROK_SESSION_ID), its name is
# `<parent>/<surface>-<child sid>`. Claim matching (`holder_permits`):
#   - a holder equal to the name, or a `/`-segment ancestor of it, permits;
#   - a holder whose last segment is the same `<surface>-<sid>` session as the
#     name's last segment permits (one session is one agent, however its name
#     was qualified when the claim was taken);
#   - siblings block each other;
#   - a child's claim blocks its parent: a claim stops concurrent writers and
#     the parent is one. The parent waits, or drops the claim: an ancestor may
#     `release` or `force_drop` a descendant's claim (`may_drop_claim`,
#     operator 2026-12-04), and that drop is audited as `release_by_ancestor`
#     or `force_drop`.
#   - a `<known surface>-<sid>` segment compares by session id alone, because
#     the surface label is a property of the hook invocation, not the agent:
#     session-start names Claude Code `claude-<sid>` while its pre hook runs
#     `--surface claude-code`, and Grok can run the pre hook under both
#     `--surface grok` and `--surface claude-code`.
# Holders live in the claim blob's JSON, never in a ref name, so `/` needs no
# encoding for `refs/agent-claims/`.
# --------------------------------------------------------------------------

IDENTITY_SURFACES = (
    # Longest first, so `claude-code-<sid>` is not read as `claude` + `code-<sid>`.
    "claude-code",
    "antigravity",
    "opencode",
    "claude",
    "hermes",
    "codex",
    "grok",
)


def clean_session_id(raw: object) -> str:
    if not isinstance(raw, str):
        return ""
    val = raw.strip()
    if not val or len(val) > 128:
        return ""
    if "/" in val or any(ord(c) < 32 or ord(c) == 127 or c.isspace() for c in val):
        return ""
    return val


def _segment_key(segment: str) -> tuple[str, str]:
    for surface in IDENTITY_SURFACES:
        prefix = f"{surface}-"
        if segment.startswith(prefix) and len(segment) > len(prefix):
            return ("sid", segment[len(prefix):])
    return ("name", segment)


def identity_key(agent_id: str) -> tuple[tuple[str, str], ...]:
    if not isinstance(agent_id, str):
        return ()
    parts = [p for p in agent_id.strip().split("/") if p]
    return tuple(_segment_key(p) for p in parts)


def holder_permits(holder: str, agent_id: str) -> bool:
    """True when a claim held by `holder` does not block `agent_id`."""
    hk = identity_key(holder)
    ak = identity_key(agent_id)
    if not hk or not ak:
        return False
    if ak[: len(hk)] == hk:
        return True  # same agent, or holder is an ancestor (parent) of it
    # Same session under a different qualification (a claim taken before the
    # parent prefix applied): a session id names one agent.
    return hk[-1][0] == "sid" and hk[-1] == ak[-1]


def may_drop_claim(actor: str, holder: str) -> bool:
    """True when `actor` may release or force-drop a claim held by `holder`.

    The actor is the holder, the same session, or an ancestor (a parent drops
    its children's claims; operator, 2026-12-04). A child cannot drop its
    parent's claim, and siblings cannot drop each other's.
    """
    return holder_permits(actor, holder)


def derive_agent_id(
    explicit: str | None,
    surface: str | None,
    sid: str | None,
    parent_sid: str | None = None,
) -> str | None:
    """Name the writing agent from an inherited FLOSS_AGENT_ID and its own session.

    - no inherited id: `<surface>-<sid>`, or `<surface>-<parent sid>/<surface>-<sid>`
      when the payload names a distinct parent session (Hermes `parent_session_id`);
    - inherited id whose last segment is this session: the inherited id;
    - inherited id and a different session: `<inherited>/<surface>-<sid>`;
    - inherited id and no usable surface/session: the inherited id.
    """
    explicit = (explicit or "").strip()
    sid = clean_session_id(sid)
    own = f"{surface}-{sid}" if surface and sid else None
    if explicit:
        if own is None:
            return explicit
        key = identity_key(explicit)
        if key and key[-1] == _segment_key(own):
            return explicit
        return f"{explicit}/{own}"
    if own is None:
        return None
    psid = clean_session_id(parent_sid)
    if psid and psid != sid:
        return f"{surface}-{psid}/{own}"
    return own


def resolve_default_holder() -> str:
    explicit = os.environ.get("FLOSS_AGENT_ID", "").strip()
    grok_sid = clean_session_id(os.environ.get("GROK_SESSION_ID", ""))
    return derive_agent_id(explicit, "grok" if grok_sid else None, grok_sid) or ""


def _encode_component(component: str) -> str:
    return (
        "".join(chr(b) if b in _SAFE else f"%{b:02X}" for b in component.encode("utf-8"))
        or "%00"
    )


def repo_relative_path(
    path: str | Path, repo_root: Path | str = REPO_ROOT
) -> str | None:
    if not path or not str(path).strip():
        return None
    try:
        root = Path(repo_root).expanduser().resolve()
        p = Path(path).expanduser()
        if not p.is_absolute():
            p = root / p
        rel = p.resolve().relative_to(root).as_posix().lower()
    except (OSError, ValueError):
        return None
    if not rel or rel == ".":
        return None
    return rel


def encode_claim_id(
    kind: str, raw_id: str | Path, repo_root: Path | str = REPO_ROOT
) -> str:
    if kind not in {"path", "branch", "worktree"}:
        raise ClaimIdError(kind)
    if kind == "path":
        canonical = repo_relative_path(raw_id, repo_root)
        if canonical is None:
            raise ClaimIdError(raw_id)
    elif kind == "worktree":
        raw_posix = str(raw_id).replace("\\", "/")
        if not raw_posix.startswith("/") and raw_posix[1:2] != ":":
            raise ClaimIdError(raw_id)
        candidate = Path(raw_posix)
        if candidate.exists():
            r = _run(
                "rev-parse",
                "--show-toplevel",
                repo_root=str(candidate if candidate.is_dir() else candidate.parent),
            )
            if r.returncode == 0 and r.stdout.strip():
                canonical = r.stdout.strip().replace("\\", "/").lower()
            else:
                canonical = posixpath.normpath(raw_posix).lower()
        else:
            canonical = posixpath.normpath(raw_posix).lower()
        if not canonical or canonical == ".":
            raise ClaimIdError(raw_id)
    else:
        canonical = str(raw_id).replace("\\", "/").strip()
        if not canonical:
            raise ClaimIdError(raw_id)

    parts = [part for part in canonical.split("/") if part != ""]
    if not parts:
        raise ClaimIdError(raw_id)
    return "/".join(_encode_component(part) for part in parts)


def claim_ref(
    kind: str, raw_id: str | Path, repo_root: Path | str = REPO_ROOT
) -> str:
    ref = f"refs/agent-claims/{kind}/{encode_claim_id(kind, raw_id, repo_root)}"
    if _run("check-ref-format", ref, repo_root=repo_root).returncode != 0:
        raise ClaimIdError(raw_id)
    for part in ref.split("/")[3:]:
        if part.upper() in _RESERVED:
            raise ClaimIdError(raw_id)
    return ref


def current_sha(
    kind: str, raw_id: str | Path, repo_root: Path | str = REPO_ROOT
) -> str | None:
    ref = claim_ref(kind, raw_id, repo_root)
    res = _run("show-ref", "--verify", "--hash", ref, repo_root=repo_root)
    if res.returncode != 0:
        return None
    sha = res.stdout.strip()
    return sha or None


def _read_blob_by_sha(
    sha: str, repo_root: Path | str = REPO_ROOT
) -> dict[str, Any] | None:
    blob = _run("cat-file", "-p", sha, repo_root=repo_root)
    if blob.returncode != 0:
        return None
    try:
        data = json.loads(blob.stdout)
    except json.JSONDecodeError:
        return None
    if not isinstance(data, dict):
        return None
    holder = data.get("holder")
    created_raw = data.get("created")
    ttl = data.get("ttl")
    if not isinstance(holder, str) or not holder.strip():
        return None
    if not isinstance(created_raw, str):
        return None
    try:
        created_dt = datetime.fromisoformat(created_raw.replace("Z", "+00:00"))
    except ValueError:
        return None
    if created_dt.tzinfo is None:
        created_dt = created_dt.replace(tzinfo=timezone.utc)
    if isinstance(ttl, bool) or not isinstance(ttl, int) or ttl <= 0:
        return None
    data["_created_dt"] = created_dt
    return data


def current_holder(
    kind: str, raw_id: str | Path, repo_root: Path | str = REPO_ROOT
) -> str | None:
    try:
        sha = current_sha(kind, raw_id, repo_root)
    except ClaimIdError:
        return None
    if sha is None:
        return None
    data = _read_blob_by_sha(sha, repo_root)
    if data is None:
        return None
    return data["holder"]


def is_expired(
    kind: str, raw_id: str | Path, repo_root: Path | str = REPO_ROOT
) -> bool:
    try:
        sha = current_sha(kind, raw_id, repo_root)
    except ClaimIdError:
        return False
    if sha is None:
        return False
    data = _read_blob_by_sha(sha, repo_root)
    if data is None:
        return False
    age = (_utc_now() - data["_created_dt"]).total_seconds()
    return age > data["ttl"]


def _audit(record: dict[str, Any], log_path: Path | None = None) -> None:
    target = AUDIT_LOG if log_path is None else Path(log_path)
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(record, sort_keys=True) + "\n")
    except OSError:
        pass


def audit_log_contains(
    raw_id: str, event: str, log_path: Path | None = None
) -> bool:
    target = AUDIT_LOG if log_path is None else Path(log_path)
    if not target.exists():
        return False
    for line in target.read_text(encoding="utf-8", errors="replace").splitlines():
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            continue
        if row.get("raw_id") == raw_id and (
            row.get("event") == event or row.get("error") == event
        ):
            return True
    return False


def force_drop(
    kind: str,
    raw_id: str | Path,
    actor: str,
    force: bool = False,
    expected_sha: str | None = None,
    repo_root: Path | str = REPO_ROOT,
) -> bool:
    raw_str = str(raw_id)
    try:
        ref = claim_ref(kind, raw_id, repo_root)
    except ClaimIdError:
        _audit(
            {
                "event": "E_ILLEGAL_ID",
                "kind": kind,
                "raw_id": raw_str,
                "actor": actor,
                "ts": _utc_now().isoformat(),
            }
        )
        return False

    cur_sha = current_sha(kind, raw_id, repo_root)
    if cur_sha is None:
        return False
    if expected_sha is not None and cur_sha != expected_sha:
        return False

    data = _read_blob_by_sha(cur_sha, repo_root)
    if data is None:
        _audit(
            {
                "event": "E_CLAIM_DATA",
                "error": "E_CLAIM_DATA",
                "kind": kind,
                "raw_id": raw_str,
                "ref": ref,
                "actor": actor,
                "ts": _utc_now().isoformat(),
            }
        )
        return False

    old_holder = data["holder"]
    age = (_utc_now() - data["_created_dt"]).total_seconds()
    threshold = 2 * data["ttl"]

    if age < threshold:
        if not force:
            return False
        authorized = may_drop_claim(actor, old_holder) or actor in force_list()
        if not authorized:
            _audit(
                {
                    "event": "force_drop_denied",
                    "kind": kind,
                    "raw_id": raw_str,
                    "ref": ref,
                    "old_holder": old_holder,
                    "actor": actor,
                    "force": True,
                    "age": age,
                    "ts": _utc_now().isoformat(),
                }
            )
            return False

    res = _update_ref(ref, None, cur_sha, repo_root=repo_root)
    if res.returncode != 0:
        return False

    _audit(
        {
            "event": "force_drop",
            "kind": kind,
            "raw_id": raw_str,
            "ref": ref,
            "old_holder": old_holder,
            "actor": actor,
            "force": force,
            "age": age,
            "ts": _utc_now().isoformat(),
        }
    )
    return True


def _write_blob(
    kind: str,
    raw_id: str | Path,
    encoded_id: str,
    holder: str,
    ttl: int,
    repo_root: Path | str,
    extra: dict[str, Any] | None = None,
) -> str:
    payload: dict[str, Any] = {
        "holder": holder,
        "kind": kind,
        "raw_id": str(raw_id),
        "encoded_id": encoded_id,
        "created": _utc_now().isoformat(),
        "ttl": ttl,
    }
    if extra:
        payload.update(extra)
    body = json.dumps(payload, sort_keys=True, separators=(",", ":")) + "\n"
    res = _run("hash-object", "-w", "--stdin", repo_root=repo_root, input=body)
    if res.returncode != 0:
        raise RuntimeError(f"hash-object failed: {res.stderr}")
    return res.stdout.strip()


def claim(
    kind: str,
    raw_id: str | Path,
    holder: str | None = None,
    ttl: int | None = None,
    repo_root: Path | str = REPO_ROOT,
) -> tuple[bool, str]:
    resolved_holder = (
        resolve_default_holder()
        if holder is None
        else str(holder).strip()
    )
    if not resolved_holder:
        return (False, "E_AGENT_ID_MISSING")

    effective_ttl = DEFAULT_TTLS.get(kind, 3600) if ttl is None else ttl
    if isinstance(effective_ttl, bool) or not isinstance(effective_ttl, int) or effective_ttl <= 0:
        return (False, "E_ILLEGAL_TTL")
    try:
        encoded = encode_claim_id(kind, raw_id, repo_root)
        ref = claim_ref(kind, raw_id, repo_root)
    except ClaimIdError:
        return (False, "E_ILLEGAL_ID")

    cur_sha = current_sha(kind, raw_id, repo_root)
    new_sha = _write_blob(kind, raw_id, encoded, resolved_holder, effective_ttl, repo_root)

    if cur_sha is None:
        res = _update_ref(ref, new_sha, ZERO, repo_root=repo_root)
        if res.returncode == 0:
            return (True, new_sha)
        return (False, current_holder(kind, raw_id, repo_root) or "conflict")

    data = _read_blob_by_sha(cur_sha, repo_root)
    if data is None:
        return (False, "E_CLAIM_DATA")

    existing_holder = data["holder"]
    if existing_holder == resolved_holder:
        res = _update_ref(ref, new_sha, cur_sha, repo_root=repo_root)
        if res.returncode == 0:
            return (True, new_sha)
        return (False, current_holder(kind, raw_id, repo_root) or "conflict")

    age = (_utc_now() - data["_created_dt"]).total_seconds()
    if age < 2 * data["ttl"]:
        return (False, existing_holder)

    dropped = force_drop(
        kind,
        raw_id,
        actor=resolved_holder,
        force=False,
        expected_sha=cur_sha,
        repo_root=repo_root,
    )
    if not dropped:
        return (False, current_holder(kind, raw_id, repo_root) or "conflict")

    res = _update_ref(ref, new_sha, ZERO, repo_root=repo_root)
    if res.returncode == 0:
        return (True, new_sha)
    return (False, current_holder(kind, raw_id, repo_root) or "conflict")


def release(
    kind: str,
    raw_id: str | Path,
    holder: str,
    repo_root: Path | str = REPO_ROOT,
) -> bool:
    try:
        ref = claim_ref(kind, raw_id, repo_root)
    except ClaimIdError:
        return False
    cur_sha = current_sha(kind, raw_id, repo_root)
    if cur_sha is None:
        return False
    data = _read_blob_by_sha(cur_sha, repo_root)
    if data is None:
        return False
    old_holder = data["holder"]
    if not may_drop_claim(holder, old_holder):
        return False
    res = _update_ref(ref, None, cur_sha, repo_root=repo_root)
    if res.returncode != 0:
        return False
    if holder != old_holder:
        _audit(
            {
                "event": "release_by_ancestor",
                "kind": kind,
                "raw_id": str(raw_id),
                "ref": ref,
                "old_holder": old_holder,
                "actor": holder,
                "ts": _utc_now().isoformat(),
            }
        )
    return True


def race_claim(
    kind: str,
    base_id: str,
    holder: str,
    ttl: int = 60,
    racers: int = 8,
    repo_root: Path | str = REPO_ROOT,
) -> list[tuple[bool, str]]:
    encoded = encode_claim_id(kind, base_id, repo_root)
    ref = claim_ref(kind, base_id, repo_root)
    expected_old = current_sha(kind, base_id, repo_root) or ZERO
    shas = [
        _write_blob(
            kind,
            base_id,
            encoded,
            holder,
            ttl,
            repo_root,
            extra={"nonce": i},
        )
        for i in range(racers)
    ]
    procs = [
        subprocess.Popen(
            ["git", "-C", str(repo_root), "update-ref", ref, sha, expected_old],
            env=_clean_git_env(),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        for sha in shas
    ]
    results: list[tuple[bool, str]] = []
    for proc in procs:
        _, stderr = proc.communicate()
        results.append((proc.returncode == 0, stderr.strip()))

    # Clean up race ref cleanly.
    final_sha = current_sha(kind, base_id, repo_root)
    if final_sha:
        _update_ref(ref, None, final_sha, repo_root=repo_root)
    return results


def list_claims(repo_root: Path | str = REPO_ROOT) -> list[dict[str, Any]]:
    res = _run("for-each-ref", "--format=%(refname) %(objectname)", "refs/agent-claims/", repo_root=repo_root)
    if res.returncode != 0:
        return []
    rows: list[dict[str, Any]] = []
    for line in res.stdout.splitlines():
        if not line.strip():
            continue
        ref, sha = line.strip().split(" ", 1)
        data = _read_blob_by_sha(sha, repo_root)
        if data is None:
            rows.append({"ref": ref, "sha": sha, "error": "E_CLAIM_DATA"})
        else:
            age = (_utc_now() - data["_created_dt"]).total_seconds()
            rows.append(
                {
                    "ref": ref,
                    "sha": sha,
                    "holder": data["holder"],
                    "kind": data.get("kind"),
                    "raw_id": data.get("raw_id"),
                    "ttl": data["ttl"],
                    "expired": age > data["ttl"],
                }
            )
    return rows


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Git expected-old CAS claim CLI")
    parser.add_argument("--repo-root", default=str(REPO_ROOT))
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_claim = sub.add_parser("claim")
    p_claim.add_argument("kind", choices=["path", "branch", "worktree"])
    p_claim.add_argument("raw_id")
    p_claim.add_argument("--holder", default=None)
    p_claim.add_argument("--ttl", type=int, default=None)

    p_rel = sub.add_parser("release")
    p_rel.add_argument("kind", choices=["path", "branch", "worktree"])
    p_rel.add_argument("raw_id")
    p_rel.add_argument("--holder", default=None)

    p_fd = sub.add_parser("force-drop")
    p_fd.add_argument("kind", choices=["path", "branch", "worktree"])
    p_fd.add_argument("raw_id")
    p_fd.add_argument("--actor", default=None)
    p_fd.add_argument("--force", action="store_true")

    sub.add_parser("list")

    args = parser.parse_args(argv)
    root = Path(args.repo_root)
    if args.cmd == "claim":
        ok, detail = claim(args.kind, args.raw_id, args.holder, args.ttl, root)
        print(json.dumps({"ok": ok, "detail": detail}))
        return 0 if ok else 1
    if args.cmd == "release":
        rel_holder = resolve_default_holder() if args.holder is None else str(args.holder).strip()
        ok = release(args.kind, args.raw_id, rel_holder, root)
        print(json.dumps({"ok": ok}))
        return 0 if ok else 1
    if args.cmd == "force-drop":
        fd_actor = resolve_default_holder() if args.actor is None else str(args.actor).strip()
        ok = force_drop(args.kind, args.raw_id, fd_actor, force=args.force, repo_root=root)
        print(json.dumps({"ok": ok}))
        return 0 if ok else 1
    if args.cmd == "list":
        print(json.dumps(list_claims(root)))
        return 0
    return 1


if __name__ == "__main__":
    sys.exit(main())
