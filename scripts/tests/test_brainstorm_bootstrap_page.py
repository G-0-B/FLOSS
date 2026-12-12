"""Check the bootstrap renderer in isolation without starting the server."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
SERVER = (
    REPO_ROOT / "skill-corpus" / "superpowers-brainstorming" / "scripts" / "server.cjs"
)
NODE = shutil.which("node")

pytestmark = pytest.mark.skipif(NODE is None, reason="node is not installed")

_RENDER = r"""
const fs = require('fs');
const src = fs.readFileSync(process.env.SERVER_PATH, 'utf8');
const found = src.match(/function bootstrapPage\(key\) \{[\s\S]*?\n\}\n/);
if (!found) { console.error('bootstrapPage not found'); process.exit(3); }
const bootstrapPage = new Function(found[0] + '; return bootstrapPage;')();
process.stdout.write(bootstrapPage(process.env.BOOTSTRAP_KEY));
"""


def render(key: str) -> str:
    result = subprocess.run(
        [NODE, "-e", _RENDER],
        env={**os.environ, "SERVER_PATH": str(SERVER), "BOOTSTRAP_KEY": key},
        capture_output=True,
        encoding="utf-8",
        timeout=30,
    )
    assert result.returncode == 0, result.stderr
    return result.stdout


def stored_value(html: str) -> str:
    """The key as the page's own script would read it back."""
    found = re.search(r"sessionStorage\.setItem\('brainstorm-session-key', (.+)\);", html)
    assert found, html
    return json.loads(found.group(1))


@pytest.mark.parametrize("key", ["a0123456789abcdef", "a<b>&c", "left\u2028mid\u2029right"])
def test_bootstrap_key_is_escaped_and_round_trips(key):
    html = render(key)
    match = re.search(r"sessionStorage\.setItem\('brainstorm-session-key', (.+)\);", html)
    assert match is not None
    literal = match.group(1)
    assert not any(char in literal for char in "<>&\u2028\u2029")
    assert stored_value(html) == key
