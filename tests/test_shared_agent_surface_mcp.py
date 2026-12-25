"""Unit tests for MCP transport classification and per-target projection.

Covers the regression that broke the shared surface on 2026-07-17: an HTTP
(url-only) MCP server could not be projected to OpenCode, which made every
`materialize_shared_agent_surface.py` run crash and caused harness config
drift across five surfaces.

Run from repo root:  python -m pytest FLOSS/tests/test_shared_agent_surface_mcp.py -v
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

SCRIPTS_DIR = Path(__file__).resolve().parents[1] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import materialize_shared_agent_surface as mas  # noqa: E402


def env_ref(name: str) -> str:
    """Reference an environment variable the way THIS platform expands it.

    `os.path.expandvars` expands `%VAR%` only on Windows; on POSIX it expands
    `$VAR` and leaves `%VAR%` as a literal. Tests that set a variable and then
    referenced it as `%VAR%` therefore passed on Windows and failed on the Linux
    CI runner with "references undefined environment variable".

    The production manifests keep `%LOCALAPPDATA%` because that target is
    Windows-only by nature and is skipped elsewhere; these tests are about the
    expansion mechanism itself, so they have to ask in the local dialect.
    """
    return f"%{name}%" if os.name == "nt" else f"${name}"


def test_classify_transport_stdio():
    transport, spec = mas.classify_transport(
        "serena", {"command": "januscope", "args": ["--config", "x.yaml"]}
    )
    assert transport == "stdio"
    assert spec["command"] == "januscope"
    assert spec["args"] == ["--config", "x.yaml"]
    assert spec["env"] is None


def test_classify_transport_http():
    transport, spec = mas.classify_transport(
        "flossiullk-consensus",
        {"type": "http", "url": "http://127.0.0.1:7331/mcp"},
    )
    assert transport == "http"
    assert spec["url"] == "http://127.0.0.1:7331/mcp"


def test_classify_transport_rejects_neither():
    with pytest.raises(mas.SharedSurfaceError, match="either `command` or `url`"):
        mas.classify_transport("broken", {"type": "http"})


def test_classify_transport_rejects_non_string_args():
    with pytest.raises(
        mas.SharedSurfaceError, match="`args` must be a list of strings"
    ):
        mas.classify_transport("bad", {"command": "x", "args": [1, 2]})


def test_classify_transport_prefers_stdio_when_both_present():
    """Documented precedence: stdio wins, url is ignored."""
    transport, spec = mas.classify_transport(
        "both", {"command": "januscope", "url": "http://127.0.0.1:7331/mcp"}
    )
    assert transport == "stdio"
    assert "url" not in spec


def test_classify_transport_rejects_non_dict():
    with pytest.raises(mas.SharedSurfaceError, match="must be a JSON object"):
        mas.classify_transport("bad", "not-a-dict")


def test_classify_transport_ignores_whitespace_only_command():
    """A blank command must not be treated as a usable stdio target."""
    transport, spec = mas.classify_transport(
        "ws", {"command": "   ", "url": "http://127.0.0.1:7331/mcp"}
    )
    assert transport == "http"


def test_classify_transport_rejects_non_string_env():
    with pytest.raises(mas.SharedSurfaceError, match="`env` must be a string map"):
        mas.classify_transport("bad", {"command": "x", "env": {"A": 1}})


def test_classify_transport_rejects_non_string_headers():
    with pytest.raises(mas.SharedSurfaceError, match="`headers` must be a string map"):
        mas.classify_transport(
            "bad", {"url": "http://127.0.0.1:7331/mcp", "headers": {"A": 1}}
        )


def test_opencode_stdio_projection():
    result = mas.convert_mcp_server_to_opencode(
        "serena", {"command": "januscope", "args": ["--config", "serena.yaml"]}
    )
    assert result == {
        "command": ["januscope", "--config", "serena.yaml"],
        "type": "local",
    }


def test_opencode_http_projection():
    """The 2026-07-17 regression: url-only servers must project, not crash."""
    result = mas.convert_mcp_server_to_opencode(
        "flossiullk-consensus",
        {"type": "http", "url": "http://127.0.0.1:7331/mcp"},
    )
    assert result == {"type": "remote", "url": "http://127.0.0.1:7331/mcp"}


def test_opencode_stdio_env_projection():
    result = mas.convert_mcp_server_to_opencode(
        "agentmemory",
        {"command": "januscope", "args": [], "env": {"AGENTMEMORY_TOOLS": "all"}},
    )
    assert result["environment"] == {"AGENTMEMORY_TOOLS": "all"}


def test_opencode_payload_preserves_unmanaged_servers():
    existing = {"mcp": {"openwork-browser": {"type": "remote", "url": "http://x/mcp"}}}
    payload = mas.build_opencode_payload(
        existing, {"flossiullk-consensus": {"url": "http://127.0.0.1:7331/mcp"}}
    )
    assert payload["mcp"]["openwork-browser"] == {
        "type": "remote",
        "url": "http://x/mcp",
    }
    assert payload["mcp"]["flossiullk-consensus"]["type"] == "remote"


def test_opencode_payload_defaults_to_v1_flat_shape():
    """The OpenWork projection must keep its flat `mcp` map.

    `opworkers/opencode.jsonc` is written by the V1 target and read by the
    OpenWork app. Changing the default shape here would silently rewrite it on
    the next materializer run, so v1 remains the default and v2 is opted into
    per-target with `payload_shape`.
    """
    payload = mas.build_opencode_payload(
        {}, {"flossiullk-consensus": {"url": "http://127.0.0.1:7331/mcp"}}
    )
    assert "servers" not in payload["mcp"]
    assert payload["mcp"]["flossiullk-consensus"] == {
        "type": "remote",
        "url": "http://127.0.0.1:7331/mcp",
    }


def test_opencode_v2_nests_servers_under_mcp_servers():
    payload = mas.build_opencode_payload(
        {},
        {"flossiullk-consensus": {"url": "http://127.0.0.1:7331/mcp"}},
        payload_shape="v2",
    )
    assert payload["mcp"]["servers"]["flossiullk-consensus"] == {
        "type": "remote",
        "url": "http://127.0.0.1:7331/mcp",
    }
    assert "flossiullk-consensus" not in {
        key for key in payload["mcp"] if key != "servers"
    }


def test_opencode_v2_folds_flat_entries_and_preserves_unmanaged_keys():
    """A half-migrated config must not lose servers to the shape change.

    V2 ignores the deprecated flat `mcp` map for server discovery, so leaving
    flat entries beside `mcp.servers` would make them silently inert. They are
    folded in instead, with a real `servers` entry winning on a name collision
    and the shared manifest winning over both.
    """
    existing = {
        "model": "google/gemini-3.1-pro-preview",
        "permissions": [
            {
                "action": "external_directory",
                "resource": "C:/~shit/*",
                "effect": "allow",
            }
        ],
        "mcp": {
            "legacy-flat": {"type": "remote", "url": "http://legacy/mcp"},
            "collides-with-servers": {"type": "remote", "url": "http://flat/mcp"},
            "servers": {
                "kept": {"type": "local", "command": ["kept-bin"]},
                "collides-with-servers": {
                    "type": "local",
                    "command": ["servers-bin"],
                },
            },
            "timeout": {"startup": 5000},
        },
    }
    payload = mas.build_opencode_payload(
        existing,
        {"collides-with-servers": {"url": "http://127.0.0.1:7331/mcp"}},
        payload_shape="v2",
    )

    servers = payload["mcp"]["servers"]
    assert servers["legacy-flat"] == {
        "type": "remote",
        "url": "http://legacy/mcp",
    }
    assert servers["kept"] == {"type": "local", "command": ["kept-bin"]}
    # The shared manifest is canonical and replaces whatever was on disk.
    assert servers["collides-with-servers"] == {
        "type": "remote",
        "url": "http://127.0.0.1:7331/mcp",
    }
    assert payload["mcp"]["timeout"] == {"startup": 5000}
    assert payload["model"] == "google/gemini-3.1-pro-preview"
    assert payload["permissions"][0]["effect"] == "allow"


def test_opencode_rejects_unknown_payload_shape():
    with pytest.raises(mas.SharedSurfaceError, match="payload_shape"):
        mas.build_opencode_payload({}, {}, payload_shape="v3")


import tomlkit

CODEX_EXISTING = """\
model = "gpt-5.6-sol"

[mcp_servers.node_repl]
type = "stdio"
command = "node_repl.exe"

[mcp_servers.agentmemory]
type = "stdio"
command = "npx"
args = ["-y", "@agentmemory/mcp"]

[mcp_servers.agentmemory.tools.memory_save]
approval_mode = "approve"
"""


def test_codex_http_uses_url_without_transport_discriminator():
    doc = tomlkit.parse(CODEX_EXISTING)
    mas.apply_codex_mcp(
        doc,
        {"flossiullk-consensus": {"url": "http://127.0.0.1:7331/mcp"}},
        name_map={},
        overrides={},
    )
    entry = doc["mcp_servers"]["flossiullk-consensus"]
    assert "type" not in entry
    assert entry["url"] == "http://127.0.0.1:7331/mcp"
    assert "command" not in entry


def test_codex_preserves_unmanaged_servers_and_subtables():
    doc = tomlkit.parse(CODEX_EXISTING)
    mas.apply_codex_mcp(
        doc,
        {"agentmemory": {"command": "januscope", "args": ["--config", "am.yaml"]}},
        name_map={},
        overrides={},
    )
    rendered = tomlkit.dumps(doc)
    assert doc["mcp_servers"]["node_repl"]["command"] == "node_repl.exe"
    assert (
        doc["mcp_servers"]["agentmemory"]["tools"]["memory_save"]["approval_mode"]
        == "approve"
    )
    assert doc["mcp_servers"]["agentmemory"]["command"] == "januscope"
    assert doc["mcp_servers"]["agentmemory"]["args"] == ["--config", "am.yaml"]
    assert "type" not in doc["mcp_servers"]["agentmemory"]
    assert 'model = "gpt-5.6-sol"' in rendered


def test_codex_output_reparses_with_values_in_the_right_tables():
    """Regression check on the TOML key-ordering hazard the writer guards
    against with defense-in-depth ordering (scalars/overrides before
    sub-tables).

    Note: on tomlkit 0.15.0 this test does NOT actually discriminate a
    careful scalars-before-tables merge from a naive one -- `tomlkit`'s
    `Container` bubbles scalar keys ahead of sub-tables at render time
    regardless of assignment order (verified empirically). This test just
    confirms the writer's output re-parses with `command` in the server
    table and not inside `agentmemory.tools`; it is not proof the ordering
    discipline in `apply_codex_mcp` is load-bearing on this tomlkit version.
    """
    doc = tomlkit.parse(CODEX_EXISTING)
    mas.apply_codex_mcp(
        doc,
        {"agentmemory": {"command": "januscope", "args": ["--config", "am.yaml"]}},
        name_map={},
        overrides={},
    )
    reparsed = tomlkit.parse(tomlkit.dumps(doc))
    server = reparsed["mcp_servers"]["agentmemory"]
    assert server["command"] == "januscope"
    assert "command" not in server["tools"]["memory_save"]
    assert server["tools"]["memory_save"]["approval_mode"] == "approve"


def test_codex_env_preserved_when_shared_entry_has_no_env():
    doc = tomlkit.parse(
        '[mcp_servers.agentmemory]\ntype = "stdio"\ncommand = "npx"\n\n'
        '[mcp_servers.agentmemory.env]\nAGENTMEMORY_URL = "${AGENTMEMORY_URL}"\n'
    )
    mas.apply_codex_mcp(
        doc,
        {"agentmemory": {"command": "januscope", "args": []}},
        name_map={},
        overrides={},
    )
    assert (
        doc["mcp_servers"]["agentmemory"]["env"]["AGENTMEMORY_URL"]
        == "${AGENTMEMORY_URL}"
    )


def test_codex_stdio_to_http_clears_stale_env():
    """A stdio->http transport switch must not carry the old `env` forward.

    Mirrors test_hermes_stdio_to_http_clears_stale_fields. Synthetic fixture
    only -- never the real Codex config, never a real credential value.
    """
    doc = tomlkit.parse(
        "[mcp_servers.switched]\n"
        'type = "stdio"\n'
        'command = "old-cmd"\n'
        'args = ["--old"]\n\n'
        "[mcp_servers.switched.env]\n"
        'STALE_TOKEN = "leftover"\n'
    )
    mas.apply_codex_mcp(
        doc,
        {"switched": {"url": "http://127.0.0.1:9999/mcp"}},
        name_map={},
        overrides={},
    )
    reparsed = tomlkit.parse(tomlkit.dumps(doc))
    entry = reparsed["mcp_servers"]["switched"]
    assert "type" not in entry
    assert entry["url"] == "http://127.0.0.1:9999/mcp"
    assert "command" not in entry
    assert "env" not in entry


def test_codex_http_to_stdio_clears_stale_url():
    """An http->stdio transport switch must not carry the old `url` forward."""
    doc = tomlkit.parse(
        "[mcp_servers.switched]\n"
        'type = "streamable_http"\n'
        'url = "http://127.0.0.1:9999/mcp"\n'
    )
    mas.apply_codex_mcp(
        doc,
        {"switched": {"command": "new-cmd", "args": ["--new"]}},
        name_map={},
        overrides={},
    )
    reparsed = tomlkit.parse(tomlkit.dumps(doc))
    entry = reparsed["mcp_servers"]["switched"]
    assert "type" not in entry
    assert entry["command"] == "new-cmd"
    assert entry["args"] == ["--new"]
    assert "url" not in entry


CODEX_EXISTING_WITH_TIMEOUT = """\
model = "gpt-5.6-sol"

[mcp_servers.agentmemory]
type = "stdio"
command = "npx"
args = ["-y", "@agentmemory/mcp"]
startup_timeout_sec = 30

[mcp_servers.agentmemory.tools.memory_save]
approval_mode = "approve"
"""


def test_codex_override_beats_existing_field():
    """Overrides must win even over a pre-existing field of the same name.

    Reviewer-verified regression: with the overrides loop applied before the
    preserved-scalars loop, a pre-existing `startup_timeout_sec = 30` on the
    target entry silently discarded an `overrides` value of 5.
    """
    doc = tomlkit.parse(CODEX_EXISTING_WITH_TIMEOUT)
    mas.apply_codex_mcp(
        doc,
        {"agentmemory": {"command": "januscope", "args": []}},
        name_map={},
        overrides={"agentmemory": {"startup_timeout_sec": 5}},
    )
    reparsed = tomlkit.parse(tomlkit.dumps(doc))
    assert reparsed["mcp_servers"]["agentmemory"]["startup_timeout_sec"] == 5


def test_codex_name_map_renames_server():
    doc = tomlkit.parse(CODEX_EXISTING)
    mas.apply_codex_mcp(
        doc,
        {"agentmemory": {"command": "januscope", "args": ["--config", "am.yaml"]}},
        name_map={"agentmemory": "Agent Memory"},
        overrides={},
    )
    reparsed = tomlkit.parse(tomlkit.dumps(doc))
    mapped = reparsed["mcp_servers"]["Agent Memory"]
    assert "type" not in mapped
    assert mapped["command"] == "januscope"
    assert mapped["args"] == ["--config", "am.yaml"]


def test_codex_name_map_collision_raises():
    doc = tomlkit.parse(CODEX_EXISTING)
    with pytest.raises(mas.SharedSurfaceError, match="name_map collision"):
        mas.apply_codex_mcp(
            doc,
            {
                "agentmemory": {"command": "januscope", "args": []},
                "agentmemory-alt": {"command": "other", "args": []},
            },
            name_map={
                "agentmemory": "shared_target",
                "agentmemory-alt": "shared_target",
            },
            overrides={},
        )


def test_codex_rejects_non_table_existing_entry():
    doc = tomlkit.parse('agentmemory = "foo"\n')
    doc["mcp_servers"] = tomlkit.table(is_super_table=True)
    doc["mcp_servers"]["agentmemory"] = "foo"
    with pytest.raises(mas.SharedSurfaceError, match="not a table"):
        mas.apply_codex_mcp(
            doc,
            {"agentmemory": {"command": "januscope", "args": []}},
            name_map={},
            overrides={},
        )


import io
import json
import os

from ruamel.yaml import YAML

HERMES_EXISTING = """\
model:
  default: pioneer/auto_v1.1
mcp_servers:
  Agent Memory:
    command: npx
    args:
      - -y
      - '@agentmemory/mcp'
    env:
      AGENTMEMORY_TOOLS: all
  docker:
    command: docker
    args: [mcp, gateway, run]
    enabled: false

# ── Fallback Model ──────────────────────────────
# fallback_model:
#   provider: openrouter
"""


def _roundtrip(text: str):
    yaml = YAML()
    yaml.preserve_quotes = True
    return yaml, yaml.load(io.StringIO(text))


def test_hermes_http_transport():
    yaml, data = _roundtrip(HERMES_EXISTING)
    mas.apply_hermes_mcp(
        data,
        {"flossiullk-consensus": {"url": "http://127.0.0.1:7331/mcp"}},
        name_map={},
        overrides={},
    )
    entry = data["mcp_servers"]["flossiullk-consensus"]
    assert entry["type"] == "http"
    assert entry["url"] == "http://127.0.0.1:7331/mcp"


def test_hermes_name_map_updates_existing_server():
    """`.mcp.json` calls it `agentmemory`; Hermes keys it `Agent Memory`."""
    yaml, data = _roundtrip(HERMES_EXISTING)
    mas.apply_hermes_mcp(
        data,
        {"agentmemory": {"command": "januscope", "args": ["--config", "am.yaml"]}},
        name_map={"agentmemory": "Agent Memory"},
        overrides={},
    )
    assert "agentmemory" not in data["mcp_servers"]
    assert data["mcp_servers"]["Agent Memory"]["command"] == "januscope"
    assert data["mcp_servers"]["Agent Memory"]["env"]["AGENTMEMORY_TOOLS"] == "all"


def test_hermes_preserves_comments_and_unmanaged_servers():
    yaml, data = _roundtrip(HERMES_EXISTING)
    mas.apply_hermes_mcp(
        data,
        {"flossiullk-consensus": {"url": "http://127.0.0.1:7331/mcp"}},
        name_map={},
        overrides={},
    )
    buf = io.StringIO()
    yaml.dump(data, buf)
    rendered = buf.getvalue()
    assert "Fallback Model" in rendered
    assert "fallback_model" in rendered
    assert data["mcp_servers"]["docker"]["enabled"] is False


def test_hermes_overrides_applied():
    yaml, data = _roundtrip(HERMES_EXISTING)
    mas.apply_hermes_mcp(
        data,
        {"flossiullk-consensus": {"url": "http://127.0.0.1:7331/mcp"}},
        name_map={},
        overrides={"flossiullk-consensus": {"enabled": True, "timeout": 120}},
    )
    assert data["mcp_servers"]["flossiullk-consensus"]["timeout"] == 120


def test_hermes_override_beats_existing_field():
    """Overrides are highest precedence, matching apply_codex_mcp."""
    yaml, data = _roundtrip(HERMES_EXISTING)
    mas.apply_hermes_mcp(
        data,
        {"docker-shared": {"command": "docker", "args": []}},
        name_map={"docker-shared": "docker"},
        overrides={"docker-shared": {"enabled": True}},
    )
    assert data["mcp_servers"]["docker"]["enabled"] is True


def test_hermes_gateway_alive_returns_none_without_pid_file(tmp_path):
    assert mas.hermes_gateway_alive(tmp_path) is None


def test_hermes_gateway_alive_detects_dead_pid(tmp_path):
    (tmp_path / "gateway.pid").write_text(
        json.dumps({"pid": 999999, "kind": "hermes-gateway"}), encoding="utf-8"
    )
    assert mas.hermes_gateway_alive(tmp_path) is None


def test_hermes_gateway_alive_detects_own_process(tmp_path):
    import os

    (tmp_path / "gateway.pid").write_text(
        json.dumps({"pid": os.getpid(), "kind": "hermes-gateway"}), encoding="utf-8"
    )
    assert mas.hermes_gateway_alive(tmp_path) == os.getpid()


def test_a_corrupt_hermes_pid_file_refuses_the_write(tmp_path):
    """This asserted the opposite, deliberately -- "tolerates" a corrupt file by
    returning None. That reading is what makes it dangerous: every caller reads
    None as "no live gateway" and rewrites config.yaml, which a gateway that IS
    running then overwrites from memory on shutdown. A half-written pid file is
    likeliest during the gateway's own startup, so the old behaviour failed
    open exactly when a gateway was most likely to be alive.

    `_pid_alive` in this same module already fails closed for this reason,
    returning True when liveness cannot be determined. The reader was the half
    that did not, so the guard had a hole on its input side.
    """
    (tmp_path / "gateway.pid").write_text("not json{", encoding="utf-8")

    with pytest.raises(mas.SharedSurfaceError, match="not readable JSON"):
        mas.hermes_gateway_alive(tmp_path)


def test_a_pid_file_with_no_integer_pid_refuses_the_write(tmp_path):
    """Same hole, different shape: valid JSON carrying no usable pid."""
    (tmp_path / "gateway.pid").write_text('{"pid": "not-an-int"}', encoding="utf-8")

    with pytest.raises(mas.SharedSurfaceError, match="no integer"):
        mas.hermes_gateway_alive(tmp_path)


def test_an_absent_hermes_pid_file_is_still_no_gateway(tmp_path):
    """Absent is genuinely absent, and must stay cheap -- failing closed on a
    missing file would block every materialization on a machine that has never
    run Hermes."""
    assert mas.hermes_gateway_alive(tmp_path) is None


def test_hermes_name_map_collision_raises():
    yaml, data = _roundtrip(HERMES_EXISTING)
    with pytest.raises(mas.SharedSurfaceError, match="name_map collision"):
        mas.apply_hermes_mcp(
            data,
            {
                "agentmemory": {"command": "januscope", "args": []},
                "agentmemory-alt": {"command": "other", "args": []},
            },
            name_map={
                "agentmemory": "shared_target",
                "agentmemory-alt": "shared_target",
            },
            overrides={},
        )


def test_hermes_rejects_non_mapping_existing_entry():
    yaml, data = _roundtrip(HERMES_EXISTING)
    data["mcp_servers"]["serena"] = "foo"
    with pytest.raises(mas.SharedSurfaceError, match="not a mapping"):
        mas.apply_hermes_mcp(
            data,
            {"serena": {"command": "januscope", "args": []}},
            name_map={},
            overrides={},
        )


def test_hermes_rejects_null_existing_entry():
    """A present-but-null YAML value (`serena:` with nothing after it)

    parses to None. `.get()` can't distinguish that from "key absent", so
    an earlier revision let it slip past the malformed-entry guard and
    crash later with `TypeError: argument of type 'NoneType' is not
    iterable`. Membership must be checked explicitly instead.
    """
    text = "mcp_servers:\n  serena:\n"
    yaml, data = _roundtrip(text)
    assert data["mcp_servers"]["serena"] is None
    with pytest.raises(mas.SharedSurfaceError, match="not a mapping"):
        mas.apply_hermes_mcp(
            data,
            {"serena": {"command": "januscope", "args": []}},
            name_map={},
            overrides={},
        )


def test_hermes_noop_merge_preserves_key_order():
    """Regression test for Fix 1: a merge that changes nothing must leave

    key order byte-identical. `CommentedMap.__setitem__` preserves an
    existing key's position; only `del` followed by re-add moves a key to
    the end. An earlier revision deleted every managed field
    unconditionally before reassigning, which reordered every touched
    entry on every run -- including this no-op case -- and would break
    Task 9's fidelity gate (regenerating must produce no spurious diff
    against a verified-good config).
    """
    text = """\
mcp_servers:
  Agent Memory:
    command: januscope
    args:
      - --config
      - am.yaml
    env:
      AGENTMEMORY_TOOLS: all
  flossiullk-consensus:
    type: http
    url: http://127.0.0.1:7331/mcp
    enabled: true
    timeout: 120
"""
    yaml, data = _roundtrip(text)
    before_stdio_keys = list(data["mcp_servers"]["Agent Memory"].keys())
    before_http_keys = list(data["mcp_servers"]["flossiullk-consensus"].keys())

    mas.apply_hermes_mcp(
        data,
        {
            "agentmemory": {
                "command": "januscope",
                "args": ["--config", "am.yaml"],
                "env": {"AGENTMEMORY_TOOLS": "all"},
            },
            "flossiullk-consensus": {"url": "http://127.0.0.1:7331/mcp"},
        },
        name_map={"agentmemory": "Agent Memory"},
        overrides={},
    )

    assert list(data["mcp_servers"]["Agent Memory"].keys()) == before_stdio_keys
    assert list(data["mcp_servers"]["flossiullk-consensus"].keys()) == before_http_keys


def test_hermes_stdio_to_http_clears_stale_fields():
    text = """\
mcp_servers:
  switched:
    command: old-cmd
    args: [--old]
    env:
      OLD: value
"""
    yaml, data = _roundtrip(text)
    mas.apply_hermes_mcp(
        data,
        {"switched": {"url": "http://127.0.0.1:9999/mcp"}},
        name_map={},
        overrides={},
    )
    entry = data["mcp_servers"]["switched"]
    assert entry["type"] == "http"
    assert entry["url"] == "http://127.0.0.1:9999/mcp"
    assert "command" not in entry
    assert "args" not in entry
    assert "env" not in entry


def test_hermes_http_to_stdio_clears_stale_fields():
    text = """\
mcp_servers:
  switched:
    type: http
    url: http://127.0.0.1:9999/mcp
"""
    yaml, data = _roundtrip(text)
    mas.apply_hermes_mcp(
        data,
        {"switched": {"command": "new-cmd", "args": ["--new"]}},
        name_map={},
        overrides={},
    )
    entry = data["mcp_servers"]["switched"]
    assert entry["command"] == "new-cmd"
    assert entry["args"] == ["--new"]
    assert "type" not in entry
    assert "url" not in entry


# ---------------------------------------------------------------------------
# materialize()-level dispatch tests (Task 7)
#
# Before this, materialize()'s per-target blocks had zero test coverage --
# the only end-to-end test (test_umbrella_materializer_refreshes_memory_
# before_context in scripts/tests/test_shared_agent_surface.py) passes
# `"targets": {}` and never enters the Codex/Hermes dispatch. These tests
# exercise the real materialize() with a synthetic manifest and tmp_path
# fixtures -- never the real workspace configs -- so a real write can never
# land on this machine's actual Codex/Hermes config.
# ---------------------------------------------------------------------------


def _stub_downstream_materializers(monkeypatch, workspace: Path) -> None:
    """Point the five downstream per-surface manifests at nonexistent files.

    materialize() unconditionally probes DEFAULT_AI_ROSTER_MANIFEST_PATH,
    DEFAULT_MEMORY_MANIFEST_PATH, DEFAULT_CONTEXT_MANIFEST_PATH,
    DEFAULT_HOOK_MANIFEST_PATH, and DEFAULT_SKILL_MANIFEST_PATH -- which
    default to the real `FLOSS/shared-*-surface.json` files -- and
    materializes each one if it `.exists()`. Left unpatched, calling
    materialize() from this test file would touch the real repo's
    `.agent-surface/` tree. Redirecting them into `tmp_path` (which does not
    contain those filenames) makes each `.exists()` check False, so those
    blocks are skipped entirely and this test is isolated to the Codex/
    Hermes dispatch under test.
    """
    for attr in (
        "DEFAULT_AI_ROSTER_MANIFEST_PATH",
        "DEFAULT_MEMORY_MANIFEST_PATH",
        "DEFAULT_CONTEXT_MANIFEST_PATH",
        "DEFAULT_HOOK_MANIFEST_PATH",
        "DEFAULT_SKILL_MANIFEST_PATH",
    ):
        monkeypatch.setattr(mas, attr, workspace / f"missing-{attr}.json")


def _write_synthetic_manifest(workspace: Path, targets: dict) -> Path:
    """Write a minimal valid shared-agent-surface manifest plus its
    `.mcp.json` source into `workspace`, with only the given `targets`.
    """
    manifest_path = workspace / "shared-agent-surface.json"
    manifest_path.write_text(
        json.dumps(
            {
                "manifest_version": "0.2.0",
                "workspace_id": "test",
                "workspace_name": "Test",
                "mcp_source": ".mcp.json",
                "targets": targets,
            }
        ),
        encoding="utf-8",
    )
    (workspace / ".mcp.json").write_text(
        json.dumps(
            {"mcpServers": {"agentmemory": {"command": "januscope", "args": []}}}
        ),
        encoding="utf-8",
    )
    return manifest_path


def test_resolve_manifest_rejects_unknown_target_key(tmp_path):
    """A typo'd or not-yet-wired target key under `targets` must raise
    loudly. Before this check, materialize() dispatched by a fixed set of
    literal keys with no validation that every manifest key was one of
    them -- an unrecognized key (e.g. a typo, or a new 7th harness) was a
    silent no-op: empty results, drift=False, exit 0, nothing written.
    """
    manifest_path = _write_synthetic_manifest(
        tmp_path,
        {
            "hermes_wrkspace_typo": {"config_path": "hermes.yaml"},
            "windsurf": {"config_path": "windsurf.toml"},
        },
    )
    with pytest.raises(mas.SharedSurfaceError, match="unrecognized key"):
        mas.resolve_manifest(tmp_path, manifest_path)


def test_resolve_manifest_accepts_all_known_target_keys(tmp_path):
    """Every currently-dispatched target key must NOT raise -- this is the
    inverse of test_resolve_manifest_rejects_unknown_target_key and guards
    against KNOWN_TARGET_KEYS drifting out of sync with the real manifest.
    """
    manifest_path = _write_synthetic_manifest(
        tmp_path,
        {key: {} for key in mas.KNOWN_TARGET_KEYS},
    )
    mas.resolve_manifest(tmp_path, manifest_path)


def test_materialize_writes_repo_scope_codex_target(tmp_path, monkeypatch):
    _stub_downstream_materializers(monkeypatch, tmp_path)
    manifest_path = _write_synthetic_manifest(
        tmp_path,
        {
            "codex": {
                "scope": "repo",
                "config_path": "codex/config.toml",
                "name_map": {},
                "overrides": {},
            }
        },
    )

    results, drift = mas.materialize(
        tmp_path, manifest_path, check=False, dry_run=False
    )

    codex_path = tmp_path / "codex" / "config.toml"
    assert codex_path.exists()
    assert 'command = "januscope"' in codex_path.read_text(encoding="utf-8")
    assert drift is True
    assert any(msg.startswith("WROTE") and "codex" in msg for msg in results)


def test_a_repo_scoped_target_may_not_resolve_outside_the_workspace(
    tmp_path, monkeypatch
):
    """Spec LSI-A1 (PR41 review, P2): `scope: "repo"` plus an external `config_path` was
    authorised by target_in_scope() and written by a run that never passed
    --include-user-scope. The hook and skill materializers already refuse this.
    """
    _stub_downstream_materializers(monkeypatch, tmp_path)
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    outside = tmp_path / "elsewhere" / "config.toml"
    manifest_path = _write_synthetic_manifest(
        workspace,
        {
            "codex": {
                "scope": "repo",
                "config_path": str(outside),
                "name_map": {},
                "overrides": {},
            }
        },
    )

    with pytest.raises(mas.SharedSurfaceError) as raised:
        mas.materialize(workspace, manifest_path, check=False, dry_run=False)

    assert not outside.exists()
    assert "outside" in str(raised.value)
    assert "codex" in str(raised.value)


def test_a_repo_scoped_antigravity_target_may_not_resolve_outside_the_workspace(
    tmp_path, monkeypatch
):
    """Spec LSI-A1 applies to every target that names a path, not only codex."""
    _stub_downstream_materializers(monkeypatch, tmp_path)
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    outside = tmp_path / "elsewhere" / "mcp_config.json"
    manifest_path = _write_synthetic_manifest(
        workspace,
        {"antigravity": {"scope": "repo", "config_path": str(outside)}},
    )

    with pytest.raises(mas.SharedSurfaceError) as raised:
        mas.materialize(workspace, manifest_path, check=False, dry_run=False)

    assert not outside.exists()
    assert "antigravity" in str(raised.value)


def test_a_repo_scoped_hermes_target_may_not_resolve_outside_the_workspace(
    tmp_path, monkeypatch
):
    """Spec LSI-A1: the Hermes block resolves its own path, so it needs its own
    check. A user-scope Hermes target is unaffected (it is gated by the flag)."""
    _stub_downstream_materializers(monkeypatch, tmp_path)
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    outside = tmp_path / "elsewhere" / "config.yaml"
    outside.parent.mkdir()
    outside.write_text("model: x\n", encoding="utf-8")
    before = outside.read_text(encoding="utf-8")
    manifest_path = _write_synthetic_manifest(
        workspace,
        {"hermes_workspace": {"scope": "repo", "config_path": str(outside)}},
    )

    with pytest.raises(mas.SharedSurfaceError) as raised:
        mas.materialize(workspace, manifest_path, check=False, dry_run=False)

    assert outside.read_text(encoding="utf-8") == before
    assert "hermes_workspace" in str(raised.value)


@pytest.mark.parametrize("form", ["relative", "tilde", "env"])
def test_every_written_form_of_an_outside_path_is_refused(tmp_path, monkeypatch, form):
    """Spec LSI-A1: the declaration is checked against the resolved path, however
    the path is written."""
    _stub_downstream_materializers(monkeypatch, tmp_path)
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    outside_dir = tmp_path / "elsewhere"
    outside_dir.mkdir()
    if form == "relative":
        raw = "../elsewhere/config.toml"
    elif form == "tilde":
        monkeypatch.setenv("HOME", str(outside_dir))
        monkeypatch.setenv("USERPROFILE", str(outside_dir))
        raw = "~/config.toml"
    else:
        monkeypatch.setenv("LSI_OUTSIDE_DIR", str(outside_dir))
        raw = "${LSI_OUTSIDE_DIR}/config.toml"
    manifest_path = _write_synthetic_manifest(
        workspace,
        {
            "codex": {
                "scope": "repo",
                "config_path": raw,
                "name_map": {},
                "overrides": {},
            }
        },
    )

    with pytest.raises(mas.SharedSurfaceError):
        mas.materialize(workspace, manifest_path, check=False, dry_run=False)

    assert not (outside_dir / "config.toml").exists()


@pytest.mark.parametrize(
    "where", ["mirror", "context_pack", "gemini", "opencode", "vibe"]
)
def test_unscoped_manifest_paths_may_not_leave_the_workspace(
    tmp_path, monkeypatch, where
):
    """Spec LSI-A1 b: a manifest path with no scope field is repo scope. These
    were `workspace_root / raw`, and an absolute raw replaced the base."""
    _stub_downstream_materializers(monkeypatch, tmp_path)
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    outside = tmp_path / "elsewhere" / "out.json"
    # It exists, so a materializer that does not refuse has something to rewrite:
    # opencode stops on a missing file before it writes, which would pass this
    # test for the wrong reason.
    outside.parent.mkdir()
    outside.write_text("{}", encoding="utf-8")
    targets: dict = {}
    extra: dict = {}
    if where == "mirror":
        extra = {"mcp_mirrors": [str(outside)]}
    elif where == "context_pack":
        extra = {"context_pack_path": str(outside)}
    elif where == "gemini":
        targets = {"gemini": {"settings_path": str(outside)}}
    elif where == "opencode":
        targets = {"opencode": {"settings_path": str(outside)}}
    else:
        targets = {"vibe": {"config_path": str(outside)}}
    manifest_path = _write_synthetic_manifest(workspace, targets)
    if extra:
        data = json.loads(manifest_path.read_text(encoding="utf-8"))
        data.update(extra)
        manifest_path.write_text(json.dumps(data), encoding="utf-8")

    with pytest.raises(mas.SharedSurfaceError) as raised:
        mas.materialize(workspace, manifest_path, check=False, dry_run=False)

    assert "outside" in str(raised.value)
    assert outside.read_text(encoding="utf-8") == "{}"


def test_a_refused_target_leaves_every_other_target_unwritten(tmp_path, monkeypatch):
    """Spec LSI-A1 a: the mirrors, the context pack and the other targets were
    written before the codex and hermes checks ran, so a refusal left the
    surface half written."""
    _stub_downstream_materializers(monkeypatch, tmp_path)
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    outside = tmp_path / "elsewhere" / "config.toml"
    manifest_path = _write_synthetic_manifest(
        workspace,
        {
            "codex": {
                "scope": "repo",
                "config_path": str(outside),
                "name_map": {},
                "overrides": {},
            }
        },
    )
    data = json.loads(manifest_path.read_text(encoding="utf-8"))
    data["mcp_mirrors"] = ["mirror.json"]
    manifest_path.write_text(json.dumps(data), encoding="utf-8")

    with pytest.raises(mas.SharedSurfaceError):
        mas.materialize(workspace, manifest_path, check=False, dry_run=False)

    assert not (workspace / "mirror.json").exists()
    assert not outside.exists()


def test_a_repo_scoped_target_inside_the_workspace_is_still_written(
    tmp_path, monkeypatch
):
    _stub_downstream_materializers(monkeypatch, tmp_path)
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    manifest_path = _write_synthetic_manifest(
        workspace,
        {
            "codex": {
                "scope": "repo",
                "config_path": ".codex/config.toml",
                "name_map": {},
                "overrides": {},
            }
        },
    )

    results, _drift = mas.materialize(
        workspace, manifest_path, check=False, dry_run=False
    )

    assert (workspace / ".codex" / "config.toml").exists()
    assert any(msg.startswith("WROTE") for msg in results)


def test_materialize_skips_user_scope_codex_target_without_flag(tmp_path, monkeypatch):
    _stub_downstream_materializers(monkeypatch, tmp_path)
    manifest_path = _write_synthetic_manifest(
        tmp_path,
        {
            "codex_user": {
                "scope": "user",
                "config_path": "codex_user/config.toml",
                "name_map": {},
                "overrides": {},
            }
        },
    )
    codex_user_path = tmp_path / "codex_user" / "config.toml"

    results, drift = mas.materialize(
        tmp_path, manifest_path, check=False, dry_run=False
    )

    assert not codex_user_path.exists()
    assert any("SKIP  codex_user (user scope" in msg for msg in results)
    assert drift is False


def test_materialize_writes_user_scope_codex_target_with_flag(tmp_path, monkeypatch):
    _stub_downstream_materializers(monkeypatch, tmp_path)
    manifest_path = _write_synthetic_manifest(
        tmp_path,
        {
            "codex_user": {
                "scope": "user",
                "config_path": "codex_user/config.toml",
                "name_map": {},
                "overrides": {},
            }
        },
    )
    codex_user_path = tmp_path / "codex_user" / "config.toml"

    results, drift = mas.materialize(
        tmp_path,
        manifest_path,
        check=False,
        dry_run=False,
        include_user_scope=True,
    )

    assert codex_user_path.exists()
    assert drift is True
    assert any(msg.startswith("WROTE") for msg in results)


def test_materialize_skips_hermes_target_with_no_existing_config(tmp_path, monkeypatch):
    """Constraint 1: Hermes targets must never fabricate a config where none
    exists -- `check_or_write_text` would happily create one via
    `write_text`'s `mkdir(parents=True, exist_ok=True)`, which is correct
    for Codex but wrong for Hermes (there is no "update only if present"
    write primitive, so the dispatch itself must check `.exists()` first).
    """
    _stub_downstream_materializers(monkeypatch, tmp_path)
    manifest_path = _write_synthetic_manifest(
        tmp_path,
        {
            "hermes_workspace": {
                "scope": "repo",
                "config_path": "hermes/config.yaml",
                "name_map": {},
                "overrides": {},
            }
        },
    )
    hermes_path = tmp_path / "hermes" / "config.yaml"

    results, drift = mas.materialize(
        tmp_path, manifest_path, check=False, dry_run=False
    )

    assert not hermes_path.exists()
    assert any(
        "SKIP  hermes_workspace" in msg and "no config at" in msg for msg in results
    )
    assert drift is False


def test_materialize_refuses_hermes_write_when_gateway_is_live(tmp_path, monkeypatch):
    import os

    _stub_downstream_materializers(monkeypatch, tmp_path)
    hermes_dir = tmp_path / "hermes"
    hermes_dir.mkdir()
    hermes_config_path = hermes_dir / "config.yaml"
    original_content = "mcp_servers:\n  existing:\n    command: foo\n"
    hermes_config_path.write_text(original_content, encoding="utf-8")
    (hermes_dir / "gateway.pid").write_text(
        json.dumps({"pid": os.getpid(), "kind": "hermes-gateway"}), encoding="utf-8"
    )
    manifest_path = _write_synthetic_manifest(
        tmp_path,
        {
            "hermes_workspace": {
                "scope": "repo",
                "config_path": "hermes/config.yaml",
                "name_map": {},
                "overrides": {},
            }
        },
    )

    results, drift = mas.materialize(
        tmp_path, manifest_path, check=False, dry_run=False
    )

    assert drift is True
    assert any(
        msg.startswith("REFUSED hermes_workspace:") and str(os.getpid()) in msg
        for msg in results
    )
    # The refused write must not have touched the file at all.
    assert hermes_config_path.read_text(encoding="utf-8") == original_content


def test_materialize_refuses_hermes_write_under_check_too(tmp_path, monkeypatch):
    """Design decision: REFUSED fires during `--check` as well as a real
    write. `--check` never writes either way, but the point of `--check` is
    to let an operator discover problems -- including "a live gateway will
    clobber this on shutdown" -- before attempting a real write, not only
    after one has already failed.
    """
    import os

    _stub_downstream_materializers(monkeypatch, tmp_path)
    hermes_dir = tmp_path / "hermes"
    hermes_dir.mkdir()
    (hermes_dir / "config.yaml").write_text(
        "mcp_servers:\n  existing:\n    command: foo\n", encoding="utf-8"
    )
    (hermes_dir / "gateway.pid").write_text(
        json.dumps({"pid": os.getpid(), "kind": "hermes-gateway"}), encoding="utf-8"
    )
    manifest_path = _write_synthetic_manifest(
        tmp_path,
        {
            "hermes_workspace": {
                "scope": "repo",
                "config_path": "hermes/config.yaml",
                "name_map": {},
                "overrides": {},
            }
        },
    )

    results, drift = mas.materialize(tmp_path, manifest_path, check=True, dry_run=False)

    assert drift is True
    assert any(msg.startswith("REFUSED hermes_workspace:") for msg in results)


def test_target_in_scope_repo_always_true():
    assert mas.target_in_scope({"scope": "repo"}, False) is True
    assert mas.target_in_scope({"scope": "repo"}, True) is True


def test_target_in_scope_user_requires_flag():
    assert mas.target_in_scope({"scope": "user"}, False) is False
    assert mas.target_in_scope({"scope": "user"}, True) is True


def test_target_in_scope_requires_explicit_scope_field():
    """Fix 4 (review of 79dd0d6): absence of `scope` must raise, not

    default to "repo" (i.e. write unconditionally). This function exists to
    gate writes outside the repo; defaulting absence to the affirmative
    would let a future manifest entry that forgets `scope` on a user-scope
    target skip the gate entirely.
    """
    with pytest.raises(mas.SharedSurfaceError, match="scope"):
        mas.target_in_scope({}, False)


def test_target_in_scope_rejects_invalid_scope_value():
    with pytest.raises(mas.SharedSurfaceError, match="scope"):
        mas.target_in_scope({"scope": "workspace"}, False)


def test_resolve_manifest_path_expands_env_vars(tmp_path, monkeypatch):
    """Extension for Task 7: resolve_manifest_path must also expand
    `%VAR%`/`$VAR` environment references, not just `~`, since
    `hermes_user`'s manifest path is `%LOCALAPPDATA%/hermes/config.yaml`.
    """
    monkeypatch.setenv("MAS_TEST_VAR", str(tmp_path / "expanded"))
    resolved = mas.resolve_manifest_path(
        tmp_path, env_ref("MAS_TEST_VAR") + "/hermes/config.yaml"
    )
    assert resolved == (tmp_path / "expanded" / "hermes" / "config.yaml").resolve()


# ---------------------------------------------------------------------------
# Review fixes on top of 79dd0d6 (risk/robustness issues found in quality
# review; spec compliance passed cleanly).
# ---------------------------------------------------------------------------


def test_resolve_manifest_path_raises_on_undefined_env_var(tmp_path, monkeypatch):
    """Fix 3: an undefined `%VAR%`/`$VAR` must raise loudly, not silently

    resolve to a bogus literal path nested inside the workspace tree.
    `os.path.expandvars` leaves an undefined reference untouched instead of
    raising, which -- left unchecked -- makes a stripped-environment run
    (scheduled task, minimal CI shell, ...) silently treat a real config as
    "not found" instead of failing.
    """
    monkeypatch.delenv("MAS_DEFINITELY_UNDEFINED_VAR", raising=False)
    with pytest.raises(mas.SharedSurfaceError, match="MAS_DEFINITELY_UNDEFINED_VAR"):
        mas.resolve_manifest_path(
            tmp_path, "%MAS_DEFINITELY_UNDEFINED_VAR%/hermes/config.yaml"
        )


def test_materialize_exits_nonzero_on_refused_hermes_write_on_real_run(
    tmp_path, monkeypatch
):
    """Fix 1 (CRITICAL): a REFUSED write must not report process success.

    Calls the real `main()` entry point (via a monkeypatched `sys.argv`)
    against a synthetic tmp_path manifest -- never the real workspace
    config -- on a plain (non-`--check`) run, since the bug was specifically
    that `main()`'s exit code only considered drift under `--check`. Before
    this fix, `args.check and drift_found` was `False` on a non-`--check`
    run, so a REFUSED Hermes write (which sets `drift_found = True` but
    never writes) still exited 0 -- indistinguishable from success to a
    caller like `refresh_agent_surfaces.py` that keys off exit code alone.
    """
    import os
    import sys

    _stub_downstream_materializers(monkeypatch, tmp_path)
    hermes_dir = tmp_path / "hermes"
    hermes_dir.mkdir()
    hermes_config_path = hermes_dir / "config.yaml"
    original_content = "mcp_servers:\n  existing:\n    command: foo\n"
    hermes_config_path.write_text(original_content, encoding="utf-8")
    (hermes_dir / "gateway.pid").write_text(
        json.dumps({"pid": os.getpid(), "kind": "hermes-gateway"}), encoding="utf-8"
    )
    manifest_path = _write_synthetic_manifest(
        tmp_path,
        {
            "hermes_workspace": {
                "scope": "repo",
                "config_path": "hermes/config.yaml",
                "name_map": {},
                "overrides": {},
            }
        },
    )

    monkeypatch.setattr(
        sys,
        "argv",
        [
            "materialize_shared_agent_surface.py",
            "--workspace-root",
            str(tmp_path),
            "--manifest",
            str(manifest_path),
        ],
    )

    exit_code = mas.main()

    assert exit_code == 1
    # The refused write must not have touched the file.
    assert hermes_config_path.read_text(encoding="utf-8") == original_content


def test_materialize_wraps_malformed_codex_toml_in_shared_surface_error(
    tmp_path, monkeypatch
):
    """Fix 2, revised 2026-11-20: a malformed or unparseable Codex config must

    not raise at all. Raising (even a clear SharedSurfaceError) still discarded
    every result gathered before it and skipped the downstream
    sub-materializers, so `--check` listed nothing for the step. It now refuses
    that one target with a REFUSED line naming the path (non-zero exit in
    main()) and keeps going. Live trigger: tomlkit 0.15.0 rejects a valid
    ~/.codex/config.toml that the stdlib tomllib parses.
    """
    _stub_downstream_materializers(monkeypatch, tmp_path)
    codex_dir = tmp_path / "codex"
    codex_dir.mkdir()
    (codex_dir / "config.toml").write_text("not [valid toml", encoding="utf-8")
    manifest_path = _write_synthetic_manifest(
        tmp_path,
        {
            "codex": {
                "scope": "repo",
                "config_path": "codex/config.toml",
                "name_map": {},
                "overrides": {},
            }
        },
    )

    results, _drift = mas.materialize(
        tmp_path, manifest_path, check=False, dry_run=False
    )
    refused = [line for line in results if line.startswith("REFUSED codex ")]
    assert refused and "config.toml" in refused[0], results


@pytest.mark.parametrize(
    ("check", "dry_run"), [(True, False), (False, True), (False, False)]
)
def test_materialize_refuses_malformed_hermes_yaml_and_continues(
    tmp_path, monkeypatch, check, dry_run
):
    _stub_downstream_materializers(monkeypatch, tmp_path)
    hermes_dir = tmp_path / "hermes"
    hermes_dir.mkdir()
    config = hermes_dir / "config.yaml"
    snippet = "private-config-snippet"
    original = f"mcp_servers:\n  bad: [{snippet}\n".encode()
    config.write_bytes(original)
    manifest_path = _write_synthetic_manifest(
        tmp_path,
        {
            "hermes_workspace": {
                "scope": "repo",
                "config_path": "hermes/config.yaml",
                "name_map": {},
                "overrides": {},
                "guarded_keys": {"hooks_auto_accept": False},
            }
        },
    )
    monkeypatch.setattr(mas, "DEFAULT_AI_ROSTER_MANIFEST_PATH", manifest_path)
    monkeypatch.setattr(
        mas, "materialize_ai_roster_surface", lambda **_: (["ROSTER reached"], False)
    )

    results, drift = mas.materialize(tmp_path, manifest_path, check=check, dry_run=dry_run)

    assert drift is True
    assert any(line.startswith("REFUSED hermes_workspace ") and str(config) in line for line in results)
    assert "ROSTER reached" in results
    assert all(snippet not in line for line in results)
    assert config.read_bytes() == original


def test_materialize_reports_clear_error_for_codex_config_path_that_is_a_directory(
    tmp_path, monkeypatch
):
    """Fix 5: `.exists()` is True for a directory too, so a `config_path`

    that names a directory must not fall through to a raw
    IsADirectoryError/PermissionError from `read_text()`.
    """
    _stub_downstream_materializers(monkeypatch, tmp_path)
    codex_dir = tmp_path / "codex"
    codex_dir.mkdir()
    (codex_dir / "config.toml").mkdir()  # config_path resolves to a directory
    manifest_path = _write_synthetic_manifest(
        tmp_path,
        {
            "codex": {
                "scope": "repo",
                "config_path": "codex/config.toml",
                "name_map": {},
                "overrides": {},
            }
        },
    )

    results, _drift = mas.materialize(
        tmp_path, manifest_path, check=False, dry_run=False
    )
    refused = [line for line in results if line.startswith("REFUSED codex ")]
    assert refused and "config.toml" in refused[0], results


def test_materialize_reports_clear_error_for_hermes_config_path_that_is_a_directory(
    tmp_path, monkeypatch
):
    """Fix 5, Hermes side: same guard as the Codex test above."""
    _stub_downstream_materializers(monkeypatch, tmp_path)
    hermes_dir = tmp_path / "hermes"
    hermes_dir.mkdir()
    (hermes_dir / "config.yaml").mkdir()  # config_path resolves to a directory
    manifest_path = _write_synthetic_manifest(
        tmp_path,
        {
            "hermes_workspace": {
                "scope": "repo",
                "config_path": "hermes/config.yaml",
                "name_map": {},
                "overrides": {},
            }
        },
    )

    results, drift = mas.materialize(tmp_path, manifest_path, check=True, dry_run=False)

    assert drift is True
    assert any(line.startswith("REFUSED hermes_workspace ") and "config.yaml" in line for line in results)
    assert (hermes_dir / "config.yaml").is_dir()


def test_opencode_remote_projection_keeps_its_headers():
    """classify_transport() validates and returns the header map, and the
    OpenCode branch emitted only type and url -- so an MCP whose auth lives in
    an Authorization header was projected as an unauthenticated server. It
    parses, it installs, and it fails at connect time against a config file
    that looks correct, with nothing in it to suggest anything was removed.
    """
    projected = mas.convert_mcp_server_to_opencode(
        "authed",
        {
            "type": "http",
            "url": "https://example.invalid/mcp",
            "headers": {"Authorization": "Bearer token-value"},
        },
    )

    assert projected["type"] == "remote"
    assert projected["url"] == "https://example.invalid/mcp"
    assert projected["headers"] == {"Authorization": "Bearer token-value"}


def test_opencode_remote_projection_omits_absent_headers():
    """An unauthenticated server must not gain an empty headers key."""
    projected = mas.convert_mcp_server_to_opencode(
        "plain", {"type": "http", "url": "https://example.invalid/mcp"}
    )

    assert projected == {"type": "remote", "url": "https://example.invalid/mcp"}


HEADERED = {
    "type": "http",
    "url": "https://example.invalid/mcp",
    "headers": {"Authorization": "Bearer token-value"},
}


def test_codex_projects_headers_to_http_headers():
    """The Codex branch wrote only type and url, so an MCP authenticated by
    header was emitted as an unauthenticated server -- the same defect fixed
    for OpenCode one commit earlier, in the same file, three functions away."""
    doc = tomlkit.parse("")
    result = mas.apply_codex_mcp(doc, {"authed": HEADERED}, {}, {})

    entry = result["mcp_servers"]["authed"]
    assert "type" not in entry, "Codex/Grok take the transport from url vs command"
    assert entry["url"] == HEADERED["url"]
    assert dict(entry["http_headers"]) == {"Authorization": "Bearer token-value"}


def test_codex_drops_a_stale_header_table_when_the_transport_changes():
    """http_headers is managed, not preserved: a server converted to stdio
    must not keep credential-bearing headers from its previous configuration.
    Same reasoning the `env` handling already documents, in reverse.

    The stale table is seeded DIRECTLY rather than produced by a first
    projection. Written that way, the test passed against the unfixed code for
    a vacuous reason -- the old code never wrote http_headers at all, so
    "not in entry" was true either way. It has to start from a config that
    already carries the credentials.
    """
    doc = tomlkit.parse(
        chr(10).join(
            [
                "[mcp_servers.srv]",
                'type = "streamable_http"',
                'url = "https://example.invalid/mcp"',
                "",
                "[mcp_servers.srv.http_headers]",
                'Authorization = "Bearer stale-token"',
            ]
        )
    )
    assert "http_headers" in doc["mcp_servers"]["srv"], "fixture is not stale"

    result = mas.apply_codex_mcp(
        doc, {"srv": {"command": "run", "args": ["--x"]}}, {}, {}
    )

    entry = result["mcp_servers"]["srv"]
    assert "type" not in entry, "a stale discriminator survived"
    assert entry["command"] == "run"
    assert "http_headers" not in entry, "a stale credential table survived"


def test_codex_omits_http_headers_when_there_are_none():
    doc = tomlkit.parse("")
    result = mas.apply_codex_mcp(
        doc, {"plain": {"type": "http", "url": "https://example.invalid/mcp"}}, {}, {}
    )

    assert "http_headers" not in result["mcp_servers"]["plain"]


def test_a_target_with_no_header_field_refuses_rather_than_dropping_them():
    """Antigravity and Hermes have no verified header field. Inventing one
    would be the same silent failure with extra steps, and writing the server
    without its credentials is the defect itself -- so it fails loudly at
    materialization, naming the server and the target."""
    with pytest.raises(mas.SharedSurfaceError, match="Antigravity"):
        mas.build_antigravity_payload({}, {"authed": HEADERED})

    # Hermes, not Antigravity twice. The second assertion here called the same
    # function with the same argument and only varied the match pattern -- and
    # both patterns appear in the one error message, so it asserted nothing the
    # first had not. The point of the guard is that BOTH header-less targets
    # refuse; testing one of them twice is how a sibling stays uncovered.
    with pytest.raises(mas.SharedSurfaceError, match="Hermes"):
        mas.apply_hermes_mcp({}, {"authed": HEADERED}, {}, {})


def test_an_unauthenticated_http_server_still_projects_everywhere():
    """Fail-closed must not refuse the ordinary case."""
    plain = {"type": "http", "url": "https://example.invalid/mcp"}

    payload = mas.build_antigravity_payload({}, {"plain": plain})

    assert payload["mcpServers"]["plain"] == {
        "serverUrl": "https://example.invalid/mcp"
    }


def test_an_override_that_flips_the_transport_strands_no_credentials():
    """Overrides are applied last and can set `type` to anything, including
    flipping an http entry to stdio after http_headers was written -- leaving
    credentials on an entry that will never send them, in a file an operator
    reads as current."""
    doc = tomlkit.parse("")

    result = mas.apply_codex_mcp(
        doc, {"srv": HEADERED}, {}, {"srv": {"type": "stdio", "command": "run"}}
    )

    entry = result["mcp_servers"]["srv"]
    assert entry["type"] == "stdio"
    assert "http_headers" not in entry, "credentials outlived their transport"


def test_a_scalar_override_renders_outside_the_header_table():
    """Pins the RENDERED shape, and passes against the unfixed code by design.

    Overrides used to be applied wholesale after the tables, which contradicts
    the ordering rule this function exists to honour -- adding http_headers put
    a table in front of the override loop for exactly the entries that carry
    credentials. Splitting overrides into scalars and tables restores the rule.

    This test cannot discriminate that change, and saying so is the point:
    tomlkit at the pinned version re-orders on render, so the output is
    identical either way. What it guards is the day that stops being true,
    which is the same reason the ordering rule is written down at all -- the
    function's own docstring calls it defense-in-depth, not load-bearing today.
    """
    doc = tomlkit.parse("")

    result = mas.apply_codex_mcp(
        doc, {"srv": HEADERED}, {}, {"srv": {"startup_timeout_sec": 45}}
    )

    rendered = tomlkit.dumps(result)
    headers_at = rendered.index("[mcp_servers.srv.http_headers]")
    scalar_at = rendered.index("startup_timeout_sec")
    assert scalar_at < headers_at, (
        "a scalar override was emitted after the header table, which is the "
        f"re-parenting hazard the ordering rule exists for:\n{rendered}"
    )
    assert result["mcp_servers"]["srv"]["startup_timeout_sec"] == 45


# ---------------------------------------------------------------------------
# External audit F2: a partial function's contract has to reach every caller.
# ---------------------------------------------------------------------------


def _corrupt_hermes_home(root: Path) -> Path:
    home = root / "hermes"
    home.mkdir()
    (home / "config.yaml").write_text("mcp_servers: {}\nhooks: {}\n", encoding="utf-8")
    (home / "gateway.pid").write_text("not json{", encoding="utf-8")
    return home


def _two_target_hook_manifest(root: Path) -> Path:
    path = root / "hook-manifest.json"
    path.write_text(
        json.dumps(
            {
                "rules": [],
                "targets": {
                    "hermes": {
                        "enabled": True,
                        "scope": "repo",
                        "format": "yaml",
                        "settings_path": "hermes/config.yaml",
                        "hooks": {},
                    },
                    "later-target": {
                        "enabled": True,
                        "scope": "repo",
                        "settings_path": "later.json",
                        "hooks": {},
                    },
                },
            }
        ),
        encoding="utf-8",
    )
    return path


def test_the_yaml_hook_target_reports_a_corrupt_gateway_pid(tmp_path):
    """hermes_gateway_alive now raises for an unreadable gateway.pid, and the
    MCP materializer was adapted -- but the hook materializer reaches the same
    helper through hermes_gateway_alive_for, and apply_yaml_target was not. So
    the refusal escaped as an exception there instead of a REFUSED line."""
    import materialize_shared_hook_surface as mhs

    home = _corrupt_hermes_home(tmp_path)
    before = (home / "config.yaml").read_bytes()

    message, drift = mhs.apply_yaml_target(
        home / "config.yaml", {"format": "yaml", "hooks": {}}, check=True, dry_run=False
    )

    assert message.startswith("REFUSED"), message
    assert drift is True
    assert (home / "config.yaml").read_bytes() == before, "a refusal wrote anyway"


def test_a_corrupt_gateway_pid_does_not_abort_the_hook_materializer(tmp_path):
    """The audit's reproduction: the standalone hook materializer, --check, two
    targets. It raised, returned nothing, and never reached the later target."""
    import materialize_shared_hook_surface as mhs

    _corrupt_hermes_home(tmp_path)
    manifest = _two_target_hook_manifest(tmp_path)

    results, drift = mhs.materialize(
        tmp_path, manifest, tmp_path / "output", check=True, dry_run=False
    )

    assert drift is True
    assert any(r.startswith("REFUSED") for r in results), results
    assert any(
        "later" in r for r in results
    ), f"the target after the refusal was never processed: {results}"


def test_a_corrupt_gateway_pid_does_not_abort_the_parent_materializer(
    tmp_path, monkeypatch
):
    """Replaces a test that only grepped this file for a `try` and an `except`
    around one call site. It could not see the SECOND caller -- the hook
    sub-materializer the parent invokes later -- which is where the audit
    reproduced the abort. Every downstream manifest is stubbed except the hook
    one, so the parent genuinely runs the chain that failed."""
    _stub_downstream_materializers(monkeypatch, tmp_path)
    _corrupt_hermes_home(tmp_path)
    monkeypatch.setattr(
        mas, "DEFAULT_HOOK_MANIFEST_PATH", _two_target_hook_manifest(tmp_path)
    )
    manifest_path = _write_synthetic_manifest(
        tmp_path,
        {
            "hermes_workspace": {
                "scope": "repo",
                "config_path": "hermes/config.yaml",
                "name_map": {},
                "overrides": {},
            }
        },
    )

    results, drift = mas.materialize(tmp_path, manifest_path, check=True, dry_run=False)

    refused = [r for r in results if r.startswith("REFUSED")]
    assert drift is True
    assert len(refused) >= 2, (
        "both the MCP block and the hook sub-materializer must report the "
        f"refusal rather than one of them raising: {refused}"
    )


@pytest.mark.parametrize(
    "payload",
    [
        b"[]",
        b"null",
        b'"a string"',
        b"42",
        b"\xff\xfe not utf-8",
        b'{"pid": ' + b"9" * 5000 + b"}",
        b"[" * 100_000 + b"]" * 100_000,
    ],
    ids=[
        "list",
        "null",
        "string",
        "number",
        "invalid-utf8",
        "integer-past-the-digit-limit",
        "nesting-past-the-recursion-limit",
    ],
)
def test_every_malformed_gateway_pid_shape_is_a_handled_refusal(tmp_path, payload):
    """The commit that introduced this refusal claimed --check survives
    anything on disk. The audit showed it does not: `[]` and `null` raised
    AttributeError from `.get`, and invalid UTF-8 raised UnicodeDecodeError --
    neither is the handled type, so both still escaped every caller.

    The second audit found two more that are valid JSON syntax but still fail
    inside json.loads with something other than JSONDecodeError: an integer
    longer than CPython's digit limit raises a plain ValueError, and nesting
    deeper than the interpreter's recursion limit raises RecursionError."""
    (tmp_path / "gateway.pid").write_bytes(payload)

    with pytest.raises(mas.SharedSurfaceError):
        mas.hermes_gateway_alive(tmp_path)


@pytest.mark.parametrize(
    "pid",
    [0, -1, -12345, 2**31, 2**32, 2**40],
    ids=["zero", "minus-one", "negative", "2^31", "2^32", "2^40"],
)
def test_an_impossible_pid_is_reported_as_unknown_not_as_a_live_gateway(tmp_path, pid):
    """Safe, but untrue. _pid_alive fails closed, so every one of these already
    refused the write -- the reviewer who found them was right about that. But
    each produced "gateway PID <n> is live; stop it and re-run", which is
    false, and for 0 (and 4 on Windows, the System process) it directs an
    operator to kill a system process. No process has one of these ids, so the
    honest verdict is that the gateway's state is unknown.

    Surfaced by an internal reviewer and then dropped, because the prompt asked
    only for defects the commit had introduced. It had not introduced this one.
    """
    (tmp_path / "gateway.pid").write_text(json.dumps({"pid": pid}), encoding="utf-8")

    with pytest.raises(mas.SharedSurfaceError, match="not a possible process id"):
        mas.hermes_gateway_alive(tmp_path)


def test_a_plausible_pid_still_reaches_the_liveness_check(tmp_path, monkeypatch):
    """The bound must not swallow the ordinary case."""
    seen = []
    monkeypatch.setattr(mas, "_pid_alive", lambda pid: seen.append(pid) or False)
    (tmp_path / "gateway.pid").write_text(json.dumps({"pid": 12345}), encoding="utf-8")

    assert mas.hermes_gateway_alive(tmp_path) is None
    assert seen == [12345]


def test_pid_alive_fails_closed_when_the_os_rejects_the_id(monkeypatch):
    """The POSIX branch caught ProcessLookupError and OSError. os.kill raises
    OverflowError for an id past pid_t -- signed 32-bit -- and that is neither,
    so it escaped _pid_alive, then hermes_gateway_alive, then the wrapper that
    only translates SharedSurfaceError, and aborted the materializer. The
    0 < pid < 2**32 bound in 26c4ff8 let 2**31..2**32-1 through to exactly this
    call: it was set for Windows' unsigned DWORD and forgot POSIX's signed type.

    Simulated rather than run: on Windows os.kill(pid, 0) is TerminateProcess.
    """

    def _overflow(pid, sig):
        raise OverflowError("signed integer is greater than maximum")

    monkeypatch.setattr(mas.os, "name", "posix")
    monkeypatch.setattr(mas.os, "kill", _overflow)

    assert mas._pid_alive(3_000_000_000) is True, "an unjudgeable id must fail closed"


# ---------------------------------------------------------------------------
# The gateway.pid fix widened ONE json.loads handler. The internal review of
# that fix found the same narrow `except json.JSONDecodeError` at every other
# loader in this module: invalid UTF-8, an integer past the digit limit and
# nesting past the recursion limit all still escaped as unhandled types.
# ---------------------------------------------------------------------------

_UNREADABLE_JSON = [
    b"\xff\xfe not utf-8",
    b'{"n": ' + b"9" * 5000 + b"}",
    b"[" * 100_000 + b"]" * 100_000,
]
_UNREADABLE_IDS = [
    "invalid-utf8",
    "integer-past-the-digit-limit",
    "nesting-past-the-recursion-limit",
]


@pytest.mark.parametrize("loader", ["load_json", "load_jsonc"])
@pytest.mark.parametrize("payload", _UNREADABLE_JSON, ids=_UNREADABLE_IDS)
def test_every_json_loader_reports_unreadable_input_as_its_own_error(
    tmp_path, loader, payload
):
    path = tmp_path / "manifest.json"
    path.write_bytes(payload)

    with pytest.raises(mas.SharedSurfaceError):
        getattr(mas, loader)(path)


def test_an_unreadable_roster_does_not_crash_the_doctor_summary(tmp_path):
    """The consequence, not just the type: read_roster_summary exists to
    swallow a bad roster and catches SharedSurfaceError to do it, so a raw
    UnicodeDecodeError from load_json went straight through the doctor."""
    roster = tmp_path / ".agent-surface" / "harness" / "ai-roster.json"
    roster.parent.mkdir(parents=True)
    roster.write_bytes(b"\xff\xfe not utf-8")

    assert mas.read_roster_summary(tmp_path) == {}


class _Reply:
    def __init__(self, body: bytes):
        self._body = body

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def read(self) -> bytes:
        return self._body


@pytest.mark.parametrize(
    "body",
    [b"[]", b"null", *_UNREADABLE_JSON],
    ids=["list", "null", *_UNREADABLE_IDS],
)
def test_a_malformed_agentmemory_reply_is_reported_not_raised(monkeypatch, body):
    """This one parses a local HTTP service's reply, so its input is not even
    repo-controlled. `[]` and `null` parsed and then had no `.get` -- the same
    shape the gateway.pid fix closed -- and the other three escaped json.loads.
    The status probe must report a bad reply, not take the doctor down."""
    monkeypatch.setattr(mas.request, "urlopen", lambda *a, **k: _Reply(body))

    status = mas.fetch_agentmemory_status()

    assert status.startswith("error:"), status


def test_apply_codex_mcp_is_idempotent_with_preserved_sub_tables():
    # 2026-12-01: every write added one more newline after the last preserved
    # sub-table of an entry ([mcp_servers.agentmemory.tools.*]), so --check
    # reported drift right after a write and ~/.codex/config.toml had grown
    # nine blank lines. Two runs must render identically, and an existing
    # run of blank lines collapses to the normal single separator.
    tomlkit = pytest.importorskip("tomlkit")
    text = (
        '[mcp_servers.agentmemory]\ncommand = "node"\nargs = ["a.js"]\n\n'
        '[mcp_servers.agentmemory.tools.memory_recall]\napproval_mode = "approve"\n\n'
        '[mcp_servers.agentmemory.tools.memory_save]\napproval_mode = "approve"\n'
        + "\n" * 9
        + '[mcp_servers.omniroute]\nurl = "http://127.0.0.1:20128/mcp"\n'
    )
    shared = {
        "agentmemory": {"command": "node", "args": ["a.js"]},
        "omniroute": {"type": "http", "url": "http://127.0.0.1:20128/mcp"},
    }

    def render(source: str) -> str:
        doc = tomlkit.parse(source)
        mas.apply_codex_mcp(doc, shared, {}, {})
        return tomlkit.dumps(doc)

    once = render(text)
    assert render(once) == once
    assert 'approval_mode = "approve"\n\n[mcp_servers.omniroute]' in once
