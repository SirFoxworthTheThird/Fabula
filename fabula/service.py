"""The state a running service holds, and what every endpoint needs from it.

This was the body of one 778-line function: every endpoint a closure over
the same ten local variables — the open sessions, the library, the
settings, where the worlds are — which made the file hard to find your
way around and impossible to test one endpoint of without building the
whole app. Now it is one object, `Service`, which the routers in
`fabula.routes` receive through FastAPI's dependency injection, and the
helpers that used to be nested functions are its methods.

Nothing about what any of it does changed in the move.
"""
from __future__ import annotations

import asyncio
import uuid
from pathlib import Path

from fastapi import BackgroundTasks, HTTPException, Request
from starlette.concurrency import run_in_threadpool

from fabula.library import Library
from fabula.llm import LLMClient, ModelUnavailable
from fabula.session import Session
from fabula.settings import Settings, keys_present
from fabula.wire import (
    Named,
    Retake,
    SceneState,
    Settled,
    StoryOut,
    StreamEvent,
    Trouble,
    to_stream_events,
)

# The largest card worth reading. A card is a portrait with a paragraph
# in it; anything past this is not one, and reading an unbounded body
# into memory is a way for anything that can reach the port to stop it.
CARD_BYTES = 8 * 1024 * 1024


async def bounded(request: Request, limit: int, what: str = "a card") -> bytes:
    """The request body, refusing it rather than reading past `limit`."""
    too_large = f"that file is too large to be {what}"
    declared = request.headers.get("content-length")
    if declared is not None and declared.isdigit() and int(declared) > limit:
        raise HTTPException(status_code=413, detail=too_large)
    chunks, total = [], 0
    async for chunk in request.stream():
        total += len(chunk)
        if total > limit:
            raise HTTPException(status_code=413, detail=too_large)
        chunks.append(chunk)
    return b"".join(chunks)


class LiveSession:
    """A `Session` plus the subscribers watching it.

    Subscriber queues live here rather than on `Session` so the engine
    stays free of transport concerns.
    """

    def __init__(self, session: Session):
        # What has gone out on the stream during the action in progress,
        # by seq — checked against what the action returns once it is over.
        self.shown: dict[int, StreamEvent] = {}
        self.session = session
        self.subscribers: list[asyncio.Queue[StreamEvent]] = []
        # The loop the queues belong to, learned when somebody subscribes.
        self.loop: asyncio.AbstractEventLoop | None = None
        # Whether the engine is working on something nobody asked for —
        # a scene opening itself. Set before the response goes out, so a
        # client that connects in the gap is told to keep waiting rather
        # than told the room has finished.
        self.busy = False

    @property
    def session(self) -> Session:
        return self._session

    @session.setter
    def session(self, session: Session) -> None:
        # A new scene is a new session over the same store, and the store
        # has one listener: it has to move with the story.
        self._session = session
        session.follow(self.early)

    def early(self, projected) -> None:
        """One thing the player perceived, sent the moment it is in the log
        rather than when the whole turn is over. On the turn's own thread.

        Nobody listening costs nothing: the projection is skipped, and a
        stream that connects mid-turn catches up from the log anyway.
        """
        if not self.subscribers or self.loop is None:
            return
        for frame in to_stream_events(self.session, [projected]):
            self.shown[frame.seq] = frame
            self.publish_soon(frame)

    def finish(self, events: list[StreamEvent]) -> None:
        """The action is over: send whatever did not go out as it happened.

        What went out early was the same projection of the same event, so
        normally this is only what nobody was listening for. If the
        projection of something already shown has changed since — a room
        filled in once somebody walked into it — the transcript is taken
        back to there and sent again, rather than left disagreeing with
        what a reconnect would show.
        """
        shown, self.shown = self.shown, {}
        changed = [e.seq for e in events if e.seq in shown and shown[e.seq] != e]
        if not changed:
            self._send([e for e in events if e.seq not in shown])
            return
        # Something perceived on the way that the action does not hand
        # back is still something that happened, so it is sent again too.
        since = min(changed)
        merged = {**shown, **{e.seq: e for e in events}}
        self._send([Retake(from_seq=since)])
        self._send(
            [merged[seq] for seq in sorted(merged) if seq >= since or seq not in shown]
        )

    def withdraw(self, from_seq: int) -> None:
        """The action failed and was rolled back: whatever of it went out
        early did not happen."""
        if self.shown:
            self.shown = {}
            self._send([Retake(from_seq=from_seq)])

    def _send(self, frames: list) -> None:
        # From the loop's own thread the queues can be touched directly —
        # and anything the turn's thread sent early is already ahead of
        # this, because it was scheduled before the turn handed back. With
        # no loop at all there is nobody to race, and nothing was early.
        try:
            asyncio.get_running_loop()
        except RuntimeError:
            if self.loop is not None:
                for frame in frames:
                    self.publish_soon(frame)
                return
        self.publish(frames)

    @property
    def story_id(self) -> str | None:
        saved = self.session.store.get_story()
        return saved["story_id"] if saved else None

    def publish(self, events: list) -> None:
        for queue in self.subscribers:
            for event in events:
                queue.put_nowait(event)

    def publish_soon(self, frame) -> None:
        """Publish from the worker thread the engine is running on.

        `asyncio.Queue` is not thread-safe and a turn runs in a
        threadpool, so this hops back to the loop rather than touching
        the queues where it stands. A frame that arrives after the
        listener has gone is dropped, which is what a closed tab is.
        """
        loop = self.loop
        if loop is None:
            return
        for queue in list(self.subscribers):
            try:
                loop.call_soon_threadsafe(queue.put_nowait, frame)
            except RuntimeError:
                pass


class Service:
    """Everything the endpoints share, for the life of one running app."""

    def __init__(
        self,
        worlds_root: Path,
        library: Library,
        settings: Settings,
        settings_file: Path,
        llm: LLMClient | None = None,
        workers: int | None = None,
        db_path: str = ":memory:",
    ):
        self.worlds_root = worlds_root
        self.library = library
        self.settings = settings
        self.settings_file = settings_file
        self.llm = llm
        self.workers = workers
        self.db_path = db_path
        self.live: dict[str, LiveSession] = {}
        self.by_token: dict[str, str] = {}

    @property
    def pinned(self) -> bool:
        """Whether the model was fixed for this run. Which model answers is
        the player's choice, and a choice that lives only in the flags of
        whoever started the process is not theirs — but an explicit `llm`,
        a flag or a test, still wins for that run, and the settings panel
        says so rather than pretending to be in charge."""
        return self.llm is not None

    # --- worlds --------------------------------------------------------

    def world_dir(self, name: str) -> Path:
        """Resolve a world by name, refusing anything that escapes the root.

        The service takes a world *name*, never a path: accepting a caller's
        filesystem path would make this an arbitrary-directory reader.
        """
        candidate = (self.worlds_root / name).resolve()
        if candidate.parent != self.worlds_root.resolve() or not candidate.is_dir():
            raise HTTPException(status_code=404, detail=f"no world named {name!r}")
        return candidate

    def scene_tokens(self) -> list[str]:
        if not self.worlds_root.is_dir():
            return []
        return [
            f"{world.name}/{scene.stem}"
            for world in sorted(self.worlds_root.iterdir())
            if (world / "world.yaml").is_file()
            for scene in sorted((world / "scenes").glob("*.yaml"))
        ]

    # --- sessions ------------------------------------------------------

    def opening(self) -> dict:
        """What to open the next story with.

        Refused while nothing would answer but the placeholder. It used
        to open anyway, on text like "(a pause) [gen:8334793e]" in every
        mouth — which was the first thing a new player saw, and reads as
        a broken app rather than as a missing setting. The shelf says
        what to choose instead; the placeholder stays for the tests and
        for a model pinned on the command line, which is a choice.
        """
        if not self.pinned and not self.settings.model and not keys_present():
            raise HTTPException(
                status_code=409,
                detail="choose a model first — nothing would answer but placeholder text",
            )
        return {
            "llm": self.llm if self.pinned else self.settings.client(),
            "workers": self.workers if self.workers is not None else self.settings.workers,
            "interpret_beliefs": self.settings.interpret,
            "direct_beats": self.settings.direct,
        }

    def get_live(self, session_id: str) -> LiveSession:
        if session_id not in self.live:
            raise HTTPException(status_code=404, detail="no such session")
        return self.live[session_id]

    def open_session(self, world_name: str, scene_name: str) -> tuple[str, Session]:
        world_dir = self.world_dir(world_name)
        try:
            session = Session.open(world_dir, scene_name, db_path=self.db_path, **self.opening())
        except ModelUnavailable as failure:
            raise HTTPException(status_code=502, detail=f"the model did not answer: {failure}")
        except FileNotFoundError:
            raise HTTPException(status_code=404, detail=f"no scene named {scene_name!r}")
        except ValueError as error:
            raise HTTPException(status_code=400, detail=str(error))
        return self.hold(session)

    def hold(self, session: Session) -> tuple[str, Session]:
        session_id = uuid.uuid4().hex
        self.live[session_id] = LiveSession(session)
        return session_id, session

    def remember(self, session: Session) -> SceneState:
        """Hold a session open for a client and describe it back."""
        session_id, session = self.hold(session)
        return self.state_of(session_id, session)

    def opened(self, session: Session, background: BackgroundTasks) -> SceneState:
        """The same, for a story that has just begun: hand it back now
        and let the room open it afterwards.

        A scene's opening costs a narration, a bid from everybody
        standing there and a line from whoever wanted to speak — eight
        model calls in a full room, which is a long time to look at a
        disabled button. The story is playable the moment it exists, and
        what is missing arrives on the stream the client opens anyway, so
        the wait is spent watching the room take its turn instead of
        waiting to see the room at all.
        """
        session_id, session = self.hold(session)
        self.live[session_id].busy = True
        background.add_task(self.curtain_up, session_id)
        return self.state_of(session_id, session)

    def curtain_up(self, session_id: str) -> None:
        """Open the scene, after the client has been told where it is.

        Runs in a worker thread once the response has gone, so frames hop
        back to the loop rather than touching the queues where they
        stand. Nobody may be listening yet — the catch-up every stream
        begins with is what makes that safe, and the client drops a seq
        it has already rendered.

        A model that fails here has left the scene at its authored first
        words rather than half-opened, which is a story somebody can
        still play. Anyone who caught the rolled-back lines mid-flight is
        told to drop them, through the same retake frame `/again` uses.
        """
        entry = self.live.get(session_id)
        if entry is None:
            return
        entry.busy = True
        from_seq = entry.session.store.next_seq(entry.session.scene.id)
        try:
            entry.finish(to_stream_events(entry.session, entry.session.raise_curtain()))
        except ModelUnavailable as failure:
            entry.shown = {}
            entry.publish_soon(Retake(from_seq=from_seq))
            entry.publish_soon(Trouble(detail=f"the model did not answer: {failure}"))
        except Exception as failure:
            entry.shown = {}
            entry.publish_soon(Retake(from_seq=from_seq))
            entry.publish_soon(Trouble(detail=f"the scene did not open: {failure}"))
        finally:
            # Last, and on every way out: a client left showing that the
            # room is still thinking is worse than one that never saw it
            # thinking at all.
            entry.busy = False
            entry.publish_soon(Settled())

    def resolve_token(self, token: str | None) -> tuple[str, Session]:
        """A scene token names a scene; the same token keeps returning the
        same session, which is how a stateless client holds a continuing
        story. A session id works too, so a client can attach to a scene
        opened through the native API."""
        if not token:
            raise HTTPException(
                status_code=401,
                detail="set the API key to a scene token, e.g. 'ashgrove/the_dinner'",
            )
        if token in self.live:
            return token, self.live[token].session
        if token in self.by_token and self.by_token[token] in self.live:
            session_id = self.by_token[token]
            return session_id, self.live[session_id].session

        world_name, separator, scene_name = token.replace(":", "/").partition("/")
        if not separator or not scene_name:
            raise HTTPException(
                status_code=404,
                detail=f"{token!r} is not a scene token; expected '<world>/<scene>'",
            )
        session_id, session = self.open_session(world_name, scene_name)
        self.by_token[token] = session_id
        return session_id, session

    def state_of(self, session_id: str, session: Session) -> SceneState:
        here = session.here()
        events = session.store.get_events(session.scene.id)
        return SceneState(
            session_id=session_id,
            world=session.world.id,
            scene=session.scene.id,
            mode=session.scene.mode,
            character=session.user_character.id,
            character_name=session.user_character.name,
            location=here,
            location_name=session.world.room_name(here),
            present=[Named(id=c.id, name=c.name) for c in session.present()],
            rooms=[Named(id=r.id, name=r.name) for r in session.world.rooms.values()],
            can_discover=session.world.discover_rooms,
            things=[Named(id=i.id, name=i.name) for i in session.items_here()],
            keeping=session.keeping(),
            story_time=events[-1].story_time if events else session.scene.start_time,
            cast=list(session.scene.cast),
            pending_skip_minutes=session.pending_skip(),
            ended=session.ended(),
            steering=session.steering,
            next_scene=session.next_scene(),
            open_ended=session.director.open_ended,
        )

    async def act(self, session_id: str, operation) -> list[StreamEvent]:
        """Run one blocking engine operation and fan its POV out to
        anyone streaming — each event as it happens, and whatever is left
        once it is over."""
        entry = self.get_live(session_id)
        try:
            perceived = await run_in_threadpool(operation, entry.session)
        except ModelUnavailable as failure:
            # The take was rolled back, so the scene is exactly where it
            # was and the client can send the same line again. 502: the
            # thing upstream of us failed, not the request.
            entry.withdraw(entry.session.turn_started_at)
            raise HTTPException(status_code=502, detail=f"the model did not answer: {failure}")
        except BaseException:
            entry.withdraw(entry.session.turn_started_at)
            raise
        events = to_stream_events(entry.session, perceived)
        entry.finish(events)
        return events

    def card(self, card) -> StoryOut:
        # A story open here has a turn still uncommitted — that is what
        # makes the last take discardable — so the file on disk is one
        # turn behind what the player can see. The live session is the
        # newer truth, and reading a card must not contradict the screen.
        open_here = next(
            (entry.session for entry in self.live.values() if entry.story_id == card.id), None
        )
        return StoryOut(
            id=card.id,
            title=card.title,
            character=card.character,
            open_ended=card.open_ended,
            world=card.world,
            scene=open_here.scene.id if open_here else card.scene,
            created_at=card.created_at,
            played_at=card.played_at,
            turns=open_here.turns_played if open_here else card.turns,
        )

    def close(self) -> None:
        """The turn a session is in the middle of is uncommitted, which is
        what lets a player take it again. Somebody has to say when play is
        over, or on a file database the last exchange of every session is
        lost."""
        for entry in self.live.values():
            entry.session.close()


def service(request: Request) -> Service:
    """The running app's state, for `Depends`."""
    return request.app.state.service
