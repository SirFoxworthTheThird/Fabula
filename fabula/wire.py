"""What goes over the wire: requests, scene state, and the POV stream.

The native protocol is a POV, not a transcript. Every event on the wire
has already been through the world model: it carries the requesting
character's *perceived* content and states its own visibility. An event
that character could not perceive is not sent-and-flagged for a client
to hide — it never enters the stream at all, which is the only version
of this that survives a careless client.

Shapes only. Nothing here touches a session's state; `fabula.service`
does that, and `fabula.routes` is where requests arrive.
"""
from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from fabula.concurrency import DEFAULT_WORKERS
from fabula.models import ProjectedEvent
from fabula.session import Session


class StreamEvent(BaseModel):
    """One scene event as one character perceived it."""

    seq: int
    kind: str
    speaker: str | None
    speaker_name: str | None
    location: str
    location_name: str
    visibility: Literal["full", "degraded"]
    content: str
    story_time: datetime
    detail_level: str
    # The scene's own first words, addressed to this character. Not
    # something that happened in the room, so a client should not render
    # it as though somebody did it.
    opening: bool = False


class Named(BaseModel):
    id: str
    name: str


class SceneState(BaseModel):
    session_id: str
    # Which world this is, so a client can ask for its art. Not a
    # disclosure: it is the directory the player picked off the shelf.
    world: str
    scene: str
    mode: str
    character: str
    character_name: str
    location: str
    location_name: str
    # Only who this character can see is here with them — never where the
    # rest of the cast is.
    present: list[Named]
    rooms: list[Named]
    # Whether somewhere not on that list can be walked into. A school has
    # corridors nobody wrote down; a two-room house has no library.
    can_discover: bool = False
    # What is in this room to be read. Names only: what an item *says* is
    # private to whoever opens it, and a client that was handed the text
    # with the room state would have been handed it before anybody read
    # anything.
    things: list[Named] = Field(default_factory=list)
    # What the player's own character is in on, by its first keyword. Only
    # ever theirs: a secret somebody else protects is never in this list.
    keeping: list[str] = Field(default_factory=list)
    story_time: datetime
    cast: list[str]
    pending_skip_minutes: int | None
    # Whether the scene has reached its declared end condition.
    ended: bool
    # The standing note the player gave the director, if any.
    steering: str = ""
    # The scene the story goes to from here, given what happened in this
    # one. None means the story ends here — and always, when the story is
    # being played open-ended, because there are no seams to cross.
    next_scene: str | None
    open_ended: bool = False


class MissedOut(BaseModel):
    location: str
    speaker: str | None
    content: str


class HalfHeardOut(BaseModel):
    heard: str
    truth: str


class RegardOut(BaseModel):
    who: str
    toward: str
    trust: float
    started: float


class RevealOut(BaseModel):
    """Deliberately omniscient, and only produced on request."""

    character: str
    missed: list[MissedOut]
    half_heard: list[HalfHeardOut]
    knowledge: dict[str, dict[str, bool]]
    # Only the regard that moved during the scene, and never the player's
    # own — how they feel is not the engine's to report back to them.
    regard: list[RegardOut]
    text: str


class StoryOut(BaseModel):
    """A story in the library, as a card to show without opening it."""

    id: str
    title: str
    world: str
    scene: str
    character: str = ""
    open_ended: bool = False
    created_at: datetime
    played_at: datetime
    turns: int


class NewCharacter(BaseModel):
    """Who the player is playing, when it is somebody they made."""

    model_config = ConfigDict(extra="forbid")

    name: str = ""
    # Asked for as what anyone can see, because it becomes something the
    # room perceives — a private truth put here would be handed to
    # everybody standing there.
    look: str = ""


class NewWorld(BaseModel):
    """A story somebody thought of, rather than one from the shelf."""

    model_config = ConfigDict(extra="forbid")

    premise: str
    character: "NewCharacter | None" = None
    open_ended: bool = False


class NewStory(BaseModel):
    world: str
    scene: str
    title: str | None = None
    character: NewCharacter | None = None
    # Everybody else the player wants called something else: character id
    # to name. Ids are the world's, and a name that clashes with somebody
    # already in it is refused rather than guessed at.
    names: dict[str, str] = Field(default_factory=dict, max_length=12)
    # Played to stay in rather than to finish: no ending is reported, no
    # seam is crossed, and the engine writes what happens next once the
    # authored complications are spent.
    open_ended: bool = False


class NewSettings(BaseModel):
    """Deliberately closed: an unknown field is refused rather than
    stored, so no client can talk this into keeping a credential."""

    model_config = ConfigDict(extra="forbid", protected_namespaces=())

    model: str = ""
    api_base: str = ""
    # A second, cheaper model for the calls nobody reads.
    fast_model: str = ""
    fast_api_base: str = ""
    interpret: bool = True
    direct: bool = True
    workers: int = DEFAULT_WORKERS
    # Who you usually are. A suggestion for the box, never the story's
    # own copy of who you played.
    player_name: str = ""
    player_look: str = ""


class NewSession(BaseModel):
    world: str
    scene: str


class Say(BaseModel):
    text: str


class Read(BaseModel):
    """Which of the things in this room to open. A name, resolved against
    what is actually here — never a path and never an id from anywhere
    else, so a client cannot read something in another room."""

    name: str


class Steer(BaseModel):
    """What the player wants out of this story, said to the director."""

    note: str = ""


class Rewind(BaseModel):
    """Take the scene back to just after this event."""

    seq: int


class Move(BaseModel):
    # A room on the map by id, or — in a world that lets the map grow —
    # the name of somewhere nobody wrote yet, as the player typed it.
    room: str = Field(min_length=1, max_length=60)


class Wait(BaseModel):
    consent: bool = False


class Working(BaseModel):
    """Which agent is being asked something, right now.

    A key and a name, and deliberately nowhere to put a sentence: what a
    character is *writing* has not been checked yet, and half of what
    this engine checks after the fact exists to stop particular words
    reaching the player. See `fabula.llm.Watched`.
    """

    who: str = ""
    name: str = ""


class Trouble(BaseModel):
    """Something went wrong where nobody was waiting on a reply.

    Every other failure in this service answers whoever caused it: a turn
    that cannot reach the model is a 502 on the line that asked for it.
    An opening is the exception — it runs after its response has already
    gone — so without this it would be a room that quietly never says
    anything, which reads as the engine being slow rather than as the
    model being unreachable.
    """

    detail: str


class Settled(BaseModel):
    """Background work has stopped.

    `Working` says who is being asked; nothing ever said when the asking
    was over, and nothing needed to — every turn was somebody's request
    and ended when its response did. An opening has no response to end
    on, so without this the room finishes taking its turn and the client
    is still showing that it is thinking.
    """


class Retake(BaseModel):
    """Sent on its own SSE event type when a take is played again: drop
    everything from `from_seq` onward, then render what follows. A
    separate frame rather than a field, because a retake can legitimately
    produce no perceived events at all and the client still has to
    truncate."""

    from_seq: int


def to_stream_events(session: Session, perceived: list[ProjectedEvent]) -> list[StreamEvent]:
    out = []
    for projected in perceived:
        event = projected.event
        speaker = session.characters.get(event.actor_id) if event.actor_id else None
        out.append(
            StreamEvent(
                seq=event.seq,
                kind=event.kind,
                speaker=event.actor_id,
                speaker_name=speaker.name if speaker else None,
                location=event.location_id,
                location_name=session.world.room_name(event.location_id),
                visibility=projected.perception,
                # Perceived content only. The raw event.content never
                # reaches this module.
                content=projected.perceived_content,
                story_time=event.story_time,
                detail_level=event.detail_level,
                opening=bool(event.metadata.get("opening")),
            )
        )
    return out
