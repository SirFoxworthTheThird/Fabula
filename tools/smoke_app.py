"""Run a frozen Fabula the way a person would, and fail loudly if it breaks.

    python tools/smoke_app.py dist/fabula

A freeze can start perfectly and still be broken: PyInstaller only packs
what it can see imported, and litellm reads data files and imports
modules by name at the first model call. So this does not stop at "the
shelf loads". It points the app at a model — a stand-in that speaks the
OpenAI API on this machine, so no key and no network — starts a story,
says a line, and checks that a model call actually went out and the turn
came back. Then it starts the app a second time and checks that the
second copy found the first and left.

Every run uses a fresh home folder, so it never touches anybody's real
~/.fabula, and none of the steps needs a browser.
"""
from __future__ import annotations

import argparse
import json
import os
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

SAID = "Tomás looks at the window and does not answer."


def _free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


def stand_in_model() -> tuple[ThreadingHTTPServer, list[str]]:
    """An OpenAI-compatible endpoint that answers every question with the
    same sentence, and counts what it was asked."""
    asked: list[str] = []

    class Handler(BaseHTTPRequestHandler):
        def _send(self, body: dict) -> None:
            raw = json.dumps(body).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def do_GET(self):
            self._send({"object": "list", "data": [{"id": "stand-in", "object": "model"}]})

        def do_POST(self):
            length = int(self.headers.get("Content-Length") or 0)
            self.rfile.read(length)
            asked.append(self.path)
            self._send({
                "id": "chatcmpl-smoke", "object": "chat.completion", "created": int(time.time()),
                "model": "stand-in",
                "choices": [{"index": 0, "finish_reason": "stop",
                             "message": {"role": "assistant", "content": SAID}}],
                "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2},
            })

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, asked


def _call(base: str, method: str, path: str, body: dict | None = None, timeout: float = 120):
    data = json.dumps(body).encode() if body is not None else None
    request = urllib.request.Request(
        base + path, data=data, method=method,
        headers={"Content-Type": "application/json"} if data else {},
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as answer:
            raw = answer.read().decode("utf-8")
    except urllib.error.HTTPError as refused:
        # The reason the app gave, rather than a urllib traceback.
        raise RuntimeError(
            f"{method} {path} -> {refused.code}: {refused.read().decode('utf-8', 'replace')}"
        ) from None
    return json.loads(raw) if raw.lstrip().startswith(("{", "[")) else raw


def smoke(binary: Path, started_within: float = 120.0) -> list[str]:
    failed: list[str] = []

    def check(ok: bool, what: str) -> None:
        print(("  ok    " if ok else "  FAIL  ") + what, flush=True)
        if not ok:
            failed.append(what)

    home = Path(tempfile.mkdtemp(prefix="fabula-smoke-"))
    environment = {
        name: value for name, value in os.environ.items()
        # No key from the machine running this: the app has to work on
        # the stand-in alone, exactly as it would for somebody with none.
        if not name.endswith("_API_KEY")
    }
    # Every platform's idea of the home folder, so ~/.fabula lands here.
    environment.update(HOME=str(home), USERPROFILE=str(home))
    port = _free_port()
    base = f"http://127.0.0.1:{port}"
    model, asked = stand_in_model()

    first = subprocess.Popen(
        [str(binary), "--no-browser", "--port", str(port)],
        env=environment, cwd=str(home),
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
    )
    try:
        began = time.monotonic()
        up = False
        while time.monotonic() - began < started_within and first.poll() is None:
            try:
                _call(base, "GET", "/settings", timeout=2)
                up = True
                break
            except OSError:
                time.sleep(0.5)
        took = time.monotonic() - began
        check(up, f"it starts and answers ({took:.1f}s)")
        if not up:
            first.kill()
            print(first.communicate()[0])
            return failed

        page = _call(base, "GET", "/")
        check(isinstance(page, str) and "Fabula" in page, "the page is there")
        shelf = _call(base, "GET", "/catalogue")
        check(len(shelf) >= 7, f"the shelf has the shipped worlds ({len(shelf)})")
        check(
            (home / ".fabula" / "worlds" / "ashgrove" / "world.yaml").is_file(),
            "the worlds are copied into the home folder on first run",
        )

        try:
            _play(base, home, model, asked, check)
        except RuntimeError as failure:
            check(False, str(failure))

        second = subprocess.run(
            [str(binary), "--no-browser", "--port", str(port)],
            env=environment, cwd=str(home), capture_output=True, text=True, timeout=120,
        )
        check(
            second.returncode == 0 and "already running" in second.stdout,
            "starting it again finds the one already running",
        )
    finally:
        first.terminate()
        try:
            first.wait(timeout=15)
        except subprocess.TimeoutExpired:
            first.kill()
        model.shutdown()
    return failed


def _play(base: str, home: Path, model, asked: list[str], check) -> None:
    """Point it at the stand-in, start a story, say a line."""
    stand_in = f"http://127.0.0.1:{model.server_address[1]}/v1"
    _call(base, "PUT", "/settings", {"model": "openai/stand-in", "api_base": stand_in})
    opened = _call(base, "POST", "/stories", {"world": "ashgrove", "scene": "the_dinner"})
    check(bool(opened.get("session_id")), "a story starts")
    before = len(asked)
    said = _call(base, "POST", f"/sessions/{opened['session_id']}/say",
                 {"text": "Tomás, what is it?"})
    check(len(asked) > before, f"saying something reaches the model ({len(asked) - before} calls)")
    check(any(event.get("content") == SAID for event in said), "and the room answers with it")
    check(
        any((home / ".fabula" / "stories").glob("*")),
        "the story is saved in the home folder",
    )


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("binary", type=Path)
    args = parser.parse_args(argv)
    failed = smoke(args.binary.resolve())
    print("\n" + ("everything worked" if not failed else f"{len(failed)} failed"))
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
