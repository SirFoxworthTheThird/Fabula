# What Fabula is

An app for **roleplaying stories** — the same shelf as DreamJourney AI, Fictionlab,
Xoul AI and the rest of the AI-roleplay category. People come here to play through a
story, of whatever kind they feel like: a heist, a romance, a haunting, a school, an
argument in a kitchen.

Two things make it different from the rest of that shelf:

1. **Every character is a separate agent.** Not one model puppeting a cast, but several,
   each with its own private knowledge, memory and reasons to speak. That is what makes
   a character able to be genuinely wrong, genuinely surprised, and genuinely unable to
   use something they never heard.
2. **The application runs locally.** Your machine, your stories, your file on disk. No
   account and no service in the middle. Which model answers is your choice — hosted,
   an aggregator, or something you run yourself — and the key is yours.

Everything else is in service of those two.

## Reading this before making a judgement call

Two rules that keep getting broken, both by me:

**Information asymmetry is the foundation, not the product.** The spec calls it "the
point of difference" from character-chat apps, and it is — it is what makes the fiction
trustworthy. But nobody plays a foundation. If a design question can be answered with
"does this preserve invariant 1" *and* "does this make a story better to play", the
second question is the one that decides it. Twice in this project the first question was
allowed to decide alone, and both times the answer was wrong.

**Breadth beats depth on any single mechanic.** Perception grading, degraded hearing,
trust movement, withholding, memory tiers — these are good, and none of them is the
product. A roleplay app that models earshot beautifully and cannot let somebody start a
story they thought of is not an app. Before deepening any one system, ask whether the
shallow version of a system that does not exist yet would be worth more.

## What "all kinds of stories" costs

The shipped worlds were quiet literary drama, because that is what the first one was and
the rest followed it — a sample of one genre pretending to be a sample of the form. Two
more now sit beside them, hand-written in the two shapes the shelf had never had:

* **`nightfreight`** — a job. A bonded warehouse at three in the morning, and three of the
  four people in it have already agreed what goes out on the four o'clock. The room is
  keeping something from *you*, which is the asymmetry the other way up.
* **`hartwell`** — a job from inside. You are in a bidding ring at a country-house sale and
  the widow it is being done to wants you to show her where to sit. The ring can talk in the
  library and has to change the subject when the door opens — which needed withholding to
  know who was listening.
* **`stillwater`** — a danger. A reservoir above a village on a wet night, and the
  resident engineer has not filed the report on what the gallery is doing. What is wrong
  is a *place*, and you have to walk down eighty steps to it.

What writing them taught, which is not what I expected:

**A genre is mostly a distribution of who knows, plus a clock.** The engine needed no new
mechanism for either of these. A heist is three people protecting one fact instead of one;
a thriller is pressures that are weather rather than family. Everything else — the rooms,
the intentions, the branch on who was standing there — is the same machinery the dinner
uses.

**The map stops being scenery when the story is somewhere.** `stillwater` has five rooms
and the thing that is wrong is in the furthest one, so people go down to it and come back
up, and the off-screen machinery finally has somewhere to be. Measured on it: four
pressures fired ten times, both intentions resolved where the player was not, four
departures, two time skips — in sixteen lines. `ashgrove` in sixteen lines is two people
in a kitchen.

**Traits are load-bearing and the thresholds are not obvious.** The foreman was written at
`reticence: 0.55` and could not deflect at all, because `WITHHOLD_RETICENCE` is 0.6 — so
the one conspirator who is actually in the room with you was the one who could not
stonewall. A character who cannot use the mechanism their scene is about is an authoring
bug with no symptom. Check the numbers against the code, not against the prose.

What is still untried: a comedy, which is tone rather than structure, and a romance, which
the `a wanting` shape covers for generated worlds and no hand-written world has.

And one the shelf itself taught: **`nadia_sokolova` was never a world.** It was the output
of importing a character card during the cards work, left in the worlds directory, and
swept into the package when the worlds moved. One room called `here` with an empty
description, no facts, and winterlight's blurb copied verbatim — so the shelf showed two
entries with identical text, one of which could not tell a story. A card import is
deliberately shallow; shipping one as a sample misrepresents the app. Removed. The rule:
**the worlds directory is a shelf, not a scratch directory** — anything written there by a
tool ends up in front of a person.

## What "local" means, and what it costs

**The application is local, not the models.** It runs on your machine — a package you
install and a service you start — and it keeps your stories in a SQLite file you own.
No account, no SaaS in the middle, nothing leaving the box that you did not point it at.
Which model answers is entirely your choice: a hosted endpoint, an aggregator, your own
llama server. Chosen in the app itself — a panel on the shelf, saved to
`~/.fabula/settings.json`, applying to stories already open — or with `--model` and
`--api-base` for one run. The key comes from the environment and only from there: the
panel reports which provider variables are set and where to put one that is not, and has
nowhere to store a credential even if it wanted to.

So model cost and latency are the *user's* bill and the *user's* wait, not a hardware
ceiling — which makes them an engineering problem rather than a disqualifier. They are
still real. A turn costs one model call per agent that bids, plus the narrator, plus one
reading per character who kept anything that turn:

```
ashgrove    (3 player lines) -> 16 model calls   (35 before readings were batched)
```

The bids and the readings now go out together rather than one at a time, which at 300 ms
a round trip takes `winterlight` from 15.3s to 9.4s for those three lines, and the win
grows with the number of people in the room with you. What is left is the part that
cannot be parallel: a character has to hear the last line before deciding to answer it,
so the replies are a queue by nature.

The wait that was worst was not a turn at all: it was the click. A scene's opening costs up
to eight calls and all of them used to sit between **Begin** and the first thing on screen
— 6.1s at a two-second model, measured in the browser. It is now split: opening a story
asks the model nothing and lands on the scene's authored first words, and the room opens
itself afterwards on the stream. The same click, 0.14s. The rule that generalises: a wait
the player spends *inside* the story, watching it happen, is not the same wait as one they
spend in front of a button, even when the clock says it is. Look for the others.

The next one was inside every turn. A turn reached the screen whole, when it was over: the
first answer existed after one round of bids and one line, then sat unseen while everybody
else had their go, the room filed what it made of it all and the clock moved elsewhere.
Measured over sixteen lines in four worlds at 300 ms a call, the first line existed at 0.5s
and was shown at 1.6s. Now each event goes out on the stream the moment it is in the log
(`Session.follow`, `LiveSession.early`), so it is shown at 0.5s. This is **not** token
streaming: an event is only in the log once every check on it has passed, so what goes out
early is exactly what the turn would have returned, sooner. What can still undo it is the
turn failing, and a failed take sends a retake frame for what it showed. Two things to
keep: a retake (`/again`) reuses the discarded take's sequence numbers, so its retake frame
has to go out *before* the new lines rather than after or the client drops them as
duplicates; and a line on screen mid-turn must not offer "take back to here" until the
room is done. The terminal still prints a turn whole, because it cannot unprint a take
that fails halfway.

~~The next thing available here is deferring the readings to the end of a turn.~~ Done,
and it was the biggest single cost in the engine. A reading used to be one call per
remembered moment per character, issued after every event, so a turn with four events
waited on four rounds of them one after another. Nothing inside a turn reads a reading
back (only a later scene, the reveal and the playtest dump do), so the belief is stored
the moment it forms and what the character made of it is asked at the end of the turn,
once per character, all at once (`Director.read_back`). Measured over twelve lines in four
worlds: 409 calls became 289, readings 196 became 76. Three lines of `ashgrove` at 300 ms a
call: 35 calls and 7.3s became 16 calls and 3.9s. One moment is still asked exactly as
before; several are one prompt with the moments numbered, and a small model that answers
without numbers is handled rather than lost (one sentence goes to the latest moment).

What is left, in order: the lines themselves (the product), the bids (one per character
in the ambiguous band, already in parallel), summaries of older history, and pressures.
Every one of those changes what somebody says or knows, so none of them is a free cut.

The other half of the same bill is *which* model answers, and the split that pays is by
job rather than by who: measured on `ashgrove` before the readings were batched, 24 of a
turn's 35 calls were the memory
readings, the summaries, the classifications and the director's beat — none of which
anybody reads — against 11 of character lines and narration, which are the product.
`--fast-model` sends the first group somewhere cheaper. The trap is that the readings feed
the context the *writing* model gets, so a bad second model shows up as a worse scene a
turn later rather than as bad filing; `/reveal` is where to look. Note what the measurement
ruled out: splitting "the director" from "the characters" would have moved one call in
thirty-five, because a character makes both the expensive call and most of the cheap ones.

The narration beats cost one call each, and the director choosing between them costs one
more per narration — measured at 1 to 2 extra calls across four player lines, because the
choice is only made once the narrator has won the turn and only when the moment could be
more than one thing.

The rule to carry: a feature that adds a per-character or per-moment model call is
spending somebody's money and somebody's patience. Decide how it will be paid for while
designing it, not afterwards. `--no-interpret` is a symptom of not having done that.

What being a local *application* does demand, and what is missing:

* ~~**Install without a toolchain.**~~ Done: `uv tool install git+…` and then `fabula`.
  uv fetches a Python if the machine has none, so "install it and type its name" is true
  on a box with no toolchain. What made that possible was not the install line but
  finding that the app did not work when installed at all: `worlds_root` defaulted to the
  relative path `worlds`, so a wheel installed anywhere but a clone opened on an empty
  shelf, and `--invent` wrote a generated world into whatever directory you were standing
  in. The worlds now ship inside the package and are copied to `~/.fabula/worlds` on
  first run. The rule that generalises: **a default that is a relative path is a bet that
  the user is standing in your source tree.** Grep for the others before adding one.

* ~~**A single file somebody can double-click.**~~ Done: `fabula-app` (`fabula/app.py`)
  is the launcher, frozen with PyInstaller by `tools/build_app.py` and built on Windows,
  macOS and Linux by `.github/workflows/app.yml`; a `v*` tag publishes the three files as
  a release. Measured: 115–140 MB a file, up in 2–8 seconds. It opens the browser, says
  in its window that closing the window stops it, and a second double-click finds the
  first copy (by asking the port, not trusting a note on disk: uvicorn re-raises the stop
  signal, so `atexit` never tidies up) and opens that instead of failing on the port.

  Four things it cost, each of which looked like it worked until it did not:

  - **An editable install is invisible to PyInstaller.** The first binary had no
    `fabula` in it. `--paths` the source root.
  - **litellm imports most of itself by name at run time.** Collect its submodules,
    and do *not* exclude `litellm.proxy` to save space: a completion imports
    `litellm.proxy.guardrails`, so the binary starts, shows the shelf, and fails on the
    first line anybody says. Which is why `tools/smoke_app.py` makes a real turn against
    a stand-in model rather than checking that the page loads — a smoke test that
    stops at the page passes every one of those broken builds.
  - **The key had nowhere to go.** A double-clicked app has no shell to export a
    variable from, and `.env` was read relative to the working directory, which for a
    double-click is wherever the OS felt like. The relative-default rule again. The key
    file now has a fixed home (`~/.fabula/.env`), the panel offers to create it — every
    line commented out — and open it in the person's own editor. The app still never
    sees, stores or returns a key; it makes an empty file and hands it over.
  - **A download loses the executable bit**, so macOS and Linux ship archived (`.zip`,
    `.tar.gz`) and only Windows ships bare.

  Still unpaid: the builds are unsigned, so Windows SmartScreen and macOS Gatekeeper
  warn on first open (the README says how to get past each), and macOS is Apple silicon
  only. Both are certificates and runners, which is to say money, and that is the
  owner's call.
* ~~**A library of your stories.**~~ Done: one SQLite file per story in
  `~/.fabula/stories`, listed, resumed and deleted from the CLI, the API and the web
  start screen. Sessions still live in memory, but a story no longer depends on one.

## What is authored, and the problem with that

Everything: worlds, rooms, facts, characters, pressures, scenes, items — all hand-written
YAML. That is right for the parts a story turns on and wrong as a way to *start* one. The
audience for this app does not write YAML. Any plan that ends with "and then the author
writes the file" has not finished.

The second dent, and the one that finishes the sentence: **a world can be written from a
sentence.** `fabula --invent "a heist that goes wrong in a hotel kitchen"`, or the box at
the top of the shelf, writes the same YAML an author would have written and the engine
plays it without knowing where it came from. What keeps it honest is that the rules a
world has to satisfy are now code (`fabula/inspect.py`) rather than tests: nothing reaches
disk that has not been read, and what cannot be made playable is deleted rather than
offered. Measured: a 1.5B cannot design one and refuses; a 3B can.

It writes the complications too — pressures and intentions, the parts that make a scene
escalate rather than converse. Asked for in plain words; the trigger vocabulary never
leaves `invent.py`, because the evaluator raises on a key it does not recognise, so a
made-up one is a world that cannot be played rather than a pressure that misfires. A
generated pressure only ever narrates, a generated intention is never the player's, and a
complications call that fails loses the complications rather than the world.

And it goes somewhere: the first scene is over when the secret is said out loud, and what
follows is one of two mornings, chosen by whether the one person it is news to was standing
there for it. That branch is built in `invent.py` and never asked for — the model is told
the two situations in words and writes the prose — which is the one place the asymmetry
pays a *story* back rather than only a projection.

~~And only ever the one shape of story.~~ The premise is now asked what kind it is, from a
closed list — **a secret**, **a conspiracy**, **a job**, **a wanting**, **a danger** — and the answer
changes what the room is circling, who is holding it, and what the two scenes after it are.
It is a brief and nothing branches on it: every shape compiles to the same YAML, which is
why an unrecognised one falls back rather than losing the world. Measured on the 3B: 10 of
10 premises classified as intended, two seconds a call. The one that missed first time —
"a heist that goes wrong" read as a danger — is the reason the prompt now says that a plan
going wrong is still a plan.

The half that only showed up end to end: the 3B **chose** the conspiracy correctly and then
**built** a confession, giving the secret to one person after being told in plain words to
give it to three. Which is the rule again, and it keeps needing relearning — *a structural
claim gets a structural guarantee.* If a shape says everybody is in on it, hand them the
fact in code. Anything you can only ask a prompt for, a small model will eventually not
do.

The constraint that shaped the list was that **withholding was not audience-aware.**
Somebody pressed on a fact they protect deflected whoever asked, so a secret was kept from
*the room*, never from one person in it, the player was always the one it was being kept
from, and "you are on the crew" was a story this engine could not tell. It can now. **A
secret is kept from whoever is not in on it**, and in on it means protecting the same fact
(`memory.among_keepers`) — an authoring convention every shipped world keeps, that people
who share a secret know they share it. Three places changed and they have to move
together: the withholding bid (pressed by one of your own with nobody else listening is not
being pressed), the `_gives_away` guard (a keeper may name it when only keepers can hear),
and the keeper's own prompt (who else is in on it, and who in the room is not). The
player's character may protect a fact too, which is what makes them one of the ring, and the header says what they are keeping.
Generated worlds got it the same day as **a job** — everybody but one in on it, the player
among them, made true in code rather than asked for, for the same reason the conspiracy's
topology is.

The fourth place was the one that would have been a regression: **"the fact has been
spoken" now means it reached somebody it was kept from.** Said by a keeper, a hearer has to
be an outsider; said by an outsider — the player putting it to them — it is already out.
Before keepers could talk, those were all the same question; after, nightfreight's crew
talking in the cage with nobody else there would have ended your night. `hartwell` is the
world written for it: you are in a bidding ring with two dealers, and the widow it is being
done to is standing next to you when it opens — with a reserve of her own that nobody in
the ring knows about, because a con where the mark is only ever a mark has one side.

~~And no goals.~~ ~~And no items.~~ Both done, and both free: they come back from the
complications call that was already being made. A generated world can now put a secret in
a *room* — a letter, a receipt — as well as in somebody.

An item is the one piece of authored prose that is *supposed* to name a fact, which makes
it the exception to the rule everything else obeys: the text keeps the keywords and
`inspect` holds the line instead (it may name the one it reveals and no other). Its
**name** obeys the ordinary rule, because the room can see what you are holding.

Finding that out also found the thing worth more than the feature: **`/read` existed in
the terminal and nowhere else.** No endpoint, no button. Every item in every world was
unreachable from the app most people use, including the one hand-written item in the
shipped worlds.

**A keyword is its words, not its spelling.** `mentions_fact` used to be a substring search,
so it missed 13 of 20 ordinary rephrasings of the shipped secrets ("they swapped the seals"
for `the seal swap`) and found `the plane` inside "the planet". It now matches the words
that carry meaning — filler like "the" and "o" dropped, inflections met, any order, close
together in one sentence — and gets all 20, measured in `tests/test_mentions.py`. Two things
follow. The matcher getting better at noticing made one authored line in `winterlight` a
leak: Yusuf's hidden intention moved "a drum from the reserve stack", a true paraphrase of
`reserve drums`, and had to be reworded. And "the key" now means "key", so the scenery check
in `inspect` judges a keyword by the same words it is matched on. What it still cannot do is
understand: "the shards" for a broken music box shares no word with it. That stays
`classify`'s job, where a model proposes and the engine checks.

## Mechanisms nothing reaches

Three times in two days the same failure: machinery that works, has tests, and that no
route through the app arrives at. So it was audited rather than waited for — instrument
every distinctive mechanism, play every shipped scene both ways, and count.

The method has one trap worth keeping. **"Reached" and "produced something" are different
questions.** A fake model answers a request for a beat id with prose and a request for a
world with a paragraph, so eight mechanisms that the engine calls hundreds of times
produced nothing at all — indistinguishable, in a naive counter, from machinery nothing
calls. Count both or the report is noise.

What it found:

* **`departure` was an event kind nothing could produce.** A beat, a narrator instruction
  and a degraded template — "footsteps fading from {location}" — for a kind no code path
  ever built. Which made moving *half an event*: the room you walked into saw you arrive,
  the room you walked out of perceived nothing, so somebody sitting at the table did not
  see you stand up and go. Fixed; it is a perception hole, not a missing nicety.
* **Three of the ten beats are unreachable by construction** — `arrival`, `departure`,
  `time_skip`. They can only be offered when such an event is the loop's anchor, and the
  only ones that exist come from pressures (deliberately excluded, since a pressure's
  effect is already prose) or from `_meanwhile`, which runs after the loop. Reaching them
  costs an arbitration round per move, which was measured and rejected earlier the same
  day. Left alone, deliberately, and written down here so the next person does not
  rediscover it as a bug.
* ~~**Room discovery is terminal-only.**~~ Closed: a world with `discover_rooms` tells the
  browser so (`can_discover`), and the "Go to" row offers *somewhere else…*, which takes a
  name. The route lets an unwritten name through only in those worlds; a two-room house
  still has no library.
* Four dead imports, one of them `choose_beat`, which is what an abandoned path looks like
  from outside: the route that replaced it went somewhere else.

Three guards now run on every push. Two are cheap structural questions — **every event
kind is one something builds**, and **every verb the terminal understands has a way in
from the browser**. The third is the one that matters: **`fabula-audit`** plays the whole
shelf the way a player would and counts which mechanisms are reached and which produced
anything, and `tests/test_audit.py` fails if anything goes unreached. Eight seconds. With
the house held still the way it was before that fix, it reports five mechanisms never
reached — it would have caught the original failure on the day it was introduced.

That audit was first written as a scratch script and **lost when the container was
replaced**, with this file still telling the next person to re-run it. The tool that found
most of this project's real bugs was the one thing not in the repository. The same went
for the browser checks, now `tools/walkthrough.py`: it opens the app in Chromium against a
fake model, walks the journeys that have broken before, and exits non-zero if one fails.
Measuring is part of the project, and its tools live in it.

The fourth tool is **real prose kept as a fixture.** `fabula-playtest --record` writes down a
real model's answers (replies only, never prompts, endpoints or keys) and `--replay`
plays them back offline. `tests/test_recorded.py` replays everything in
`tests/recordings`, which are three scenes on a local Qwen2.5-3B at 8–15 KB each. The
first replay found a bug on its first run: pressure prose was never checked by the guards
every other narration passes, and a 3B had the mother calling upstairs rendered as *the
player* shouting a line she never said. FakeLLM could not have shown it, because its text
names nobody. Know what a replay cannot do: the model never re-reads the prompt, so a
leak *through a prompt* is invisible to it. It tests everything deterministic that runs
on what a model sends back. Re-record after changing when calls are made (the test
tolerates 10% unanswered) and read the transcript while you are there. Every time so
far, reading it found something — the third time, that the playtest never said where a
scene had ended, so an ending that happened read exactly like one that never came. It
marks the line now.

## What the rest of the shelf has

Measured against the category rather than against the spec, three things were missing and
one is now built.

**A way to fix what the model just wrote.** Swipe, edit, delete-back: it is the first
control anybody reaches for, and this app had only `/again`. Now any line can be taken
back, in the browser or with `/back`. The design constraint worth remembering: the event
log is append-only and defended by SQLite triggers, so a rewind *withdraws* events rather
than deleting them, and `get_events` filters at the single funnel every other subsystem
reads through. What was derived (beliefs, readings) is deleted; what was *moved* (trust,
interaction counts, closed goals) is reset and replayed from the authored values, because
an increment is not something a delete can undo.

**Token streaming is closed off, and it is worth knowing why.** Every competitor streams
the reply as it is written. This engine checks everything a character says *after* it is
written and before it becomes an event — the secret-keeping guard, `invents_a_fact`,
`_plays_the_player`, the repeat guard — so streaming would put words on screen ahead of the
checks, and retracting them afterwards tells the player anyway. A guard you can read around
is not a guard. What ships instead is `Watched`: the wire carries a key and a job, never
content, and the player sees the room take its turn one agent at a time — each line arriving
the moment it has passed its checks and become an event, which is the granularity the guards
allow. Do not "improve"
this into token streaming without first moving those checks somewhere they can run before
the words are shown.

~~**Nobody can share anything.**~~ Done: character cards read and written, `--card` in and
`--cards` out, PNG and JSON, no new dependency. Two things to keep hold of. **The
instructions are dropped on the floor** — `system_prompt`, `post_history_instructions` and
`character_book` are absent from `cards.KEPT`, because a card is a file off the internet
and those fields exist to reach a model as instructions; the absence *is* the security
property, so do not add them back for fidelity. And an imported card costs **no model
call**: it becomes one room with the two of you in it, which means no facts and therefore
no secrets. That is shallow on purpose. Generating a world around somebody else's character
would put words in their mouth before the player had met them.

And a whole world, as one file: `--share` and `--add-world`, a link under every world on the
shelf and a picker under the invent box. A `.fabula` is a zip of the YAML and named art and
never anybody's stories. Opening one is a file off the internet landing on the shelf, so
`sharing.py` only ever writes names it has checked, counts bytes as it reads them, and puts
nothing on the shelf that `inspect` has not passed. Two things it taught. **Opening the same
file twice must not shelve it twice** — that is the `nadia_sokolova` failure again, two
entries with identical text — so an identical world already there *is* that world, and a
different one beside it is retitled "(2)". And **art is served from our own origin**, so an
SVG that arrived in somebody's world could run as the app if opened at its URL; every image
response now carries a sandboxing CSP. That hole predates sharing (any copied-in world had
it); sharing is what made it one click away.

**The player can steer.** A standing note — `/steer`, or the button under the composer —
read by the situation writer and the narrator and by nothing else. The line that matters:
it never reaches a character's prompt, because a note that steered what Maria *said* would
be the player operating an agent that is supposed to be somebody else, and that is the
whole thing this engine protects. So it shapes what happens and how it is described, not
what people say; do not "improve" it by threading it into `generate_utterance`. It needs no
guard of its own, because the narration it influences is still checked by `invents_a_fact`
afterwards.

~~**And nothing ever happens anywhere else.**~~ The thing this design makes possible that
one model puppeting a cast cannot do — somebody acting in another room while you are not
there — was built to the last piece and never ran once. Measured across fourteen player
lines in two worlds: zero time skips, zero off-screen actions, eleven authored intentions
waiting. `advance_time` was reachable only from a button the player had no reason to
press, and nothing anywhere sent a character out of the room, so the cast converged on the
player in the first turn and every intention became unreachable — an intention happens
*somewhere*, and they were all here.

Two rules came out of it that are worth more than the feature:

**A mechanism with no trigger is not a feature, it is a fixture.** Every piece worked in
isolation and had tests. What nothing tested was whether the ordinary path through the
engine ever reached them. Before building the next deep thing, play fourteen lines and
count how many times it fired.

**The cast converging on the player is the engine's default and it is wrong.** Pressures
fetch people *to* you; nothing sends anybody away. That shows up as rooms that empty of
meaning, maps nobody uses, and a world that is really one room with a backdrop. Anything
that gives characters somewhere else to be is worth more than another mechanic in the room
you are already in.

Measured on a 3B once it ran, and the payoff is real: Maria leaves, you perceive it only as
"a door somewhere near the study", she finishes the letters where you are not, and when you
walk into the study the room shows you the stack before she mentions it — and then she
mentions it unprompted. The perception grading that was built for secrets turns out to be
what makes *this* good: you are not told she left, you hear a door.

## Not a game

Scenes, end conditions and an onward button are game furniture. Some stories are better
for them and plenty are not: meeting a childhood friend after twenty years is not
something you complete, and a school year is somewhere you stay. So a story can be played
**open-ended** — chosen by the player where they pick it, because the same house can be
one you finish or one you live in, and that is not the author's call.

The half that matters is not hiding the endings, it is that **the engine writes what
happens next**. Pressures have `max_fires`; measured on `ashgrove/the_dinner`, all three
are spent by the seventh player line and every turn after that is identically two people
talking with a narration between them. Nothing reports it, and no amount of authoring
fixes it, because the twentieth complication is the one nobody wrote.

Two things to keep hold of when extending this. An invented situation is an *ordinary
`Pressure`* — not a new event kind and not a second path through perception — which is why
the feature is one function rather than a fork in the director. And the writer is told
less than the director is allowed to know: never the facts, because the deterministic
guard downstream can only catch a secret's literal keywords and a writer that had been
told could paraphrase around them.

The instinct to reach for next, and to be suspicious of: giving this more *narrative*
authority — arcs it plans, characters it introduces, secrets it invents. Every one of
those is a claim the engine cannot check, and the reason this one is safe is that its
whole output is one sentence of narration in a room that already exists.

**The client is no longer only prose.** A world has a cover and everybody in it has a
picture — an `image:` pointing at a file when somebody drew one, and a plate drawn from the
id when nobody did, which is every generated world. That ordering is the point: art is the
one thing an author cannot write in YAML, so the generated version is the default and the
file is the override, and no screen is ever an empty frame waiting for something that does
not exist. Rooms deliberately have none: worlds and characters are what a person browsing
a shelf and sitting in a room actually needs to see, and a picture per room is a third
asset type, a POV question, and a reason to redraw the view every time somebody walks
through a door. Asked and settled — do not add it back as a gap.

The first dent: **the character you play is yours.** A name and a line about how
you come across, chosen where you pick the story, with the name substituted through every
piece of authored prose that used the old one and the line becoming something the room
actually perceives. And everybody else can be named too, by the same substitution done for
the whole cast in one pass — which is what makes swapping two names a swap.

Building that found the thing worth more than the feature: **the name you chose stopped at
the first seam.** `go_on` opened the next scene without the player, so a story played as
Wren was played as Elena from the second scene on. Nothing tested a choice made at the
start of a story against the *end* of the first scene. Anything a player chooses once is
a value every later `Session.open` has to be handed, and the seam is where to check it.
