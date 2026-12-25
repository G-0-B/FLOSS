"""Heartbeat corpus selection and the limits of reference metadata."""

import io
import json
import sys
from urllib.parse import urlsplit

import pytest

from scripts import digest_worker as worker


@pytest.mark.parametrize("override", [False, True])
def test_cli_finds_duplicates_from_another_directory(tmp_path, monkeypatch, capsys, override):
    root = tmp_path / "repo"
    corpus = tmp_path / "custom" if override else root / "docs" / "research"
    corpus.mkdir(parents=True)
    source = tmp_path / "incoming.md"
    source.write_text("A repeat submission.")
    (corpus / "known.md").write_bytes(source.read_bytes())
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(worker, "__file__", str(root / "scripts" / "digest_worker.py"))
    args = ["digest_worker.py", str(source)]
    if override:
        args.extend(["--corpus", "custom"])
    monkeypatch.setattr(sys, "argv", args)
    monkeypatch.setattr(worker.DigestWorker, "digest", lambda *_: [])
    assert worker.main() == 0
    result = json.loads(capsys.readouterr().out)
    assert result["dedup"]["relationship"] == "EXACT_DUPLICATE"
    assert result["grounding"] == {}


@pytest.mark.parametrize("ref,retracted", [
    ("10.1234/garden", False),
    ("10.1234/garden", True),
    ("arxiv:2401.00001", False),
])
def test_resolving_a_citation_does_not_assess_a_claim(tmp_path, monkeypatch, ref, retracted):
    def lookup(request, timeout):
        if ref.startswith("arxiv:"):
            assert urlsplit(request.full_url).hostname == "export.arxiv.org"
            return io.BytesIO(b'<feed xmlns="http://www.w3.org/2005/Atom"><entry>'
                              b'<title>Soil</title><summary>Sand</summary></entry></feed>')
        assert urlsplit(request.full_url).hostname == "api.crossref.org"
        return io.BytesIO(json.dumps({"message": {
            "title": ["Soil"], "is-retracted": retracted,
        }}).encode())

    monkeypatch.setattr(worker.urllib.request, "urlopen", lookup)
    source = tmp_path / "incoming.md"
    source.write_text("Pluto has six moons. " + ref)
    instance = worker.DigestWorker(tmp_path / "empty")
    monkeypatch.setattr(instance, "digest", lambda _: [{"claim": "Pluto has six moons"}])
    result = instance.process_file(source)["grounding"]
    assert result["metadata"][ref]["title"] == "Soil"
    assert result["metadata"][ref]["is_retracted"] is retracted
    (record,) = result["grounding"]
    assert record["scope"]["source_id"] == ref
    assert record["outcome"] == "UNRESOLVED"
    assert record["property"] == "bibliographic_existence_verified"
    assert record["method"] == ("arxiv-api-v1" if ref.startswith("arxiv:") else "crossref-api-v1")


def test_empty_lookup_does_not_verify_a_reference(tmp_path, monkeypatch):
    monkeypatch.setattr(worker.urllib.request, "urlopen", lambda *a, **kw: io.BytesIO(b"{}"))
    result = worker.DigestWorker(tmp_path).ground(
        {"text": "10.1234/missing", "source_path": "article.md"}, []
    )
    assert result["metadata"] == {}
    (record,) = result["grounding"]
    assert record["outcome"] == "INSUFFICIENT_EVIDENCE"
    assert record["property"] == "reference_resolution"
