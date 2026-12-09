"""Provider attribution and the bounded local-embedder probe.

Two PR41 review findings against synthesizer.py:

1. The staged Action derived `provider` from the model id's prefix, so with
   FLOSS_MODEL_BACKEND=omniroute every online voter was recorded as `groq`,
   `mistral`, and so on -- the model's vendor, not the wire the request took.
   scripts/autonomous_synthesis_loop.py records this correctly via
   active_model_backend(), so the two paths disagreed about the same run and
   corrupted exactly the provider-level comparison a transport migration needs.
2. resolve_embedder() health-probed local Ollama with the full 90s embed
   timeout before dispatching any voter. An Ollama that accepts the connection
   but stalls on the embedding endpoint therefore blocked the run past the 120s
   reasoning-MCP timeout, with a working cloud fallback available throughout.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[3]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from packages.reasoning_ensemble import synthesizer  # noqa: E402
from packages.reasoning_ensemble import transport  # noqa: E402


def _response(transport_name: str, model: str) -> synthesizer.VoterResponse:
    return synthesizer.VoterResponse(
        voter_id="v",
        model=model,
        family="f",
        response="text",
        response_hash="h",
        response_embedding=[0.1],
        duration_seconds=0.1,
        transport_name=transport_name,
    )


def test_omniroute_runs_are_attributed_to_omniroute(monkeypatch):
    monkeypatch.setenv("FLOSS_MODEL_BACKEND", "omniroute")
    label = synthesizer._provider_label(_response("litellm", "groq/openai/gpt-oss-120b"))
    assert label == "omniroute", "the wire used, not the model's vendor"


def test_litellm_runs_are_attributed_to_litellm(monkeypatch):
    monkeypatch.setenv("FLOSS_MODEL_BACKEND", "litellm")
    label = synthesizer._provider_label(_response("litellm", "groq/openai/gpt-oss-120b"))
    assert label == "litellm"


def test_local_and_flowith_voters_keep_their_own_labels(monkeypatch):
    monkeypatch.setenv("FLOSS_MODEL_BACKEND", "omniroute")
    assert synthesizer._provider_label(_response("ollama", "gemma3:12b")) == "ollama-local"
    assert synthesizer._provider_label(_response("flowith", "flowith/x")) == "flowith"


def test_the_local_probe_uses_the_short_timeout(monkeypatch):
    seen = {}

    def fake_request(path, payload, timeout):
        seen["timeout"] = timeout
        return {"embedding": [0.1, 0.2]}

    monkeypatch.setattr(synthesizer, "_ollama_request", fake_request)

    synthesizer._local_embed_probe("healthcheck")

    assert seen["timeout"] == synthesizer.EMBED_PROBE_TIMEOUT_SECONDS
    assert seen["timeout"] < synthesizer.EMBED_TIMEOUT_SECONDS


def test_real_embeds_keep_the_full_timeout(monkeypatch):
    seen = {}

    def fake_request(path, payload, timeout):
        seen["timeout"] = timeout
        return {"embedding": [0.1, 0.2]}

    monkeypatch.setattr(synthesizer, "_ollama_request", fake_request)

    synthesizer.ollama_embed("real work")

    assert seen["timeout"] == synthesizer.EMBED_TIMEOUT_SECONDS


def test_a_healthy_probe_selects_the_full_timeout_embedder():
    """The probe decides; the returned callable is the one that does the work."""
    calls = []

    def probe(text):
        calls.append(("probe", text))
        return [0.1]

    def worker(text):
        calls.append(("worker", text))
        return [0.2]

    name, fn = transport.resolve_embedder(probe, local_embed_fn=worker)

    assert name == "mxbai-embed-large"
    assert fn("payload") == [0.2]
    assert calls == [("probe", "healthcheck"), ("worker", "payload")]


def test_one_callable_still_works():
    """Callers passing a single function keep the old behaviour."""
    name, fn = transport.resolve_embedder(lambda t: [0.5])
    assert name == "mxbai-embed-large"
    assert fn("x") == [0.5]


def test_failed_generation_keeps_its_own_transport():
    """A provider failure must be attributed to the provider that failed.

    voter_transport used to be resolved inside the try, and the except branch
    built its VoterResponse without it, so the field fell back to its "litellm"
    default. Every failed ollama or flowith call was therefore recorded as a
    litellm failure in the staged artifact and in _log_synthesis_action() --
    the exact data a provider failure-rate audit reads.
    """

    def _explode(voter, prompt, timeout, ollama_generate):
        raise RuntimeError("provider exploded")

    original = synthesizer.transport.generate
    synthesizer.transport.generate = _explode
    try:
        for wire in ("ollama", "flowith", "litellm"):
            result = synthesizer._dispatch_voter(
                {
                    "voter_id": f"v-{wire}",
                    "model": f"{wire}/m",
                    "family": wire,
                    "transport": wire,
                },
                "prompt",
            )
            assert result.error.startswith("RuntimeError")
            assert result.transport_name == wire, (
                f"{wire} failure attributed to {result.transport_name}"
            )
    finally:
        synthesizer.transport.generate = original


def test_cloud_embedder_receives_the_runs_embedding_budget(monkeypatch):
    """The cloud wrapper must carry the 90s budget, not the client's 60s default.

    resolve_embedder()'s docstring already promised the resolved embedder does
    real work under the normal timeout. The cloud path passed no timeout at all,
    so an embedding finishing between 60s and 90s was recorded as failed and its
    voter dropped -- a run inside its configured budget pushed to DEGRADED by
    the budget not being forwarded.
    """
    # Pinned explicitly: FLOSS_MODEL_BACKEND is read at call time, and with it
    # left to the ambient environment this test took the omniroute branch and
    # made a live HTTP request during the suite.
    monkeypatch.setenv("FLOSS_MODEL_BACKEND", "litellm")
    seen: dict[str, object] = {}

    def _fake_embedding(model, input, timeout=None):  # noqa: A002
        seen["timeout"] = timeout
        return type("R", (), {"data": [{"embedding": [0.1, 0.2]}]})()

    import sys
    import types

    stub = types.ModuleType("litellm")
    stub.embedding = _fake_embedding
    original = sys.modules.get("litellm")
    sys.modules["litellm"] = stub
    try:
        embed = transport._cloud_embed_fn("some/model", 90.0)
        assert embed("text") == [0.1, 0.2]
        assert seen["timeout"] == 90.0
    finally:
        if original is None:
            sys.modules.pop("litellm", None)
        else:
            sys.modules["litellm"] = original


def test_resolve_embedder_threads_the_timeout_to_the_cloud_fallback():
    def _dead_local(_text):
        raise RuntimeError("no local ollama")

    captured: dict[str, object] = {}
    original = transport._cloud_embed_fn

    def _spy(model, timeout=transport.DEFAULT_EMBED_TIMEOUT_SECONDS):
        captured["model"] = model
        captured["timeout"] = timeout
        return lambda text: [0.0]

    transport._cloud_embed_fn = _spy
    try:
        transport.resolve_embedder(_dead_local, embed_timeout=90.0)
        assert captured["timeout"] == 90.0
    finally:
        transport._cloud_embed_fn = original


def test_omniroute_embedder_also_receives_the_budget(monkeypatch):
    """The other branch of the same wrapper, and the one that had the 60s default."""
    monkeypatch.setenv("FLOSS_MODEL_BACKEND", "omniroute")
    seen: dict[str, object] = {}

    import sys
    import types

    stub = types.ModuleType("packages.omniroute_client")

    def _fake_embedding(model, text, *, timeout=60.0):
        seen["timeout"] = timeout
        return [0.3, 0.4]

    stub.embedding = _fake_embedding
    original = sys.modules.get("packages.omniroute_client")
    sys.modules["packages.omniroute_client"] = stub
    try:
        assert transport._cloud_embed_fn("some/model", 90.0)("text") == [0.3, 0.4]
        assert seen["timeout"] == 90.0, (
            "omniroute_client.embedding() defaults to 60s; an embedding "
            "finishing between 60s and 90s was dropped inside its own budget"
        )
    finally:
        if original is None:
            sys.modules.pop("packages.omniroute_client", None)
        else:
            sys.modules["packages.omniroute_client"] = original


def _stage_fixture(monkeypatch, tmp_path):
    from datetime import datetime

    class FixedClock:
        @staticmethod
        def now(tz):
            return datetime(2026, 11, 30, tzinfo=tz)

    monkeypatch.setattr(synthesizer, "datetime", FixedClock)
    monkeypatch.setattr(synthesizer, "WORKSPACE_ROOT", tmp_path)
    staging = tmp_path / "staging"
    monkeypatch.setattr(synthesizer, "ENSEMBLE_STAGING", staging)
    monkeypatch.setattr(transport, "resolve_embedder", lambda *a, **k: ("fixture", None))
    monkeypatch.setattr(synthesizer, "_log_synthesis_action", lambda *a, **k: None)
    pool = [
        {"voter_id": f"v-{index}", "model": "fixture", "family": f"f-{index}", "transport": "ollama"}
        for index in range(synthesizer.MIN_VOTERS)
    ]
    runs = []

    def dispatch(*args):
        runs.append(None)
        return [
            synthesizer.VoterResponse(
                voter_id=voter["voter_id"], model=voter["model"], family=voter["family"],
                response=f"fixture run {len(runs)}", response_hash=str(index),
                response_embedding=[1.0, float(index)], duration_seconds=0.1,
                transport_name="ollama",
            )
            for index, voter in enumerate(pool)
        ]

    monkeypatch.setattr(synthesizer, "dispatch_parallel", dispatch)
    return staging, pool


def test_same_second_runs_keep_distinct_staged_outputs(monkeypatch, tmp_path):
    staging, pool = _stage_fixture(monkeypatch, tmp_path)
    first = synthesizer.synthesize("fixture prompt", voter_pool=pool)
    a = tmp_path / first.staging_path
    first_bytes = a.read_bytes()
    second = synthesizer.synthesize("fixture prompt", voter_pool=pool)
    b = tmp_path / second.staging_path
    assert a != b and a.parent == b.parent == staging
    assert a.read_bytes() == first_bytes
    assert json.loads(first_bytes)["voter_responses"][0]["response"] == "fixture run 1"
    assert json.loads(b.read_bytes())["voter_responses"][0]["response"] == "fixture run 2"
    assert set(staging.glob("*_synthesis.json")) == {a, b}
    assert not list(staging.glob("*.tmp"))


def test_stage_directory_failure_preserves_synthesis_response(monkeypatch, tmp_path, capsys):
    staging, pool = _stage_fixture(monkeypatch, tmp_path)
    staging.write_text("not a directory", encoding="utf-8")
    result = synthesizer.synthesize("fixture prompt", voter_pool=pool)
    assert result.staging_path is None
    assert result.voter_responses[0].response == "fixture run 1"
    assert "failed to stage artifact" in capsys.readouterr().err


@pytest.mark.parametrize("stage_artifact", [True, False])
def test_degraded_round_respects_staging_and_logs_the_artifact(monkeypatch, tmp_path, stage_artifact):
    staging, pool = _stage_fixture(monkeypatch, tmp_path)
    dispatched = synthesizer.dispatch_parallel
    events = []

    def lose_embeddings(*args):
        responses = dispatched(*args)
        for response in responses:
            response.response_embedding = None
            response.error = "fixture: embedder unavailable"
        return responses

    def log(result, *args, **kwargs):
        events.append((kwargs["success"], kwargs["error"], result.staging_path))
        if result.staging_path:
            assert (tmp_path / result.staging_path).is_file()

    monkeypatch.setattr(synthesizer, "dispatch_parallel", lose_embeddings)
    monkeypatch.setattr(synthesizer, "_log_synthesis_action", log)
    result = synthesizer.synthesize("fixture prompt", voter_pool=pool, stage_artifact=stage_artifact)

    assert result.tier_classification.tier == "degraded"
    assert result.tier_classification.consensus_was_measurable is False
    assert events == [(False, f"insufficient_voters: 0/{len(pool)}", result.staging_path)]
    if stage_artifact:
        assert result.staging_path is not None
        artifact = json.loads((tmp_path / result.staging_path).read_bytes())
        assert artifact["tier"] == "degraded"
        assert artifact["embedded_voter_count"] == 0
        assert artifact["voter_responses"][0]["response"] == "fixture run 1"
        assert artifact["voter_responses"][0]["error"] == "fixture: embedder unavailable"
    else:
        assert result.staging_path is None
        assert not staging.exists()


@pytest.mark.parametrize("use_override,expected_tier", [(False, "degraded"), (True, "tier2")])
@pytest.mark.parametrize("mode", ["online", "caller", "mixed", "local"])
def test_online_survivors_keep_the_admission_independence_rule(
    monkeypatch, tmp_path, use_override, expected_tier, mode
):
    _stage_fixture(monkeypatch, tmp_path)
    dispatch_transport = synthesizer.transport
    checker = dispatch_transport.assert_roster_is_independent
    routes = {
        "a": "groq/probe-one", "b": "groq/probe-two", "c": "groq/probe-three",
        "d": "other/probe-four", "e": "third/probe-five",
    }
    index = {
        model: {"surface": model.split("/")[0], "family": name}
        for name, model in routes.items()
    }
    monkeypatch.setitem(checker.__globals__, "_model_index", lambda: index)
    monkeypatch.setenv("FLOSS_ALLOW_DEGRADED_ROSTER", "1" if use_override else "0")
    monkeypatch.setenv(dispatch_transport.ONLINE_PROFILE_ENV, "diverse")
    monkeypatch.setattr(
        dispatch_transport, "resolve_default_voter_specs", lambda **_: routes
    )
    events = []
    monkeypatch.setattr(
        synthesizer, "_log_synthesis_action",
        lambda *args, **kwargs: events.append(kwargs["success"]),
    )

    def dispatch(pool, *_):
        responses = []
        for i, voter in enumerate(pool):
            transport_name = dispatch_transport.voter_transport(voter)
            survives = transport_name == "ollama" if mode in ("mixed", "local") else i < 3
            if mode in ("mixed", "local"):
                dissent = voter["voter_id"].startswith("qwen")
            else:
                dissent = i == 2
            responses.append(synthesizer.VoterResponse(
                voter_id=voter["voter_id"], model=voter["model"], family=voter["family"],
                response="A synthetic response.", response_hash=voter["voter_id"],
                response_embedding=([0., 1.] if dissent else [1., 0.]) if survives else None,
                duration_seconds=0.1, transport_name=transport_name,
                error=None if survives else "fixture timeout",
            ))
        return responses

    monkeypatch.setenv(dispatch_transport.MODE_ENV, "online" if mode == "caller" else mode)
    monkeypatch.setattr(synthesizer, "dispatch_parallel", dispatch)
    # A fieldless pool uses the already-supported LiteLLM default.
    pool = [
        {"voter_id": name, "model": model, "family": name}
        for name, model in routes.items()
    ] if mode == "caller" else None
    result = synthesizer.synthesize("fixture prompt", voter_pool=pool)
    if mode == "local":
        expected_tier = "tier2"
    assert result.tier_classification.tier == expected_tier
    assert events == [expected_tier != "degraded"]
    artifact = json.loads((tmp_path / result.staging_path).read_bytes())
    expected_response_count = {"online": 5, "caller": 5, "mixed": 9, "local": 4}
    assert len(artifact["voter_responses"]) == expected_response_count[mode]
    assert artifact["embedded_voter_count"] == (4 if mode in ("mixed", "local") else 3)
    assert artifact["tier"] == expected_tier


@pytest.mark.parametrize(
    ("reply", "is_empty"), [("", True), (" \t\r\n", True), ("  Substantive.  ", False)]
)
def test_synthesis_does_not_count_blank_replies(monkeypatch, tmp_path, reply, is_empty):
    dispatch = synthesizer.dispatch_parallel
    _, pool = _stage_fixture(monkeypatch, tmp_path)
    monkeypatch.setattr(synthesizer, "dispatch_parallel", dispatch)
    target = pool[0]["voter_id"]
    monkeypatch.setattr(
        transport,
        "generate",
        lambda voter, *_: reply if voter["voter_id"] == target else "Another answer.",
    )
    embedded_texts = []

    def embed(text):
        embedded_texts.append(text)
        return [1.0, 0.0]

    monkeypatch.setattr(transport, "resolve_embedder", lambda *args, **kwargs: ("fixture", embed))
    result = synthesizer.synthesize("fixture prompt", voter_pool=pool)

    artifact = json.loads((tmp_path / result.staging_path).read_bytes())
    assert artifact["voter_count"] == len(pool)
    response = next(item for item in artifact["voter_responses"] if item["voter_id"] == target)
    if is_empty:
        assert reply not in embedded_texts
        assert result.tier_classification.tier == "degraded"
        assert artifact["embedded_voter_count"] == len(pool) - 1
        assert response["error"] == "empty_response"
        assert response["response_embedding"] is None
    else:
        assert reply in embedded_texts
        assert artifact["embedded_voter_count"] == len(pool)
        assert response["response"] == reply
        assert response["error"] is None


def test_survivor_checker_failure_preserves_degraded_evidence(monkeypatch, tmp_path):
    dispatch = synthesizer.dispatch_parallel
    _, pool = _stage_fixture(monkeypatch, tmp_path)
    monkeypatch.setattr(synthesizer, "dispatch_parallel", dispatch)
    for voter in pool:
        voter["transport"] = "litellm"
    monkeypatch.setattr(transport, "generate", lambda voter, *_: voter["voter_id"] + " replied.")
    monkeypatch.setattr(transport, "resolve_embedder", lambda *a, **k: ("fixture", lambda _: [1., 0.]))
    events = []
    monkeypatch.setattr(synthesizer, "_log_synthesis_action", lambda *a, **k: events.append(k))

    def unavailable(*_):
        raise OSError("fixture: roster registry unavailable")

    monkeypatch.setattr(transport, "assert_roster_is_independent", unavailable)

    result = synthesizer.synthesize("fixture prompt", voter_pool=pool)

    assert result.tier_classification.tier == "degraded"
    assert result.tier_classification.consensus_was_measurable is False
    assert len(events) == 1
    assert events[0]["success"] is False
    assert events[0]["error"] == "survivor_independence_unestablished"
    assert result.staging_path is not None
    artifact = json.loads((tmp_path / result.staging_path).read_bytes())
    answers = [voter["voter_id"] + " replied." for voter in pool]
    assert artifact["embedded_voter_count"] == len(answers)
    assert [response["response"] for response in artifact["voter_responses"]] == answers
    assert all(answer in result.final_synthesis for answer in answers)
