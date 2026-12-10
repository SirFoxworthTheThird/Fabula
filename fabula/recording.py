"""A real model's answers, kept, and played back without the model.

Everything the engine knows about how it behaves on real prose came from
whichever model was running the day somebody looked — and the tests run
on `FakeLLM`, whose every line is "(a pause)". The guards that matter most
(`_gives_away`, `invents_a_fact`, `_plays_the_player`, the repeat guard,
`mentions_fact` itself) were therefore only ever tested on text a model
would never write.

So a session against a real model can be recorded — `fabula-playtest
--record` — and the recording replayed anywhere, offline, for free, by the
test suite. A recording is the model's half of the conversation only: for
each call, the key it was made under, a digest of what was asked, and what
came back. Never the prompts themselves (they hold the whole world and
would make a fixture as large as a novel), never the endpoint, never a
credential — there is nowhere in the format to put one.

**Replay is exact first and faithful second.** The engine asks a model the
same questions in the same order whenever it is given the same answers,
so an unchanged engine replays every call by its digest. A changed one —
a prompt reworded, a call added — asks something that was never recorded;
the answer it gets is then the next one recorded under the same key (the
same character, the same job), which is still that model's prose in that
character's mouth. What a replay cannot do is answer a key it never saw,
and it says so rather than inventing: those calls are counted, and get
FakeLLM's placeholder so the session can finish and be read.
"""
from __future__ import annotations

import hashlib
import json
import threading
from collections import defaultdict, deque
from pathlib import Path

from fabula.llm import FakeLLM, LLMClient

FORMAT = 1


def digest(system: str, prompt: str, key: str | None) -> str:
    return hashlib.sha256(f"{key}\n{system}\n{prompt}".encode()).hexdigest()[:24]


class Recording:
    """Pass every call through to a real client and write down the answer.

    Thread-safe, because a turn's bids and readings go out together. The
    file is written as it goes, one line per call, so a session cut short
    by a dead server or a ^C still leaves everything it got.
    """

    def __init__(self, inner: LLMClient, path: Path, about: dict):
        self.inner = inner
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._file = self.path.open("w", encoding="utf-8")
        self._write({"fabula_recording": FORMAT, **about})

    def _write(self, record: dict) -> None:
        with self._lock:
            self._file.write(json.dumps(record, ensure_ascii=False) + "\n")
            self._file.flush()

    def complete(self, system: str, prompt: str, key: str | None = None) -> str:
        reply = self.inner.complete(system=system, prompt=prompt, key=key)
        self._write({"key": key, "asked": digest(system, prompt, key), "reply": reply})
        return reply

    def close(self) -> None:
        with self._lock:
            self._file.close()


def read(path: Path) -> tuple[dict, list[dict]]:
    """The header and the calls of a recording."""
    lines = [json.loads(line) for line in Path(path).read_text(encoding="utf-8").splitlines() if line]
    if not lines or lines[0].get("fabula_recording") != FORMAT:
        raise ValueError(f"{path} is not a fabula recording")
    return lines[0], lines[1:]


class Replay:
    """Answer from a recording, and keep count of how faithfully."""

    def __init__(self, path: Path):
        self.about, calls = read(path)
        self._lock = threading.Lock()
        self._exact: dict[str, deque[int]] = defaultdict(deque)
        self._by_key: dict[str | None, deque[int]] = defaultdict(deque)
        self._replies = [call["reply"] for call in calls]
        self._used = [False] * len(calls)
        for index, call in enumerate(calls):
            self._exact[call["asked"]].append(index)
            self._by_key[call["key"]].append(index)
        self._fallback = FakeLLM()
        self.exact = 0
        self.by_key = 0
        self.unanswered: list[str | None] = []

    def _take(self, queue: deque[int]) -> int | None:
        while queue:
            index = queue.popleft()
            if not self._used[index]:
                self._used[index] = True
                return index
        return None

    def complete(self, system: str, prompt: str, key: str | None = None) -> str:
        with self._lock:
            index = self._take(self._exact[digest(system, prompt, key)])
            if index is not None:
                self.exact += 1
                return self._replies[index]
            index = self._take(self._by_key[key])
            if index is not None:
                self.by_key += 1
                return self._replies[index]
            self.unanswered.append(key)
        return self._fallback.complete(system=system, prompt=prompt, key=key)

    @property
    def calls(self) -> int:
        return self.exact + self.by_key + len(self.unanswered)

    def report(self) -> str:
        line = f"replayed {self.calls} calls: {self.exact} exactly, {self.by_key} by key"
        if self.unanswered:
            keys = ", ".join(sorted({str(k) for k in self.unanswered}))
            line += f", {len(self.unanswered)} never recorded ({keys})"
        return line
