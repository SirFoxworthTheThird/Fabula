"""The stories you have, the worlds you can start, and making new ones."""
from __future__ import annotations

import shutil
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request
from fastapi.responses import Response
from starlette.concurrency import run_in_threadpool

from fabula.art import authored, cover, portrait
from fabula.cards import NotACard
from fabula.cards import as_world as card_world
from fabula.cards import png as card_png
from fabula.cards import read as cards_read
from fabula.discovery import invents_a_fact
from fabula.inspect import complaints
from fabula.invent import CannotInvent, invent
from fabula.llm import ModelUnavailable, get_default_llm
from fabula.loader import catalogue, load_characters, load_scene, load_world, naming_complaint
from fabula.player import Player
from fabula.service import CARD_BYTES, Service, bounded, service
from fabula.settings import remember_player
from fabula.sharing import MAX_BYTES as WORLD_BYTES
from fabula.sharing import SUFFIX, NotAWorld, pack, unpack
from fabula.wire import NewStory, NewWorld, SceneState, StoryOut

router = APIRouter()


@router.get("/stories", response_model=list[StoryOut])
def stories(svc: Service = Depends(service)) -> list[StoryOut]:
    """Everything on this machine, most recently played first."""
    return [svc.card(card) for card in svc.library.list()]


@router.post("/stories", response_model=SceneState)
def start_story(
    body: NewStory, background: BackgroundTasks, svc: Service = Depends(service)
) -> SceneState:
    player = Player(
        name=(body.character.name if body.character else ""),
        look=(body.character.look if body.character else ""),
        cast=tuple(body.names.items()),
    )
    complaint = naming_complaint(svc.world_dir(body.world), player)
    if complaint:
        raise HTTPException(status_code=400, detail=complaint)
    if player.look.strip():
        # A description naming one of the world's own facts would hand
        # a secret to everybody in the room before a word was spoken.
        # Said plainly here rather than quietly dropped: it is the
        # player's sentence, and they should know it did not land.
        try:
            world = load_world(svc.world_dir(body.world))
        except Exception:
            world = None
        named = world and invents_a_fact(player.look, world)
        if named:
            raise HTTPException(
                status_code=400,
                detail="that mentions something the story turns on — "
                       "say it in the scene rather than before it",
            )
    try:
        session = svc.library.start(
            body.world, body.scene, title=body.title, player=player,
            open_ended=body.open_ended, curtain=False, **svc.opening(),
        )
        remember_player(svc.settings, svc.settings_file, player.called, player.look.strip())
    except FileNotFoundError as missing:
        raise HTTPException(status_code=404, detail=str(missing))
    except ModelUnavailable as failure:
        # Starting a story asks the model nothing — the curtain goes
        # up afterwards — so this is a world that could not be loaded
        # rather than a model that would not answer. Kept because the
        # story file is already gone if it fires: a start that fails
        # leaves no card.
        raise HTTPException(status_code=502, detail=f"the model did not answer: {failure}")
    return svc.opened(session, background)


@router.post("/stories/{story_id}/resume", response_model=SceneState)
def resume_story(
    story_id: str, background: BackgroundTasks, svc: Service = Depends(service)
) -> SceneState:
    """Pick a story up where it was left, on the scene it was left on.

    A story already open here is handed back rather than opened
    again: a second connection to a file whose turn is still open
    would sit waiting on its write lock, and two sessions over one
    story would disagree about what had happened in it.
    """
    for session_id, entry in svc.live.items():
        if entry.story_id == story_id:
            return svc.state_of(session_id, entry.session)
    try:
        session = svc.library.resume(story_id, curtain=False, **svc.opening())
    except (FileNotFoundError, ValueError) as missing:
        raise HTTPException(status_code=404, detail=str(missing))
    except ModelUnavailable as failure:
        raise HTTPException(status_code=502, detail=f"the model did not answer: {failure}")
    # Ordinarily nothing: a scene in progress is not re-described, and
    # there is no opening line for the room to answer. It matters for
    # the story whose curtain never went up — a model that was
    # unreachable at the first click — which opens properly on the
    # next one rather than staying a room nobody ever described.
    return svc.opened(session, background)


@router.delete("/stories/{story_id}")
def delete_story(story_id: str, svc: Service = Depends(service)) -> dict:
    """Delete a story, and let go of it if it is open.

    Otherwise the session outlives the file it was reading from, and
    the next resume hands back a story the player just deleted.
    """
    for session_id in [sid for sid, entry in svc.live.items() if entry.story_id == story_id]:
        svc.live.pop(session_id).session.store.close()
    try:
        gone = svc.library.delete(story_id)
    except ValueError as bad:
        raise HTTPException(status_code=400, detail=str(bad))
    if not gone:
        raise HTTPException(status_code=404, detail=f"no story {story_id}")
    return {"deleted": story_id}


@router.get("/problems")
def problems(svc: Service = Depends(service)) -> dict:
    """What is on disk and could not be put on the shelf, and why.

    A story file or a world that will not open is left off rather than
    taking the shelf down with it — and until this existed it was left
    off silently, so a player's story vanished with no word about where
    it went, and an author's world simply did not appear.
    """
    svc.library.list()
    worlds: list[tuple[str, str]] = []
    if svc.worlds_root.is_dir():
        catalogue(svc.worlds_root, skipped=worlds)
    return {
        "stories": [{"name": name, "why": why} for name, why in svc.library.skipped],
        "worlds": [{"name": name, "why": why} for name, why in worlds],
    }


@router.get("/worlds")
def list_worlds(svc: Service = Depends(service)) -> dict[str, list[str]]:
    if not svc.worlds_root.is_dir():
        return {}
    return {
        world.name: sorted(p.stem for p in (world / "scenes").glob("*.yaml"))
        for world in sorted(svc.worlds_root.iterdir())
        if (world / "world.yaml").is_file()
    }


@router.get("/catalogue")
def shelf(svc: Service = Depends(service)) -> list[dict]:
    """Every world and its scenes, with the ones a story starts from
    marked — what a person picking something to play needs to see,
    as opposed to `/worlds`, which is the flat list a tool wants."""
    if not svc.worlds_root.is_dir():
        return []
    return catalogue(svc.worlds_root)


# A shelf of prose is a terminal with a stylesheet. The category this
# app is in is one people browse with their eyes, so every world has a
# cover and everybody in it has a face — the authored file when there
# is one, and a plate drawn from the id when there is not, which is
# every world here and every world the generator writes.
#
# One URL per thing, always answering, so the client never has to know
# which of the two it is getting.
# Art is served from the app's own origin, and an SVG is a document that
# can carry script. Inside an <img> none of it runs; opened at its own
# URL, it would run as this app, with the stories and the settings in
# reach. A world can arrive as one file off the internet, so its pictures
# are pictures and nothing else: no script, nothing fetched, and a
# sandbox around whatever is left.
PICTURE_ONLY = {
    # Long enough that the shelf does not refetch a dozen plates on every
    # render, short enough that an author who drops a real file in sees
    # it without explaining the cache to themselves.
    "Cache-Control": "public, max-age=60",
    "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; sandbox",
    "X-Content-Type-Options": "nosniff",
}


def _art(svg: str) -> Response:
    return Response(content=svg, media_type="image/svg+xml", headers=PICTURE_ONLY)


def _served(world_dir: Path, named: str) -> Response | None:
    found = authored(world_dir, named)
    if found is None:
        return None
    path, kind = found
    return Response(content=path.read_bytes(), media_type=kind, headers=PICTURE_ONLY)


@router.get("/worlds/{world}/cover", include_in_schema=False)
def world_cover(world: str, svc: Service = Depends(service)) -> Response:
    world_dir = svc.world_dir(world)
    try:
        loaded = load_world(world_dir)
    except Exception:
        raise HTTPException(status_code=404, detail=f"no world named {world!r}")
    return _served(world_dir, loaded.image) or _art(cover(loaded.id, loaded.title))


@router.get("/worlds/{world}/faces/{character}", include_in_schema=False)
def character_face(world: str, character: str, svc: Service = Depends(service)) -> Response:
    world_dir = svc.world_dir(world)
    try:
        loaded = load_world(world_dir)
        cast = load_characters(world_dir)
    except Exception:
        raise HTTPException(status_code=404, detail=f"no world named {world!r}")
    person = cast.get(character)
    if person is None:
        raise HTTPException(status_code=404, detail=f"nobody called {character!r}")
    # Their place in the cast, which is what keeps a room of five
    # from being one colour in five shades.
    order = list(cast)
    return _served(world_dir, person.image) or _art(
        portrait(loaded.id, person.id, person.name, among=(order.index(character), len(order)))
    )


@router.get("/worlds/{world}/cards/{character}", include_in_schema=False)
def character_card(world: str, character: str, svc: Service = Depends(service)) -> Response:
    """One of this world's people, as a card the rest of the shelf
    reads — the plate we already draw for them, with the description
    inside it."""
    world_dir = svc.world_dir(world)
    try:
        loaded, cast = load_world(world_dir), load_characters(world_dir)
    except Exception:
        raise HTTPException(status_code=404, detail=f"no world named {world!r}")
    person = cast.get(character)
    if person is None or person.is_user:
        # The player is whoever is holding them; there is nobody to
        # hand over.
        raise HTTPException(status_code=404, detail=f"nobody to export called {character!r}")
    scenes = sorted((world_dir / "scenes").glob("*.yaml"))
    scene = load_scene(world_dir, scenes[0].stem) if scenes else None
    return Response(
        content=card_png(loaded, person, scene, cast),
        media_type="image/png",
        headers={
            "Content-Disposition": f'attachment; filename="{person.id}.png"',
        },
    )


@router.get("/worlds/{world}/file", include_in_schema=False)
def world_file(world: str, svc: Service = Depends(service)) -> Response:
    """The whole world as one file, for somebody else's shelf.

    Its YAML and its art, never its stories: what you played is yours.
    """
    world_dir = svc.world_dir(world)
    try:
        data = pack(world_dir)
    except Exception:
        raise HTTPException(status_code=404, detail=f"no world named {world!r}")
    return Response(
        content=data,
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{world_dir.name}{SUFFIX}"'},
    )


@router.post("/worlds")
async def add_world(request: Request, svc: Service = Depends(service)) -> dict:
    """Put a world somebody shared on the shelf, and describe it back.

    The raw body, like a card. What may come out of the file and what
    has to be true of it before it is offered is `fabula.sharing`; a
    world that cannot be played is refused rather than shelved.
    """
    data = await bounded(request, WORLD_BYTES, what="a world")
    try:
        arrived = await run_in_threadpool(unpack, data, svc.worlds_root)
    except NotAWorld as refused:
        raise HTTPException(status_code=422, detail=str(refused))
    for entry in catalogue(svc.worlds_root):
        if entry["id"] == arrived.world_dir.name:
            return {**entry, "already": arrived.already}
    # Unpacked and inspected, and still not listed: not worth keeping.
    if not arrived.already:
        shutil.rmtree(arrived.world_dir, ignore_errors=True)
    raise HTTPException(status_code=422, detail="that world could not be put on the shelf")


@router.post("/cards", response_model=SceneState)
async def play_a_card(
    request: Request, background: BackgroundTasks, name: str = "",
    svc: Service = Depends(service),
) -> SceneState:
    """Play a character card from somewhere else.

    The file arrives as the raw body rather than as a form, which
    keeps `python-multipart` out of the install for one upload. What
    the card is allowed to say — and what it is not, which is
    anything shaped like an instruction — is `fabula.cards`.
    """
    data = await bounded(request, CARD_BYTES)
    try:
        world_dir, scene = card_world(
            cards_read(data), svc.worlds_root, player_name=name
        )
        remember_player(svc.settings, svc.settings_file, name.strip(), "")
    except NotACard as refused:
        raise HTTPException(status_code=422, detail=str(refused))
    complaint = complaints(world_dir)
    if complaint:
        shutil.rmtree(world_dir, ignore_errors=True)
        raise HTTPException(status_code=422, detail="; ".join(complaint[:3]))
    return svc.opened(
        svc.library.start(
            world_dir.name, scene, player=Player(name=name),
            curtain=False, **svc.opening(),
        ),
        background,
    )


@router.post("/invent", response_model=SceneState)
def invent_world(
    body: NewWorld, background: BackgroundTasks, svc: Service = Depends(service)
) -> SceneState:
    """Make a world from a sentence and start a story in it.

    The world is written to the same directory the shipped ones live
    in, as the same YAML, so the shelf lists it beside them and the
    engine plays it without knowing where it came from. Nothing
    reaches disk that `fabula.inspect` has not read.
    """
    chosen = svc.opening()
    if chosen["llm"] is None:
        chosen = dict(chosen, llm=get_default_llm())
    player = Player(
        name=(body.character.name if body.character else ""),
        look=(body.character.look if body.character else ""),
    )
    complaint = player.complaint()
    if complaint:
        raise HTTPException(status_code=400, detail=complaint)
    try:
        made = invent(body.premise, chosen["llm"], worlds_root=svc.worlds_root)
    except CannotInvent as refused:
        raise HTTPException(status_code=422, detail=str(refused))
    except ModelUnavailable as failure:
        raise HTTPException(
            status_code=502, detail=f"the model did not answer: {failure}"
        )
    try:
        session = svc.library.start(
            made.world_dir.name, made.scene, player=player,
            open_ended=body.open_ended, curtain=False, **chosen,
        )
        remember_player(svc.settings, svc.settings_file, player.called, player.look.strip())
    except ModelUnavailable as failure:
        raise HTTPException(
            status_code=502, detail=f"the model did not answer: {failure}"
        )
    return svc.opened(session, background)
