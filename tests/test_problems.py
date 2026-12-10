"""What is on disk and could not be put on the shelf, said out loud.

A story file that will not open, or a world that will not load, is left
off the shelf rather than taking the shelf down with it. That part was
always right. What was wrong is that it was left off *silently* — a bare
`except: continue` — so a player's story vanished with no word about
where it went, and an author's world simply did not appear.
"""
import shutil

from fastapi.testclient import TestClient

from fabula.api import create_app
from fabula.cli import show_library
from fabula.library import Library
from fabula.llm import FakeLLM
from fabula.shelf import SHIPPED


def a_shelf(tmp_path):
    worlds = tmp_path / "worlds"
    shutil.copytree(SHIPPED / "ashgrove", worlds / "ashgrove")
    library = Library(root=tmp_path / "stories", worlds_root=worlds)
    library.start("ashgrove", "the_dinner", llm=FakeLLM()).close()
    return worlds, library


def test_a_story_file_that_will_not_open_is_named_with_the_reason(tmp_path):
    _, library = a_shelf(tmp_path)
    (library.root / "0123456789ab.sqlite").write_bytes(b"this is not a database")

    cards = library.list()

    assert len(cards) == 1, "the readable one is still listed"
    assert [name for name, _ in library.skipped] == ["0123456789ab.sqlite"]
    assert library.skipped[0][1], "and there is a reason"


def test_the_terminal_says_so_when_you_ask_for_your_stories(tmp_path, capsys):
    _, library = a_shelf(tmp_path)
    (library.root / "0123456789ab.sqlite").write_bytes(b"not a database")

    show_library(library)

    out = capsys.readouterr().out
    assert "could not open" in out and "0123456789ab.sqlite" in out


def test_the_shelf_says_which_story_and_which_world_and_why(tmp_path):
    worlds, library = a_shelf(tmp_path)
    (library.root / "0123456789ab.sqlite").write_bytes(b"not a database")
    broken = worlds / "half_written"
    broken.mkdir()
    (broken / "world.yaml").write_text("id: half_written\nrooms: [this is not a map\n")

    app = create_app(worlds_root=worlds, llm=FakeLLM(), library_root=library.root,
                     settings_path=tmp_path / "s.json")
    with TestClient(app) as client:
        found = client.get("/problems").json()
        shelf = [world["id"] for world in client.get("/catalogue").json()]

    assert [p["name"] for p in found["stories"]] == ["0123456789ab.sqlite"]
    assert [p["name"] for p in found["worlds"]] == ["half_written"]
    assert all(p["why"] for p in found["stories"] + found["worlds"])
    assert shelf == ["ashgrove"], "and the rest of the shelf is still there"


def test_a_clean_shelf_has_nothing_to_say(tmp_path):
    worlds, library = a_shelf(tmp_path)
    app = create_app(worlds_root=worlds, llm=FakeLLM(), library_root=library.root,
                     settings_path=tmp_path / "s.json")
    with TestClient(app) as client:
        assert client.get("/problems").json() == {"stories": [], "worlds": []}


def test_the_client_shows_it_as_text(tmp_path):
    """A file name or an error message is not markup."""
    page = (SHIPPED.parent / "web" / "index.html").read_text(encoding="utf-8")
    body = page[page.index("async function showProblems"):page.index("async function showShelf")]
    assert "textContent" in body and "innerHTML" not in body
