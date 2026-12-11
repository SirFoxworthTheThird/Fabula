"""Fabula started by a double-click.

The case that matters is the second double-click. People do it when the
tab was closed or the window got buried, and two services side by side
would each hold a story in memory and write the same file. So a running
copy leaves its port in a note, and a second start that finds *Fabula*
answering there opens the page and leaves.

The note is advisory and will often be stale: uvicorn re-raises the signal
that stopped it, and closing a console window on Windows ends the process
outright, so nothing gets to tidy up. What answers on the port is the
truth, and these tests hold the launcher to asking it.
"""
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from fabula import app


def _answering(body: dict | str):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            raw = (json.dumps(body) if isinstance(body, dict) else body).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(raw)

        def log_message(self, *args):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


@pytest.fixture
def note(tmp_path):
    return tmp_path / "running.json"


def test_nothing_is_running_when_there_is_no_note(note):
    assert app.already_running(note) is None


def test_a_note_that_is_not_a_note_is_ignored(note):
    note.write_text("not json")

    assert app.already_running(note) is None


def test_a_stale_note_is_not_a_running_copy(note):
    """The copy that wrote it is gone and nothing listens there now."""
    server = _answering({"placeholder": False})
    port = server.server_address[1]
    server.shutdown()
    server.server_close()
    note.write_text(json.dumps({"port": port, "pid": 1}))

    assert app.already_running(note) is None


def test_something_else_on_that_port_is_not_fabula(note):
    server = _answering("<html>somebody else's server</html>")
    note.write_text(json.dumps({"port": server.server_address[1]}))
    try:
        assert app.already_running(note) is None
    finally:
        server.shutdown()


def test_fabula_answering_there_is_a_running_copy(note):
    server = _answering({"placeholder": False, "model": ""})
    port = server.server_address[1]
    note.write_text(json.dumps({"port": port}))
    try:
        assert app.already_running(note) == f"http://127.0.0.1:{port}"
    finally:
        server.shutdown()


def test_a_second_start_opens_the_first_and_leaves(monkeypatch, capsys):
    opened = []
    monkeypatch.setattr(app, "load_env_files", lambda: [])
    monkeypatch.setattr(app, "already_running", lambda note=None: "http://127.0.0.1:8123")
    monkeypatch.setattr("webbrowser.open", opened.append)

    def never(*args, **kwargs):
        raise AssertionError("a second copy was started")

    monkeypatch.setattr("fabula.api.serve", never)

    app.main([])

    assert opened == ["http://127.0.0.1:8123"]
    assert "already running" in capsys.readouterr().out


def test_a_first_start_says_how_to_stop_it_in_words_not_keys(monkeypatch, capsys, note):
    started = {}
    monkeypatch.setattr(app, "RUNNING", note)
    monkeypatch.setattr(app, "load_env_files", lambda: [])
    monkeypatch.setattr(app, "already_running", lambda note=None: None)
    monkeypatch.setattr("fabula.api.serve", lambda **kwargs: started.update(kwargs))
    monkeypatch.setattr(app, "_leave_a_note", lambda port: started.update(noted=port))

    with pytest.raises(SystemExit):
        app.main(["--no-browser", "--port", "0"])

    said = capsys.readouterr().out
    assert "Closing it stops Fabula" in said
    assert "ctrl-c" not in said.lower()
    assert started["announce"] is False and started["open_browser"] is False
    assert started["port"] == started["noted"]
