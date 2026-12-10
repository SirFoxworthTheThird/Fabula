"""The character the player brings.

Everything in a world is authored, and that is right for the parts a
story turns on. It is wrong for the one person the player is: being
handed Rook, or Elena, or Ana Reyes is being handed somebody else's
character to wear, in an app whose whole point is playing a story of
your own.

So a story can be started as somebody you named. Two fields, and each
has to actually reach the fiction or it is decoration:

* **A name.** It replaces the authored one everywhere the author wrote
  it — the other characters' personas, their notes about you, the
  pressures, the room descriptions — because a sister who calls you
  Elena while the screen says Wren is worse than no renaming at all. It
  is a substitution over authored text, so it can rename and nothing
  else: it adds no information and removes none.

* **How you come across.** One line, and it becomes the first thing the
  room perceives about you — an ordinary event in your own room, filtered
  like any other, so the people standing there can react to it and the
  people elsewhere never see it. Which is also why it is asked for as
  what *anyone can see*: a private truth put here would be handed to
  everybody in earshot, which is the one thing this engine exists not to
  do.

And the rest of the cast can be named too. The same substitution, over
the same authored text, for anybody the player wants to call something
else — so the sister can be somebody they know, and the house the story
happens in can be full of people with names that mean something to the
person playing it. Ids never change: a name is what the prose and the
screen say, and nothing the engine keys on.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

# A name is substituted into authored YAML before it is parsed, so it
# must not be able to change the *shape* of that YAML. Rejected rather
# than escaped: the set below is punctuation nobody's name needs, and a
# name is not the place to be clever. Everything else — any script, any
# accent — is allowed, because the engine speaks no language of its own.
FORBIDDEN = set("\"\\:{}[]#&*!|>%@`\n\r\t")
NAME_LIMIT = 40
LOOK_LIMIT = 240


@dataclass(frozen=True)
class Player:
    """Who the player is playing. Empty means the authored character."""

    name: str = ""
    look: str = ""
    # Everybody else the player wants called something else, as
    # (character id, name) pairs. A tuple so the whole thing stays
    # hashable and frozen, like the rest of the player's choice.
    cast: tuple[tuple[str, str], ...] = ()

    @property
    def given(self) -> bool:
        return bool(self.called or self.look.strip() or self.names)

    @property
    def names(self) -> dict[str, str]:
        """Who else is renamed, character id to the name as it is used."""
        return {cid: _spelled(name) for cid, name in self.cast if _spelled(name)}

    @property
    def called(self) -> str:
        """The name as it is actually used, everywhere.

        An apostrophe is part of plenty of names and none of anybody's
        business to refuse — but a straight one can close a single-quoted
        YAML scalar, and the name is substituted into authored YAML. The
        typographic one cannot, reads identically, and is what a
        typesetter would have used anyway. Done here, once, so the prose,
        the screen and the saved story all agree on the spelling.
        """
        return _spelled(self.name)

    def complaint(self) -> str | None:
        """Why this cannot be used, or None."""
        name, look = self.called, self.look.strip()
        for given in [name, *self.names.values()]:
            if len(given) > NAME_LIMIT:
                return f"that name is longer than {NAME_LIMIT} characters"
            if any(character in FORBIDDEN for character in given):
                return "a name cannot contain quotes, colons or brackets"
        given = [n.lower() for n in [name, *self.names.values()] if n]
        if len(given) != len(set(given)):
            return "two people cannot be given the same name"
        if len(look) > LOOK_LIMIT:
            return f"keep it to {LOOK_LIMIT} characters — one line is enough"
        if any(character in "\r\n" for character in look):
            return "one line, not several"
        return None


def _spelled(name: str) -> str:
    return name.strip().replace("'", "\u2019")


def rename(text: str, was: str, now: str) -> str:
    """Call one authored character by another name. See `rename_all`."""
    return rename_all(text, [(was, now)])


def rename_all(text: str, pairs, authored=()) -> str:
    """Call authored characters by the names the player gave them.

    The full name, then the first name and the surname on their own, so
    "Ana Reyes", a later bare "Ana" and "Mrs Reyes" all land — and land on
    the right halves of the new one. Word boundaries and case, so an id
    like `ana:` in a relationship map is untouched while the prose above
    it is not.

    All at once, in one pass, so that swapping two people's names swaps
    them rather than calling both of them the second. And a part of a name
    is only renamed when it is nobody else's: in a family of Reyes, "Reyes"
    on its own could be any of them, so it is left alone. `authored` is
    every name in the world, renamed or not, to judge that by.
    """
    table: dict[str, str] = {}
    for was, now in pairs:
        was, now = was.strip(), now.strip()
        if was and now and was != now:
            table[was] = now
    if not table:
        return text
    everybody = {n.strip() for n in authored if n and n.strip()} | set(table)

    def owners(part: str, index: int) -> set[str]:
        return {n for n in everybody if len(n.split()) > 1 and n.split()[index] == part}

    for was, now in list(table.items()):
        old, new = was.split(), now.split()
        if len(old) < 2:
            continue
        # First names always have a counterpart; a surname only when the
        # new name has one, since "Mrs Ana" is not anybody's name.
        for index in (0, -1) if len(new) > 1 else (0,):
            part = old[index]
            if part in everybody or owners(part, index) != {was}:
                continue
            table.setdefault(part, new[index])
    pattern = "|".join(re.escape(old) for old in sorted(table, key=len, reverse=True))
    return re.sub(rf"(?<!\w)(?:{pattern})(?!\w)", lambda m: table[m.group(0)], text)
