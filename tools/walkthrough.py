"""Use the app in a real browser, the way a player would, and say what broke.

The unit tests check the HTML for the right ids and the service for the
right answers. What they cannot check is that a person can get from the
shelf into a story and do things in it — and that is where this project
kept finding its worst gaps: `/read` existed only in the terminal, the
first click waited six seconds on a model, the room you walked out of
never saw you go. Every one of those was found by opening a browser.

So this opens one. It starts the service on a free port against a fake
model (it never spends anybody's money, whatever keys are set), walks the
journeys that have broken before, saves a screenshot of each, and exits
non-zero if any of them failed.

    pip install -e ".[browser]"     # playwright
    python tools/walkthrough.py     # screenshots in ./walkthrough/
    python tools/walkthrough.py --out /tmp/shots

Not in CI: it needs a browser binary. Run it after anything that touches
`fabula/web/`, `fabula/api.py` or the turn loop.
"""
from __future__ import annotations

import argparse
import socket
import sys
import tempfile
import threading
import time
from pathlib import Path


def _free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


def _serve(port: int, home: Path):
    import uvicorn

    from fabula.api import create_app
    from fabula.llm import FakeLLM
    from fabula.shelf import SHIPPED

    app = create_app(
        worlds_root=SHIPPED, llm=FakeLLM(),
        library_root=home / "stories", settings_path=home / "settings.json",
    )
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    threading.Thread(target=server.run, daemon=True).start()
    for _ in range(100):
        if server.started:
            return server
        time.sleep(0.05)
    raise SystemExit("the service did not start")


def walk(out: Path, chromium: str | None = None) -> list[str]:
    from playwright.sync_api import sync_playwright

    from fabula.shelf import shipped_worlds

    out.mkdir(parents=True, exist_ok=True)
    home = Path(tempfile.mkdtemp())
    port = _free_port()
    server = _serve(port, home)
    base = f"http://127.0.0.1:{port}/"
    failed: list[str] = []

    def check(ok: bool, what: str) -> None:
        print(("  ok    " if ok else "  FAIL  ") + what)
        if not ok:
            failed.append(what)

    def lines_past(page, count: int, timeout: int = 20000) -> bool:
        """Did the transcript grow past `count` lines in time? A wait that
        runs out is a failure to report, not a traceback to read."""
        try:
            page.wait_for_function(
                f"document.querySelectorAll('#scroll .line').length > {count}", timeout=timeout
            )
            return True
        except Exception:
            return False

    with sync_playwright() as p:
        # Playwright's own browser by default; a path when the machine has
        # a Chromium already and the versions do not line up.
        browser = p.chromium.launch(executable_path=chromium) if chromium else p.chromium.launch()
        page = browser.new_page(viewport={"width": 900, "height": 1000})

        print("the shelf")
        page.goto(base, wait_until="networkidle")
        page.screenshot(path=str(out / "1-shelf.png"), full_page=True)
        titles = page.locator("h3, .name").all_text_contents()
        shelf = " ".join(titles)
        for world in shipped_worlds():
            from fabula.loader import load_world

            name = load_world(world).name
            check(name in shelf, f"the shelf lists {name}")

        print("into a story")
        page.get_by_text("The dinner", exact=True).first.click()
        started = time.monotonic()
        page.get_by_role("button", name="Begin").click()
        page.wait_for_selector("#say", state="visible", timeout=15000)
        landed = time.monotonic() - started
        check(landed < 2.0, f"Begin lands in the story without waiting on a model ({landed:.2f}s)")
        check(lines_past(page, 1), "the scene opens with something to read")
        page.screenshot(path=str(out / "2-opened.png"), full_page=True)

        print("saying something")
        before = page.locator("#scroll .line").count()
        page.fill("#say", "Tomás, what is it?")
        page.keyboard.press("Enter")
        check(lines_past(page, before + 1), "a line said gets the room's answer")
        page.screenshot(path=str(out / "3-said.png"), full_page=True)

        print("going next door")
        rooms = page.locator("#rooms button")
        check(rooms.count() > 0, "there is somewhere to go")
        if rooms.count():
            leaving = page.locator(".where, header").first.text_content() or ""
            rooms.first.click()
            page.wait_for_timeout(1500)
            arrived = page.locator(".where, header").first.text_content() or ""
            check(arrived != leaving, "moving changes the room you are in")
        page.screenshot(path=str(out / "4-moved.png"), full_page=True)

        print("reading something")
        page.goto(base, wait_until="networkidle")
        page.get_by_text("Arrival", exact=True).first.click()
        page.get_by_role("button", name="Begin").click()
        page.wait_for_selector("#say", state="visible", timeout=15000)
        office = page.locator("#rooms button", has_text="office")
        if office.count():
            office.first.click()
            page.wait_for_timeout(1500)
        things = page.locator("#things button")
        check(things.count() > 0, "something in the room can be read from the browser")
        if things.count():
            before = page.locator("#scroll .line").count()
            things.first.click()
            check(lines_past(page, before, 15000), "reading it puts its text in front of you")
        page.screenshot(path=str(out / "5-read.png"), full_page=True)

        browser.close()
    server.should_exit = True
    return failed


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=Path("walkthrough"))
    parser.add_argument("--chromium", default=None, help="A Chromium binary to use instead of Playwright's")
    args = parser.parse_args(argv)
    failed = walk(args.out, args.chromium)
    print(f"\nscreenshots in {args.out.resolve()}")
    if failed:
        print(f"{len(failed)} failed")
        sys.exit(1)
    print("everything a player tried worked")


if __name__ == "__main__":
    main()
