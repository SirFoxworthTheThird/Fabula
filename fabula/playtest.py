"""Run a scripted scene and print it for reading.

The spec gates everything on M0: *if this scene is not compelling in a
terminal, nothing built later will save it.* That is a judgment a person
has to make, but it should not require playing by hand every time
something changes. This runs a fixed script against a real model and
prints the transcript, so the judgment is repeatable and diffable.

**This is an author's tool, and it is deliberately omniscient.** The
belief dump at the end shows every character's private store, which is
exactly what no player-facing client may ever do. It exists so you can
check that the asymmetry landed — that Maria really does not know — and
nothing here should be reused in a client.
"""
from __future__ import annotations

import argparse
import sys
from importlib.metadata import version
from pathlib import Path

from fabula.commands import run_command
from fabula.env import load_env_files
from fabula.llm import (
    LiteLLMClient,
    LLMClient,
    get_default_llm,
    missing_credentials,
)
from fabula.models import Character, ProjectedEvent
from fabula.recording import Recording, Replay
from fabula.concurrency import DEFAULT_WORKERS
from fabula.session import Session

# Presses on the secret, leaves the room, lets the world move without the
# player, and comes back to find it changed.
DEFAULT_SCRIPT = [
    "Tomás, you have been quiet all evening.",
    "What happened to Grandma's music box?",
    "/look",
    "/go study",
    "/wait",
    "/go kitchen",
    "/look",
]


def read_script(path: Path | None) -> list[str]:
    if path is None:
        return list(DEFAULT_SCRIPT)
    lines = []
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if line and not line.startswith("#"):
            lines.append(line)
    return lines


def format_line(projected: ProjectedEvent, characters: dict[str, Character]) -> str:
    event = projected.event
    if event.kind != "utterance" or projected.perception != "full":
        return f"    {projected.perceived_content}"
    actor = characters.get(event.actor_id) if event.actor_id else None
    return f"{(actor.name if actor else event.actor_id or '???'):>10}: {projected.perceived_content}"


def _client(model: str | None, api_base: str | None) -> LLMClient:
    if model:
        unreachable = missing_credentials(model, api_base)
        if unreachable:
            raise SystemExit(f"fabula-playtest: {unreachable}")
        return LiteLLMClient(model=model, api_base=api_base)
    return get_default_llm()


def playtest(
    world_dir: Path,
    scene_name: str,
    script: list[str],
    model: str | None = None,
    show_beliefs: bool = True,
    llm: LLMClient | None = None,
    api_base: str | None = None,
    interpret_beliefs: bool = True,
    workers: int = DEFAULT_WORKERS,
) -> None:
    if llm is None:
        llm = _client(model, api_base)
    session = Session.open(
        world_dir, scene_name, llm=llm, interpret_beliefs=interpret_beliefs, workers=workers
    )
    you = session.user_character
    characters = session.characters

    print(f"=== {session.scene.id} ({session.scene.mode}) ===")
    print(f"{you.name}, in {session.world.room_name(session.here())}.")
    # Say plainly that the player character is on rails here. Fixed input
    # is what makes two runs comparable, but without a word about it the
    # transcript reads as though the protagonist keeps making the same
    # choices on her own.
    print(
        f"(scripted run: {you.name}'s lines are fixed, so runs can be compared. "
        "--script for your own; play freely with `python -m fabula.cli`.)\n"
    )
    # How the scene opened: its own first words, the room, and whoever
    # was standing there when it did. An author playtesting a scene has
    # to be able to read the thing they authored, and this harness was
    # starting the transcript at the player's first line.
    for projected in session.perceived_so_far():
        print(format_line(projected, characters))
    print()

    over = False
    for line in script:
        print(f"{you.name:>10}> {line}")
        outcome = run_command(session, line, consent=lambda _minutes: True)
        if outcome.quit:
            break
        if outcome.message:
            print(f"    ({outcome.message})")
        for projected in outcome.perceived:
            if projected.event.actor_id == you.id:
                continue  # already shown as the prompt line
            print(format_line(projected, characters))
        # Said once, where it happened. The script carries on — a run is
        # for reading, and the lines after an ending are still worth
        # comparing — but reading a transcript without being told where
        # the scene was over is how a missed ending gets mistaken for one
        # that never came.
        if not over and session.ended():
            over = True
            print(f"    *** the scene is over here ({session.scene.end_condition}) ***")
        print()

    session.close()  # settle the last turn before reading anything back

    if show_beliefs:
        print("=== what each character came away believing ===")
        print("(author's view — no client may ever show this)\n")
        for character in characters.values():
            beliefs = sorted(
                session.store.get_beliefs(character.id), key=lambda b: -b.salience
            )
            print(f"  {character.name} ({session.director.current_location(character)})")
            if not beliefs:
                print("    — nothing they thought worth keeping")
            for belief in beliefs[:8]:
                confidence = "sure" if belief.confidence >= 1.0 else "unsure"
                print(f"    [{belief.salience:.2f} {confidence:>6}] {belief.content}")
                if belief.interpretation:
                    # What they made of it, under what they perceived —
                    # the most useful thing on this page when you are
                    # deciding whether a character is reading the room.
                    print(f"    {'':>15} → {belief.interpretation}")
            print()


def main(argv: list[str] | None = None) -> None:
    # Read a local .env first, so a key in the file is available to
    # everything below. Only in an entry point: importing a library
    # should never mutate the process environment.
    load_env_files()
    parser = argparse.ArgumentParser(
        prog="fabula-playtest",
        description="Run a scripted scene and print it for reading.",
    )
    parser.add_argument("world_dir", type=Path, help="Path to worlds/<name>/")
    parser.add_argument("scene", help="Scene name (file stem under scenes/)")
    parser.add_argument("--script", type=Path, default=None, help="One command per line")
    parser.add_argument("--model", default=None, help="Any model id litellm understands")
    parser.add_argument("--api-base", default=None, help="An OpenAI-compatible endpoint")
    parser.add_argument("--no-beliefs", action="store_true", help="Transcript only")
    parser.add_argument(
        "--no-interpret",
        action="store_true",
        help="Skip the per-memory reading — most of a scene's model calls",
    )
    parser.add_argument(
        "--workers",
        type=int,
        default=DEFAULT_WORKERS,
        help="How many model calls a turn may have in flight at once (1 = one at a time)",
    )
    kept = parser.add_mutually_exclusive_group()
    kept.add_argument(
        "--record",
        type=Path,
        default=None,
        help="Write the model's answers to this file, to replay later without it",
    )
    kept.add_argument(
        "--replay",
        type=Path,
        default=None,
        help="Answer from a recording instead of a model (its script, unless --script)",
    )
    args = parser.parse_args(argv)

    script = read_script(args.script)
    interpret = not args.no_interpret
    llm: LLMClient | None = None
    if args.replay:
        llm = Replay(args.replay)
        if args.script is None:
            script = list(llm.about["script"])
        interpret = llm.about.get("interpret", interpret)
    elif args.record:
        if not args.model:
            raise SystemExit(
                "fabula-playtest: --record needs --model — there is nothing worth "
                "keeping in the offline stand-in's answers"
            )
        llm = Recording(
            _client(args.model, args.api_base),
            args.record,
            about={
                "world": args.world_dir.name,
                "scene": args.scene,
                "script": script,
                "interpret": interpret,
                # The model's name, so a reader knows whose prose this is.
                # Not the endpoint: that is somebody's machine.
                "model": args.model,
                "fabula": version("fabula"),
            },
        )

    playtest(
        args.world_dir,
        args.scene,
        script,
        model=args.model,
        show_beliefs=not args.no_beliefs,
        llm=llm,
        api_base=args.api_base,
        interpret_beliefs=interpret,
        workers=args.workers,
    )
    if isinstance(llm, Recording):
        llm.close()
        print(f"recorded to {args.record}", file=sys.stderr)
    if isinstance(llm, Replay):
        print(llm.report(), file=sys.stderr)


if __name__ == "__main__":
    main()
