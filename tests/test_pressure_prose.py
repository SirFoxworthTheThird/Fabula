"""A pressure's prose is held to the rules every other narration is.

Found by replaying a real 3B session: the mother calling from upstairs was
rendered as "Elena's voice climbs up the stairwell, 'I saw them in your
sewing kit yesterday!'" — the player, speaking, in a line she never said.
The narration the turn loop writes was already refused for that; the
prose a pressure renders went into the log unchecked.
"""
from fabula.llm import FakeLLM
from fabula.models import Pressure
from fabula.session import Session

from tests.conftest import ASHGROVE

COMES_THROUGH = Pressure(
    id="maria_comes_through",
    intent="Maria comes through to the kitchen, looking for company.",
    effect={"kind": "arrival", "actor": "maria", "location": "kitchen"},
)


def _dinner(reply: str) -> Session:
    return Session.open(
        ASHGROVE, "the_dinner", llm=FakeLLM(canned={"pressure:maria_comes_through": reply})
    )


MOTHER_CALLS = Pressure(
    id="mother_calls_from_upstairs",
    intent="Their mother calls down from upstairs, asking if anyone has seen her glasses.",
    effect={"kind": "narration", "location": "kitchen", "audibility": "building"},
)


def test_a_pressure_that_plays_the_player_does_not_fire():
    session = Session.open(
        ASHGROVE,
        "the_dinner",
        llm=FakeLLM(canned={
            "pressure:mother_calls_from_upstairs":
                "Elena's voice climbs the stairwell: 'I saw them in your sewing kit!'"
        }),
    )
    before = len(session.store.get_events(session.scene.id))

    assert session.director._fire(MOTHER_CALLS) is None
    assert len(session.store.get_events(session.scene.id)) == before


def test_a_pressure_that_says_the_secret_does_not_fire():
    session = Session.open(
        ASHGROVE,
        "the_dinner",
        llm=FakeLLM(canned={
            "pressure:mother_calls_from_upstairs": "Mother calls down about the music box."
        }),
    )

    assert session.director._fire(MOTHER_CALLS) is None


def test_an_arrival_that_breaks_the_rules_still_arrives_in_plain_words():
    """Somebody has to come through the door: an arrival that waited for
    prose a small model would not write would be somebody who never does."""
    session = _dinner("Maria storms into the kitchen, her eyes scanning for Elena.")

    event = session.director._fire(COMES_THROUGH)

    assert event is not None and event.kind == "arrival"
    assert event.content == "Maria comes in."


def test_a_pressure_that_keeps_to_the_room_fires():
    session = _dinner("Maria comes through from the study, letters still in her hand.")

    event = session.director._fire(COMES_THROUGH)

    assert event is not None and event.kind == "arrival"
    assert "letters still in her hand" in event.content
