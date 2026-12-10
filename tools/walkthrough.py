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
import shutil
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


def _serve(port: int, home: Path, pinned: bool = True, llm=None):
    import uvicorn

    from fabula.api import create_app
    from fabula.llm import FakeLLM
    from fabula.shelf import SHIPPED

    # A copy of the shelf, not the package's own: a journey that opens a
    # world file writes to the shelf it is given, and the shipped worlds
    # are not a scratch directory.
    shelf = home / "worlds"
    if not shelf.exists():
        shutil.copytree(SHIPPED, shelf)
    app = create_app(
        worlds_root=shelf, llm=(llm or FakeLLM()) if pinned else None,
        library_root=home / "stories", settings_path=home / "settings.json",
    )
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    threading.Thread(target=server.run, daemon=True).start()
    for _ in range(100):
        if server.started:
            return server
        time.sleep(0.05)
    raise SystemExit("the service did not start")


def _a_local_model() -> int:
    """Something on this machine answering the model list the way Ollama
    does. Asked for the list and nothing else: the first-run journey
    chooses a model and never starts a story on it."""
    import json
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

    class Models(BaseHTTPRequestHandler):
        def do_GET(self):
            body = json.dumps({"data": [{"id": "qwen2.5:3b"}]}).encode()
            self.send_response(200 if self.path == "/v1/models" else 404)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Models)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server.server_address[1]


def first_run(browser, out: Path, check) -> None:
    """A new player: no key anywhere, a model running on this machine,
    and a name they have played as before."""
    import json
    import os

    from fabula import local
    from fabula.llm import _KEY_ENV_VARS

    print("the first run")
    hidden = {name: os.environ.pop(name) for name in _KEY_ENV_VARS if name in os.environ}
    home = Path(tempfile.mkdtemp())
    (home / "settings.json").write_text(json.dumps({"player_name": "Wren"}))
    local.KNOWN = (("Ollama", _a_local_model()),)
    port = _free_port()
    server = _serve(port, home, pinned=False)
    try:
        page = browser.new_page(viewport={"width": 900, "height": 1000})
        page.goto(f"http://127.0.0.1:{port}/", wait_until="networkidle")
        panel = page.locator("#first-run")
        check(panel.is_visible(), "a new player is asked to choose who answers")
        choice = page.get_by_role("button", name="qwen2.5:3b — Ollama")
        try:
            choice.wait_for(timeout=5000)
            found = True
        except Exception:
            found = False
        check(found, "a model running on this machine is offered")
        page.screenshot(path=str(out / "0-first-run.png"), full_page=True)

        page.get_by_text("The dinner", exact=True).first.click()
        page.get_by_role("button", name="Begin").click()
        page.wait_for_timeout(500)
        check(
            not page.locator("#say").is_visible()
            and "choose a model" in page.locator("body").inner_text(),
            "a story is refused rather than played on placeholder text",
        )

        if found:
            page.goto(f"http://127.0.0.1:{port}/", wait_until="networkidle")
            page.get_by_role("button", name="qwen2.5:3b — Ollama").click()
            try:
                panel.wait_for(state="hidden", timeout=5000)
                chosen = True
            except Exception:
                chosen = False
            check(chosen, "one click chooses it")
            kept = json.loads((home / "settings.json").read_text())
            check(kept.get("model") == "openai/qwen2.5:3b", "and it is saved as the model")
            check(kept.get("player_name") == "Wren", "without forgetting who you play as")
        page.close()
    finally:
        server.should_exit = True
        os.environ.update(hidden)


def as_it_happens(browser, out: Path, check) -> None:
    """A turn shows up a line at a time, while the room is still taking it.

    Against a model that takes a while to answer — a fake one, slowed to a
    fraction of a second a call — so there is a turn long enough to see
    inside. It used to arrive whole when the turn was over, which at a real
    model's pace was most of the wait spent looking at dots.
    """
    from fabula.llm import FakeLLM

    class Slow(FakeLLM):
        def complete(self, system: str, prompt: str, key: str | None = None) -> str:
            time.sleep(0.25)
            return super().complete(system, prompt, key)

    print("a turn, as it happens")
    home = Path(tempfile.mkdtemp())
    port = _free_port()
    server = _serve(port, home, llm=Slow())
    page = browser.new_page(viewport={"width": 900, "height": 1000})
    try:
        page.goto(f"http://127.0.0.1:{port}/", wait_until="networkidle")
        page.get_by_text("The dinner", exact=True).first.click()
        page.get_by_role("button", name="Begin").click()
        page.wait_for_selector("#say", state="visible", timeout=15000)
        # The opening is the room's turn too; let it finish first.
        page.wait_for_function("!document.getElementById('waiting')", timeout=30000)
        before = page.locator("#scroll .line:not(.you)").count()

        page.fill("#say", "Tomás, you have been quiet all evening.")
        started = time.monotonic()
        page.keyboard.press("Enter")
        page.wait_for_function(
            f"document.querySelectorAll('#scroll .line:not(.you)').length > {before}",
            timeout=30000,
        )
        first = time.monotonic() - started
        still_going = page.evaluate("document.body.classList.contains('busy')")
        undo_hidden = page.evaluate(
            "[...document.querySelectorAll('#scroll .line .undo')]"
            ".every(u => getComputedStyle(u).display === 'none')"
        )
        page.screenshot(path=str(out / "6-as-it-happens.png"), full_page=True)
        page.wait_for_function("!document.body.classList.contains('busy')", timeout=60000)
        whole = time.monotonic() - started

        # Busy alone is not enough to tell: a turn that arrives whole still
        # lands a moment before the composer comes back. The first answer
        # has to be on screen well inside the turn, not at the end of it.
        check(
            still_going and first < 0.6 * whole,
            f"the room's first answer is on screen while the turn is still running "
            f"({first:.1f}s of {whole:.1f}s)",
        )
        check(undo_hidden, "nothing can be taken back until the room is done")
        lines = page.locator("#scroll .line").all_text_contents()
        check(len(lines) == len(set(lines)), "and no line arrives twice")
    finally:
        page.close()
        server.should_exit = True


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
        first_run(browser, out, check)
        as_it_happens(browser, out, check)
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

        print("handing a world on")
        share = page.locator("a.share").first
        check(share.count() > 0, "a world can be shared from the shelf")
        if share.count():
            with page.expect_download() as downloading:
                share.click()
            handed = Path(tempfile.mkdtemp()) / downloading.value.suggested_filename
            downloading.value.save_as(handed)
            check(handed.suffix == ".fabula", f"as one file ({handed.name})")
            before = page.locator("section.world").count()
            page.set_input_files("#world-file", str(handed))
            try:
                page.wait_for_function(
                    "document.getElementById('invent-notice').textContent.includes('shelf')",
                    timeout=10000,
                )
                said = page.locator("#invent-notice").text_content() or ""
            except Exception:
                said = ""
            # It is the same world, so it is the same entry — not a second
            # one with identical text.
            check(
                "already on your shelf" in said
                and page.locator("section.world").count() == before,
                "opening a world you already have says so, rather than shelving it twice",
            )
            page.screenshot(path=str(out / "1b-shared.png"), full_page=False)
            page.goto(base, wait_until="networkidle")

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

        print("somewhere nobody wrote down")
        elsewhere = page.locator(".elsewhere button")
        check(elsewhere.count() > 0, "a world whose map grows offers somewhere else")
        if elsewhere.count():
            elsewhere.first.click()
            page.fill(".elsewhere input", "the old library")
            page.keyboard.press("Enter")
            try:
                page.wait_for_function(
                    "document.querySelector('header').textContent.includes('the old library')",
                    timeout=15000,
                )
                walked = True
            except Exception:
                walked = False
            check(walked, "and saying where walks you into it")
            check(
                page.locator("#rooms button", has_text="the old library").count() == 0,
                "where you are is not offered as somewhere to go",
            )
        page.screenshot(path=str(out / "7-elsewhere.png"), full_page=True)

        print("calling somebody something else")
        page.goto(base, wait_until="networkidle")
        # On the shelf, not in Your stories: a story called "The dinner"
        # was started above, and clicking that one resumes it.
        page.locator("section.world").get_by_text("The dinner", exact=True).first.click()
        others = page.locator(".who-form details.others")
        check(others.count() == 1, "the others in the scene can be named before it starts")
        if others.count():
            others.locator("summary").click()
            page.get_by_label("Tomás", exact=True).fill("Teo")
            page.screenshot(path=str(out / "9-naming.png"), full_page=False)
            page.get_by_role("button", name="Begin").click()
            page.wait_for_selector("#say", state="visible", timeout=15000)
            header = page.locator("header").text_content() or ""
            check("Teo" in header and "Tomás" not in header, "and the room calls him that")

        print("one of the people keeping it")
        page.goto(base, wait_until="networkidle")
        page.get_by_text("Lot forty", exact=True).first.click()
        page.get_by_role("button", name="Begin").click()
        page.wait_for_selector("#say", state="visible", timeout=15000)
        keeping = page.locator("#keeping")
        check(
            keeping.is_visible() and "the knockout" in (keeping.text_content() or ""),
            "the header says what you are keeping",
        )
        page.screenshot(path=str(out / "8-keeping.png"), full_page=False)
        page.goto(base, wait_until="networkidle")
        page.get_by_text("The four o'clock", exact=True).first.click()
        page.get_by_role("button", name="Begin").click()
        page.wait_for_selector("#say", state="visible", timeout=15000)
        check(
            not page.locator("#keeping").is_visible(),
            "and says nothing when the secret is being kept from you",
        )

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
