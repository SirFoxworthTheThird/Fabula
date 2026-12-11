"""FastAPI service + SSE streaming (spec §12, M6).

This file builds the app and serves it, and that is all. What goes over
the wire is `fabula.wire`; the state a running app holds is
`fabula.service`; where requests arrive is `fabula.routes`; who is let in
at all is `fabula.door`.

The engine knows nothing about any of it. Everything goes through
`Session`, the same surface the CLI uses.
"""
from __future__ import annotations

import threading
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI

from fabula.door import Door
from fabula.env import load_env_files
from fabula.library import DEFAULT_ROOT, Library
from fabula.llm import LiteLLMClient, LLMClient, Routed, missing_credentials
from fabula.openai_shim import add_openai_shim
from fabula.routes import ROUTERS
from fabula.service import CARD_BYTES, LiveSession, Service
from fabula.settings import DEFAULT_SETTINGS, Settings
from fabula.shelf import stocked
from fabula.wire import (  # noqa: F401 — the names other code imports from here
    Retake,
    SceneState,
    Settled,
    StreamEvent,
    Trouble,
    Working,
    to_stream_events,
)

__all__ = [
    "CARD_BYTES", "LiveSession", "Retake", "SceneState", "Settled", "StreamEvent",
    "Trouble", "Working", "create_app", "free_port", "main", "serve", "to_stream_events",
]


def _warm_litellm() -> None:
    try:
        import litellm  # noqa: F401
    except Exception:  # pragma: no cover - depends on the install
        pass


def create_app(
    worlds_root: Path | None = None,
    llm: LLMClient | None = None,
    db_path: str = ":memory:",
    library_root: Path | None = None,
    workers: int | None = None,
    settings_path: Path | None = None,
    trusted_names: tuple[str, ...] = (),
) -> FastAPI:
    # Not an argument default: `stocked` makes a directory and copies
    # files into it, and that is a thing an app does when it starts, not
    # a thing that happens because somebody imported this module.
    worlds_root = Path(worlds_root) if worlds_root is not None else stocked()
    settings_file = Path(settings_path) if settings_path else DEFAULT_SETTINGS
    svc = Service(
        worlds_root=worlds_root,
        library=Library(root=library_root or DEFAULT_ROOT, worlds_root=worlds_root),
        # Which model answers is the player's choice, saved where the
        # settings panel can change it. An explicit `llm` — a flag, or a
        # test — still wins for this run; `Service.pinned` says so.
        settings=Settings.load(settings_file),
        settings_file=settings_file,
        llm=llm,
        workers=workers,
        db_path=db_path,
    )

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        # Importing litellm takes several seconds, and it happens on the
        # first thing that needs a model — which was the first save in
        # the settings panel, and the first line of the first story.
        # Doing it on a thread while somebody is still reading the shelf
        # costs nothing and takes that wait off the front of the app.
        threading.Thread(target=_warm_litellm, daemon=True).start()
        yield
        svc.close()

    app = FastAPI(
        title="Fabula",
        description="A multi-agent story engine.",
        lifespan=lifespan,
    )
    # In front of everything: only this machine, and never a page on
    # another site steering the browser that is sitting on it. See
    # `fabula.door` for the two attacks this closes.
    app.add_middleware(Door, names=tuple(trusted_names))
    app.state.service = svc
    # Kept under their old names: tests and tools reach for them.
    app.state.sessions = svc.live
    app.state.sessions_by_token = svc.by_token
    app.state.library = svc.library
    app.state.settings = svc.settings

    for router in ROUTERS:
        app.include_router(router)
    add_openai_shim(app, svc.resolve_token, svc.scene_tokens)
    return app


def free_port(host: str, wanted: int) -> int:
    """`wanted` if it is free, otherwise one the operating system picks.

    Somebody who has left a story open in another window should not be
    told to go and find it and close it: the second one takes another
    port and says which.
    """
    import socket

    with socket.socket() as probe:
        try:
            probe.bind((host, wanted))
            # What was actually bound, which for port 0 is the one the
            # operating system chose — otherwise the address printed on
            # the way up would be a lie.
            return probe.getsockname()[1]
        except OSError:
            pass
    with socket.socket() as probe:
        probe.bind((host, 0))
        return probe.getsockname()[1]


def serve(
    worlds_root: Path | None = None,
    host: str = "127.0.0.1",
    port: int = 8000,
    model: str | None = None,
    api_base: str | None = None,
    workers: int | None = None,
    library_root: Path | None = None,
    settings_path: Path | None = None,
    open_browser: bool = False,
    fast_model: str | None = None,
    fast_api_base: str | None = None,
    announce: bool = True,
) -> None:
    try:
        import uvicorn
    except ImportError:  # pragma: no cover - depends on the install
        raise SystemExit("serving needs uvicorn: pip install uvicorn")
    llm = None
    if fast_model and not model:
        raise SystemExit(
            "fabula-serve: --fast-model needs --model: it is for the calls the "
            "first model would otherwise make, so on its own it changes nothing"
        )
    if model:
        # Both models, before anything opens. A second model is a second
        # way for a story to end in a provider traceback several turns in.
        for named, base in (
            (model, api_base), (fast_model, fast_api_base or api_base)
        ):
            unreachable = named and missing_credentials(named, base)
            if unreachable:
                raise SystemExit(f"fabula-serve: {unreachable}")
        llm = LiteLLMClient(model=model, api_base=api_base)
        if fast_model:
            llm = Routed(
                llm,
                LiteLLMClient(model=fast_model, api_base=fast_api_base or api_base),
            )
    port = free_port(host, port)
    where = f"http://{host}:{port}"
    if open_browser:
        # After the server is listening, in a thread, and never fatal: a
        # machine with no browser to open (a container, a server over
        # ssh) still gets a running app and the address to reach it at.
        import threading
        import webbrowser

        threading.Timer(0.7, lambda: webbrowser.open(where)).start()
    if announce:
        print(f"Fabula is at {where}   (ctrl-c to stop)")
    uvicorn.run(
        create_app(
            worlds_root,
            llm=llm,
            workers=workers,
            library_root=library_root,
            settings_path=settings_path,
        ),
        host=host,
        port=port,
        log_level="warning",
    )


def main(argv: list[str] | None = None) -> None:
    # Read a local .env first, so a key in the file is available to
    # everything below. Only in an entry point: importing a library
    # should never mutate the process environment.
    load_env_files()
    import argparse

    parser = argparse.ArgumentParser(prog="fabula-serve", description="Run the Fabula service.")
    parser.add_argument(
        "--worlds", type=Path, default=None,
        help="Where worlds live (default ~/.fabula/worlds)",
    )
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--model", default=None, help="Any model id litellm understands")
    parser.add_argument("--api-base", default=None, help="An OpenAI-compatible endpoint")
    parser.add_argument(
        "--fast-model", default=None, metavar="MODEL",
        help="A cheaper model for the calls nobody reads — most of a turn",
    )
    parser.add_argument(
        "--fast-api-base", default=None, metavar="URL",
        help="Where that one lives, if it is not where --api-base points",
    )
    parser.add_argument(
        "--workers",
        type=int,
        default=None,
        help="How many model calls a turn may have in flight at once (1 = one at a time)",
    )
    args = parser.parse_args(argv)
    serve(
        args.worlds, args.host, args.port, args.model, args.api_base, args.workers,
        fast_model=args.fast_model, fast_api_base=args.fast_api_base,
    )


if __name__ == "__main__":
    main()
