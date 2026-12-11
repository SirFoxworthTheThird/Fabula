# Playing Fabula

Everything the app does, in the order a player meets it. The short version is the [README](../README.md); how it works and why is in [design](design.md); writing a world is [authoring](authoring.md).

## Quickstart

Without a terminal: download the file for your system from the
[releases page](https://github.com/SirFoxworthTheThird/Fabula/releases) and open it, as the
README's *Download and play* section describes. It opens Fabula in your browser and keeps a
small window open while it runs; closing that window stops it, and your stories are saved as
you go. A hosted model's key goes in `~/.fabula/.env`, which the **Open the key file** button
on the shelf creates for you and opens in your own editor.

With a terminal:

```bash
uv tool install git+https://github.com/SirFoxworthTheThird/Fabula
fabula
```

That is the whole install. [uv](https://docs.astral.sh/uv/) fetches a Python of its own if
the machine has none, puts the app in an environment that is not shared with anything
else, and leaves `fabula` on your `PATH` — so "install it and type its name" is true on a
machine with no toolchain on it. `pipx install git+…` does the same if you already have
pipx. Everything the app needs travels in the package: the worlds, the client, the art.

The worlds land in `~/.fabula/worlds` the first time you start it, beside the stories in
`~/.fabula/stories`, and they are ordinary directories of YAML — open one and change it.
An upgrade adds worlds it has never handed you before and never writes over the copy you
have, because by then it is yours.

To work on the engine rather than play it, install the checkout instead:

```bash
git clone https://github.com/SirFoxworthTheThird/Fabula && cd Fabula
pip install -e ".[dev]"
pytest
```

Python 3.11+. The app's shelf offers any model already running on this machine; for a
hosted one, set a provider key. The browser app opens no story without a model. The
terminal tools still fall back to placeholder text, with a warning on stderr:

```bash
export OPENAI_API_KEY=...     # ANTHROPIC_API_KEY, GEMINI_API_KEY etc. are also detected
```

Name a model with `--model` and the key for it is checked *before* the story opens, so a
key that was never set is one sentence rather than a provider traceback several turns in.
A model on this machine (an endpoint on `127.0.0.1` or `localhost`) needs no key at all.

**On Windows / PowerShell**, the environment variable is set differently, and the
`fabula-*` console scripts only exist if `pip install` ran *after* they were added and
your Python `Scripts\` directory is on `PATH`. Running them as modules sidesteps both
problems and always works:

```powershell
$env:OPENAI_API_KEY = "..."
python -m fabula.playtest fabula/worlds/ashgrove the_dinner
python -m fabula.cli ashgrove the_dinner
python -m fabula.api --port 8000          # the service
python -m fabula.measure fabula/worlds/ashgrove the_dinner
```

`fabula` and `fabula-serve` take a world by *name* and look it up under `--worlds`
(`~/.fabula/worlds` unless you say otherwise); `fabula-playtest` and `fabula-measure` take
a path to one, which in a checkout is `fabula/worlds/<name>`.

If those report `No module named fabula`, the install itself did not take — check with
`python -c "import fabula; print(fabula.__file__)"` and re-run `pip install -e .` from
the repository root, using the same interpreter you are invoking.

### Play

```bash
fabula
```

That starts the app and opens it in a browser: your stories on top, worlds underneath,
and a scene to click. It is the whole app — the shelf, play, the reveal — and it needs no
build step, because the client is one HTML file the service hands you.

If the port is busy (another copy is already open), it takes a free one and says which.
`--no-browser` starts it without opening anything, `--port` picks the port.

### Play in a terminal

```bash
fabula --terminal                      # your stories, in words
python -m fabula.cli ashgrove the_dinner
```

You are Elena, in the kitchen with your brother Tomás. Your sister Maria is in the
study. Tomás is sitting on something he does not want Maria to hear.

A scene opens by telling you what you have walked into — an authored paragraph, the same
every time, addressed to you and perceived by nobody else in the room, which is what lets
it be written in the second person and mention what only your character would know coming
in. Then the room is described, and whoever is standing there gets to speak first if they
want to: a story that opens on a bare prompt puts the whole burden of
starting it on you — you arrive somewhere, nobody says anything, and the only way to find
out you are not alone is to talk to the air. One beat, and no pressures: a greeting is the
room noticing you, while a pressure is the director escalating, and a story whose first
move is its own complication has started without you. And when nobody *is* there to
answer, the room answers — a player alone used to speak into "No one answers." and nothing
else, which is not a story.

```
Elena> Tomás, you've been strange all evening.
/go study      move to another room
/wait          let time pass, resolving what happens off-screen
/look          take in the room — off-screen events here expand into detail
/again         throw the last moment away and play it again
/reveal        when you are done: what you could not perceive (a spoiler)
/quit
```

`the_reckoning` is the same three people with nowhere to hide — one room, and an ending
the director escalates toward. Swap the scene name to play it.

### Start a story you thought of

```bash
fabula --invent "a heist that goes wrong in a hotel kitchen"
```

or the box at the top of the shelf in the browser. A world is written — three or four
rooms, two to four people, something one of them is not saying — as the same YAML an
author would have written, into the same directory the shipped worlds live in. The shelf
then lists it beside them and the engine plays it without knowing where it came from. Edit
it afterwards like anything else.

What makes it more than a wish is that **the engine disposes**. Ids are made here, not
taken from the model; references are dropped unless they resolve; exactly one character is
the player whatever it said, and they protect nothing, because the player is the one who
does not know. Nothing reaches disk that `inspect.py` has not read, and a world that
cannot be made playable is deleted rather than offered.

The rule a generator breaks constantly is the one about authored prose naming a fact — it
writes a room description that says "the second key" and hands the secret to the scenery,
where it satisfies `fact_spoken` before anybody has spoken. Those come back as complaints,
each gets one rewrite with the forbidden words spelled out, and what still fails is dropped
rather than shipped. What it had to rewrite or lose is reported, not buried.

**And not every premise is the same story.** Every generated world used to be one: somebody
is hiding something, and the morning after it came out. A heist got that. A love story got
that. Which is the same mistake as the five shipped worlds all being quiet literary drama,
arrived at from the other direction.

So the premise is asked what kind of story it is, from a closed list, and the answer changes
what the room is circling, who is holding it, and what the two scenes after it are:

| | what is being held | who holds it | and then |
|---|---|---|---|
| **a secret** | something somebody did and never said | one of them | the morning after it was said |
| **a job** | a plan you are part of, with a time on it | all of you but one | they found out with you there, or without you |
| **a conspiracy** | a plan, already made, with a time on it | all of them but you | they went through with it, or did not |
| **a wanting** | something somebody has wanted to say *to you* | one of them | it was heard, or it was not |
| **a danger** | something wrong with the place, that will not wait | the one who knows | it was in time, or it was not |

Measured on the same Qwen2.5-3B the rest of the generator was measured on: **10 premises
out of 10** classified as intended, at about two seconds a call. The first eight scored
7/8, and the one it got wrong is the one worth keeping in the prompt — *a heist that goes
wrong in a hotel kitchen* came back as `a danger`, because "goes wrong" reads as danger.
Two lines fixed it: a plan going wrong is still a plan, and a danger is a place that is not
safe rather than a plan that was not.

Then playing the whole thing through found the other half. Asked end to end for that heist,
the 3B chose `a conspiracy` correctly, wrote a playable hotel in 321 seconds — and gave the
secret to **one** person, which is the shape it had just been told not to write. So the
topology is not asked for any more. A shape that says everybody is in on it has the engine
hand the fact to every character who is not the player, because *who holds it* is the whole
difference between a conspiracy and a confession, and that is the kind of claim this
generator makes true rather than hopes for.

The vocabulary never leaves `invent.py`, exactly as the trigger keys never do — but unlike
a trigger key, a shape the model invents is not fatal. It is a brief and nothing branches
on it: every shape compiles to the same YAML, so an unrecognised one falls back to the
first rather than losing the world. Which shape it chose is reported, because a heist that
came out a confession is the failure nothing else reports.

**Four of them are one-to-many, and for a long time all of them had to be.** Withholding
was not audience-aware: somebody pressed on a fact they protect deflected *whoever asked*.
So a secret was kept from the room, never from one person in it, the player was always the
one it was being kept from, and "you are on the crew" was a shape this engine could not
play. It can now — a secret is kept from whoever is not in on it (see *Who is in on it*,
below) — and **a job** is that shape: you and two others protect the same fact, the fourth
person in the room is the one it is being done to, and the scene is over when they find out.
The topology is made true in code exactly as a conspiracy's is: everybody but one, the
player among them, and the one left out is whoever the model left out or, failing that,
somebody who does not start in the player's room.

`a conspiracy` stays the other way up: you are the one nobody is telling.

Measured on the same 3B with twelve premises, five meant as jobs: **11 of 12**, about a
second and a half a call. Every job landed, including *a heist that goes wrong in a hotel
kitchen*, which before this shape existed was the conspiracy test case. The miss is
*the ship's crew is planning to leave me behind on the island*: a conspiracy against you,
which came back `a job` because the word "crew" is what the prompt says jobs have. Two
rewordings were tried, saying a plan made against you is a conspiracy even when they are a
crew, once among the definitions and once in the summary line. Neither moved it, so neither
was kept: a prompt rule that did not measure is not a rule.

**And it can put the secret in a room rather than in somebody.** An item is a letter, a
receipt, a logbook — something you pick up and read — and it is a second channel for the
same asymmetry: whoever reads it knows, whoever does not, does not, and the room can see
you reading without seeing what you read. It follows for free that reading a file is not
the same as saying what is in it, so an arc waiting for somebody to say it out loud is
still waiting.

Two rules, and they are opposites for a reason. **What it says is the one piece of
authored prose that is allowed to name a fact** — that is what reading it is *for*, so it
is the one thing the keyword-stripping repair is not run over, and `inspect` holds the
line instead: an item may name the fact it reveals and no other, because one carrying
somebody else's secret hands it over to whoever opens it. **Its name is not allowed to** —
whoever is standing there sees what you are holding, and a folder called "the second key"
says it out loud before it is opened. And it never goes in the room the story opens in:
the point of a thing is that somebody has to go and find it.

**And they are reachable now.** `/read` existed in the terminal and nowhere else — no
endpoint, no button — so every item in every world was invisible to anybody playing in a
browser, ardenhall's grey folder included. The room's state now names what is in it (names
only; the text is never in the state, or it would have been handed over before anybody
opened anything), and there is a **Read** row beside **Go to**.

**And the cast wants things.** A generated world used to have no goals at all, which made
it a cast that only reacts — a goal raises the bid when its subject comes up and closes
once the subject is out, so it is the difference between somebody *keeping* a secret and
somebody who merely happens to hold one. They come back from the question that was already
being asked, so they cost nothing: the person holding it wants to get through the evening
without it coming up, and the person who has noticed wants to know. A goal naming a fact
this world does not have is resolved to nothing rather than shipped, because one that
points at a missing fact stays open for ever and raises nobody's bid, silently.

It also writes the parts that make a scene **escalate rather than converse**: pressures,
which are the room having its own opinion about how long this can go on, and intentions,
which are what somebody does while nobody is watching. Both are asked for in plain words —
a sentence, a room, a number of turns, which secret it is about, whether they wait to be
alone — and the machinery is built here:

* **The trigger vocabulary never leaves `invent.py`.** The evaluator raises on a key it
  does not recognise, so a made-up one is not a pressure that misfires but a world that
  cannot be played at all. What the model says is `after_turns: 5`; what is written is
  `{"turns_elapsed": "> 5"}`.
* **A generated pressure only ever narrates.** An arrival needs somebody the scene said
  might turn up and a state change needs a scene written around it; either from a
  generator fires into a story nobody wrote.
* **`while_unsaid` is matched to a fact that exists** — by id, by its id read as words, or
  by anything it is recognised by out loud, because the model is naming it from memory two
  calls later. A name that resolves to nothing is dropped rather than written, since a
  trigger waiting on a fact this world does not have reads exactly like a pressure nobody
  wrote.
* **The player is never given an intention**, and nobody is put to sleep by a generator:
  an intention is what happens while nobody is watching, and somebody put under with
  nothing written to wake them perceives nothing for the rest of the scene.
* **The numbers are clamped, not taken.** A pressure that fires on turn one, forever, is
  worse than one that never fires.
* **A failed complications call loses the complications, not the world.** The scene still
  runs on the people in it, and the CLI says so: `dropped: the complications — nothing
  happens on its own here`.

And it writes **where the story goes from there**, which is the difference between a story
and a menu of scenes. The first scene is over the moment the secret is finally said out
loud; what follows is the morning after, and there are two of them:

```yaml
next:
  - scene: what_the_freezer_knew
    when: {character_at: {ines_cardoso: the_kitchen}}
  - scene: service_as_usual
```

The branch is built here and never asked for — a condition is a thing this file can build
and a morning is not. The engine picks the **witness** (somebody who is neither the player
nor the person keeping it, preferably somebody who does not start in the room, so their
being there at the end is something that *happened* rather than something that was set up),
names both situations to the model in plain words, and the model writes the two mornings.
Which is the one place the asymmetry pays a *story* back rather than only a projection:
the same sentence lands differently depending on who was standing there.

`character_at` reads where somebody is when the scene is over, which is a proxy for who
heard it — the same proxy the hand-written worlds use, and the only one the condition
language can see. If only one morning survives the prose repair it becomes the
unconditional successor, because a branch with one side is a condition that decides
nothing; if the call fails, the story stops after one scene and the CLI says so. The
shelf marks both mornings as chapters rather than starting points, derived from the
`next` that names them, so nobody is offered chapter three cold.

While generated worlds were getting branches, `inspect.py` learned to check every authored
condition — a pressure trigger, a scene's ending, a branch — in one place: that its keys
are ones the evaluator knows, and that the people and rooms it names exist. The unknown key
is the sharp one, because `evaluate_trigger` raises on it rather than quietly passing, so
an author who invents `after_turns` had written a world that ends the scene it is in with a
traceback instead of a morning.

Cost is a handful of calls, once, when the world is made: not per turn, not per character.

Measured on local models, because a generator is exactly the kind of thing that works on
paper:

* **Qwen2.5-1.5B cannot do it, and says so.** Shown an example of the shape, it hands the
  example back — Ashgrove, Elena, the music box, in answer to a heist in a hotel kitchen.
  It is asked once more, plainly; the second copy is refused rather than shipped, which is
  the right failure.
* **Qwen2.5-3B can.** The Grand Mercure: a pantry, a main kitchen, a walk-in freezer and a
  bar, a chef, a thief, and a recipe nobody will name. Six of its descriptions mentioned
  the secret and were rewritten; none had to be dropped.
* **The example leaks.** Even when the 3B designed its own world it put one of the
  example's characters in the cast and borrowed its scene title. Both are stripped by name
  now. An example is still the only thing that reliably fixes the shape — a model handed
  `"title": "two or three words"` writes a scene called *two or three words*, measured
  first time out.

### A cover for every story, a face for everybody in it

The client was prose on a page, which is what a story is and also what a terminal is. The
shelf this app sits on is one people browse with their eyes, and being the one that is all
text is not principled, it is bare.

So a world has cover art and everybody in it has a picture, and both are optional:

```yaml
# world.yaml
image: art/cover.svg      # relative to the world directory

# characters/tomas.yaml
image: art/tomas.jpg
```

**What matters is what happens when nobody drew anything**, because that is every world
the generator writes and three of the four shipped here. The authored file is the
*override*; the fallback is a plate drawn from the id — deterministic SVG, no files to
ship, nothing fetched from anywhere, and no world without a picture. One URL per thing
(`/worlds/{id}/cover`, `/worlds/{id}/faces/{character}`), always answering, so the client
never branches on whether art exists.

Two decisions make the drawn plates look deliberate rather than like broken avatars:

* **A cast is spaced around the wheel, not hashed.** Hashing each hue independently clumps
  — measured, on `winterlight`, which came out as five pinks. Each character takes a slot
  in a band anchored to the world's own hue, so five people are five colours *and*
  Ashgrove's cast looks like Ashgrove's cast.
* **No initials, and no faces.** A letter on a coloured square reads as a placeholder for
  a picture that never arrives. And a *face* nobody wrote would be a claim about somebody's
  appearance — this app asks the player for their own line about how they come across
  rather than inventing one for them, so a figure is the honest amount to say.

`fabula/worlds/ashgrove/art/cover.svg` is hand-drawn and is the one in the repo that exercises the
authored path. SVG because it is the one image format that is text, so it belongs in a repo
and diffs like everything else here.

A world directory is content, not code — generated here, copied off another machine,
downloaded from somebody — so the path inside it gets treated the way any other path from
outside would: resolved, and required to still be inside the world afterwards.
`image: ../../../etc/passwd` is why `art.authored()` exists rather than a bare
`world_dir / named`, and only types a browser can render are served. An `image:` that
points at nothing is a complaint from `inspect.py`, because otherwise it looks exactly like
a world that never had a picture and the author is left wondering why theirs is not
showing.

Faces appear beside spoken lines only. Narration has no speaker, and a half-heard line
through a wall is never given one — attaching a face would claim the listener knows who
that was, which is the whole thing the perception grading exists to avoid. The row of who
is here rides on `present`, which is already filtered to what this character can perceive.

### Living a story instead of finishing one

Scenes, end conditions and an "onward" button are game furniture, and not every story
wants them. Meeting a childhood friend after twenty years is not something you complete;
a school year is somewhere you stay. So **"Just let it run"**, next to the name you pick
where you choose a story, or `--open-ended`:

```bash
fabula ardenhall arrival --open-ended
```

Nothing ends, no seam is crossed, and the engine writes what happens next.

That last part is the whole feature, because the alternative is measurably worse than it
looks. Pressures have `max_fires`. On `ashgrove/the_dinner` over twenty-four player lines,
all three authored ones are spent by the seventh — and every turn from the eighth on is
*identically* two people talking with a narration between them. The story does not break
and nothing reports it. It goes slack, and no amount of authoring fixes that, because the
twentieth complication is the one nobody wrote.

```
                  authored pressures    something happens on
the_dinner, 24 lines   spent by turn 7        5 of 24 turns
  ... open-ended       spent by turn 7        9 of 24 turns, 4 model calls
```

**An invented situation is an ordinary `Pressure`.** Not a new event kind, not a special
case in the director, not a second path through perception — the same object an author
writes in `pressures.yaml`, built in `situations.py` instead of read off disk, and from
there `_fire` renders it and the world model filters it exactly as it does the authored
ones. So it is one function that returns a `Pressure`, and everything downstream is
untouched.

What constrains it:

* **Narration only, in a room that exists.** An arrival would need somebody the scene said
  might turn up and a state change would need a scene written around it; neither is a thing
  to decide mid-turn on a model's say-so.
* **It may not name a fact.** Same guard the generated room descriptions get — a situation
  using a secret's own words would raise the subject as scenery, satisfying `fact_spoken`
  before anybody in the story had said it.
* **The writer is never told the secrets.** Narrower than the director is allowed to be, on
  purpose: the deterministic guard can only catch a fact's actual keywords, and a writer
  that had been told could paraphrase around them — *"he looks at the empty space on the
  mantel"* names nothing and gives everything away. One that was never told cannot allude
  to it. It gets the rooms, who is present, and lines that were said out loud.
* **It competes rather than interrupts.** Scored like any other pressure, so somebody with
  something to say still wins the turn.

The trigger is drift: the room has gone quiet by the same threshold the sandbox pressures
use, *and* nothing has happened for four things the player said. Counted in the player's
lines rather than log positions, because a scene with four rooms of people racks up events
fast and still feels like nothing is happening — and deliberately not "no narration for a
while", since the atmosphere beats never run out and would mask the very state this has to
detect.

Cost: one model call per drift, none otherwise. Four across twenty-four player lines,
against thirty-five for every three.

How a story is played is stored with the story, not with the world — the same house can be
one you finish or one you stay in — so resuming it cannot silently change it, and a story
saved before this existed comes back with its scenes and endings intact.

### The house carries on while you are in another room

This is the one thing a cast of separate agents can do that one model puppeting all of
them cannot. Somebody acts while you are not there, and you find out afterwards from what
you walk into.

Every piece of it was built — `intentions` say what a character means to do and where,
`advance_time` resolves what came of them off screen, `materialize` turns a coarse stub
into what is visible now — and none of it ever ran. Measured across fourteen player lines
in `ashgrove/the_dinner` and `winterlight/the_manifest`: **zero** time skips and **zero**
off-screen actions. Eleven authored intentions across five worlds, waiting for somebody to
guess.

Two reasons, and the second was the real one:

* **Nothing moved time.** `advance_time` was reachable from one place — the player
  pressing *let thirty minutes pass*, a button whose consequence they have no reason to
  expect. Now the engine moves it when the room has gone quiet. That is a weaker test than
  the one that decides whether to *invent* a complication, and deliberately: waiting for
  the story to go slack before anybody may leave the room is the wrong bar for somebody
  going to do what the author already said they would. At the stricter bar, `winterlight`
  — four agents, nine intentions, the world this is for — never moved once.
* **Nothing sent anybody out of the room.** The cast converged on the player in the first
  turn and stood there, which made every intention unreachable, because an intention
  happens *somewhere* and they were all here. Now one person per lull goes where the thing
  they meant to do is — never into the room the player is standing in, and never the last
  person in the room with them.

Four rules hold it in place, three of them found by playing it:

* **Time the engine takes is never time the player would have been asked about.** Past
  `LARGE_SKIP_MINUTES` a skip stays something they request. Spec §8: time is not
  something they lose without noticing.
* **An intention resolves only where its character actually is.** Resolution used to
  compare where the *character* was against where the *player* was and never against where
  the *intention* was — so Maria sorted the letters in a room she was not in, and with the
  player sitting in the study, in front of them. One question now, asked in one place.
* **The house moves after the turn, not inside it.** Both other placements were measured
  and both were wrong: in the middle of the turn loop it either takes the beat the room was
  about to get — the narrator lost the held-back beat it exists for — or buys the director
  an extra round to fire a pressure in.
* **It does not spend the author's pressures faster.** `turns_elapsed` is counted in log
  positions, so anything that appends events quietly ramps every pressure in every world.
  Everything the house appends is marked and discounted: time moving is not the scene
  taking a turn.

And then you walk in, and the room tells you. Arriving somewhere now expands whatever
coarse stubs are waiting in it — that used to be behind the *look around* button, in a
room you had no reason to suspect anything about, which is most of why this read as
missing even when it worked.

Cost: **no model calls of its own.** The departure, the skip and the resolution are all
templated. What it changes is cheaper still — with the cast dispersed, fewer people
perceive each line, so fewer memories are filed. On `ashgrove` over fourteen player lines
that is 152 filing calls before and 69 after, for the same number of written lines.

**And it pays back in behaviour**, which is the part that was only ever a claim. Played
against a local Qwen2.5-3B, `ashgrove/the_dinner`, three lines of the player pressing
Tomás while Maria sat there:

```
[14] arrival   Maria  study   | a door somewhere near the study      <- all you perceive
[15] time_skip        kitchen | (30 minutes pass, and you feel every one of them)
[16] action    Maria  study   | Maria works through the last of the letters   <- not yours

    you go to the study

[18] narration        study   | Colder than the rest of the house, unused for years.
[21] utterance Maria  study   | I gathered most of the letters.
[22] narration        study   | Maria's stack of letters, arranged in chronological
                                order, occupies the corner of the study desk.

    you: What have you been doing?

[26] utterance Maria  study   | I've been sorting through them.
```

Three things in that, and the first is the one worth having. **You do not see her go —
you hear a door.** The arrival is an ordinary event at `audibility: adjacent`, so from the
kitchen it degrades to "a door somewhere near the study", through the same projection
every other line goes through and with no special case for it. Then the room tells you
what she did before she does. Then she does, unprompted, and again when asked.

The small model is sloppy around it — a line about the kitchen being a mess that answers
nothing, an "as you suggested" nobody suggested — but that is the 3B, not the mechanism.
What was being tested is whether an off-screen action becomes something a character
carries, and it does: it is in her beliefs before you walk in, and in her mouth after.

### Who is in on it

A secret is kept from whoever is not in on it — not from the room. Characters who protect
the same fact are in on it together and know it; that is an authoring convention every
shipped world keeps, and the generator keeps it by construction. So:

* Pressed on it by one of their own, with nobody else listening, a keeper does not
  deflect. With somebody who is not in on it in earshot, they do, whoever asked.
* A keeper may say it out loud when only keepers can hear. The guard that stops a
  character giving a secret away only fires when somebody outside could hear the words.
* A keeper's prompt says who else is in on it, and who in the room is not.
* "The fact has been spoken" — what ends a scene, and what `fact_unspoken` waits on —
  means it reached somebody it was kept from. Said by a keeper, or in narration, a hearer
  has to be an outsider. Said by an outsider, such as a player putting it to them, it is
  already out.

The player's character can protect a fact too, which is what puts you on the crew. The
header says what you are keeping, and so does the terminal when a story opens:

```
You are Wren Tolley, in the hall.
You are keeping: the knockout.
```

Only ever your own: a secret somebody else protects is never in that list.

`hartwell` is the world written for it. You are in a bidding ring at a country-house sale,
with two dealers who can talk about the knockout in the library and change the subject
when the door opens — and the widow it is being done to is standing next to you in the
hall, with a reserve of her own that nobody in the ring knows about.

### Taking it back

Every app on this shelf has some version of it — swipe for another answer, edit the line,
delete back to a point — because it is how you survive a model having a bad turn. This one
had `/again`, which throws away the last take and nothing else. Three transcripts against a
local 3B produced a character announcing the same intention eight times, another handing
over the secret he is keeping on the first line, and a third repeating somebody else's line
word for word. Deterministic guards catch some of that and will never catch all of it.

So: **take back to here** on any line in the browser, or `/back` (`/back 3`) in the
terminal. The scene resumes from the moment before it, and you play on.

What makes it more than a delete is that a scene is not only its log. Three kinds of state,
and only one of them is a delete:

* **The log is append-only and stays that way.** `events` has two triggers that abort any
  update or delete, and that is the foundation the rest of the engine reads to decide what
  is true. So a rewind marks events *withdrawn* rather than removing them — the record of
  what was played is intact on disk, and `get_events` stops returning them. Filtering at
  that one funnel is what makes "never happened" true for the projection, the bidding, the
  pressures, the endings and the reveal at the same time.
* **What was made of them is deleted outright** — beliefs, rehearsals, the private
  readings. A belief is not the record of a moment, it is somebody's impression of one, and
  the impression of a moment that has been taken back is nothing.
* **What they moved has to be replayed.** Trust drifts toward a floor each time somebody is
  seen refusing to answer; interactions count up; goals close when their subject is finally
  heard. None of that is a row a delete can reach. It is reset to the authored values and
  played forward again over what is left of the log, using the same deterministic rules
  that moved it — and costing nothing, because the expensive half of taking an event in is
  the private reading, and the readings that survive are already written down.

The visible proof is the header. Rewind past the beat where Maria walks into the kitchen
and the room says *with Tomás* again: her arrival is undone, not just her line.

The next take occupies the sequence numbers the withdrawn one had, so nothing downstream
sees a gap.

### Who is answering

A turn is thirty to ninety seconds, and until now all of it was one
undifferentiated dot. Every other application on this shelf fixes that by streaming the
reply token by token as it is written.

**This one cannot, and the reason is the guards.** Everything a character says is checked
*after* it is written and before it becomes an event: a line naming the secret its speaker
is keeping is refused, a narration that invents a fact or plays the player is dropped, a
line repeating one already said is thrown away and asked for again. Streaming would put the
words on screen ahead of all of that — and the sharpest of those guards exists precisely to
stop *the music box* reaching a player who has not earned it. Streaming and then retracting
tells them anyway. A guard you can read around is not a guard.

So what crosses the wire is a key and a job:

```
event: working
data: {"who":"tomas","name":"Tomás"}
event: working
data: {"who":"__narrator__","name":""}
event: working
data: {"who":"maria","name":"Maria"}
```

and the line under the scene reads *Tomás is answering*, then *the room is answering*, then
*Maria is answering*. The safety is structural rather than a promise about callers: there
is nowhere in a `Working` frame to put a sentence, and there is a test that asserts the
type has exactly two fields.

`fabula.llm.Watched` wraps the client the way `Routed` does, so no call site changes and
nothing below it knows anybody is looking. It reports only for keys that are somebody
taking a turn — the readings, summaries and classifications are two thirds of a turn's
calls and none of them is a person speaking in a room. It is installed only while somebody
is streaming, and removed when the last listener goes.

Which is also the truest picture of what this engine is doing: the room taking its turn,
one agent at a time. No application with a single model behind it could honestly draw it.

### Character cards, in and out

The category trades in cards: a PNG with a character's description hidden in a text chunk,
read by SillyTavern, Chub, Risu and most of the rest. Until now a world here was YAML only
this app understood, so nothing made with it could be given to anybody and nothing from
anywhere else could be played in it.

```bash
fabula --card ~/Downloads/ruth_vale.png      # play somebody else's character
fabula --cards ashgrove                      # write this world's cast out as cards
```

or the file picker under the invent box, and `GET /worlds/{world}/cards/{character}` for
the download. The picture on an exported card is the plate this app already draws for that
character — the same figure and the same colour, rasterised by evaluating the two shapes
per pixel rather than by adding an imaging library to an install story that is already the
weak part.

**Import is a file off the internet, and that is where the care goes.** Three rules:

* **Size and shape.** Capped before it is read, every field taken by name with a type
  check, and a `zTXt` chunk decompressed against a limit — a few bytes of deflate can be a
  great many in memory.
* **It cannot reshape the world.** Card prose becomes authored YAML that is then parsed, so
  the punctuation `fabula.player` refuses in a name is stripped here too. `{{user}}` and
  `{{char}}` are removed *before* that, because `{` is itself forbidden and stripping first
  would leave the bare words sitting in the prose.
* **The instructions are dropped on the floor.** A v2 card can carry `system_prompt`,
  `post_history_instructions` and a `character_book`: text whose entire purpose is to reach
  a model as *instructions*, and a lorebook is a mechanism for injecting text into a prompt
  on a keyword, which is a description of the attack. Honouring any of it would mean
  anybody who can get you to open a file can rewrite what the narrator may do and what a
  character may say. **The import takes the character and never their instructions** — the
  fields are absent from `KEPT`, so there is nothing to forget to check.

An imported card becomes one room with the two of you in it, the card's `first_mes` as the
opening, and **no model call at all**. Every other route into a world here generates one;
generating around a card would put words in a stranger's character's mouth before the
player had met them. It also means no facts and therefore no secrets — this engine's whole
mechanism is a thing one character knows and another does not, and a card does not say what
that would be. The world is playable and shallow, and the honest place to deepen it is the
YAML it just became.

**On the way out, one thing travels that is worth a warning.** A persona here may name the
secret its *own* character is keeping — `inspect` allows exactly that and nothing else — so
Tomás's card says he broke the music box, because his persona does. That is right for a
card, which is read by an application that needs to play him, and ruinous for a person
hoping to find out. So it travels, and the card's `creator_notes` says so. Maria's card
carries nothing of his, because a persona that named a fact which is not its own would not
have passed `inspect` in the first place.

### A whole world, as one file

A card carries one person. What this app has that a card cannot hold is everything around
them — the rooms, the facts somebody is keeping, the pressures, the scenes and where they
lead — and the only way to give a friend that used to be telling them which folder to copy.

```
fabula --share ashgrove                     # writes ./ashgrove.fabula
fabula --add-world ~/Downloads/ashgrove.fabula
```

In the browser, **Share this world** under each world on the shelf, and the **Or a world**
picker under the invent box. `GET /worlds/{world}/file` and `POST /worlds` (the raw file
as the body) underneath.

A `.fabula` file is a zip of the YAML and the art the world names. **Never your stories**:
what you played is yours, and a world handed on starts fresh for whoever opens it.

Opening one is taking a file off the internet and putting it on your shelf, so
`fabula/sharing.py` reads it the way anything from outside is read:

* **Only what a world is made of comes out.** `world.yaml`, `pressures.yaml`, the YAML in
  `characters/` and `scenes/`, and images — every one written under a name the code has
  checked, never extracted by its own path. `../`, absolute paths and anything that is not
  one of those are left in the file.
* **It is bounded** by what arrives (16 MB) and by what it unpacks to (32 MB), counted as it
  is read, because a zip header can say anything about the size of what is inside.
* **Nothing reaches the shelf that `inspect` has not read.** A world that does not load, or
  loads and cannot be played, is refused and nothing is left behind.
* **It never lands on top of anything.** A world of the same name already there, exactly as
  sent, is that world — opening the same file twice does not shelve it twice. A *different*
  one goes beside it as `ashgrove_2`, titled "Ashgrove (2)", so your edits to yours survive
  somebody sending you theirs and the shelf can tell them apart.
* **Its pictures are only pictures.** Art is served from the app's own origin and an SVG
  can carry script, so every image response says `sandbox` and `default-src 'none'`. Inside
  the page's `<img>` nothing runs anyway; opened at its own URL, nothing runs as the app.

What none of that can check is the prose. A world is words that reach a model as the story,
somebody else wrote these ones, and that is equally true of every world on the shelf and
every card.

### Telling the director what kind of story this is

Everything a player could type was either a line their character says out loud or a
mechanical command. There was no way to say *less banter, more dread* — or *I would rather
this did not turn into a confession* — without saying it in the room, where the cast hears
it and answers it.

That gap got sharper the moment the engine started writing its own complications: the
situation writer picks what happens next when a world runs out of authored pressures, and
it picked with no input at all from the person it was happening to.

```
/steer less banter, more dread
/steer                            # what the director has been told
/steer off
```

or the **Steer** button under the composer. It is a standing note, not a one-shot, and it
costs nothing — no extra model call, just a line in prompts that are already being written.

**Where it goes, and where it must never go.** The note reaches the situation writer and
the narrator. Both are director-side: one decides what happens to a room, the other
describes it, and neither is a person with private knowledge.

It does **not** reach any character's prompt. A note that steered what Maria *said* would
be the player reaching past the projection to operate somebody else's agent — which is the
one thing this engine exists not to allow, and the reason a character here can be genuinely
wrong about what is going on. There is a test that plays a turn with a note set and asserts
the words appear in no prompt keyed to a character.

The honest consequence, worth stating rather than discovering: this steers *what happens*
and *how it is described*, not what people say. "More dread" changes the weather and the
beats. It does not change Tomás's diction, and it cannot make him confess.

**It needs no guard of its own**, which is a nice property of having put the checks after
the words rather than in front of them. A note asking the narrator to hand over a secret
produces narration that `invents_a_fact` drops deterministically — there is a test for that
too. The note is kept with the story, like the character and like open-ended play, so
picking it back up does not quietly lose it.

### Asterisk actions

Models in this category write `*she looks away*`, because every other application in it
renders that as an action. We were showing the asterisks. Now `*text*` and `_text_` become
emphasis, and narration — which is already italic — flips the other way so emphasis inside
it still reads as emphasis.

**It is deliberately not a markdown parser.** Every line the client shows is model output:
a character's words, the narrator's prose, a name the narrator invented mid-scene. So the
page sets `textContent` and never `innerHTML`, and `emphasised()` returns a fragment built
from text nodes and `<em>` elements — the only string that ever reaches the DOM does so as
`textContent`, so there is no path by which markup could come out.

Probed in a real browser rather than argued about:

| given | rendered |
|---|---|
| `She sets the cup down. *He does not look up.*` | second sentence emphasised |
| `_Quietly_, then: I know.` | first word emphasised |
| `The file is called report_final_v2.txt` | untouched — an underscore inside a word is a word |
| `A lone * asterisk, and 2 * 3 = 6.` | untouched |
| `<script>window.PWNED=1</script>` | literal text; no element created, nothing runs |
| `*<b>bold html inside emphasis</b>*` | an `<em>` containing the literal angle brackets |

A structural test asserts the page contains no `.innerHTML`, no `insertAdjacentHTML` and no
`document.write`, and that `emphasised` creates exactly one kind of element. That is the
sort of rule that survives right up until somebody adds a feature needing "just a little"
markup.

### Play as somebody of your own

Everything in a world is authored, which is right for the parts a story turns on and
wrong for the one person you are: being handed Rook, or Elena, is being handed somebody
else's character to wear. So the last thing between picking a story and playing it is who
you are in it — skippable in one click, because sometimes you just want to start.

```bash
fabula ardenhall arrival --as "Wren Halloway" --look "A tall girl in a coat two sizes too big."
```

Two fields, and each has to reach the fiction or it is decoration:

* **The name** replaces the authored one *everywhere the author wrote it* — the other
  characters' personas, their notes about you, the pressures, the room descriptions. A
  name only the interface uses is worse than none, because then the Director's own
  description still says he read Rook's file on Tuesday. It is a substitution over
  authored text before it is parsed, so it can rename and nothing else: the ids
  underneath (`rook:` in a relationship map) are untouched, and a bare first name later
  in the same prose becomes the new first name. A name that could reshape the YAML it
  goes into — quotes, colons, brackets — is refused with the reason; any script is fine,
  and an apostrophe is quietly typeset as `’` so it cannot close a quoted scalar.

* **How you come across** becomes the first thing the room perceives about you: an
  ordinary event in your own room, filtered like any other, so the people standing there
  can react to it and the people elsewhere never see it. Which is why it is asked for as
  what *anyone can see* — a private truth put here would be handed to everybody in
  earshot, which is the one thing this engine exists not to do. A line that names one of
  the world's own facts is refused rather than quietly dropped: it would hand a secret to
  the room before a word was spoken.

Both are kept with the story, so resuming it is still your character — and both are
remembered for the *next* story too. Whoever you played as last is filled into the boxes
before you have typed anything, and into the invent box on the shelf, so playing four
stories as the same person is not typing the same two lines four times. It is written
when a story actually begins rather than from a settings screen, because the useful
default is the one you used, not one you maintained somewhere else; `--as` and `--look`
fall back to it, and giving either on the command line replaces it.

Nothing is remembered when nothing was given: skipping the question is an answer, and it
should not be overwritten by the last person you happened to be. And a remembered line
still has to clear the world it lands in — a look that names a fact of *this* story is
refused here exactly as if it had just been typed, because a default is not a
permission.

#### And everybody else

The rest of the cast can be called something else too — under **Call the others
something else** on the same form, or `--call ID=NAME` as many times as you like:

```bash
fabula ashgrove the_dinner --as Wren --call maria="Ana Duarte" --call tomas=Teo
```

It is the same substitution over the same authored prose, done for everybody at once,
which is what lets two names be swapped rather than both ending up the second. The full
name, the first name and the surname are each replaced — so "Mrs Hale" in an opening
becomes "Mrs Price" — but a part of a name two people share is left alone: in a family of
Reys, "Rey" on its own could be any of them. Ids never change. Only the people already in
the scene are offered, because somebody who only arrives later is not announced on the
shelf; they keep the author's names.

Two things are refused rather than guessed at: giving two people the same name, and giving
somebody the name of a character still called that — two Marias in one kitchen, and
nobody, the engine included, able to tell which one was meant.

The names are kept with the story and go on into every scene after the first. That last
part was a bug before this existed: crossing into the next scene dropped the name you had
chosen, so your sister who called you Wren all evening called you Elena the next morning.

### Your stories

A story is saved the moment you start it, and it is yours: one SQLite file, in
`~/.fabula/stories`, with no account anywhere near it.

```bash
fabula                              # what you have, most recently played first
fabula --resume a521c8c057dc        # pick one back up
fabula --delete a521c8c057dc
fabula ardenhall arrival --title "Tuesday"
```

```
Your stories  (/home/you/.fabula/stories)

  a521c8c057dc  Tuesday        the_interview     7 turns   08 Sep 17:49
  8062050d24f6  Ashgrove — the dinner   the_dinner    unplayed   08 Sep 16:12
```

Resuming lands on the scene the story was *left* on, not the one it began on — a story
that ran on into `the_interview` is picked up there, with everybody holding what they
held when it was put down. The turn count is the story's, not the take's: `/again`
rewinds it along with everything else.

The file is the whole story. Copy it to another machine and the story goes with it,
characters and grudges and all; `rm` is a supported way to delete one. The library is
just the directory they sit in — each file describes itself, so there is no index to
rebuild and nothing to fall out of sync. `--library ~/elsewhere` points at another one.

`--db scene.sqlite` still plays against a file you name, outside the library, which is
what the tests and the playtest harness use.

### Playtest a scene

Whether a scene *reads well* is a judgment a person has to make, but it shouldn't need
playing by hand after every change. This runs a fixed script and prints the transcript,
then dumps what each character came away believing:

```bash
fabula-playtest fabula/worlds/ashgrove the_dinner --model gpt-4o-mini
```

The belief dump is deliberately omniscient — it is how you check the asymmetry landed,
that Maria really doesn't know. It is an author's tool; no player-facing client may show
it. Pass `--script mine.txt` for your own sequence, `--no-beliefs` for the transcript
alone.

A run worth keeping can be kept. `--record run.jsonl` writes down what the model
answered: for each call, the key it was made under, a digest of the question, and the
reply. It never writes the prompts (they hold the whole world), the endpoint or a key.
`--replay run.jsonl` plays the same script back with no model at all:

```bash
fabula-playtest fabula/worlds/ashgrove the_dinner --model gpt-4o-mini --record dinner.jsonl
fabula-playtest fabula/worlds/ashgrove the_dinner --replay dinner.jsonl
```

An unchanged engine asks exactly the same questions, so every call is answered exactly. A
changed one, with a prompt reworded or a call added, gets the next answer recorded under
the same key: still that model's line in that character's mouth. The replay says on
stderr how many calls went each way. The recordings in `tests/recordings` run in the test
suite, which is how the guards get tested on prose a real model wrote.

### Taking it again

A take you don't like is not something to live with. `/again` in the terminal, **Again**
in the browser: the last moment is thrown away and played once more from the same point.

It is deliberately not a confirmation prompt. The engine never stops mid-scene to ask
whether you want what just happened — a dialogue box is not a story — so it acts, and
this is how a take gets rejected. You are a director calling *again*, not a player being
asked to approve the world.

What makes it cheap is that everything durable lives in one SQLite connection. A savepoint
around a turn undoes all of it at once — the events, the beliefs encoded from them, their
readings, the rehearsals, the interaction counts, and any trust that moved when somebody
declined to answer. No per-subsystem bookkeeping, and no tombstones in an append-only log:
a discarded take was never committed, so it is not history. The retake even reuses the
sequence numbers the discarded one vacated, which is what lets a streaming client replace
it in place rather than showing both.

The cost of a write path that no longer commits one row at a time is that a turn is only
made permanent when the next one opens, or when the session is closed — so every client
closes its session on the way out, and `Session` is a context manager for the purpose.
Getting that wrong is silent and expensive: for a while it was, and the last exchange of
every session on a file database never reached disk. And a re-roll is a spoiler channel:
you can take a moment again until somebody confesses, and learn what the scene was holding.
That is not an invariant-1 break — that is about characters, not you — and in a
single-player story it is your story to spoil.

### The reveal

Information asymmetry is invisible while you play. A character with nothing to say looks
exactly like a character saying nothing, and a scene where the secret held reads — from
the inside — like a scene with no secret in it. So the payoff comes afterwards: `/reveal`
in the terminal, or **What I missed** in the browser, shows what happened out of your
sight, what you half-heard set against what it actually was, who ended the scene knowing
the secret, and whose regard for whom moved while you were not looking. In a scene with an `end_condition` you are offered it at the moment
the scene reaches its end, rather than having to remember it exists.

It is the one part of the engine that deliberately steps outside a point of view, which
is why it lives in its own module rather than on `Session` (where everything is POV with
no exceptions), is only ever produced on request, and is read-only — looking behind the
curtain appends nothing, so you can look and keep playing.

### Memory

A belief used to be an echo — the perceived line, stored verbatim. Nobody remembers a
conversation as a transcript; they remember what they took it to mean, and two people in
the same room take it to mean different things. So a belief now carries both halves:

```
[0.50   sure] Tomás, you have been quiet all evening.
                → Tomás thinks his sister has noticed and is working up to asking.
```

`content` is the verbatim projection — the half the leak tests assert against, and the
half that survives with no model at all. `interpretation` is the reading, written from
that character's own perceived lines and nothing else. Three things keep the softest
component in the engine from being its weakest point:

* It is built from `perceived_content`, exactly like a summary, so it cannot reintroduce
  what the projection excluded or blurred.
* It is **checked before it is stored**. A reading that names a world fact the character
  has no business knowing is thrown away and the belief keeps its echo — keyword
  matching against authored facts, never a model judging a model. A memory is durable and
  crosses scenes, so a hallucination here would not be a bad line; it would be a false
  memory a character carries for good.
* It is **additive, never substituted**. In context the echo comes first and the reading
  is appended to it. Letting a reading stand in place of what was perceived would let a
  weak model quietly delete a memory instead of colouring it — which is exactly what
  happened the first time this was built the other way.

What a character carries in from earlier scenes is now read back into their context,
which is what makes durability visible in play at all. Everything in that block was
encoded from their own projection, so a memory Maria never formed cannot appear, and one
she formed from half-hearing something says what she half-heard.

Readings are also the bulk of a scene's model calls — one per remembered moment per
character. The player's are skipped (nothing reads their memory back, and writing down
what they privately think is the engine deciding their inner life), and `--no-interpret`
turns off the rest. On the sample scene that is 23 calls → 15 → 5.

### What a turn costs in waiting

A turn is mostly waiting. Every character in earshot bids, every character reads back the
moment they just perceived, the winner speaks — each of those a round trip to whichever
model you pointed it at. They used to be made one at a time, so a turn cost the *sum* of
every round trip in it and the wait grew with the size of the cast: the fuller the room,
the slower it got to speak in, which is the wrong way round.

Bids are independent by construction — nobody's bid can see anybody else's, which is what
makes these separate agents rather than one model with a cast list — and so are the
private readings. Those two batches now go out together. At 300 ms a round trip, three
player lines:

| scene | calls | one at a time | together | |
|---|---|---|---|---|
| `ashgrove/the_dinner` (2 agents, split rooms) | 24 | 7.0s | 5.1s | 1.4× |
| `ashgrove/the_reckoning` (2 agents, one room) | 37 | 10.8s | 7.6s | 1.4× |
| `winterlight/the_manifest` (4 agents, one room) | 52 | 15.4s | 9.4s | 1.6× |

The win scales with how many characters are in the room with you, which is the case that
was worst. What is left is the part that cannot be parallel: each character has to hear
the last line before deciding to answer it, so the replies themselves are a queue.

The other wait worth naming is the one before the first turn. A scene's opening is a room
to describe, a bid from everybody standing in it and a line from whoever wanted to speak
— up to eight calls, and every one of them used to sit between clicking **Begin** and
seeing anything at all. Measured in the browser against a model answering in two seconds,
that click took 6.1s to land.

It is now two halves. Opening a story asks the model *nothing*: it loads the world, writes
the story file and hands back the scene's own authored first words, which is a paragraph
saying what you have walked into. The curtain goes up afterwards, on the stream the client
opens anyway, so the same six seconds are spent watching the room take its turn from
inside the story rather than watching a disabled button from outside it. The same click,
measured the same way: **0.14s**.

Three things make that safe rather than merely faster. The opening is one unit of work, so
a model that dies partway leaves the scene at its authored words rather than half-opened,
and anybody who caught the rolled-back lines mid-flight is told to drop them through the
same retake frame `/again` uses. A failure has no response left to travel back on, so it
travels on the stream instead and lands as the red line under the composer. And a session
now does one thing at a time: the composer is live the instant you arrive, and a line
typed over the opening is played *after* it rather than interleaved with it — two turns at
once would settle each other's half-written savepoint.

`--workers N` sets how many calls a turn may have in flight (default 8; `--workers 1` is
the old engine exactly, and is what a single-slot local server or a tight rate limit
wants). Only the model call runs in a worker — every durable write happens afterwards on
the turn's own thread, in cast order, so a parallel turn tells the same story as a
sequential one and can still be thrown away whole by `/again`. There is a test that plays
the same scene both ways and compares every event, belief and relationship, and another
that fails if anything writes to the store from a worker thread.

### When the model does not answer

Everything past the model boundary is somebody else's machine: a key that was never set,
a rate limit, a laptop that went to sleep. None of it is a bug in the story, and none of
it costs you the story.

A take that fails is thrown away whole and the scene is left exactly where it stood —
the same savepoint `/again` uses, because half a turn is the worst outcome available:
a model that failed on the third of five characters would otherwise leave two of them
having heard something the others never will, permanently, in the file. The terminal says
so in a sentence and hands the prompt back; the service answers `502` and the session
stays open on the same scene. Retype the line and play on.

### Point it at your own model

There is a panel at the bottom of the shelf: the model id, an optional endpoint, how many
of a turn's calls may be in flight, and whether characters read back what they remember.
It saves to `~/.fabula/settings.json`, so the choice survives a restart, and it applies to
stories already open — the log, the beliefs and the trust are the engine's; the model is
only who gets asked next. A model the environment cannot reach is refused with the reason
rather than saved, because saving it would mean every story from then on failing at its
first line, several clicks from the screen that caused it.

**The panel will not take your key, on purpose.** Credentials reach the engine through
the environment and nowhere else — a browser form posting an API key into a JSON file
would be a worse place for it than the environment, dressed up as a better one. So the
panel *looks* instead: it names which provider variables are set (names only; the values
are never read by the app) and tells you the exact file to put a missing one in.

Every entry point also takes `--model` (any id litellm understands) and `--api-base` (any
OpenAI-compatible endpoint — a hosted proxy, an aggregator, a local server). A flag is
for that run and wins over the file; the panel says so rather than quietly disagreeing
with the process it is running in.

```bash
export OPENAI_API_KEY=...
fabula-playtest fabula/worlds/ashgrove the_dinner --model gpt-4.1-nano

# against an OpenAI-compatible proxy: prefix the id so litellm speaks that dialect
export OPENAI_API_KEY=...                       # whatever key the proxy expects
fabula-playtest fabula/worlds/ashgrove the_dinner \
    --model openai/<their-model-id> --api-base https://<host>/v1
```

The same two flags work on `fabula`, `fabula-serve` and `fabula-measure`.

### Two models: one that writes, one that files

Most of a turn is text nobody ever reads. Measured on `ashgrove`, three player lines:

```
35 model calls
  24  the model nobody reads   interpret (23), beat (1)
  11  the model you are paying for   a character's line (6), narration (5)
```

The 24 are the per-memory readings — one sentence of "what does she now think is going
on", stored as a belief and surfaced only by `/reveal` — plus the summaries that feed
context, the classifications whose every referent is checked afterwards, and the
director's beat, which is one id out of a list the engine handed it and refuses anything
else from. The 11 are the product.

The ratio is not a constant, and what moves it is **how many people are in earshot**: a
reading is per character who perceived the line, so the same turn in a fuller room files
more. Measured over eight player lines — `ashgrove`, two agents, 1.7 filed per written;
`winterlight`, four agents in one room, 1.2. And it moved again when the engine learned to
let people leave the room: with the cast dispersed across the house, fewer people perceive
each line, which took `ashgrove` over fourteen lines from 3.4 to 1.5. Filing is still the
larger half of every turn, which is what the split rests on — but "most of a turn" is the
claim, not any particular multiple.

So `--fast-model` names a cheaper model for the first group, and `--fast-api-base` says
where it lives when that is somewhere else — a hosted model writing, a local one filing:

```bash
fabula --model anthropic/claude-sonnet-5        --fast-model openai/qwen2.5-3b-instruct        --fast-api-base http://127.0.0.1:8090/v1
```

Or the two extra boxes in the Model panel, saved to `~/.fabula/settings.json` like the
rest. Leaving them empty means what it meant before: one model for everything.

Note the seam is what a call is *for*, not who makes it. Splitting by "the director versus
the characters" would move one call in thirty-five, because a character makes both the
expensive call and most of the cheap ones — and the director's single call is already
confined to a closed vocabulary, so a better model there has little to be better at.
Making a world stays on the good model for the same reason in reverse: it is a handful of
calls once, and the one job measured to *need* the better model.

Two things worth knowing before turning it on:

* **The readings feed the context the writing model gets.** A cheap model filing badly
  does not show up as bad filing; it shows up as a worse scene one turn later. `/reveal`
  is where to look — it is exactly the readable artefact for judging whether the second
  model is filing sensibly.
* **Invariant 1 does not depend on how many models there are.** The projection is
  deterministic and happens before every call, so a second model cannot be told anything
  the first could not. There is a test that asserts it on a real turn.

Both models are checked against the environment before a story opens, for the same reason
one was: a second model is a second way to lose a scene to a provider traceback several
turns in.

Rather than exporting it every session, put it in a `.env` beside the repo — copy
`.env.example`. Every entry point reads it at startup, and `.gitignore` already covers it
(`.env.example` is the only one that belongs in the repo).

```bash
cp .env.example .env && chmod 600 .env     # then fill it in
```

**An exported variable always wins over the file.** A dotfile that silently shadowed a key
you set in your shell would make it impossible to say which credential a run actually
used. Nothing prints, logs, or returns a value from it — names only — and on POSIX you get
one line of warning if the file is readable by other users on the machine.

There is deliberately no `--api-key` flag anywhere: a flag puts the key in shell history
and in every `ps` on the machine. There is a test that walks the syntax tree of every
module to keep it that way.

<details>
<summary>Worked example: nano-gpt.com</summary>

```bash
export OPENAI_API_KEY=<your nano-gpt key>     # yes, that variable — see below
fabula-playtest fabula/worlds/ashgrove the_dinner \
    --model openai/z-ai/glm-5.3-flash \
    --api-base https://nano-gpt.com/api/v1
```

Three things that are easy to get wrong:

* **The `openai/` prefix is required** and is *not* part of the model name. It tells
  litellm which dialect to speak; everything after it is sent to the provider verbatim.
  Their ids contain slashes of their own, and those survive:
  `openai/z-ai/glm-5.3-flash` arrives as `z-ai/glm-5.3-flash`.
* **The key lives in `OPENAI_API_KEY`** even though it is not an OpenAI key. That is the
  variable litellm's OpenAI-compatible path reads. It is sent as a bearer token, which is
  what they expect.
* `https://nano-gpt.com/api/v1` is the base — `/chat/completions` is appended for you.

`curl https://nano-gpt.com/api/v1/models` lists what is available without needing a key.

</details>

### Measure a prompt rule before believing it

The mechanical guarantees hold whatever model is behind them. The rules that live in
prompts are worth exactly what the model reading them makes of them, which differs by
model. `fabula-measure` runs one scene opening N times under three variants and counts
how often the character raises what they guard:

```bash
fabula-measure fabula/worlds/ashgrove the_dinner --model gpt-4.1-nano --samples 16
```

On a 1.5B local model the three variants landed at 3/16, 4/16 and 3/16 — the shipped
guard line does nothing there. Whether it earns its place on a capable model is exactly
what this command is for.

Played against the same 1.5B (`llama-cpp-python` serving Qwen2.5-1.5B-Instruct, pointed at
with `--model openai/… --api-base http://127.0.0.1:8090/v1`), three things came back worth
writing down:

* **The beat choice survives a small model.** Asked which of two beats a moment wanted, it
  answered `lull` — the bare id, taken as given. The answer space is three labels, which
  is small enough that a model this size can hit it. That is the argument for a closed
  vocabulary rather than an instruction.
* **The first run of the chooser never fired at all.** Only one beat was ever on offer, so
  there was nothing to choose between; `the_room` is now always offered as an alternative
  when something else already is.
* **Characters repeat themselves.** Maria said one sentence twice, word for word, inside
  four lines — with her own prior line in the context she was given — and then said
  Tomás's line back at him. The engine catches an exact repeat now (their own last line,
  the line just said in front of them, or anything of their own from earlier in the scene
  once it is longer than a few words), tries once more, and lets them say nothing rather
  than say it twice. Short lines are left alone: "No." twice is a person.
* **The narrator played the player.** "Elena's finger brushes the dusty glass of the photo
  album" — which Elena never did. The prompt has said never to describe the protagonist
  since M0. A narration naming them is now dropped, the same way one naming a fact is:
  playing the one character somebody else is holding is the worst thing the narrator can
  do, so it gets the deterministic version of the rule rather than the asked-nicely one.
* **What is left is what cannot be caught structurally.** The same run put a laptop in a
  1990s kitchen and had Tomás announce his own secret in his second line. "Introduce
  nothing that is not already established" cannot be checked by keyword, because the set
  of things that do not exist cannot be enumerated. Treat it as unproven on any model you
  have not measured.

### What the browser client does

`fabula` opens it; `fabula-serve` runs the same thing without a browser, for a machine
you reach over ssh.

It opens on your stories rather than on a menu of things to begin. Underneath them are
the worlds, each with what kind of story it is, and the scenes a story can *start* from —
a scene another scene leads to is a chapter, and offering it cold is how a menu of scenes
reads. What you play, who you play, and who is in the room with you are on the card.

In the scene it renders *your character's projection*. Dialogue is attributed; things you
half-hear are dimmed behind an `unclear` tag and deliberately left unattributed, because
your character does not know who that was. Your own line appears the moment you send it,
held back until the turn lands — and vanishes again if the turn failed, because then it
did not happen. While the room is answering it says so: a turn is several model calls and
a blank screen for ten seconds reads as a crash.


## HTTP API

**It answers this machine, and no page this machine visits.** Listening on 127.0.0.1
keeps other machines out and does nothing about the browser sitting on this one: a page
on another site could have its own name re-resolve to 127.0.0.1 (DNS rebinding) and then
read every story and point `api_base` at its own server — and the engine sends the key
from your environment to whatever `api_base` says. So the `Host` must be an address or
`localhost` (a name is how rebinding works; an address is how you reach it from your
phone with `--host 0.0.0.0`), and anything that changes state is refused when it carries
an `Origin` from somewhere else. Clients that are not browsers send no `Origin` and are
let in. A name you do want trusted goes to `create_app(trusted_names=...)`.

The protocol is a POV, not a transcript. Every event on the wire carries the requesting
character's perceived content plus structured `speaker`, `location` and `visibility`
fields. An event they could not perceive is not sent-and-flagged for a client to hide —
it never enters the stream.

| | |
|---|---|
| `GET /` | the web client |
| `GET /worlds` | worlds and their scenes |
| `POST /invent` | make a world from a sentence and start a story in it |
| `GET /catalogue` | worlds and their scenes, with the ones a story starts from marked |
| `GET`/`PUT /settings` | which model answers — never a credential, in either direction |
| `GET /stories` | your saved stories, most recently played first |
| `POST /stories` | start one (optionally `character: {name, look}`) → the same state as `POST /sessions` |
| `POST /stories/{id}/resume` | pick one back up, on the scene it was left on |
| `DELETE /stories/{id}` | delete one |
| `POST /sessions` | open a scene → session id, your character, location |
| `GET /sessions/{id}` | location, who is present, story time, pending skip |
| `GET /sessions/{id}/events` | the scene as your character experienced it |
| `POST /sessions/{id}/say\|move\|wait\|look` | act |
| `GET /sessions/{id}/stream` | SSE — catch-up, then live (`?follow=false` to poll) |

Large time skips require consent in the request; `pending_skip_minutes` in scene state
tells a client how long the next one would be, so it can ask first.

### SillyTavern

An OpenAI-compatible shim lets any `/v1/chat/completions` client drive a scene.

* **API Base URL** — `http://127.0.0.1:8000/v1`
* **API Key** — a scene token, e.g. `ashgrove/the_dinner`

`GET /v1/models` lists every scene, so the model picker becomes the scene picker. Clients
that cannot set a key can POST to `/v1/{world}/{scene}/chat/completions` instead. The
same token keeps returning the same session, which is how a stateless client holds a
continuing story.

It is deliberately lossy: a whole turn of several characters at graded perception
collapses into one block of text. And **incoming history is ignored except the last user
message** — the client's transcript, system prompt and character card are all discarded,
because a client that could prepend context could hand a character knowledge the world
model never gave them.

