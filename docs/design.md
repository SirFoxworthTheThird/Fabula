# How Fabula works, and why

The design notes: the invariants, the architecture, the shipped worlds and what each one taught, and what is still rough. Written as the engine was built, so it reads in that order. [CLAUDE.md](../CLAUDE.md) is the shorter list of rules that came out of it.

## Fabula

A story engine where every character in a scene is a separate AI agent with its own
private knowledge, and a central orchestrator decides who speaks when. You are a
character in the story, not an observer of it.

In narrative theory, the *fabula* is the raw chronological set of events that make up a
story; the *syuzhet* is the arranged, partial telling of it. That distinction is the
architecture: the append-only event log is the fabula, and each character's projection
is their own syuzhet.

## The point

You play a character going through a story — not a conversation, and not a puzzle about
who knows what. A story here is a sequence of scenes, and **what happened in one chooses
what follows it**:

```yaml
end_condition: {fact_spoken: music_box}
next:
  - {scene: the_morning_after,  when: {character_at: {maria: kitchen}}}
  - {scene: nobody_said_a_word}
```

The same confession leads to two different mornings, and which one you get depends on who
was standing in the room. Everyone crosses that seam carrying what the last scene did to
them: what they came to believe, whose word they stopped taking, the thing they were
trying to do that is no longer worth doing.

## What holds it up

Existing character-chat apps ask a model nicely not to reveal things. Fabula makes the
revelation impossible. That is the foundation rather than the product — it is what makes
the fiction trustworthy, not what anybody plays for.

If Tomás says something in the kitchen while Maria is in the study, Maria does not know
it — not because a prompt discouraged it, but because the engine cannot give it to her.
Her context is assembled by deterministic code that dropped the event before any model
saw it. Characters can hold false beliefs, keep secrets, lie, and be lied to, including
by you.

Perception is graded, not binary:

| | |
|---|---|
| **full** | same room — the actual content |
| **degraded** | next door — *"muffled voices from the kitchen, words unclear"* |
| **none** | the event never enters their projection at all |

Degradation is a template substitution, not a model call. A character's inference about
what they half-heard happens naturally when they speak.


## Invariants

These define the product. If a change makes one harder to guarantee, the change is wrong.

1. **A character can never be given information their character could not perceive.**
   Filtering is deterministic code, never a model deciding what someone should know.
2. **World truth and character belief are separate.** A belief store may hold false
   things. Nothing ever reconciles it against reality.
3. **Everything that happens is an event in an append-only log** — including time skips
   and off-screen action. The `events` table has triggers that abort UPDATE and DELETE.
4. **The orchestrator is the only omniscient component, and its output is narrow.** The
   director emits a speaker id or a pressure id, never prose that reaches a character.
5. **Projections are reproducible.** Same log and character produce the same projection.
   Summaries are computed once and stored, never recomputed on the fly.

Invariant 1 is the one that erodes silently under refactoring, so it is covered by tests
from the first commit — including through summarization, across scene boundaries, and at
the HTTP wire.

## Architecture

| Component | Responsibility | Model calls |
|---|---|---|
| `world.py` | Rooms, adjacency, who perceives what | **None, ever** |
| `memory.py` | Projection, tiering, decay, retrieval | Summarization only |
| `director.py` | Speaker selection, pressures, time, turn budget | Only to pick a beat from the offered ids |
| `beats.py` | What the room could use next, from a closed set | **None, ever** |
| `narrator.py` | Describes perceivable action; renders pressures | Yes |
| `agents.py` | Bids to speak; generates utterances | Yes |

`world.py` has zero model calls by design — it is the thing that makes invariant 1
enforceable rather than aspirational.

Supporting modules: `session.py` (the surface both clients use), `chronology.py` (time
skips, off-screen intentions), `pressures.py`, `persistence.py`, `summaries.py`,
`db.py`, `loader.py`, `inspect.py`.

`inspect.py` is everything that has to be true of a world before anybody plays it: no
authored prose naming a fact, no persona naming a secret that is not its own, exactly one
player per scene, every id resolving, nobody asleep with nothing to wake them, no scene
leading somewhere that does not exist. Those rules used to be four tests parametrised over
the four worlds in the repo, which enforced them exactly as often as somebody remembered
to run pytest. `complaints(world_dir)` returns them as a list, so a world that arrives
from anywhere — copied in, generated, edited by somebody who has never read this file —
gets the same reading the shipped ones get. Every rule has a test that breaks a world in
exactly that way; a validator that never says no is a promise nobody checked.

### What gets narrated, and who decides

The narrator used to be handed the triggering event and asked for "one or two sentences
of scene-setting narration". It knew what had just happened and nothing about what the
scene needed, so it fired rarely and wrote whatever the last line suggested. A scene
played that way is people talking in a white room.

The director says what to narrate now. It is the only omniscient component, which is the
whole design problem: an instruction written freely from what it knows would be a channel
from the world log straight into prose everybody in the room perceives — "narrate that
Tomás is nervous about the music box" is a leak with extra steps. So a **beat** is one id
from a closed set, plus something anybody standing there can already see:

| beat | when | what it carries |
|---|---|---|
| `the_room` | the player walked in | the room's authored description |
| `lull` | three straight lines of talk | — |
| `after_deflection` | somebody visibly did not answer | — |
| `held_back` | somebody present has said nothing for a while | their name |
| `object` | an authored item nobody has looked at | its name |
| `alone` | the player spoke and nobody is there | — |
| `arrival` / `departure` / `time_skip` | the story moved | — |

Which beats are *available* is decided by code in `beats.py` from the event log and the
world — never from beliefs, trust, goals or what anybody protects. Which one the moment
wants is a judgement, so the director asks the model: it answers with one id, the id has
to be one it was offered, and anything else falls back to the engine's order. It cannot
invent a beat, write an instruction, or reach past the closed vocabulary, and what it is
shown is what the room can see, because its whole job is picking between three labels.
That call is made only once the narrator has won the turn and only when more than one
beat is available — 1 to 2 extra calls across four player lines, measured. `--no-direct`,
or the checkbox in the settings panel, takes them in the engine's order instead.

Atmosphere beats wait for `COOLDOWN` events of quiet in *that room*; an arrival never
waits, because losing it is worse than one paragraph too many. And every narration is
checked before it lands: one that names a world fact is dropped, because it would raise
the subject in front of the room and end an arc nobody had spoken in.

And a turn always answers. If nobody bids and no beat is due, the room takes the turn
rather than nobody having it — *perceived*, not merely appended, because a pressure firing
two rooms away is the story moving and still silence where the player is standing. The
beat it falls back on is anchored on the last line they actually heard, in the room they
are actually in: `last_event` can be two rooms away, and putting that in the prompt would
narrate their room out of words they never perceived.

Measured on the shipped scenes, four player lines each: 6 narrations to 12 spoken lines in
`the_dinner`, 7 to 10 in `arrival`, 8 to 10 in `the_manifest` — against 4, 5 and 6 before.
The extra prose costs a model call each, which is the bill for asking for it.

### The turn loop

1. Your input is appended as an event.
2. The world model resolves who perceived it, at what fidelity.
3. A cheap heuristic prefilters candidate speakers — only those who perceived it.
4. Each candidate bids. A bid reads *exactly* what a reply would read, so it cannot leak.
5. The narrator bids on different triggers: a lull, an arrival, a scene needing setting.
6. The director picks a speaker, fires a pressure, or yields to you.
7. Guards: a turn budget, and a hard cap on consecutive non-player turns.

Model calls are spent on bids only for ambiguous candidates; obvious ones resolve by
heuristic.

## Stories

A scene declares where the story goes from it. Entries are tried in order, first match
winning; one without a `when` is the fallback, and an empty list ends the story. The
conditions are the same `evaluate_trigger` as endings and pressures — an author should
not need a third language to say *"if she was in the room"*.

`/next` in the terminal, **Go on** in the browser, `POST /sessions/{id}/next` on the
wire. The session id survives the seam, because a client holds a story rather than a
scene. Underneath it is one database for the whole run, which is what makes the durable
state — beliefs, trust that moved, goals that closed — finally have somewhere to land.
Going on settles the turn that was open: a seam is not a take you can ask to have again.

## Four worlds

Everything here was built against one world, and code fitted to one shape looks general
until a second one arrives. So there are two, deliberately unalike:

| | **ashgrove** | **winterlight** | **vilamar** | **ardenhall** |
|---|---|---|---|---|
| | a house after a funeral | a station on the plateau | a house by the sea | a school, on the first day |
| rooms | 2, mutually audible | 4 in a chain, one one-way | 2 | 2 authored, **the rest found** |
| cast | 2 agents + you | 3 agents + you, **and one who may walk in** | 2 agents + you | 1 agent + you |
| secrets | one, one holder | **two, two holders, from each other** | one, one holder | one he keeps from you |
| language | English | English | **Portuguese** | English |
| story | — | — | — | **four scenes, branching** |
| items | — | — | — | **two, one of them about you** |

`winterlight` is the test. Ilse has known for eleven days that the first flight out has
slipped by two months and has not said so — not from shame but as policy, which is a
different reason to reach for the same `protects` mechanic. Yusuf bled six hundred litres
out of the reserve tank in June and has been quietly making the whiteboard add up ever
since. Neither knows about the other. Nadia is the one who asks, and you are the doctor
they both need on side.

The engine ran it unchanged — the service, the shim and the browser client picked the
world up with no code at all — but building it found four things one world had hidden:

* **A trigger could only name one fact.** `end_condition: {fact_spoken: the_flight}` cannot
  say "over when both are out", which is the entire shape of a two-secret story. Triggers
  now take a list: `fact_spoken` means all of them, `fact_unspoken` means none of them,
  and a bare string still means one, so nothing already authored changes meaning.
* **Edges are directed, and nothing had ever used it.** The mess lists the generator shed,
  the shed lists nothing back — so from the mess you hear Yusuf working, and inside the
  shed the engine is all there is to hear. He can be overheard and cannot overhear. The
  perception model already supported this; ashgrove's two rooms could not ask for it.
* **A keyword has to be a phrase that cannot mean anything else.** Matching is substring
  and deterministic — a model is never asked whether a subject came up — so the cost lands
  on the author. `the reserve` was in the fuel fact's keywords until it matched *"the
  reserve of patience in this room is thin"*.
* **A room description reaches the log as narration.** So a fact keyword in one lets the
  narrator raise the subject just by describing the room, firing pressures and ending
  arcs nobody spoke about. The shed's description named the reserve drums until a test
  caught it.

The last two are now guarded for **every** world in the repo, present and future — along
with the one that would have caught an early ashgrove bug, where Maria's persona named
the music box in the same breath as saying she did not know about it. Authored prose is
the one place a leak can be written by hand, because it never passes through a projection.

### Then playing it found the real one

Running `winterlight` on a local 1.5B model, the arc **ended itself**. Nobody had
confessed anything. A pressure whose intent read *"counted down the days to the first
flight"* produced narration carrying that phrase, and the scene's `fact_spoken` condition
matched it. The guard above covered room descriptions and not pressure intents; it now
covers both, and intention descriptions too.

Chasing that turned up a live bug in **ashgrove**, which had been there since the arc
scene shipped:

```python
# Tomás's authored off-screen intention:
"takes the music box down and checks the seam where he glued it"
```

He performs that alone, off-screen, by design. It names the fact in its own action text —
so checking the glue in an empty kitchen satisfied `fact_spoken: music_box` and ended
`the_reckoning` with nobody in the room and nothing said.

A word in the log is not a subject in the room. `fact_spoken` now means **somebody other
than the actor perceived that event in full**. Half-hearing it through a wall does not
count either: the degraded descriptor carries no words, so a listener in the next room
did not catch what the subject was. One world could not have surfaced this — it needs
somewhere to be alone, and ashgrove's two rooms are always within earshot.


## Tests

```bash
python -m pytest
```

The suite is the regression net *and* the clearest description of the product:

* **Leak tests** — a secret spoken in the kitchen never reaches the character in the
  study: not in her projection, her generated reply, her stored summaries after 60 turns,
  her beliefs across a scene boundary, the CLI's output, or the HTTP stream. No bid
  rationale from one character ever reaches another's context.
* **Determinism** — same log and character produce byte-identical projections; summaries
  are computed once and never drift.
* **Loop safety** — agent-to-agent exchange always terminates; you always get the turn back.
* **Divergence** — two characters with different `salience_bias` form measurably
  different beliefs about the same event, and a degraded perceiver forms a belief
  consistent with what they half-heard rather than with the truth.
* **Two-way asymmetry** — in `winterlight`, neither secret-holder ever learns the other's,
  through projection or a played turn loop.
* **Authoring guards**, parametrised over every world on disk: no persona names a fact
  that is not that character's own, no room description names a fact at all, every scene
  has exactly one player, and every authored room, fact, actor and cast id resolves — a
  typo otherwise fails silently as a pressure that never fires.

## Known rough edges

* The classifier only reconstructs a telling to somebody the author wrote. "I told my
  brother" — where no brother exists in the world — is refused rather than conjuring one.
  Introducing a character nobody wrote is the same director-level shape and is not built.
* The line the classifier is most likely to get wrong is wanting-to-tell versus
  having-told, and it is the one with a consequence. There is a test pinning it, but a
  test with a scripted answer proves the plumbing, not the judgement — that needs
  measuring on a real model.
* Nothing wakes a sleeper on noise. Waking is an authored moment — an intention that
  comes due, or a pressure — so a shout next to somebody who has turned in does not rouse
  them. That would want an audibility threshold on the perception path, and it is a
  feature rather than an oversight until somebody asks for it.
* CJK retrieval is a heuristic, not segmentation. A Japanese or Chinese token gets
  character bigrams, which finds real overlap between two lines about the same thing but
  is nobody's idea of a tokenizer. A language with more than two plural forms (Russian
  has three) can also only pick the least wrong `duration` template — that is a limit of
  the template shape, not something an author can work around.
* `Room.adjacent` values are not read. The field maps a neighbour to how well sound
  crosses that doorway, which would let an author seal one; perception uses only the
  presence of an edge and the *event's* own audibility. Until it is wired up, a one-way
  edge is how you make a room you cannot hear out of.
* **A character the narrator invents is still a ghost, and stays one.** It is told to
  introduce no people who have not appeared, and a small model ignores that — the
  `winterlight` run produced an interrogator and an elderly man who are not on the
  station. Nothing promotes them: an invented person cannot speak, act, be perceived as
  an actor, or hold a belief, because all of that needs an `actor_id` the director
  assigns. It is a quality bug rather than a leak. Bringing somebody genuinely new in is
  `may_arrive` plus an authored pressure — a person the author wrote, at a moment the
  director chose. Deciding to introduce somebody the author never wrote would be a
  director-level classification, which does not exist yet.
* Prompt adherence is the soft spot. Structural rules hold regardless of model (the
  narrator cannot narrate the player, because it does not bid), but the ones that live in
  prompts — invent no props, never speak for a character, don't raise what you guard —
  are only as good as the model reading them. Measured on a 1.5B local model, the
  "what you guard" reminder made no difference at all: 4/16 openings blurted the secret
  with it, 3/16 without. Playing `winterlight` on the same model made it vivid: Yusuf
  recited his own persona aloud three times ("I fix the transfer valve. It's been a
  quarter turn open"), and the narrator invented two people who are not on the station.
  Nothing structural gave way. Treat every prompt-level rule here as unproven until
  measured on the model you actually ship.
* Relationship **affinity** still does not move during play; only trust does, and only on
  a witnessed refusal to answer. Moving either from the *content* of what is said needs a
  model deciding whether someone was being sincere, and a wrong call there quietly
  rewrites a character's inner life — which is the correction invariant 2 forbids.
* Sessions live in memory, so restarting the service drops them — but a story does not:
  it is on disk from the moment it starts, and `POST /stories/{id}/resume` opens a new
  session on it. What is lost across a restart is the open turn (the one `/again` could
  have taken back), not the story.
* A story open in the service is one turn ahead of its own file, because the turn in
  progress is deliberately uncommitted — that is what makes it discardable. `GET /stories`
  overlays what the live session knows, so a card never contradicts the screen; a second
  process reading the same directory would see the older state.

