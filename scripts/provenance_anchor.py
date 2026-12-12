"""Publish and verify the Merkle anchor over the provenance packet store.

    python scripts/provenance_anchor.py publish
    python scripts/provenance_anchor.py verify

`publish` writes a signed anchor to `.anchors/anchor.json` and prints the root.
`verify` recomputes the root from the current store and compares.

WHY THE ROOT GOES IN A TAG NAME

Publishing the anchor file is not, by itself, an external anchor. The operator
controls the packet store AND the git remote, so a ref they can rewrite
constrains nobody. What the operator does NOT control is the record third
parties keep of a public push: a public repository emits `PushEvent` and
`CreateEvent` into GitHub's public events firehose, and those events carry ref
names and commit message text into mirrors with no write path back to the
operator.

That is why `--print-tag` emits the root as part of a tag NAME rather than only
inside the file: the file is what a verifier recomputes against, and the tag
name is what survives in somebody else's copy. Pushing is left to the operator
-- this script never touches the network.

Exit codes: 0 VERIFIED, 1 ANCHOR_STALE, 2 TRUNCATION_DETECTED / ANCHOR_MISMATCH,
3 ANCHOR_UNAVAILABLE. `ANCHOR_STALE` is separated from both a pass and a failure
deliberately: honest growth between runs is the common case and must not cry
wolf, while loss must be loud. An unavailable anchor is never a pass.
"""

from __future__ import annotations

import argparse
import copy
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
WORKSPACE_ROOT = REPO_ROOT.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from packages.activity_log import anchor as anchor_lib  # noqa: E402
from packages.activity_log import witness as witness_lib  # noqa: E402
from packages.activity_log.anchor_lock import AnchorWriterBusy, hold_anchor_writer  # noqa: E402
from packages.activity_log.atomic_replace import write_bytes_atomically  # noqa: E402
from packages.activity_log.provenance import (  # noqa: E402
    load_or_create_identity,
)

DEFAULT_PROVENANCE_ROOT = WORKSPACE_ROOT / ".agent-surface" / "provenance"
DEFAULT_IDENTITY_DIR = WORKSPACE_ROOT / ".agent-surface" / "identity"
DEFAULT_ANCHOR_PATH = REPO_ROOT / ".anchors" / "anchor.json"

TAG_PREFIX = "prov-anchor"


def tag_name(anchor: dict) -> str:
    """A tag name carrying the root, safe for git refs.

    Colons are illegal in ref names, so the timestamp is flattened. The root is
    truncated because a ref name has a practical length budget and the full root
    is in the commit message and the file; the prefix is long enough that a
    collision would itself be the news.
    """

    stamp = str(anchor.get("generated_at", "")).replace(":", "-").replace("+00-00", "Z")
    return f"{TAG_PREFIX}-{stamp}-{str(anchor.get('merkle_root', ''))[:24]}"


def commit_message(anchor: dict) -> str:
    """One line, on purpose.

    This string is printed as a shell command for the operator to run, and a
    multi-line `-m` argument does not survive that round trip. It also has to
    reach a third party intact: the whole point of putting the root in the
    message is that GitHub's public events firehose carries message text into
    mirrors the operator cannot rewrite, so the root must be on the first line
    any consumer of that feed will read.
    """

    return (
        f"chore(anchor): provenance merkle root {anchor.get('merkle_root')} "
        f"[packets={anchor.get('packet_count')} "
        f"identities={anchor.get('identity_count')} "
        f"prev={anchor.get('prev_root') or 'genesis'}]"
    )


def _display_path(path: Path) -> str:
    """Repo-relative when possible, absolute otherwise.

    `relative_to` RAISES for a path outside the repository, so any `--anchor`
    pointing elsewhere -- a temp directory in a test, a second store, an
    operator keeping anchors outside the checkout -- crashed publish with a
    traceback after the anchor had already been written. Found by a test that
    used a tmp_path; the earlier runs all used the in-repo default and never
    reached it.
    """

    try:
        return path.relative_to(REPO_ROOT).as_posix()
    except ValueError:
        return str(path)


def _local_signer_aid(identity_dir: Path) -> str | None:
    """Read the local signer pin without loading or creating a key."""
    try:
        return (identity_dir / "aid").read_text(encoding="utf-8").strip() or None
    except (OSError, UnicodeError):
        return None


def _resolve_identity(identity_dir: Path, allow_new: bool):
    """Refuse to mint a signing identity as a side effect of publishing.

    `load_or_create_identity` creates a key when the directory is empty, so a
    missing or mistyped `--identity-dir` silently minted a fresh AID and signed a
    fresh, internally consistent anchor series -- the exact failure the spec says
    key pinning exists to prevent. Two reviewers flagged it (G9).

    Creating the first identity is legitimate; doing it by accident is not. It
    now requires saying so.
    """

    if not (Path(identity_dir) / "private.key").exists() and not allow_new:
        raise SystemExit(
            f"refusing to mint a new signing identity at {identity_dir}. "
            f"No private.key there, and an anchor signed by a brand-new key is "
            f"a fresh consistent series that attests nothing about the old one. "
            f"Pass --allow-new-identity if this really is the first anchor."
        )
    return load_or_create_identity(identity_dir)


def _publish(args: argparse.Namespace) -> int:
    with hold_anchor_writer(args.anchor, timeout_seconds=120.0):
        return _publish_locked(args)


def _retain_series(series_dir: Path, root: str, payload: bytes) -> None:
    # The directory's anchor writer lock is held throughout selection and write.
    index = 1
    while True:
        suffix = "" if index == 1 else f".{index}"
        path = series_dir / f"{root}{suffix}.json"
        try:
            existing = path.read_bytes()
        except FileNotFoundError:
            write_bytes_atomically(path, payload)
            return
        if existing == payload:
            return
        index += 1


def _anchor_path_is_absent(path: Path) -> bool:
    """Require a missing directory entry before treating the anchor as absent."""
    try:
        path.lstat()
    except FileNotFoundError:
        return True
    except OSError:
        # A failed inspection cannot establish absence.
        pass
    return False


def _publish_locked(args: argparse.Namespace) -> int:
    previous = anchor_lib.load_anchor(args.anchor)

    if previous is None and not args.force and not _anchor_path_is_absent(args.anchor):
        print(f"refusing to publish over an unreadable anchor at {_display_path(args.anchor)}")
        series_dir = args.anchor.parent / anchor_lib.SERIES_DIRNAME
        if series_dir.is_dir():
            print(f"  Check retained anchors in {_display_path(series_dir)} for recovery.")
        print("  Use --force only if starting a new series is intended.")
        return 2

    # VERIFY BEFORE OVERWRITING. Publishing used to build a replacement anchor
    # without ever checking the store against the one it was replacing, so an
    # accidental truncation or interior deletion was laundered into the new
    # baseline: the next verify reported VERIFIED over a store that had lost
    # packets, and the evidence that anything went missing was the anchor being
    # overwritten.
    #
    # This is the actionable half of the standing finding that republishing over
    # a truncated store returns VERIFIED. It does not stop a deliberate
    # operator -- --force exists and they own the key -- but it stops the
    # accident, which is the case that was silently destroying evidence.
    # A SUPERSEDED FORMAT IS A MIGRATION, NOT A LOSS.
    #
    # Bumping ANCHOR_VERSION without a migration path bricked the shipped
    # anchor: the committed one was v2, the verifier accepted only v3, so
    # `verify` returned ANCHOR_UNAVAILABLE before looking at the store and
    # `publish` refused its own preflight because the predecessor was
    # unavailable. The only way forward was --force, which is the flag that
    # exists to overwrite a DETECTED LOSS -- so the documented escape route for
    # a format bump was the one reserved for destroying evidence.
    #
    # An unreadable-by-version predecessor cannot be compared, so no loss can be
    # claimed and none can be ruled out. Publishing proceeds, loudly, and starts
    # a NEW series rather than chaining to a root this build cannot verify:
    # linking to an unverifiable ancestor is the broken-series condition.
    migrating = False
    migration_signer = None
    if previous is not None and previous.get("v") not in anchor_lib.SUPPORTED_VERSIONS:
        # Dropping the predecessor also skips the loss preflight. Authenticate
        # it against the existing local signer before taking that path.
        if not args.force:
            migration_signer = _local_signer_aid(args.identity_dir)
            if not migration_signer:
                print("refusing to migrate an anchor without an existing local signer.")
                return 2
            problem = anchor_lib.anchor_signature_problem(
                previous, expected_signer=migration_signer
            )
            if problem is not None:
                print(f"refusing to migrate an unauthenticated anchor: {problem}")
                return 2
        migrating = True
        print(
            f"anchor format migration: the current anchor is "
            f"{previous.get('v')!r} and this build verifies "
            f"{sorted(anchor_lib.SUPPORTED_VERSIONS)}."
        )
        print(
            "  It cannot be compared against the store, so no loss is claimed "
            "and none is ruled out. Publishing a new series; the old anchor and "
            "its series files are left in place as history."
        )
        previous = None

    if previous is not None and not args.force:
        prior = anchor_lib.verify_anchor(
            args.provenance_root,
            previous,
            series_dir=args.anchor.parent / anchor_lib.SERIES_DIRNAME,
            require_scan_agreement=True,
        )
        if prior["status"] in (
            anchor_lib.TRUNCATION_DETECTED,
            anchor_lib.ANCHOR_MISMATCH,
            anchor_lib.ANCHOR_UNAVAILABLE,
        ):
            print(
                f"refusing to publish: the current anchor reports "
                f"{prior['status']} against this store."
            )
            if prior.get("reason"):
                print(f"  {prior['reason']}")
            findings = prior.get("findings") or {}
            for label in (
                "vanished_identities",
                "head_regressions",
                "missing_anchored_heads",
                "missing_anchored_positions",
                "missing_anchored_leaves",
                "unreadable_appeared",
                "unreadable_vanished",
            ):
                if findings.get(label):
                    print(f"  {label}: {json.dumps(findings[label])[:400]}")
            print(
                "Investigate the reported problem before retrying. Use --force "
                "only if replacing the current anchor is intended."
            )
            return 2

    try:
        built = anchor_lib.build_anchor(args.provenance_root, previous)
    except anchor_lib.StoreContention as exc:
        print(f"refusing to anchor a changing store: {exc}")
        return 4

    if previous is not None and not args.force:
        # Verify and build scan separately. Apply the loss checks to the snapshot
        # about to be signed, while the predecessor is still intact.
        if anchor_lib.unreadable_set(previous) != anchor_lib.unreadable_set(built):
            print("refusing to publish: unreadable records changed after preflight.")
            return 2
        missing = anchor_lib.anchored_leaf_counts(previous) - anchor_lib.anchored_leaf_counts(built)
        if missing:
            print(f"refusing to publish: {missing.total()} anchored leaves missing after preflight.")
            return 2

    # An unchanged store needs no new anchor unless an operator rotates keys.
    def unchanged() -> int:
        print(
            json.dumps(
                {
                    "status": "unchanged",
                    "merkle_root": built["merkle_root"],
                    "packet_count": built["packet_count"],
                    "note": (
                        "the store has not changed since the current anchor; "
                        "nothing published. Re-anchoring identical content would "
                        "make the anchor its own predecessor and break the series."
                    ),
                },
                indent=2,
            )
        )
        return 0

    unchanged_root = previous is not None and built["merkle_root"] == previous.get("merkle_root")
    if unchanged_root and not args.allow_signer_change:
        return unchanged()

    identity = _resolve_identity(args.identity_dir, args.allow_new_identity)
    if migration_signer is not None and identity.aid != migration_signer:
        print("refusing to migrate: the resolved identity differs from the pinned signer.")
        return 2
    prior_signer = previous.get("signer") if previous is not None else None
    rotating = isinstance(prior_signer, str) and prior_signer != identity.aid
    if rotating:
        if not args.allow_signer_change:
            print(
                f"refusing to change the anchor signer. "
                f"previous={prior_signer} now={identity.aid}. "
                f"Pass --allow-signer-change if the rotation is intended."
            )
            return 3
        # The verifier pins one signer across the series. Preserve the previous
        # records, and sign a new genesis under the new key.
        print(f"starting a new anchor series for signer {identity.aid}; previous records retained.")
        built["prev_root"] = None
        built["prev_generated_at"] = None
    elif unchanged_root:
        return unchanged()

    proof_file = None
    proof_state = None
    new_proof = None
    if args.witness:
        # A root can outlive a signed anchor version. Preserve its sidecar even
        # when the proof is unavailable, and make claims only for a fresh stamp.
        root = built["merkle_root"]
        proof_file = witness_lib.proof_path(args.anchor.parent, root)
        existing = _witness_state(args.anchor, built)
        if existing["status"] != witness_lib.WITNESS_ABSENT:
            proof_state = existing
        else:
            stamped = witness_lib.stamp_root(root, timeout=args.witness_timeout)
            for failure in stamped.get("failed", []):
                print(f"  calendar unavailable: {failure['calendar']}: {failure['error']}")
            new_proof = stamped["proof"]
            if new_proof is None:
                print(
                    f"WITNESS {stamped['status']}: {stamped.get('reason')}. "
                    f"Publishing WITHOUT an external witness."
                )
            else:
                built["witnesses"] = [
                    {
                        "kind": witness_lib.WITNESS_KIND,
                        "digest_alg": "sha256",
                        "digest": stamped["digest"],
                        "calendars": stamped["attested"],
                    }
                ]

    signed = anchor_lib.sign_anchor(built, identity)

    problem = anchor_lib.anchor_signature_problem(signed)
    if problem is not None:
        # Never write an anchor we cannot ourselves verify: an unverifiable
        # anchor is indistinguishable from a tampered one at read time.
        print(f"refusing to write an anchor that does not verify: {problem}")
        return 3

    args.anchor.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(
        signed, indent=2, ensure_ascii=False, sort_keys=True
    ).encode("utf-8") + b"\n"

    # Persist evidence before the retained record and pointer can cite it.
    if proof_file is not None and new_proof is not None:
        write_bytes_atomically(proof_file, new_proof)
        proof_state = witness_lib.inspect_proof(
            new_proof, expected_digest=witness_lib.root_digest(signed["merkle_root"])
        )

    series_dir = args.anchor.parent / anchor_lib.SERIES_DIRNAME
    _retain_series(series_dir, signed["merkle_root"], payload)
    write_bytes_atomically(args.anchor, payload)

    if proof_file is not None and proof_state is not None:
        reuse = " (existing proof kept)" if new_proof is None else ""
        print(f"  witness: {proof_state['status']} -> {proof_file.name}{reuse}")
        detail = proof_state.get("reason") or proof_state.get("note")
        if detail:
            print(f"  {detail}")
    print(
        json.dumps(
            {
                "wrote": _display_path(args.anchor),
                "merkle_root": signed["merkle_root"],
                "packet_count": signed["packet_count"],
                "identity_count": signed["identity_count"],
                "prev_root": signed["prev_root"],
                "signer": signed["signer"],
                "tag": tag_name(signed),
            },
            indent=2,
        )
    )
    if args.print_tag:
        print()
        print("# Not run for you -- publishing is an operator decision.")
        print(f'git add "{_display_path(args.anchor)}"')
        print(f"git commit -m {json.dumps(commit_message(signed))}")
        print(f'git tag "{tag_name(signed)}"')
        print("git push origin HEAD --tags")
    return 0


def _verify(args: argparse.Namespace) -> int:
    stored = anchor_lib.load_anchor(args.anchor)
    pin = args.expect_signer
    if pin is None and not args.no_pin:
        identity_dir = args.identity_dir
        if identity_dir is None and (
            args.anchor.resolve() == DEFAULT_ANCHOR_PATH
            and args.provenance_root.resolve() == DEFAULT_PROVENANCE_ROOT
        ):
            identity_dir = DEFAULT_IDENTITY_DIR
        if identity_dir is not None:
            pin = _local_signer_aid(identity_dir)
        if pin is None and isinstance(stored, dict):
            # A verifier without a local pin can still check signer
            # continuity within the retained series.
            pin = stored.get("signer")
    result = anchor_lib.verify_anchor(
        args.provenance_root,
        stored,
        expected_signer=pin,
        series_dir=args.anchor.parent / anchor_lib.SERIES_DIRNAME,
    )
    if stored is None and not _anchor_path_is_absent(args.anchor):
        result["reason"] = f"could not read anchor at {_display_path(args.anchor)}"
    # Witness state is reported alongside, never folded into, the store verdict.
    # A confirmed witness does not make a truncated store VERIFIED, and a missing
    # witness does not make an intact store a failure -- they answer different
    # questions.
    result["witness"] = _witness_state(args.anchor, stored)
    print(_bounded_json(result, args.max_output))
    return anchor_lib.EXIT_CODES.get(result["status"], 2)


def _bounded_json(result: dict, limit: int) -> str:
    """Serialize a complete verdict within the budget where possible.

    Shorten diagnostic lists and report omitted counts first. If the rest
    exceeds the budget, keep the status and any summary fields that fit.
    """

    def render(document: dict) -> str:
        return json.dumps(document, indent=2, ensure_ascii=False)

    rendered = render(result)
    if limit <= 0 or len(rendered) <= limit:
        return rendered

    trimmed = copy.deepcopy(result)

    def arrays(node, path=()):
        if isinstance(node, dict):
            for key, value in node.items():
                yield from arrays(value, path + (key,))
        elif isinstance(node, list):
            yield path, node

    def resolve(document: dict, path):
        node = document
        for key in path[:-1]:
            node = node[key]
        return node, path[-1]

    while len(rendered) > limit:
        candidates = [
            (len(node), path) for path, node in arrays(trimmed) if len(node) > 1
        ]
        if not candidates:
            break
        candidates.sort(reverse=True)
        _size, path = candidates[0]
        parent, key = resolve(trimmed, path)
        node = parent[key]
        keep = max(1, len(node) // 2)
        dropped = len(node) - keep
        parent[key] = node[:keep]
        notes = trimmed.setdefault("truncated", {})
        label = ".".join(str(part) for part in path)
        notes[label] = notes.get(label, 0) + dropped
        rendered = render(trimmed)

    if len(rendered) > limit:
        # Even the envelope is over budget. Emit the part every caller reads
        # rather than a fragment of the part they do not.
        summary = {"status": result["status"], "truncated": True}
        for key in (
            "anchored_packets",
            "current_packets",
            "anchored_root",
            "current_root",
            "witness",
        ):
            if key in result:
                candidate = {**summary, key: result[key]}
                if len(json.dumps(candidate, separators=(",", ":"), ensure_ascii=False)) <= limit:
                    summary = candidate
        return json.dumps(summary, separators=(",", ":"), ensure_ascii=False)
    return rendered



def _witness_state(anchor_path: Path, stored: dict | None) -> dict:
    if not isinstance(stored, dict):
        return {"status": witness_lib.WITNESS_ABSENT, "reason": "no anchor"}
    root = stored.get("merkle_root")
    claims = stored.get("witnesses")
    if claims is None:
        claims = []
    if not isinstance(claims, list):
        return {
            "status": witness_lib.WITNESS_UNAVAILABLE,
            "reason": "anchor witness claims must be a list",
        }
    proof_file = witness_lib.proof_path(anchor_path.parent, str(root))
    try:
        proof_bytes = proof_file.read_bytes()
    except FileNotFoundError:
        return {
            "status": witness_lib.WITNESS_ABSENT,
            "reason": (
                "the anchor claims a witness but no proof file is present"
                if claims
                else "this anchor was published without an external witness"
            ),
            "claims_in_anchor": len(claims),
        }
    except OSError as exc:
        return {
            "status": witness_lib.WITNESS_UNAVAILABLE,
            "reason": f"the proof file could not be read: {type(exc).__name__}",
            "proof": proof_file.name,
            "claims_in_anchor": len(claims),
        }
    state = witness_lib.inspect_proof(
        proof_bytes, expected_digest=witness_lib.root_digest(str(root))
    )
    state["proof"] = proof_file.name
    state["claims_in_anchor"] = len(claims)
    return state


def _witness_upgrade(args: argparse.Namespace) -> int:
    with hold_anchor_writer(args.anchor, timeout_seconds=args.witness_timeout + 120.0):
        return _witness_upgrade_locked(args)


def _witness_upgrade_locked(args: argparse.Namespace) -> int:
    stored = anchor_lib.load_anchor(args.anchor)
    if not isinstance(stored, dict):
        print("no anchor to upgrade")
        return 3
    root = str(stored.get("merkle_root"))
    proof_file = witness_lib.proof_path(args.anchor.parent, root)
    try:
        proof_bytes = proof_file.read_bytes()
    except FileNotFoundError:
        print(f"no proof at {proof_file}")
        return 3
    except OSError as exc:
        print(f"cannot read {proof_file}: {type(exc).__name__}")
        return 3
    result = witness_lib.upgrade_proof(proof_bytes, timeout=args.witness_timeout)
    proof = result.pop("proof", None)
    if proof:
        write_bytes_atomically(proof_file, proof)
    print(json.dumps(result, indent=2, ensure_ascii=False))
    # Exit 0 requires CONFIRMED, which this code never returns -- verifying a
    # Bitcoin attestation needs block headers the witness layer does not have.
    # An attested-but-unverified proof therefore exits 1, not 0: it is progress,
    # not a witness.
    return 0 if result.get("status") == witness_lib.WITNESS_CONFIRMED else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "command", choices=["publish", "verify", "witness-upgrade"]
    )
    parser.add_argument("--provenance-root", type=Path, default=DEFAULT_PROVENANCE_ROOT)
    parser.add_argument(
        "--identity-dir",
        type=Path,
        help=(
            "Use this local identity. Publish defaults to the workspace identity. "
            "Verify uses that default only for the default store."
        ),
    )
    parser.add_argument("--anchor", type=Path, default=DEFAULT_ANCHOR_PATH)
    parser.add_argument(
        "--expect-signer",
        default=None,
        help=(
            "Pin the anchor's signer AID. Pinning is the actual root of trust: "
            "without it, a fresh key can sign a fresh consistent series."
        ),
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help=(
            "Publish even when the current anchor reports a loss against this "
            "store. Overwrites the only record that something is missing."
        ),
    )
    parser.add_argument(
        "--witness",
        action="store_true",
        help=(
            "Request an OpenTimestamps stamp over the root. Requires the "
            "optional `opentimestamps` package; degrades to publishing without "
            "a witness if unavailable."
        ),
    )
    parser.add_argument("--witness-timeout", type=int, default=30)
    parser.add_argument(
        "--allow-new-identity",
        action="store_true",
        help="Permit minting a signing identity. Required for the first anchor.",
    )
    parser.add_argument(
        "--allow-signer-change",
        action="store_true",
        help="Permit signing with a different key than the previous anchor used.",
    )
    parser.add_argument(
        "--no-pin",
        action="store_true",
        help=(
            "Disable automatic signer pinning. An explicit --expect-signer "
            "still applies."
        ),
    )
    parser.add_argument(
        "--print-tag",
        action="store_true",
        help="Print the git commands that would publish this anchor. Runs none.",
    )
    parser.add_argument(
        "--max-output",
        type=int,
        default=8000,
        help="Character budget for verify JSON. The minimum verdict always fits through. "
        "Use 0 for unlimited output.",
    )
    args = parser.parse_args(argv)

    try:
        if args.command == "publish":
            if args.identity_dir is None:
                args.identity_dir = DEFAULT_IDENTITY_DIR
            return _publish(args)
        if args.command == "witness-upgrade":
            return _witness_upgrade(args)
    except AnchorWriterBusy as exc:
        print(exc, file=sys.stderr)
        return 3
    return _verify(args)


if __name__ == "__main__":
    raise SystemExit(main())
