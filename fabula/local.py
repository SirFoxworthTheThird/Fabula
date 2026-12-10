"""Models already running on this machine.

The app is local and the model is your choice, and the people who pick a
local app are disproportionately the people already running a model
themselves. They were asked to type an endpoint, a litellm prefix and an
id they had to look up, and to set an API key a local server ignores —
and until they did, the app played on placeholder text, which is the
first thing a new player saw.

So the app looks. Only at this machine, only on the ports the usual local
servers listen on, only for the OpenAI-compatible model list they all
serve, and only when asked: it is a handful of loopback connections with
a short timeout, never a scan, and nothing here reaches past 127.0.0.1.
"""
from __future__ import annotations

import json
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from urllib.parse import urlparse

# Where the servers people actually run listen by default. Named, so the
# panel can say "from Ollama" rather than "from port 11434".
KNOWN = (
    ("Ollama", 11434),
    ("LM Studio", 1234),
    ("llama.cpp", 8080),
    ("vLLM", 8000),
    ("LocalAI", 8081),
)

TIMEOUT = 0.5

LOOPBACK = frozenset({"127.0.0.1", "localhost", "::1", "[::1]"})


@dataclass
class Found:
    server: str
    api_base: str
    models: list[str] = field(default_factory=list)

    def choices(self) -> list[dict]:
        """What the panel offers: the litellm id and endpoint to save."""
        return [
            {"label": f"{model} — {self.server}", "model": f"openai/{model}", "api_base": self.api_base}
            for model in self.models
        ]


def is_local(api_base: str | None) -> bool:
    """Is this endpoint on this machine?"""
    if not api_base:
        return False
    host = urlparse(api_base if "//" in api_base else f"http://{api_base}").hostname or ""
    return host in LOOPBACK


def _models(api_base: str) -> list[str] | None:
    try:
        with urllib.request.urlopen(f"{api_base}/models", timeout=TIMEOUT) as response:
            listed = json.loads(response.read().decode("utf-8"))
    except Exception:
        return None
    if not isinstance(listed, dict) or not isinstance(listed.get("data"), list):
        return None
    ids = [str(entry.get("id")) for entry in listed["data"] if isinstance(entry, dict) and entry.get("id")]
    # Embedding models answer the same list and cannot tell a story.
    return [model for model in ids if "embed" not in model.lower()]


def find(known=None, skip_ports: tuple[int, ...] = ()) -> list[Found]:
    """Every local server that answers, with what it can run.

    `skip_ports` is the app's own port: Fabula serves an OpenAI-compatible
    shim of its own, and offering a story engine as the model for a story
    engine would be a loop.
    """
    candidates = [(name, port) for name, port in (known or KNOWN) if port not in skip_ports]

    def look(candidate):
        name, port = candidate
        api_base = f"http://127.0.0.1:{port}/v1"
        models = _models(api_base)
        return Found(name, api_base, models) if models else None

    with ThreadPoolExecutor(max_workers=max(1, len(candidates))) as pool:
        return [found for found in pool.map(look, candidates) if found]
