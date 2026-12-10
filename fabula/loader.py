"""Loads worlds, characters, and scenes from the plain-YAML authoring layout
described in spec §11:

    worlds/<name>/world.yaml
    worlds/<name>/characters/*.yaml
    worlds/<name>/scenes/*.yaml
"""
from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, Field

from fabula.models import Character, Pressure
from fabula.player import Player, rename_all
from fabula.world import (
    CLIENT_TEMPLATES,
    DEGRADED_TEMPLATES,
    DURATION_TEMPLATES,
    STOPWORDS,
    TIME_SKIP_TEMPLATES,
    TRANSMISSION_TEMPLATE,
    Fact,
    Item,
    Phrasing,
    Room,
    World,
)


class Scene(BaseModel):
    id: str
    world: str
    # What this scene is called and the one line that says why you would
    # play it. Both optional: a world written before this existed still
    # loads, and falls back to its id.
    title: str = ""
    premise: str = ""
    # The first thing the player reads: where they are, who they are in
    # it, and what they have walked into. Authored, so it is the same
    # every time and costs nothing, and addressed to them alone — which
    # is what lets it be written in the second person and mention what
    # only they would know. Empty is allowed; the scene then opens on the
    # room and whoever is standing in it.
    opening: str = ""
    mode: Literal["arc", "sandbox"] = "sandbox"
    cast: list[str]
    # Characters written for this world who are not in the room when it
    # opens, and who an authored pressure may bring on. Declared rather
    # than inferred from the pressures, so a typo in a pressure's actor
    # cannot quietly conjure somebody.
    may_arrive: list[str] = Field(default_factory=list)
    starting_positions: dict[str, str] = Field(default_factory=dict)
    start_time: datetime = datetime(2024, 1, 1, 19, 0, 0)
    turn_budget: int = 8
    max_consecutive_agent_turns: int = 4
    # What has to become true for the scene to be over. Same condition
    # vocabulary as a pressure trigger — one language for everything an
    # author declares about scene state. Empty means the scene just runs.
    end_condition: dict = Field(default_factory=dict)
    # Where the story goes from here. Each entry is `{scene: <id>, when:
    # <condition>}`, tried in order, first match winning; an entry with no
    # `when` is the fallback. Empty means the story ends here.
    #
    # This is what turns a menu of scenes into a story. Information
    # asymmetry is what makes the fiction trustworthy; it is not what
    # anybody plays for, and until this existed the engine could play a
    # scene and not a story.
    next: list[dict] = Field(default_factory=list)

    @property
    def name(self) -> str:
        return self.title or self.id.replace("_", " ")


def load_world(world_dir: Path, called: Renaming | None = None) -> World:
    data = _read(world_dir / "world.yaml", called)
    rooms = {
        room_id: Room(
            id=room_id,
            name=room_data["name"],
            description=room_data.get("description", ""),
            adjacent=room_data.get("adjacent", {}),
        )
        for room_id, room_data in data["rooms"].items()
    }
    facts = {
        fact_id: Fact(id=fact_id, keywords=fact_data.get("keywords", []))
        for fact_id, fact_data in (data.get("facts") or {}).items()
    }
    return World(
        id=data["id"],
        title=data.get("title", ""),
        blurb=data.get("blurb", ""),
        rooms=rooms,
        facts=facts,
        language=data.get("language", "en"),
        discover_rooms=bool(data.get("discover_rooms", False)),
        image=str(data.get("image") or ""),
        items={
            item_id: Item(id=item_id, **item_data)
            for item_id, item_data in (data.get("items") or {}).items()
        },
        phrasing=_phrasing(data.get("phrasing") or {}),
    )


def _phrasing(authored: dict) -> Phrasing:
    """Author's wording over the built-in English.

    Merged per key rather than replaced wholesale, so a world can restate
    one line without silently losing the rest to a partial block. A world
    in another language that leaves gaps is an authoring error, caught by
    the world guards in the test suite rather than at load — a half
    translated scene should fail review, not refuse to start.
    """
    return Phrasing(
        degraded={**DEGRADED_TEMPLATES, **(authored.get("degraded") or {})},
        duration={**DURATION_TEMPLATES, **(authored.get("duration") or {})},
        time_skip={**TIME_SKIP_TEMPLATES, **(authored.get("time_skip") or {})},
        transmission=authored.get("transmission") or TRANSMISSION_TEMPLATE,
        client={**CLIENT_TEMPLATES, **(authored.get("client") or {})},
        stopwords=frozenset(authored["stopwords"]) if authored.get("stopwords") else STOPWORDS,
    )


class Renaming(BaseModel):
    """Who the player asked to be called something else, and the names
    of everybody in the world, to tell an unambiguous first name or
    surname from one two people share."""

    pairs: list[tuple[str, str]]
    authored: list[str]

    def __call__(self, text: str) -> str:
        return rename_all(text, self.pairs, self.authored)


def _authored_cast(world_dir: Path) -> tuple[dict[str, str], str | None]:
    names: dict[str, str] = {}
    player_id = None
    for path in sorted((world_dir / "characters").glob("*.yaml")):
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        if "id" not in data:
            continue
        names[data["id"]] = str(data.get("name") or "")
        if data.get("is_user"):
            player_id = data["id"]
    return names, player_id


def renaming(world_dir: Path, player: Player | None) -> Renaming | None:
    """Everybody the player named, as authored name to given name."""
    if player is None:
        return None
    names, player_id = _authored_cast(world_dir)
    pairs = []
    if player.called and player_id and names.get(player_id):
        pairs.append((names[player_id], player.called))
    for character_id, given in player.names.items():
        if character_id != player_id and names.get(character_id):
            pairs.append((names[character_id], given))
    return Renaming(pairs=pairs, authored=list(names.values())) if pairs else None


def naming_complaint(world_dir: Path, player: Player | None) -> str | None:
    """Why these names cannot be used in this world, or None.

    The player's own complaint first; then the two that need the world:
    somebody who is not in it, and a name somebody else in it already
    has, which would put two of them in the room with nobody — the
    engine included — able to tell which one was meant.
    """
    if player is None:
        return None
    complaint = player.complaint()
    if complaint:
        return complaint
    names, player_id = _authored_cast(world_dir)
    unknown = [cid for cid in player.names if cid not in names]
    if unknown:
        return f"there is nobody called {unknown[0]} in this story"
    renamed = dict(player.names)
    if player.called and player_id:
        renamed[player_id] = player.called
    for character_id, given in renamed.items():
        clash = next(
            (cid for cid, name in names.items()
             if cid != character_id and cid not in renamed
             and name.strip().lower() == given.lower()),
            None,
        )
        if clash:
            return f"{given} is already somebody else in this story"
    return None


def _read(path: Path, called: Renaming | None = None) -> dict | list | None:
    """Authored YAML, with everybody called what the player called them.

    The substitution happens on the text, before it is parsed, because a
    name the author wrote is in prose the author wrote — personas, notes,
    pressure intents, room descriptions — and walking the parsed objects
    would mean knowing every field that might hold one. It can only
    rename: it adds nothing and removes nothing.
    """
    text = path.read_text(encoding="utf-8")
    if called:
        text = called(text)
    return yaml.safe_load(text)


def player_name(world_dir: Path) -> str:
    """What the author called the character the player is given."""
    for path in sorted((world_dir / "characters").glob("*.yaml")):
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
        if data.get("is_user"):
            return data.get("name", "")
    return ""


def load_pressures(world_dir: Path, called: Renaming | None = None) -> list[Pressure]:
    path = world_dir / "pressures.yaml"
    if not path.exists():
        return []
    return [Pressure(**entry) for entry in (_read(path, called) or [])]


def load_characters(
    world_dir: Path, called: Renaming | None = None
) -> dict[str, Character]:
    characters: dict[str, Character] = {}
    char_dir = world_dir / "characters"
    for path in sorted(char_dir.glob("*.yaml")):
        character = Character(**_read(path, called))
        characters[character.id] = character
    return characters


def load_scene(world_dir: Path, scene_name: str, called: Renaming | None = None) -> Scene:
    path = world_dir / "scenes" / f"{scene_name}.yaml"
    return Scene(**_read(path, called))


def load_scenario(
    world_dir: Path, scene_name: str, player: Player | None = None
) -> tuple[World, dict[str, Character], Scene]:
    """Load a world, its characters, and one named scene, applying the
    scene's starting-position overrides on top of each character's
    default `location_id`.

    A player who named their own character renames the authored one
    everywhere the author wrote it, so nobody in the room calls them
    something the screen does not.
    """
    called = renaming(world_dir, player)
    world = load_world(world_dir, called)
    characters = load_characters(world_dir, called)
    scene = load_scene(world_dir, scene_name, called)

    for character_id, location_id in scene.starting_positions.items():
        if character_id in characters:
            characters[character_id] = characters[character_id].model_copy(
                update={"location_id": location_id}
            )

    return world, characters, scene


def catalogue(worlds_root: Path, skipped: list[tuple[str, str]] | None = None) -> list[dict]:
    """The shelf: every world, and the scenes a story can start from.

    A scene named as somebody else's `next` is a chapter, not a story —
    starting cold in chapter three is how a menu of scenes reads, and
    people came here to play a story. Derived from what the author wrote
    rather than from a flag, so it cannot fall out of step with it.

    Reading YAML, not opening a scene: no store, no model, nothing
    durable. A world that fails to load is left out rather than taking
    the shelf down with it.
    """
    shelf = []
    for world_dir in sorted(p for p in worlds_root.iterdir() if (p / "world.yaml").is_file()):
        try:
            world = load_world(world_dir)
            characters = load_characters(world_dir)
            scenes = [
                load_scene(world_dir, path.stem)
                for path in sorted((world_dir / "scenes").glob("*.yaml"))
            ]
        except Exception as unreadable:
            # Left off the shelf rather than taking the shelf down with it
            # — but said, when the caller asked. An author whose world does
            # not appear needs the reason, not a guess.
            if skipped is not None:
                text = " ".join(str(unreadable).split()) or type(unreadable).__name__
                skipped.append((world_dir.name, text if len(text) <= 200 else text[:199] + "…"))
            continue
        continues = {
            entry["scene"] for scene in scenes for entry in scene.next if entry.get("scene")
        }
        shelf.append(
            {
                "id": world.id,
                "title": world.name,
                "blurb": world.blurb,
                "language": world.language,
                "scenes": [
                    {
                        "id": scene.id,
                        "title": scene.name,
                        "premise": scene.premise,
                        "opens": scene.id not in continues,
                        "you": next(
                            (
                                characters[cid].name
                                for cid in scene.cast
                                if cid in characters and characters[cid].is_user
                            ),
                            "",
                        ),
                        "with": [
                            characters[cid].name
                            for cid in scene.cast
                            if cid in characters and not characters[cid].is_user
                        ],
                        # The same people, by id, so a client can offer to
                        # call them something else. Only who is already in
                        # the scene: somebody who arrives later is not
                        # announced on the shelf.
                        "people": [
                            {"id": cid, "name": characters[cid].name}
                            for cid in scene.cast
                            if cid in characters and not characters[cid].is_user
                        ],
                    }
                    for scene in scenes
                ],
            }
        )
    return shelf
