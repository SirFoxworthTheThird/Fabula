"""The engine, run on prose a real model wrote.

Each file in tests/recordings is a scene played against a real model with
`fabula-playtest --record`, replayed here with no model at all. Replaying
fixed answers cannot catch a leak through a prompt — the model never reads
the prompt again — so that is not what these are for. They are for the
other half of the engine: everything deterministic that runs on what a
model sends back. The beat chooser parsing an id out of a sentence, the
guards deciding whether a line gave a secret away or played the player,
the repeat guard, `mentions_fact`, the readings each character files.
On FakeLLM all of that runs on "(a pause)", and the audit reports eight
mechanisms reached that never once produced anything.

To add one, play a scene against any model you have:

    fabula-playtest fabula/worlds/<world> <scene> --model <model> \\
        --record tests/recordings/<world>-<scene>.jsonl
"""
from __future__ import annotations

import contextlib
import io
from pathlib import Path

import pytest

from fabula.audit import Report, _watching
from fabula.llm import FakeLLM
from fabula.playtest import playtest
from fabula.recording import Replay
from fabula.shelf import SHIPPED

RECORDINGS = sorted((Path(__file__).parent / "recordings").glob("*.jsonl"))


def _play(llm, about: dict) -> tuple[str, Report]:
    report = Report()
    out = io.StringIO()
    with _watching(report), contextlib.redirect_stdout(out):
        playtest(
            SHIPPED / about["world"],
            about["scene"],
            list(about["script"]),
            llm=llm,
            interpret_beliefs=about.get("interpret", True),
            workers=4,
        )
    return out.getvalue(), report


@pytest.fixture(params=RECORDINGS, ids=lambda path: path.stem, scope="module")
def replayed(request):
    replay = Replay(request.param)
    transcript, report = _play(replay, replay.about)
    return replay, transcript, report


def test_there_is_real_prose_to_test_on():
    assert RECORDINGS, "tests/recordings is empty"


# How much of a session may go unanswered before the recording is testing
# too little to be worth the name. Not zero: a change to when a pressure
# fires moves which calls get made, and re-recording needs a model that a
# contributor may not have. Measured: fixing what a pressure's prose may
# say left two calls of twenty-nine without an answer.
UNANSWERED = 0.10


def test_the_engine_still_asks_what_the_model_was_asked(replayed):
    """Nearly every call is answered from the recording. A key that was
    never recorded is a call the engine has started making since; past a
    few of those the recording is testing less than it looks."""
    replay, _, _ = replayed
    assert len(replay.unanswered) <= UNANSWERED * replay.calls, (
        f"{replay.report()} — re-record with fabula-playtest --record"
    )


def test_real_prose_reaches_the_player(replayed):
    """The guards run on every line before it is shown. On real prose
    they must still let the room talk: a guard that silenced a real model
    would pass every FakeLLM test and leave the player alone."""
    _, transcript, _ = replayed
    tonight = transcript.split("=== what each character came away believing")[0]
    spoken = [line for line in tonight.splitlines() if ": " in line and "> " not in line]
    assert len(spoken) >= 3, transcript


def test_real_prose_makes_the_machinery_produce(replayed):
    """What FakeLLM can only reach, a real model's answers make produce:
    every mechanism that is reached-but-empty on the recording must also
    be reached-but-empty on the fake, and there must be fewer of them."""
    replay, _, real = replayed
    _, fake = _play(FakeLLM(), replay.about)

    assert set(real.reached_but_empty()) <= set(fake.reached_but_empty())
    assert len(real.reached_but_empty()) < len(fake.reached_but_empty())
