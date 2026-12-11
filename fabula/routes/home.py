"""The client page, and which model answers."""
from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse

from fabula import local
from fabula.env import ensure_key_file, key_file
from fabula.service import Service, service
from fabula.settings import Settings, describe
from fabula.wire import NewSettings

router = APIRouter()

# One directory up from here: the client lives beside the engine, not
# beside the routes.
CLIENT = Path(__file__).resolve().parent.parent / "web" / "index.html"


@router.get("/", response_class=HTMLResponse, include_in_schema=False)
def client() -> str:
    """The POV client (spec §12, M7). It renders what the character
    perceived — it has no access to the world log to render instead."""
    if not CLIENT.is_file():
        raise HTTPException(status_code=404, detail="client not installed")
    return CLIENT.read_text(encoding="utf-8")


@router.get("/settings")
def read_settings(svc: Service = Depends(service)) -> dict:
    """What a story started now would run on, and what the
    environment can and cannot reach. Never a credential: the keys
    this reports are names, and their values are not read here."""
    return dict(describe(svc.settings), pinned=svc.pinned)


@router.get("/settings/local")
def local_models(request: Request) -> dict:
    """Models already running on this machine, offered as choices.

    Only asked for when the shelf has no model to offer, so a player who
    has one set never pays for the look. The app's own port is skipped:
    it serves an OpenAI-compatible list of its own, and a story engine is
    not a model for a story engine.
    """
    own = request.url.port or (443 if request.url.scheme == "https" else 80)
    found = local.find(skip_ports=(own,))
    return {
        "servers": [found_one.server for found_one in found],
        "choices": [choice for found_one in found for choice in found_one.choices()],
    }


@router.post("/settings/key-file")
def open_key_file(request: Request) -> dict:
    """Make the key file if there is none, and open it in this machine's
    own text editor.

    For somebody who never opens a terminal: the file is hidden in a
    hidden folder, which Finder and Explorer both make awkward to create
    by hand. What is made is the template, every line a comment, and the
    key is then typed into *their* editor — so the app still never sees a
    credential through its own interface, and has nowhere to store one.
    Nothing about the file's contents comes back from here.

    Only for a request from this machine. A phone on the same network can
    play, if somebody chose to let it; it cannot make a window open on the
    computer.
    """
    client = request.client.host if request.client else ""
    if client not in local.LOOPBACK:
        raise HTTPException(status_code=403, detail="only from this computer")
    path = ensure_key_file(key_file())
    return {"path": str(path), "opened": _open_in_editor(path)}


def _open_in_editor(path: Path) -> bool:
    """Open a text file the way this operating system opens text files.
    Never fatal: a machine with no desktop still gets told where it is."""
    import subprocess
    import sys

    try:
        if sys.platform == "win32":
            subprocess.Popen(["notepad.exe", str(path)])
        elif sys.platform == "darwin":
            subprocess.Popen(["open", "-t", str(path)])
        else:
            subprocess.Popen(["xdg-open", str(path)])
        return True
    except OSError:
        return False


@router.put("/settings")
def write_settings(body: NewSettings, svc: Service = Depends(service)) -> dict:
    """Change it, for the stories opened from now on and for the ones
    already open.

    A model the environment cannot reach is refused rather than
    saved: accepting it would mean every story from here on failing
    at its first turn, several clicks away from the screen that
    caused it.
    """
    if svc.pinned:
        raise HTTPException(
            status_code=409,
            detail="the model was set on the command line for this run; "
                   "restart without --model to choose it here",
        )
    wanted = Settings(
        model=body.model.strip(),
        api_base=body.api_base.strip(),
        fast_model=body.fast_model.strip(),
        fast_api_base=body.fast_api_base.strip(),
        player_name=body.player_name.strip(),
        player_look=body.player_look.strip(),
        interpret=body.interpret,
        direct=body.direct,
        workers=max(1, min(body.workers, 32)),
    )
    unreachable = wanted.unreachable()
    if unreachable:
        raise HTTPException(status_code=400, detail=unreachable)

    settings = svc.settings
    settings.model = wanted.model
    settings.api_base = wanted.api_base
    settings.fast_model = wanted.fast_model
    settings.fast_api_base = wanted.fast_api_base
    settings.player_name = wanted.player_name
    settings.player_look = wanted.player_look
    settings.interpret = wanted.interpret
    settings.direct = wanted.direct
    settings.workers = wanted.workers
    settings.save(svc.settings_file)
    # A story already open changes model too. Nothing about it moves:
    # the log, the beliefs and the trust are the engine's; the model
    # is only who gets asked next.
    for entry in svc.live.values():
        entry.session.use(
            settings.client(), settings.workers, settings.interpret, settings.direct
        )
    return dict(describe(settings), pinned=svc.pinned)
