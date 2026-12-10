# Fabula

An app for playing roleplaying stories, where **every character is a separate agent**,
each with its own private knowledge, memory and reasons to speak, and it **runs on your
own machine**.

Because each character only ever gets what it perceived, a character can be genuinely
wrong, genuinely surprised, and genuinely unable to use something it never heard. If
Tomás says something in the kitchen while Maria is in the study, Maria does not know it.
That is not a prompt asking her to pretend. The code that builds her context dropped the
line before any model saw it. From next door she might catch *"muffled voices from the
kitchen, words unclear"*, and nothing more.

The application, your stories and your worlds stay on your machine. You choose which
model answers: a hosted one, an aggregator, or one you run yourself. There is no account
and no service in the middle.

## Install and play

```bash
uv tool install git+https://github.com/SirFoxworthTheThird/Fabula
fabula
```

[uv](https://docs.astral.sh/uv/) fetches a Python if the machine has none (`pipx install
git+…` works too). `fabula` opens the app in a browser, with your stories on top and the
worlds underneath. `fabula --terminal` plays the same stories in words.

The first time, the shelf asks who answers. If a model is already running on this machine
(Ollama, LM Studio, a llama.cpp server), it is offered as a single click, and it needs no
key. For a hosted model, set the key for whichever provider you use and restart:

```bash
export OPENAI_API_KEY=...   # or ANTHROPIC_API_KEY, GEMINI_API_KEY, …
```

No story opens until something real would answer. You can change the model any time in
the panel on the shelf, or pass `--model` and `--api-base` for a single run. Your key is
read only from the environment. The app never stores it.

## What is on the shelf

| | |
|---|---|
| **ashgrove** | A house, a family, and something one of them has not said out loud. |
| **winterlight** | 78°S, nine months in. Four people, two secrets, and a chain of cold rooms. |
| **ardenhall** | A school on your first day, where the map is bigger than anyone wrote down. |
| **nightfreight** | A bonded warehouse at three in the morning, and everybody but you knows what is going out on the four o'clock. |
| **hartwell** | A country-house sale in the rain, and you are in the ring. The widow selling everything has asked you to show her where to sit. |
| **stillwater** | A reservoir above a village, on the wettest night of the year, and one man who has not filed his report. |
| **vilamar** | Uma casa à beira-mar, uma família à mesa, e uma coisa que ninguém diz. |

Or write one from a sentence, in the box at the top of the shelf or with
`fabula --invent "a heist that goes wrong in a hotel kitchen"`. That writes the same files
an author would have written, checks they are playable, and throws away anything that is
not.

While you play you can:

* **take back** any line, yours or theirs;
* **steer** with a standing note about where the story should go (this reaches the
  narration, never a character's mouth);
* **play as yourself**, with your own name and a line about how you come across;
* **play open-ended** instead of to an ending;
* **import a character card**, or export the cast as cards;
* **share a whole world** as one `.fabula` file, and open one somebody sent you.

A story is saved as you play it, one SQLite file per story in `~/.fabula/stories`. Worlds
are folders of YAML in `~/.fabula/worlds`, and you can open and change them.

## Read more

* [**docs/guide.md**](docs/guide.md): everything the app does, command by command,
  including the HTTP API, running two models, and what a turn costs.
* [**docs/authoring.md**](docs/authoring.md): writing a world by hand, and the rules the
  engine checks it against.
* [**docs/design.md**](docs/design.md): the invariants, the architecture, and what is
  still rough.
* [**spec.md**](spec.md): the original specification.
* [**CLAUDE.md**](CLAUDE.md): the judgement calls, and the lessons that made them.

## Working on it

```bash
git clone https://github.com/SirFoxworthTheThird/Fabula && cd Fabula
pip install -e ".[dev]"
pytest                                  # no key needed; nothing reaches a provider
python -m fabula.audit                  # play the whole shelf, count what was reached
python tools/walkthrough.py             # drive the browser client (pip install -e ".[browser]")
```

`fabula-playtest` runs a fixed script against a real model and prints the transcript.
Add `--record` to keep the model's answers, and `--replay` to play them back later
offline, for free. The recordings in `tests/recordings` are how the test suite runs the
engine's guards on prose a real model wrote, rather than on placeholder text.

The service only answers this machine. It refuses requests addressed to any host name
other than `localhost`, and refuses changes sent from other websites, so a page you visit
cannot read your stories or point the app at another server. See
[docs/guide.md](docs/guide.md#http-api).

## License

None yet.
