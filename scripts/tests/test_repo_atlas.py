"""Tests for scripts/repo_atlas.py — extend of the 2026-09-15 r2.1 pipeline.

scripts/tests/ is spec-gate exempt (EXEMPT_SEGMENTS). Stdlib + pytest.
"""

from __future__ import annotations

import importlib.util
import json
import subprocess
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]


def load_atlas():
    spec = importlib.util.spec_from_file_location(
        "repo_atlas_under_test", REPO_ROOT / "scripts" / "repo_atlas.py"
    )
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    import sys
    sys.modules["repo_atlas_under_test"] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def atlas():
    return load_atlas()


def test_classify_ref_path_before_command(atlas):
    tracked = {"pytest.ini", "docs/specs/foo.spec.md"}
    assert atlas.classify_ref("pytest.ini", tracked) == "tracked"
    assert atlas.classify_ref("pytest -q", tracked) == "command"
    assert atlas.classify_ref("missing.ini", tracked) == "missing"


def test_sanitize_cell_does_not_quote_at(atlas):
    out = atlas.sanitize_cell("@flossioullk/commons-gateway-worker")
    assert not out.startswith("'")
    assert out.startswith("text @")
    assert "commons-gateway-worker" in out


def test_utf8_emoji_is_not_binary(atlas):
    data = "# Fractal ✨ coordination\n\nUnicode diagrams belong here.\n".encode("utf-8")
    assert not atlas.looks_opaque_binary(data)
    ev, summ, method = atlas.extract_summary("docs/Fractal.md", data, "docs", overlay=None)
    assert ev == "extracted"
    assert method == "heading:1"
    assert "Fractal" in summ


def test_heading_not_extracted_from_python_comments(atlas):
    data = b'# Public API\n\ndef foo():\n    return 1\n'
    ev, summ, method = atlas.extract_summary("packages/source_chain/cell.py", data, "packages", overlay=None)
    assert method != "heading:1"
    assert "Public API" not in summ or method == "first-useful-line"


def test_analog_docstring_extract(atlas):
    text = '''"""
FLOSSI0ULLK Consensus Gate — ADR-6 Seam 1.

Intercepts proposed structural changes, routes them through analog consensus
(Vote.weight in [-0.999, +0.999]; never exact ±1.0), and records decisions as
ADR stubs for provenance.
"""
'''
    ev, summ, method = atlas.extract_summary(
        "packages/orchestrator/consensus_gate.py", text.encode("utf-8"), "packages", overlay=None
    )
    assert ev == "extracted"
    assert method == "docstring"
    assert "analog consensus" in summ
    assert "ternary consensus" not in summ


def test_refuse_sealed(atlas, tmp_path):
    sealed = tmp_path / "sealed"
    sealed.mkdir()
    (sealed / "SHA256SUMS.txt").write_text("deadbeef  FILE_INVENTORY.tsv\n", encoding="utf-8")
    with pytest.raises(atlas.AtlasError, match="sealed"):
        atlas.refuse_sealed(sealed)


def _git(cwd: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(cwd), *args], check=True, capture_output=True)


def _init_repo(path: Path) -> None:
    path.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=path, check=True, capture_output=True)
    _git(path, "config", "user.email", "atlas-test@example.invalid")
    _git(path, "config", "user.name", "Atlas Test")


def test_generate_validate_tiny_repo(atlas, tmp_path):
    new = tmp_path / "repo"
    _init_repo(new)
    (new / "README.md").write_text("# Old heading for the tiny fixture\n", encoding="utf-8")
    _git(new, "add", "README.md")
    _git(new, "commit", "-q", "-m", "old")
    old_sha = subprocess.check_output(["git", "-C", str(new), "rev-parse", "HEAD"], text=True).strip()

    (new / "README.md").write_text("# New heading for the tiny fixture\n", encoding="utf-8")
    (new / "pytest.ini").write_text("[pytest]\naddopts = -q --strict-markers\n", encoding="utf-8")
    pkg = new / "workers" / "commons-gateway"
    pkg.mkdir(parents=True)
    (pkg / "package.json").write_text(
        json.dumps({"name": "@flossioullk/commons-gateway-worker", "version": "0.1.0"}),
        encoding="utf-8",
    )
    (new / "emoji.md").write_text("# Fractal ✨ Patterns\n\nunicode ok\n", encoding="utf-8")
    gate = new / "packages" / "orchestrator"
    gate.mkdir(parents=True)
    (gate / "consensus_gate.py").write_text(
        '"""Analog consensus gate: voter aggregation and decision thresholds."""\n',
        encoding="utf-8",
    )
    _git(new, "add", ".")
    _git(new, "commit", "-q", "-m", "new")
    new_sha = subprocess.check_output(["git", "-C", str(new), "rev-parse", "HEAD"], text=True).strip()

    out = tmp_path / "packet"
    manifest = {
        "ownership_policy": {
            "default_domain": "other",
            "rules": [
                {"domain": "docs", "patterns": ["*.md"]},
                {"domain": "packages", "patterns": ["packages/**"]},
                {"domain": "workers", "patterns": ["workers/**"]},
            ],
        },
        "domains": [
            {"id": "docs", "l0": ["README.md", "emoji.md"], "l1": [], "l2": []},
            {"id": "packages", "l0": ["packages/orchestrator/consensus_gate.py"], "l1": [], "l2": []},
            {"id": "workers", "l0": ["workers/commons-gateway/package.json"], "l1": [], "l2": []},
            {"id": "other", "l0": ["pytest.ini"], "l1": [], "l2": []},
        ],
        "share_sets": [
            {
                "id": "ci-required-gates",
                "label": "ci",
                "intent": "start files including pytest.ini",
                "start": ["pytest.ini", "README.md"],
                "expand": [],
                "exclusions": [],
                "revision_scope": "test",
                "stopping_condition": "none",
                "hard_stop_notes": "none",
            }
        ],
        "target": {},
    }
    man_path = tmp_path / "manifest.json"
    man_path.write_text(json.dumps(manifest), encoding="utf-8")
    cfg = atlas.AtlasConfig(repo=str(new), target=new_sha, comparison=old_sha, out=out)
    stats = atlas.generate(cfg, man_path)
    assert stats["file_rows"] == 5

    files = {r["path"]: r for r in atlas.load_tsv(out / "FILE_INVENTORY.tsv")}
    assert files["pytest.ini"]["priority"] == "L0"
    assert not files["workers/commons-gateway/package.json"]["summary"].startswith("'@")
    assert "@flossioullk/commons-gateway-worker" in files["workers/commons-gateway/package.json"]["summary"]
    assert files["emoji.md"]["evidence"] != "binary"
    assert "analog" in files["packages/orchestrator/consensus_gate.py"]["summary"].lower()

    written = json.loads((out / "context-domains.json").read_text(encoding="utf-8"))
    cost = written["share_sets"][0]["context_cost"]["start"]
    pytest_bytes = int(files["pytest.ini"]["bytes"])
    readme_bytes = int(files["README.md"]["bytes"])
    assert cost["files"] == 2
    assert cost["bytes"] == pytest_bytes + readme_bytes

    report = atlas.validate(cfg)
    assert report["ok"], report["errors"]
    assert report["semantic_sample"]["l0_fail"] == 0

    sealed_hash = atlas.seal(out)
    assert (out / "SHA256SUMS.txt").is_file()
    assert len(sealed_hash) == 64
    with pytest.raises(atlas.AtlasError, match="sealed"):
        atlas.generate(cfg, man_path)


def _make_rich_fixture_repo(base: Path) -> tuple[Path, str, str, Path]:
    repo = base / "r"
    _init_repo(repo)
    (repo / "README.md").write_text("# Old tiny readme\n", encoding="utf-8")
    (repo / "keep.py").write_text('"""Kept module docstring summary."""\n\nx = 1\n', encoding="utf-8")
    (repo / "rename_me.txt").write_text("hello world for rename detection\n" * 4, encoding="utf-8")
    (repo / "drop_me.txt").write_text("to be removed\n", encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "-q", "-m", "base")
    old_sha = subprocess.check_output(["git", "-C", str(repo), "rev-parse", "HEAD"], text=True).strip()

    (repo / "README.md").write_text("# Updated tiny readme\n", encoding="utf-8")
    (repo / "rename_me.txt").rename(repo / "renamed.txt")
    (repo / "drop_me.txt").unlink()
    (repo / "added.py").write_text('"""Added module docstring summary."""\n\ny = 2\n', encoding="utf-8")
    zome = repo / "ARF" / "dnas" / "rose_forest" / "zomes" / "integrity"
    zome.mkdir(parents=True)
    (repo / "ARF" / "Cargo.toml").write_text(
        '[workspace]\nmembers = ["dnas/rose_forest/zomes/integrity"]\n',
        encoding="utf-8",
    )
    (zome / "Cargo.toml").write_text('[package]\nname = "rose_forest_integrity"\nversion = "0.1.0"\n', encoding="utf-8")
    (zome / "lib.rs").write_text('/// Integrity zome entry point.\npub fn ping() -> u8 { 1 }\n', encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "next")
    new_sha = subprocess.check_output(["git", "-C", str(repo), "rev-parse", "HEAD"], text=True).strip()

    manifest = {
        "ownership_policy": {
            "default_domain": "repo-control",
            "rules": [
                {"domain": "holochain-runtime", "patterns": ["ARF/**"]},
                {"domain": "docs", "patterns": ["*.md"]},
                {"domain": "packages", "patterns": ["*.py"]},
            ],
        },
        "domains": [
            {"id": "docs", "l0": ["README.md"], "l1": [], "l2": []},
            {"id": "packages", "l0": ["keep.py", "added.py"], "l1": [], "l2": []},
            {"id": "holochain-runtime", "l0": ["ARF/Cargo.toml", "ARF/dnas/rose_forest/zomes/integrity/Cargo.toml"], "l1": [], "l2": []},
            {"id": "repo-control", "l0": [], "l1": [], "l2": []},
        ],
        "share_sets": [],
        "target": {},
    }
    man_path = base / "man.json"
    man_path.write_text(json.dumps(manifest), encoding="utf-8")
    return repo, old_sha, new_sha, man_path


def test_a01_validate_readonly_on_sealed_packet_and_rejects_inner_report(atlas, tmp_path):
    repo, old_sha, new_sha, man_path = _make_rich_fixture_repo(tmp_path)
    out = tmp_path / "pkt"
    assert atlas.main(["generate", "--repo", str(repo), "--target", new_sha, "--comparison", old_sha, "--manifest", str(man_path), "--out", str(out)]) == 0
    assert atlas.main(["seal", "--out", str(out)]) == 0

    before = {p.name: p.read_bytes() for p in sorted(out.iterdir())}
    assert "VALIDATION_REPORT.json" not in before

    rc = atlas.main(["validate", "--repo", str(repo), "--target", new_sha, "--comparison", old_sha, "--out", str(out)])
    assert rc == 0
    after = {p.name: p.read_bytes() for p in sorted(out.iterdir())}
    assert before == after

    rc_inner = atlas.main([
        "validate", "--repo", str(repo), "--target", new_sha, "--comparison", old_sha,
        "--out", str(out), "--report", str(out / "VALIDATION_REPORT.json"),
    ])
    assert rc_inner == 2
    assert {p.name: p.read_bytes() for p in sorted(out.iterdir())} == before

    ext_report = tmp_path / "ext_report.json"
    rc_ext = atlas.main([
        "validate", "--repo", str(repo), "--target", new_sha, "--comparison", old_sha,
        "--out", str(out), "--report", str(ext_report),
    ])
    assert rc_ext == 0
    assert ext_report.is_file()
    assert json.loads(ext_report.read_text(encoding="utf-8"))["seal_verified"] is True


def test_a02_cargo_members_resolved_relative_to_arf_dir(atlas, tmp_path):
    repo, old_sha, new_sha, man_path = _make_rich_fixture_repo(tmp_path)
    out = tmp_path / "pkt"
    atlas.generate(atlas.AtlasConfig(repo=str(repo), target=new_sha, comparison=old_sha, out=out), man_path)
    rep = atlas.validate(atlas.AtlasConfig(repo=str(repo), target=new_sha, comparison=old_sha, out=out))
    assert rep["ok"], rep["errors"]

    (repo / "ARF" / "Cargo.toml").write_text(
        '[workspace]\nmembers = ["dnas/rose_forest/zomes/integrity", "dnas/rose_forest/zomes/missing_zome"]\n',
        encoding="utf-8",
    )
    _git(repo, "add", "ARF/Cargo.toml")
    _git(repo, "commit", "-q", "-m", "missing member")
    bad_sha = subprocess.check_output(["git", "-C", str(repo), "rev-parse", "HEAD"], text=True).strip()
    out2 = tmp_path / "pkt2"
    atlas.generate(atlas.AtlasConfig(repo=str(repo), target=bad_sha, comparison=new_sha, out=out2), man_path)
    rep2 = atlas.validate(atlas.AtlasConfig(repo=str(repo), target=bad_sha, comparison=new_sha, out=out2))
    assert not rep2["ok"]
    assert any("missing_zome" in e for e in rep2["errors"])


def test_a03_delta_metadata_detects_corrupt_blob_size_mode_similarity(atlas, tmp_path):
    repo, old_sha, new_sha, man_path = _make_rich_fixture_repo(tmp_path)
    out = tmp_path / "pkt"
    cfg = atlas.AtlasConfig(repo=str(repo), target=new_sha, comparison=old_sha, out=out)
    atlas.generate(cfg, man_path)
    assert atlas.validate(cfg)["ok"]
    delta_path = out / "PATH_DELTA.tsv"
    orig_text = delta_path.read_text(encoding="utf-8")

    # Mutate new_blob_sha1 without changing status/paths
    lines = orig_text.splitlines()
    for idx, ln in enumerate(lines[1:], 1):
        cols = ln.split("\t")
        if cols[0] == "A" and cols[3] == "added.py":
            cols[9] = "0" * 40
            lines[idx] = "\t".join(cols)
            break
    delta_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    rep = atlas.validate(cfg)
    assert not rep["ok"]
    assert any("delta metadata" in e.lower() for e in rep["errors"])

    # Restore and mutate new_bytes only
    delta_path.write_text(orig_text, encoding="utf-8")
    lines = orig_text.splitlines()
    for idx, ln in enumerate(lines[1:], 1):
        cols = ln.split("\t")
        if cols[0] == "M":
            cols[7] = "999999"
            lines[idx] = "\t".join(cols)
            break
    delta_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    rep2 = atlas.validate(cfg)
    assert not rep2["ok"]
    assert any("delta metadata" in e.lower() for e in rep2["errors"])


def test_a04_directory_metrics_and_summary_methods_uniqueness(atlas, tmp_path):
    repo, old_sha, new_sha, man_path = _make_rich_fixture_repo(tmp_path)
    out = tmp_path / "pkt"
    cfg = atlas.AtlasConfig(repo=str(repo), target=new_sha, comparison=old_sha, out=out)
    atlas.generate(cfg, man_path)
    assert atlas.validate(cfg)["ok"]

    dir_path = out / "DIRECTORY_INVENTORY.tsv"
    orig_dir = dir_path.read_text(encoding="utf-8")
    dlines = orig_dir.splitlines()
    cols = dlines[1].split("\t")
    cols[5] = "999999"  # corrupt recursive_files
    dlines[1] = "\t".join(cols)
    dir_path.write_text("\n".join(dlines) + "\n", encoding="utf-8")
    rep = atlas.validate(cfg)
    assert not rep["ok"]
    assert any("directory metric" in e.lower() for e in rep["errors"])
    dir_path.write_text(orig_dir, encoding="utf-8")

    meth_path = out / "SUMMARY_METHODS.tsv"
    orig_meth = meth_path.read_text(encoding="utf-8")
    meth_path.write_text(orig_meth + "README.md\tinvented-locator\textracted\n", encoding="utf-8")
    rep2 = atlas.validate(cfg)
    assert not rep2["ok"]
    assert any("duplicate summary_methods" in e.lower() or "invalid summary methods" in e.lower() for e in rep2["errors"])


def test_a05_symbolic_target_resolved_to_immutable_commit_sha(atlas, tmp_path):
    repo, old_sha, new_sha, man_path = _make_rich_fixture_repo(tmp_path)
    out = tmp_path / "pkt"
    assert atlas.main(["generate", "--repo", str(repo), "--target", "HEAD", "--comparison", old_sha, "--manifest", str(man_path), "--out", str(out)]) == 0
    written = json.loads((out / "context-domains.json").read_text(encoding="utf-8"))
    assert written["target"]["commit"] == new_sha
    assert written["target"]["requested_target"] == "HEAD"


def test_a06_seal_integrity_tamper_empty_and_stale_extra_guards(atlas, tmp_path):
    empty_dir = tmp_path / "empty_pkt"
    empty_dir.mkdir()
    with pytest.raises(atlas.AtlasError):
        atlas.seal(empty_dir)

    repo, old_sha, new_sha, man_path = _make_rich_fixture_repo(tmp_path)
    out = tmp_path / "pkt"
    cfg = atlas.AtlasConfig(repo=str(repo), target=new_sha, comparison=old_sha, out=out)
    atlas.generate(cfg, man_path)
    # Uncleaned non-empty dir must fail regeneration unless clean=True
    with pytest.raises(atlas.AtlasError):
        atlas.generate(cfg, man_path)

    (out / "stale_extra.txt").write_text("oops\n", encoding="utf-8")
    with pytest.raises(atlas.AtlasError):
        atlas.seal(out)
    (out / "stale_extra.txt").unlink()

    atlas.seal(out, repo=str(repo))
    # Tamper with summary & add unlisted extra file after sealing
    readme_extra = out / "unlisted.txt"
    readme_extra.write_text("tamper\n", encoding="utf-8")
    rep = atlas.validate(cfg)
    assert not rep["ok"]
    assert rep["seal_verified"] is False
    readme_extra.unlink()
    inv = out / "FILE_INVENTORY.tsv"
    inv.write_text(inv.read_text(encoding="utf-8") + "\n", encoding="utf-8")
    rep2 = atlas.validate(cfg)
    assert not rep2["ok"]
    assert rep2["seal_verified"] is False
