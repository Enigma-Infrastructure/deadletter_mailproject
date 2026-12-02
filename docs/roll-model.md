# Rolling, and the stats sheet: what we take from the Foundry EP2e system

Source study of `github.com/Bubz43/ep2e` at `88474c5` (Foundry v13, TypeScript/Lit, sources
under `src/`, built to `build/dist/index.js` -- there is no Handlebars roll template to copy).
What follows is the part that matters for us: the rules, and the decisions that follow from
putting them on the server.

Ported so far: **`spacemarches/services/success_test.py`**, tested by
`spacemarches/test_success_test.py`.

## The die: two digits, not a percentage

Upstream does not use Foundry's `Roll` for tests. It subclasses `DiceTerm` as `Percentile`
(`src/success-test/success-test.ts:193-206`), rolls two d10s, subtracts one from each so they
read 0-9, and **concatenates the digits as a string** -- so `"00"` is zero and the range is
0-99 rather than 1-100. That digit structure is load-bearing:

- a **critical** is "both digits agree" (`isCriticalRoll`, `:235`) -- 00, 11, 22 ... 99;
- a **flip-flop** pool action swaps them (`flipFlopRoll`, `:227`) -- 73 becomes 37, 5 becomes 50;
- the chat card shows the **two digits separately** (`spannedRoll`, `message-success-test.ts:588`).

So our roller produces `tens * 10 + ones` from two independent 0-9 draws, and keeps `digits()`,
`is_critical_roll()` and `flip_flop()` as operations on that structure.

## The ladder

`getSuccessTestResult` (`src/success-test/success-test.ts:248-276`). Note it compares the **raw
roll to the target**; there is no margin arithmetic anywhere in the system, and no margin is
ever printed.

| condition | result |
| --- | --- |
| `roll == 0` and not defaulting | critical success |
| `roll == 99` (before the target is consulted) | critical failure |
| `roll <= target` and matching digits and not defaulting | critical success |
| `roll <= target` and `roll >= 66` | superior success (x2) |
| `roll <= target` and `roll >= 33` | superior success |
| `roll <= target` | success |
| `> target` and matching digits | critical failure |
| `> target` and `roll <= 33` | superior failure (x2) |
| `> target` and `roll <= 66` | superior failure |
| otherwise | failure |

Two consequences worth knowing before someone argues about them: **defaulting suppresses
criticals entirely** (zero included), and **a target of 99 does not survive rolling 99**.

Targets are clamped to 0..99 (`successTestTargetClamp`, `:240`), and a target is
`basePoints + modifiers` (`success-test-base.ts:129,133`). Base points by test type:

- **Skill** (`skill-test.ts:81`): `skill.points + skill.aptitudePoints * aptitudeMultiplier`,
  halved on request, `+10` for specialization, plus a complementary-skill bonus of `30/20/10`
  at totals of 80/60/40 (`features/skills.ts:55`). `defaulting` is exactly `skill.points == 0`.
- **Aptitude** (`aptitude-check.ts:64`): `aptitude * 3`, or `* 1.5` when halved.
- **Reputation** (`reputation-favor.ts:63`): `score + favor`, where favour values are
  trivial `+30`, minor `+10`, moderate `0`, major `-30` (`features/reputations.ts`).

Modifiers arrive as named parts from effects, difficulty, action timeframe, full move (-20),
range and aim. **The client submits sources, never a final target** -- the arithmetic is ours.

## Pools

`PoolType` is `insight | moxie | vigor | flex | threat` (`data-enums.ts:77`); aptitudes link
`cog/int -> insight`, `ref/som -> vigor`, `sav/wil -> moxie` (`features/pool.ts:111`).

- **Before a test**: `Bonus` adds `+20` to the target (`pool.ts:79`); `IgnoreMods` discards
  every modifier (`success-test-base.ts:136`).
- **After a test**: `Improve` and `FlipFlop` (`pool.ts:18`), each costing a point; psi can cost
  more (`psi-test.ts`).
- **Maths** (`pool.ts:62-72`): `max = value + capped(0..5) bonus`, then
  `available = clamp(max - spent, 0, max)`. Spends accumulate into `system.spentPools.<type>`
  (`actor/proxies/character.ts:433`) and the only reader-visible trace is an append-only state
  entry `action: [poolType, action]` on the message (`message-success-test.ts:548`).

That the spend is recorded nowhere else is a problem for a server-authoritative game, so our
`spend_pool` refuses negative spends and the server does the availability gating.

## What upstream does not have (so it is ours to decide)

- **Opposed rolls are not resolved.** `SkillTest.opposing {testName, messageId}` only relabels
  a card and links it to another message (`skill-test.ts:296-315`); no two rolls are ever
  compared numerically. If scenarios need opposed tests, that is our rule to write.
- **No seeding and no custom PRNG** -- `Percentile` uses Foundry's `DiceTerm`, everything else
  the global `Roll`; `game.dice3d` is cosmetic and throws an animation built from a number
  that is already decided (`create-message.ts:95-135`). Nothing deterministic to inherit.
- **`Improve` (post-test) ordering** was not confirmed from source, so it is not ported. Add it
  when we can read the exact ladder rather than guess it.
- **Damage, initiative, health, downtime**: `rollLabeledFormulas`/`rollFormula`
  (`foundry/rolls.ts`, `new Roll(f).evaluate()`), initiative `` `1d6 + initiative - 3 if
  surprised` `` (`combat/combat-tracker.ts:116`), and health in `health/health.ts:168`:
  `durability = round(base/split) + floor(mods/split)`,
  `deathRating = clamp(ceil(split * mult) + mods, min durability)`,
  `woundThreshold = clamp(ceil(base/5) + mods, min 1)`, `woundModifier = -10 + mods`, with
  multipliers 1.5 biological, 2 synthetic, and the mental track at `willpower * 2, x2`. Those
  formulas are what a read-only stats sheet needs to display.

## Our decisions

1. **The server rolls and records it.** The client submits a test (type, sources, pool spends)
   and receives the outcome; it never supplies the number. `roller=` injection exists so a
   test -- or a storyteller reproducing a contested roll -- can supply one deliberately.
2. **A roll is a stored record, and where it lives is now decided.** The rule set is one pure
   function, so a roll is reproducible from `(roll, target, defaulting)`; the containment is the
   user's answer: *rolls live inside tests, and tests live inside an encounter, an interactive
   scene, a simulspace, or a character's own sheet (a demo roll)*.

   - `TestRecord` is the roll: base points, target, the named modifier parts, pool spends, the
     die, the result, who rolled (a character record or a label for an NPC), the in-fiction time
     it happened, and the revision of the sheet it was read against -- a sheet revised since is
     a different set of numbers, and a roll against the wrong ones is an unsettleable argument.
   - `Situation` is the place: `simulspace | scene | encounter`, nestable through `parent`, with
     its own authored `clock_label` (the one place a shared clock is right) and an
     `active | wrapped` status, because wrapping commits outcomes without deleting them.
   - A test **with no situation** is precisely a demo roll from a sheet.

   One write path: `spacemarches/services/roll_service.py::roll_and_record`, which refuses what
   it cannot honestly record -- no actor, an unknown pool, a negative spend, and the `improve`
   action we have not ported. The containment stays data (`Situation.KIND_CHOICES`), which is
   what lets scenarios arrive later as instruments without reopening this.


3. **Pools are gated server-side** (`available`, one use per test unless a rule allows twice),
   because the client cannot be trusted to spend and the ledger is the point.
4. **Modifiers are parts**, stored with the roll, because the reader shows them and disputes are
   settled by them.
5. No deterministic/seeded PRNG: nothing upstream to match, and reproducibility comes from the
   stored `(roll, target, defaulting)`, not from replaying a stream.

## Still open, and deliberately not guessed

- Whether an encounter is a child of a scene, a child of the simulspace, or a sibling of both.
  The model permits all three (`Situation.parent`) and nothing is recorded as one yet.
- Whether an *interactive scene* is where the Ren'Py-shaped scenario script will live, or
  whether a script is a further kind of instrument that sits on top of one.
- ~~How a participant is modelled.~~ **Settled and built, 2026-12-02.** `SituationParticipant`
  is the cast list: a character (a sheet) or an extra (a name), because play needs both and
  making the table invent a record before an NPC can be in a room would make the common case the
  expensive one. One row per character per situation (extras are exempt: two people called
  "Guard" are two people), and the `label` is stored in the situation's own words, so renaming a
  character -- or letting its sheet go -- does not rewrite a scene. It is a reference, not
  ownership: the character stays its own record on its own sheet. The one write path is
  `spacemarches/services/situation_service.py`; see `spacemarches/test_participants.py`.
