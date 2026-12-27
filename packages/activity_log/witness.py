"""External witnessing for the provenance anchor, via OpenTimestamps.

WHY THIS REPLACES THE GIT TAG

The anchor's original witness was the merkle root carried in a git tag name and
commit message, on the theory that a public push puts those into GitHub's event
firehose where the operator cannot rewrite them. Review found half of that false
and the other half unexercised:

  * `PushEvent` has carried no `commits` key since 2025-10-07, so the commit
    message reaches nobody. Verified against this repository's own pushes.
  * `CreateEvent` still carries the tag ref, so the tag-name carrier works -- but
    no tag was ever created.
  * Events API retention was cut from 90 days to 30 on 2025-01-30, so even the
    working carrier expires.

A Bitcoin block header does not expire, and no operator-controlled ref sits in
the trust path. That is the whole argument.

WHAT OPENTIMESTAMPS IS AND IS NOT

It timestamps a DIGEST. It cannot commit to a packet set, so it does not replace
the Merkle anchor -- it replaces the anchor's publication mechanism. The ladder
verdict is compose, not adopt.

It proves "no later than", never "no earlier than". Backdating remains
unprevented. It attests that a digest existed, not that the digest is the
store's true contents. An operator can simply stop stamping, and absence of a
proof is evidence of nothing.

And this module NEVER returns CONFIRMED. It can see that a proof carries a
Bitcoin block-header attestation, but verifying that attestation needs block
headers this layer does not have -- and the proof sidecar is a file the operator
can write, so a fabricated attestation over the right digest would otherwise
read as an external witness. An attested proof is reported as
ATTESTED_UNVERIFIED, with the block heights, and the caller is told to check
them independently.

OPTIONAL BY DESIGN

`opentimestamps` is NOT a project requirement and is not in any requirements
file. The direct probe on 2026-08-29 found two reasons to keep it optional:
every `ots` CLI subcommand dies on Windows/CPython 3.13 inside
`bitcoin.core.key` (it ctypes-loads an OpenSSL DLL that is not present), and two
of the three default calendars seemed to have expired TLS certificates. The
library API avoids the broken module, which is why this uses it directly and
never shells out to `ots`.

The second finding was a fault of that machine, not of the calendars (checked
again on 2026-12-25): Python took an expired ISRG Root X2 from the Windows
certificate store. When `certifi` is installed its roots are used instead, for
the calendars only. `certifi` is optional too, and certificates are always
checked, with or without it.

Absent the package, every function here degrades to a reported unavailability.
It never raises, and a missing witness is never silently treated as a present
one.
"""

from __future__ import annotations

import hashlib
import ssl
import urllib.request
from pathlib import Path
from typing import Any

# Default calendar pool. Configurable because it must be: at probe time only one
# of these three answered, and a hard-coded single point of failure in a
# witnessing layer is its own defect.
DEFAULT_CALENDARS = (
    "https://b.pool.opentimestamps.org",
    "https://a.pool.opentimestamps.org",
    "https://alice.btc.calendar.opentimestamps.org",
    "https://bob.btc.calendar.opentimestamps.org",
)

WITNESS_KIND = "opentimestamps"

# Witness states. PENDING is deliberately not a witness: between stamping and
# Bitcoin confirmation you hold a calendar's promise, and a promise from a
# volunteer-run server is not the property this layer exists to provide.
WITNESS_ABSENT = "ABSENT"
WITNESS_UNAVAILABLE = "UNAVAILABLE"
WITNESS_PENDING = "PENDING"
# ATTESTED, not CONFIRMED. The proof carries a Bitcoin block-header attestation
# and we have NOT checked it against Bitcoin. Reporting that as confirmation is
# the git-tag mistake again: an unverified claim presented as an external fact.
# The sidecar is operator-writable, so a fabricated attestation over the right
# digest would otherwise read as a witness.
WITNESS_ATTESTED = "ATTESTED_UNVERIFIED"
WITNESS_CONFIRMED = "CONFIRMED"


def root_digest(merkle_root: str) -> bytes:
    """The 32 bytes handed to OpenTimestamps.

    The ROOT STRING, not the anchor file. The root is the commitment; the file
    is one serialization of it, and stamping the file would bind the proof to a
    formatting choice.
    """

    return hashlib.sha256(merkle_root.encode("ascii")).digest()


# The opener this module last gave to the library, so that it is built once.
_certifi_opener: urllib.request.OpenerDirector | None = None


def _use_certifi_roots(calendar) -> None:
    """Check calendar certificates against certifi's roots, if it is installed.

    The library builds one opener at import and offers no way to configure it,
    so it is rebuilt here with every handler it had except the HTTPS one: the
    others include its rule against redirects to another host. If anything is
    missing, the library keeps its own opener and the machine's own roots.
    """

    global _certifi_opener
    opener = getattr(calendar, "_opener", None)
    if opener is None or opener is _certifi_opener:
        return
    try:
        import certifi

        # Naming a file loads that file only, never the machine's store. The
        # context checks both the certificate and the host name.
        context = ssl.create_default_context(cafile=certifi.where())
    except Exception:  # noqa: BLE001 -- absent or broken: keep the default roots
        return
    kept = [
        handler
        for handler in opener.handlers
        if not isinstance(handler, urllib.request.HTTPSHandler)
    ]
    _certifi_opener = urllib.request.build_opener(
        *kept, urllib.request.HTTPSHandler(context=context)
    )
    calendar._opener = _certifi_opener


def _ots():
    """Import the library, or return None. Never raises."""

    try:
        from opentimestamps import calendar
        from opentimestamps.calendar import RemoteCalendar
        from opentimestamps.core.op import OpSHA256
        from opentimestamps.core.serialize import (
            BytesDeserializationContext,
            BytesSerializationContext,
        )
        from opentimestamps.core.timestamp import DetachedTimestampFile, Timestamp

        _use_certifi_roots(calendar)
        return {
            "RemoteCalendar": RemoteCalendar,
            "OpSHA256": OpSHA256,
            "Timestamp": Timestamp,
            "DetachedTimestampFile": DetachedTimestampFile,
            "ser": BytesSerializationContext,
            "deser": BytesDeserializationContext,
        }
    except Exception:  # noqa: BLE001 -- absent, broken install, or platform issue
        return None


def available() -> bool:
    return _ots() is not None


def stamp_root(
    merkle_root: str,
    *,
    calendars: tuple[str, ...] = DEFAULT_CALENDARS,
    timeout: int = 30,
) -> dict[str, Any]:
    """Request a timestamp over the root. Returns a report; never raises.

    Calendar failure is a reported outcome, not an exception. The calendars are
    volunteer-run and one of them can be down, so a stamp run that treated any
    failure as fatal would fail for reasons that have nothing to do with the
    store.
    """

    ots = _ots()
    if ots is None:
        return {
            "status": WITNESS_UNAVAILABLE,
            "reason": "the `opentimestamps` package is not installed or not importable",
            "digest": root_digest(merkle_root).hex(),
            "attested": [],
            "failed": [],
            "proof": None,
        }

    digest = root_digest(merkle_root)
    timestamp = ots["Timestamp"](digest)
    attested: list[str] = []
    failed: list[dict[str, str]] = []
    for url in calendars:
        try:
            timestamp.merge(
                ots["RemoteCalendar"](url).submit(digest, timeout=timeout)
            )
            attested.append(url)
        except Exception as exc:  # noqa: BLE001
            failed.append({"calendar": url, "error": f"{type(exc).__name__}: {exc}"[:200]})

    if not attested:
        return {
            "status": WITNESS_UNAVAILABLE,
            "reason": "no calendar accepted the stamp",
            "digest": digest.hex(),
            "attested": [],
            "failed": failed,
            "proof": None,
        }

    buffer = ots["ser"]()
    ots["DetachedTimestampFile"](ots["OpSHA256"](), timestamp).serialize(buffer)
    return {
        "status": WITNESS_PENDING,
        "digest": digest.hex(),
        "attested": attested,
        "failed": failed,
        "proof": buffer.getbytes(),
    }


def _attestation_counts(timestamp, ots) -> tuple[int, int, list[str]]:
    from opentimestamps.core.notary import (
        BitcoinBlockHeaderAttestation,
        PendingAttestation,
    )

    pending = confirmed = 0
    heights: list[str] = []

    def walk(node):
        nonlocal pending, confirmed
        for attestation in node.attestations:
            if isinstance(attestation, BitcoinBlockHeaderAttestation):
                confirmed += 1
                heights.append(str(attestation.height))
            elif isinstance(attestation, PendingAttestation):
                pending += 1
        for _op, child in node.ops.items():
            walk(child)

    walk(timestamp)
    return pending, confirmed, heights


def inspect_proof(proof: bytes, *, expected_digest: bytes | None = None) -> dict[str, Any]:
    """Report what a proof actually attests. Never raises."""

    ots = _ots()
    if ots is None:
        return {
            "status": WITNESS_UNAVAILABLE,
            "reason": "the `opentimestamps` package is not installed or not importable",
        }
    try:
        detached = ots["DetachedTimestampFile"].deserialize(ots["deser"](proof))
    except Exception as exc:  # noqa: BLE001
        return {"status": WITNESS_UNAVAILABLE, "reason": f"unreadable proof: {exc}"[:200]}

    if expected_digest is not None and detached.file_digest != expected_digest:
        # A proof for some other digest is worse than no proof: it looks like
        # evidence and attests a different thing.
        return {
            "status": WITNESS_UNAVAILABLE,
            "reason": (
                f"proof is over {detached.file_digest.hex()[:16]}... but this "
                f"anchor's root digests to {expected_digest.hex()[:16]}..."
            ),
        }

    pending, attested, heights = _attestation_counts(detached.timestamp, ots)
    # CONFIRMED is never returned from here. Deserialising a
    # BitcoinBlockHeaderAttestation proves only that the bytes parse; nothing in
    # this process has checked the claimed block header against Bitcoin, and the
    # proof sidecar is a file the operator can write. Confirming would require a
    # node or a trusted header source, which this layer deliberately does not
    # have -- so it reports what it actually knows.
    if attested:
        status = WITNESS_ATTESTED
        note = (
            f"The proof carries {attested} Bitcoin attestation(s) at block(s) "
            f"{', '.join(heights) or '?'}, and THIS CODE HAS NOT VERIFIED THEM "
            f"against Bitcoin. Verify the block header independently before "
            f"treating this as an external witness."
        )
    else:
        status = WITNESS_PENDING
        note = (
            "PENDING is a calendar promise, not a Bitcoin attestation. "
            "It is not yet an external witness."
        )
    return {
        "status": status,
        "digest": detached.file_digest.hex(),
        "pending_attestations": pending,
        "bitcoin_attestations": attested,
        "bitcoin_block_heights": heights,
        "note": note,
    }


def upgrade_proof(proof: bytes, *, timeout: int = 30) -> dict[str, Any]:
    """Ask the calendars to complete a pending proof. Never raises."""

    ots = _ots()
    if ots is None:
        return {"status": WITNESS_UNAVAILABLE, "reason": "package not importable"}
    from opentimestamps.core.notary import PendingAttestation

    try:
        detached = ots["DetachedTimestampFile"].deserialize(ots["deser"](proof))
    except Exception as exc:  # noqa: BLE001
        return {"status": WITNESS_UNAVAILABLE, "reason": f"unreadable proof: {exc}"[:200]}

    def pendings(node):
        for attestation in node.attestations:
            if isinstance(attestation, PendingAttestation):
                yield attestation, node
        for _op, child in node.ops.items():
            yield from pendings(child)

    upgraded = 0
    notes: list[str] = []
    for attestation, node in list(pendings(detached.timestamp)):
        url = attestation.uri
        url = url.decode() if isinstance(url, bytes) else url
        try:
            node.merge(ots["RemoteCalendar"](url).get_timestamp(node.msg, timeout=timeout))
            upgraded += 1
        except Exception as exc:  # noqa: BLE001
            notes.append(f"{url}: {type(exc).__name__}: {exc}"[:200])

    buffer = ots["ser"]()
    detached.serialize(buffer)
    result = inspect_proof(buffer.getbytes())
    result["upgraded_attestations"] = upgraded
    result["notes"] = notes
    result["proof"] = buffer.getbytes()
    return result


def proof_path(anchor_dir: Path, merkle_root: str) -> Path:
    """Where a root's proof lives.

    A sidecar, NOT a field inside the anchor. A pending proof is upgraded to a
    Bitcoin attestation hours later, and a signed anchor must not be edited after
    signing -- so the immutable claim (that a stamp was requested, over which
    digest, at which calendars) lives in the signed anchor, and the mutable proof
    lives here.
    """

    return anchor_dir / "witness" / f"{merkle_root}.ots"
