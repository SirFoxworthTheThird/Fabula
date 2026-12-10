"""The ordinary path reaches every mechanism the engine has.

Three times a piece of machinery worked, had tests, and was reached by
nothing a player could do: off-screen life with no trigger, items with
no button, an event kind nothing built. Correctness tests cannot see
that, because each piece is correct. This plays the whole shelf as a
player would and fails if anything goes unreached — which is the test
that would have caught all three.

Eight seconds, every push. The audit itself is `fabula-audit`.
"""
import pytest

from fabula import director, situations
from fabula.audit import KNOWN_UNREACHABLE_BEATS, audit
from fabula.beats import LABELS
from fabula.shelf import shipped_worlds


@pytest.fixture(scope="module")
def report():
    return audit(shipped_worlds(), lines=12)


def test_nothing_a_player_can_do_fails_to_reach_a_mechanism(report):
    assert report.never_reached() == [], (
        "built, tested, and unreachable from play: " + ", ".join(report.never_reached())
    )


def test_every_beat_is_offered_except_the_ones_that_cannot_be(report):
    """Three are unreachable on purpose, and written down in CLAUDE.md.
    A fourth would be a new hole, not a known one."""
    unused = {beat for beat in LABELS if not report.beats[beat]}
    assert unused == KNOWN_UNREACHABLE_BEATS, f"newly unreachable: {unused - KNOWN_UNREACHABLE_BEATS}"


def test_every_shipped_scene_plays_through(report):
    assert report.broken == []


def test_reached_and_produced_are_kept_apart(report):
    """The mistake that made the first audit noise: under a fake model,
    the director asks for a beat id hundreds of times and never gets one.
    That is reached-and-empty, not unreached."""
    assert report.reached["director.pick_beat"] > 0
    assert "director.pick_beat" in report.reached_but_empty()
    assert "director.pick_beat" not in report.never_reached()


def test_the_audit_puts_back_everything_it_touched():
    """It runs inside the suite. A wrapper left in place would change what
    every later test sees."""
    before = (director.Director._steps_out, director.available_beats, situations.lull)

    audit([next(iter(shipped_worlds()))], lines=2, open_ended=(False,))

    assert (director.Director._steps_out, director.available_beats, situations.lull) == before
