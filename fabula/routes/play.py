"""One story being played: saying, moving, reading, and the stream."""
from __future__ import annotations

import asyncio

from fastapi import APIRouter, Body, Depends, HTTPException
from fastapi.responses import StreamingResponse
from starlette.concurrency import run_in_threadpool

from fabula.reveal import build_reveal, render
from fabula.service import Service, service
from fabula.wire import (
    HalfHeardOut,
    MissedOut,
    Move,
    NewSession,
    Read,
    RegardOut,
    Retake,
    RevealOut,
    Rewind,
    Say,
    SceneState,
    Settled,
    Steer,
    StreamEvent,
    Trouble,
    Wait,
    Working,
    to_stream_events,
)

router = APIRouter()


@router.post("/sessions", response_model=SceneState)
def create_session(body: NewSession, svc: Service = Depends(service)) -> SceneState:
    session_id, session = svc.open_session(body.world, body.scene)
    return svc.state_of(session_id, session)


@router.get("/sessions/{session_id}", response_model=SceneState)
def get_state(session_id: str, svc: Service = Depends(service)) -> SceneState:
    return svc.state_of(session_id, svc.get_live(session_id).session)


@router.get("/sessions/{session_id}/events", response_model=list[StreamEvent])
def history(session_id: str, svc: Service = Depends(service)) -> list[StreamEvent]:
    """The scene so far, as this character experienced it."""
    entry = svc.get_live(session_id)
    return to_stream_events(entry.session, entry.session.perceived_so_far())


@router.post("/sessions/{session_id}/steer")
def steer(session_id: str, body: Steer, svc: Service = Depends(service)) -> dict:
    """Tell the director what kind of story this is.

    No model call and nothing to fail: it is a standing note read by
    the two things that decide what happens to a room and how it is
    described. It never reaches a character, which is the whole
    design — `fabula.steering` says why.
    """
    entry = svc.get_live(session_id)
    return {"note": entry.session.steer(body.note)}


@router.post("/sessions/{session_id}/rewind", response_model=list[StreamEvent])
def rewind(session_id: str, body: Rewind, svc: Service = Depends(service)) -> list[StreamEvent]:
    """Take the scene back, and hand back what is left of it.

    No model call and nothing to fail upstream, so this is not an
    `act`: it is bookkeeping that happens to be the most useful
    control in the app. The whole history comes back rather than a
    delta, because the client's job here is to redraw rather than to
    append.
    """
    entry = svc.get_live(session_id)
    return to_stream_events(entry.session, entry.session.rewind_to(body.seq))


@router.post("/sessions/{session_id}/say", response_model=list[StreamEvent])
async def say(session_id: str, body: Say, svc: Service = Depends(service)) -> list[StreamEvent]:
    return await svc.act(session_id, lambda session: session.say(body.text))


@router.post("/sessions/{session_id}/move", response_model=list[StreamEvent])
async def move(session_id: str, body: Move, svc: Service = Depends(service)) -> list[StreamEvent]:
    """Walk somewhere.

    Somewhere on the map, by id. Or, in a world that lets the map grow,
    somewhere that is not on it yet, by name: the terminal could always
    walk into a corridor nobody wrote down, and the browser drew buttons
    for the rooms an author wrote and nothing else — so `discover_rooms`
    shipped in ardenhall and nobody playing it in the app could reach it.
    """
    entry = svc.get_live(session_id)
    world = entry.session.world
    wanted = body.room.strip()
    if wanted not in world.rooms and not world.discover_rooms:
        raise HTTPException(status_code=400, detail=f"no room {wanted!r} in this world")
    try:
        return await svc.act(session_id, lambda session: session.move(wanted))
    except ValueError as nowhere:
        raise HTTPException(status_code=400, detail=str(nowhere))


@router.post("/sessions/{session_id}/wait", response_model=list[StreamEvent])
async def wait(
    session_id: str, body: Wait = Body(default=Wait()), svc: Service = Depends(service)
) -> list[StreamEvent]:
    # Consent travels in the request: a large skip spends the user's
    # character's time, so a client has to have asked first. GET
    # /sessions/{id} reports how long the next skip would be.
    return await svc.act(session_id, lambda session: session.wait(lambda _m: body.consent))


@router.post("/sessions/{session_id}/read", response_model=list[StreamEvent])
async def read(session_id: str, body: Read, svc: Service = Depends(service)) -> list[StreamEvent]:
    """Open something in this room and read it.

    `/read` existed in the terminal and nowhere else, so every item
    in every world was unreachable from the app most people use —
    ardenhall's grey folder among them. A second channel for the same
    asymmetry, behind a door only a developer knew was there.

    Two events come back and only one of them is the text: the room
    sees somebody open it, and what it says is addressed to the
    reader alone. That is the ordinary perception path, not a special
    case — which is why reading a file is not the same as saying what
    is in it, and an arc waiting for somebody to say it out loud is
    still waiting.
    """
    try:
        return await svc.act(session_id, lambda session: session.read(body.name))
    except ValueError as nothing:
        raise HTTPException(status_code=404, detail=str(nothing))


@router.post("/sessions/{session_id}/look", response_model=list[StreamEvent])
async def look(session_id: str, svc: Service = Depends(service)) -> list[StreamEvent]:
    return await svc.act(session_id, lambda session: session.look())


@router.post("/sessions/{session_id}/regenerate", response_model=list[StreamEvent])
async def regenerate(session_id: str, svc: Service = Depends(service)) -> list[StreamEvent]:
    """Throw the last take away and play it again.

    The engine never stops to ask whether a change to the world is
    wanted; this is how it gets rejected instead. Everything the
    discarded take wrote is gone — events, beliefs, readings, trust —
    and the retake reuses the sequence numbers it vacated.
    """
    entry = svc.get_live(session_id)
    if not entry.session.can_regenerate():
        raise HTTPException(status_code=409, detail="nothing has been played yet")
    # The retake reuses the discarded take's sequence numbers, so the
    # client has to drop the old lines before the new ones start arriving
    # rather than after — or it would take each new line for one it has
    # already shown.
    from_seq = entry.session.turn_started_at
    entry.publish([Retake(from_seq=from_seq)])
    try:
        perceived = await run_in_threadpool(lambda s: s.regenerate(), entry.session)
    except BaseException:
        entry.withdraw(from_seq)
        raise
    events = to_stream_events(entry.session, perceived)
    entry.finish(events)
    return events


@router.post("/sessions/{session_id}/next", response_model=SceneState)
async def go_on(session_id: str, svc: Service = Depends(service)) -> SceneState:
    """Move the story to the scene this one leads to.

    The session id is stable across the seam: a client holds a story,
    not a scene. Everybody arrives carrying what the last scene did to
    them, because it is the same store underneath.
    """
    entry = svc.get_live(session_id)
    following = await run_in_threadpool(lambda s: s.go_on(), entry.session)
    if following is None:
        raise HTTPException(status_code=409, detail="the story ends here")
    entry.session = following
    entry.publish([Retake(from_seq=0)])  # a new scene: the transcript starts over
    return svc.state_of(session_id, following)


@router.post("/sessions/{session_id}/reveal", response_model=RevealOut)
def reveal(session_id: str, svc: Service = Depends(service)) -> RevealOut:
    """What the player did not know, once they ask to be told.

    A spoiler by design, and the one endpoint that steps outside the
    requesting character's POV — which is why it is a POST the client
    must deliberately make, not part of scene state. Read-only: it
    appends nothing, so play can continue afterwards.
    """
    session = svc.get_live(session_id).session
    built = build_reveal(session)
    return RevealOut(
        character=built.character.name,
        missed=[
            MissedOut(
                location=session.world.room_name(event.location_id),
                speaker=(
                    session.characters[event.actor_id].name
                    if event.actor_id in session.characters
                    else None
                ),
                content=event.content,
            )
            for event in built.missed
        ],
        half_heard=[
            HalfHeardOut(heard=heard, truth=event.content) for heard, event in built.half_heard
        ],
        knowledge=built.knowledge,
        regard=[
            RegardOut(who=r.who, toward=r.toward, trust=r.trust, started=r.started)
            for r in built.regard
        ],
        text=render(built, session),
    )


@router.get("/sessions/{session_id}/stream")
async def stream(
    session_id: str, follow: bool = True, svc: Service = Depends(service)
) -> StreamingResponse:
    """The scene as this character experiences it.

    Sends everything they have already perceived, then follows live.
    `follow=false` closes after the catch-up instead, for clients that
    would rather poll than hold a connection open.
    """
    entry = svc.get_live(session_id)
    queue: asyncio.Queue[StreamEvent | Retake | Trouble | Settled] = asyncio.Queue()
    if follow:
        entry.loop = asyncio.get_running_loop()
        entry.subscribers.append(queue)
        # Only while somebody is looking: a session nobody is
        # streaming pays nothing for this.
        entry.session.watch(
            lambda key: entry.publish_soon(
                Working(
                    who=key,
                    name=(
                        entry.session.characters[key].name
                        if key in entry.session.characters
                        else ""
                    ),
                )
            )
        )

    async def frames():
        try:
            for event in to_stream_events(entry.session, entry.session.perceived_so_far()):
                yield f"data: {event.model_dump_json()}\n\n"
            yield ": caught up\n\n"
            # A scene that opened itself before anybody was listening
            # published its "done" to nobody. Said again here, so a
            # client that shows the room thinking while it waits is
            # never left showing it forever.
            if follow and not entry.busy:
                yield f"event: settled\ndata: {Settled().model_dump_json()}\n\n"
            while follow:
                event = await queue.get()
                if isinstance(event, Retake):
                    yield f"event: retake\ndata: {event.model_dump_json()}\n\n"
                elif isinstance(event, Settled):
                    yield f"event: settled\ndata: {event.model_dump_json()}\n\n"
                elif isinstance(event, Trouble):
                    yield f"event: trouble\ndata: {event.model_dump_json()}\n\n"
                elif isinstance(event, Working):
                    yield f"event: working\ndata: {event.model_dump_json()}\n\n"
                else:
                    yield f"data: {event.model_dump_json()}\n\n"
        finally:
            if queue in entry.subscribers:
                entry.subscribers.remove(queue)
            if not entry.subscribers:
                entry.session.watch(None)

    return StreamingResponse(
        frames(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
