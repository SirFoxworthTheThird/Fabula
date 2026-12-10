"""A whole world as one file somebody can hand to somebody else.

A character card carries one person. What this app has that a card
cannot hold is everything around them: the rooms, the facts somebody is
keeping, the pressures, the scenes and where they lead. Until now the
only way to give a friend a world was to tell them which directory to
copy, which is not a thing the audience for this app does.

A `.fabula` file is a zip of the same YAML an author writes and the art
it names — nothing else. No stories: what you played is yours, and a
world handed on starts fresh for whoever opens it.

Opening one is taking a file off the internet and putting it on the
shelf, so it is read the way anything from outside is:

* only names that a world is made of are taken out of it — the YAML
  files a world has, and images — and every one is written by this code
  under a name it has checked, never extracted by path;
* it is bounded, by the size of what arrives and by what it unpacks to,
  because a zip header can lie about the second;
* and nothing reaches the shelf that `fabula.inspect` has not read: a
  world that does not load, or loads and cannot be played, is deleted
  rather than offered.

What it cannot check is the prose. A world is words that reach a model
as the story, and somebody else wrote these; the same is true of every
world on the shelf, the shipped ones included, and of every card.
"""
from __future__ import annotations

import io
import json
import re
import shutil
import tempfile
import zipfile
from pathlib import Path
from typing import NamedTuple

import yaml

from fabula.art import KINDS
from fabula.discovery import slug
from fabula.inspect import complaints

SUFFIX = ".fabula"
FORMAT = 1
# What arrives, and what it may unpack to. The shipped worlds are under
# 40 KB each; these leave room for somebody's own art and not for a bomb.
MAX_BYTES = 16 * 1024 * 1024
MAX_UNPACKED = 32 * 1024 * 1024
MAX_FILES = 400

MANIFEST = "fabula.json"
_NAME = r"[A-Za-z0-9][A-Za-z0-9_.\-]{0,79}"
_IMAGE = "|".join(re.escape(kind.lstrip(".")) for kind in KINDS)
# Everything a world is made of, and nothing else. Images may sit at the
# top or one folder down, which is where an `image:` points in practice.
WANTED = re.compile(
    rf"^(?:world\.yaml|pressures\.yaml"
    rf"|(?:characters|scenes)/{_NAME}\.ya?ml"
    rf"|(?:{_NAME}/)?{_NAME}\.(?i:{_IMAGE}))$"
)


class NotAWorld(ValueError):
    """The file is not a world this app can put on the shelf."""


def pack(world_dir: Path) -> bytes:
    """The world as one file.

    The YAML that makes it up, and the art its world and its people name.
    Not every image in the folder: a world that has had its cards written
    out has a folder of them, and they are a copy of what is already here.
    """
    world_dir = Path(world_dir).resolve()
    if not (world_dir / "world.yaml").is_file():
        raise NotAWorld(f"{world_dir.name} is not a world")
    files = [world_dir / "world.yaml"]
    if (world_dir / "pressures.yaml").is_file():
        files.append(world_dir / "pressures.yaml")
    for folder in ("characters", "scenes"):
        files.extend(sorted((world_dir / folder).glob("*.yaml")))
    files.extend(_art(world_dir))

    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr(MANIFEST, json.dumps({"format": FORMAT, "world": world_dir.name}))
        for path in files:
            name = path.relative_to(world_dir).as_posix()
            if WANTED.match(name):
                archive.writestr(name, path.read_bytes())
    return out.getvalue()


def _art(world_dir: Path) -> list[Path]:
    from fabula.art import authored
    from fabula.loader import load_characters, load_world

    named = [load_world(world_dir).image]
    named.extend(person.image for person in load_characters(world_dir).values())
    found = []
    for image in named:
        served = authored(world_dir, image)
        if served is not None and served[0] not in found:
            found.append(served[0])
    return found


class Arrived(NamedTuple):
    world_dir: Path
    # It was already on the shelf, exactly as sent, and nothing was added.
    already: bool = False


def unpack(data: bytes, worlds_root: Path) -> Arrived:
    """Put a shared world on the shelf, and say where.

    Raises `NotAWorld` with the reason when it cannot be: not a world
    file, too large, or a world that does not load or cannot be played.
    In every one of those cases nothing is left on the shelf.
    """
    if len(data) > MAX_BYTES:
        raise NotAWorld("that file is too large to be a world")
    try:
        archive = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile:
        raise NotAWorld("that is not a world file")

    with archive, tempfile.TemporaryDirectory() as scratch:
        staged = Path(scratch) / "world"
        staged.mkdir()
        _extract(archive, staged)
        if not (staged / "world.yaml").is_file():
            raise NotAWorld("that file has no world in it")
        arrived = _place(staged, Path(worlds_root), _named(staged))
        if arrived.already:
            return arrived
        found = complaints(staged)
        if found:
            raise NotAWorld("that world cannot be played: " + "; ".join(found[:3]))
        Path(worlds_root).mkdir(parents=True, exist_ok=True)
        shutil.copytree(staged, arrived.world_dir)
    return arrived


def _place(staged: Path, worlds_root: Path, wanted: str) -> Arrived:
    """Where on the shelf this goes — beside one of the same name, never
    over it, because somebody handing you back your own world is not a
    reason to lose your edits to it. And nowhere at all when it is
    already there exactly as sent: opening the same file twice is not two
    worlds, and a shelf showing the same title twice is a broken shelf."""
    sent = (staged / "world.yaml").read_bytes()
    for number in range(1, 100):
        name = wanted if number == 1 else f"{wanted}_{number}"
        (staged / "world.yaml").write_bytes(sent)
        _rename(staged, name, number)
        candidate = worlds_root / name
        if not candidate.exists():
            return Arrived(candidate)
        if _same(staged, candidate):
            return Arrived(candidate, already=True)
    raise NotAWorld(f"there are already too many worlds called {wanted}")


def _same(staged: Path, existing: Path) -> bool:
    """Every file that was sent is there, byte for byte, and the world is
    made of the same YAML. Anything else in the folder on the shelf —
    exported cards, a picture nobody names — is not part of what was
    shared and does not make it a different world."""
    def written(root: Path) -> set[str]:
        return {name for name in _files(root) if name.endswith((".yaml", ".yml"))}

    if written(staged) != written(existing):
        return False
    return all(
        (existing / name).is_file() and (existing / name).read_bytes() == path.read_bytes()
        for name, path in _files(staged).items()
    )


def _files(root: Path) -> dict[str, Path]:
    return {
        path.relative_to(root).as_posix(): path for path in root.rglob("*") if path.is_file()
    }


def _extract(archive: zipfile.ZipFile, into: Path) -> None:
    manifest = _manifest(archive)
    if manifest.get("format", FORMAT) > FORMAT:
        raise NotAWorld("that world was made by a newer version of Fabula")
    entries = [info for info in archive.infolist() if not info.is_dir()]
    if len(entries) > MAX_FILES:
        raise NotAWorld("that file has too many things in it to be a world")
    unpacked = 0
    for info in entries:
        if not WANTED.match(info.filename):
            # Not part of a world — a manifest, a folder of exported cards,
            # what an archiver leaves behind. Left where it is.
            continue
        # Read to a limit rather than trusting the size the header claims.
        with archive.open(info) as source:
            body = source.read(MAX_UNPACKED - unpacked + 1)
        unpacked += len(body)
        if unpacked > MAX_UNPACKED:
            raise NotAWorld("that world unpacks to more than a world should")
        target = into / info.filename
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(body)


def _manifest(archive: zipfile.ZipFile) -> dict:
    try:
        with archive.open(MANIFEST) as source:
            found = json.loads(source.read(4096))
    except (KeyError, ValueError):
        return {}
    return found if isinstance(found, dict) else {}


def _named(staged: Path) -> str:
    try:
        world = yaml.safe_load((staged / "world.yaml").read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, yaml.YAMLError) as unreadable:
        raise NotAWorld(f"that world does not load: {unreadable}")
    if not isinstance(world, dict):
        raise NotAWorld("that world does not load")
    return slug(str(world.get("id") or world.get("title") or ""))[:40] or "world"


def _rename(staged: Path, world_id: str, number: int = 1) -> None:
    """A world's id is the directory it lives in. One that arrived beside
    another of the same name is a second world, and has to say so — in
    its title too, or the shelf shows two of the same thing."""
    path = staged / "world.yaml"
    world = yaml.safe_load(path.read_text(encoding="utf-8"))
    if world.get("id") == world_id and number == 1:
        return
    world["id"] = world_id
    if number > 1:
        world["title"] = f"{world.get('title') or world_id} ({number})"
    path.write_text(yaml.safe_dump(world, sort_keys=False, allow_unicode=True), encoding="utf-8")
