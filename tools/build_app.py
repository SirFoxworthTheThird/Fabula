"""Freeze Fabula into one file somebody can double-click.

    pip install pyinstaller
    python tools/build_app.py            # -> dist/fabula (fabula.exe on Windows)
    python tools/smoke_app.py dist/fabula

Built on the machine it is for: PyInstaller does not cross-compile, which
is why CI builds on Windows, macOS and Linux (.github/workflows/app.yml).

What needs saying to PyInstaller, and why:

* **Fabula itself, from the source tree.** Installed editable, it is found
  through a finder PyInstaller cannot see, and the build succeeds with
  no Fabula in it.
* **Fabula's own data.** The client is one HTML file and the worlds are
  YAML and SVG, found at run time beside the code — `--collect-data`.
* **litellm's data.** It reads a bundled model price list and its own
  tokenizer files at import, and fails at the first model call rather
  than at start-up if they are missing — which is why the smoke test
  makes a model call rather than only loading the shelf.
* **tiktoken's encodings plugin**, which it finds by namespace-package
  discovery that static analysis cannot see.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def arguments(name: str = "fabula") -> list[str]:
    return [
        str(ROOT / "packaging" / "fabula_app.py"),
        "--name", name,
        "--onefile",
        "--console",
        "--noconfirm",
        "--clean",
        "--distpath", str(ROOT / "dist"),
        "--workpath", str(ROOT / "build" / "pyinstaller"),
        "--specpath", str(ROOT / "build" / "pyinstaller"),
        # From the source tree, whatever is installed: an editable install
        # is found through a finder PyInstaller cannot see through, and it
        # then packs an app with no Fabula in it.
        "--paths", str(ROOT),
        "--collect-submodules", "fabula",
        "--collect-data", "fabula",
        "--collect-data", "litellm",
        "--collect-submodules", "litellm",
        "--copy-metadata", "litellm",
        "--hidden-import", "tiktoken_ext",
        "--hidden-import", "tiktoken_ext.openai_public",
        # Not litellm.proxy, though this app never runs litellm's server
        # and it is a third of litellm's size: a completion call imports
        # parts of it (proxy.guardrails), so the build starts, the shelf
        # loads, and the first line anybody says fails. Measured once by
        # the smoke test, which is what it is for.
        # Optional extras that litellm imports when they happen to be
        # installed. A clean build environment does not have them; this
        # keeps a build on a cluttered machine the same as one in CI.
        "--exclude-module", "numpy",
        "--exclude-module", "pandas",
        "--exclude-module", "PIL",
        "--exclude-module", "lxml",
        "--exclude-module", "mypy",
        # Nothing here draws a window of its own, and these are large.
        "--exclude-module", "tkinter",
        "--exclude-module", "matplotlib",
        "--exclude-module", "IPython",
        "--exclude-module", "pytest",
        "--exclude-module", "playwright",
    ]


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--name", default="fabula")
    args = parser.parse_args(argv)
    try:
        import PyInstaller.__main__
    except ImportError:
        sys.exit("needs PyInstaller: pip install pyinstaller")
    PyInstaller.__main__.run(arguments(args.name))
    built = ROOT / "dist" / (args.name + (".exe" if sys.platform == "win32" else ""))
    print(f"built {built} ({built.stat().st_size / 1e6:.0f} MB)")


if __name__ == "__main__":
    main()
