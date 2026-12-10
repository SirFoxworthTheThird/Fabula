"""A turn reaches the player a line at a time, as each line exists.

It used to arrive whole, when the turn was over: the first answer sat
unseen while everybody else had their go, the room filed what it made of
it all, and the clock moved elsewhere. Measured across four worlds at
300 ms a call, the first line existed at 0.5s and was shown at 1.6s.

What these hold is the shape of the fix as much as its speed. Nothing is
handed over before it is an event, so nothing reaches the player that a
check has not passed — this is not token streaming. What is handed over
is exactly what the projection says the player perceived, so the stream
never disagrees with a reconnect. And a turn that fails takes back
whatever of it was already shown.
"""
import asyncio
import threading
import time
from datetime import datetime

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from fabula.api import create_app
from fabula.llm import FakeLLM, ModelUnavailable
from fabula.service import LiveSession
from fabula.session import Session
from fabula.wire import Retake, StreamEvent

from tests.conftest import ASHGROVE


class Counted(FakeLLM):
    """A fake that knows how many questions it has been asked, and can be
    slowed down or made to stop answering."""

    def __init__(self, delay: float = 0.0, answers: int | None = None):
        super().__init__()
        self.asked = 0
        self.delay = delay
        self.answers = answers
        self._lock = threading.Lock()

    def complete(self, system: str, prompt: str, key: str | None = None) -> str:
        with self._lock:
            self.asked += 1
            spent = self.answers is not None and self.asked > self.answers
        if spent:
            raise ModelUnavailable("the provider stopped answering")
        if self.delay:
            time.sleep(self.delay)
        return super().complete(system, prompt, key)


def _seen(projected) -> tuple:
    return projected.event.seq, projected.perceived_content, projected.perception


# --- The session hands each thing over as it happens ------------------------


def test_what_is_handed_over_is_what_the_turn_returns():
    session = Session.open(ASHGROVE, "the_dinner", llm=FakeLLM())
    handed = []
    session.follow(handed.append)

    returned = session.say("Tomás, you have been quiet all evening.")

    assert [_seen(p) for p in handed] == [_seen(p) for p in returned]


def test_the_first_answer_is_handed_over_before_the_turn_is_done_asking():
    llm = Counted()
    session = Session.open(ASHGROVE, "the_dinner", llm=llm)
    me = session.user_character.id
    asked_when_handed = []
    session.follow(
        lambda p: asked_when_handed.append(llm.asked) if p.event.actor_id != me else None
    )
    before = llm.asked

    session.say("Tomás, you have been quiet all evening.")

    assert asked_when_handed, "somebody answered"
    assert asked_when_handed[0] < llm.asked, "and it was shown before the turn finished asking"
    assert asked_when_handed[0] > before


def test_nothing_the_player_did_not_perceive_is_handed_over():
    """The same projection as everything else — so what happens in a room
    the player is not in never reaches them, early or late."""
    session = Session.open(ASHGROVE, "the_dinner", llm=FakeLLM())
    handed = []
    session.follow(handed.append)

    for line in ("Good evening.", "Where is Maria?", "I am not leaving until somebody tells me."):
        session.say(line)
    session.wait(lambda _minutes: True)

    everything = {_seen(p) for p in session.perceived_so_far()}
    assert handed and all(_seen(p) in everything for p in handed)
    happened = {e.seq for e in session.store.get_events(session.scene.id)}
    assert {p.event.seq for p in handed} < happened, "some of it happened elsewhere"


def test_another_scene_in_the_same_file_is_not_this_sessions_to_report():
    session = Session.open(ASHGROVE, "the_dinner", llm=FakeLLM())
    handed = []
    session.follow(handed.append)

    session.store.append_event(
        session.director.build_event(
            "utterance", session.user_character.id, session.here(), "Hello."
        ).model_copy(update={"scene_id": "somewhere_else"})
    )

    assert handed == []


def test_letting_go_stops_it():
    session = Session.open(ASHGROVE, "the_dinner", llm=FakeLLM())
    handed = []
    session.follow(handed.append)
    session.follow(None)

    session.say("Good evening.")

    assert handed == [] and session.store.on_append is None


# --- The stream sends it, and takes it back when the turn fails -------------


def _frame(seq: int, content: str) -> StreamEvent:
    return StreamEvent(
        seq=seq, kind="utterance", speaker="tomas", speaker_name="Tomás",
        location="kitchen", location_name="Kitchen", visibility="full", content=content,
        story_time=datetime(2024, 11, 3, 19, 0), detail_level="full",
    )


class _Listening:
    """A live session with somebody listening, outside any event loop —
    so what it sends lands on the queue directly."""

    def __init__(self):
        self.entry = LiveSession(Session.open(ASHGROVE, "the_dinner", llm=FakeLLM()))
        self.queue: asyncio.Queue = asyncio.Queue()
        self.entry.subscribers.append(self.queue)

    def sent(self) -> list:
        out = []
        while not self.queue.empty():
            out.append(self.queue.get_nowait())
        return out


def test_what_went_out_early_is_not_sent_twice():
    listening = _Listening()
    listening.entry.shown = {1: _frame(1, "Hello."), 2: _frame(2, "Yes?")}

    listening.entry.finish([_frame(1, "Hello."), _frame(2, "Yes?"), _frame(3, "Well.")])

    assert listening.sent() == [_frame(3, "Well.")]


def test_something_shown_that_has_since_changed_is_taken_back_and_sent_again():
    listening = _Listening()
    listening.entry.shown = {
        1: _frame(1, "Hello."), 2: _frame(2, "a door, somewhere"), 3: _frame(3, "Yes?"),
    }

    listening.entry.finish([_frame(1, "Hello."), _frame(2, "Maria closes the study door.")])

    assert listening.sent() == [
        Retake(from_seq=2),
        _frame(2, "Maria closes the study door."),
        _frame(3, "Yes?"),
    ]


def test_a_failed_action_takes_back_what_it_showed_and_only_then():
    listening = _Listening()
    listening.entry.withdraw(5)
    assert listening.sent() == [], "nothing went out, so there is nothing to take back"

    listening.entry.shown = {5: _frame(5, "Hello.")}
    listening.entry.withdraw(5)

    assert listening.sent() == [Retake(from_seq=5)]
    assert listening.entry.shown == {}


def _live(llm) -> tuple:
    app = create_app(worlds_root=ASHGROVE.parent, llm=llm)
    client = TestClient(app)
    client.__enter__()
    session_id = client.post(
        "/sessions", json={"world": "ashgrove", "scene": "the_dinner"}
    ).json()["session_id"]
    return client, app.state.service, session_id


def _act_while_listening(service, session_id, operation):
    """Run an action the way a route does, with somebody on the stream,
    and note which frames arrived before the action had handed back."""

    async def run():
        entry = service.get_live(session_id)
        entry.loop = asyncio.get_running_loop()
        queue: asyncio.Queue = asyncio.Queue()
        entry.subscribers.append(queue)
        arrived: list = []
        done = asyncio.Event()

        async def listen():
            while True:
                frame = await queue.get()
                arrived.append((frame, done.is_set()))

        listener = asyncio.create_task(listen())
        failure = None
        try:
            returned = await service.act(session_id, operation)
        except HTTPException as raised:
            returned, failure = [], raised
        done.set()
        await asyncio.sleep(0.05)
        listener.cancel()
        entry.subscribers.remove(queue)
        return arrived, returned, failure

    return asyncio.run(run())


def test_lines_reach_the_stream_while_the_turn_is_still_running():
    client, service, session_id = _live(Counted(delay=0.02))
    try:
        arrived, returned, failure = _act_while_listening(
            service, session_id, lambda s: s.say("Tomás, you have been quiet all evening.")
        )
    finally:
        client.__exit__(None, None, None)

    assert failure is None
    early = [frame for frame, after in arrived if not after]
    assert len(early) > 1, "more than the player's own line arrived before the turn was over"
    seqs = [frame.seq for frame, _ in arrived]
    assert len(seqs) == len(set(seqs)), "and nothing arrived twice"
    assert sorted(seqs) == sorted(e.seq for e in returned)


def test_a_turn_that_fails_takes_back_what_it_already_showed():
    llm = Counted()
    client, service, session_id = _live(llm)
    try:
        start = service.get_live(session_id).session.store.next_seq("the_dinner")
        llm.answers = llm.asked + 3  # enough for somebody to answer, not to finish
        arrived, _, failure = _act_while_listening(
            service, session_id, lambda s: s.say("Tomás, you have been quiet all evening.")
        )
        after = service.get_live(session_id).session.store.next_seq("the_dinner")
    finally:
        client.__exit__(None, None, None)

    assert failure is not None and failure.status_code == 502
    frames = [frame for frame, _ in arrived]
    assert any(isinstance(f, StreamEvent) for f in frames), "something went out early"
    assert frames[-1] == Retake(from_seq=start), "and was taken back, last"
    assert after == start, "because it never happened"


def test_a_retake_clears_the_old_lines_before_the_new_ones_arrive():
    client, service, session_id = _live(Counted(delay=0.01))
    try:
        client.post(f"/sessions/{session_id}/say", json={"text": "Good evening."})
        entry = service.get_live(session_id)

        async def run():
            entry.loop = asyncio.get_running_loop()
            queue: asyncio.Queue = asyncio.Queue()
            entry.subscribers.append(queue)
            from fabula.routes.play import regenerate
            await regenerate(session_id, service)
            await asyncio.sleep(0.05)
            entry.subscribers.remove(queue)
            out = []
            while not queue.empty():
                out.append(queue.get_nowait())
            return out

        frames = asyncio.run(run())
    finally:
        client.__exit__(None, None, None)

    assert isinstance(frames[0], Retake)
    assert any(isinstance(f, StreamEvent) for f in frames[1:])
    assert not any(isinstance(f, Retake) for f in frames[1:])


@pytest.mark.parametrize("scene", ["the_dinner", "the_reckoning"])
def test_the_stream_and_a_reconnect_tell_the_same_story(scene):
    """Whatever went out a line at a time is what catching up would show."""
    client, service, session_id = _live(FakeLLM())
    try:
        arrived = []
        for line in ("Good evening.", "Where is everybody?", "Tell me about the box."):
            got, _, _ = _act_while_listening(service, session_id, lambda s, l=line: s.say(l))
            arrived.extend(frame for frame, _ in got)
        caught_up = client.get(f"/sessions/{session_id}/events").json()
    finally:
        client.__exit__(None, None, None)

    shown: dict[int, StreamEvent] = {}
    for frame in arrived:
        if isinstance(frame, Retake):
            shown = {seq: f for seq, f in shown.items() if seq < frame.from_seq}
        else:
            shown[frame.seq] = frame
    turns = {seq: frame for seq, frame in shown.items()}
    reconnect = {e["seq"]: StreamEvent(**e) for e in caught_up if e["seq"] in turns}
    assert turns == reconnect
