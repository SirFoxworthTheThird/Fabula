"""Recording a model's answers and playing them back.

The fixtures under tests/recordings are real models' prose; these tests
are about the machinery that keeps and replays it, and run on FakeLLM.
"""
import contextlib
import io

import pytest

from fabula.llm import FakeLLM
from fabula.loader import load_world
from fabula.playtest import DEFAULT_SCRIPT, main, playtest
from fabula.recording import Recording, Replay, read
from fabula.shelf import SHIPPED

ASHGROVE = SHIPPED / "ashgrove"


def _played(llm) -> str:
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        playtest(ASHGROVE, "the_dinner", DEFAULT_SCRIPT, llm=llm, workers=4)
    return out.getvalue()


@pytest.fixture
def recorded(tmp_path):
    path = tmp_path / "dinner.jsonl"
    recording = Recording(FakeLLM(), path, about={"world": "ashgrove", "script": DEFAULT_SCRIPT})
    transcript = _played(recording)
    recording.close()
    return path, transcript


def test_an_unchanged_engine_replays_every_call_exactly(recorded):
    path, transcript = recorded
    replay = Replay(path)

    assert _played(replay) == transcript
    assert replay.exact == replay.calls > 0
    assert replay.by_key == 0 and replay.unanswered == []


def test_a_reworded_prompt_still_gets_that_characters_answer(recorded):
    """A changed engine asks something never recorded; the answer is the
    next one the same key was given, so it is still that model's line in
    that character's mouth."""
    path, _ = recorded
    _, calls = read(path)
    replay = Replay(path)
    key = calls[0]["key"]

    reply = replay.complete(system="a reworded system prompt", prompt="?", key=key)

    assert reply == calls[0]["reply"]
    assert replay.by_key == 1


def test_a_key_never_recorded_is_counted_not_invented(recorded):
    path, _ = recorded
    replay = Replay(path)

    reply = replay.complete(system="s", prompt="p", key="somebody_new")

    assert replay.unanswered == ["somebody_new"]
    assert reply.startswith("(")  # the offline stand-in's placeholder
    assert "never recorded (somebody_new)" in replay.report()


def test_a_recording_holds_answers_and_nothing_it_was_told(recorded):
    """No prompts — they hold the whole world — and no field a credential
    or an endpoint could go in."""
    path, _ = recorded
    header, calls = read(path)

    assert set(header) == {"fabula_recording", "world", "script"}
    for call in calls:
        assert set(call) == {"key", "asked", "reply"}
    kept = path.read_text()
    for room in load_world(ASHGROVE).rooms.values():
        assert room.description.strip()[:60] not in kept


def test_recording_wants_a_real_model(tmp_path):
    with pytest.raises(SystemExit, match="--record needs --model"):
        main([str(ASHGROVE), "the_dinner", "--record", str(tmp_path / "x.jsonl")])


def test_replay_runs_the_recorded_script_from_the_command_line(recorded, capsys):
    path, transcript = recorded

    main([str(ASHGROVE), "the_dinner", "--replay", str(path), "--workers", "4"])

    printed = capsys.readouterr()
    assert printed.out == transcript
    assert "0 by key" in printed.err


def test_something_that_is_not_a_recording_is_refused(tmp_path):
    path = tmp_path / "x.jsonl"
    path.write_text('{"hello": 1}\n')
    with pytest.raises(ValueError, match="not a fabula recording"):
        Replay(path)
