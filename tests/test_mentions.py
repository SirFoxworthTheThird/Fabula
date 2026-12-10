"""Recognising a fact when somebody says it the way people say things.

`mentions_fact` is what nearly everything about a secret turns on: the
guard that stops a character handing theirs over, the pressures that fire
when it is said, the scenes that end on it, who the reveal says learned
what. It used to be a substring search for the authored phrase, so it
missed the same fact said with the words in another order or another
tense ("they swapped the seals" against "the seal swap"), and it found
facts inside other words ("the planet" for "the plane").

Every line below is written against a shipped world's real keywords, so
a change to the matcher is measured on the facts the app actually plays.
"""
import pytest

from fabula.loader import load_world
from fabula.world import Fact, mentions_fact
from fabula.shelf import SHIPPED

WORLDS = SHIPPED


def _fact(world: str, fact_id: str) -> Fact:
    return load_world(WORLDS / world).facts[fact_id]


# Said, in words the author did not write down.
SAID = [
    ("nightfreight", "the_seal_swap", "They swapped the seals on trailer nine."),
    ("nightfreight", "the_seal_swap", "Who swaps a seal at three in the morning?"),
    ("nightfreight", "the_seal_swap", "The seals were swapped before you got here."),
    ("nightfreight", "the_seal_swap", "That seal-swap was never on the manifest."),
    ("stillwater", "the_weeping_joint", "The joint weeps every time it rains."),
    ("stillwater", "the_weeping_joint", "That joint has been weeping since March."),
    ("stillwater", "the_weeping_joint", "There's seepage again in the gallery."),
    ("ashgrove", "music_box", "Where did the music-box go?"),
    ("ashgrove", "music_box", "She kept two music boxes on the shelf."),
    ("ashgrove", "music_box", "That box, the music one, it was hers."),
    ("winterlight", "the_fuel", "Somebody has been at the reserve tanks."),
    ("winterlight", "the_fuel", "The tank in reserve is lighter than it should be."),
    ("winterlight", "the_fuel", "I checked the log for the fuel twice."),
    ("winterlight", "the_flight", "There are no flights until the ice breaks."),
    ("winterlight", "the_flight", "When the planes come back, I'm going."),
    ("ardenhall", "the_seventh_file", "The file was sealed before I arrived."),
    ("ardenhall", "the_seventh_file", "Nobody will say what happened, at Marlow."),
    ("vilamar", "o_barco", "Ele vendeu o barco ao primo."),
    ("vilamar", "o_barco", "Ninguém volta a pôr os pés no barco."),
    ("vilamar", "o_barco", "O barco foi vendido em março."),
]

# Not said, though a careless matcher would think so.
NOT_SAID = [
    ("winterlight", "the_flight", "The planet looks very small from here."),
    ("winterlight", "the_flight", "She is a flighty sort of person."),
    ("winterlight", "the_fuel", "Reserve your judgement. The water tank is fine."),
    ("nightfreight", "the_seal_swap", "Check the seal. Then swap shifts with Dev."),
    ("nightfreight", "the_seal_swap", "The seal on the door is new, and later we can swap stories about the old one."),
    ("stillwater", "the_weeping_joint", "Nobody was weeping. The joint account is closed."),
    ("ashgrove", "music_box", "Put the box down and turn the music off — it is past midnight, honestly."),
]

# What order-free matching costs, kept here so that it is a decision and
# not a surprise. The keyword's words are close together in one sentence,
# in the wrong order and the wrong sense; nothing short of understanding
# the sentence tells this apart from "the file, the seventh one".
FOUND_THOUGH_NOT_SAID = [
    ("ardenhall", "the_seventh_file", "File it under seventh-year business."),
]


@pytest.mark.parametrize("world, fact_id, line", SAID)
def test_a_fact_said_another_way_is_recognised(world, fact_id, line):
    assert mentions_fact(_fact(world, fact_id), line)


@pytest.mark.parametrize("world, fact_id, line", NOT_SAID)
def test_a_fact_is_not_found_where_it_was_not_said(world, fact_id, line):
    assert not mentions_fact(_fact(world, fact_id), line)


@pytest.mark.parametrize("world, fact_id, line", FOUND_THOUGH_NOT_SAID)
def test_the_known_price_of_word_order_not_mattering(world, fact_id, line):
    assert mentions_fact(_fact(world, fact_id), line)


def test_the_authored_phrases_still_match_themselves():
    """Whatever the matcher becomes, every keyword written in a shipped
    world names its own fact — said plainly, in a sentence, in any case."""
    for world_dir in sorted(p for p in WORLDS.iterdir() if (p / "world.yaml").exists()):
        for fact in load_world(world_dir).facts.values():
            for keyword in fact.keywords:
                assert mentions_fact(fact, f"And then — {keyword.upper()}! — she left."), keyword


def test_a_keyword_with_one_word_in_it_still_matches_on_its_own():
    fact = Fact(id="the_box", keywords=["winfly"])
    assert mentions_fact(fact, "Winfly is in three weeks.")
    assert not mentions_fact(fact, "We fly in three weeks.")


def test_accents_and_case_do_not_matter():
    fact = Fact(id="licence", keywords=["a licença"])
    assert mentions_fact(fact, "Perdeu A LICENCA no inverno.")


def test_a_keyword_is_judged_as_scenery_by_the_words_it_is_matched_on():
    """"the key" is matched wherever "key" is said, so in a room with a key
    hanging by the door it is scenery, and the generator must refuse it —
    which counting "the" as one of its words used to let through."""
    from fabula.invent import _distinctive

    rooms = {"hall": {"name": "the hall", "description": "A key hangs by the door."}}
    assert not _distinctive("the key", rooms)
    assert _distinctive("the second key", rooms)
