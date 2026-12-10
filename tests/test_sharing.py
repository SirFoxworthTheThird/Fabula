"""A whole world as one file somebody can hand to somebody else.

Two things are tested here as much as the feature: that opening a file
off the internet can only ever put a world on the shelf — nothing
outside it, nothing that is not part of a world, nothing too large, and
nothing that cannot be played — and that what is handed over is the
world and never anybody's stories in it.
"""
import io
import json
import shutil
import zipfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import fabula.sharing as sharing
from fabula.api import create_app
from fabula.inspect import complaints
from fabula.llm import FakeLLM
from fabula.loader import load_characters, load_world
from fabula.session import Session
from fabula.sharing import NotAWorld, pack, unpack
from fabula.shelf import shipped_worlds

from tests.conftest import ASHGROVE


def _zip(entries: dict[str, bytes | str]) -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, body in entries.items():
            archive.writestr(name, body)
    return out.getvalue()


def _names(data: bytes) -> set[str]:
    return set(zipfile.ZipFile(io.BytesIO(data)).namelist())


def _shelf(tmp_path: Path) -> Path:
    shelf = tmp_path / "worlds"
    shelf.mkdir()
    return shelf


def _files(root: Path) -> set[str]:
    return {p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file()}


@pytest.mark.parametrize("world", shipped_worlds(), ids=lambda p: p.name)
def test_every_shipped_world_survives_being_handed_on(world, tmp_path):
    arrived = unpack(pack(world), _shelf(tmp_path)).world_dir

    assert complaints(arrived) == []
    assert load_world(arrived).rooms.keys() == load_world(world).rooms.keys()
    assert load_characters(arrived).keys() == load_characters(world).keys()
    assert sorted(p.name for p in (arrived / "scenes").iterdir()) == sorted(
        p.name for p in (world / "scenes").glob("*.yaml")
    )
    Session.open(arrived, sorted((arrived / "scenes").glob("*.yaml"))[0].stem, llm=FakeLLM())


def test_the_art_goes_with_it(tmp_path):
    arrived = unpack(pack(ASHGROVE), _shelf(tmp_path)).world_dir

    assert (arrived / load_world(ASHGROVE).image).read_bytes() == (
        ASHGROVE / load_world(ASHGROVE).image
    ).read_bytes()


def test_a_world_handed_on_has_none_of_your_stories_in_it(tmp_path):
    world = tmp_path / "ashgrove"
    shutil.copytree(ASHGROVE, world)
    (world / "cards").mkdir()
    (world / "cards" / "tomas.png").write_bytes(b"\x89PNG")
    (world / "story.db").write_bytes(b"what you played")
    (world / "notes.txt").write_text("private")

    names = _names(pack(world))

    assert names == {"fabula.json"} | {n for n in _files(world) if n.endswith((".yaml", ".svg"))}


def test_a_second_copy_goes_beside_the_first_and_says_it_is_another_world(tmp_path):
    shelf = _shelf(tmp_path)
    first = unpack(pack(ASHGROVE), shelf).world_dir
    (first / "world.yaml").write_text(
        (first / "world.yaml").read_text() + "\n# my own edits\n"
    )

    second = unpack(pack(ASHGROVE), shelf)

    assert not second.already
    assert second.world_dir.name == "ashgrove_2"
    world = load_world(second.world_dir)
    assert world.id == "ashgrove_2", "a world's id is the directory it lives in"
    assert world.name == f"{load_world(ASHGROVE).name} (2)", "and the shelf can tell them apart"
    assert "my own edits" in (first / "world.yaml").read_text(), "the first is left alone"


def test_opening_the_same_world_twice_is_still_one_world(tmp_path):
    """The shelf once showed two entries with identical text, one of which
    was not a world. Opening a file you already opened must not do it."""
    shelf = _shelf(tmp_path)
    first = unpack(pack(ASHGROVE), shelf)
    (first.world_dir / "cards").mkdir()
    (first.world_dir / "cards" / "tomas.png").write_bytes(b"exported since")

    again = unpack(pack(ASHGROVE), shelf)

    assert again.already and again.world_dir == first.world_dir
    assert [p.name for p in shelf.iterdir()] == ["ashgrove"]


def test_a_copy_opened_twice_is_one_copy(tmp_path):
    shelf = _shelf(tmp_path)
    unpack(pack(ASHGROVE), shelf)
    edited = tmp_path / "edited"
    shutil.copytree(ASHGROVE, edited)
    (edited / "world.yaml").write_text((edited / "world.yaml").read_text() + "\n# theirs\n")

    unpack(pack(edited), shelf)
    again = unpack(pack(edited), shelf)

    assert again.already and again.world_dir.name == "ashgrove_2"
    assert sorted(p.name for p in shelf.iterdir()) == ["ashgrove", "ashgrove_2"]


# --- what a file off the internet can and cannot do -----------------------


def test_nothing_comes_out_that_is_not_part_of_a_world(tmp_path):
    shelf = _shelf(tmp_path)
    world = {n: (ASHGROVE / n).read_bytes() for n in _files(ASHGROVE)}
    hostile = _zip({
        **world,
        "../escaped.yaml": "id: out",
        "../../escaped.png": b"x",
        "/tmp/absolute.png": b"x",
        "characters/../../escaped.yaml": "id: out",
        "run.py": "print('hello')",
        "characters/run.sh": "rm -rf ~",
        ".hidden.png": b"x",
        "a/b/too_deep.png": b"x",
    })

    arrived = unpack(hostile, shelf).world_dir

    assert _files(arrived) == set(world)
    assert {p.name for p in tmp_path.rglob("*escaped*")} == set()
    assert not Path("/tmp/absolute.png").exists()


def test_what_is_not_a_world_is_refused_and_leaves_nothing_behind(tmp_path):
    shelf = _shelf(tmp_path)
    for data, why in [
        (b"not a zip at all", "not a world file"),
        (_zip({"readme.txt": "hello"}), "no world"),
        (_zip({"world.yaml": "- just\n- a list\n"}), "does not load"),
        (_zip({"world.yaml": "id: [unclosed"}), "does not load"),
    ]:
        with pytest.raises(NotAWorld, match=why):
            unpack(data, shelf)

    assert list(shelf.iterdir()) == []


def test_a_world_that_cannot_be_played_is_not_offered(tmp_path):
    shelf = _shelf(tmp_path)
    world = {n: (ASHGROVE / n).read_bytes() for n in _files(ASHGROVE)}
    # A scene that names a room nobody wrote.
    world["scenes/the_dinner.yaml"] = (ASHGROVE / "scenes/the_dinner.yaml").read_text().replace(
        "kitchen", "nowhere_at_all"
    )

    with pytest.raises(NotAWorld, match="cannot be played"):
        unpack(_zip(world), shelf)

    assert list(shelf.iterdir()) == []


def test_a_file_that_unpacks_to_more_than_a_world_is_refused(tmp_path, monkeypatch):
    """A zip header can say anything about the size of what is inside, so
    what is read is counted rather than what is claimed."""
    shelf = _shelf(tmp_path)
    monkeypatch.setattr(sharing, "MAX_UNPACKED", 64 * 1024)
    world = {n: (ASHGROVE / n).read_bytes() for n in _files(ASHGROVE)}
    bomb = _zip({**world, "art/huge.png": b"\0" * (1024 * 1024)})
    assert len(bomb) < 64 * 1024, "small on the wire"

    with pytest.raises(NotAWorld, match="unpacks to more"):
        unpack(bomb, shelf)

    assert list(shelf.iterdir()) == []


def test_a_file_too_large_to_be_a_world_is_not_opened(tmp_path, monkeypatch):
    monkeypatch.setattr(sharing, "MAX_BYTES", 1024)
    with pytest.raises(NotAWorld, match="too large"):
        unpack(pack(ASHGROVE) + b"\0" * 2048, _shelf(tmp_path))


def test_a_world_from_a_newer_version_says_so(tmp_path):
    world = {n: (ASHGROVE / n).read_bytes() for n in _files(ASHGROVE)}
    newer = _zip({**world, "fabula.json": json.dumps({"format": sharing.FORMAT + 1})})

    with pytest.raises(NotAWorld, match="newer version"):
        unpack(newer, _shelf(tmp_path))


# --- over the wire ---------------------------------------------------------


@pytest.fixture
def client(tmp_path):
    worlds = tmp_path / "worlds"
    shutil.copytree(ASHGROVE, worlds / "ashgrove")
    return TestClient(create_app(
        worlds, llm=FakeLLM(),
        library_root=tmp_path / "stories", settings_path=tmp_path / "settings.json",
    ))


def test_a_world_can_be_downloaded_as_one_file(client):
    got = client.get("/worlds/ashgrove/file")

    assert got.status_code == 200
    assert got.headers["content-disposition"] == 'attachment; filename="ashgrove.fabula"'
    assert "world.yaml" in _names(got.content)


def test_a_shared_world_goes_on_the_shelf_and_can_be_played(client, tmp_path):
    edited = tmp_path / "theirs"
    shutil.copytree(ASHGROVE, edited)
    (edited / "world.yaml").write_text((edited / "world.yaml").read_text() + "\n# theirs\n")

    added = client.post(
        "/worlds", content=pack(edited), headers={"Content-Type": "application/octet-stream"}
    )

    assert added.status_code == 200
    assert added.json()["id"] == "ashgrove_2" and not added.json()["already"]
    assert "ashgrove_2" in {w["id"] for w in client.get("/catalogue").json()}
    started = client.post("/stories", json={"world": "ashgrove_2", "scene": "the_dinner"})
    assert started.status_code == 200


def test_a_world_already_on_the_shelf_is_not_added_again(client):
    data = client.get("/worlds/ashgrove/file").content

    added = client.post(
        "/worlds", content=data, headers={"Content-Type": "application/octet-stream"}
    )

    assert added.json()["id"] == "ashgrove" and added.json()["already"]
    assert [w["id"] for w in client.get("/catalogue").json()] == ["ashgrove"]


def test_a_file_that_is_not_a_world_is_refused_over_the_wire(client):
    refused = client.post(
        "/worlds", content=b"nope", headers={"Content-Type": "application/octet-stream"}
    )

    assert refused.status_code == 422
    assert "not a world file" in refused.json()["detail"]


def test_a_page_on_another_site_cannot_put_a_world_on_the_shelf(client):
    data = client.get("/worlds/ashgrove/file").content

    refused = client.post("/worlds", content=data + b"", headers={
        "Content-Type": "text/plain", "Origin": "https://some-site.example",
    })

    assert refused.status_code == 403
    assert [w["id"] for w in client.get("/catalogue").json()] == ["ashgrove"]


def test_a_world_that_is_not_on_the_shelf_cannot_be_downloaded(client):
    assert client.get("/worlds/nowhere/file").status_code == 404
    assert client.get("/worlds/..%2F..%2Fetc/file").status_code == 404


def test_a_worlds_pictures_are_only_ever_pictures(client):
    """An SVG is a document that can carry script, and it is served from
    the app's own origin. Opened at its URL, it must not run as the app."""
    for url in ("/worlds/ashgrove/cover", "/worlds/ashgrove/faces/tomas"):
        got = client.get(url)
        policy = got.headers["content-security-policy"]
        assert "sandbox" in policy and "default-src 'none'" in policy, url
        assert got.headers["x-content-type-options"] == "nosniff"


# --- from the terminal ------------------------------------------------------


def test_the_terminal_can_share_a_world_and_add_one(tmp_path, monkeypatch, capsys):
    from fabula.cli import main as cli_main

    worlds = tmp_path / "worlds"
    shutil.copytree(ASHGROVE, worlds / "ashgrove")
    monkeypatch.chdir(tmp_path)

    cli_main(["--worlds", str(worlds), "--share", "ashgrove"])
    elsewhere = tmp_path / "a friend's shelf"
    cli_main(["--worlds", str(elsewhere), "--add-world", str(tmp_path / "ashgrove.fabula")])

    said = capsys.readouterr().out
    assert (tmp_path / "ashgrove.fabula").is_file()
    assert "ashgrove is now on your shelf" in said and "fabula ashgrove the_dinner" in said
    assert complaints(elsewhere / "ashgrove") == []
