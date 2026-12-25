#!/usr/bin/env python3
"""Repository atlas generator — extend of the 2026-09-15 r2.1 ephemeral pipeline.

Maps ONE immutable Git commit to a dated noncanonical packet (TSV/JSON).
Does not walk a dirty worktree. Does not write into a sealed packet
(directory that already contains SHA256SUMS.txt).

Subcommands:
    generate  inventories + updated context-domains.json
    validate  read-only structural + seal checks; optional external --report
    seal      validate + SHA256SUMS.txt over every other packet file

This script is not an atlas packet file. Do not copy it into --out.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import re
import subprocess
import sys
import tomllib
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any

MAX_EXTRACT = 1_000_000
BINARY_EXTS = {
    ".zip", ".gz", ".tgz", ".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico",
    ".pdf", ".wasm", ".woff", ".woff2", ".ttf", ".otf", ".eot", ".pyc", ".pyo",
    ".so", ".dll", ".exe", ".bin", ".ots", ".parquet", ".mp3", ".mp4", ".webm",
}
L2_PREFIXES = (
    "archive/",
    "docs/research/intake_raw/",
    "docs/research/archive/",
    "ARF/dev/",
    "ARF/test_results/",
    ".claude/",
)
L2_EXACT = {"claude-4.5_11-11-2025.zip", "package-lock.json", "ARF/Cargo.lock", "pprevious_working_task.md"}
L2_SUFFIXES = (".zip", ".gz", ".tgz", ".png", ".jpg", ".jpeg", ".gif", ".webp", ".pdf", ".wasm", ".ots", ".lock")
ALLOWED_PRIORITY = {"L0", "L1", "L2"}
ALLOWED_EVIDENCE = {"verified", "extracted", "inferred", "binary"}
ALLOWED_KIND = {
    "documentation", "source-code", "research", "manifest", "test", "binary",
    "specification", "web-asset", "artifact", "skill", "decision-record",
}
UNSAFE_LEAD = set("=+-@")
HEX40_RE = re.compile(r"^[0-9a-f]{40}$")
SHA256_LINE_RE = re.compile(r"^([0-9a-f]{64})  (.+)$")
REQUIRED_PACKET_FILES = {
    "FILE_INVENTORY.tsv",
    "DIRECTORY_INVENTORY.tsv",
    "PATH_DELTA.tsv",
    "SUMMARY_METHODS.tsv",
    "context-domains.json",
}
OPTIONAL_PACKET_FILES = {"VALIDATION_REPORT.json"}
ALLOWED_TOP_FILES = REQUIRED_PACKET_FILES | OPTIONAL_PACKET_FILES | {"SHA256SUMS.txt"}
ALLOWED_SUMMARY_METHODS = {
    "heading:1",
    "docstring",
    "json:title",
    "json:keys",
    "yaml:keys",
    "definition",
    "first-useful-line",
    "inferred",
    "binary",
    "size-skip",
    "manual-overlay",
}
FILE_HEADER = ["path", "primary_domain", "priority", "artifact_kind", "evidence", "git_mode", "bytes", "blob_sha1", "summary"]
DIR_HEADER = ["path", "primary_domain", "priority", "evidence", "direct_files", "recursive_files", "direct_subdirectories", "summary"]
DELTA_HEADER = ["status", "similarity", "old_path", "new_path", "old_mode", "new_mode", "old_bytes", "new_bytes", "old_blob_sha1", "new_blob_sha1"]
METHOD_HEADER = ["path", "summary_method", "evidence"]
SAMPLE_SEED = "flossi0ullk-repo-atlas"
SAMPLE_L1 = 12
SAMPLE_L2 = 8
NOISE_LINE = re.compile(
    r"""(?x)
    ^(
        \#! |
        from\s+\S+\s+import\b |
        import\s+\S |
        use\s+\w |
        \#\[ |
        \#!\[ |
        \#\s*pragma\b |
        \(function\( |
        \"use\s+strict\" |
        'use\s+strict' |
        package\s+\w |
        fn\s+main\s*\( |
        pub\s+(fn|use|mod|struct|enum|type)\b |
        extern\s+crate\b |
        <!DOCTYPE\b |
        <\?xml\b |
        \.\.\. |
        \*+ |
        -{3,} |
        ={3,}
    )
    """,
    re.I,
)
KNOWN_DIRS = {
    ".github": "Repository ownership, pull-request template, dependency automation, and CI workflows.",
    ".github/workflows": "CI workflow definitions for Python, Rust/Holochain, and CodeQL.",
    "docs/adr": "Architecture decision records and the ADR index.",
    "docs/architecture": "Architecture, operating-model, and operator-orientation documents.",
    "docs/specs": "Normative specifications and JSON schemas.",
    "docs/reviews": "Adversarial review packets and independent-review artifacts; not canon.",
    "packages": "Local agent-node packages: consensus, provenance, reasoning, inference transport.",
    "packages/metacoordinator_mcp": "Passive-router consensus gateway implementation and tests.",
    "packages/source_chain": "File-based source-chain cell implementation.",
    "packages/activity_log": "Activity envelopes, provenance helpers, and local anchors/witnesses.",
    "ARF/dnas/rose_forest/zomes": "Holochain zome folders; only Cargo workspace members are active.",
    "skill-corpus": "Repository-owned portable agent skills.",
    "hooks": "Runtime hook scripts and operator map.",
    "scripts": "Operational Python/PowerShell: routing, materializers, intake, provenance, tests.",
    "archive": "Superseded canon and historical artifacts; never current implementation.",
    "workers/commons-gateway": "Public Cloudflare Worker surface.",
    ".anchors": "Local provenance-anchor series and OpenTimestamps witness files.",
    ".serena": "Residual tracked Serena configuration; operator reports Serena was never adopted.",
    "docs/agent-memory": "Repository-owned shared agent memory; runtime AgentMemory is a different layer.",
    "docs/agent-memory/reference": "Reference notes under repository-owned agent memory (not a global/ namespace at this commit).",
}


class AtlasError(RuntimeError):
    """Fail-closed atlas generation/validation error."""


@dataclass
class AtlasConfig:
    repo: str
    target: str
    comparison: str
    out: Path
    git: str = "git"
    overlay: dict[str, tuple[str, str]] | None = None
    write_report: bool = False
    report_path: Path | None = None
    requested_target: str | None = None
    requested_comparison: str | None = None
    clean: bool = False


def resolve_commit(repo: str, rev: str, git: str = "git") -> str:
    """Resolve a target or comparison ref once to an immutable 40-hex commit SHA."""
    if not rev or not isinstance(rev, str):
        raise AtlasError(f"invalid commit reference: {rev!r}")
    r = subprocess.run(
        [git, "-C", repo, "rev-parse", "--verify", "--quiet", f"{rev}^{{commit}}"],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
    )
    sha = r.stdout.decode("ascii", errors="replace").strip().lower()
    if r.returncode != 0 or not HEX40_RE.match(sha):
        raise AtlasError(f"cannot resolve commit {rev!r} in {repo}: {r.stderr.decode('utf-8', errors='replace').strip()}")
    return sha


def git_bytes(cfg: AtlasConfig, *args: str, input_bytes: bytes | None = None) -> bytes:
    r = subprocess.run(
        [cfg.git, "-C", cfg.repo, *args],
        input=input_bytes,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
    )
    if r.returncode != 0:
        raise AtlasError(f"git {args} rc={r.returncode} {r.stderr[:400]!r}")
    return r.stdout


def match_pattern(path: str, pattern: str) -> bool:
    if pattern == path:
        return True
    if pattern.endswith("/**"):
        prefix = pattern[:-3]
        return path == prefix or path.startswith(prefix + "/")
    if "*" in pattern or "?" in pattern:
        rx = "^" + re.escape(pattern).replace(r"\*\*", ".*").replace(r"\*", "[^/]*").replace(r"\?", ".") + "$"
        return re.match(rx, path) is not None
    return False


def glob_matches(pattern: str, tracked: list[str]) -> list[str]:
    return [p for p in tracked if match_pattern(p, pattern)]


def is_glob(ref: str) -> bool:
    return "*" in ref or "?" in ref or ref.endswith("/**")


def classify_ref(ref: str, tracked: set[str]) -> str:
    """Path-before-command. `pytest.ini` is a file, not a command."""
    if not isinstance(ref, str) or not ref:
        return "empty"
    if ref in tracked:
        return "tracked"
    if any(p == ref or p.startswith(ref + "/") for p in tracked):
        return "tracked-prefix"
    if ref.startswith(("http://", "https://")):
        return "url"
    if ref.startswith(("C:\\", "C:/", "~")):
        return "workspace-or-absolute"
    if any(tok in ref for tok in ("<", ">", " use ", "Use the", "the exact", "live PR", "GitHub")):
        return "prose"
    if ref.startswith(("python ", "git ", "npx ", "cargo ", "pytest ", "npm ")):
        return "command"
    if is_glob(ref):
        return "glob"
    return "missing"


def parse_ls_tree(raw: bytes) -> dict[str, dict]:
    m: dict[str, dict] = {}
    for rec in raw.split(b"\0"):
        if not rec:
            continue
        meta, path_b = rec.split(b"\t", 1)
        mode, typ, obj, size = (p.decode("ascii") for p in meta.split())
        path = path_b.decode("utf-8")
        if path in m:
            raise AtlasError(f"duplicate {path}")
        m[path] = {
            "mode": mode,
            "type": typ,
            "object": obj,
            "size": int(size) if size != "-" else -1,
        }
    return m


def parse_name_status(raw: bytes) -> list[dict]:
    toks = [t.decode("utf-8") for t in raw.split(b"\0") if t]
    i = 0
    rows = []
    while i < len(toks):
        status = toks[i]
        i += 1
        code, sim = status[0], status[1:]
        if code in {"R", "C"}:
            old, new = toks[i], toks[i + 1]
            i += 2
            rows.append({"status": code, "similarity": sim, "old_path": old, "new_path": new})
        else:
            path = toks[i]
            i += 1
            if code == "A":
                rows.append({"status": code, "similarity": sim, "old_path": "", "new_path": path})
            elif code == "D":
                rows.append({"status": code, "similarity": sim, "old_path": path, "new_path": ""})
            else:
                rows.append({"status": code, "similarity": sim, "old_path": path, "new_path": path})
    return rows


def cat_file_batch(cfg: AtlasConfig, shas: list[str]) -> dict[str, bytes]:
    out: dict[str, bytes] = {}
    chunk = 200
    for i in range(0, len(shas), chunk):
        batch = shas[i : i + chunk]
        payload = ("\n".join(batch) + "\n").encode("ascii")
        raw = git_bytes(cfg, "cat-file", "--batch", input_bytes=payload)
        pos = 0
        for sha in batch:
            nl = raw.find(b"\n", pos)
            if nl < 0:
                raise AtlasError("cat-file truncated")
            header = raw[pos:nl].decode("ascii")
            pos = nl + 1
            bits = header.split(" ")
            if len(bits) < 3 or bits[1] == "missing":
                raise AtlasError(header)
            size = int(bits[2])
            data = raw[pos : pos + size]
            if len(data) != size:
                raise AtlasError(f"short {sha}")
            pos += size
            if pos < len(raw) and raw[pos : pos + 1] == b"\n":
                pos += 1
            out[sha] = data
    return out


def looks_opaque_binary(data: bytes) -> bool:
    if not data:
        return False
    sample = data[:8192]
    if b"\x00" in sample:
        return True
    allowed = {9, 10, 13}
    return any(b < 32 and b not in allowed for b in sample)


def sanitize_cell(value: str) -> str:
    """TSV-safe. Formula-leading =+-@ become `text …`, never a leading quote.

    A leading ASCII apostrophe on `@scope/name` looks like a broken package
    name to L0 consumers (r2.1 workers/commons-gateway/package.json).
    """
    if value is None:
        value = ""
    value = value.replace("\x00", "")
    value = value.replace("\t", " ").replace("\r", " ").replace("\n", " ")
    value = re.sub(r"[\x00-\x1f]", " ", value)
    value = re.sub(r" +", " ", value).strip()
    if value[:1] in UNSAFE_LEAD:
        value = "text " + value
    if not value:
        value = "(empty)"
    return value[:240]


def artifact_kind(path: str) -> str:
    name = path.rsplit("/", 1)[-1]
    lower = path.lower()
    ext = "." + name.rsplit(".", 1)[-1].lower() if "." in name else ""
    if name.lower().endswith(".schema.json"):
        ext = ".schema.json"
    if "/docs/adr/" in "/" + path or name.startswith("ADR-"):
        return "decision-record"
    if "skill-corpus/" in path and name == "SKILL.md":
        return "skill"
    if ext in {".zip", ".gz", ".tgz", ".png", ".jpg", ".jpeg", ".gif", ".webp", ".pdf", ".wasm", ".ots"}:
        return "binary"
    if (
        "evals/" in path
        or "/test" in lower
        or name.startswith("test_")
        or name.endswith("_test.py")
        or name.endswith(".test.ts")
    ):
        if ext in {".py", ".rs", ".ts", ".js", ".sh", ".ps1"} or "tests/" in path or path.startswith("tests/"):
            return "test"
    if ext in {".spec.md", ".schema.json"} or "/docs/specs/" in "/" + path:
        return "specification"
    if ext in {".json", ".jsonc", ".yml", ".yaml", ".toml", ".lock", ".ini"} or name in {
        ".gitignore", ".gitattributes", "Cargo.toml", "package.json", "flake.nix", "rust-toolchain.toml",
    }:
        return "manifest"
    if ext in {".md", ".rst", ".txt"}:
        if path.startswith("docs/research/") or path.startswith("docs/knowledge_log/"):
            return "research"
        return "documentation"
    if ext in {".html", ".css", ".svg", ".ts"} and (
        path.startswith("workers/") or path in {"index.html", "styles.css", "favicon.svg"}
    ):
        return "web-asset"
    if ext in {".py", ".rs", ".ts", ".js", ".c", ".h", ".cpp", ".nix", ".sh", ".ps1"}:
        return "source-code"
    if ext in {".html", ".css", ".svg"}:
        return "web-asset"
    return "artifact"


def inferred_summary(path: str, domain: str) -> str:
    kind = artifact_kind(path)
    return f"{kind.replace('-', ' ')} at {path} (primary domain {domain}); open the blob before relying on semantics."


def is_noise_line(ln: str) -> bool:
    s = ln.strip()
    if len(s) < 8:
        return True
    if set(s) <= set(".-_#*=~/\\| []{}()<>:;,") :
        return True
    if NOISE_LINE.match(s):
        return True
    if s.startswith("from ") and " import " in s:
        return True
    if s.startswith(("pub use ", "pub mod ", "mod ", "crate::")):
        return True
    if s.startswith(("!/usr/bin/", "!/bin/", "/usr/bin/env")):
        return True
    return False


def extract_summary(
    path: str,
    data: bytes,
    domain: str,
    overlay: dict[str, tuple[str, str]] | None,
) -> tuple[str, str, str]:
    if overlay and path in overlay:
        text, method = overlay[path]
        return "verified", text, method
    name = path.rsplit("/", 1)[-1]
    ext = "." + name.rsplit(".", 1)[-1].lower() if "." in name else ""
    if ext in BINARY_EXTS or looks_opaque_binary(data):
        return "binary", f"Opaque or binary artifact ({name}); bytes and Git identity only.", "binary"
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        return "binary", f"Non-UTF-8 artifact ({name}); bytes and Git identity only.", "binary"

    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    heading = ""
    md_like = path.lower().endswith((".md", ".markdown", ".rst"))
    if md_like:
        for ln in lines:
            hm = re.match(r"^(#{1,6})\s+(\S.*)$", ln)
            if not hm:
                continue
            rest = hm.group(2).strip()
            if is_noise_line(rest) or rest.startswith("!"):
                continue
            heading = rest
            break
    docstring = ""
    m = re.search(r'^[ru]?"""(.*?)"""', text, re.S | re.M)
    if not m:
        m = re.search(r"^[ru]?'''(.*?)'''", text, re.S | re.M)
    if m:
        docstring = " ".join(m.group(1).strip().split())[:200]
        if is_noise_line(docstring):
            docstring = ""
    json_title = ""
    json_keys = ""
    if ext in {".json", ".jsonc"} or name.endswith(".json"):
        try:
            obj = json.loads(text)
            if isinstance(obj, dict):
                for k in ("title", "name", "id", "description", "purpose"):
                    if isinstance(obj.get(k), str) and obj[k].strip():
                        json_title = obj[k].strip()
                        break
                json_keys = "JSON object with top-level keys: " + ", ".join(list(obj.keys())[:12]) + "."
            elif isinstance(obj, list):
                json_keys = f"JSON array with {len(obj)} top-level items."
        except Exception:
            json_keys = ""
    yaml_keys = ""
    if ext in {".yml", ".yaml"} and not json_keys:
        keys = []
        for ln in text.splitlines():
            if re.match(r"^[A-Za-z0-9_\-]+:", ln):
                keys.append(ln.split(":", 1)[0].strip())
            if len(keys) >= 10:
                break
        if keys:
            yaml_keys = "YAML/document keys: " + ", ".join(keys) + "."

    if heading:
        return "extracted", heading, "heading:1"
    if docstring:
        return "extracted", docstring, "docstring"
    if json_title:
        return "extracted", json_title, "json:title"
    if json_keys:
        return "extracted", json_keys, "json:keys"
    if yaml_keys:
        return "extracted", yaml_keys, "yaml:keys"

    for ln in lines[:80]:
        if ln.startswith(("<!--", "```")):
            continue
        if not md_like and ln.startswith(("#", "//", ";", "--")):
            continue
        if is_noise_line(ln):
            continue
        if ln.startswith(("class ", "def ", "async def ", "struct ", "enum ", "trait ", "impl ", "fn ")):
            return "extracted", ln, "definition"
        if len(ln) >= 12:
            return "extracted", ln, "first-useful-line"
    return "inferred", inferred_summary(path, domain), "inferred"


def containing_dirs(paths: list[str]) -> set[str]:
    dirs: set[str] = set()
    for p in paths:
        parts = p.split("/")
        for i in range(1, len(parts)):
            dirs.add("/".join(parts[:i]))
    return dirs


def write_tsv(path: Path, header: list[str], rows: list[list[str]]) -> None:
    with path.open("w", encoding="utf-8", newline="\n") as f:
        w = csv.writer(f, delimiter="\t", lineterminator="\n", quoting=csv.QUOTE_MINIMAL)
        w.writerow(header)
        for row in rows:
            w.writerow(row)


def load_tsv(path: Path) -> list[dict]:
    with path.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f, delimiter="\t"))


def primary_domain_fn(rules, default):
    def own(path: str) -> str:
        for rule in rules:
            for pat in rule.get("patterns", []):
                if match_pattern(path, pat):
                    return rule["domain"]
        return default
    return own


def l0_from_manifest(man: dict, tracked: set[str]) -> set[str]:
    s: set[str] = set()
    for d in man.get("domains", []):
        if d.get("scope") == "workspace_only":
            continue
        for ref in d.get("l0") or []:
            if ref in tracked:
                s.add(ref)
    for sh in man.get("share_sets", []):
        for ref in sh.get("start") or []:
            if ref in tracked:
                s.add(ref)
    return s


def expand_cost(refs: list[str], tree: dict[str, dict], tracked: list[str]) -> tuple[int, int]:
    files: set[str] = set()
    tset = set(tracked)
    for ref in refs or []:
        kind = classify_ref(ref, tset)
        if kind == "tracked":
            files.add(ref)
        elif kind == "tracked-prefix":
            files.update(p for p in tracked if p == ref or p.startswith(ref + "/"))
        elif kind == "glob":
            files.update(glob_matches(ref, tracked))
    byte_sum = sum(tree[p]["size"] for p in files if p in tree)
    return len(files), byte_sum


def refuse_sealed(out: Path) -> None:
    seal = out / "SHA256SUMS.txt"
    if seal.is_file():
        raise AtlasError(
            f"refusing to write into sealed packet {out} (SHA256SUMS.txt present). "
            "Emit a sibling folder; never patch a sealed atlas in place."
        )


def load_manifest(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise AtlasError(f"missing manifest: {path}") from exc
    except json.JSONDecodeError as exc:
        raise AtlasError(f"invalid JSON in {path}: {exc}") from exc


def _compute_dir_expectations(
    file_rows: list[list[str]], default: str
) -> dict[str, dict[str, str]]:
    """Deterministically compute DIRECTORY_INVENTORY metrics from FILE_INVENTORY rows."""
    paths = [row[0] for row in file_rows]
    dirs = containing_dirs(paths)
    parent_files: dict[str, list] = defaultdict(list)
    rec_files: dict[str, list] = defaultdict(list)
    for row in file_rows:
        p = row[0]
        parent = p.rsplit("/", 1)[0] if "/" in p else ""
        if parent:
            parent_files[parent].append(row)
        parts = p.split("/")
        for i in range(1, len(parts)):
            rec_files["/".join(parts[:i])].append(row)

    out: dict[str, dict[str, str]] = {}
    for d in sorted(dirs, key=lambda s: s.encode("utf-8")):
        rec = rec_files[d]
        direct = parent_files.get(d, [])
        prefix = d + "/"
        child_dirs = {
            p[len(prefix):].split("/", 1)[0]
            for p in paths
            if p.startswith(prefix) and "/" in p[len(prefix):]
        }
        dc = Counter(r[1] for r in rec)
        domain = dc.most_common(1)[0][0] if dc else default
        pris = {r[2] for r in rec}
        pri = "L0" if "L0" in pris else ("L1" if "L1" in pris else "L2")
        if d in KNOWN_DIRS:
            ev, summ = "verified", KNOWN_DIRS[d]
        else:
            ev, summ = "inferred", f"Contains {len(rec)} tracked file(s), primarily classified under {domain}; inspect child rows before relying on semantics."
        out[d] = {
            "path": d,
            "primary_domain": domain,
            "priority": pri,
            "evidence": ev,
            "direct_files": str(len(direct)),
            "recursive_files": str(len(rec)),
            "direct_subdirectories": str(len(child_dirs)),
            "summary": sanitize_cell(summ),
        }
    return out


def _read_header(path: Path) -> list[str]:
    with path.open(encoding="utf-8") as f:
        return f.readline().rstrip("\n").split("\t")


def _check_out_layout(out: Path) -> list[str]:
    """Check an atlas output directory for symlinks, subdirs, or unexpected extra files."""
    errs: list[str] = []
    if not out.is_dir():
        return [f"output directory missing: {out}"]
    for entry in sorted(out.iterdir(), key=lambda p: p.name):
        if entry.is_symlink():
            errs.append(f"unexpected symlink in packet: {entry.name}")
        elif entry.is_dir():
            errs.append(f"unexpected subdirectory in packet: {entry.name}")
        elif entry.name not in ALLOWED_TOP_FILES:
            errs.append(f"unexpected extra file in packet: {entry.name}")
    return errs


def verify_seal_integrity(out: Path) -> tuple[bool | None, list[str]]:
    """Read-only verification of SHA256SUMS.txt completeness and SHA-256 digests."""
    seal_path = out / "SHA256SUMS.txt"
    if not seal_path.exists():
        return None, []
    errs = _check_out_layout(out)
    seen: dict[str, str] = {}
    for idx, line in enumerate(seal_path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        m = SHA256_LINE_RE.match(line)
        if not m:
            errs.append(f"SHA256SUMS.txt malformed line {idx}")
            continue
        digest, fname = m.group(1), m.group(2)
        if "/" in fname or "\\" in fname or fname in ("", ".", "..") or fname == "SHA256SUMS.txt":
            errs.append(f"SHA256SUMS.txt invalid filename: {fname}")
            continue
        if fname in seen:
            errs.append(f"SHA256SUMS.txt duplicate entry: {fname}")
            continue
        seen[fname] = digest
    for req in sorted(REQUIRED_PACKET_FILES):
        if req not in seen:
            errs.append(f"SHA256SUMS.txt missing required file: {req}")
    present_files = {
        p.name for p in out.iterdir()
        if p.is_file() and not p.is_symlink() and p.name != "SHA256SUMS.txt"
    }
    for extra in sorted(present_files - set(seen)):
        errs.append(f"unsealed extra file in sealed packet: {extra}")
    for fname, expected in sorted(seen.items()):
        fp = out / fname
        if not fp.is_file() or fp.is_symlink():
            errs.append(f"SHA256SUMS.txt target missing: {fname}")
            continue
        actual = hashlib.sha256(fp.read_bytes()).hexdigest()
        if actual != expected:
            errs.append(f"SHA256 mismatch for {fname}: expected {expected} got {actual}")
    return (len(errs) == 0), errs


def generate(cfg: AtlasConfig, manifest_path: Path) -> dict[str, Any]:
    refuse_sealed(cfg.out)
    resolved_target = resolve_commit(cfg.repo, cfg.target, cfg.git)
    resolved_comparison = resolve_commit(cfg.repo, cfg.comparison, cfg.git)
    if cfg.out.exists():
        existing = sorted(cfg.out.iterdir(), key=lambda p: p.name)
        if existing:
            if not cfg.clean:
                raise AtlasError(
                    f"refusing to write into non-empty unsealed directory {cfg.out}; pass --clean or use a fresh directory"
                )
            cleanable = REQUIRED_PACKET_FILES | OPTIONAL_PACKET_FILES
            for entry in existing:
                if entry.is_symlink() or entry.is_dir() or entry.name not in cleanable:
                    raise AtlasError(f"refusing --clean over unexpected item {entry.name} in {cfg.out}")
            for entry in existing:
                entry.unlink()
    cfg.out.mkdir(parents=True, exist_ok=True)
    man = load_manifest(manifest_path)
    rules = man["ownership_policy"]["rules"]
    default = man["ownership_policy"]["default_domain"]
    own = primary_domain_fn(rules, default)
    overlay = cfg.overlay or {}

    target = parse_ls_tree(git_bytes(cfg, "ls-tree", "-rz", "-l", resolved_target))
    old = parse_ls_tree(git_bytes(cfg, "ls-tree", "-rz", "-l", resolved_comparison))
    tracked_paths = sorted(target, key=lambda s: s.encode("utf-8"))
    tracked_set = set(tracked_paths)
    l0_set = l0_from_manifest(man, tracked_set)

    need: list[str] = []
    skip: dict[str, str] = {}
    for p, r in target.items():
        name = p.rsplit("/", 1)[-1]
        ext = "." + name.rsplit(".", 1)[-1].lower() if "." in name else ""
        if r["type"] != "blob":
            skip[p] = "non-blob"
            continue
        if ext in BINARY_EXTS:
            skip[p] = "binary-ext"
            continue
        if r["size"] > MAX_EXTRACT:
            skip[p] = "too-large"
            continue
        need.append(r["object"])
    unique = sorted(set(need))
    blobs = cat_file_batch(cfg, unique) if unique else {}

    file_rows: list[list[str]] = []
    methods: list[list[str]] = []
    evidence_c: Counter[str] = Counter()
    priority_c: Counter[str] = Counter()
    domain_c: Counter[str] = Counter()

    for p in tracked_paths:
        r = target[p]
        domain = own(p)
        if p in l0_set:
            pri = "L0"
        elif p in L2_EXACT or p.startswith(L2_PREFIXES) or p.lower().endswith(L2_SUFFIXES) or p.startswith((".serena/", ".vscode/", ".claude/")):
            pri = "L2"
        else:
            pri = "L1"
        kind = artifact_kind(p)
        if p in overlay:
            ev, summ, method = "verified", overlay[p][0], overlay[p][1]
        elif p in skip:
            reason = skip[p]
            if reason == "binary-ext":
                ev, summ, method = "binary", f"Opaque or binary artifact ({p.rsplit('/', 1)[-1]}); bytes and Git identity only.", "binary"
            elif reason == "too-large":
                ev, summ, method = "inferred", f"Tracked text-capable path exceeds extract bound ({r['size']} bytes); identity only until opened.", "size-skip"
            else:
                ev, summ, method = "inferred", inferred_summary(p, domain), "inferred"
        else:
            ev, summ, method = extract_summary(p, blobs[r["object"]], domain, overlay)
        file_rows.append([p, domain, pri, kind, ev, r["mode"], str(r["size"]), r["object"], sanitize_cell(summ)])
        methods.append([p, method, ev])
        evidence_c[ev] += 1
        priority_c[pri] += 1
        domain_c[domain] += 1

    write_tsv(
        cfg.out / "FILE_INVENTORY.tsv",
        ["path", "primary_domain", "priority", "artifact_kind", "evidence", "git_mode", "bytes", "blob_sha1", "summary"],
        file_rows,
    )
    write_tsv(cfg.out / "SUMMARY_METHODS.tsv", ["path", "summary_method", "evidence"], methods)

    dir_expect = _compute_dir_expectations(file_rows, default)
    dir_rows = [
        [
            info["path"], info["primary_domain"], info["priority"], info["evidence"],
            info["direct_files"], info["recursive_files"], info["direct_subdirectories"], info["summary"],
        ]
        for info in dir_expect.values()
    ]
    write_tsv(cfg.out / "DIRECTORY_INVENTORY.tsv", DIR_HEADER, dir_rows)

    raw_delta = git_bytes(cfg, "diff", "--name-status", "-z", "-M", resolved_comparison, resolved_target)
    delta_recs = parse_name_status(raw_delta)
    delta_rows = []
    for rec in delta_recs:
        old_p, new_p = rec["old_path"], rec["new_path"]
        old_e, new_e = old.get(old_p), target.get(new_p)
        delta_rows.append([
            rec["status"], rec["similarity"], old_p, new_p,
            old_e["mode"] if old_e else "", new_e["mode"] if new_e else "",
            str(old_e["size"]) if old_e else "", str(new_e["size"]) if new_e else "",
            old_e["object"] if old_e else "", new_e["object"] if new_e else "",
        ])
    write_tsv(cfg.out / "PATH_DELTA.tsv", DELTA_HEADER, delta_rows)

    for sh in man.get("share_sets", []):
        sf, sb = expand_cost(sh.get("start") or [], target, tracked_paths)
        ef, eb = expand_cost(sh.get("expand") or [], target, tracked_paths)
        sh["context_cost"] = {
            "start": {"files": sf, "bytes": sb},
            "expand": {"files": ef, "bytes": eb},
        }
    for d in man.get("domains", []):
        did = d["id"]
        if d.get("scope") == "workspace_only":
            d["tracked_files"] = 0
        else:
            d["tracked_files"] = domain_c.get(did, 0)
    man.setdefault("target", {})
    man["target"]["commit"] = resolved_target
    man["target"]["comparison_commit"] = resolved_comparison
    man["target"]["requested_target"] = cfg.requested_target or cfg.target
    man["target"]["requested_comparison"] = cfg.requested_comparison or cfg.comparison
    man["target"]["tracked_files"] = len(file_rows)
    man["target"]["tracked_directories"] = len(dir_rows)
    man["target"]["l0_paths"] = len(l0_set)
    (cfg.out / "context-domains.json").write_text(
        json.dumps(man, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    return {
        "pid": os.getpid(),
        "file_rows": len(file_rows),
        "dir_rows": len(dir_rows),
        "delta_rows": len(delta_rows),
        "l0_from_manifest": len(l0_set),
        "evidence": dict(evidence_c),
        "priority": dict(priority_c),
    }


def l0_disposition(path: str, summary: str, evidence: str, method: str) -> tuple[str, str]:
    s = (summary or "").strip()
    md_like = path.lower().endswith((".md", ".markdown", ".rst"))
    if method == "heading:1" and not md_like:
        return "fail", "heading:1 on non-markdown (comment-as-heading)"
    if evidence == "extracted":
        if s.lstrip("'").startswith(("!/", "#!/", "from ", "import ", "#[", "use ")):
            return "fail", "noise extract"
    if "open the blob" in s.lower():
        return "fail", "inferred placeholder"
    if len(s) < 16:
        return "fail", "too-short"
    if method == "first-useful-line" and (s.endswith(",") or s.startswith(("export ", "const ", "function ", "htmlResponse"))):
        return "fail", "code-fragment first line"
    if evidence == "inferred" and method == "inferred":
        return "fail", "L0 inferred"
    return "pass", "ok"


def cell_bad(val: str) -> list[str]:
    errs = []
    if val is None:
        return ["None"]
    if "\t" in val or "\n" in val or "\r" in val or "\x00" in val:
        errs.append("control")
    if any(ord(c) < 32 for c in val):
        errs.append("ascii-control")
    if val[:1] in UNSAFE_LEAD:
        errs.append("formula")
    return errs


def glob_match_count(pattern: str, tracked: list[str]) -> int:
    return sum(1 for p in tracked if match_pattern(p, pattern))


def sample_paths(paths: list[str], n: int, salt: str) -> list[str]:
    ranked = sorted(paths, key=lambda p: hashlib.sha256(f"{SAMPLE_SEED}:{salt}:{p}".encode()).hexdigest())
    return ranked[:n]


def _resolve_report_dest(cfg: AtlasConfig) -> Path | None:
    report_dest = cfg.report_path if cfg.report_path is not None else (cfg.out / "VALIDATION_REPORT.json" if cfg.write_report else None)
    if report_dest is not None and (cfg.out / "SHA256SUMS.txt").exists():
        out_res = cfg.out.resolve()
        dest_res = report_dest.resolve()
        if dest_res == out_res or out_res in dest_res.parents:
            raise AtlasError(f"refusing to write validation report inside sealed packet {cfg.out}")
    return report_dest


def validate(cfg: AtlasConfig) -> dict[str, Any]:
    report_dest = _resolve_report_dest(cfg)
    errors: list[str] = []
    notes: list[str] = []
    errors.extend(_check_out_layout(cfg.out))
    seal_ok, seal_errs = verify_seal_integrity(cfg.out)
    errors.extend(seal_errs)

    resolved_target = resolve_commit(cfg.repo, cfg.target, cfg.git)
    resolved_comparison = resolve_commit(cfg.repo, cfg.comparison, cfg.git)
    git_tree = parse_ls_tree(git_bytes(cfg, "ls-tree", "-rz", "-l", resolved_target))
    old_tree = parse_ls_tree(git_bytes(cfg, "ls-tree", "-rz", "-l", resolved_comparison))
    for req in sorted(REQUIRED_PACKET_FILES):
        if not (cfg.out / req).is_file():
            raise AtlasError(f"missing required packet file {cfg.out / req}")
    files = load_tsv(cfg.out / "FILE_INVENTORY.tsv")
    dirs = load_tsv(cfg.out / "DIRECTORY_INVENTORY.tsv")
    deltas = load_tsv(cfg.out / "PATH_DELTA.tsv")
    methods = load_tsv(cfg.out / "SUMMARY_METHODS.tsv")
    man = json.loads((cfg.out / "context-domains.json").read_text(encoding="utf-8"))
    git_paths = set(git_tree)
    tracked_list = sorted(git_paths)

    header = _read_header(cfg.out / "FILE_INVENTORY.tsv")
    if header != FILE_HEADER:
        errors.append(f"FILE header {header}")

    tsv_paths = [r["path"] for r in files]
    tsv_set = set(tsv_paths)
    if len(tsv_paths) != len(tsv_set):
        errors.append(f"duplicate file paths {len(tsv_paths)-len(tsv_set)}")
    missing = sorted(git_paths - tsv_set)
    extra = sorted(tsv_set - git_paths)
    if missing:
        errors.append(f"missing files {len(missing)}")
    if extra:
        errors.append(f"extra files {len(extra)}")

    mode_mm = blob_mm = size_mm = empty_summ = bad_cells = bad_pri = bad_ev = bad_kind = 0
    by_path = {}
    for r in files:
        p = r["path"]
        by_path[p] = r
        g = git_tree.get(p)
        if not g:
            continue
        if r["git_mode"] != g["mode"]:
            mode_mm += 1
        if r["blob_sha1"] != g["object"]:
            blob_mm += 1
        if r["bytes"] != str(g["size"]):
            size_mm += 1
        if not r["summary"].strip() or r["summary"].strip() == "(empty)":
            empty_summ += 1
        for col, val in r.items():
            if col == "path":
                continue
            if cell_bad(val):
                bad_cells += 1
        if r["priority"] not in ALLOWED_PRIORITY:
            bad_pri += 1
        if r["evidence"] not in ALLOWED_EVIDENCE:
            bad_ev += 1
        if r["artifact_kind"] not in ALLOWED_KIND:
            bad_kind += 1
    for label, n in [
        ("mode mismatches", mode_mm), ("blob mismatches", blob_mm), ("size mismatches", size_mm),
        ("empty summaries", empty_summ), ("bad cells", bad_cells), ("bad priority", bad_pri),
        ("bad evidence", bad_ev), ("bad kind", bad_kind),
    ]:
        if n:
            errors.append(f"{label} {n}")

    rules = man["ownership_policy"]["rules"]
    default = man["ownership_policy"]["default_domain"]
    own = primary_domain_fn(rules, default)
    ownership_mm = 0
    for r in files:
        got = own(r["path"])
        if got != r["primary_domain"]:
            ownership_mm += 1
    if ownership_mm:
        errors.append(f"ownership mismatches {ownership_mm}")

    domain_ids = [d["id"] for d in man.get("domains", [])]
    share_ids = [s["id"] for s in man.get("share_sets", [])]
    if len(domain_ids) != len(set(domain_ids)):
        errors.append("duplicate domain ids")
    if len(share_ids) != len(set(share_ids)):
        errors.append("duplicate share-set ids")

    tsv_domain_c = Counter(r["primary_domain"] for r in files)
    for d in man.get("domains", []):
        declared = d.get("tracked_files")
        actual = 0 if d.get("scope") == "workspace_only" else tsv_domain_c.get(d["id"], 0)
        if declared != actual:
            errors.append(f"domain {d['id']} tracked_files declared={declared} actual={actual}")

    tgt = man.get("target", {})
    if tgt.get("commit") != resolved_target:
        errors.append(f"manifest commit {tgt.get('commit')} != {resolved_target}")
    if tgt.get("comparison_commit") != resolved_comparison:
        errors.append(f"manifest comparison {tgt.get('comparison_commit')} != {resolved_comparison}")
    if tgt.get("tracked_files") != len(files):
        errors.append(f"manifest tracked_files {tgt.get('tracked_files')} != {len(files)}")
    if tgt.get("tracked_directories") != len(dirs):
        errors.append(f"manifest tracked_directories {tgt.get('tracked_directories')} != {len(dirs)}")

    expected_l0 = l0_from_manifest(man, git_paths)
    inv_l0 = {r["path"] for r in files if r["priority"] == "L0"}
    missing_l0 = sorted(expected_l0 - inv_l0)
    extra_l0 = sorted(inv_l0 - expected_l0)
    if missing_l0:
        errors.append(f"start/l0 paths not inventory L0: {len(missing_l0)} e.g. {missing_l0[:8]}")
    if extra_l0:
        errors.append(f"inventory L0 not in manifest l0/start: {len(extra_l0)} e.g. {extra_l0[:8]}")

    route_errors = []

    def check_refs(owner, key, refs, allow_empty_list):
        for ref in refs or []:
            kind = classify_ref(ref, git_paths)
            if kind in {"url", "command", "prose", "workspace-or-absolute", "empty"}:
                continue
            if kind == "missing":
                route_errors.append((owner, key, ref, "missing"))
            elif kind == "glob":
                n = glob_match_count(ref, tracked_list)
                if n == 0 and ref not in (allow_empty_list or []):
                    route_errors.append((owner, key, ref, "empty-glob"))

    for d in man.get("domains", []):
        if d.get("scope") == "workspace_only":
            continue
        allow = d.get("allow_empty") or []
        for key in ("l0", "l1", "l2"):
            check_refs(("domain", d["id"]), key, d.get(key), allow)
    for s in man.get("share_sets", []):
        allow = s.get("allow_empty") or []
        check_refs(("share", s.get("id")), "start", s.get("start"), allow)
        check_refs(("share", s.get("id")), "expand", s.get("expand"), allow)
        cost = s.get("context_cost") or {}
        for side, refs in (("start", s.get("start")), ("expand", s.get("expand"))):
            if side not in cost or "files" not in cost.get(side, {}) or "bytes" not in cost.get(side, {}):
                errors.append(f"share {s.get('id')} missing context_cost.{side}")
                continue
            n, b = expand_cost(refs or [], git_tree, tracked_list)
            if cost[side].get("files") != n or cost[side].get("bytes") != b:
                errors.append(
                    f"share {s.get('id')} {side} cost stored={cost[side]} recomputed={{'files': {n}, 'bytes': {b}}}"
                )
    if route_errors:
        errors.append(f"route errors {len(route_errors)} e.g. {route_errors[:10]}")

    if _read_header(cfg.out / "DIRECTORY_INVENTORY.tsv") != DIR_HEADER:
        errors.append("DIR header mismatch")
    expected_dirs = containing_dirs(list(git_paths))
    dir_paths = [r["path"] for r in dirs]
    dir_set = set(dir_paths)
    if len(dir_paths) != len(dir_set):
        errors.append(f"duplicate dir paths {len(dir_paths) - len(dir_set)}")
    if expected_dirs - dir_set:
        errors.append(f"missing dirs {len(expected_dirs - dir_set)}")
    if dir_set - expected_dirs:
        errors.append(f"extra dirs {len(dir_set - expected_dirs)}")
    if "." in dir_set:
        errors.append("root directory should not be a TSV row")
    file_rows_norm = [
        [r["path"], r["primary_domain"], r["priority"], r["artifact_kind"], r["evidence"], r["git_mode"], r["bytes"], r["blob_sha1"], r["summary"]]
        for r in files
    ]
    dir_expect = _compute_dir_expectations(file_rows_norm, default)
    dir_mm = []
    for r in dirs:
        dp = r["path"]
        exp_d = dir_expect.get(dp)
        if not exp_d:
            continue
        for col in ("primary_domain", "priority", "evidence", "direct_files", "recursive_files", "direct_subdirectories"):
            if r.get(col) != exp_d[col]:
                dir_mm.append((dp, col, exp_d[col], r.get(col)))
        if not (r.get("summary") or "").strip():
            dir_mm.append((dp, "summary", "non-empty", ""))
        for col, val in r.items():
            if col != "path" and cell_bad(val):
                dir_mm.append((dp, f"cell:{col}", "clean", val))
    if dir_mm:
        errors.append(f"directory metric mismatches {len(dir_mm)} e.g. {dir_mm[:6]}")

    if _read_header(cfg.out / "PATH_DELTA.tsv") != DELTA_HEADER:
        errors.append("DELTA header mismatch")
    git_delta = parse_name_status(git_bytes(cfg, "diff", "--name-status", "-z", "-M", resolved_comparison, resolved_target))
    if len(git_delta) != len(deltas):
        errors.append(f"delta count git={len(git_delta)} tsv={len(deltas)}")
    expected_delta_rows = []
    for rec in git_delta:
        old_p, new_p = rec["old_path"], rec["new_path"]
        old_e, new_e = old_tree.get(old_p), git_tree.get(new_p)
        expected_delta_rows.append({
            "status": rec["status"],
            "similarity": rec["similarity"],
            "old_path": old_p,
            "new_path": new_p,
            "old_mode": old_e["mode"] if old_e else "",
            "new_mode": new_e["mode"] if new_e else "",
            "old_bytes": str(old_e["size"]) if old_e else "",
            "new_bytes": str(new_e["size"]) if new_e else "",
            "old_blob_sha1": old_e["object"] if old_e else "",
            "new_blob_sha1": new_e["object"] if new_e else "",
        })
    ident_mm = 0
    meta_mm = []
    for idx, (g, t) in enumerate(zip(expected_delta_rows, deltas)):
        if g["status"] != t.get("status") or g["old_path"] != t.get("old_path") or g["new_path"] != t.get("new_path"):
            ident_mm += 1
        for col in DELTA_HEADER:
            if t.get(col) != g[col]:
                meta_mm.append((idx, col, g[col], t.get(col)))
                break
    if ident_mm:
        errors.append(f"delta identity mismatches {ident_mm}")
    if meta_mm:
        errors.append(f"delta metadata mismatches {len(meta_mm)} e.g. {meta_mm[:6]}")

    cargo_path = "ARF/Cargo.toml"
    cargo_members: list[str] = []
    if cargo_path in git_tree:
        cargo_dir = cargo_path.rsplit("/", 1)[0] if "/" in cargo_path else ""
        cargo_raw = git_bytes(cfg, "show", f"{resolved_target}:{cargo_path}")
        cargo = tomllib.loads(cargo_raw.decode("utf-8"))
        cargo_members = list(cargo.get("workspace", {}).get("members", []))
        for member in cargo_members:
            clean_m = str(member).strip("/")
            resolved_m = f"{cargo_dir}/{clean_m}" if cargo_dir else clean_m
            if "*" in resolved_m or "?" in resolved_m:
                if not glob_matches(resolved_m, tracked_list):
                    errors.append(f"Cargo member glob matched nothing in tree: {member} -> {resolved_m}")
            elif not any(p == resolved_m or p.startswith(resolved_m + "/") for p in git_paths):
                errors.append(f"Cargo member missing from tree: {member} -> {resolved_m}")
        notes.append(f"cargo_members={cargo_members}")

    if _read_header(cfg.out / "SUMMARY_METHODS.tsv") != METHOD_HEADER:
        errors.append("SUMMARY_METHODS header mismatch")
    method_list = [r["path"] for r in methods]
    method_paths = set(method_list)
    if len(method_list) != len(method_paths):
        errors.append(f"duplicate SUMMARY_METHODS paths {len(method_list) - len(method_paths)}")
    if method_paths != tsv_set:
        errors.append(f"SUMMARY_METHODS path mismatch extra={len(method_paths-tsv_set)} missing={len(tsv_set-method_paths)}")
    bad_methods = []
    for r in methods:
        m_name = r.get("summary_method", "")
        if m_name not in ALLOWED_SUMMARY_METHODS and not m_name.startswith("overlay:"):
            bad_methods.append((r.get("path"), m_name))
        if r.get("path") in by_path and r.get("evidence") != by_path[r["path"]]["evidence"]:
            bad_methods.append((r.get("path"), f"evidence {r.get('evidence')} != {by_path[r['path']]['evidence']}"))
    if bad_methods:
        errors.append(f"invalid summary methods {len(bad_methods)} e.g. {bad_methods[:6]}")

    meth_by = {r["path"]: r for r in methods}
    l0_rows = [r for r in files if r["priority"] == "L0"]
    fail_n = review_n = 0
    l0_disp = []
    for r in sorted(l0_rows, key=lambda x: x["path"]):
        method = meth_by.get(r["path"], {}).get("summary_method", "")
        disp, reason = l0_disposition(r["path"], r["summary"], r["evidence"], method)
        if disp == "fail":
            fail_n += 1
        elif disp == "needs_review":
            review_n += 1
        l0_disp.append({"path": r["path"], "summary": r["summary"], "disposition": disp, "reason": reason, "method": method})
    if fail_n:
        errors.append(f"L0 semantic fail {fail_n} e.g. {[(x['path'], x['reason']) for x in l0_disp if x['disposition']=='fail'][:8]}")
    if review_n:
        errors.append(f"L0 semantic needs_review {review_n}")
    heading_non_md = [
        r["path"] for r in methods
        if r["summary_method"] == "heading:1" and not r["path"].lower().endswith((".md", ".markdown", ".rst"))
    ]
    if heading_non_md:
        errors.append(f"heading:1 on non-markdown {len(heading_non_md)} e.g. {heading_non_md[:6]}")

    quote_at = [r["path"] for r in files if r["summary"].startswith("'@")]
    if quote_at:
        errors.append(f"leading-quote @ sanitizer artifact {quote_at[:6]}")

    text_ext_binary = [
        r["path"] for r in files
        if r["evidence"] == "binary" and r["path"].lower().endswith((".md", ".py", ".rs", ".json", ".toml", ".yml", ".yaml"))
    ]
    if text_ext_binary:
        errors.append(f"text-ext binary {text_ext_binary}")

    report = {
        "ok": not errors,
        "validator": "flossi0ullk-repo-atlas",
        "target": resolved_target,
        "comparison": resolved_comparison,
        "requested_target": cfg.requested_target or cfg.target,
        "requested_comparison": cfg.requested_comparison or cfg.comparison,
        "seal_verified": seal_ok,
        "errors": errors,
        "notes": notes,
        "file_rows": len(files),
        "dir_rows": len(dirs),
        "delta_rows": len(deltas),
        "l0_count": len(inv_l0),
        "cargo_members": cargo_members,
        "semantic_sample": {
            "all_l0_count": len(l0_rows),
            "l0_pass": sum(1 for x in l0_disp if x["disposition"] == "pass"),
            "l0_fail": fail_n,
            "gate": "syntactic L0 gate; not blob-semantic match",
            "l0_summaries": l0_disp,
        },
        "exit_meaning": "exit 0 means the checks implemented here passed, not that L0 summaries match blob meaning.",
    }
    if report_dest is not None:
        report_dest.parent.mkdir(parents=True, exist_ok=True)
        report_dest.write_text(
            json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
    return report


def _pre_seal_internal_check(out: Path) -> None:
    layout_errs = _check_out_layout(out)
    if layout_errs:
        raise AtlasError(f"cannot seal {out}: {'; '.join(layout_errs)}")
    missing = sorted(f for f in REQUIRED_PACKET_FILES if not (out / f).is_file())
    if missing:
        raise AtlasError(f"cannot seal {out}: missing required packet files {missing}")
    if _read_header(out / "FILE_INVENTORY.tsv") != FILE_HEADER:
        raise AtlasError(f"cannot seal {out}: FILE_INVENTORY.tsv header invalid")
    if _read_header(out / "DIRECTORY_INVENTORY.tsv") != DIR_HEADER:
        raise AtlasError(f"cannot seal {out}: DIRECTORY_INVENTORY.tsv header invalid")
    if _read_header(out / "PATH_DELTA.tsv") != DELTA_HEADER:
        raise AtlasError(f"cannot seal {out}: PATH_DELTA.tsv header invalid")
    if _read_header(out / "SUMMARY_METHODS.tsv") != METHOD_HEADER:
        raise AtlasError(f"cannot seal {out}: SUMMARY_METHODS.tsv header invalid")
    man = json.loads((out / "context-domains.json").read_text(encoding="utf-8"))
    files = load_tsv(out / "FILE_INVENTORY.tsv")
    dirs = load_tsv(out / "DIRECTORY_INVENTORY.tsv")
    methods = load_tsv(out / "SUMMARY_METHODS.tsv")
    f_paths = [r["path"] for r in files]
    m_paths = [r["path"] for r in methods]
    d_paths = [r["path"] for r in dirs]
    if len(f_paths) != len(set(f_paths)) or len(m_paths) != len(set(m_paths)) or len(d_paths) != len(set(d_paths)):
        raise AtlasError(f"cannot seal {out}: duplicate paths in TSV")
    if set(f_paths) != set(m_paths):
        raise AtlasError(f"cannot seal {out}: FILE_INVENTORY vs SUMMARY_METHODS mismatch")
    tgt = man.get("target") or {}
    if tgt.get("tracked_files") != len(files) or tgt.get("tracked_directories") != len(dirs):
        raise AtlasError(f"cannot seal {out}: manifest counts disagree with TSVs")


def seal(out: Path, repo: str | None = None, git: str = "git") -> str:
    refuse_sealed(out)
    _pre_seal_internal_check(out)
    if repo is not None:
        man = json.loads((out / "context-domains.json").read_text(encoding="utf-8"))
        tgt = man.get("target") or {}
        rep = validate(
            AtlasConfig(
                repo=str(Path(repo)),
                target=str(tgt.get("commit", "")),
                comparison=str(tgt.get("comparison_commit", "")),
                out=out,
                git=git,
                write_report=False,
            )
        )
        if not rep["ok"]:
            raise AtlasError(f"cannot seal {out}: validation failed: {rep['errors']}")
    files = sorted((p for p in out.iterdir() if p.is_file() and not p.is_symlink() and p.name != "SHA256SUMS.txt"), key=lambda p: p.name)
    lines = []
    for p in files:
        digest = hashlib.sha256(p.read_bytes()).hexdigest()
        lines.append(f"{digest}  {p.name}")
    text = "\n".join(lines) + "\n"
    (out / "SHA256SUMS.txt").write_text(text, encoding="utf-8")
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _cfg_from_args(args: argparse.Namespace) -> AtlasConfig:
    overlay = None
    if getattr(args, "overlay", None):
        raw = json.loads(Path(args.overlay).read_text(encoding="utf-8"))
        overlay = {k: (v[0], v[1]) if isinstance(v, list) else (v["summary"], v.get("method", "manual-overlay")) for k, v in raw.items()}
    rep_arg = getattr(args, "report", None)
    return AtlasConfig(
        repo=str(Path(args.repo)),
        target=args.target,
        comparison=args.comparison,
        out=Path(args.out),
        overlay=overlay,
        write_report=False,
        report_path=Path(rep_arg) if rep_arg else None,
        requested_target=args.target,
        requested_comparison=args.comparison,
        clean=bool(getattr(args, "clean", False)),
    )


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="FLOSSI0ULLK repository atlas generator (r2.1 pipeline, parameterized).")
    sub = p.add_subparsers(dest="cmd", required=True)

    def add_common(sp):
        sp.add_argument("--repo", required=True, help="Git repository (FLOSS), not a dirty worktree walk")
        sp.add_argument("--target", required=True, help="target commit SHA or rev (resolved once upfront)")
        sp.add_argument("--comparison", required=True, help="comparison commit SHA or rev (resolved once upfront)")
        sp.add_argument("--out", required=True, help="output packet directory; must not already be sealed")

    g = sub.add_parser("generate")
    add_common(g)
    g.add_argument("--manifest", required=True, help="context-domains.json template (ownership + routes)")
    g.add_argument("--overlay", default=None, help="optional JSON map of path -> [summary, method]")
    g.add_argument("--clean", action="store_true", help="remove previous unsealed packet files before generating")

    v = sub.add_parser("validate")
    add_common(v)
    v.add_argument("--report", default=None, help="optional external JSON report path; never inside a sealed packet")

    s = sub.add_parser("seal")
    s.add_argument("--out", required=True)
    s.add_argument("--repo", default=None, help="optional Git repo to run full validate() before sealing")

    args = p.parse_args(argv)
    try:
        if args.cmd == "generate":
            cfg = _cfg_from_args(args)
            stats = generate(cfg, Path(args.manifest))
            print(json.dumps(stats, indent=2))
            return 0
        if args.cmd == "validate":
            cfg = _cfg_from_args(args)
            report = validate(cfg)
            print(json.dumps({"ok": report["ok"], "seal_verified": report["seal_verified"], "errors": report["errors"], "file_rows": report["file_rows"]}, indent=2))
            return 0 if report["ok"] else 1
        if args.cmd == "seal":
            digest = seal(Path(args.out), repo=args.repo)
            print(digest)
            return 0
    except AtlasError as exc:
        print(f"atlas error: {exc}", file=sys.stderr)
        return 2
    return 3


if __name__ == "__main__":
    sys.exit(main())
