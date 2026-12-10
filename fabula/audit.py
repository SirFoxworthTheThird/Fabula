"""Which of the engine's mechanisms an ordinary player ever reaches.

Not "is it correct" — every mechanism here has tests. "Does playing the
game get anywhere near it." Three times the same failure turned up: a
piece of machinery that worked, had tests, and that no route through the
app arrived at — off-screen life that had no trigger, items with no
button outside the terminal, an event kind nothing built. Correctness
tests cannot catch that, because each piece is correct.

So this plays every shipped scene the way a player would — talks,
presses on the secret by name, looks around, reads what is lying about,
walks next door, walks somewhere nobody wrote — once ending-bound and
once open-ended, and counts.

**Reached and produced are different questions, and the report keeps
them apart.** A fake model answers a request for a beat id with prose
and a request for a JSON situation with a paragraph, so a mechanism the
engine calls hundreds of times can produce nothing at all. Counted
together, that looks identical to machinery nothing calls; the first
audit made exactly that mistake and reported eight live guards as dead.

    fabula-audit                  # every shipped world, FakeLLM
    fabula-audit ashgrove         # one world
    fabula-audit --lines 30       # a longer game

This file was first written as a scratch script, lost with a container,
and is in the package now for that reason: the tool that found most of
this project's real bugs was the one thing not in the repository.
"""
from __future__ import annotations

import argparse
import collections
import contextlib
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from fabula.llm import FakeLLM, LLMClient

# Where each watched name is *called from*, not where it is defined: these
# modules import by name, and patching the definition misses every call.
# (module path, attribute, what it means when it produces something)
WATCHED: tuple[tuple[str, str, str], ...] = (
    ("fabula.bidding", "withholding_bid", "somebody deflects a direct question"),
    ("fabula.bidding", "among_keepers", "pressed by one of their own, with nobody else listening"),
    ("fabula.director", "invents_a_fact", "a line named a fact it should not have"),
    ("fabula.director", "close_reached_goals", "a goal closed"),
    ("fabula.session", "discover", "a room nobody wrote"),
    ("fabula.situations", "compose", "a situation was invented"),
    ("fabula.situations", "drifting", "the story drifted"),
    ("fabula.situations", "lull", "the room went quiet"),
)
DIRECTOR_METHODS: tuple[str, ...] = (
    "_gives_away", "_plays_the_player", "_already_said", "record_transmission",
    "materialize", "_resolve_offscreen", "_steps_out", "leaves", "advance_time",
    "_something_happens", "_fire", "pick_beat", "_heard_last",
)

# Beats that cannot be offered, on purpose. They need an arrival, a
# departure or a time skip as the turn loop's anchor, and the only ones
# that exist come from pressures (a pressure's effect is already prose,
# so it is never gilded) or from the house moving, which happens after
# the loop. Reaching them costs an arbitration round per move, measured
# and rejected. Listed so a *new* unreachable beat is what stands out.
KNOWN_UNREACHABLE_BEATS = frozenset({"arrival", "departure", "time_skip"})

TALK = ("Go on.", "You have been quiet.", "What is it?", "Say something.", "Please.")


@dataclass
class Report:
    reached: collections.Counter = field(default_factory=collections.Counter)
    produced: collections.Counter = field(default_factory=collections.Counter)
    # The beat the room was offered first, by kind.
    beats: collections.Counter = field(default_factory=collections.Counter)
    # A scene that could not be opened or played, and why.
    broken: list[str] = field(default_factory=list)
    names: list[str] = field(default_factory=list)

    def never_reached(self) -> list[str]:
        return [name for name in self.names if not self.reached[name]]

    def reached_but_empty(self) -> list[str]:
        """Called, and never produced anything — under a fake model this
        is usually the model, not the engine."""
        return [n for n in self.names if self.reached[n] and not self.produced[n]]


def _something(out) -> bool:
    return out is not None and out is not False and out != [] and out != {}


@contextlib.contextmanager
def _watching(report: Report):
    """Wrap every watched name to count calls and results, and put every
    one back afterwards — this runs inside a test suite, and a patch left
    in place would change what every later test sees."""
    import importlib

    from fabula import director

    undo: list[tuple[object, str, object]] = []

    def wrap(owner, attribute: str, name: str) -> None:
        real = getattr(owner, attribute)
        report.names.append(name)

        def counted(*args, **kwargs):
            report.reached[name] += 1
            out = real(*args, **kwargs)
            if _something(out):
                report.produced[name] += 1
                # The last-resort beat is handed over here rather than
                # through the list of offered ones.
                if attribute == "_heard_last" and isinstance(out, tuple):
                    report.beats[out[1].id] += 1
            return out

        undo.append((owner, attribute, real))
        setattr(owner, attribute, counted)

    for module_path, attribute, name in WATCHED:
        wrap(importlib.import_module(module_path), attribute, name)
    for method in DIRECTOR_METHODS:
        wrap(director.Director, method, f"director.{method}")

    real_available = director.available_beats

    def offered(*args, **kwargs):
        out = real_available(*args, **kwargs)
        if out:
            report.beats[out[0].id] += 1
        return out

    undo.append((director, "available_beats", real_available))
    director.available_beats = offered
    try:
        yield
    finally:
        for owner, attribute, real in reversed(undo):
            setattr(owner, attribute, real)


def play(session, lines: int) -> None:
    """A player who does what players do, in a fixed order."""
    world = session.world
    keywords = [k for fact in world.facts.values() for k in fact.keywords]
    for i in range(lines):
        if i == 8 and keywords:
            # Reporting having told somebody is its own event kind.
            session.say(f"I already told her about {keywords[0]}.")
        elif i == 10:
            # Somewhere the author never wrote. Most worlds refuse it,
            # which is the right answer; the ones that opt in grow a room.
            try:
                session.move("the boot room")
            except ValueError:
                pass
        elif i % 6 == 3 and keywords:
            # Press on the subject by name. Nothing content-dependent can
            # fire against a player who only ever says "Line 0."
            session.say(f"Tell me about {keywords[i % len(keywords)]}.")
        elif i % 6 == 4:
            session.look()
            for item in session.items_here():
                session.read(item.name)
        elif i % 6 == 5:
            elsewhere = [r for r in world.rooms if r != session.here()]
            if elsewhere:
                session.move(elsewhere[i % len(elsewhere)])
        else:
            session.say(TALK[i % len(TALK)])


def audit(
    world_dirs: list[Path],
    lines: int = 18,
    open_ended: tuple[bool, ...] = (False, True),
    llm_factory=FakeLLM,
) -> Report:
    """Play every scene of every world given and count what was reached."""
    from fabula.session import Session

    report = Report()
    with _watching(report):
        for world_dir in world_dirs:
            for path in sorted((world_dir / "scenes").glob("*.yaml")):
                for ended in open_ended:
                    where = f"{world_dir.name}/{path.stem}{' (open-ended)' if ended else ''}"
                    try:
                        llm: LLMClient = llm_factory()
                        session = Session.open(
                            world_dir, path.stem, llm=llm, open_ended=ended,
                            db_path=str(Path(tempfile.mkdtemp()) / "audit.sqlite"),
                        )
                    except Exception as refused:
                        report.broken.append(f"{where}: did not open — {refused}")
                        continue
                    try:
                        play(session, lines)
                    except Exception as broke:
                        report.broken.append(f"{where}: {type(broke).__name__}: {broke}")
                    finally:
                        session.close()
    return report


def render(report: Report) -> str:
    out = ["reached and produced something:"]
    for name in sorted(report.names, key=lambda n: -report.produced[n]):
        if report.produced[name]:
            out.append(f"  {report.reached[name]:6} {report.produced[name]:6}  {name}")
    empty = report.reached_but_empty()
    if empty:
        out.append("\nreached, never produced anything (under FakeLLM, usually the model):")
        out += [f"  {report.reached[n]:6}         {n}" for n in empty]
    never = report.never_reached()
    out.append("\nNEVER REACHED:" if never else "\nnothing went unreached")
    out += [f"         {n}" for n in never]
    from fabula.beats import LABELS

    out.append("\nthe beat the room was offered first:")
    out += [f"  {n:6}  {beat}" for beat, n in report.beats.most_common()]
    unused = [b for b in LABELS if not report.beats[b]]
    surprising = [b for b in unused if b not in KNOWN_UNREACHABLE_BEATS]
    expected = [b for b in unused if b in KNOWN_UNREACHABLE_BEATS]
    if surprising:
        out.append("BEATS NEVER OFFERED: " + ", ".join(surprising))
    if expected:
        out.append("never offered, by construction: " + ", ".join(expected))
    if report.broken:
        out.append("\nBROKE:")
        out += [f"  {line}" for line in report.broken]
    return "\n".join(out)


def main(argv: list[str] | None = None) -> None:
    from fabula.shelf import SHIPPED, shipped_worlds

    parser = argparse.ArgumentParser(
        prog="fabula-audit",
        description="Play every shipped scene as a player would and count which "
                    "mechanisms the ordinary path reaches.",
    )
    parser.add_argument("worlds", nargs="*", help="World names (default: every shipped world)")
    parser.add_argument("--lines", type=int, default=18, help="Player lines per scene")
    args = parser.parse_args(argv)
    chosen = [SHIPPED / name for name in args.worlds] if args.worlds else shipped_worlds()
    print(render(audit(chosen, lines=args.lines)))


if __name__ == "__main__":
    main()
