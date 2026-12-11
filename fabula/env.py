"""Read a local `.env` into the process environment.

Credentials reach this project through the environment and nowhere else:
there is deliberately no `--api-key` flag anywhere, nothing writes a key
to disk, and no key is ever passed as an argument where it would show up
in shell history or a process listing. A `.env` file is the one
concession to convenience, and it keeps that property — the file is read
into the environment and the value is never handled by anything else.

Two rules matter more than the parsing:

* An exported variable always wins. A file that silently shadowed a key
  you set yourself would make it impossible to say which credential a
  run actually used.
* Nothing here ever prints, logs, or returns a value. Names only.

No dependency for this. `python-dotenv` is a fine library, but reading
twenty lines of `KEY=value` is not worth handing a third party the file
your API keys live in.
"""
from __future__ import annotations

import os
import stat
import sys
from pathlib import Path

DEFAULT_ENV_FILE = ".env"

# The one that does not depend on where the app was started. A `.env` in
# the working directory is a terminal habit: an app somebody double-clicked
# starts in `/` or their home folder, so a relative path is a bet that they
# are standing in a directory they never chose. This is beside the worlds
# and the stories, where everything else of theirs already lives.
HOME_ENV_FILE = Path.home() / ".fabula" / ".env"

# What the key file says when the app makes it for somebody. Every line a
# comment, so making it sets nothing: there is no value here for the app to
# have handled, and a file opened and closed again changes nothing.
TEMPLATE = """\
# Fabula reads this file when it starts, and only then.
#
# Put the key for the provider you use on its own line, without the # in
# front, like this:
#
#     OPENAI_API_KEY=sk-...
#
# then save the file, close Fabula and open it again. Fabula never asks for
# a key, never shows one, and never writes one anywhere: this file is yours,
# and the only copy is the one you type here.
#
# A model running on this computer (Ollama, LM Studio, llama.cpp) needs no
# key at all — Fabula finds those by itself.
#
# OPENAI_API_KEY=
# ANTHROPIC_API_KEY=
# GEMINI_API_KEY=
# AZURE_API_KEY=
# COHERE_API_KEY=
"""


def parse_env(text: str) -> dict[str, str]:
    """`KEY=value` lines, with `export ` prefixes, `#` comments, blank
    lines and surrounding quotes tolerated. Anything else is skipped
    rather than raised on: a malformed line in a dotfile should not stop
    someone playing a scene."""
    values: dict[str, str] = {}
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[len("export ") :].lstrip()
        name, separator, value = line.partition("=")
        name = name.strip()
        if not separator or not name:
            continue
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        values[name] = value
    return values


def _warn_if_readable_by_others(path: Path) -> None:
    """A credentials file the rest of the machine can read is worth one
    line of noise. POSIX only — Windows permissions are not expressible
    in this mode bit, and guessing at them would be worse than silence.
    """
    if os.name != "posix":
        return
    try:
        mode = path.stat().st_mode
    except OSError:
        return
    if mode & (stat.S_IRGRP | stat.S_IROTH):
        print(
            f"fabula: {path} is readable by other users on this machine; "
            f"consider `chmod 600 {path}`.",
            file=sys.stderr,
        )


def load_env(path: str | Path = DEFAULT_ENV_FILE) -> list[str]:
    """Set anything in the file that is not already in the environment.

    Returns the names it set, sorted — names only, never values, so this
    is safe to print. Missing file is not an error; most runs will not
    have one.
    """
    file = Path(path)
    if not file.is_file():
        return []

    _warn_if_readable_by_others(file)

    applied = []
    for name, value in parse_env(file.read_text(encoding="utf-8")).items():
        # Already exported? That one wins, always.
        if os.environ.get(name):
            continue
        os.environ[name] = value
        applied.append(name)
    return sorted(applied)


def load_env_files(here: Path | None = None, home: Path | None = None) -> list[str]:
    """Both key files, the one in the working directory first.

    An exported variable still wins over either; between the two files,
    the nearer one wins, so a clone with its own `.env` behaves exactly as
    it always did."""
    here = Path(DEFAULT_ENV_FILE) if here is None else Path(here)
    home = HOME_ENV_FILE if home is None else Path(home)
    applied = load_env(here)
    if home.resolve() != here.resolve():
        applied += load_env(home)
    return sorted(set(applied))


def key_file(here: Path | None = None, home: Path | None = None) -> Path:
    """Where somebody should put a key: the working directory's file if
    there is one already, because that is the one being read, and the
    fixed one otherwise."""
    here = Path(DEFAULT_ENV_FILE) if here is None else Path(here)
    home = HOME_ENV_FILE if home is None else Path(home)
    return here.resolve() if here.is_file() else home


def ensure_key_file(path: Path | None = None) -> Path:
    """The key file, made from the template if there is none yet.

    Only ever the template: an existing file is never read, rewritten or
    touched here. Made readable by its owner alone, because it is about to
    hold a credential and a file created with the default mode would not be.
    """
    path = HOME_ENV_FILE if path is None else Path(path)
    if path.exists():
        return path
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8") as file:
        file.write(TEMPLATE)
    return path
