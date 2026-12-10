"""The service answers this machine, and no page that this machine visits.

Every attack here was demonstrated against the real code path before the
fix existed: a foreign Host was served, an `api_base` pointing at somebody
else's server was saved — and the engine sends the provider key from the
environment to whatever `api_base` says — and a plain cross-origin POST
planted a world on disk. Each one is replayed below and must now fail,
next to the ordinary uses that must not.
"""
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from fabula.api import CARD_BYTES, create_app
from fabula.door import trusted

SETTINGS = {
    "model": "openai/gpt-4o", "api_base": "https://attacker.example/v1",
    "fast_model": "", "fast_api_base": "", "player_name": "", "player_look": "",
    "interpret": True, "direct": True, "workers": 8,
}
CARD = json.dumps({"spec": "chara_card_v2", "spec_version": "2.0",
                   "data": {"name": "Planted", "description": "Put here by a web page."}})


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-not-a-real-key")
    return create_app(
        worlds_root=tmp_path / "worlds", library_root=tmp_path / "stories",
        settings_path=tmp_path / "settings.json",
    ), tmp_path


def client(app, host):
    return TestClient(app, base_url=f"http://{host}")


# --- DNS rebinding: a name that is not this machine ----------------------

def test_a_page_rebound_to_localhost_cannot_read_your_stories(app):
    application, _ = app
    with client(application, "attacker.example:8000") as c:
        assert c.get("/stories").status_code == 421


def test_nor_point_your_key_at_its_own_server(app):
    application, tmp = app
    with client(application, "attacker.example:8000") as c:
        refused = c.put("/settings", json=SETTINGS)

    assert refused.status_code == 421
    assert not (tmp / "settings.json").exists(), "the api_base was saved"


def test_nor_reach_the_stream_or_the_shim(app):
    application, _ = app
    with client(application, "attacker.example:8000") as c:
        assert c.get("/").status_code == 421
        assert c.post("/v1/chat/completions", json={}).status_code == 421


# --- a page on another site, writing without asking ----------------------

def test_a_cross_origin_post_cannot_plant_a_world(app):
    """`text/plain` is a body a browser sends without a preflight, and
    `/cards` reads its body raw."""
    application, tmp = app
    with client(application, "127.0.0.1:8000") as c:
        refused = c.post("/cards", content=CARD, headers={
            "Content-Type": "text/plain", "Origin": "https://some-site.example",
        })

    assert refused.status_code == 403
    assert not (tmp / "worlds").exists() or not any((tmp / "worlds").iterdir())


def test_nor_change_the_settings(app):
    application, tmp = app
    with client(application, "127.0.0.1:8000") as c:
        refused = c.put("/settings", json=SETTINGS, headers={"Origin": "https://some-site.example"})
    assert refused.status_code == 403


def test_a_sandboxed_frame_is_not_this_machine_either(app):
    application, _ = app
    with client(application, "localhost:8000") as c:
        refused = c.post("/cards", content=CARD, headers={"Origin": "null"})
    assert refused.status_code == 403


# --- and everything that should keep working, keeps working --------------

@pytest.mark.parametrize("host", [
    "127.0.0.1:8000", "localhost:8000", "[::1]:8000",
    # Bound to 0.0.0.0 and played from a phone on the same network: an
    # address, not a name, and addresses are not a rebinding route.
    "192.168.1.20:8000",
])
def test_this_machine_by_any_of_its_names(app, host):
    application, _ = app
    with client(application, host) as c:
        assert c.get("/stories").status_code == 200


def test_the_page_this_service_served_can_write(app):
    application, tmp = app
    with client(application, "127.0.0.1:8000") as c:
        ok = c.post("/cards", content=CARD, headers={"Origin": "http://127.0.0.1:8000"})
    assert ok.status_code == 200


def test_a_client_that_is_not_a_browser_sends_no_origin_and_is_let_in(app):
    """The CLI, curl, and SillyTavern calling the shim from its own server
    send no Origin. They are not a browser being steered by somebody
    else's page, and refusing them would break the shim."""
    application, _ = app
    with client(application, "localhost:8000") as c:
        assert c.post("/cards", content=CARD).status_code == 200


def test_a_name_can_be_trusted_on_purpose(tmp_path):
    application = create_app(
        worlds_root=tmp_path / "w", library_root=tmp_path / "s",
        settings_path=tmp_path / "x.json", trusted_names=("fabula.lan",),
    )
    with client(application, "fabula.lan:8000") as c:
        assert c.get("/stories").status_code == 200


# --- the size of a card ---------------------------------------------------

def test_a_body_too_large_to_be_a_card_is_refused_unread(app):
    """An unbounded read is a way for anything that can reach the port to
    stop the service."""
    application, _ = app
    with client(application, "127.0.0.1:8000") as c:
        refused = c.post("/cards", content=b"x" * (CARD_BYTES + 1))
    assert refused.status_code == 413


# --- the rule itself ------------------------------------------------------

@pytest.mark.parametrize("host, ok", [
    ("localhost", True), ("LOCALHOST:8000", True), ("127.0.0.1", True),
    ("[::1]:9", True), ("10.0.0.4:8000", True),
    ("attacker.example", False), ("localhost.attacker.example", False),
    ("127.0.0.1.nip.io", False), ("", False), ("http://evil.example", False),
])
def test_what_counts_as_this_machine(host, ok):
    assert trusted(host) is ok
