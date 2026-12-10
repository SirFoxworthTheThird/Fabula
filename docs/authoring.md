# Writing a world

A world is a directory of YAML. This is what goes in it, what the engine checks, and what it costs to get wrong. `fabula/inspect.py` holds the rules as code; this is the prose around them.

## Authoring

Everything authored is plain YAML on disk — diffable, shareable, legible to a coding
agent asked to change it.

```
~/.fabula/worlds/<name>/          # yours; fabula/worlds/<name>/ in a checkout
  world.yaml          title, blurb, rooms, adjacency, facts the story can turn on
  characters/*.yaml   persona, traits, goals, intentions, relationships
  pressures.yaml      authored complications
  scenes/*.yaml       title, premise, cast, starting positions, mode, turn budget
```

`title` and `blurb` on a world, and `title` and `premise` on a scene, are what the shelf
is made of — a directory name and a scene id are not a reason to click anything:

```yaml
# world.yaml
title: Ashgrove
blurb: >-
  A house, a family, and something one of them has not said out loud.

# scenes/the_dinner.yaml
title: The dinner
premise: >-
  Your brother has been strange all evening, and your sister is in the next room.
```

A scene's `opening` is the first thing the player reads — every other app on this shelf
has one, and without it the first thing asked of somebody is "what do you say" to a room
they know nothing about. It is appended as an event addressed to the player, at
`audibility: private`, so the choke point every leak test covers returns `none` for
everyone else in the room. That is what makes the second person safe here:

```yaml
opening: >-
  Sunday at the house you grew up in. Tomás has been at the kitchen table since six
  and has said about twenty words, none of them about anything. Maria is in the study
  with the door not quite shut. Nobody has eaten yet.
```

Write it from inside your player character's head and no further: Elena does not know
what her brother is sitting on, so her opening does not either. And it must not name a
world fact — the player perceives it in full, so a keyword there satisfies `fact_spoken`
and an arc can end on its own opening paragraph. Both are tested for every shipped world.

Drop a directory in your worlds directory and every client finds it: the terminal, the
playtest harness, `/worlds`, the browser picker and the shim's model list all enumerate
the directory rather than a registry. `winterlight` needed no code. A world that ships
with the app is copied there the first time you run it and is an ordinary file you own
from then on — `fabula/worlds/` inside the package is where it comes *from*, not where it
is read.

Personality is mechanical, not only prose. `traits` feed the bid function and encoding
salience; `persona` feeds the voice. Both are required — if traits live only in the
prompt, every character bids alike and the scene converges into polite round-robin.

```yaml
traits:
  talkativeness: 0.45
  reactivity: {secret_mentioned: 0.9, insulted: 0.6}
  salience_bias: {utterance: 1.0, action: 0.9}   # what this character finds memorable
  reticence: 0.75
protects: [music_box]        # asked about this, he deflects instead of answering
intentions:
  - id: check_the_glue
    description: checks the seam where he glued it
    location_id: kitchen
    ready_after_minutes: 20
    private: true            # only when the room is empty
```

A `goal` is a standing want, and it is mechanical too. `reactivity` is a reflex — how
hard you jump when something comes up. A goal outlives the moment, and it can stop being
open:

```yaml
goals:
  - id: protect_secret
    description: Keep the broken music box a secret from Maria
    priority: 0.9
    about: music_box     # optional: the fact this goal turns on
```

Naming a fact is what makes it more than prose. It reaches the character's own prompt
(never anyone else's, and never the narrator's — what somebody wants is not something the
room can see), it raises their bid when the subject is raised, and it **closes when they
hear the subject come up**, because a secret you are keeping stops being one you are
keeping the moment it is out.

Closing is judged from that character's own projection, not from the log. A secret that
came out in a room Tomás was not in has not stopped being a secret *to him*, and he goes
on guarding it — the same rule that decides whether a fact was really spoken. A goal
written as prose alone never closes and never moves a bid, which is honest: nothing here
can read "sort out grandmother's belongings fairly" and judge it done.

An `intention` can also change what state a character is in, which today means sleep:

```yaml
intentions:
  - id: turns_in
    description: pulls the curtain across the berth and turns in
    location_id: bunkroom
    ready_after_minutes: 90
    state: asleep
  - id: wakes_for_the_obs
    ready_after_minutes: 210
    state: awake
```

**Asleep in a room is not the same as being in it.** A sleeper perceives nothing — not
into their context, not into their beliefs — and does not bid, because asleep is absent
rather than quiet. Their own state is still theirs to know, so going under and coming back
up are both felt. Sleeping through something said in front of you is the sharpest
asymmetry here, and it costs nothing to allow: the filter only ever *removes* perception.

A jump in time still reaches them, which is the point — this is what spec §8 means by
elapsed time being perceived non-uniformly. One skip, two experiences of it:

```
Maria (asleep) : (a gap — you surface to find 2 hours gone, unfelt)
Elena (awake)  : (2 hours pass, and you feel every one of them)
```

Turning in is an authored moment, never something the engine decides for somebody — an
intention or a `state_change` pressure. The world guards catch a character put under with
nothing to wake them, which would otherwise leave them perceiving nothing for the rest of
the scene, in silence.

A character with high `reticence` who is pressed on something in `protects` bids to
**withhold** — the narrator renders them visibly not answering, which the room can see.
That matters because a reticent character who merely loses the bid reads exactly like
someone who isn't there. The narrator is never told *what* is being withheld, and is
never given the persona (that is where the secret is written down).

And it costs them. Watching somebody refuse to answer is the one thing in the engine that
deterministically moves how they are regarded: every witness who saw it **at full
fidelity** loses a fraction of their trust in the withholder, and low trust raises their
bid the next time that person speaks — distrust is attention. Two things make that safe.
It is computed from each witness's own projection, so a character in the next room loses
nothing and neither does one who only half-heard it (the degraded descriptor carries no
name, so they cannot know who that was — a number that moved on an unperceived event
would be invariant 1 leaking through arithmetic instead of prose). And it never moves the
*player's* trust: deciding that Elena believes her brother less tonight is telling the
person holding her how they feel, which is the same overreach as narrating her actions
for her.

Trust that nothing reads is trust that does not exist, so the reveal shows what moved —
and it is a good example of what the reveal is for. Elena, standing in the study, has no
way to know her sister stopped believing her brother tonight.

```
What tonight changed:
  Maria trusts Tomás less than at the start (0.50 → 0.42)
```

### A line that reports something rather than only adding to it

"She knows. I already told her about the music box." That is not just
dialogue — it is a claim that a perception happened off-screen, and if the engine
ignores it, Maria walks in later ignorant of something the scene established.

Keyword lists cannot catch this. A *thing* has a name, so `mentions_fact` works in any
language; a *meaning* does not, and asking an author to enumerate the ways of saying "I
told him" is asking them to enumerate a language. So it is a model's judgement — and the
**director's**, not the narrator's, because the director's output is narrow and checkable
where prose is not.

**The model proposes, the engine disposes.** The classifier returns a structure, never
text:

```json
{"reports_telling": true, "to": "maria", "fact": "music_box"}
```

and nothing is trusted until every field survives:

* `from` is whoever actually spoke the line — it is never read from the answer at all
* `fact` must be an id the author wrote; a fact cannot be invented here
* `to` must be a character in the scene or waiting to enter it
* **the speaker must already have known it**, from their projection *before* this line —
  otherwise anybody bootstraps knowledge by asserting it, and a player says "everyone
  already knows my secret" and the scene dissolves

A hallucinated classification fails one of those and becomes a no-op. What it produces is
a private beat placed where the recipient is and addressed to them, so the existing
perception rules do the work: they get it in full, nobody else gets it at all, and from
there it is an ordinary perceived event — it becomes a belief, it shows in the reveal, and
the turn it landed in can be taken again.

The cheap gate is the mechanism that already works: only a line naming one of the world's
facts is classified at all, so almost every line skips the model call. And a reported
telling does not count as the fact being *said out loud* — one pair of ears in the past
tense is not the room, and an arc waiting for somebody to say it is still waiting.

Stated plainly: a misclassification grants somebody knowledge nobody on screen conveyed.
The backdated beat makes that formally a perception, so invariant 1 holds on paper, but it
was created on a model's say-so. Three things bound it — you can only pass on what you
know, nothing is hidden, and the turn can be taken again.

### Things that carry a fact

The only kind of object worth modelling here. A mug is scenery and belongs in a room
description; a key that opens a door is an adventure game and a different product. A
letter, a logbook, a sealed file is a **second channel for the asymmetry the engine
already turns on**:

```yaml
items:
  the_sealed_file:
    name: the grey folder on the desk
    location_id: office
    reveals: the_seventh_file
    text: >
      Marlow Academy — incident report, 4 June. Two paragraphs are struck
      through in a different hand... Your name is in the margin, twice, circled.
```

`/read grey folder`, and it becomes **two** events, because reading is two things: the
room sees you open it, and what it says is private and addressed to you.

```
rook   saw the act: True   read the contents: True
vance  saw the act: True   read the contents: False
```

Both were standing in the same room. Nothing new was needed for that — a private event
addressed to one person is what the perception rules already do.

One consequence falls out rather than being built: **reading is not saying.** A fact
counts as spoken when somebody *other than the actor* hears it in full, and the private
half of a read has no perceiver but its own reader. So an arc waiting for somebody to say
it out loud is still waiting, and you can know something you have not admitted.

Items are authored, necessarily — what they carry is a fact, and a fact is exactly the
thing an author names. Two guards hold across every world: an item pointing at a room or
a fact that does not exist, and an item whose **name** contains a fact keyword. That
second one matters because the name goes into the public beat, so a badly named object
would count as saying the thing out loud just by being picked up.

### Rooms the author did not write

A school has corridors. Nobody wants to write them all, and a story that answers *"there
is no library to go to"* is answering with its own scaffolding. So a world can let the map
grow:

```yaml
discover_rooms: true
```

Then `/go the library` makes one. What keeps that safe is that almost nothing about a room
carries weight — **except its adjacency, and the engine decides that**. A found place hangs
off exactly the room it was reached from, by one symmetric edge, so it behaves like any
other doorway: you hear the hall you stepped out of, and it hears you. A model choosing
edges could join the library to the headmaster's office, which would be a leak rather than
a bad sentence.

So the model writes a name and two lines of description — prose, checked the way every
other generated line is. A description naming one of the world's facts is thrown away and
the room stands bare, because a description reaches the log as narration and would let the
narrator raise the subject just by describing the place.

Found rooms are stored per world, so a corridor found in the first scene is still there in
the fourth, joined to the same place. Two things follow honestly: the map is a **tree**,
not a map — you can always go back the way you came, and two found wings never join up —
and matching is by name, so "library", "the library" and "The Library" are one place.

### Somebody who was not in the room when it opened

A scene's `cast` is who is there at the start. `may_arrive` is who might turn up:

```yaml
cast: [ilse, yusuf, nadia, ana]
may_arrive: [petra]          # written for this world, not in the room yet
```

An authored `arrival` pressure brings them on. Nothing else can — and the narrator least
of all, because it writes prose, while a person who arrives has to arrive as an *event*
with an actor id, and only the director assigns those. A character the narrator invents
stays a ghost in a sentence: it cannot speak, act, be perceived as an actor, or hold a
belief.

The part worth knowing is what makes their memory right. **Nothing backfills it.** They
wait *off-stage*, which is deliberately not a room — `distance` breadth-first-searches
from the listener's room, so an id in no `rooms` map is unreachable in both directions:

```
offstage -> kitchen: -1        kitchen -> offstage: -1
```

Every moment before their arrival therefore resolves to "none" through the ordinary
perception path, with no special case in the code the leak tests depend on. They walk in
knowing only what they walk in on, and there is no decision to get wrong about what they
might have overheard. From the arrival event onward they bid, perceive, remember and are
seen exactly like anybody else.

```
the secret is said in the mess, while she is still out on the line
    what she perceives from off-stage: []
she arrives
    [full] The porch door bangs.
    [full] You picked a night for it.
    her context names the flight: False
```

Both halves are guarded across every world on disk: an `arrival` pressure whose actor is
neither cast nor awaited fails review, as does a scene that awaits somebody it has
already cast.

Pressures are a trigger plus an intent, never a script. The director chooses among
*authored* pressures and the narrator renders the chosen one; it can never invent a
complication, because a director allowed to improvise produces generic beats — a knock,
thunder, a stranger — with no stake in the world.

```yaml
- id: maria_comes_through
  intent: >
    Maria runs out of patience with the letters and comes through to the kitchen,
    half-expecting to interrupt something.
  trigger: {turns_elapsed: "> 4", character_at: {maria: study}}
  effect: {kind: arrival, actor: maria, location: kitchen, audibility: adjacent}
  cooldown_turns: 20
  max_fires: 1
```

Scene `mode` changes how pressures are *selected*, not what they are: `arc` escalates as
the scene runs on, `sandbox` stays out of the way until the characters go quiet and then
reseeds tension.

An arc can also say what it is escalating *toward*. `end_condition` is written in the
same vocabulary as a pressure trigger — deliberately, because an author saying "this is
over once the music box is finally said out loud" should not need a second condition
language to say it:

```yaml
mode: arc
end_condition: {fact_spoken: music_box}
```

The ending is **advisory**. The engine reports that the thing the author was building
toward has happened; it does not lock the scene, refuse input, or stop the cast. The
terminal prints a line and the browser marks **What I missed**, and if you want to sit
in the kitchen afterwards and ask how long he has known, you can. `the_dinner` has no
`end_condition` at all — a sandbox is an evening, not a story with a shape — while
`the_reckoning` is the same house and the same three people with all of them at the
table and nowhere to slip off to.


## The engine speaks no language of its own

`vilamar` is in Portuguese, and it exists to prove that. Everything the engine can put
inside a character's perception used to be an English constant in Python — a Portuguese
scene got English injected into it, and two of its systems silently stopped working
altogether:

```
Portuguese  "Ele quebrou a caixa de música da avó"  ->  ['caixa', 'passado', 'quebrou', 'sica']
Russian     "Он разбил музыкальную шкатулку"        ->  []
Japanese    "彼は祖母のオルゴールを壊した"              ->  []
```

That is `_significant_words`, which drives rehearsal and retrieval. `[a-z0-9']+` on a
lowercased string is an ASCII range: `música` came back as `sica`, and Cyrillic and
Japanese came back as nothing at all, so a memory in those languages could never be
rehearsed or retrieved. It is `\w` and `casefold` now. CJK has no spaces to tokenize on,
so a token there gets character bigrams instead — not segmentation, and a real tokenizer
would be better, but it is signal rather than none.

Everything else moved out of Python and into `world.yaml`:

```yaml
language: pt-PT
phrasing:
  degraded:
    utterance: "vozes abafadas vindas d{location}, palavras indistintas"
  duration: {minute: "um minuto", minutes: "{n} minutos", ...}
  time_skip:
    awake: "({duration} a passar, e sente-se cada um deles)"
  client:
    now_in: "Estás n{room}."
  stopwords: [ainda, aqui, como, depois, ...]
```

The line that separates what an author writes from what the engine does is **enumerable
things versus unbounded meanings**. A fact has a name, so `keywords` work in any script —
`mentions_fact` was already language-neutral and needed no change. A *meaning* — "someone
arrived", "I told him last week" — has no list, in any language, so asking an author for
one is the wrong shape. Anything of that kind belongs to a model, not a keyword file.

Two more lines held on purpose. **Commands stay the same everywhere** (`/go`, `/wait`) —
a verb that changes name per world is a verb nobody can document. And the English worlds
are byte-identical: `write_in()` returns nothing for English, so the prompts every
measurement in this project was taken against are untouched.

Defaults merge per key, so an English world needs none of this and a world that restates
one line keeps the rest. A half-translated world is an authoring error, caught by the
world guards rather than at load — it should fail review, not refuse to start.

