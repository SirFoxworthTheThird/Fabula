"""What a turn's moments meant, asked once per character at its end.

Readings were one model call per remembered moment per character — more
than half of everything a turn cost, measured at 196 of 409 calls over
twelve lines in four worlds. Nothing inside a turn reads a reading back,
so they now wait for the turn to end and go out one per character: 76 of
289 over the same lines, and three lines of `ashgrove` at 300 ms a call
went from 7.3s to 3.9s.
"""
from fabula.interpret import _read_many, read_moments
from fabula.llm import FakeLLM
from fabula.models import Event, ProjectedEvent
from fabula.session import Session

from tests.conftest import ASHGROVE

from datetime import datetime, timezone


def _moment(seq: int, text: str) -> ProjectedEvent:
    event = Event(
        id=seq, seq=seq, scene_id="s", kind="utterance", actor_id="tomas",
        location_id="kitchen", content=text, story_time=datetime.now(timezone.utc),
    )
    return ProjectedEvent(event=event, perception="full", perceived_content=text)


LINES = [_moment(n, text) for n, text in enumerate(
    ["Pass the salt.", "Maria is in the study.", "Nobody touched it.", "Leave it, Elena."], start=1
)]


def _windows():
    # Two moments kept this turn, each with its run-up.
    return [LINES[:2], LINES[:4]]


class Answers(FakeLLM):
    def __init__(self, answer: str):
        super().__init__()
        self.answer = answer

    def complete(self, system, prompt, key=None):
        self.calls.append((system, prompt, key))
        return self.answer


def test_several_moments_are_one_question(scenario, store):
    world, characters, _ = scenario
    llm = Answers("1: Tomás is filling the silence.\n2: Tomás wants the subject dropped.")

    read = read_moments(characters["tomas"], _windows(), world, store, llm)

    assert read == ["Tomás is filling the silence.", "Tomás wants the subject dropped."]
    assert len(llm.calls) == 1
    _, prompt, key = llm.calls[0]
    assert key == "interpret:tomas"
    # Each line once, oldest first, with the moments marked.
    assert prompt.count("Pass the salt.") == 1
    assert "[1] Maria is in the study." in prompt
    assert "[2] Leave it, Elena." in prompt
    # No template to copy: a 3B shown "1: ..." wrote the dots back.
    assert "..." not in prompt


def test_several_answers_on_one_line_are_each_found(scenario, store):
    """How a 3B actually answered, recorded: all of them on one line."""
    world, characters, _ = scenario
    llm = Answers("1: Tomás hears the salt asked for. / 2: Tomás wants Elena to drop it.")

    read = read_moments(characters["tomas"], _windows(), world, store, llm)

    assert read == ["Tomás hears the salt asked for.", "Tomás wants Elena to drop it."]


def test_a_number_inside_a_sentence_is_not_a_new_answer(scenario, store):
    world, characters, _ = scenario
    llm = Answers("1. Tomás counts 2 cups and frowns.\n2. Tomás wants it dropped.")

    read = read_moments(characters["tomas"], _windows(), world, store, llm)

    assert read == ["Tomás counts 2 cups and frowns.", "Tomás wants it dropped."]


def test_one_moment_is_asked_exactly_as_it_always_was(scenario, store):
    world, characters, _ = scenario
    llm = Answers("Tomás wants the subject dropped.")

    read = read_moments(characters["tomas"], [LINES], world, store, llm)

    assert read == ["Tomás wants the subject dropped."]
    assert "In one sentence" in llm.calls[0][1]


def test_an_answer_out_of_order_or_bracketed_still_lands(scenario, store):
    world, characters, _ = scenario
    llm = Answers("[2] Tomás wants it dropped.\n[1] Tomás is making noise.")

    read = read_moments(characters["tomas"], _windows(), world, store, llm)

    assert read == ["Tomás is making noise.", "Tomás wants it dropped."]


def test_one_unnumbered_sentence_is_about_the_latest_moment(scenario):
    _, characters, _ = scenario
    llm = Answers("Tomás wants the subject dropped.")

    assert _read_many(characters["tomas"], _windows(), llm) == [
        "", "Tomás wants the subject dropped.",
    ]


def test_an_answer_that_cannot_be_read_keeps_every_echo(scenario):
    _, characters, _ = scenario
    llm = Answers("Well.\nHe is.\nThinking about it.")

    assert _read_many(characters["tomas"], _windows(), llm) == ["", ""]


def test_a_reading_that_invents_the_secret_is_thrown_away(scenario, store):
    """The same guard as ever, per moment: Maria cannot be reading the
    music box into lines that never mentioned it."""
    world, characters, _ = scenario
    llm = Answers("1: Maria is bored.\n2: Maria thinks this is about the music box.")

    read = read_moments(characters["maria"], _windows(), world, store, llm)

    assert read == ["Maria is bored.", ""]


def test_a_turn_asks_each_character_once():
    """Three lines in a kitchen with two people: one reading call per
    character per line, however many moments each of them kept."""
    llm = FakeLLM()
    session = Session.open(ASHGROVE, "the_dinner", llm=llm)
    for line in ("Tomás, you have been quiet.", "Say something.", "Please."):
        before = len(llm.calls)
        session.say(line)
        keys = [k for _, _, k in llm.calls[before:] if k and k.startswith("interpret:")]
        assert len(keys) == len(set(keys)), keys
    session.close()


def test_a_turn_thrown_away_takes_its_unread_moments_with_it():
    class Fails(FakeLLM):
        failing = False

        def complete(self, system, prompt, key=None):
            if self.failing and key and key.startswith("interpret:"):
                raise RuntimeError("the model went away")
            return super().complete(system, prompt, key)

    llm = Fails()
    session = Session.open(ASHGROVE, "the_dinner", llm=llm)
    llm.failing = True
    before = len(session.store.get_events(session.scene.id))
    try:
        session.say("Tomás, you have been quiet.")
    except Exception:
        pass

    assert len(session.store.get_events(session.scene.id)) == before
    assert session.director._unread == []


def test_the_transcript_copied_back_is_not_a_reading(scenario, store):
    """Recorded from a 3B: it numbers the moment it was shown as well as
    its reading of it, and repeats the lines in between. Repeating what
    was perceived is the echo, not a reading of it."""
    world, characters, _ = scenario
    llm = Answers(
        "- 1 Maria is in the study.\n[1] Maria thinks someone forgot something.\n\n"
        "- Nobody touched it.\n- 2 Leave it, Elena.\n[2] Maria thinks there is an unspoken rule."
    )

    read = read_moments(characters["maria"], _windows(), world, store, llm)

    assert read == ["Maria thinks someone forgot something.", "Maria thinks there is an unspoken rule."]


def test_a_copied_line_riding_inside_a_reading_is_cut_off(scenario, store):
    world, characters, _ = scenario
    llm = Answers(
        "[1] Maria thinks someone has seen to it. - Nobody touched it.\n"
        "2. - 2 Maria now thinks Elena forgot."
    )

    read = read_moments(characters["maria"], _windows(), world, store, llm)

    assert read == ["Maria thinks someone has seen to it.", "Maria now thinks Elena forgot."]


def test_the_moment_written_out_before_what_they_make_of_it_is_cut_off(scenario, store):
    # Recorded from a 3B: the prompt asks what Maria "makes of" each moment,
    # and it wrote the moment out first and then answered.
    world, characters, _ = scenario
    llm = Answers(
        "[1] I left it to Elena's care. Maria makes of it: Elena will overlook it again.\n"
        "[2] Maria rushes into the kitchen. Maria makes of it: Elena returned them carelessly."
    )

    read = read_moments(characters["maria"], _windows(), world, store, llm)

    assert read == ["Elena will overlook it again.", "Elena returned them carelessly."]


def test_an_unstopped_number_and_a_copied_moment_are_not_the_reading(scenario, store):
    # Recorded from a 3B in hartwell: "- 1" with no stop after it, which
    # is no answer mark, so the lines are taken in order — and one of them
    # opens with the moment it is reading, copied out word for word.
    world, characters, _ = scenario
    llm = Answers(
        "-1 Maria is in the study. Maria now thinks she is hiding.\n"
        "- 2 Maria now thinks the subject is closed."
    )

    read = read_moments(characters["maria"], _windows(), world, store, llm)

    assert read == ["Maria now thinks she is hiding.", "Maria now thinks the subject is closed."]
