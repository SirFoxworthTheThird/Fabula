"""Fabula for somebody who double-clicked it.

`fabula-serve` is for people who know what a port is. This is the same
service, started the way an application starts: the browser opens on the
shelf by itself, the window that appears says in a sentence what it is for
and how to stop it, and doing it twice does not start a second copy.

That last part matters more than it looks. People double-click again when
the browser tab got closed or the window got buried, and two services
side by side would each hold a story in memory and write the same file.
So a running copy leaves a note of its port in `~/.fabula/running.json`,
and a second start that finds it answering opens the page and leaves.

Nothing here knows it is frozen. The same function runs from a clone with
`fabula-app`, which is how it is tested.
"""
from __future__ import annotations

import argparse
import atexit
import json
import os
import sys
import urllib.request
from pathlib import Path

from fabula.env import load_env_files

RUNNING = Path.home() / ".fabula" / "running.json"
HOST = "127.0.0.1"
PORT = 8000


def already_running(note: Path | None = None) -> str | None:
    """The address of a Fabula that is already up, or None.

    Asked rather than assumed: a note left behind by a copy that crashed
    names a port something else may now be using, so it counts only if
    what answers there is this app.
    """
    note = RUNNING if note is None else note
    try:
        port = int(json.loads(note.read_text(encoding="utf-8"))["port"])
    except (OSError, ValueError, KeyError, TypeError):
        return None
    where = f"http://{HOST}:{port}"
    try:
        with urllib.request.urlopen(f"{where}/settings", timeout=1.5) as answer:
            said = json.loads(answer.read().decode("utf-8"))
    except (OSError, ValueError):
        return None
    return where if isinstance(said, dict) and "placeholder" in said else None


def _leave_a_note(port: int, note: Path | None = None) -> None:
    note = RUNNING if note is None else note
    note.parent.mkdir(parents=True, exist_ok=True)
    note.write_text(json.dumps({"port": port, "pid": os.getpid()}), encoding="utf-8")

    def _tidy() -> None:
        # Only ours: a second copy started meanwhile may have written its own.
        try:
            if json.loads(note.read_text(encoding="utf-8")).get("pid") == os.getpid():
                note.unlink()
        except (OSError, ValueError):
            pass

    atexit.register(_tidy)


def main(argv: list[str] | None = None) -> None:
    # A frozen app on Windows re-executes itself for any child process;
    # without this, something that spawns one would open a second Fabula.
    from multiprocessing import freeze_support

    freeze_support()
    # A Windows console speaks the system code page, not UTF-8. A world
    # name or a line of prose it cannot print must cost a "?" on screen,
    # not the app.
    for stream in (sys.stdout, sys.stderr):
        if stream is not None and hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")
    parser = argparse.ArgumentParser(
        prog="fabula-app", description="Start Fabula and open it in your browser."
    )
    parser.add_argument("--no-browser", action="store_true", help="Do not open a browser")
    parser.add_argument("--port", type=int, default=PORT)
    args = parser.parse_args(argv)
    # Before anything reads the environment: a key in ~/.fabula/.env is
    # the only way one reaches an app that was never started from a shell.
    load_env_files()

    running = already_running()
    if running:
        print(f"Fabula is already running at {running} — opening it.")
        if not args.no_browser:
            import webbrowser

            webbrowser.open(running)
        return

    from fabula.api import free_port, serve

    port = free_port(HOST, args.port)
    _leave_a_note(port)
    print(
        "\n  Fabula\n\n"
        "  Your browser should open by itself. If it does not, go to\n"
        f"  http://{HOST}:{port}\n\n"
        "  Keep this window open while you play. Closing it stops Fabula;\n"
        "  your stories are saved as you go.\n",
        flush=True,
    )
    try:
        # Its own words, above: "ctrl-c to stop" means nothing to somebody
        # who did not start this from a terminal.
        serve(host=HOST, port=port, open_browser=not args.no_browser, announce=False)
    except KeyboardInterrupt:
        pass
    sys.exit(0)


if __name__ == "__main__":
    main()
