"""Everything that has to be true of a world before anybody plays it.

These checks lived only in the test suite, parametrised over the four
worlds in the repo. That was fine while every world was written by hand
and reviewed by a person — and it stops being fine the moment a world
arrives from somewhere else: generated from a sentence, copied in from
another machine, edited by somebody who has never read the spec. A rule
that is only enforced when somebody remembers to run pytest is not
enforced.

So they live here, they return complaints rather than raising, and the
test suite is one caller among several. What each of them is for is in
the check itself; the two worth knowing up front:

* **No authored prose may name a fact.** Room descriptions, pressure
  intents, intention text and scene openings all reach the log as event
  content, and a keyword in any of them lets the subject be raised by
  scenery — satisfying `fact_spoken` when nobody has said anything. A
  scene opening is the sharpest case, because it is perceived in full
  before the story has a first line.

* **No persona may name a secret that is not its own.** Authored prose
  is the one place a leak can be written by hand: the projection cannot
  catch it, because it never passes through one.
"""
from __future__ import annotations

from pathlib import Path

from fabula.art import authored
from fabula.loader import load_characters, load_pressures, load_scene, load_world
from fabula.pressures import _KNOWN_TRIGGER_KEYS
from fabula.world import FILLER, _fold, mentions_fact


def words_in(text: str) -> set[str]:
    """The words of a phrase that carry meaning, folded and stripped of
    punctuation.

    Shared with the generator, and the reason it exists is a comma: a
    description ending "a kettle," put `kettle,` in the set and a
    keyword check against it quietly passed.

    Without the filler, because `mentions_fact` matches without it: "the
    key" is recognised wherever "key" is said, so it has to be judged as
    the one ordinary word it is.
    """
    folded = _fold(text or "")
    words = {word for word in "".join(
        c if c.isalnum() or c.isspace() else " " for c in folded
    ).split()}
    return (words - FILLER) or words


def _named_facts(condition: dict) -> list[str]:
    named: list[str] = []
    for key in ("fact_spoken", "fact_unspoken"):
        value = condition.get(key)
        named += [value] if isinstance(value, str) else list(value or [])
    return named


def _condition(condition: dict, about: str, world, characters) -> list[str]:
    """Everything wrong with one authored condition.

    The same vocabulary says when a pressure fires, when a scene is over
    and where the story goes next, so it is checked in one place for all
    three. An unrecognised key is the sharp one: `evaluate_trigger`
    raises on it rather than quietly passing, which is right at runtime
    and means an author who invents `after_turns` has written a world
    that ends the scene it is in with a traceback.
    """
    found: list[str] = []
    unknown = sorted(set(condition) - _KNOWN_TRIGGER_KEYS)
    if unknown:
        found.append(f"{about} on {', '.join(unknown)}, which is not something it can ask")
    for fact_id in _named_facts(condition):
        if fact_id not in world.facts:
            found.append(f"{about} on {fact_id}, which is not a fact")
    for key in ("character_at", "character_not_at"):
        for character_id, room in (condition.get(key) or {}).items():
            if character_id not in characters:
                found.append(f"{about} on {character_id}, who does not exist")
            elif room not in world.rooms:
                found.append(f"{about} on {character_id} being in {room}, which is not a room")
    return found


def complaints(world_dir: Path) -> list[str]:
    """Everything wrong with this world, in the order it was found.

    Empty means it is playable. Nothing here loads a model, opens a
    store or runs a scene: it is the authored files and the rules about
    them.
    """
    world_dir = Path(world_dir)
    try:
        world = load_world(world_dir)
        characters = load_characters(world_dir)
        pressures = load_pressures(world_dir)
        scenes = {
            path.stem: load_scene(world_dir, path.stem)
            for path in sorted((world_dir / "scenes").glob("*.yaml"))
        }
    except Exception as unreadable:
        return [f"the world does not load: {unreadable}"]

    found: list[str] = []

    def names(text: str) -> list[str]:
        return [f for f in world.facts if mentions_fact(world.facts[f], text or "")]

    # A fact is recognised in the log by keyword, so a keyword that is
    # ordinary scenery makes the story end on somebody saying where they
    # are. Measured: a generated world made "kitchen" the keyword of a
    # secret, in a world with a kitchen in it. Nothing about that is
    # visible by reading the world; it shows up as an arc ending on its
    # own first line.
    #
    # Judged against this world's own words rather than a list of common
    # ones, because the engine speaks no language of its own: what counts
    # is whether the phrase is already scenery *here*.
    scenery = {room_id: words_in(room.name) for room_id, room in world.rooms.items()}
    prose = set().union(
        *(words_in(room.description) for room in world.rooms.values())
    ) if world.rooms else set()
    for fact_id, fact in world.facts.items():
        for keyword in fact.keywords:
            said = words_in(keyword)
            for room_id, name in scenery.items():
                if said <= name or name <= said:
                    found.append(
                        f"{fact_id} is recognised by {keyword!r}, which is what {room_id} "
                        "is called — anybody saying where they are would raise it"
                    )
            if len(said) == 1 and said <= prose:
                found.append(
                    f"{fact_id} is recognised by {keyword!r}, which is already scenery "
                    "in this world"
                )

    if not scenes:
        found.append("there are no scenes to play")

    # Art an author pointed at and did not ship. Silent otherwise: the
    # service falls back to the drawn plate, so a broken path looks
    # exactly like a world that never had a picture, and the author is
    # left wondering why theirs is not showing. The rules are the
    # server's own, so what passes here is what will actually be served —
    # inside the world directory, and a type a browser can render.
    for named, about in [(world.image, "the world's cover")] + [
        (character.image, f"{character.id}'s picture") for character in characters.values()
    ]:
        if named and authored(world_dir, named) is None:
            found.append(
                f"{about} points at {named!r}, which is not an image inside this world"
            )

    # --- Prose that reaches the log ------------------------------------
    for room_id, room in world.rooms.items():
        for fact_id in names(room.description):
            found.append(f"room {room_id} describes itself with the words of {fact_id}")
    for pressure in pressures:
        for fact_id in names(pressure.intent):
            found.append(f"pressure {pressure.id} names {fact_id} in its intent")
    for character in characters.values():
        for intention in character.intentions:
            for fact_id in names(intention.description):
                found.append(f"{character.id}'s intention {intention.id} names {fact_id}")
        # A persona may name what its own character is protecting, and
        # nothing else: that is the difference between a character who
        # knows a secret and a character who has been handed one.
        for fact_id in names(character.persona):
            if fact_id not in character.protects:
                found.append(f"{character.id}'s persona names {fact_id}, which is not theirs")
    for scene in scenes.values():
        for fact_id in names(scene.opening):
            found.append(f"scene {scene.id} names {fact_id} in its opening")
    # An item is the one piece of authored prose that is *supposed* to
    # name a fact — that is what reading it is for — so the rule is the
    # same as a persona's: it may name the one it says it reveals, and
    # nothing else. An item carrying somebody else's secret hands it over
    # to whoever opens it, which is not what the author wrote it for.
    for item in world.items.values():
        for fact_id in names(item.text):
            if fact_id != item.reveals:
                found.append(f"item {item.id} reads out {fact_id}, which is not what it reveals")
        for fact_id in names(item.name):
            found.append(f"item {item.id} has {fact_id} in its name, where the room can read it")

    # --- References that have to resolve -------------------------------
    for item in world.items.values():
        if item.location_id not in world.rooms:
            found.append(f"item {item.id} is in {item.location_id}, which is not a room")
        if item.reveals is not None and item.reveals not in world.facts:
            # Nothing would break; it would just never be the thing that
            # ends an arc, silently, which is the worst kind of wrong.
            found.append(f"item {item.id} reveals {item.reveals}, which is not a fact")
        if not item.text.strip():
            found.append(f"item {item.id} has nothing to read")
    for character in characters.values():
        if character.location_id not in world.rooms:
            found.append(f"{character.id} starts in {character.location_id}, which is not a room")
        for fact_id in character.protects:
            if fact_id not in world.facts:
                found.append(f"{character.id} protects {fact_id}, which is not a fact")
        for intention in character.intentions:
            if intention.location_id not in world.rooms:
                found.append(f"{character.id}'s intention {intention.id} is in no room")
        # Somebody put under with nothing to wake them stays under for
        # the rest of the scene, perceiving nothing.
        asleep = [i for i in character.intentions if i.state == "asleep"]
        awake = [i for i in character.intentions if i.state == "awake"]
        for turning_in in asleep:
            if not any(w.ready_after_minutes > turning_in.ready_after_minutes for w in awake):
                found.append(f"{character.id} falls asleep and nothing wakes them")
        for goal in character.goals:
            # A goal about a fact that does not exist stays open forever
            # and raises nobody's bid, silently.
            if goal.about is not None and goal.about not in world.facts:
                found.append(f"{character.id}'s goal {goal.id} is about {goal.about}, which is not a fact")
        for toward in character.relationships:
            if toward not in characters:
                found.append(f"{character.id} has a relationship with {toward}, who does not exist")

    for pressure in pressures:
        effect = pressure.effect
        if effect.get("location") and effect["location"] not in world.rooms:
            found.append(f"pressure {pressure.id} fires in a room that does not exist")
        if effect.get("actor") and effect["actor"] not in characters:
            found.append(f"pressure {pressure.id} acts as somebody who does not exist")
        found += _condition(
            pressure.trigger, f"pressure {pressure.id} triggers", world, characters
        )

    # --- Scenes ---------------------------------------------------------
    for scene in scenes.values():
        players = [cid for cid in scene.cast if cid in characters and characters[cid].is_user]
        if len(players) != 1:
            found.append(f"scene {scene.id} has {len(players)} characters for the player to be")
        for cid in scene.cast:
            if cid not in characters:
                found.append(f"scene {scene.id} casts {cid}, who does not exist")
        for cid in scene.may_arrive:
            if cid not in characters:
                found.append(f"scene {scene.id} awaits {cid}, who does not exist")
        for cid in sorted(set(scene.cast) & set(scene.may_arrive)):
            found.append(f"scene {scene.id} both casts and awaits {cid}")
        for cid, room in scene.starting_positions.items():
            if cid not in characters or room not in world.rooms:
                found.append(f"scene {scene.id} starts {cid} in {room}")
        found += _condition(
            scene.end_condition, f"scene {scene.id} ends", world, characters
        )
        # An arrival pressure naming somebody outside the room can only
        # fire if the scene said they might turn up; otherwise it appends
        # an event with an actor nobody in the scene has heard of.
        for pressure in pressures:
            actor = pressure.effect.get("actor")
            if pressure.effect.get("kind") == "arrival" and actor and actor not in scene.cast:
                if actor not in scene.may_arrive:
                    found.append(
                        f"scene {scene.id}: pressure {pressure.id} lands {actor}, "
                        "who is neither cast nor awaited"
                    )
        # A story that leads somewhere that does not exist stops dead at
        # the seam, and nothing says so until a player gets there.
        for successor in scene.next:
            following = successor.get("scene")
            if following not in scenes:
                found.append(f"scene {scene.id} leads to {following}, which is not a scene")
            elif following == scene.id and not successor.get("when"):
                found.append(f"scene {scene.id} leads to itself unconditionally")
            found += _condition(
                successor.get("when") or {}, f"scene {scene.id} branches", world, characters
            )

    return found


def playable(world_dir: Path) -> bool:
    return not complaints(world_dir)
