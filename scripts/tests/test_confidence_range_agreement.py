"""RFC-002 (accepted 2026-12-20): a claim's confidence runs from 0 to 1 everywhere we write it.

The specs, schemas and validation code disagreed on this range for months and nothing
noticed. These tests read the range from each place and compare them.

The network's validation code still accepts -1 to +1 until the Holochain migration. That
gap is recorded in ``KNOWN_NETWORK_RANGE``: closing or changing it must fail here until
this file is updated with it.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator

REPO_ROOT = Path(__file__).resolve().parents[2]
SPECS = REPO_ROOT / "docs" / "specs"
ZOME = REPO_ROOT / "ARF" / "dnas" / "rose_forest" / "zomes" / "integrity" / "src" / "lib.rs"
TERNARY = SPECS / "TERNARY_COMPATIBILITY.md"

WRITE_RANGE = (0.0, 1.0)
KNOWN_NETWORK_RANGE = (-1.0, 1.0)

ENTITIES = {
    "knowledge-triple": ("INV-003", "triple"),
    "knowledge-edge": ("INV-KE-001", "edge"),
}


def _spec_range(entity: str, invariant: str) -> tuple[float, float]:
    text = (SPECS / f"{entity}.spec.md").read_text(encoding="utf-8")
    found = re.search(rf"\*\*{invariant}:\*\* `confidence` MUST be in closed interval \[([-\d.]+), ([-\d.]+)\]", text)
    assert found, f"{entity}.spec.md no longer states {invariant} in a form this test can read"
    return float(found[1]), float(found[2])


def _confidence_schema(entity: str) -> dict:
    schema = json.loads((SPECS / f"{entity}.schema.json").read_text(encoding="utf-8"))
    return schema["properties"]["confidence"]


def _network_range(variable: str) -> tuple[float, float]:
    text = ZOME.read_text(encoding="utf-8")
    found = re.search(rf"\(([-\d.]+?)\.\.=([-\d.]+)\)\.contains\(&{variable}\.confidence\)", text)
    assert found, f"no confidence range check on `{variable}` found in {ZOME.name}"
    return float(found[1]), float(found[2])


@pytest.mark.parametrize("entity", ENTITIES)
def test_spec_states_the_write_range(entity):
    assert _spec_range(entity, ENTITIES[entity][0]) == WRITE_RANGE


@pytest.mark.parametrize("entity", ENTITIES)
@pytest.mark.parametrize(
    "value, valid",
    [(0, True), (0.5, True), (1, True), (-0.001, False), (-0.3, False), (-1, False), (1.001, False), (None, False)],
)
def test_schema_accepts_only_the_write_range(entity, value, valid):
    assert Draft202012Validator(_confidence_schema(entity)).is_valid(value) is valid


@pytest.mark.parametrize("entity", ENTITIES)
def test_network_range_is_the_recorded_gap(entity):
    assert _network_range(ENTITIES[entity][1]) == KNOWN_NETWORK_RANGE


@pytest.mark.parametrize("entity", ENTITIES)
def test_schema_tells_readers_about_the_network_gap(entity):
    assert "-1 to +1" in _confidence_schema(entity)["description"]


def test_signed_value_map_does_not_list_claim_confidence_as_signed():
    signed_table = TERNARY.read_text(encoding="utf-8").split("## Cannot Be Ternary")[0]
    rows = [line for line in signed_table.splitlines() if line.startswith("| `confidence`")]
    assert rows == []
