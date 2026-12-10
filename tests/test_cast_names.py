"""Everybody else, called what the player wants them called.

The player could already be somebody of their own; the rest of the cast
was still whoever the author wrote. The same substitution over the same
authored prose now reaches anybody in it, so the sister can be somebody
you know. Ids never move — a name is what the prose and the screen say,
not anything the engine keys on.
"""
import pytest
from fastapi.testclient import TestClient

from fabula.api import create_app
from fabula.library import Library
from fabula.llm import FakeLLM
from fabula.loader import catalogue, load_scenario, naming_complaint
from fabula.player import Player, rename_all
from fabula.session import Session
from fabula.shelf import SHIPPED

ASHGROVE = SHIPPED / "ashgrove"
HARTWELL = SHIPPED / "hartwell"
ANA = Player(cast=(("maria", "Ana"),))


@pytest.fixture
def library(tmp_path):
    return Library(root=tmp_path / "stories", worlds_root=SHIPPED)


@pytest.fixture
def client(tmp_path):
    app = create_app(
        worlds_root=SHIPPED, llm=FakeLLM(),
        library_root=tmp_path / "stories", settings_path=tmp_path / "settings.json",
    )
    with TestClient(app) as test_client:
        yield test_client


# --- the substitution -----------------------------------------------------


def test_somebody_else_is_called_what_you_called_them():
    _, characters, _ = load_scenario(ASHGROVE, "the_dinner", ANA)

    assert characters["maria"].name == "Ana"
    assert "Maria" not in characters["tomas"].persona
    assert "maria" in characters["tomas"].relationships, "the id underneath is untouched"


def test_the_pressures_and_the_scene_call_her_that_too():
    session = Session.open(HARTWELL, "lot_forty", llm=FakeLLM(), curtain=False,
                           player=Player(cast=(("constance", "Ada Price"),)))

    assert session.characters["constance"].name == "Ada Price"
    assert "Mrs Price" in session.scene.opening
    assert "Hale" not in session.scene.opening
    assert any("Mrs Price" in p.intent for p in session.director.pressures)


def test_swapping_two_names_swaps_them():
    """One pass, so the second rename cannot undo the first."""
    swapped = Player(cast=(("maria", "Tomás"), ("tomas", "Maria")))
    _, characters, _ = load_scenario(ASHGROVE, "the_dinner", swapped)

    assert characters["maria"].name == "Tomás"
    assert characters["tomas"].name == "Maria"


def test_a_surname_two_people_share_is_left_alone():
    text = "Maria Rey and Tomas Rey. Mrs Rey. Maria."

    renamed = rename_all(text, [("Maria Rey", "Ana Duarte")], ["Maria Rey", "Tomas Rey"])

    assert renamed == "Ana Duarte and Tomas Rey. Mrs Rey. Ana."


def test_the_player_and_the_others_at_once():
    both = Player(name="Wren", cast=(("tomas", "Teo"),))
    _, characters, _ = load_scenario(ASHGROVE, "the_dinner", both)

    assert characters["elena"].name == "Wren"
    assert characters["tomas"].name == "Teo"
    assert characters["maria"].name == "Maria"


# --- what cannot be used ----------------------------------------------------


def test_two_people_cannot_be_given_the_same_name():
    same = Player(cast=(("maria", "Ana"), ("tomas", "Ana")))

    assert "same name" in naming_complaint(ASHGROVE, same)


def test_nor_the_name_of_somebody_still_called_that():
    """Two Marias in one kitchen, and nobody — the engine included — able
    to tell which one was meant."""
    assert "already somebody" in naming_complaint(ASHGROVE, Player(cast=(("tomas", "Maria"),)))
    assert "already somebody" in naming_complaint(ASHGROVE, Player(name="Tomás"))


def test_nor_somebody_who_is_not_in_the_story():
    assert "nobody called" in naming_complaint(ASHGROVE, Player(cast=(("rook", "Ana"),)))


def test_a_name_the_yaml_could_not_take_is_refused():
    assert naming_complaint(ASHGROVE, Player(cast=(("maria", 'a"b: c'),)))


# --- carried through the story ---------------------------------------------


def test_the_names_go_on_into_the_next_scene(monkeypatch):
    """They used to stop at the seam: the next scene was opened without
    the player's choice, so your sister who called you Wren all evening
    called you Elena again the next morning."""
    session = Session.open(ASHGROVE, "the_reckoning", llm=FakeLLM(), curtain=False,
                           player=Player(name="Wren", cast=(("maria", "Ana"),)))
    monkeypatch.setattr(session, "next_scene", lambda: "the_morning_after")

    following = session.go_on()

    assert following.user_character.name == "Wren"
    assert following.characters["maria"].name == "Ana"
    assert "Maria" not in following.scene.opening


def test_a_resumed_story_keeps_the_names(library):
    session = library.start("ashgrove", "the_dinner", llm=FakeLLM(), player=ANA, curtain=False)
    story_id = session.store.get_story()["story_id"]
    session.close()

    resumed = library.resume(story_id, llm=FakeLLM(), curtain=False)

    assert resumed.characters["maria"].name == "Ana"
    resumed.close()


# --- from the browser and the terminal ---------------------------------------


def test_the_shelf_says_who_can_be_named():
    dinner = next(
        scene
        for world in catalogue(SHIPPED) if world["id"] == "ashgrove"
        for scene in world["scenes"] if scene["id"] == "the_dinner"
    )

    assert {p["id"] for p in dinner["people"]} == {"maria", "tomas"}


def test_starting_a_story_with_the_others_named(client):
    opened = client.post("/stories", json={
        "world": "ashgrove", "scene": "the_dinner", "names": {"tomas": "Teo"},
    })

    assert opened.status_code == 200
    assert {"id": "tomas", "name": "Teo"} in opened.json()["present"]
    assert client.post("/stories", json={
        "world": "ashgrove", "scene": "the_dinner", "names": {"maria": "Tomás"},
    }).status_code == 400


def test_the_terminal_can_do_it_too(tmp_path, monkeypatch):
    from fabula import cli

    played = {}
    monkeypatch.setattr(cli, "run", lambda session, **kwargs: played.update(session=session))
    cli.main([
        "ashgrove", "the_dinner", "--call", "maria=Ana",
        "--worlds", str(SHIPPED), "--library", str(tmp_path / "stories"),
    ])

    assert played["session"].characters["maria"].name == "Ana"
    played["session"].close()
