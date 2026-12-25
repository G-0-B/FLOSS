from __future__ import annotations

import json
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

FLOSS_ROOT = Path(__file__).resolve().parents[3]
WORKSPACE_ROOT = FLOSS_ROOT.parent
if str(FLOSS_ROOT) not in sys.path:
    sys.path.insert(0, str(FLOSS_ROOT))


def _resign_packet(packet, *, identity_dir: Path) -> bytes:
    from packages.activity_log import provenance

    identity = provenance.load_or_create_identity(identity_dir)
    packet["d"] = provenance._said_digest(packet)
    packet["sigs"] = [provenance.SIGNATURE_PLACEHOLDER]
    packet["v"] = provenance._version_with_size(packet)
    packet["sigs"] = []
    packet["d"] = provenance._said_digest(packet)
    signature = identity.signing_key.sign(provenance._signing_bytes(packet)).signature
    packet["sigs"] = ["0B" + provenance._b64url_encode(signature)]
    return provenance.canonical_bytes(packet) + b"\n"


def test_payload_entry_rejects_sha256_with_trailing_newline():
    from packages.activity_log import provenance

    entry = {
        "claim_type": "proposal",
        "truth_status": "specified",
        "source_systems": ["unit-test"],
        "created_at": "2026-08-11T00:00:00Z",
        "human_collision_node": "unit-test",
        "artifact_refs": [{"path": "artifact.txt", "sha256": "a" * 64 + "\n"}],
        "evidence_refs": [{"type": "test", "ref": "unit"}],
        "risks": [],
        "benefits": [],
        "next_action": "none",
    }

    assert provenance._payload_entry_errors([entry]) == [
        "E_PROVENANCE_ARTIFACT_REF_INVALID"
    ]


def test_self_application_genesis_packet_validates(tmp_path, monkeypatch):
    from packages.activity_log import provenance

    monkeypatch.setattr(provenance, "WORKSPACE_ROOT", tmp_path)
    identity_dir = tmp_path / ".floss_agent" / "identity"
    output_root = tmp_path / ".agent-surface" / "provenance"
    artifact = tmp_path / "FLOSS" / "docs" / "specs" / "provenance-packet.spec.md"
    artifact.parent.mkdir(parents=True)
    artifact.write_text(
        "# Provenance Packet Spec\n\nGenesis handoff.\n", encoding="utf-8"
    )

    entry = {
        "claim_type": "proposal",
        "truth_status": "specified",
        "source_systems": ["claude-opus-4-7", "codex-local"],
        "created_at": "2026-05-24T10:00:00Z",
        "human_collision_node": "anthony",
        "artifact_refs": [provenance.artifact_ref(artifact, workspace_root=tmp_path)],
        "evidence_refs": [{"type": "spec", "ref": "provenance-spine-v1.4"}],
        "risks": [],
        "benefits": ["validates its own genesis handoff"],
        "next_action": "begin pilot",
    }

    packet, packet_path = provenance.create_packet(
        [entry],
        identity_dir=identity_dir,
        output_root=output_root,
        prior_digest=None,
    )

    assert packet_path.exists()
    assert packet["v"].startswith("FLOSSI10JSON")
    assert int(packet["v"][-7:-1], 16) == len(provenance.canonical_bytes(packet))
    assert packet["t"] == "prov"
    assert packet["d"].startswith("E")
    assert len(packet["d"]) == 44
    assert packet["i"].startswith("D")
    assert packet["s"] == "0"
    assert packet["p"] is None
    assert packet["sigs"][0].startswith("0B")

    result = provenance.validate_packet(packet_path, workspace_root=tmp_path)

    assert result.ok is True
    assert result.packet_digest == packet["d"]
    assert result.narrative_lines == [
        (
            "[2026-05-24T10:00:00Z] "
            f"{packet['i']} \u25c7 proposal -> "
            "FLOSS/docs/specs/provenance-packet.spec.md "
            "\u00b7 evidence: 1 refs \u00b7 governed: no \u00b7 signature: ok"
        )
    ]


def test_forged_signature_fails_validation(tmp_path, monkeypatch):
    from packages.activity_log import provenance

    monkeypatch.setattr(provenance, "WORKSPACE_ROOT", tmp_path)
    artifact = tmp_path / "artifact.txt"
    artifact.write_text("original", encoding="utf-8")
    packet, packet_path = provenance.create_packet(
        [
            {
                "claim_type": "proposal",
                "truth_status": "specified",
                "source_systems": ["unit-test"],
                "created_at": "2026-05-24T10:00:00Z",
                "human_collision_node": "anthony",
                "artifact_refs": [
                    provenance.artifact_ref(artifact, workspace_root=tmp_path)
                ],
                "evidence_refs": [{"type": "test", "ref": "unit"}],
                "risks": [],
                "benefits": [],
                "next_action": "none",
            }
        ],
        identity_dir=tmp_path / "identity",
        output_root=tmp_path / "packets",
    )
    packet["a"][0]["next_action"] = "tampered"
    packet_path.write_text(json.dumps(packet), encoding="utf-8")

    result = provenance.validate_packet(packet_path, workspace_root=tmp_path)

    assert result.ok is False
    assert result.errors == ["E_PROVENANCE_SIGNATURE_INVALID"]


def test_prior_digest_must_resolve_to_existing_packet(tmp_path, monkeypatch):
    from packages.activity_log import provenance

    monkeypatch.setattr(provenance, "WORKSPACE_ROOT", tmp_path)
    artifact = tmp_path / "artifact.txt"
    artifact.write_text("content", encoding="utf-8")
    packet, packet_path = provenance.create_packet(
        [
            {
                "claim_type": "proposal",
                "truth_status": "specified",
                "source_systems": ["unit-test"],
                "created_at": "2026-05-24T10:00:00Z",
                "human_collision_node": "anthony",
                "artifact_refs": [
                    provenance.artifact_ref(artifact, workspace_root=tmp_path)
                ],
                "evidence_refs": [{"type": "test", "ref": "unit"}],
                "risks": [],
                "benefits": [],
                "next_action": "none",
            }
        ],
        identity_dir=tmp_path / "identity",
        output_root=tmp_path / "packets",
        prior_digest="E" + ("a" * 43),
    )

    result = provenance.validate_packet(packet_path, workspace_root=tmp_path)

    assert packet["p"] == "E" + ("a" * 43)
    assert result.ok is False
    assert "E_PROVENANCE_PRIOR_NOT_FOUND" in result.errors


def test_long_linear_prior_chain_is_not_evidence_recursion(tmp_path, monkeypatch):
    from packages.activity_log import provenance

    monkeypatch.setattr(provenance, "WORKSPACE_ROOT", tmp_path)
    artifact = tmp_path / "artifact.txt"
    artifact.write_text("content", encoding="utf-8")
    output_root = tmp_path / "packets"
    identity_dir = tmp_path / "identity"

    packet_path = None
    for index in range(10):
        _packet, packet_path = provenance.create_packet(
            [
                {
                    "claim_type": "proposal",
                    "truth_status": "specified",
                    "source_systems": ["unit-test"],
                    "created_at": f"2026-05-24T10:{index:02d}:00Z",
                    "human_collision_node": "anthony",
                    "artifact_refs": [
                        provenance.artifact_ref(artifact, workspace_root=tmp_path)
                    ],
                    "evidence_refs": [{"type": "test", "ref": "unit"}],
                    "risks": [],
                    "benefits": [],
                    "next_action": "none",
                }
            ],
            identity_dir=identity_dir,
            output_root=output_root,
        )

    assert packet_path is not None
    result = provenance.validate_packet(packet_path, workspace_root=tmp_path)

    assert result.ok is True
    assert "E_PROVENANCE_RECURSION_DEPTH_EXCEEDED" not in result.errors


def test_concurrent_first_packet_creation_converges_on_one_identity(
    tmp_path, monkeypatch
):
    from packages.activity_log import provenance

    monkeypatch.setattr(provenance, "WORKSPACE_ROOT", tmp_path)
    original_generate = provenance.SigningKey.generate

    def slow_generate():
        time.sleep(0.02)
        return original_generate()

    monkeypatch.setattr(provenance.SigningKey, "generate", staticmethod(slow_generate))

    worker_count = 12
    identity_dir = tmp_path / "identity"
    output_root = tmp_path / "packets"
    artifact = tmp_path / "artifact.txt"
    artifact.write_text("content", encoding="utf-8")

    def packet_entry(index: int) -> dict[str, object]:
        return {
            "claim_type": "proposal",
            "truth_status": "specified",
            "source_systems": ["unit-test"],
            "created_at": f"2026-06-13T12:{index:02d}:00Z",
            "human_collision_node": "anthony",
            "artifact_refs": [
                provenance.artifact_ref(artifact, workspace_root=tmp_path)
            ],
            "evidence_refs": [{"type": "test", "ref": "identity-race"}],
            "risks": [],
            "benefits": [],
            "next_action": "none",
        }

    def create_one(index: int) -> dict[str, object]:
        packet, _packet_path = provenance.create_packet(
            [packet_entry(index)],
            identity_dir=identity_dir,
            output_root=output_root,
        )
        return packet

    with ThreadPoolExecutor(max_workers=worker_count) as executor:
        packets = list(executor.map(create_one, range(worker_count)))

    ordered = sorted(packets, key=lambda packet: int(packet["s"]))

    assert len({packet["i"] for packet in packets}) == 1
    assert sum(1 for packet in packets if packet["p"] is None) == 1
    assert [int(packet["s"]) for packet in ordered] == list(range(worker_count))
    assert ordered[0]["p"] is None
    for previous, current in zip(ordered, ordered[1:]):
        assert current["p"] == previous["d"]


def test_multi_entry_narrative_emits_one_line_per_entry(tmp_path, monkeypatch):
    from packages.activity_log import provenance

    monkeypatch.setattr(provenance, "WORKSPACE_ROOT", tmp_path)
    first = tmp_path / "first.txt"
    second = tmp_path / "second.txt"
    first.write_text("first", encoding="utf-8")
    second.write_text("second", encoding="utf-8")

    packet, _path = provenance.create_packet(
        [
            {
                "claim_type": "proposal",
                "truth_status": "specified",
                "source_systems": ["unit-test"],
                "created_at": "2026-05-24T10:00:00Z",
                "human_collision_node": "anthony",
                "artifact_refs": [
                    provenance.artifact_ref(first, workspace_root=tmp_path)
                ],
                "evidence_refs": [{"type": "test", "ref": "unit"}],
                "risks": [],
                "benefits": [],
                "next_action": "first",
            },
            {
                "claim_type": "target",
                "truth_status": "specified",
                "source_systems": ["unit-test"],
                "created_at": "2026-05-24T10:01:00Z",
                "human_collision_node": "anthony",
                "artifact_refs": [
                    provenance.artifact_ref(second, workspace_root=tmp_path)
                ],
                "evidence_refs": [
                    {"type": "test", "ref": "unit"},
                    {"type": "adr", "ref": "ADR-003"},
                ],
                "risks": [],
                "benefits": [],
                "next_action": "second",
                "consent_ref": {"decision_action_hash": "uhCAk" + ("a" * 32)},
            },
        ],
        identity_dir=tmp_path / "identity",
        output_root=tmp_path / "packets",
    )

    lines = provenance.narrative_lines(packet)

    assert len(lines) == 2
    assert "proposal -> first.txt" in lines[0]
    assert "governed: no" in lines[0]
    assert "target -> second.txt" in lines[1]
    assert "evidence: 2 refs" in lines[1]
    assert "governed: yes" in lines[1]


def test_dag_root_satisfied_by_valid_child_packet(tmp_path, monkeypatch):
    """Root requirement is across the DAG: a packet may delegate it to a valid child."""
    from packages.activity_log import provenance

    monkeypatch.setattr(provenance, "WORKSPACE_ROOT", tmp_path)
    out = tmp_path / ".agent-surface" / "provenance"

    def _entry(**overrides):
        base = {
            "claim_type": "proposal",
            "truth_status": "specified",
            "source_systems": ["unit-test"],
            "created_at": "2026-06-13T00:00:00Z",
            "human_collision_node": "unit-test",
            "artifact_refs": [],
            "evidence_refs": [],
            "risks": [],
            "benefits": [],
            "next_action": "noop",
        }
        base.update(overrides)
        return base

    # Child carries a real non-packet (test) root.
    _child, child_path = provenance.create_packet(
        [_entry(evidence_refs=[{"type": "test", "ref": "hashline:VERIFIED"}])],
        identity_dir=tmp_path / "child_id",
        output_root=out,
        prior_digest=None,
    )
    rel = child_path.resolve().relative_to(tmp_path.resolve()).as_posix()
    # Parent: separate identity, genesis, references the child as its only
    # evidence (NO direct non-packet root of its own).
    _parent, parent_path = provenance.create_packet(
        [
            _entry(
                created_at="2026-06-13T00:00:01Z",
                evidence_refs=[
                    {
                        "type": "provenance_packet",
                        "ref": rel,
                        "sha256": provenance.sha256_file(child_path),
                    }
                ],
            )
        ],
        identity_dir=tmp_path / "parent_id",
        output_root=out,
        prior_digest=None,
    )
    result = provenance.validate_packet(
        parent_path, workspace_root=tmp_path, provenance_root=out
    )
    assert result.ok is True, result.errors


def test_packet_with_no_root_in_dag_is_invalid(tmp_path, monkeypatch):
    """A packet whose evidence DAG has no non-packet root is rejected."""
    from packages.activity_log import provenance

    monkeypatch.setattr(provenance, "WORKSPACE_ROOT", tmp_path)
    out = tmp_path / ".agent-surface" / "provenance"
    _packet, packet_path = provenance.create_packet(
        [{"created_at": "2026-06-13T00:00:00Z"}],  # no evidence_refs at all
        identity_dir=tmp_path / "id",
        output_root=out,
        prior_digest=None,
    )
    result = provenance.validate_packet(
        packet_path, workspace_root=tmp_path, provenance_root=out
    )
    assert result.ok is False
    assert "E_PROVENANCE_ROOT_REQUIRED" in result.errors


def test_discontinuous_prior_sequence_is_rejected(tmp_path, monkeypatch):
    """A packet whose prior sequence does not directly precede it is invalid."""
    from packages.activity_log import provenance

    monkeypatch.setattr(provenance, "WORKSPACE_ROOT", tmp_path)
    out = tmp_path / ".agent-surface" / "provenance"
    idd = tmp_path / "id"
    root_ref = [{"type": "test", "ref": "x"}]
    c0, _ = provenance.create_packet(
        [{"created_at": "2026-06-13T00:00:00Z", "evidence_refs": root_ref}],
        identity_dir=idd,
        output_root=out,
    )
    provenance.create_packet(  # s=1, p=c0
        [{"created_at": "2026-06-13T00:00:01Z", "evidence_refs": root_ref}],
        identity_dir=idd,
        output_root=out,
    )
    # c2 is forced to point back at the genesis (s=0) while its own s=2.
    _c2, c2_path = provenance.create_packet(
        [{"created_at": "2026-06-13T00:00:02Z", "evidence_refs": root_ref}],
        identity_dir=idd,
        output_root=out,
        prior_digest=c0["d"],
    )
    result = provenance.validate_packet(
        c2_path, workspace_root=tmp_path, provenance_root=out
    )
    assert result.ok is False
    assert "E_PROVENANCE_SEQUENCE_DISCONTINUOUS" in result.errors


def test_zero_padded_signed_successor_sequence_is_rejected(tmp_path, monkeypatch):
    """A signed successor cannot alias canonical sequence 1 as string 01."""
    from packages.activity_log import provenance

    monkeypatch.setattr(provenance, "WORKSPACE_ROOT", tmp_path)
    output_root = tmp_path / ".agent-surface" / "provenance"
    identity_dir = tmp_path / "identity"
    entry = {
        "claim_type": "proposal",
        "truth_status": "specified",
        "source_systems": ["unit-test"],
        "created_at": "2026-08-15T00:00:00Z",
        "human_collision_node": "unit-test",
        "artifact_refs": [],
        "evidence_refs": [{"type": "test", "ref": "unit"}],
        "risks": [],
        "benefits": [],
        "next_action": "prior",
    }
    provenance.create_packet(
        [entry],
        identity_dir=identity_dir,
        output_root=output_root,
        prior_digest=None,
    )
    successor, successor_path = provenance.create_packet(
        [{**entry, "created_at": "2026-08-15T00:00:01Z", "next_action": "next"}],
        identity_dir=identity_dir,
        output_root=output_root,
    )
    assert successor["s"] == "1"
    successor["s"] = "01"
    successor_path.write_bytes(_resign_packet(successor, identity_dir=identity_dir))

    result = provenance.validate_packet(
        successor_path,
        workspace_root=tmp_path,
        provenance_root=output_root,
    )

    assert result.ok is False
    assert result.errors == ["E_PROVENANCE_SEQUENCE_INVALID"]


@pytest.mark.parametrize("sequence", ["0", "1", "10", "99999999999999999999"])
def test_canonical_decimal_sequence_forms_are_accepted(sequence):
    from packages.activity_log import provenance

    assert provenance._SEQUENCE_RE.fullmatch(sequence) is not None


def test_same_agent_same_prior_and_sequence_fork_is_rejected(tmp_path, monkeypatch):
    """Two valid signed successors at one chain position are both rejected."""
    from packages.activity_log import provenance

    monkeypatch.setattr(provenance, "WORKSPACE_ROOT", tmp_path)
    output_root = tmp_path / ".agent-surface" / "provenance"
    identity_dir = tmp_path / "id"
    entry = {
        "claim_type": "proposal",
        "truth_status": "specified",
        "source_systems": ["unit-test"],
        "created_at": "2026-08-11T00:00:00Z",
        "human_collision_node": "unit-test",
        "artifact_refs": [],
        "evidence_refs": [{"type": "test", "ref": "unit"}],
        "risks": [],
        "benefits": [],
        "next_action": "prior",
    }
    prior, _prior_path = provenance.create_packet(
        [entry],
        identity_dir=identity_dir,
        output_root=output_root,
        prior_digest=None,
    )
    first, first_path = provenance.create_packet(
        [{**entry, "created_at": "2026-08-11T00:00:01Z", "next_action": "first"}],
        identity_dir=identity_dir,
        output_root=output_root,
    )
    second = json.loads(json.dumps(first))
    second["a"][0]["next_action"] = "second"
    second_bytes = _resign_packet(second, identity_dir=identity_dir)
    second_path = first_path.with_name(f"{second['d']}.json")
    second_path.write_bytes(second_bytes)

    assert first["i"] == second["i"] == prior["i"]
    assert first["p"] == second["p"] == prior["d"]
    assert first["s"] == second["s"] == "1"
    assert first["d"] != second["d"]

    results = [
        provenance.validate_packet(
            path, workspace_root=tmp_path, provenance_root=output_root
        )
        for path in (first_path, second_path)
    ]

    assert [(result.ok, result.errors) for result in results] == [
        (False, ["E_PROVENANCE_CHAIN_FORK"]),
        (False, ["E_PROVENANCE_CHAIN_FORK"]),
    ]


def test_same_position_fork_rejects_sibling_that_cites_other_as_evidence(
    tmp_path, monkeypatch
):
    """Sibling evidence cannot make one side of a valid fork pass."""
    from packages.activity_log import provenance

    monkeypatch.setattr(provenance, "WORKSPACE_ROOT", tmp_path)
    output_root = tmp_path / ".agent-surface" / "provenance"
    identity_dir = tmp_path / "id"
    entry = {
        "claim_type": "proposal",
        "truth_status": "specified",
        "source_systems": ["unit-test"],
        "created_at": "2026-08-11T00:00:00Z",
        "human_collision_node": "unit-test",
        "artifact_refs": [],
        "evidence_refs": [{"type": "test", "ref": "unit"}],
        "risks": [],
        "benefits": [],
        "next_action": "prior",
    }
    prior, _prior_path = provenance.create_packet(
        [entry],
        identity_dir=identity_dir,
        output_root=output_root,
        prior_digest=None,
    )
    first, first_path = provenance.create_packet(
        [{**entry, "created_at": "2026-08-11T00:00:01Z", "next_action": "first"}],
        identity_dir=identity_dir,
        output_root=output_root,
    )
    second = json.loads(json.dumps(first))
    second["a"][0]["next_action"] = "second"
    first_ref = first_path.resolve().relative_to(tmp_path.resolve()).as_posix()
    second["a"][0]["evidence_refs"].append(
        {
            "type": "provenance_packet",
            "ref": first_ref,
            "sha256": provenance.sha256_file(first_path),
        }
    )
    second_bytes = _resign_packet(second, identity_dir=identity_dir)
    second_path = first_path.with_name(f"{second['d']}.json")
    second_path.write_bytes(second_bytes)

    assert first["i"] == second["i"] == prior["i"]
    assert first["p"] == second["p"] == prior["d"]
    assert first["s"] == second["s"] == "1"
    assert first["d"] != second["d"]

    results = [
        provenance.validate_packet(
            path, workspace_root=tmp_path, provenance_root=output_root
        )
        for path in (first_path, second_path)
    ]

    assert [(result.ok, result.errors) for result in results] == [
        (False, ["E_PROVENANCE_CHAIN_FORK"]),
        (False, ["E_PROVENANCE_CHAIN_FORK"]),
    ]


def test_public_eight_wrapper_root_uses_independent_competitor_depth(
    tmp_path, monkeypatch
):
    """A deep caller cannot spend an independently valid competitor's budget."""
    from packages.activity_log import provenance

    monkeypatch.setattr(provenance, "WORKSPACE_ROOT", tmp_path)
    output_root = tmp_path / ".agent-surface" / "provenance"
    identity_dir = tmp_path / "fork-id"

    def entry(created_at, next_action, evidence_refs):
        return {
            "claim_type": "proposal",
            "truth_status": "specified",
            "source_systems": ["unit-test"],
            "created_at": created_at,
            "human_collision_node": "unit-test",
            "artifact_refs": [],
            "evidence_refs": evidence_refs,
            "risks": [],
            "benefits": [],
            "next_action": next_action,
        }

    direct_root = [{"type": "test", "ref": "unit"}]
    _child, child_path = provenance.create_packet(
        [entry("2026-08-11T00:00:00Z", "child", direct_root)],
        identity_dir=tmp_path / "child-id",
        output_root=output_root,
        prior_digest=None,
    )
    provenance.create_packet(
        [entry("2026-08-11T00:00:01Z", "prior", direct_root)],
        identity_dir=identity_dir,
        output_root=output_root,
        prior_digest=None,
    )
    first, first_path = provenance.create_packet(
        [entry("2026-08-11T00:00:02Z", "first", direct_root)],
        identity_dir=identity_dir,
        output_root=output_root,
    )
    second = json.loads(json.dumps(first))
    second["a"][0]["next_action"] = "second"
    child_ref = child_path.resolve().relative_to(tmp_path.resolve()).as_posix()
    second["a"][0]["evidence_refs"].append(
        {
            "type": "provenance_packet",
            "ref": child_ref,
            "sha256": provenance.sha256_file(child_path),
        }
    )
    second_bytes = _resign_packet(second, identity_dir=identity_dir)
    second_path = first_path.with_name(f"{second['d']}.json")
    second_path.write_bytes(second_bytes)
    chain_position = (first["i"], first["p"], first["s"])

    wrapped_path = first_path
    for index in range(8):
        wrapped_ref = wrapped_path.resolve().relative_to(tmp_path.resolve()).as_posix()
        _wrapper, wrapped_path = provenance.create_packet(
            [
                entry(
                    f"2026-08-11T00:01:{index:02d}Z",
                    f"wrapper-{index}",
                    [
                        {
                            "type": "provenance_packet",
                            "ref": wrapped_ref,
                            "sha256": provenance.sha256_file(wrapped_path),
                        }
                    ],
                )
            ],
            identity_dir=tmp_path / f"wrapper-{index}-id",
            output_root=output_root,
            prior_digest=None,
        )

    top_level = [
        provenance.validate_packet(
            path, workspace_root=tmp_path, provenance_root=output_root
        )
        for path in (first_path, second_path)
    ]
    competitor_depth0 = provenance.validate_packet(
        second_path,
        workspace_root=tmp_path,
        provenance_root=output_root,
        _ignored_chain_position=chain_position,
    )
    competitor_depth8 = provenance.validate_packet(
        second_path,
        workspace_root=tmp_path,
        provenance_root=output_root,
        _depth=8,
        _ignored_chain_position=chain_position,
    )
    wrapper_root = provenance.validate_packet(
        wrapped_path, workspace_root=tmp_path, provenance_root=output_root
    )

    observed = {
        "top_level": [(result.ok, result.errors) for result in top_level],
        "competitor_depth0": (competitor_depth0.ok, competitor_depth0.errors),
        "competitor_depth8": (competitor_depth8.ok, competitor_depth8.errors),
        "wrapper_root": (wrapper_root.ok, wrapper_root.errors),
    }
    assert observed == {
        "top_level": [
            (False, ["E_PROVENANCE_CHAIN_FORK"]),
            (False, ["E_PROVENANCE_CHAIN_FORK"]),
        ],
        "competitor_depth0": (True, []),
        "competitor_depth8": (
            False,
            ["E_PROVENANCE_RECURSION_DEPTH_EXCEEDED"],
        ),
        "wrapper_root": (
            False,
            ["E_PROVENANCE_CHAIN_FORK", "E_PROVENANCE_ROOT_REQUIRED"],
        ),
    }, observed


@pytest.mark.parametrize(
    "sibling_kind",
    [
        "unreadable",
        "malformed",
        "forged",
        "bad-digest",
        "discontinuous",
        "invalid-payload",
    ],
)
def test_invalid_same_position_sibling_does_not_poison_valid_packet(
    tmp_path, monkeypatch, sibling_kind
):
    """A file drop is not a fork unless the sibling independently validates."""
    from packages.activity_log import provenance

    monkeypatch.setattr(provenance, "WORKSPACE_ROOT", tmp_path)
    output_root = tmp_path / ".agent-surface" / "provenance"
    identity_dir = tmp_path / "id"
    entry = {
        "claim_type": "proposal",
        "truth_status": "specified",
        "source_systems": ["unit-test"],
        "created_at": "2026-08-11T00:00:00Z",
        "human_collision_node": "unit-test",
        "artifact_refs": [],
        "evidence_refs": [{"type": "test", "ref": "unit"}],
        "risks": [],
        "benefits": [],
        "next_action": "prior",
    }
    prior, _prior_path = provenance.create_packet(
        [entry],
        identity_dir=identity_dir,
        output_root=output_root,
        prior_digest=None,
    )
    valid, valid_path = provenance.create_packet(
        [{**entry, "created_at": "2026-08-11T00:00:01Z", "next_action": "valid"}],
        identity_dir=identity_dir,
        output_root=output_root,
    )
    sibling_path = valid_path.with_name(f"000-{sibling_kind}.json")

    if sibling_kind == "unreadable":
        sibling_path.write_text("{", encoding="utf-8")
    elif sibling_kind == "malformed":
        sibling_path.write_text(
            json.dumps({"i": valid["i"], "p": prior["d"], "s": "1"}),
            encoding="utf-8",
        )
    elif sibling_kind == "forged":
        sibling = json.loads(json.dumps(valid))
        sibling["a"][0]["next_action"] = "forged"
        sibling["d"] = "E" + ("f" * 43)
        sibling_path.write_bytes(provenance.canonical_bytes(sibling) + b"\n")
    else:
        sibling = json.loads(json.dumps(valid))
        sibling["a"][0]["next_action"] = sibling_kind
        if sibling_kind == "bad-digest":
            _resign_packet(sibling, identity_dir=identity_dir)
            sibling["d"] = "E" + ("b" * 43)
            identity = provenance.load_or_create_identity(identity_dir)
            sibling["sigs"] = []
            signature = identity.signing_key.sign(
                provenance._signing_bytes(sibling)
            ).signature
            sibling["sigs"] = ["0B" + provenance._b64url_encode(signature)]
            sibling_bytes = provenance.canonical_bytes(sibling) + b"\n"
        else:
            if sibling_kind == "discontinuous":
                sibling["s"] = "3"
            else:
                del sibling["a"][0]["claim_type"]
            sibling_bytes = _resign_packet(sibling, identity_dir=identity_dir)
        sibling_path = valid_path.with_name(f"{sibling['d']}.json")
        sibling_path.write_bytes(sibling_bytes)

    result = provenance.validate_packet(
        valid_path, workspace_root=tmp_path, provenance_root=output_root
    )
    sibling_result = provenance.validate_packet(
        sibling_path, workspace_root=tmp_path, provenance_root=output_root
    )

    assert result.ok is True, result.errors
    assert sibling_result.ok is False


def test_duplicate_copy_of_exact_digest_is_not_a_fork(tmp_path, monkeypatch):
    """The same signed packet at a second path remains duplicate evidence."""
    from packages.activity_log import provenance

    monkeypatch.setattr(provenance, "WORKSPACE_ROOT", tmp_path)
    output_root = tmp_path / ".agent-surface" / "provenance"
    identity_dir = tmp_path / "id"
    entry = {
        "claim_type": "proposal",
        "truth_status": "specified",
        "source_systems": ["unit-test"],
        "created_at": "2026-08-11T00:00:00Z",
        "human_collision_node": "unit-test",
        "artifact_refs": [],
        "evidence_refs": [{"type": "test", "ref": "unit"}],
        "risks": [],
        "benefits": [],
        "next_action": "prior",
    }
    provenance.create_packet(
        [entry],
        identity_dir=identity_dir,
        output_root=output_root,
        prior_digest=None,
    )
    _packet, packet_path = provenance.create_packet(
        [{**entry, "created_at": "2026-08-11T00:00:01Z", "next_action": "valid"}],
        identity_dir=identity_dir,
        output_root=output_root,
    )
    duplicate_path = output_root / "duplicate" / packet_path.name
    duplicate_path.parent.mkdir()
    duplicate_path.write_bytes(packet_path.read_bytes())

    results = [
        provenance.validate_packet(
            path, workspace_root=tmp_path, provenance_root=output_root
        )
        for path in (packet_path, duplicate_path)
    ]

    assert [(result.ok, result.errors) for result in results] == [
        (True, []),
        (True, []),
    ]


@pytest.mark.parametrize(
    ("sequence", "expected_error"),
    [
        ("4", "E_PROVENANCE_SEQUENCE_DISCONTINUOUS"),
        ("not-decimal", "E_PROVENANCE_SEQUENCE_INVALID"),
    ],
)
def test_genesis_packet_requires_zero_decimal_sequence(
    tmp_path, monkeypatch, sequence, expected_error
):
    """A signed packet with no prior must be canonical genesis sequence zero."""
    from packages.activity_log import provenance

    monkeypatch.setattr(provenance, "WORKSPACE_ROOT", tmp_path)
    output_root = tmp_path / ".agent-surface" / "provenance"
    identity_dir = tmp_path / "id"
    packet, packet_path = provenance.create_packet(
        [
            {
                "claim_type": "proposal",
                "truth_status": "specified",
                "source_systems": ["unit-test"],
                "created_at": "2026-08-11T00:00:00Z",
                "human_collision_node": "unit-test",
                "artifact_refs": [],
                "evidence_refs": [{"type": "test", "ref": "unit"}],
                "risks": [],
                "benefits": [],
                "next_action": "none",
            }
        ],
        identity_dir=identity_dir,
        output_root=output_root,
        prior_digest=None,
    )
    packet["s"] = sequence
    packet_path.write_bytes(_resign_packet(packet, identity_dir=identity_dir))

    result = provenance.validate_packet(
        packet_path, workspace_root=tmp_path, provenance_root=output_root
    )

    assert result.ok is False
    assert expected_error in result.errors


def test_payload_entry_missing_required_field_is_invalid(tmp_path, monkeypatch):
    """A packet whose entry omits required v1.4 fields is invalid even with consent + a root.

    Guards the governed hard block: validate_packet().ok must not pass for a
    malformed entry that carries only consent_ref + a non-packet evidence root.
    """
    from packages.activity_log import provenance

    monkeypatch.setattr(provenance, "WORKSPACE_ROOT", tmp_path)
    out = tmp_path / ".agent-surface" / "provenance"
    _p, path = provenance.create_packet(
        [
            {
                # claim_type / truth_status / source_systems / next_action /
                # risks / benefits all omitted on purpose.
                "created_at": "2026-06-13T00:00:00Z",
                "consent_ref": {"decision_action_hash": "uhCAk" + ("a" * 32)},
                "evidence_refs": [{"type": "test", "ref": "x"}],
            }
        ],
        identity_dir=tmp_path / "id",
        output_root=out,
        prior_digest=None,
    )
    result = provenance.validate_packet(
        path, workspace_root=tmp_path, provenance_root=out
    )
    assert result.ok is False
    assert any(e.startswith("E_PROVENANCE_ENTRY_FIELD_MISSING") for e in result.errors)


def test_payload_entry_malformed_artifact_ref_is_invalid(tmp_path, monkeypatch):
    """An entry with all required fields present but a malformed artifact_ref is invalid."""
    from packages.activity_log import provenance

    monkeypatch.setattr(provenance, "WORKSPACE_ROOT", tmp_path)
    out = tmp_path / ".agent-surface" / "provenance"
    _p, path = provenance.create_packet(
        [
            {
                "claim_type": "proposal",
                "truth_status": "specified",
                "source_systems": ["unit-test"],
                "created_at": "2026-06-13T00:00:00Z",
                "human_collision_node": "unit-test",
                # Bad sha256 (not 64-hex) — must be rejected.
                "artifact_refs": [{"path": "FLOSS/x.md", "sha256": "deadbeef"}],
                "evidence_refs": [{"type": "test", "ref": "x"}],
                "risks": [],
                "benefits": [],
                "next_action": "noop",
            }
        ],
        identity_dir=tmp_path / "id",
        output_root=out,
        prior_digest=None,
    )
    result = provenance.validate_packet(
        path, workspace_root=tmp_path, provenance_root=out
    )
    assert result.ok is False
    assert "E_PROVENANCE_ARTIFACT_REF_INVALID" in result.errors


def test_deleted_ancestor_artifact_warns_but_does_not_fail_descendant(
    tmp_path, monkeypatch
):
    """A packet attests to a past state; deleting that artifact later must not
    poison every descendant on the chain.

    Regression for the 2026-08-10 finding: a throwaway probe file
    (`packages/_hook_live_probe.py`) was hook-touched, packeted, then deleted.
    Because ancestor artifact-existence was re-checked on every descendant
    validation, `submit_claim` failed with
    E_PROVENANCE_INVALID/E_PROVENANCE_ARTIFACT_MISSING for every later edit —
    the hook generated packets that could never be accepted.
    """
    from packages.activity_log import provenance

    monkeypatch.setattr(provenance, "WORKSPACE_ROOT", tmp_path)
    identity_dir = tmp_path / "identity"
    output_root = tmp_path / "packets"

    def entry(artifact):
        return {
            "claim_type": "proposal",
            "truth_status": "specified",
            "source_systems": ["unit-test"],
            "created_at": "2026-08-10T00:00:00Z",
            "human_collision_node": "anthony",
            "artifact_refs": [
                provenance.artifact_ref(artifact, workspace_root=tmp_path)
            ],
            "evidence_refs": [{"type": "test", "ref": "unit"}],
            "risks": [],
            "benefits": [],
            "next_action": "none",
        }

    doomed = tmp_path / "scratch_probe.py"
    doomed.write_text("# temporary probe\n", encoding="utf-8")
    provenance.create_packet(
        [entry(doomed)], identity_dir=identity_dir, output_root=output_root
    )

    survivor = tmp_path / "real_module.py"
    survivor.write_text("VALUE = 1\n", encoding="utf-8")
    _child, child_path = provenance.create_packet(
        [entry(survivor)], identity_dir=identity_dir, output_root=output_root
    )

    # The ancestor's artifact goes away, as scratch files do.
    doomed.unlink()

    result = provenance.validate_packet(
        child_path, workspace_root=tmp_path, provenance_root=output_root
    )

    assert result.ok is True, f"descendant must stay valid, got {result.errors}"
    # D-B3 (ADR-20): ancestor artifacts are not inspected at all any more, so the
    # missing scratch probe produces neither an error nor a warning. Before D-B3
    # this raised a warning, because ancestors ran the full artifact pass with
    # only absence downgraded — the same pass whose fatal hash-mismatch branch
    # rejected 100% of pilot submissions.
    assert "E_PROVENANCE_ARTIFACT_MISSING" not in result.errors
    assert "E_PROVENANCE_ARTIFACT_MISSING" not in result.warnings

    # The descendant's OWN missing artifact is still fatal.
    survivor.unlink()
    own = provenance.validate_packet(
        child_path, workspace_root=tmp_path, provenance_root=output_root
    )
    assert own.ok is False
    assert "E_PROVENANCE_ARTIFACT_MISSING" in own.errors


def test_edited_ancestor_artifact_does_not_fail_descendant(tmp_path, monkeypatch):
    """D-B3 (ADR-20): re-editing a file must not kill the chain.

    This is the defect that produced a 100% rejection rate across the entire
    provenance pilot. An ancestor packet records the hash a file had when it was
    written; the next edit makes that hash stale forever. Ancestors stay in the
    `p` chain, so before D-B3 one re-edit invalidated every future packet the
    same agent could ever produce.

    Distinct from the deleted-artifact case above: deletion was already
    downgraded to a warning, mutation was fatal, and mutation is what ordinary
    work does constantly.
    """
    from packages.activity_log import provenance

    monkeypatch.setattr(provenance, "WORKSPACE_ROOT", tmp_path)
    identity_dir = tmp_path / "identity"
    output_root = tmp_path / "packets"

    def entry(artifact):
        return {
            "claim_type": "proposal",
            "truth_status": "specified",
            "source_systems": ["unit-test"],
            "created_at": "2026-08-24T00:00:00Z",
            "human_collision_node": "anthony",
            "artifact_refs": [
                provenance.artifact_ref(artifact, workspace_root=tmp_path)
            ],
            "evidence_refs": [{"type": "test", "ref": "unit"}],
            "risks": [],
            "benefits": [],
            "next_action": "none",
        }

    module = tmp_path / "module_under_work.py"
    module.write_text("VALUE = 1\n", encoding="utf-8")
    provenance.create_packet(
        [entry(module)], identity_dir=identity_dir, output_root=output_root
    )

    # Second edit to the same file, then a second packet — the exact shape of a
    # hook firing twice on one module during a work session.
    module.write_text("VALUE = 2\n", encoding="utf-8")
    _child, child_path = provenance.create_packet(
        [entry(module)], identity_dir=identity_dir, output_root=output_root
    )

    result = provenance.validate_packet(
        child_path, workspace_root=tmp_path, provenance_root=output_root
    )

    assert result.ok is True, f"descendant must stay valid, got {result.errors}"
    assert "E_PROVENANCE_ARTIFACT_HASH_MISMATCH" not in result.errors
    assert "E_PROVENANCE_ARTIFACT_HASH_MISMATCH" not in result.warnings

    # Depth 0 stays strict: the packet under validation must still hash true.
    module.write_text("VALUE = 3\n", encoding="utf-8")
    own = provenance.validate_packet(
        child_path, workspace_root=tmp_path, provenance_root=output_root
    )
    assert own.ok is False
    assert "E_PROVENANCE_ARTIFACT_HASH_MISMATCH" in own.errors


@pytest.mark.parametrize("evidence_type", ["file", "log", "activity", "source_chain"])
def test_d3_evidence_types_are_accepted(tmp_path, monkeypatch, evidence_type):
    """D-A1 (ADR-20): one evidence-type authority, so D3 actually takes effect.

    The v1.5 D3 widening reached the spec, the schema and
    claim_schema.EVIDENCE_TYPES but missed the literal in provenance.py, which
    is the set validate_packet enforces. Packets using a D3 type were
    schema-valid and then rejected with E_PROVENANCE_EVIDENCE_REF_INVALID.
    """
    from packages.activity_log import provenance
    from packages.orchestrator.claim_schema import EVIDENCE_TYPES

    assert evidence_type in EVIDENCE_TYPES
    assert provenance._EVIDENCE_REF_TYPES is EVIDENCE_TYPES

    monkeypatch.setattr(provenance, "WORKSPACE_ROOT", tmp_path)
    artifact = tmp_path / "artifact.py"
    artifact.write_text("VALUE = 1\n", encoding="utf-8")

    _packet, packet_path = provenance.create_packet(
        [
            {
                "claim_type": "proposal",
                "truth_status": "specified",
                "source_systems": ["unit-test"],
                "created_at": "2026-08-24T00:00:00Z",
                "human_collision_node": "anthony",
                "artifact_refs": [
                    provenance.artifact_ref(artifact, workspace_root=tmp_path)
                ],
                "evidence_refs": [{"type": evidence_type, "ref": "unit"}],
                "risks": [],
                "benefits": [],
                "next_action": "none",
            }
        ],
        identity_dir=tmp_path / "identity",
        output_root=tmp_path / "packets",
    )

    result = provenance.validate_packet(
        packet_path, workspace_root=tmp_path, provenance_root=tmp_path / "packets"
    )
    assert result.ok is True, f"{evidence_type} rejected: {result.errors}"
    assert "E_PROVENANCE_EVIDENCE_REF_INVALID" not in result.errors


@pytest.mark.parametrize(
    ("field_name", "expected_error"),
    [
        ("artifact_refs", "E_PROVENANCE_ENTRY_FIELD_MISSING:artifact_refs"),
        ("evidence_refs", "E_PROVENANCE_ENTRY_FIELD_MISSING:evidence_refs"),
    ],
)
def test_signed_packet_with_non_list_reference_field_returns_structured_invalid(
    tmp_path, monkeypatch, field_name, expected_error
):
    """A signed malformed list field is invalid without escaping as TypeError."""
    from packages.activity_log import provenance

    monkeypatch.setattr(provenance, "WORKSPACE_ROOT", tmp_path)
    out = tmp_path / ".agent-surface" / "provenance"
    entry = {
        "claim_type": "proposal",
        "truth_status": "specified",
        "source_systems": ["unit-test"],
        "created_at": "2026-06-13T00:00:00Z",
        "human_collision_node": "unit-test",
        "artifact_refs": [],
        "evidence_refs": [{"type": "test", "ref": "x"}],
        "risks": [],
        "benefits": [],
        "next_action": "noop",
    }
    entry[field_name] = 1
    _packet, path = provenance.create_packet(
        [entry],
        identity_dir=tmp_path / "id",
        output_root=out,
        prior_digest=None,
    )

    result = provenance.validate_packet(
        path, workspace_root=tmp_path, provenance_root=out
    )

    assert result.ok is False
    assert expected_error in result.errors


def _build_chain(provenance, tmp_path, length):
    """Create `length` linked packets and return the tip's path."""
    artifact = tmp_path / "artifact.txt"
    artifact.write_text("content", encoding="utf-8")
    output_root = tmp_path / "packets"
    identity_dir = tmp_path / "identity"
    packet_path = None
    for index in range(length):
        _packet, packet_path = provenance.create_packet(
            [
                {
                    "claim_type": "proposal",
                    "truth_status": "specified",
                    "source_systems": ["unit-test"],
                    "created_at": f"2026-05-24T10:00:{index % 60:02d}Z",
                    "human_collision_node": "anthony",
                    "artifact_refs": [
                        provenance.artifact_ref(artifact, workspace_root=tmp_path)
                    ],
                    "evidence_refs": [{"type": "test", "ref": "unit"}],
                    "risks": [],
                    "benefits": [],
                    "next_action": "none",
                }
            ],
            identity_dir=identity_dir,
            output_root=output_root,
        )
    return packet_path


def test_prior_chain_longer_than_recursion_limit_still_validates(tmp_path, monkeypatch):
    """A chain longer than Python's recursion limit must validate, not crash.

    The prior walk deliberately does not increment `_depth` (max_depth bounds
    the evidence DAG, not a linear chain), which left the chain bounded only by
    the interpreter stack: measured ~1.1 frames per link, so a ~900-link chain
    exhausted the default 1000 limit and a 1000-link honest chain raised
    RecursionError instead of returning a PacketValidation. Provenance
    validation gates substrate claims, so past that length the gate stopped
    producing verdicts at all rather than producing a negative one.
    """
    from packages.activity_log import provenance

    monkeypatch.setattr(provenance, "WORKSPACE_ROOT", tmp_path)
    limit = sys.getrecursionlimit()
    packet_path = _build_chain(provenance, tmp_path, limit + 200)

    result = provenance.validate_packet(packet_path, workspace_root=tmp_path)

    assert result.ok is True, result.errors
    assert "E_PROVENANCE_RECURSION_DEPTH_EXCEEDED" not in result.errors


def test_chain_validation_cost_stays_roughly_linear(tmp_path, monkeypatch):
    """Guard the fork check against going quadratic again.

    _has_valid_same_position_competitor used to read EVERY packet on EVERY
    validated packet, so an n-link walk performed n^2 file reads: profiling a
    300-link chain showed 90k reads and 97% of runtime there, and wall time went
    10s -> 90s -> 365s for 200 -> 600 -> 1200 links. Sharing one chain-position
    index across the walk made it linear. Asserting a generous ratio rather than
    absolute timings so this does not turn into a flaky benchmark.
    """
    from packages.activity_log import provenance

    monkeypatch.setattr(provenance, "WORKSPACE_ROOT", tmp_path)

    short_dir = tmp_path / "short"
    short_dir.mkdir()
    long_dir = tmp_path / "long"
    long_dir.mkdir()

    short_tip = _build_chain(provenance, short_dir, 60)
    long_tip = _build_chain(provenance, long_dir, 240)

    start = time.perf_counter()
    assert provenance.validate_packet(short_tip, workspace_root=short_dir).ok
    short_elapsed = max(time.perf_counter() - start, 1e-4)

    start = time.perf_counter()
    assert provenance.validate_packet(long_tip, workspace_root=long_dir).ok
    long_elapsed = time.perf_counter() - start

    # 4x the links. Linear would be ~4x; quadratic would be ~16x. Allow a wide
    # margin for CI noise while still catching a return to quadratic behaviour.
    assert long_elapsed < short_elapsed * 10, (
        f"chain validation looks superlinear: {short_elapsed:.3f}s for 60 links "
        f"vs {long_elapsed:.3f}s for 240"
    )


def test_a_hole_below_the_head_is_enumerated_not_concealed(tmp_path, monkeypatch):
    """Deleting a mid-chain packet must leave an undeniable, named trace.

    Three behaviours have been tried here. Truncating the walk on an
    unreachable ancestor made pruning a way to CONCEAL a break: remove the link
    and every descendant validates with nothing in the result mentioning it.
    Making it fatal at every depth stopped concealment but bricked honest
    chains, because a signed packet cannot be re-derived once lost, so a hole is
    permanent and every future packet inherits it.

    The D-B3 addendum (ADR-20, operator-approved 2026-08-24) keeps the property
    that actually matters: the hole is DETECTED AND ENUMERATED by sequence
    number. Sequence numbers are per-agent and monotonic, so a deleted packet
    leaves an arithmetic gap whether or not its file survives. The walk resumes
    below the gap and still verifies the rest of history down to genesis.
    """
    from packages.activity_log import provenance

    monkeypatch.setattr(provenance, "WORKSPACE_ROOT", tmp_path)
    artifact = tmp_path / "artifact.txt"
    artifact.write_text("content", encoding="utf-8")
    output_root = tmp_path / "packets"
    identity_dir = tmp_path / "identity"

    paths = []
    for index in range(5):
        _packet, packet_path = provenance.create_packet(
            [
                {
                    "claim_type": "proposal",
                    "truth_status": "specified",
                    "source_systems": ["unit-test"],
                    "created_at": f"2026-08-24T10:{index:02d}:00Z",
                    "human_collision_node": "anthony",
                    "artifact_refs": [
                        provenance.artifact_ref(artifact, workspace_root=tmp_path)
                    ],
                    "evidence_refs": [{"type": "test", "ref": "unit"}],
                    "risks": [],
                    "benefits": [],
                    "next_action": "none",
                }
            ],
            identity_dir=identity_dir,
            output_root=output_root,
        )
        paths.append(packet_path)

    head = paths[-1]
    assert provenance.validate_packet(head, workspace_root=tmp_path).ok is True

    # Prune a packet two links below the head -- deep enough that the old code
    # took the "truncate the walk" path rather than the immediate-prior path.
    paths[2].unlink()

    result = provenance.validate_packet(head, workspace_root=tmp_path)
    # The head still carries current work...
    assert result.ok is True, result.errors
    # ...but the loss is named, by the exact sequence number, so an auditor can
    # go looking for what is missing. Silence here would be the actual defect.
    assert "E_PROVENANCE_CHAIN_GAP:2" in result.warnings

    # A fork is a different animal and stays fatal: something IS signed into
    # the vacated slot and the child points elsewhere, which is a rewrite, not
    # a loss. Build one by re-signing a surviving packet into sequence 2.
    forged = json.loads(paths[1].read_text(encoding="utf-8"))
    forged["s"] = "2"
    forged["a"][0]["next_action"] = "substituted"
    forged_bytes = _resign_packet(forged, identity_dir=identity_dir)
    (output_root / "forged.json").write_bytes(forged_bytes)

    forked = provenance.validate_packet(head, workspace_root=tmp_path)
    assert forked.ok is False
    assert "E_PROVENANCE_CHAIN_FORK" in forked.errors


# RFC-004, points 2 and 3: the reuse of `filelock` counts as done when tests call
# it for the need written down, a lock that ends with its process.

_HOLD_AND_DIE = """
import os, sys
from pathlib import Path
from packages.activity_log.provenance import _file_lock
lock = _file_lock(Path(sys.argv[1]))  # dropping the object would release it
lock.acquire()
print("held", flush=True)
sys.stdin.read(1)
os._exit(1)
"""


@pytest.mark.parametrize("name", [".identity.lock", ".sequence.lock", ".anchor-scan.lock"])
def test_a_lock_is_held_by_a_live_writer_and_ends_with_a_crashed_one(
    tmp_path, monkeypatch, name
):
    import subprocess

    from packages.activity_log import provenance

    monkeypatch.setattr(provenance, "_LOCK_TIMEOUT_SECONDS", 0.2)
    lock_path = tmp_path / name
    with subprocess.Popen(
        [sys.executable, "-c", _HOLD_AND_DIE, str(lock_path)],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        cwd=Path(provenance.__file__).resolve().parents[2],
    ) as child:
        try:
            assert child.stdout.readline().strip() == b"held"
            with pytest.raises(TimeoutError):
                provenance._file_lock(lock_path).acquire()
        finally:
            child.stdin.close()
            child.wait(timeout=10)
        assert child.returncode == 1, "the holder must die without releasing"

    with provenance._file_lock(lock_path):
        pass


def test_a_file_left_by_the_old_lock_does_not_block(tmp_path):
    """The old lock was the file's existence. Now only the held handle counts."""
    from packages.activity_log import provenance

    lock_path = tmp_path / ".identity.lock"
    lock_path.write_text("abandoned-token", encoding="utf-8")
    with provenance._file_lock(lock_path):
        pass


def _use_the_sequence(identity_dir):
    from packages.activity_log import provenance

    with provenance._sequence_lock(identity_dir):
        pass


def _use_the_identity(identity_dir):
    from packages.activity_log import provenance

    provenance.load_or_create_identity(identity_dir)


@pytest.mark.parametrize(
    "name, use", [(".identity.lock", _use_the_identity), (".sequence.lock", _use_the_sequence)]
)
def test_the_real_writers_wait_for_a_held_lock_and_ignore_a_left_file(
    tmp_path, monkeypatch, name, use
):
    """A lock made of the file's existence would fail the first half, no lock the second."""
    from filelock import FileLock

    from packages.activity_log import provenance

    monkeypatch.setattr(provenance, "_LOCK_TIMEOUT_SECONDS", 0.2)
    (tmp_path / name).write_text("left behind just now", encoding="utf-8")
    use(tmp_path)
    with FileLock(tmp_path / name):
        with pytest.raises(TimeoutError):
            use(tmp_path)


def test_garbage_in_a_vacated_slot_does_not_declare_a_fork(tmp_path, monkeypatch):
    """A fork claim needs a VALID occupant, not any JSON that names the slot.

    `_build_position_index` reads every JSON file under the provenance root
    before anything is validated, so an unsigned object asserting some agent's
    identity and sequence lands in the index. Treating that as an occupant let
    unrelated corruption -- or a hand-written file -- turn an enumerable gap
    into a fatal fork on every later packet in a chain that is otherwise fine.
    """
    from packages.activity_log import provenance

    monkeypatch.setattr(provenance, "WORKSPACE_ROOT", tmp_path)
    artifact = tmp_path / "artifact.txt"
    artifact.write_text("content", encoding="utf-8")
    output_root = tmp_path / "packets"
    identity_dir = tmp_path / "identity"

    paths = []
    for index in range(5):
        _packet, packet_path = provenance.create_packet(
            [
                {
                    "claim_type": "proposal",
                    "truth_status": "specified",
                    "source_systems": ["unit-test"],
                    "created_at": f"2026-08-25T10:{index:02d}:00Z",
                    "human_collision_node": "anthony",
                    "artifact_refs": [
                        provenance.artifact_ref(artifact, workspace_root=tmp_path)
                    ],
                    "evidence_refs": [{"type": "test", "ref": "unit"}],
                    "risks": [],
                    "benefits": [],
                    "next_action": "none",
                }
            ],
            identity_dir=identity_dir,
            output_root=output_root,
        )
        paths.append(packet_path)

    head = paths[-1]
    identity = json.loads(head.read_text(encoding="utf-8"))["i"]

    # Vacate slot 2, then drop unsigned garbage that claims it.
    paths[2].unlink()
    (output_root / "garbage.json").write_text(
        json.dumps(
            {"t": "prov", "i": identity, "s": "2", "p": None, "d": "E" + "z" * 43}
        ),
        encoding="utf-8",
    )

    result = provenance.validate_packet(head, workspace_root=tmp_path)
    assert (
        "E_PROVENANCE_CHAIN_FORK" not in result.errors
    ), "unsigned garbage must not establish that a slot is occupied"
    assert result.ok is True, result.errors
    assert "E_PROVENANCE_CHAIN_GAP:2" in result.warnings


def _chain(provenance, tmp_path, identity_dir, output_root, count):
    artifact = tmp_path / "artifact.txt"
    artifact.write_text("content", encoding="utf-8")
    paths = []
    for index in range(count):
        _packet, packet_path = provenance.create_packet(
            [
                {
                    "claim_type": "proposal",
                    "truth_status": "specified",
                    "source_systems": ["unit-test"],
                    "created_at": f"2026-08-25T12:{index:02d}:00Z",
                    "human_collision_node": "anthony",
                    "artifact_refs": [
                        provenance.artifact_ref(artifact, workspace_root=tmp_path)
                    ],
                    "evidence_refs": [{"type": "test", "ref": "unit"}],
                    "risks": [],
                    "benefits": [],
                    "next_action": "none",
                }
            ],
            identity_dir=identity_dir,
            output_root=output_root,
        )
        paths.append(packet_path)
    return paths


def test_KNOWN_LIMIT_head_truncation_is_undetectable(tmp_path, monkeypatch):
    """F-01, rated Critical by the 2026-08-25 external meta-audit.

    This test asserts a LIMITATION, not a guarantee. It exists so the limit is
    reproducible and so the day an external anchor lands, this test fails loudly
    and has to be rewritten rather than quietly continuing to pass.

    Gap enumeration finds holes relative to the highest sequence number still
    present. An adversary who can write to the packet store deletes everything
    above sequence n and presents n as current; there is no gap to find, because
    the evidence that higher sequences existed was in the deleted packets.
    Nothing inside a self-signed chain distinguishes this from an agent that
    simply has not written since n.

    Closing it requires a periodically published, externally observed commitment
    to the chain head. See docs/specs/provenance-packet.spec.md, "Known Limits
    Of Gap Enumeration", and ADR-20's trust boundary section.
    """
    from packages.activity_log import provenance

    monkeypatch.setattr(provenance, "WORKSPACE_ROOT", tmp_path)
    output_root = tmp_path / "packets"
    identity_dir = tmp_path / "identity"
    paths = _chain(provenance, tmp_path, identity_dir, output_root, 6)

    assert provenance.validate_packet(paths[-1], workspace_root=tmp_path).ok is True

    # The adversary rolls the store back to sequence 2.
    for path in paths[3:]:
        path.unlink()

    truncated = provenance.validate_packet(paths[2], workspace_root=tmp_path)
    assert truncated.ok is True, truncated.errors
    assert (
        truncated.warnings == []
    ), "no warning is raised, and that is the finding: truncation is silent"


def test_KNOWN_LIMIT_bypass_then_delete_downgrades_a_refusal(tmp_path, monkeypatch):
    """F-02, rated High by the 2026-08-25 external meta-audit.

    Also asserts a LIMITATION. The fatal/enumerated distinction is evaluated
    against occupancy at VALIDATION time, so the ordering matters: bypass a live
    packet (refused) and delete it afterwards (enumerated). Closing this needs a
    second, append-only occupancy record that deletion cannot reach.
    """
    from packages.activity_log import provenance

    monkeypatch.setattr(provenance, "WORKSPACE_ROOT", tmp_path)
    output_root = tmp_path / "packets"
    identity_dir = tmp_path / "identity"
    artifact = tmp_path / "artifact.txt"
    artifact.write_text("content", encoding="utf-8")

    paths = _chain(provenance, tmp_path, identity_dir, output_root, 2)
    genesis = json.loads(paths[0].read_text(encoding="utf-8"))

    # Sequence 2 points past the live sequence-1 packet, straight at genesis.
    _bypass, bypass_path = provenance.create_packet(
        [
            {
                "claim_type": "proposal",
                "truth_status": "specified",
                "source_systems": ["unit-test"],
                "created_at": "2026-08-25T12:09:00Z",
                "human_collision_node": "anthony",
                "artifact_refs": [
                    provenance.artifact_ref(artifact, workspace_root=tmp_path)
                ],
                "evidence_refs": [{"type": "test", "ref": "unit"}],
                "risks": [],
                "benefits": [],
                "next_action": "none",
            }
        ],
        identity_dir=identity_dir,
        output_root=output_root,
        prior_digest=genesis["d"],
    )

    refused = provenance.validate_packet(bypass_path, workspace_root=tmp_path)
    assert refused.ok is False
    assert "E_PROVENANCE_SEQUENCE_DISCONTINUOUS" in refused.errors

    # Same packet, unchanged and still signed. Only the store changed.
    paths[1].unlink()

    downgraded = provenance.validate_packet(bypass_path, workspace_root=tmp_path)
    assert downgraded.ok is True, downgraded.errors
    assert "E_PROVENANCE_CHAIN_GAP:1" in downgraded.warnings


def test_invalid_file_sorting_first_does_not_hide_a_valid_occupant(
    tmp_path, monkeypatch
):
    """The index kept only the FIRST path per slot, so garbage could mask a fork.

    `_build_position_index` walks candidates sorted by path. Retaining one entry
    per (identity, sequence) meant an unsigned file whose name sorts earlier
    became the sole occupant of that slot; the validity probe then checked only
    that file, read the slot as empty, and a child bypassing the real signed
    packet escaped E_PROVENANCE_CHAIN_FORK.

    The occupancy question is "does ANY valid packet hold this slot", not "is
    the first thing I happened to find valid".
    """
    from packages.activity_log import provenance

    monkeypatch.setattr(provenance, "WORKSPACE_ROOT", tmp_path)
    output_root = tmp_path / "packets"
    identity_dir = tmp_path / "identity"
    artifact = tmp_path / "artifact.txt"
    artifact.write_text("content", encoding="utf-8")

    paths = _chain(provenance, tmp_path, identity_dir, output_root, 2)
    genesis = json.loads(paths[0].read_text(encoding="utf-8"))
    live = json.loads(paths[1].read_text(encoding="utf-8"))

    # Unsigned decoy at the same (identity, sequence) as the live packet, named
    # so it sorts before the digest-named real one.
    (output_root / "0000-decoy.json").write_text(
        json.dumps(
            {
                "t": "prov",
                "i": live["i"],
                "s": live["s"],
                "p": live["p"],
                "d": "E" + "z" * 43,
            }
        ),
        encoding="utf-8",
    )

    # A child at sequence 2 whose prior digest resolves to nothing, so the walk
    # takes the GAP path and consults the sequence index for slot 1. A valid
    # packet holds that slot, so this must be a FORK, not an enumerated gap.
    assert genesis["d"]  # genesis exists; the child simply does not point at it
    _bypass, bypass_path = provenance.create_packet(
        [
            {
                "claim_type": "proposal",
                "truth_status": "specified",
                "source_systems": ["unit-test"],
                "created_at": "2026-08-25T13:00:00Z",
                "human_collision_node": "anthony",
                "artifact_refs": [
                    provenance.artifact_ref(artifact, workspace_root=tmp_path)
                ],
                "evidence_refs": [{"type": "test", "ref": "unit"}],
                "risks": [],
                "benefits": [],
                "next_action": "none",
            }
        ],
        identity_dir=identity_dir,
        output_root=output_root,
        prior_digest="E" + ("q" * 43),
    )

    result = provenance.validate_packet(bypass_path, workspace_root=tmp_path)
    assert (
        "E_PROVENANCE_CHAIN_GAP:1" not in result.warnings
    ), "a decoy sorting first must not make an occupied slot read as a gap"
    assert "E_PROVENANCE_CHAIN_FORK" in result.errors, result.errors


def test_decoy_claiming_an_ancestor_digest_does_not_poison_the_walk(
    tmp_path, monkeypatch
):
    """The digest index was last-write-wins where the slot index was fixed.

    `_sequence_index` was taught to retain every occupant, but `chain_index` --
    built from the same scan, keyed on each packet's internal `d` -- kept only
    the last entry seen. A malformed file that copies a genuine ancestor's `d`
    and sorts after it replaced that ancestor's path, so the walk validated the
    decoy and every descendant inherited its errors, while the correctly named
    signed packet sat untouched on disk.

    Fixing one reader of a scan and not its sibling is the same mistake twice.
    """
    from packages.activity_log import provenance

    monkeypatch.setattr(provenance, "WORKSPACE_ROOT", tmp_path)
    output_root = tmp_path / "packets"
    identity_dir = tmp_path / "identity"
    paths = _chain(provenance, tmp_path, identity_dir, output_root, 3)

    head = paths[-1]
    assert provenance.validate_packet(head, workspace_root=tmp_path).ok is True

    # Genesis rather than the immediate prior. This used to be forced: the
    # first hop resolved by FILENAME and never consulted chain_index at all.
    # Both hops now share `_cursor_for`, and
    # test_root_level_decoy_does_not_win_the_first_hop covers the other end.
    middle = json.loads(paths[0].read_text(encoding="utf-8"))

    # Same claimed digest, garbage content, name sorts last.
    (output_root / "zzzz-decoy.json").write_text(
        json.dumps(
            {
                "t": "prov",
                "i": middle["i"],
                "s": middle["s"],
                "p": middle["p"],
                "d": middle["d"],
                "v": middle["v"],
                "a": [],
                "sigs": [],
            }
        ),
        encoding="utf-8",
    )

    result = provenance.validate_packet(head, workspace_root=tmp_path)
    assert result.ok is True, (
        f"a decoy copying an ancestor digest must not poison the walk: "
        f"{result.errors}"
    )


def test_root_level_decoy_does_not_win_the_first_hop(tmp_path, monkeypatch):
    """The immediate prior was resolved by a different path than every other hop.

    The loop's later hops picked a candidate that VALIDATES out of chain_index,
    but the initial cursor called `_find_packet_by_digest`, which checks
    `provenance_root / f"{digest}.json"` first and returns it deterministically.
    So a decoy dropped at the root under the parent's digest won the first hop
    every time, and an otherwise valid child inherited the decoy's errors --
    the same structure fixed at one reader and not its sibling, a third time.

    Aimed at the IMMEDIATE prior on purpose: that is the hop the earlier decoy
    test had to avoid.
    """
    from packages.activity_log import provenance

    monkeypatch.setattr(provenance, "WORKSPACE_ROOT", tmp_path)
    output_root = tmp_path / "packets"
    identity_dir = tmp_path / "identity"
    paths = _chain(provenance, tmp_path, identity_dir, output_root, 3)

    head = paths[-1]
    assert provenance.validate_packet(head, workspace_root=tmp_path).ok is True

    parent = json.loads(paths[-2].read_text(encoding="utf-8"))
    head_packet = json.loads(head.read_text(encoding="utf-8"))
    assert head_packet["p"] == parent["d"], "test aims at the immediate prior"

    # Exactly the path _find_packet_by_digest probes before any glob.
    decoy = output_root / f"{parent['d']}.json"
    assert not decoy.exists(), "real packets are filed into dated subdirectories"
    decoy.write_text(
        json.dumps(
            {
                "t": "prov",
                "i": parent["i"],
                "s": parent["s"],
                "p": parent["p"],
                "d": parent["d"],
                "v": parent["v"],
                "a": [],
                "sigs": [],
            }
        ),
        encoding="utf-8",
    )

    result = provenance.validate_packet(head, workspace_root=tmp_path)
    assert result.ok is True, (
        f"a root-level decoy must not win the first hop: {result.errors}"
    )


def test_unresolved_consent_is_reported_not_silent(tmp_path, monkeypatch):
    """The consent gate accepts any non-empty string. Say so, in the result.

    `entry_has_consent()` checks that `decision_action_hash` is a non-empty
    string and never resolves it against a real ConsentDecision, so a governed
    System/Substrate claim is admitted on the strength of a string somebody
    typed. Four independent audits rated this Critical.

    It stays a WARNING rather than an error deliberately: making it fatal today
    would block every governed claim in the repository, which is the b0de2fe
    mistake -- correct by the letter of the contract, and it bricks the system.
    The point is that the hole is no longer invisible.
    """
    from packages.activity_log import provenance

    monkeypatch.setattr(provenance, "WORKSPACE_ROOT", tmp_path)
    artifact = tmp_path / "artifact.txt"
    artifact.write_text("content", encoding="utf-8")

    _packet, packet_path = provenance.create_packet(
        [
            {
                "claim_type": "AdrChange",
                "truth_status": "specified",
                "source_systems": ["unit-test"],
                "created_at": "2026-08-25T14:00:00Z",
                "human_collision_node": "anthony",
                "artifact_refs": [
                    provenance.artifact_ref(artifact, workspace_root=tmp_path)
                ],
                "evidence_refs": [{"type": "test", "ref": "unit"}],
                "consent_ref": {"decision_action_hash": "totally-made-up"},
                "risks": [],
                "benefits": [],
                "next_action": "none",
            }
        ],
        identity_dir=tmp_path / "identity",
        output_root=tmp_path / "packets",
    )

    result = provenance.validate_packet(packet_path, workspace_root=tmp_path)

    # The gate still admits it -- that is the defect being made visible.
    assert result.ok is True, result.errors
    assert any(
        provenance.CONSENT_UNRESOLVED in warning for warning in result.warnings
    ), result.warnings


def test_a_packet_without_consent_raises_no_consent_warning(tmp_path, monkeypatch):
    """Only packets CLAIMING consent get the marker; ordinary ones stay quiet."""
    from packages.activity_log import provenance

    monkeypatch.setattr(provenance, "WORKSPACE_ROOT", tmp_path)
    artifact = tmp_path / "artifact.txt"
    artifact.write_text("content", encoding="utf-8")
    _packet, packet_path = provenance.create_packet(
        [
            {
                "claim_type": "CodeChange",
                "truth_status": "specified",
                "source_systems": ["unit-test"],
                "created_at": "2026-08-25T14:01:00Z",
                "human_collision_node": "anthony",
                "artifact_refs": [
                    provenance.artifact_ref(artifact, workspace_root=tmp_path)
                ],
                "evidence_refs": [{"type": "test", "ref": "unit"}],
                "risks": [],
                "benefits": [],
                "next_action": "none",
            }
        ],
        identity_dir=tmp_path / "identity",
        output_root=tmp_path / "packets",
    )
    result = provenance.validate_packet(packet_path, workspace_root=tmp_path)
    assert not any(
        provenance.CONSENT_UNRESOLVED in warning for warning in result.warnings
    ), result.warnings


def test_a_malformed_prior_is_rejected_not_treated_as_a_gap(tmp_path, monkeypatch):
    """`p` was only ever tested for `is None`.

    A schema-invalid prior — "bogus", 123, "" — was stringified into the lookup,
    missed, and handed to GAP RECOVERY, which resumed further down the chain and
    could return ok=True carrying only E_PROVENANCE_CHAIN_GAP. A packet whose
    prior pointer is not a digest does not have a hole in its chain; it does not
    name a prior at all, and the two must not report the same way.

    The packet has to be SIGNED over the malformed value — editing `p` after the
    fact trips the signature check first, which is what made a naive repro of
    this look like it was already handled.
    """
    from packages.activity_log import provenance

    monkeypatch.setattr(provenance, "WORKSPACE_ROOT", tmp_path)
    output_root = tmp_path / "packets"
    identity_dir = tmp_path / "identity"
    artifact = tmp_path / "artifact.txt"
    artifact.write_text("content", encoding="utf-8")

    def entries():
        return [
            {
                "claim_type": "CodeChange",
                "summary": "s",
                "body": "b",
                "created_at": "2026-08-30T00:00:00Z",
                "human_collision_node": "h",
                "source_systems": ["test"],
                "truth_status": "Verified",
                "artifact_refs": [
                    provenance.artifact_ref(artifact, workspace_root=tmp_path)
                ],
                "evidence_refs": [{"type": "test", "ref": "t"}],
                "risks": [],
                "benefits": [],
                "next_action": "n",
            }
        ]

    provenance.create_packet(
        entries=entries(), identity_dir=identity_dir, output_root=output_root
    )
    _, middle = provenance.create_packet(
        entries=entries(), identity_dir=identity_dir, output_root=output_root
    )
    middle.unlink()  # a real hole, so gap recovery is reachable

    for bogus in ("bogus", "", "Xnotasaid", "E" + "z" * 42):
        _, path = provenance.create_packet(
            entries=entries(),
            identity_dir=identity_dir,
            output_root=output_root,
            prior_digest=bogus,
        )
        result = provenance.validate_packet(path, workspace_root=tmp_path)
        assert result.ok is False, f"p={bogus!r} was accepted"
        assert "E_PROVENANCE_PRIOR_INVALID" in result.errors, (
            f"p={bogus!r} produced {result.errors}"
        )
        assert not any("CHAIN_GAP" in w for w in result.warnings), (
            f"p={bogus!r} was routed into gap recovery"
        )
        path.unlink()


def test_a_wellformed_prior_still_reaches_gap_recovery(tmp_path, monkeypatch):
    """The shape check must not swallow the case gap recovery exists for."""
    from packages.activity_log import provenance

    monkeypatch.setattr(provenance, "WORKSPACE_ROOT", tmp_path)
    output_root = tmp_path / "packets"
    identity_dir = tmp_path / "identity"
    paths = _chain(provenance, tmp_path, identity_dir, output_root, 4)

    paths[1].unlink()  # interior hole, prior pointers all well-formed
    result = provenance.validate_packet(paths[-1], workspace_root=tmp_path)
    assert "E_PROVENANCE_PRIOR_INVALID" not in result.errors
    assert any("CHAIN_GAP" in w for w in result.warnings), (
        "a genuine hole must still be enumerated"
    )


def test_validate_packet_reports_the_digest_of_the_packet_it_was_given(tmp_path, monkeypatch):
    """Every packet in a chain validates under its own digest.

    The chain-index loop once reused the name `digest`, so a non-genesis packet
    that was not the newest came back labelled with another packet's digest.
    The audit keys its records on this field.
    """
    from packages.activity_log import provenance

    monkeypatch.setattr(provenance, "WORKSPACE_ROOT", tmp_path)
    identity_dir = tmp_path / "identity"
    output_root = tmp_path / ".agent-surface" / "provenance"
    made = []
    for index in range(3):
        artifact = tmp_path / f"artifact-{index}.txt"
        artifact.write_text(f"content {index}", encoding="utf-8")
        made.append(
            provenance.create_packet(
                [
                    {
                        "claim_type": "unit",
                        "truth_status": "specified",
                        "source_systems": ["unit-test"],
                        "created_at": f"2026-11-10T00:0{index}:00Z",
                        "human_collision_node": "anthony",
                        "artifact_refs": [
                            provenance.artifact_ref(artifact, workspace_root=tmp_path)
                        ],
                        "evidence_refs": [{"type": "test", "ref": f"digest-{index}"}],
                        "risks": [],
                        "benefits": [],
                        "next_action": f"step {index}",
                    }
                ],
                identity_dir=identity_dir,
                output_root=output_root,
            )
        )

    for packet, path in made:
        result = provenance.validate_packet(
            path, workspace_root=tmp_path, provenance_root=output_root
        )
        assert result.ok, result.errors
        assert result.packet_digest == packet["d"]


_BAD_JSON = [
    b"\xff\xfe not utf-8",
    b'{"d": ' + b"9" * 5000 + b"}",
    b"[" * 100_000 + b"]" * 100_000,
    b"[]",
    b"null",
    b'"a string"',
]
_BAD_JSON_IDS = [
    "invalid-utf8",
    "integer-past-the-digit-limit",
    "nesting-past-the-recursion-limit",
    "list",
    "null",
    "string",
]


@pytest.mark.parametrize("payload", _BAD_JSON, ids=_BAD_JSON_IDS)
def test_an_unreadable_packet_file_is_an_unreadable_validation(tmp_path, payload):
    from packages.activity_log import provenance

    packet_path = tmp_path / "packet.json"
    packet_path.write_bytes(payload)

    result = provenance.validate_packet(packet_path, workspace_root=tmp_path)

    assert result.ok is False
    assert result.errors[0].startswith("E_PROVENANCE_PACKET_UNREADABLE")


@pytest.mark.parametrize("payload", _BAD_JSON, ids=_BAD_JSON_IDS)
def test_an_unreadable_packet_is_left_out_of_the_position_index(tmp_path, payload):
    from packages.activity_log import provenance

    (tmp_path / "bad.json").write_bytes(payload)
    good = {"i": "D", "p": None, "s": "0", "d": "E-good"}
    (tmp_path / "good.json").write_text(json.dumps(good), encoding="utf-8")

    index = provenance._build_position_index(tmp_path)

    assert index == {("D", None, "0"): [(tmp_path / "good.json", "E-good")]}


def test_failed_packet_publication_keeps_previous_head(tmp_path, monkeypatch):
    from packages.activity_log import atomic_replace, provenance

    identity_dir = tmp_path / "identity"
    output_root = tmp_path / "packets"
    first, first_path = provenance.create_packet(
        [{"kind": "note", "detail": "first"}],
        identity_dir=identity_dir,
        output_root=output_root,
    )
    state = provenance._state_path(identity_dir, first["i"])
    previous_state = json.loads(state.read_bytes())
    previous_packet = first_path.read_bytes()
    published_paths = []

    def fail_replace(source, destination):
        assert destination.is_relative_to(output_root)
        assert not destination.exists()
        assert json.loads(source.read_bytes())["p"] == first["d"]
        published_paths.append(destination)
        raise OSError("injected packet publication failure")

    entry = [{"kind": "note", "detail": "second"}]
    with monkeypatch.context() as inject:
        inject.setattr(atomic_replace, "replace_with_retry", fail_replace)
        with pytest.raises(OSError, match="injected packet publication failure"):
            provenance.create_packet(entry, identity_dir=identity_dir, output_root=output_root)

    assert len(published_paths) == 1
    expected_state = dict(previous_state, next_sequence=previous_state['next_sequence'] + 1)
    assert json.loads(state.read_bytes()) == expected_state
    assert first_path.read_bytes() == previous_packet
    assert list(output_root.rglob("*.json")) == [first_path]
    assert not list(output_root.rglob("*.tmp"))
    second, second_path = provenance.create_packet(
        entry, identity_dir=identity_dir, output_root=output_root
    )
    assert second["s"] == str(expected_state["next_sequence"])
    assert second["p"] == first["d"]
    assert not published_paths[0].exists()
    assert second_path.read_bytes() == provenance.canonical_bytes(second) + b"\n"


def test_position_index_only_admits_canonical_decimal_sequence_strings(tmp_path):
    from packages.activity_log import provenance

    files = {}
    for name, sequence in (
        ("genesis", "0"), ("successor", "7"), ("leading-zero", "07"),
        ("numeric-json-value", 7), ("empty-string", ""),
    ):
        path = tmp_path / f"{name}.json"
        files[name] = path
        record = {"i": "fixture", "p": None, "s": sequence, "d": name}
        path.write_text(json.dumps(record), encoding="utf-8")

    index = provenance._build_position_index(tmp_path)
    paths, digests = provenance._sequence_index(index)

    assert paths == {"fixture": {0: [files["genesis"]], 7: [files["successor"]]}}
    assert digests == {"fixture": {0: ["genesis"], 7: ["successor"]}}
    assert set(index) == {("fixture", None, "0"), ("fixture", None, "7")}
