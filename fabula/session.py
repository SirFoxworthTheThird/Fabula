"""One playable scene, wired up.

The engine knows nothing about frontends, but every client needs the
same handful of operations — say something, move, let time pass, look
around — and every client needs them expressed as *the user character's
POV*, never as the raw log. That shared surface lives here, so the CLI
and the HTTP service are both thin layers and a POV rule fixed once is
fixed for both.
"""
from __future__ import annotations

import threading
from pathlib import Path
from typing import Callable

from fabula.concurrency import DEFAULT_WORKERS
from fabula.db import EventStore
from fabula.director import Director
from fabula.llm import LLMClient, Watched, get_default_llm
from fabula.memory import co_present
from fabula.loader import Scene, load_pressures, load_scenario, renaming
from fabula.player import Player
from fabula.steering import cleaned
from fabula.models import Character, Event, ProjectedEvent
from fabula.narrator import Narrator
from fabula.persistence import begin_scene, close_reached_goals, witnessed_withholding
from fabula.pressures import has_ended, next_scene, scene_state
from fabula.discovery import discover
from fabula.discovery import restore as discovery_restore
from fabula.world import OFFSTAGE, Item, World, find_room


class Session:
    def __init__(
        self,
        world: World,
        characters: dict[str, Character],
        scene: Scene,
        store: EventStore,
        director: Director,
        user_character: Character,
    ):
        self.world = world
        self.characters = characters
        self.scene = scene
        self.store = store
        self.director = director
        self.user_character = user_character
        # Handed each perceived event as it happens; see `follow`.
        self._following = None
        # Where everyone's trust stood when this scene opened. Never
        # returned by any method here — `fabula.reveal` reads it to show
        # what the evening did to people, which is the one place the
        # engine is allowed to step outside a point of view.
        self.trust_at_open: dict[str, dict[str, float]] = {}
        # The last thing the player did, kept so it can be played again.
        # A closure rather than a command string: the engine has no verbs,
        # and re-parsing text here would give the clients a second, worse
        # dispatcher to disagree with.
        self._last_take: Callable[[], list[ProjectedEvent]] | None = None
        # The sequence number the open turn started at. A client showing a
        # transcript needs it on a retake: everything from here on was
        # discarded and must be dropped before the new take is rendered.
        # Where this world was loaded from, and what it generates with —
        # a story has to be able to open its own next scene.
        self.world_dir: Path | None = None
        self.llm: LLMClient | None = None
        self.turn_started_at: int = 0
        # Whether the scene had already reached its end when the open turn
        # began, and how many turns have been played. A client reporting
        # "this ended it" has to compare against the state the turn
        # started from — which a retake rewinds to, so it cannot be
        # measured before the command runs.
        self.ended_at_turn_start: bool = False
        # How far the story got, and how many takes were played. They
        # differ on a retake: the turn is played again, so the story is
        # no further on, but a take did happen and a caller asking "did
        # that command play a turn" must still be told yes.
        self.turns_played: int = 0
        self.takes_played: int = 0
        self._turns_before_take: int = 0
        # The half of the opening that costs model calls, and what it
        # needs to run: whether this is the story's first moment (so the
        # player introduces themselves once and never again) and the line
        # they wrote about themselves. See `raise_curtain`.
        self._curtain_up: bool = False
        self._first_moment: bool = False
        self._look: str = ""
        self.player: Player | None = None
        # One thing at a time. A scene now opens itself in the background
        # while the player is already sitting in front of the composer,
        # so for the first time two pieces of engine work can be asked
        # for at once — and a turn is a savepoint, so two of them
        # interleaved would settle each other's half-written work. Held
        # across a whole take rather than around each write: the store's
        # own lock makes a row safe, and it is the turn that has to be
        # indivisible. Re-entrant because a take is free to nest.
        self._alone = threading.RLock()

    @classmethod
    def open(
        cls,
        world_dir: Path,
        scene_name: str,
        db_path: str = ":memory:",
        llm: LLMClient | None = None,
        interpret_beliefs: bool = True,
        store: EventStore | None = None,
        workers: int = DEFAULT_WORKERS,
        player: Player | None = None,
        direct_beats: bool = True,
        open_ended: bool = False,
        curtain: bool = True,
    ) -> Session:
        world, characters, scene = load_scenario(world_dir, scene_name, player)
        pressures = load_pressures(world_dir, renaming(world_dir, player))

        # Only the cast is in the scene. Everything downstream — bidding,
        # presence, projection, the reveal — walks this dict, so a
        # character left in the world but out of the cast was taking
        # turns in every scene the world had. `cast` was decorative until
        # this line: a list you write and the engine ignores is worse
        # than no list at all.
        missing = [cid for cid in scene.cast + scene.may_arrive if cid not in characters]
        if missing:
            raise ValueError(f"scene {scene.id} names unknown character(s): {missing}")
        overlap = sorted(set(scene.cast) & set(scene.may_arrive))
        if overlap:
            raise ValueError(f"scene {scene.id} both casts and awaits: {overlap}")

        # Whoever may still walk in waits off-stage, which is not a room:
        # unreachable in both directions, so until their arrival they
        # perceive nothing and nobody perceives them — through the
        # ordinary perception path, with no special case in it.
        waiting = {
            cid: characters[cid].model_copy(update={"location_id": OFFSTAGE})
            for cid in scene.may_arrive
        }
        characters = {cid: characters[cid] for cid in scene.cast}
        # One store for a whole story: every scene after the first joins
        # the one before it, which is what carries beliefs, trust and
        # closed goals across the seam.
        store = store or EventStore(db_path)
        llm = llm or get_default_llm()

        user_character = next(
            (
                characters[cid]
                for cid in scene.cast
                if cid in characters and characters[cid].is_user
            ),
            None,
        )
        if user_character is None:
            raise ValueError("scene has no user-controlled character (is_user: true) in its cast")

        # The narrator is told whose character it must never play.
        narrator = Narrator(
            llm, protagonist=user_character.name, protagonist_id=user_character.id
        )
        director = Director(
            store, world, characters, scene, narrator, llm, pressures,
            interpret_beliefs=interpret_beliefs,
            waiting=waiting,
            workers=workers,
            direct_beats=direct_beats,
            open_ended=open_ended,
        )

        # Characters are durable: with a real db path they arrive carrying
        # what they already believe, aged by the time between scenes.
        # Anywhere found on an earlier visit is on the map again before
        # anybody stands in it.
        discovery_restore(world, store)
        begin_scene(store, characters)

        session = cls(world, characters, scene, store, director, user_character)
        session.world_dir = world_dir
        session.llm = llm
        # A resumed story carries on counting rather than starting again.
        saved = store.get_story()
        if saved:
            session.turns_played = saved["turns"]
        # After seeding, not from the YAML: a character on their second
        # evening arrives carrying what the first one did to them, and
        # "was" has to mean when this scene started.
        session.trust_at_open = {
            character_id: {
                toward: relationship.trust
                for toward, relationship in store.get_relationships(character_id).items()
            }
            for character_id in characters
        }
        # The scene says its first line before the player has to. A story
        # that opens on a bare prompt is a text box: the room has a name
        # and nothing in it until somebody thinks to type /look.
        session._first_moment = not store.any_events()
        session._look = player.look.strip() if player else ""
        # Who they are and what they call everybody, for the next scene:
        # the names go on through the whole story, the look was said once.
        session.player = Player(name=player.name, cast=player.cast) if player else None
        # The scene's own first words, to the player alone: what they
        # have walked into, before anybody asks them what they say about
        # it. Authored, so it costs nothing and reads the same every time
        # — which is why it stays here, on the near side of the curtain:
        # opening a story is free and instant, and a caller can put the
        # player in front of something to read before a model is asked
        # anything at all.
        session.director.brief(user_character, user_character.location_id)
        if curtain:
            session.raise_curtain()
        return session

    def raise_curtain(self) -> list[ProjectedEvent]:
        """The rest of the opening — the part that costs model calls.

        Split off from `open` because it is the whole wait between
        clicking a story and being in it: a room to describe, a bid from
        everybody standing in it, and a line from whoever wanted to
        speak. Blocking the start on that meant somebody watched a
        disabled button for as long as their model took to answer eight
        questions. A caller that can stream — the service — opens the
        story, hands the player the scene's own first words, and lets the
        room take its turn where they can watch it happen. A caller that
        cannot, and the tests, get it inside `open` as before.

        Idempotent, and does nothing on a resumed story: `establish`
        already declines to re-describe a room somebody is standing in
        the middle of, and without an opening line there is nothing for
        the room to answer.

        Run as one unit of work, so a model that dies partway leaves the
        scene at the brief rather than half-opened. What it appended is
        rolled back — the caller is told by the exception, and can tell
        anybody watching to drop those lines.
        """
        with self._alone:
            return self._open_scene()

    def _open_scene(self) -> list[ProjectedEvent]:
        if self._curtain_up:
            return []
        self._curtain_up = True
        where = self.user_character.location_id
        appended: list[Event] = []
        self.store.begin_turn()
        self.turn_started_at = self.store.next_seq(self.scene.id)
        try:
            opening = self.director.establish(where)
            if opening is not None:
                appended.append(opening)
            # Who the player said they were, once, at the start of the
            # story and never again. An ordinary event in their own room,
            # so the people standing there perceive it and the people
            # elsewhere never do — which is why it is asked for as what
            # anyone can see.
            if self._first_moment and self._look:
                said = self.director.introduce(where, self._look)
                if said is not None:
                    appended.append(said)
                    opening = said
            # And then whoever is standing there gets to speak first if
            # they want to. Arriving somewhere and having to talk to the
            # air to find out you are not alone is the wrong way round: a
            # story should meet you. Only for people actually in the room
            # — this costs a bid each, once.
            if opening is not None and self.present():
                appended.extend(self.director.open_turn(opening))
            self.director.read_back()
        except Exception:
            self.director.forget_unread()
            self.store.rollback_turn()
            raise
        # Settled rather than left open. Nothing can take an opening back
        # — `/again` plays the last thing the *player* did, and they have
        # not done anything yet — and a turn left open is a story row the
        # library cannot see until somebody speaks.
        self.store.commit_turn()
        return self.pov(appended)

    def here(self) -> str:
        return self.director.current_location(self.user_character)

    def present(self) -> list[Character]:
        """Who the user's character can see is here with them.

        Derived by comparing against their own room, so it can only ever
        name someone standing in it. A client asking "who is here" must
        never be answered with where everyone in the scene is.
        """
        return co_present(
            self.user_character, self.characters, self.store.get_events(self.scene.id)
        )

    def pov(self, events: list[Event]) -> list[ProjectedEvent]:
        """What the user's character perceived of these events.

        The full log is projected (perception depends on where they were
        at the time), then narrowed to the events asked about. Anything
        they could not perceive is simply absent from the result — it is
        never included and marked, because a client that receives it can
        leak it.
        """
        all_events = self.store.get_events(self.scene.id)
        seqs = {event.seq for event in events}
        return [
            projected
            for projected in self.director.contexts.project(self.user_character, all_events)
            if projected.event.seq in seqs
        ]

    def perceived_so_far(self) -> list[ProjectedEvent]:
        """The whole scene as this character experienced it — what a
        client needs to catch up on reconnect."""
        return self.director.contexts.project(
            self.user_character, self.store.get_events(self.scene.id)
        )

    # --- Turns, and taking one again -----------------------------------

    def _play(self, take: Callable[[], list[ProjectedEvent]]) -> list[ProjectedEvent]:
        """Run one player action as a single unit of work.

        Opening a turn settles the one before it, so the take that is
        still discardable is always the most recent — exactly the one a
        player would want back.

        A take that raises is thrown away whole, and the scene is left
        exactly where it stood. Half a turn is the worst outcome
        available: a model that failed on the third of five characters
        would otherwise leave two of them having heard something the
        others never will, permanently, in the file. The machinery for
        this is the same savepoint `/again` uses — the only new part is
        that a failure counts as a reason to use it.
        """
        with self._alone:
            return self._take(take)

    def _take(self, take: Callable[[], list[ProjectedEvent]]) -> list[ProjectedEvent]:
        self.store.begin_turn()
        self.turn_started_at = self.store.next_seq(self.scene.id)
        self.ended_at_turn_start = self.ended()
        self._turns_before_take = self.turns_played
        was_playable = self._last_take
        self.turns_played += 1
        self.takes_played += 1
        self._last_take = take
        # Inside the turn, so a take that is thrown away does not leave
        # the library claiming it happened.
        self.store.touch_story(self.scene.id, self.turns_played)
        try:
            played = take()
            # What everybody made of the turn, asked once each now that it
            # is over. Inside the take, so a model that fails here throws
            # the turn away whole like any other failure.
            self.director.read_back()
            return played
        except Exception:
            self.director.forget_unread()
            self.store.rollback_turn()
            self.turns_played = self._turns_before_take
            self.takes_played -= 1
            # A take that never landed is not one to offer back: `/again`
            # still means the last moment that actually happened.
            self._last_take = was_playable
            raise

    def use(
        self,
        llm: LLMClient | None,
        workers: int | None = None,
        interpret_beliefs: bool | None = None,
        direct_beats: bool | None = None,
    ) -> None:
        """Change which model answers, mid-story.

        Four objects hold the client — the session, the director, the
        context builder and the narrator — and a change that reached
        three of them would leave a character still talking to the old
        endpoint. Nothing about the story moves: the log, the beliefs and
        the trust are all the engine's, and the model is only who is
        asked next.
        """
        self.llm = llm
        self.director.llm = llm
        self.director.contexts.llm = llm
        self.director.narrator.llm = llm
        if workers is not None:
            self.director.workers = workers
        if interpret_beliefs is not None:
            self.director.interpret_beliefs = interpret_beliefs
        if direct_beats is not None:
            self.director.direct_beats = direct_beats

    def close(self) -> None:
        """Settle the scene and let go of the database.

        The open turn is uncommitted on purpose — that is what makes it
        discardable — so somebody has to say when play is over. Nothing
        did, and the last turn of every session on a file database was
        silently lost: eight events in the process, four on disk.

        Idempotent, so a client can call it on every exit path without
        checking which one it took.
        """
        self.store.commit_turn()

    def __enter__(self) -> Session:
        return self

    def __exit__(self, *_exc) -> None:
        self.close()

    def rewind_to(self, seq: int) -> list[ProjectedEvent]:
        """Take the scene back to just after `seq`, and put right what
        the events after it had moved.

        `/again` throws away the last take; this throws away as much as
        the player wants, which is the thing every other app in this
        category has and this one did not. A model has a bad turn, or a
        good one three turns ago went somewhere they did not want, and
        the only recourse was to keep typing into a scene that was
        already spoiled.

        Three kinds of state, and only one of them is a delete:

        * **The log** is append-only and stays that way. The events after
          `seq` are marked withdrawn, so every read of the scene stops
          returning them and they are still on disk as a record of what
          was played.
        * **What was made of them** — beliefs, rehearsals, readings — is
          deleted outright. It is not the record of what happened, it is
          somebody's impression of it, and the impression of a moment
          that has been taken back is nothing.
        * **What they moved** — trust, interaction counts, closed goals —
          is neither a row to delete nor a record to keep. It is put back
          to the authored values and played forward again over what is
          left of the log, using the same deterministic rules that moved
          it in the first place. No model call: the expensive half of
          absorbing an event is the private reading, and the readings
          that survive are already written down.
        """
        with self._alone:
            return self._rewind(seq)

    def _rewind(self, seq: int) -> list[ProjectedEvent]:
        self.store.commit_turn()
        withdrawn = self.store.withdraw_after(self.scene.id, seq)
        if withdrawn:
            self._replay_regard()
        # The take that was discardable belonged to a turn that no longer
        # exists, so there is nothing left to say "again" to.
        self._last_take = None
        self.turns_played = sum(
            1
            for event in self.store.get_events(self.scene.id)
            if event.actor_id == self.user_character.id and event.kind == "utterance"
        )
        self.store.touch_story(self.scene.id, self.turns_played)
        return self.perceived_so_far()

    def _replay_regard(self) -> None:
        """Rebuild everything the log *moved* rather than wrote.

        Trust drifts toward a floor each time somebody is seen refusing
        to answer, interactions count up, goals close when their subject
        is finally heard. All three are pure functions of what each
        character perceived, so they can be reset and replayed — and they
        have to be, because a delete cannot undo an increment.
        """
        for character in self.characters.values():
            self.store.forget_relationships(character.id)
            self.store.reopen_goals(character.id)
        begin_scene(self.store, self.characters)

        events = self.store.get_events(self.scene.id)
        for upto in range(1, len(events) + 1):
            so_far = events[:upto]
            newest_seq = so_far[-1].seq
            for character in self.characters.values():
                projected = self.director.contexts.project(character, so_far)
                if not projected or projected[-1].event.seq != newest_seq:
                    continue
                newest = projected[-1]
                actor_id = newest.event.actor_id
                if actor_id and actor_id != character.id:
                    self.store.bump_interaction(character.id, actor_id)
                if not character.is_user:
                    witnessed_withholding(self.store, character.id, newest)
                close_reached_goals(self.store, character, projected, self.world)

    @property
    def steering(self) -> str:
        return self.director.steering

    def steer(self, note: str) -> str:
        """Tell the director what you want out of this.

        Not a line anybody says and not a command the engine obeys: a
        standing preference about tone and pace, read by the two things
        that decide what happens to a room and how it is described. It
        never reaches a character — `fabula.steering` says why at length,
        and it is the most important sentence in this feature.
        """
        note = cleaned(note)
        self.director.steering = note
        self.director.narrator.steering = note
        self.store.set_steering(note)
        return note

    def watch(self, watching) -> None:
        """Be told which agent is being asked something, as it happens.

        A key and nothing else — see `fabula.llm.Watched` for why it can
        never be the text. Wrapping rather than threading a callback
        through nine call sites, so the engine below this line does not
        know anybody is looking.
        """
        # Unwrapped first, so watching twice does not nest a wrapper in
        # a wrapper and report every call once per layer.
        inner = self.llm.inner if isinstance(self.llm, Watched) else self.llm
        if inner is None:
            return
        self.use(Watched(inner, watching) if watching else inner)

    def follow(self, perceived) -> None:
        """Be handed each thing this character perceives, as it happens.

        A turn used to reach the player whole, at the end: the first
        answer existed a third of the way in and sat unseen while
        everybody else had their go, the room filed its memories and the
        clock moved elsewhere. Measured across four worlds at 300 ms a
        call, the first line existed at 0.5s and was shown at 1.6s.

        This is not token streaming, and the difference is the whole
        point (`fabula.llm.Watched` says why that one is closed). An
        event is in the log only once every check on it has passed — the
        secret-keeping guard, the invented-fact guard, the repeat guard —
        so what is handed over here is exactly what the turn would have
        returned, earlier. The one thing that can still undo it is the
        turn failing, and a failed take is rolled back whole; whoever is
        showing these has to say so, the way a retake already does.

        Through the same projection as everything else, one event at a
        time, so what arrives here is what `perceived_so_far` would say.
        """
        self._following = perceived
        self.store.on_append = self._appended if perceived else None

    def _appended(self, event: Event) -> None:
        following = self._following
        # The store outlives a scene — the next one is the same file — so
        # an event for another scene is not this session's to report.
        if following is None or event.scene_id != self.scene.id:
            return
        for projected in self.pov([event]):
            following(projected)

    def can_regenerate(self) -> bool:
        return self._last_take is not None

    def regenerate(self) -> list[ProjectedEvent]:
        """Throw the last take away and play it again.

        The player is a director calling "again", not a player being
        asked to approve the world — which is why nothing in the engine
        stops to ask permission before changing something. It acts, and
        this is how the take gets rejected.

        Everything durable lives in one connection, so discarding the
        savepoint undoes the whole turn at once: the events, the beliefs
        encoded from them, the readings, the rehearsals, the interaction
        counts, and any trust that moved. The scene is left exactly where
        it stood, down to the sequence number, so the retake occupies the
        slot the discarded one did rather than being pasted after it.
        """
        if self._last_take is None:
            raise ValueError("nothing has been played yet")
        take = self._last_take
        self.store.rollback_turn()
        # A retake is the same turn played again, not a second one. The
        # rollback puts the saved count back on disk; without this the
        # session's own counter would carry on climbing and the next
        # turn would write the inflated number over it.
        self.turns_played = self._turns_before_take
        return self._play(take)

    def say(self, text: str) -> list[ProjectedEvent]:
        """The whole turn as this character perceived it, their own line
        included. Trimming the echo is a presentation choice, so it
        belongs to the client — a session that withheld a perceived event
        would hand different transcripts to different clients."""
        def take() -> list[ProjectedEvent]:
            event = self.director.build_event(
                "utterance", self.user_character.id, self.here(), text
            )
            return self.pov(self.director.run_turn(event))

        return self._play(take)

    def move(self, room_id: str) -> list[ProjectedEvent]:
        here = self.here()
        found = find_room(self.world, room_id)
        if found is None:
            # Not a place the author wrote. In a world that allows it, the
            # map grows: a school has corridors, and answering "there is
            # no library to go to" is answering with the scaffolding.
            room = discover(
                self.world, room_id, here, self.store, self.director.narrator
            )
            if room is None:
                raise ValueError(f"there is no room {room_id!r} in this world")
            found = room.id
        room_id = found
        if room_id == here:
            return []
        def take() -> list[ProjectedEvent]:
            # The room you are walking out of, first. Without it, moving
            # was half an event: the people you left behind perceived
            # nothing, so somebody sitting at the table with you did not
            # see you stand up and go.
            leaving = self.director.leaves(self.user_character, here, room_id)
            arrival = self.director.build_event(
                "arrival",
                self.user_character.id,
                room_id,
                f"{self.user_character.name} comes in from {self.world.room_name(self.here())}.",
                audibility="adjacent",
            )
            played = self.director.run_turn(arrival)
            # Walking in is looking. Whatever happened in here while they
            # were somewhere else is a coarse stub until somebody is
            # standing in the room to see it, and until now the only
            # thing that expanded one was the player thinking to press
            # "look around" — so the payoff of the whole off-screen
            # machinery was behind a button, in a room they had no
            # reason to suspect. Arriving is reason enough.
            #
            # The departure goes back with the rest. It was left out, so a
            # live transcript and the same transcript after a reload
            # disagreed by one line; whether to show it is the client's
            # call, as trimming the player's own echo always has been.
            return self.pov([leaving] + played + self._notices())

        return self._play(take)

    def _notices(self) -> list[Event]:
        """Expand the coarse off-screen events waiting where this
        character is standing.

        One narration each, once — `materialize` marks them so a room is
        never re-read — and only from inside the room, which is what
        keeps this a perception rather than a report.
        """
        seen = []
        for summary in self.director.unmaterialized_here(self.user_character):
            event = self.director.materialize(summary, self.user_character)
            if event is not None:
                seen.append(event)
        return seen

    def next_scene(self) -> str | None:
        """The scene this one leads to, given what happened in it.

        Nowhere, when the story is being played open-ended. Not because
        the successors stopped resolving — they would — but because being
        moved out of a story you are living in is the seam this way of
        playing exists to not have.
        """
        if self.director.open_ended:
            return None
        events = self.store.get_events(self.scene.id)
        return next_scene(
            self.scene.next,
            scene_state(events, self.characters, self.world),
            self.world.facts,
        )

    def go_on(self) -> Session | None:
        """Open the next scene of the story on the same store.

        A new `Session`, because the cast, the map positions and the
        director are all the next scene's rather than this one's — but the
        same store, so everybody arrives carrying what the last scene did
        to them, aged on the way in. The open turn is settled first: this
        is a seam in the story, and the take before it is no longer one
        the player can ask to have again.
        """
        following = self.next_scene()
        if following is None:
            return None
        self.close()
        # Crossing the seam is itself progress worth saving: a player who
        # finishes a scene and stops must be resumed into the scene they
        # reached, not handed back the one they just played out.
        self.store.touch_story(following, self.turns_played)
        return Session.open(
            self.world_dir,
            following,
            llm=self.llm,
            interpret_beliefs=self.director.interpret_beliefs,
            store=self.store,
            workers=self.director.workers,
            direct_beats=self.director.direct_beats,
            open_ended=self.director.open_ended,
            # The names they chose go on into the next scene. Without
            # this, the sister who called you Wren all evening called you
            # Elena again the next morning.
            player=self.player,
        )

    def keeping(self) -> list[str]:
        """What the player's character is in on, as somebody would say it:
        the first keyword of each fact they protect. Theirs to know — it is
        what makes them one of the ring rather than its mark — and nothing
        anybody else protects is ever in it."""
        facts = self.world.facts
        return [
            facts[fact_id].keywords[0]
            for fact_id in self.user_character.protects
            if fact_id in facts and facts[fact_id].keywords
        ]

    def items_here(self) -> list[Item]:
        """What is in this room to be read."""
        return self.world.items_in(self.here())

    def read(self, wanted: str) -> list[ProjectedEvent]:
        """Read something in this room.

        Two events, because reading is two things. The room sees you open
        it — an ordinary action, perceived by whoever is standing there.
        What it says is private and addressed to you, so the same
        perception rules that keep a conversation in one room keep the
        contents in one pair of eyes.

        It follows for free that reading a file is not the same as saying
        what is in it: the private event's only perceiver is its own
        actor, so nothing counts it as spoken and an arc waiting for
        somebody to say it out loud is still waiting.
        """
        item = self.world.find_item(self.here(), wanted)
        if item is None:
            raise ValueError(f"there is no {wanted!r} here")

        def take() -> list[ProjectedEvent]:
            you = self.user_character
            here = self.here()
            opened = self.store.append_event(
                self.director.build_event(
                    "action",
                    you.id,
                    here,
                    self.world.phrasing.say("opens", name=you.name, thing=item.name),
                    metadata={"opened": item.id},
                )
            )
            self.director._absorb()
            contents = self.store.append_event(
                self.director.build_event(
                    "action",
                    you.id,
                    here,
                    item.text.strip(),
                    audibility="private",
                    addressed_to=[you.id],
                    metadata={"read": item.id},
                )
            )
            self.director._absorb()
            return self.pov([opened, contents])

        return self._play(take)

    def ended(self) -> bool:
        """Has this scene reached its declared end condition?

        Advisory rather than enforced: the engine does not lock the scene,
        it reports that the thing the author was building toward has
        happened. What a client does with that — offer the reveal, roll
        credits, keep going — is the client's call.

        Never, when the story is being played open-ended. The end
        condition is still a true thing about the log and the reveal will
        still say the secret came out; it is just not an *ending* any
        more, because nobody asked for one.
        """
        if self.director.open_ended:
            return False
        events = self.store.get_events(self.scene.id)
        return has_ended(
            self.scene.end_condition,
            scene_state(events, self.characters, self.world),
            self.world.facts,
        )

    def pending_skip(self) -> int | None:
        """How long the next derived skip would be, so a client can ask
        the user before spending their character's time."""
        return self.director.pending_skip()

    def wait(self, consent: Callable[[int], bool] | None = None) -> list[ProjectedEvent]:
        return self._play(lambda: self.pov(self.director.advance_time(consent=consent)))

    def look(self) -> list[ProjectedEvent]:
        """Take in the room: coarse off-screen events here expand into
        what is visible now.

        Still worth having after `move` does it on arrival — a room can
        acquire something to notice while somebody is standing in it,
        and looking again is how they find it."""
        return self._play(lambda: self.pov(self._notices()))
