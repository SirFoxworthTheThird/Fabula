"""What a character made of what they perceived.

A belief used to be an echo: the perceived line, stored verbatim. That
is provable but inert — nobody remembers a conversation as a transcript.
They remember what they took it to mean, and two people in the same room
take it to mean different things.

So a belief now carries both. `content` stays the verbatim projection —
the half the leak tests assert against, and the half that survives with
no model at all. `interpretation` is the reading, written by a model from
this character's own perceived lines and nothing else.

Three things keep that safe rather than making it the softest part of
the engine:

* It is built from `perceived_content`, exactly like a summary. The raw
  event is never read, so an interpretation cannot reintroduce what the
  projection excluded or blurred.
* It is checked before it is stored. An interpretation that names a
  world fact this character has no business knowing is thrown away and
  the belief keeps its echo. A memory is durable and crosses scenes, so
  a hallucination here would not be a bad line — it would be a false
  memory a character carries for good.
* It is computed once and keyed by a hash of the exact lines it was read
  from (the same rule summaries follow, spec §6 rule 5). A memory that
  was rewritten on every turn would drift underneath the character who
  holds it.
"""
from __future__ import annotations

import re

from fabula.db import EventStore
from fabula.llm import LLMClient
from fabula.models import Character, ProjectedEvent
from fabula.summaries import span_key
from fabula.world import World, mentions_fact, write_in

# How much run-up the reading gets. A line alone is not interpretable —
# "he said nothing" means one thing after small talk and another after
# being asked where the music box went — but the window is small on
# purpose: it is one model call per remembered moment per character.
INTERPRETATION_WINDOW = 4


def invented_fact(
    text: str, window: list[ProjectedEvent], character: Character, world: World, store: EventStore
) -> str | None:
    """The id of a world fact the reading names that the character had no
    way to be thinking about, or None if it invented nothing.

    Keyword matching against authored facts, exactly as `mentions_fact`
    is used everywhere else: deterministic, inspectable, and never a
    model deciding whether a model behaved.
    """
    perceived = " ".join(p.perceived_content for p in window)
    remembered = " ".join(belief.content for belief in store.get_beliefs(character.id))
    for fact_id, fact in world.facts.items():
        if not mentions_fact(fact, text):
            continue
        if fact_id in character.protects:
            continue  # their own secret; they may think about it freely
        if mentions_fact(fact, perceived) or mentions_fact(fact, remembered):
            continue
        return fact_id
    return None


def interpret(
    character: Character,
    window: list[ProjectedEvent],
    world: World,
    store: EventStore,
    llm: LLMClient | None,
) -> str:
    """This character's reading of the moment at the end of `window`.

    Returns "" when there is nothing trustworthy to store — no model, an
    empty answer, or a reading that invented a fact. The caller keeps the
    verbatim echo in that case, which is why every path here can fail
    safely.
    """
    if llm is None or not window:
        return ""
    return keep_interpretation(
        store, character, window, propose_interpretation(character, window, world, store, llm)
    )


def propose_interpretation(
    character: Character,
    window: list[ProjectedEvent],
    world: World,
    store: EventStore,
    llm: LLMClient | None,
) -> str:
    """The reading itself: the cache lookup, the model call, and the
    check on what came back.

    Split out from `interpret` because this half only *reads* — which is
    what lets a whole cast's readings go out at once, on worker threads,
    while everything that changes durable state stays on the turn's own
    thread and in cast order.
    """
    if llm is None or not window:
        return ""

    stored = store.get_interpretation(character.id, span_key(character.id, window))
    if stored is not None:
        return stored

    text = _read(character, window, llm, world.language).strip()
    if not text or invented_fact(text, window, character, world, store):
        return ""
    return text


def keep_interpretation(
    store: EventStore, character: Character, window: list[ProjectedEvent], reading: str
) -> str:
    """Remember a reading — including a refusal, so a bad one is not paid
    for twice. Writing a cached reading back over itself is a no-op."""
    if window:
        store.put_interpretation(character.id, span_key(character.id, window), reading)
    return reading


def _read(
    character: Character, window: list[ProjectedEvent], llm: LLMClient, language: str = "en"
) -> str:
    lines = "\n".join(f"- {p.perceived_content}" for p in window)
    unclear = any(p.perception == "degraded" for p in window)
    system = (
        f"You write down what {character.name} privately made of a moment. "
        f"{character.persona}\n"
        "Everything you are given is what they personally perceived, and some of it "
        "may have been unclear to them. Write one sentence, third person, present "
        "tense, naming what they now think is going on. Never add a fact that is not "
        "in the lines given, never resolve something unclear into something specific, "
        "and never write what anyone else is thinking."
        + write_in(language)
    )
    prompt = (
        f"What {character.name} perceived, oldest first:\n{lines}\n\n"
        + ("Some of it they did not catch clearly.\n" if unclear else "")
        + f"In one sentence: what does {character.name} now think is going on?"
    )
    return llm.complete(system=system, prompt=prompt, key=f"interpret:{character.id}")


def read_moments(
    character: Character,
    windows: list[list[ProjectedEvent]],
    world: World,
    store: EventStore,
    llm: LLMClient | None,
) -> list[str]:
    """Several moments' readings for one character, in one call.

    A reading is read back only in a later scene, by the reveal, and by
    the playtest's dump — never inside the turn that formed it — so the
    turn's moments can wait for its end and be asked about together. It
    was one call per moment per character, more than half of everything
    a turn cost; now it is one per character who kept anything.

    One moment is asked exactly as `interpret` asks it, so a character
    who heard one thing reads it the same way they always did. Each
    reading still passes the same guard against its own run-up, and a
    moment the answer skipped keeps its echo, as a failed reading always
    has.

    Reads only — it runs on a worker thread, beside everybody else's —
    so remembering the readings is the caller's, on the turn's own.
    """
    if llm is None or not windows:
        return ["" for _ in windows]
    readings: list[str | None] = [
        store.get_interpretation(character.id, span_key(character.id, window))
        for window in windows
    ]
    unread = [i for i, reading in enumerate(readings) if reading is None]
    if len(unread) == 1:
        only = unread[0]
        readings[only] = propose_interpretation(character, windows[only], world, store, llm)
    elif unread:
        answered = _read_many(character, [windows[i] for i in unread], llm, world.language)
        for i, text in zip(unread, answered):
            text = text.strip()
            if text and invented_fact(text, windows[i], character, world, store):
                text = ""
            readings[i] = text
    return [reading or "" for reading in readings]


def _read_many(
    character: Character, windows: list[list[ProjectedEvent]], llm: LLMClient, language: str = "en"
) -> list[str]:
    """One question for several moments: everything they perceived across
    the moments' run-ups, oldest first, with the moments to read marked."""
    lines: dict[int, ProjectedEvent] = {}
    for window in windows:
        for perceived in window:
            lines.setdefault(perceived.event.seq, perceived)
    marked = {window[-1].event.seq: n for n, window in enumerate(windows, start=1)}
    transcript = "\n".join(
        (f"[{marked[seq]}] " if seq in marked else "- ") + lines[seq].perceived_content
        for seq in sorted(lines)
    )
    unclear = any(p.perception == "degraded" for p in lines.values())
    name = character.name
    system = (
        f"You write down what {name} privately made of some moments. "
        f"{character.persona}\n"
        "Everything you are given is what they personally perceived, and some of it "
        "may have been unclear to them. Never add a fact that is not in the lines given, "
        "never resolve something unclear into something specific, and never write what "
        "anyone else is thinking."
        + write_in(language)
    )
    # No template to fill in: a 3B shown "1: ..., 2: ..." copied it,
    # dots included, onto one line. And "what they make of it", said
    # twice, because asked about several moments at once it otherwise
    # describes what happened — "Maria picks up a letter" — which is the
    # echo again rather than a reading of it.
    prompt = (
        f"What {name} perceived, oldest first. The numbered lines are the moments:\n"
        f"{transcript}\n\n"
        + ("Some of it they did not catch clearly.\n" if unclear else "")
        + f"For each numbered moment, write its number and then one sentence on what "
        f"{name} makes of it — not what happened, but what {name} now thinks is going on. "
        f"One line per moment."
    )
    answer = llm.complete(system=system, prompt=prompt, key=f"interpret:{character.id}")
    return _numbered(answer or "", len(windows), [p.perceived_content for p in lines.values()])


# A number opening an answer: "1.", "1:", "[1]", "(1)", "Moment 1 —".
# Bracketed, or followed by a stop, so "he counts 2 cups" is not a number.
_MARK = re.compile(
    r"(?:^|(?<=\s))(?:moment\s*)?"
    r"(?:[\[(](\d+)[\])]\s*[.:\-\u2014]?|(\d+)\s*[.:)\-\u2014])\s+",
    re.IGNORECASE,
)


def _words(text: str) -> str:
    return " ".join(re.findall(r"\w+", text.lower()))


# Whatever numbering opens a line, separator or none: "- 2 Nobody touched it."
_LEAD = re.compile(r"^\s*-?\s*(?:moment\s*)?[\[(]?\d+[\])]?\s*[.:)\-\u2014]?\s*", re.IGNORECASE)

# A number alone on a line, as "- 1" or "1": the answer follows below it.
# The prompt asks what somebody "makes of" each moment, and a small model
# sometimes writes the moment out and then "Maria makes of it: …" — the
# reading is whatever follows the last such phrase.
_MAKES = re.compile(r"\bmakes of (?:it|this|that)\s*[:\u2014-]\s*", re.IGNORECASE)


def _made_of(text: str) -> str:
    return _MAKES.split(text)[-1].strip()


_ALONE = re.compile(r"^\s*-?\s*[\[(]?(\d+)[\])]?\s*[.:]?\s*$")


def _numbered(answer: str, count: int, perceived: list[str] = ()) -> list[str]:
    """The readings in an answer, by number, wherever the numbers fall —
    on lines of their own or several on one line, which is how a small
    model writes them as often as not.

    A small model also copies the transcript back, numbering the moment
    as well as its reading: "1. Maria is in the study." and then "[1]
    Maria thinks…". A line that only repeats something perceived is an
    echo, not a reading, and is set aside before anything is counted;
    when a number is answered twice, the later answer is the reading.
    """
    echoes = {_words(line) for line in perceived}

    def echo(text: str) -> bool:
        said = _words(_LEAD.sub("", text, count=1))
        return bool(said) and said in echoes

    def unechoed(text: str) -> str:
        # "-1 <the moment, copied> Maria now thinks…": the numbering and a
        # copied moment opening the line are not part of the reading.
        text = _LEAD.sub("", text, count=1)
        for line in perceived:
            words = re.findall(r"\w+", line)
            if words:
                copied = re.match(r"\W*" + r"\W+".join(map(re.escape, words)) + r"\W*", text, re.IGNORECASE)
                if copied and copied.end() < len(text):
                    return text[copied.end():]
        return text

    kept = []
    for line in answer.splitlines():
        alone = _ALONE.match(line)
        if alone:
            kept.append(f"{alone.group(1)}.")
        elif not echo(line):
            kept.append(line)
    answer = "\n".join(kept)

    found: dict[int, str] = {}
    marks = [m for m in _MARK.finditer(answer + " ") if 1 <= int(m.group(1) or m.group(2)) <= count]
    for here, after in zip(marks, marks[1:] + [None]):
        text = answer[here.end(): after.start() if after else len(answer)]
        text = " ".join(text.strip().strip(",;/").strip().split())
        # A copied line can also ride along inside the reading itself, as
        # "Maria thinks … - Nobody touched it.", or open it, as "- 1 Maria".
        text = " - ".join(part for part in re.split(r"\s+-\s+", text) if not echo(part))
        text = _made_of(unechoed(text))
        if sum(c.isalpha() for c in text) >= 3 and not echo(text):
            found[int(here.group(1) or here.group(2))] = text
    written = [_made_of(unechoed(line)) for line in answer.splitlines() if line.strip()]
    if not found:
        # A small model asked for numbered lines does not always number
        # them. One line per moment is taken in order; a single sentence
        # answers "what do they think now", which is the latest moment's
        # question. Anything else is unreadable, and every moment keeps
        # its echo.
        if len(written) == count:
            found = dict(enumerate(written, start=1))
        elif len(written) == 1:
            found = {count: written[0]}
    return [found.get(n, "") for n in range(1, count + 1)]
