"""The first minute: finding a model, and never playing on the placeholder.

A new player with no key used to get a story anyway, on "(a pause)
[gen:8334793e]" in every mouth — the first thing they saw, and it reads
as a broken app. Now the app looks for a model already running on this
machine, offers what it finds, and refuses to open a story until
something real would answer.
"""
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
from fastapi.testclient import TestClient

from fabula import local
from fabula.api import create_app
from fabula.llm import _KEY_ENV_VARS, LiteLLMClient

from tests.conftest import ASHGROVE

WORLDS = ASHGROVE.parent


@pytest.fixture
def no_keys(monkeypatch):
    for name in _KEY_ENV_VARS:
        monkeypatch.delenv(name, raising=False)


@pytest.fixture
def a_local_server():
    """Something on this machine answering the OpenAI model list, the way
    Ollama, LM Studio and llama.cpp all do."""

    class Models(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path != "/v1/models":
                self.send_response(404)
                self.end_headers()
                return
            body = json.dumps(
                {"data": [{"id": "qwen2.5:3b"}, {"id": "nomic-embed-text"}]}
            ).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Models)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield server.server_address[1]
    server.shutdown()


@pytest.fixture
def app(tmp_path, no_keys):
    application = create_app(
        worlds_root=WORLDS,
        library_root=tmp_path / "stories",
        settings_path=tmp_path / "settings.json",
    )
    with TestClient(application) as client:
        yield client


# --- Looking ------------------------------------------------------------


def test_a_model_running_here_is_found_and_offered(a_local_server):
    found = local.find(known=(("Ollama", a_local_server),))

    assert [f.server for f in found] == ["Ollama"]
    choices = found[0].choices()
    assert choices == [{
        "label": "qwen2.5:3b — Ollama",
        "model": "openai/qwen2.5:3b",
        "api_base": f"http://127.0.0.1:{a_local_server}/v1",
    }]  # and the embedding model, which cannot tell a story, is not offered


def test_nothing_running_is_nothing_found():
    assert local.find(known=(("Nothing", 1),)) == []


def test_the_app_does_not_offer_itself(a_local_server):
    """Fabula serves an OpenAI-compatible list of its own; a story engine
    is not a model for a story engine."""
    assert local.find(known=(("Ollama", a_local_server),), skip_ports=(a_local_server,)) == []


def test_the_shelf_asks_what_is_running(app, a_local_server, monkeypatch):
    monkeypatch.setattr(local, "KNOWN", (("LM Studio", a_local_server),))

    offered = app.get("/settings/local").json()

    assert offered["servers"] == ["LM Studio"]
    assert offered["choices"][0]["model"] == "openai/qwen2.5:3b"


@pytest.mark.parametrize("endpoint", ["http://127.0.0.1:1/v1", "http://localhost:1/v1"])
def test_it_only_ever_looks_at_this_machine(endpoint):
    assert local.is_local(endpoint)


@pytest.mark.parametrize(
    "endpoint", ["https://api.example/v1", "http://127.0.0.1.example/v1", "", None]
)
def test_anything_else_is_not_this_machine(endpoint):
    assert not local.is_local(endpoint)


# --- Refusing the placeholder ------------------------------------------


def test_no_story_opens_on_the_placeholder(app):
    refused = app.post("/stories", json={"world": "ashgrove", "scene": "the_dinner"})

    assert refused.status_code == 409
    assert "choose a model" in refused.json()["detail"]
    assert app.get("/settings").json()["placeholder"] is True


def test_no_world_is_invented_on_the_placeholder(app):
    refused = app.post("/invent", json={"premise": "a lighthouse keeper's last night"})

    assert refused.status_code == 409


def test_choosing_a_local_model_needs_no_key(app, a_local_server):
    chosen = app.put("/settings", json={
        "model": "openai/qwen2.5:3b",
        "api_base": f"http://127.0.0.1:{a_local_server}/v1",
    })

    assert chosen.status_code == 200, chosen.text
    assert chosen.json()["placeholder"] is False


def test_a_local_model_is_called_without_a_key(no_keys, monkeypatch):
    import litellm

    sent = {}

    def completion(**kwargs):
        sent.update(kwargs)
        return {"choices": [{"message": {"content": "hi"}}]}

    monkeypatch.setattr(litellm, "completion", completion)

    LiteLLMClient("openai/qwen", api_base="http://127.0.0.1:11434/v1").complete("s", "p")
    assert sent["api_key"] == "local"

    sent.clear()
    LiteLLMClient("openai/qwen", api_base="https://api.example/v1").complete("s", "p")
    assert "api_key" not in sent  # somewhere else still needs a real one
