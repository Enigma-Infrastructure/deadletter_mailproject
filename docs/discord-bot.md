# The Discord bot: the surface, and a general `/roll`

This document holds the Spacemarches Discord bot **as a surface** — what it is, how a command is
added, and the register of open questions about it. The flows that ride on it have their own
documents and are not repeated here: dossier and entitlement (`spacemarches-dossier-bucket-spec.md`),
intake and life paths (`ep2e-lifepath-character-creation.md`), the wrap's debrief
(`scenario-instrument.md`).

## What the bot is (verified 2026-12-06)

- One management command: `spacemarches/management/commands/run_discord_bot.py` (2654 lines), built
  on `discord.py` 2.7.1, started by `start_discord.cmd` / `manage.py run_discord_bot`.
- All slash commands are registered in one place, `build_bot(*, guild_id=None, keep_global=False)`
  (`:2313`), on a single `app_commands.CommandTree`: `/link` (`:2346`), the `/dossier` group
  (`open`/`swap`/`list`, `:2361`+), `/intake` (`:2425`+), `/debrief` (`:2455`), and
  `/lifepath start|resume|choose|reroll|summary` (`:2496`+). A command bodies the tree entry; the
  work lives in `handle_*` functions in the same module or in
  `spacemarches/services/discord_lifepath.py`.
- Tests: `spacemarches/test_discord_bot.py` (867 lines). It builds the **real** bot and reads
  `client.tree.get_commands()` (`:93`), and drives handlers with the `_mock_interaction` /
  `_mock_member_interaction` helpers (`:40`, `:53`). `DiscordGuildSyncTests` (`:823`) covers the
  guild-sync path. Nothing in the suite talks to Discord.

## The `/roll` slice (2026-12-06)

### What exists, and why none of it is this

Three pieces of dice machinery are in the tree and **not one of them evaluates player-typed
notation**:

| Where | What it is | Why it is not this |
|---|---|---|
| `services/success_test.py:89-101` | `roll_digit()` = `secrets.randbelow(10)`; `roll_percentile()` = two digits, 0-99 | The Eclipse Phase die. Its shape is fixed on purpose — the tens and ones digits are kept apart because criticals and flip-flops read them — and it takes no notation. |
| `services/lifepath_service.py:303-307` | `_roll_d10` / `_roll_d100` over an **injected** `random.Random` | Life-path tables. The injected seed is what makes a life path reproducible. |
| `services/meshnet_adapter_service.py:46,116` | `_DICE_TOKEN_RE` and `_normalize_dice` | A **notation filter, not a roller.** It turns a client's sloppy formula into a clean one so `1d6` reaches the sheet. It never rolls. |

So the thing in the tree that looks most like a dice engine is a validator, and the two real rollers
are deliberately narrow: one rolls a fixed percentile die, the other rolls table dice from a seed.

### What is missing precisely

1. A general dice-expression evaluator — `NdM`, modifiers, keep/drop, exploding, reroll — i.e. the
   notation players already use.
2. One **public** slash command that takes that notation as free text and answers in the channel.

### What the data does not support

Nothing here is stored, and that is a decision rather than an omission. A `/roll` in Discord is not a
`TestRecord`: it has no situation, no actor, no target, no sheet revision and no rules behind it, and
`roll_service` is the one write path for tests — a public dice command that wrote rows would be a
second one, for something that is not a test. So the command writes nothing, names nobody, and its
output is a message. If a future slice wants the table's rolls recorded, that is a new decision with
its own entry.

### D1 — Where the engine comes from *(decided: user, 2026-12-06 — option (a))*

| | Option | Verified |
|---|---|---|
| **(a)** | Depend on **`d20`** — MIT (Andrew Zhu, 2020), PyPI 1.1.2, `github.com/avrae/formaldice`; the engine behind Avrae, the most-used dice bot on Discord | Installs and **rolls on this environment** (Python 3.13.13, SQLite, the `DeadletterMail` env) with its own declared pins (`lark-parser` 0.9.0, `cachetools`). Grammar covers `NdM`, `d%`, `+ - * / // %`, comparisons, `k`/`p` with `h`/`l`/`<`/`>`, `e` (explode), `rr`/`ro`/`ra` (reroll), `mi`/`ma`, `[comment]`, and advantage/disadvantage. `Roller(max_rolls=1000)` bounds one expression, and the default output is already the Discord form: `4d6kh3 (4, 4, ~~**1**~~, 4) + 2 = \`14\``. Costs: two transitive dependencies; the resolver pins the **2020-era `lark-parser` 0.9.0** (a package since renamed to `lark`, and `lark` and `lark-parser` both own the `lark` package — pinning both is a conflict, verified by breaking an install); and d20 draws with the module-level `random`, so anything else in the process that calls `random.seed()` makes bot rolls predictable (and, in exchange, `random.seed()` is how a test makes them deterministic). |
| **(b)** | **Vendor** d20's seven files (~52 KB) plus its MIT license into e.g. `spacemarches/vendor/d20/`, with a provenance note — the repo already vendors the MeshNet bundle | Removes the resolver problem (vendored source is not bound by d20's `lark-parser~=0.9` pin, so we would depend on modern `lark>=1.1`, verified working), and puts the licence text in-tree next to the code. Costs: the repo then owns a fork of a parser it must update by hand, for one command. |
| **(c)** | **Write our own** evaluator in the house style, citing the Avrae/d20 notation as the specification we implement — the pattern `success_test.py` already sets by porting `Bubz43/ep2e`'s rules and citing the commit | No new dependency at all; the die is `secrets`, like every other roll in this repo; the bounds, the error messages and the limits on expression length and dice count are ours; and what we support is exactly what the tests name. Costs: 200–300 lines plus tests that we now maintain, and less notation than d20 has on day one. |

**Recommendation was (a)**, and the user took it: *"Depend on `d20` (MIT)"*.

**The licensing decision, stated before the dependency was added** (the house rule): **MIT, used
as-is as a normal dependency, with attribution.** Verified rather than assumed -- `d20` 1.1.2's PyPI
metadata has an empty `License:` field (`UNKNOWN`) with an `OSI Approved :: MIT License` classifier,
which is why the wheel's own `LICENSE` file was read: MIT, "Copyright (c) 2020 Andrew Zhu".
Recorded in `requirements.txt` next to the pin and in the module docstring. Its own declared pins come
with it (`lark-parser` 0.9.0, `cachetools`), which is the wart described above and not a runtime
failure: installed and rolled on this project's Python 3.13.13, quoted below.

**(b) and (c) are not foreclosed.** If the `lark-parser` pin becomes a real problem, (b) is the way
out, and this document already records why. Nothing in the slice depends on the choice beyond
`services/dice_roller.py`, whose whole job is to be the seam between the command and the engine.

### D2 — The command's own surface *(who decides: assistant; recorded here because it is a contract)*

- `/roll dice:<text>` — one required free-text option, because the user asked for "any number of
  arguments (dice sizes, modifiers, etc)": `4d6kh3 + 2`, `1d20+5 [to hit]`, `2d6e6`.
- Several independent expressions in one command: split the input on `;` and answer one line per
  expression. `,` is **not** used — in this grammar a comma is a set separator, so a top-level comma
  would be us inventing notation the parser does not have.
- `/roll dice:… repeat:<1-25>` — the same expression re-rolled N times.
- `/roll dice:… advantage:<none|advantage|disadvantage>` — passed to the engine as its advantage
  argument, so `1d20` at advantage is the engine's own `2d20kh1` rather than our arithmetic.
- `/roll dice:… private:<bool>` — **default False**: the user asked for public rolls, so the public
  answer is the default and the ephemeral one is opt-in.
- Bounds, all of them named: input length, dice per expression (`max_rolls`), repeat count, and total
  dice in one command. A refusal says what the limit is rather than truncating silently.
- A bad expression is answered with the engine's complaint, not a traceback and not a bare "invalid".

### Non-goals (this pass)

- **No wiring.** No `TestRecord`, no `Situation`, no dossier, no sheet, no `/spacemarches` page.
- No persistence of any kind: the command writes no rows and keeps no history.
- No `/roll` variants beyond D2: no saved macros, no per-character modifiers, no initiative or
  "roll for the table" batching.
- Not a second write path for the play layer, and no change to `roll_service`, `success_test` or the
  lifepath rollers.
- No change to the vendored MeshNet bundle, the palette, or any page template.

### What will pin it

- A notation table in tests with the die outcomes made deterministic at the source (a seeded engine
  or an injected one), so the assertions name exact message text.
- Boundary tests: each limit at, one under, and one over; a bad expression; an empty expression.
- `build_bot()` registration test, in the shape `test_discord_bot.py:93` already uses.
- A handler test through `_mock_interaction` asserting the reply is **public** by default and
  ephemeral only on request.
- The doc: this file, plus a handoff checkpoint with the exact commands and counts.

## What landed (2026-12-06)

**Status: built, tested, and green.** `/roll 4d6kh3+2` posts the dice in the channel.

| Where | What |
|---|---|
| `spacemarches/services/dice_roller.py` | The seam. Owns the limits, the refusals, and the sentence; borrows the notation and the arithmetic. |
| `spacemarches/management/commands/run_discord_bot.py` | `handle_roll_command` (in the handlers section) and the `/roll` registration in `build_bot`, beside `/link`. |
| `spacemarches/test_dice_roller.py` | 33 tests: the notation table, the limits at and over each boundary, the rendering including the trim, and that nothing is written (`assertNumQueries(0)`). |
| `spacemarches/test_discord_bot.py` → `RollCommandTests` | 8 tests: the registered options, public by default, private on request, advantage and repeat reaching the engine, and a refusal answering privately. |
| `requirements.txt` | `d20>=1.1.2`, with the licence decision written beside it. |

The limits, as the refusals quote them: 500 characters, 5 expressions, 20 repeats, 500 dice; and an
answer stops at 1800 characters, at a whole roll, saying how many it left out. The engine stops at
200 dice per expression, which is the net under our count rather than a second answer to it --
`2d6e6` and `1d20rr1` ask for dice the syntax does not show, so the count we enforce is a floor and
the refusal says "at least".

**Two decisions taken while building, both recorded because they diverge from the engine's defaults:**

1. **Strict parsing: a bare comment is refused.** `d20` can read `1d20+5 to hit`, but with that
   switch on it reads *anything it cannot parse* as a comment -- so `2d6!` quietly rolls `2d6` and
   says nothing about the `!`. We parse strictly: `1d20+5 [to hit]` works (in this grammar the
   bracket form is an annotation, not a comment, so it survives strict mode), and `2d6!` and a bare
   comment are both refused with a message that shows the bracket form. A silent loss of what the
   reader typed is worse than a refusal that teaches the notation. **This is the one deliberate
   divergence from Avrae**, and it is pinned by two tests.
2. **The dice come from the engine's own module-level `random`.** Not injectable, so anything else
   in the process that calls `random.seed()` can make a bot roll predictable -- the same property
   that lets a test name the exact sentence it expects. Accepted as a tradeoff, not a defect: a
   table's dice are not a security property, and this repo's *rules* die (the percentile digit) is
   untouched by it, since `/roll` consults no rules.

**One thing deliberately not done:** `dice_roller` is **not** re-exported from
`spacemarches/services/__init__.py`. Every other service there is, and adding this one would make a
third-party parser a hard import for the whole Django process -- the website, every management
command, every test -- to serve a command only the bot has. The import stays in the bot.

## Open questions

*(Numbered entries, one per number, each carrying its own status -- the same convention as
`play-layer.md`. Numbers are citable from commits.)*

**Q1 -- Does a general `/roll` show the engine's notion of a critical?** `d20` marks one: its
`CritType` is not `NONE` only when the leftmost node is a **single kept d20**, and then only on a 20
or a 1 (`dice.py`, `RollResult.crit`) -- which is D&D's rule, not this game's. Spacemarches' own
criticals are in `success_test` (both digits agree, with the target consulted) and apply to a test
with a target, which a `/roll` has none of. The renderer currently prints neither, and the engine's
own bold marking of the minimum and maximum face of a die *is* shown, because it is part of how the
engine draws a set. Options: **(a)** leave it -- a general roll shows dice and a total, and crits
belong to the rules engine; **(b)** print the engine's crit for a single kept d20 ("critical!"),
accepting D&D language at a Spacemarches table; **(c)** print it only when the expression is exactly
`1d20`-shaped *and* the channel is the table's. *Decides: user.*

**Q2 -- Should a roll ever be written down?** This slice deliberately writes nothing, so a `/roll`
in a channel has no situation, no actor and no target, and is not a `TestRecord`. If a future slice
wants the table's rolls on a situation, that is a *new write path* decision and it would have to be
the existing one or a stated second one -- not the command quietly posting into `roll_service`.
Options: **(a)** stay a message forever; **(b)** let a roll name a situation and record itself as a
test, which needs a target and therefore the whole rules flow; **(c)** record it as an event, not a
test. *Decides: user.*
