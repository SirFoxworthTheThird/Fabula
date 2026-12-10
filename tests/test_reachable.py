"""Mechanisms nothing in the ordinary path ever reaches.

Three times in two days the same failure turned up: a piece of machinery
that works, has tests, and that no route through the app arrives at.
Off-screen life, which had no trigger. Items, which had no button outside
the terminal. `departure`, an event kind with a beat, a narrator
instruction and a degraded template that nothing anywhere ever built.

Correctness tests do not catch this, because each piece is correct. What
catches it is asking, of every capability, *how does a player get here* —
and these are the two forms of that question cheap enough to ask on
every run.
"""
import ast
import re
from pathlib import Path

import pytest

from fabula.models import EventKind

ENGINE = Path(__file__).parent.parent / "fabula"
CLIENT = ENGINE / "web" / "index.html"


def source(*names):
    return "\n".join((ENGINE / name).read_text(encoding="utf-8") for name in names)


# --- every kind of event has something that makes one ---------------------

def test_every_event_kind_is_one_the_engine_can_produce():
    """`departure` sat in this list for the whole project with four
    places handling it and nothing building one, so the room you walked
    out of perceived nothing."""
    kinds = set(EventKind.__args__)
    engine = source("director.py", "session.py", "persistence.py")
    built = set(re.findall(r'build_event\(\s*"([a-z_]+)"', engine))

    assert kinds - built == set(), f"nothing ever builds: {sorted(kinds - built)}"


# --- every verb the terminal has, the browser has too ---------------------

TERMINAL_ONLY = {
    # Not story actions: the browser closes the tab and picks a story
    # from the shelf.
    "quit", "exit",
}


def terminal_verbs() -> set[str]:
    return {
        verb.lstrip("/")
        for verb in re.findall(r'"(/[a-z]+)"', (ENGINE / "commands.py").read_text())
    }


def _paths(routes) -> list[str]:
    """Every path the app answers, whether FastAPI has flattened an
    included router into the app (older versions) or kept it as a nested
    router of its own (0.166 and later)."""
    found = []
    for route in routes:
        if getattr(route, "path", None):
            found.append(route.path)
        nested = getattr(route, "routes", None) or getattr(
            getattr(route, "original_router", None), "routes", None
        )
        if nested:
            found += _paths(nested)
    return found


def test_every_verb_the_terminal_understands_has_a_way_in_from_the_browser(tmp_path):
    """`/read` was the terminal's and nowhere else for the life of the
    project, so every item in every world was unreachable from the app
    most people use.

    The service side asks the running app for its routes. The first
    version searched one file's text for them, and broke the day the
    endpoints moved into routers — a guard should check the thing, not
    where the thing used to be written down."""
    from fabula.api import create_app

    verbs = terminal_verbs() - TERMINAL_ONLY
    assert verbs, "the parser stopped looking like a parser"
    app = create_app(worlds_root=tmp_path, library_root=tmp_path / "s",
                     settings_path=tmp_path / "x.json")
    api = " ".join(f'{path}"' for path in _paths(app.routes))
    page = CLIENT.read_text(encoding="utf-8")

    # The names the two sides use for the same thing.
    ALSO = {"back": "rewind", "again": "regenerate", "retry": "regenerate",
            "on": "next", "go": "move", "look": "look"}
    missing = []
    for verb in sorted(verbs):
        named = ALSO.get(verb, verb)
        served = f'/{named}"' in api or f'/{named}",' in api
        offered = f'"{named}"' in page or f"{named}(" in page
        if not (served and offered):
            missing.append(f"{verb} (service: {served}, client: {offered})")

    assert not missing, "reachable from the terminal and nowhere else: " + "; ".join(missing)


# --- and nothing imported that nothing calls ------------------------------

def test_the_engine_imports_nothing_it_does_not_use():
    """Not tidiness. `choose_beat` was imported into the director and
    never called, which is what an abandoned path looks like from the
    outside — and the one that replaced it took a different route."""
    unused = []
    for path in sorted(ENGINE.glob("*.py")):
        text = path.read_text(encoding="utf-8")
        bound = set()
        for node in ast.walk(ast.parse(text)):
            if isinstance(node, (ast.Import, ast.ImportFrom)):
                for alias in node.names:
                    if alias.name != "*" and alias.name != "annotations":
                        bound.add(alias.asname or alias.name.split(".")[0])
        for name in sorted(bound):
            # Once in the file is the import line and nothing else. Counted
            # over the text rather than the tree so a name used only in a
            # docstring or a string annotation still counts as meant.
            if len(re.findall(rf"\b{re.escape(name)}\b", text)) <= 1:
                unused.append(f"{path.name}: {name}")

    assert not unused, "imported and never used: " + "; ".join(unused)
