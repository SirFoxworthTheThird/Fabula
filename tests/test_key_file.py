"""Where the key lives for somebody who never opens a terminal.

A `.env` used to be read from the working directory, which for an app
somebody double-clicked is `/` or their home folder — a relative path is a
bet that they are standing somewhere they never chose. It now has a fixed
home beside the worlds and the stories, and the panel can make it.

What making it must not do is undo the rule the rest of the project keeps:
the app never sees a key through its own interface and has nowhere to
store one. So what it makes is a template in which every line is a
comment, and nothing about the file comes back over the wire.
"""
import os

import pytest
from fastapi.testclient import TestClient

from fabula import env
from fabula.api import create_app
from fabula.env import TEMPLATE, ensure_key_file, key_file, load_env_files, parse_env
from fabula.llm import FakeLLM
from fabula.routes import home


def test_the_template_sets_nothing():
    """Making the file and closing it again changes nothing."""
    assert parse_env(TEMPLATE) == {}


def test_it_is_made_readable_by_its_owner_alone(tmp_path):
    made = ensure_key_file(tmp_path / ".fabula" / ".env")

    assert made.read_text(encoding="utf-8") == TEMPLATE
    if os.name == "posix":
        assert made.stat().st_mode & 0o077 == 0


def test_a_file_that_is_already_there_is_never_touched(tmp_path):
    theirs = tmp_path / ".env"
    theirs.write_text("OPENAI_API_KEY=sk-theirs\n")

    ensure_key_file(theirs)

    assert theirs.read_text() == "OPENAI_API_KEY=sk-theirs\n"


def test_the_fixed_one_is_read_wherever_the_app_was_started(tmp_path, monkeypatch):
    home_file = tmp_path / "home.env"
    home_file.write_text("FABULA_TEST_KEY=from-home\n")
    monkeypatch.delenv("FABULA_TEST_KEY", raising=False)

    applied = load_env_files(here=tmp_path / "nowhere" / ".env", home=home_file)

    assert applied == ["FABULA_TEST_KEY"]
    assert os.environ["FABULA_TEST_KEY"] == "from-home"


def test_a_clone_with_its_own_file_behaves_as_it_always_did(tmp_path, monkeypatch):
    here, home_file = tmp_path / ".env", tmp_path / "home.env"
    here.write_text("FABULA_TEST_KEY=from-here\n")
    home_file.write_text("FABULA_TEST_KEY=from-home\n")
    monkeypatch.delenv("FABULA_TEST_KEY", raising=False)

    load_env_files(here=here, home=home_file)

    assert os.environ["FABULA_TEST_KEY"] == "from-here"


def test_and_an_exported_key_still_wins_over_both(tmp_path, monkeypatch):
    here, home_file = tmp_path / ".env", tmp_path / "home.env"
    here.write_text("FABULA_TEST_KEY=from-here\n")
    home_file.write_text("FABULA_TEST_KEY=from-home\n")
    monkeypatch.setenv("FABULA_TEST_KEY", "exported")

    load_env_files(here=here, home=home_file)

    assert os.environ["FABULA_TEST_KEY"] == "exported"


def test_the_panel_points_at_the_file_that_is_being_read(tmp_path):
    here, home_file = tmp_path / ".env", tmp_path / "home.env"

    assert key_file(here=here, home=home_file) == home_file
    here.write_text("# mine\n")
    assert key_file(here=here, home=home_file) == here.resolve()


# --- the button ---------------------------------------------------------


@pytest.fixture
def opened(tmp_path, monkeypatch):
    """The service, with the key file somewhere harmless and an editor
    that records what it was asked to open rather than opening it."""
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(env, "HOME_ENV_FILE", tmp_path / ".fabula" / ".env")
    asked = []
    monkeypatch.setattr(home, "_open_in_editor", lambda path: asked.append(path) or True)
    app = create_app(
        tmp_path / "worlds", llm=FakeLLM(),
        library_root=tmp_path / "stories", settings_path=tmp_path / "settings.json",
    )
    return app, asked, tmp_path


def test_the_button_makes_the_file_and_opens_it(opened):
    app, asked, tmp_path = opened
    client = TestClient(app, client=("127.0.0.1", 50000))

    got = client.post("/settings/key-file", json={})

    assert got.status_code == 200
    made = tmp_path / ".fabula" / ".env"
    assert got.json() == {"path": str(made), "opened": True}
    assert asked == [made]
    assert made.read_text(encoding="utf-8") == TEMPLATE


def test_nothing_in_the_file_comes_back(opened):
    app, _, tmp_path = opened
    made = tmp_path / ".fabula" / ".env"
    made.parent.mkdir(parents=True)
    made.write_text("OPENAI_API_KEY=sk-do-not-send-me\n")
    client = TestClient(app, client=("127.0.0.1", 50000))

    got = client.post("/settings/key-file", json={})

    assert "sk-do-not-send-me" not in got.text
    assert made.read_text() == "OPENAI_API_KEY=sk-do-not-send-me\n"


def test_another_device_on_the_network_cannot_open_a_window_here(opened):
    """Somebody who serves on 0.0.0.0 to play from a phone lets the phone
    play. It must not let the phone put an editor on the computer's screen."""
    app, asked, tmp_path = opened
    client = TestClient(app, client=("192.168.1.20", 50000))

    got = client.post("/settings/key-file", json={})

    assert got.status_code == 403
    assert asked == []
    assert not (tmp_path / ".fabula" / ".env").exists()
