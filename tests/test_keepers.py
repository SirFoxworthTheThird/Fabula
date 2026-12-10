"""A secret is kept from whoever is not in on it — not from the room.

It used to be kept from the room. Pressed on it, somebody deflected
whoever asked, so the player was always the one it was being kept from,
and "you are on the crew" was a story this engine could not tell. Now
three people who share a secret can say it to each other, and to the
player when the player is the fourth, and still cannot say it with
anybody else in earshot.

`hartwell` is the world written for it: you are in a bidding ring with
two dealers, and the widow it is being done to is standing next to you
when it opens. `nightfreight` is the same machinery the other way up,
and has to behave exactly as it did whenever you are in the room.
"""
from fabula.agents import _guarded_subjects
from fabula.bidding import withholding_bid
from fabula.llm import FakeLLM
from fabula.memory import among_keepers, keepers_of
from fabula.models import Event
from fabula.session import Session
from fabula.shelf import SHIPPED

HARTWELL = SHIPPED / "hartwell"
NIGHTFREIGHT = SHIPPED / "nightfreight"


def _open(world=HARTWELL, scene="lot_forty") -> Session:
    return Session.open(world, scene, llm=FakeLLM(), curtain=False)


def _walk(session: Session, who: str, room: str) -> None:
    session.store.append_event(
        session.director.build_event("arrival", who, room, f"{who} comes in.")
    )


def _say(session: Session, who: str, room: str, line: str, to=()) -> Event:
    return session.store.append_event(
        session.director.build_event("utterance", who, room, line, addressed_to=list(to))
    )


def _events(session: Session) -> list[Event]:
    return session.store.get_events(session.scene.id)


def _ended(session: Session) -> bool:
    return session.ended()


# --- who is in on it ---------------------------------------------------------


def test_the_ring_is_three_people_and_one_of_them_is_you():
    session = _open()

    keepers = {c.id for c in keepers_of("the_knockout", session.characters)}

    assert keepers == {"wren", "sol", "dilys"}
    assert session.user_character.id in keepers


def test_among_the_ring_with_nobody_else_listening():
    session = _open()
    _walk(session, "wren", "library")
    sol = session.characters["sol"]

    assert among_keepers("the_knockout", sol, session.characters, _events(session))

    _walk(session, "constance", "library")
    assert not among_keepers("the_knockout", sol, session.characters, _events(session))


# --- pressed on it -------------------------------------------------------------


def _asked(session: Session, room: str) -> Event:
    return _say(
        session, "wren", room, "Sol, are we still agreed not to bid on forty?", to=["sol"]
    )


def test_one_of_your_own_asking_is_not_being_pressed():
    session = _open()
    _walk(session, "wren", "library")
    asked = _asked(session, "library")

    bid = withholding_bid(
        session.characters["sol"], asked, "full", _events(session), session.world,
        session.characters,
    )

    assert bid is None, "he answers like anybody else would"


def test_the_same_question_with_her_in_the_doorway_is():
    session = _open()
    _walk(session, "wren", "library")
    _walk(session, "constance", "library")
    asked = _asked(session, "library")

    bid = withholding_bid(
        session.characters["sol"], asked, "full", _events(session), session.world,
        session.characters,
    )

    assert bid is not None


def test_in_nightfreight_the_crew_still_stonewall_you():
    """You are not in on it there, so nothing about this changes for you."""
    session = _open(NIGHTFREIGHT, "the_four_oclock")
    asked = _say(
        session, "ada", "gate_office", "Bram, what is the seal swap?", to=["bram"]
    )

    bid = withholding_bid(
        session.characters["bram"], asked, "full", _events(session), session.world,
        session.characters,
    )

    assert bid is not None


# --- what they are told --------------------------------------------------------


def _guard_line(session: Session, who: str) -> str:
    return _guarded_subjects(
        session.characters[who], session.director.contexts, _events(session)
    )


def test_a_keeper_knows_who_else_is_in_on_it_and_who_is_listening():
    session = _open()
    _walk(session, "wren", "library")

    among_us = _guard_line(session, "sol")
    assert "Dilys Marr and Wren Tolley are in on it with you." in among_us
    assert "Everyone here is in on it" in among_us

    _walk(session, "constance", "library")
    overheard = _guard_line(session, "sol")
    assert "Constance Hale is not in on it." in overheard
    assert "you turn the conversation" in overheard


def test_the_widow_is_told_about_her_own_secret_and_nothing_of_theirs():
    session = _open()

    hers = _guard_line(session, "constance")

    assert "the reserve" in hers
    assert "knockout" not in hers and "in on it with you" not in hers


# --- saying it -------------------------------------------------------------------


def test_the_ring_can_name_it_to_each_other():
    session = _open()
    _walk(session, "wren", "library")

    gives_away = session.director._gives_away(
        "sol", "We hold the knockout in here after the sale.", _events(session)
    )

    assert not gives_away


def test_but_not_with_her_standing_there():
    session = _open()
    _walk(session, "wren", "library")
    _walk(session, "constance", "library")

    gives_away = session.director._gives_away(
        "sol", "We hold the knockout in here after the sale.", _events(session)
    )

    assert gives_away


# --- when it is out --------------------------------------------------------------


def test_said_among_the_ring_it_is_not_out():
    session = _open()
    _walk(session, "wren", "library")
    _say(session, "sol", "library", "We hold the knockout in here after the sale.")

    assert not _ended(session), "nobody it was being kept from heard a word"


def test_said_where_she_can_hear_it_is():
    session = _open()
    _walk(session, "constance", "library")
    _say(session, "sol", "library", "We hold the knockout in here after the sale.")

    assert _ended(session)


def test_said_to_her_by_you_it_is():
    session = _open()
    _say(session, "wren", "hall", "They have agreed not to bid against each other on forty.")

    assert _ended(session), "she was standing next to you"


def test_in_nightfreight_the_crew_talking_in_the_cage_does_not_end_your_night():
    session = _open(NIGHTFREIGHT, "the_four_oclock")
    _walk(session, "bram", "cage")
    _say(session, "bram", "cage", "Forty-one is the one we swapped the seals on.")

    assert not _ended(session), "Ada is in the gate office and heard nothing"

    _walk(session, "ada", "cage")
    _say(session, "bram", "cage", "Forty-one is the one we swapped the seals on.")
    assert _ended(session)


# --- what the player is told they are keeping ------------------------------


def test_the_player_is_told_what_they_are_in_on():
    assert _open().keeping() == ["the knockout"]


def test_somebody_elses_secret_is_never_in_the_list():
    # Constance's reserve is hers. Bram's crew keeps the four o'clock from Ada.
    assert "the reserve" not in _open().keeping()
    assert _open(NIGHTFREIGHT, "the_four_oclock").keeping() == []


def test_the_browser_is_handed_it_with_the_room(tmp_path):
    import shutil

    from fastapi.testclient import TestClient

    from fabula.api import create_app

    worlds = tmp_path / "worlds"
    shutil.copytree(HARTWELL, worlds / "hartwell")
    shutil.copytree(NIGHTFREIGHT, worlds / "nightfreight")
    client = TestClient(create_app(
        worlds, llm=FakeLLM(),
        library_root=tmp_path / "stories", settings_path=tmp_path / "settings.json",
    ))

    ring = client.post("/sessions", json={"world": "hartwell", "scene": "lot_forty"}).json()
    mark = client.post("/sessions", json={"world": "nightfreight", "scene": "the_four_oclock"}).json()

    assert ring["keeping"] == ["the knockout"]
    assert mark["keeping"] == []


# --- reading a run ---------------------------------------------------------


def test_a_playtest_says_where_the_scene_was_over(capsys):
    """A transcript used to run on past its own ending without a word, and
    reading one is how this world was checked — a missed ending and an
    ending that never came looked exactly the same. Two lines with the
    ring alone, then she comes through, and then it is said in front of
    her: the marker falls after the last line and nowhere before."""
    from fabula.playtest import playtest

    script = [
        "/go library", "Is the knockout still on?", "Who takes forty?",
        "And the drawing after?", "What about the knockout?",
    ]
    playtest(HARTWELL, "lot_forty", script, llm=FakeLLM(), show_beliefs=False)

    out = capsys.readouterr().out
    assert out.count("the scene is over here") == 1
    assert out.index("What about the knockout?") < out.index("the scene is over here")


def test_on_a_real_models_prose_it_ends_where_she_hears_it(capsys):
    """Recorded on a local 3B. Wren says "agreed not to bid" in the library
    with only the ring there, and the scene goes on; the widow walks in;
    Wren names the knockout in front of her, and it is over on that line."""
    from pathlib import Path

    from fabula.playtest import playtest
    from fabula.recording import Replay

    replay = Replay(Path(__file__).parent / "recordings" / "hartwell-lot_forty.jsonl")
    playtest(HARTWELL, "lot_forty", list(replay.about["script"]), llm=replay,
             show_beliefs=False, workers=4)

    out = capsys.readouterr().out
    over = out.index("the scene is over here")
    assert out.index("agreed not to bid against each other") < out.index("Mrs Hale walks into")
    assert out.index("What happens at the knockout after?") < over < out.index("> /wait")
