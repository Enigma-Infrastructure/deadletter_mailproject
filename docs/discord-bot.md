# The Discord bot: the surface, and a general `/dice`

This document holds the Spacemarches Discord bot **as a surface** — what it is, how a command is
added, and the register of open questions about it. The flows that ride on it have their own
documents and are not repeated here: dossier and entitlement (`spacemarches-dossier-bucket-spec.md`),
intake and life paths (`ep2e-lifepath-character-creation.md`), the wrap's debrief
(`scenario-instrument.md`).

## What the bot is (verified 2026-12-06)

- One management command: `spacemarches/management/commands/run_discord_bot.py` (2817 lines), built
  on `discord.py` 2.7.1, started by `start_discord.cmd` / `manage.py run_discord_bot`.
- All slash commands are registered in one place, `build_bot(*, guild_id=None, keep_global=False)`
  (`:2425`), on a single `app_commands.CommandTree`: `/link` (`:2459`), `/dice` (`:2465`), the
  `/dossier` group (`open`/`swap`/`list`, `:2514`+), `/intake` (`:2585`), `/debrief` (`:2617`), and
  `/lifepath start|resume|choose|reroll|summary` (`:2654`+). A command bodies the tree entry; the
  work lives in `handle_*` functions in the same module or in
  `spacemarches/services/discord_lifepath.py`.
- Tests: `spacemarches/test_discord_bot.py` (1131 lines). It builds the **real** bot and reads
  `client.tree.get_commands()` (`:106`), and drives handlers with the `_mock_interaction` /
  `_mock_member_interaction` helpers (`:51`, `:64`). `DiscordGuildSyncTests` covers the
  guild-sync path; `RegistrationLimitsTests` covers Discord's own caps on what may be registered.
  Nothing in the suite talks to Discord.

### How a command actually reaches a server (verified 2026-12-07)

Building the tree is not registering it, and this is the gap that reads as "the bot is broken":

- **Registration happens in `on_ready`, so only a *running* bot registers anything.** The command
  is started by `start_discord.cmd` (which reads `.env`) or `manage.py run_discord_bot`. With the
  process stopped, the server keeps whatever was registered last — including commands that no
  longer exist in the code.
- **Guild sync or global sync, from `DISCORD_GUILD_ID`.** Set (as it is in this checkout's `.env`,
  which `start_discord.cmd` turns into `--guild-id`): every command is copied onto that guild and
  `tree.sync(guild=...)` lands them instantly. Unset: `tree.sync()` registers them globally, which
  Discord may take up to an hour to show. With `keep_global=False` (the default) the stale global
  set is cleared once at startup, so the renamed `/roll` cannot linger beside `/dice`.
- **It is one bulk request, so one bad payload costs every command.** Discord puts a 100-character
  cap on a description and a 32-character cap on a name; the whole tree goes in a single PUT, so a
  single over-long string is answered with a 400 for the whole batch — *nothing* registers, the
  bot stays online and healthy, and the only trace is the exception `discord.py` prints from
  `on_ready`. Pinned by `RegistrationLimitsTests`, which walks the payloads `to_dict()` produces.
- **Found and fixed 2026-12-07 — two live offenders**, neither of which any test could see:
  `/lifepath choose`'s *subcommand* description was **128** characters (a subcommand rides as an
  option of its group, so it is read against the option cap) and `/dice`'s `source` description was
  **104**, which `discord.py` had been quietly clamping to 97 characters plus a mid-word `…` on its
  `describe` path. Both now fit, on purpose, and the test says so by name (`lifepath.choose`).

## The dice command (2026-12-06; renamed `/dice` the same day)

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

- **The name is `/dice`** *(user, 2026-12-06)*. It was built as `/roll` and the user's instruction
  was that `/dice` *replaces* it: one name for one act, not a second handle on the same command.
- `/dice dice:<text>` — one required free-text option, because the user asked for "any number of
  arguments (dice sizes, modifiers, etc)": `4d6kh3 + 2`, `1d20+5 [to hit]`, `2d6e6`.
- Several independent expressions in one command: split the input on `;` and answer one line per
  expression. `,` is **not** used — in this grammar a comma is a set separator, so a top-level comma
  would be us inventing notation the parser does not have.
- `/dice dice:… repeat:<1-20>` — the same expression re-rolled N times.
- `/dice dice:… advantage:<none|advantage|disadvantage>` — passed to the engine as its advantage
  argument, so `1d20` at advantage is the engine's own `2d20kh1` rather than our arithmetic. It is
  **refused where it could not change the roll** (D3) instead of silently doing nothing.
- `/dice dice:… crit:<none|dnd|exploding|ep>` — how the dice are *read* as a critical, and
  `/dice dice:… target:<0-99>` — the Eclipse Phase target that turns a double into a superior or a
  critical. Both annotate the answer and change no die (D3).
- `/dice dice:… source:<name>` — a `target` that arrives as a **name from the caller's own
  sheet** (`Infosec`), resolved server-side by `sheet_stat_service.option_for`, the same function
  the play layer's roller calls, so a name means one thing in a channel and on a situation page.
  The verdict then reads `vs Infosec (62)` instead of `vs 62`. It needs `crit:ep` exactly as a
  `target` does, naming both at once is refused rather than resolved, and a reader whose sheet
  cannot state the thing is told what it does offer instead. *(Added 2026-12-07; see
  `sheet-and-roll-flow.md`.)*
- `/dice dice:… private:<bool>` — **default False**: the user asked for public rolls, so the public
  answer is the default and the ephemeral one is opt-in.
- Bounds, all of them named: input length, dice per expression (`max_rolls`), repeat count, and total
  dice in one command. A refusal says what the limit is rather than truncating silently.
- A bad expression is answered with the engine's complaint, not a traceback and not a bare "invalid".

### D3 — A crit mode is a reading, never an action *(user for the modes, assistant for the shape; 2026-12-06)*

The user's framing: *"Perhaps 'crit mode' is a type of additional (optional) command? D&D vs
Exploding vs Eclipse Phase (d100, doubles/superiors + 00 crit success + 99 crit fail)."* So a crit
mode is one optional choice on `/dice` and it **annotates the answer**: it never changes a die, and
it writes nothing. Three modes, each judged by the rules that already own it:

| `crit:` | What it reads | Where the verdict comes from |
|---|---|---|
| `dnd` | a single kept d20 | the engine's own `RollResult.crit`: a 20 is a critical, a 1 a critical failure. |
| `exploding` | a die that **exploded** | the engine's own mark on the literal that exploded (`Literal.exploded`, the `!` the renderer draws). Not a face compared against a die size: `2d6e5` explodes on a 5, which is no die's maximum, and the engine's threshold is not ours to restate. A reroll sets no mark, so `1d20rr1` is not a crit. |
| `ep` | a single `1d100` | `success_test`: 00 critical success, 99 critical failure, doubles, and with a `target` the whole ladder (superior success/failure). |

Two rules make it honest:

1. **A mode that cannot read the roll says so.** `crit:dnd` on `4d6kh3` answers *"no d&d reading
   (needs a single kept d20)"*, and does not stay quiet — quiet reads as "the rules looked and
   found no crit". Same for `2+3` under `exploding` (no dice at all) and `4d6kh3` under `ep`.
   `crit:none`, the default, prints nothing, and *that* quiet is honest because nobody asked. The
   shape check is ours and deliberately separate from the verdict: `RollResult.crit` answers `NONE`
   both for "not a d20 roll" and for "a d20 that was neither 1 nor 20", so the shape has to be
   asked about separately while the verdict stays the engine's.
2. **No second rules implementation.** EP readings call
   `success_test.get_success_test_result` and its `RESULT_LABELS` — the same function the play
   layer's roller calls — and D&D verdicts are `RollResult.crit`. `MIN_TARGET`/`MAX_TARGET` are
   imported from `success_test` rather than restated, and the command's own option range is built
   from them, so the slash command cannot offer a target the rules would refuse.

**A bug found by the bug pass, kept on the record.** The exploding reading was first written as
*"a die showing its maximum face"*, comparing `Die.number` with the die's size. Two things were
wrong with it, and the second is the one that taught something: `Die.number` is
`values[-1].total` and an explosion **appends** a literal, so on an exploded die it reads the
*explosion's* face (the 1 that stopped it) rather than the 6 that caused it; and a maximum face is
not the rule anyway, because `e5` is a legal threshold — `2d6e5` explodes on a 5. Reading
`Literal.exploded` fixes both at once, and it is not a rule of ours at all: the engine sets that
mark when it explodes, whatever threshold it used. Both cases are now pinned by a pair of tests
(`2d6e5` → *exploded 5*; `4d6kh3` with a 6 and no `e` → nothing to say). The seven-line first
version passed the suite it came with; the probe that broke it was reading `d20`'s own source for
`Die` rather than trusting the shape of a display string.

**Two facts the modes rest on, probed rather than assumed:**

- **`d%` is a tens die** — 0, 10 … 90, and *never* 99. `crit:ep` refuses to read one, names `1d100`
  instead, and says why: grading a tens die against EP's criticals would be inventing a critical
  that cannot happen.
- **A `1d100` that lands on 100 is EP's 00.** The range is 00-99, so the value read is
  `face % 100`; 100 displays as `00`, which is the only mapping under which 00 is reachable at all.
- **EP reads the die, so the roll has to *be* the die.** `1d100+5` is refused with a note rather
  than read off the die, because EP's rules read the two digits and silently ignoring the `+5`
  would answer a question the roller did not ask. The check is asked of the tree by identity
  (`Expression.roll is the die`), not by restating the grammar — and `1d100kh1`, which is still
  just the die, is read normally.

**And the option that could not apply is refused before a die is rolled.** Advantage is an *action*
and the engine applies it only when the leftmost die is a single `1d20` (`d20.utils.ast_adv_copy`,
the function `Roller.roll` itself calls). So `/dice 4d6kh3 advantage:advantage` used to print dice
identical to a roll without it and say nothing — the same lie as a quiet non-reading. It is refused instead, and the check *is* the engine's own function
consulted on a parsed tree, which is why the refusal costs no dice:

> `advantage` would not change `4d6kh3+2`: it only applies to a roll whose leftmost die is a single
> `1d20`, so the dice would come out identical. Drop `advantage`, or roll `1d20`.

`target` without `crit:ep` is refused for the same reason. Both refusals are answered ephemerally:
what a reader typed wrong is the reader's business.

### Non-goals (this pass)

- **No wiring.** No `TestRecord`, no `Situation`, no dossier, no sheet, no `/spacemarches` page.
- No persistence of any kind: the command writes no rows and keeps no history.
- No variants beyond D2/D3: no saved macros, no per-character modifiers, no initiative or "roll for
  the table" batching, and no crit mode beyond the three (no target-setting ladder, no Fate dice).
- The crit readings are for a **typed roll**, not for a stored test: a `TestRecord`'s crit is, and
  stays, `success_test` on the play layer's pages.
- Not a second write path for the play layer, and no change to `roll_service`, `success_test` or the
  lifepath rollers.
- No change to the vendored MeshNet bundle, the palette, or any page template.

### What will pin it

- A notation table in tests with the die outcomes made deterministic at the source (a seeded engine
  or an injected one), so the assertions name exact message text.
- Boundary tests: each limit at, one under, and one over; a bad expression; an empty expression.
- A reading table: every mode against a roll it reads (pinned to a seed) **and** a roll it cannot,
  plus `target` without `crit:ep`, a target outside 0-99, and advantage where it cannot apply.
- `build_bot()` registration test, in the shape `test_discord_bot.py:98` already uses — including
  that `/roll` is *gone* and that the `target` option's range is `success_test`'s own.
- A handler test through `_mock_interaction` asserting the reply is **public** by default and
  ephemeral only on request, and that a refusal is ephemeral.
- The doc: this file, plus a handoff checkpoint with the exact commands and counts.

## What landed (2026-12-06)

**Status: built, tested, and green.** `/dice 4d6kh3+2` posts the dice in the channel; `/dice 1d100
crit:ep target:50` posts them and reads EP's ladder off them.

| Where | What |
|---|---|
| `spacemarches/services/dice_roller.py` | The seam. Owns the limits, the refusals, the readings and the sentence; borrows the notation and the arithmetic. |
| `spacemarches/management/commands/run_discord_bot.py` | `handle_dice_command` (in the handlers section) and the `/dice` registration in `build_bot`, beside `/link`. |
| `spacemarches/test_dice_roller.py` | 59 tests: the notation table, the limits at and over each boundary, the rendering including the trim, the three crit modes and their refusals, and that nothing is written (`assertNumQueries(0)`). |
| `spacemarches/test_discord_bot.py` → `DiceCommandTests` | 13 tests: the registered options (including that `/roll` is gone), public by default, private on request, advantage/repeat/crit/target reaching the engine, the two option refusals, and nothing stored. |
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
   table's dice are not a security property.

   **Corrected 2026-12-06, when crit modes landed.** This point originally ended "...since `/roll`
   consults no rules", and with `crit:ep` that is no longer true: the readings do consult rules
   (`success_test`, for EP's criticals and the ladder). What survives is the narrower claim the
   tradeoff actually needs -- the *dice* are the engine's `random`, and this repo's rules die (the
   percentile digit in `success_test`, which keeps tens and ones apart for crits and flip-flops) is
   still untouched by it, because the command rolls no rule-informed die of its own. The correction
   is kept here rather than quietly rewritten: the sentence was true when it was written, and the
   next reader needs to know which half of it stopped being true.

**One thing deliberately not done:** `dice_roller` is **not** re-exported from
`spacemarches/services/__init__.py`. Every other service there is, and adding this one would make a
third-party parser a hard import for the whole Django process -- the website, every management
command, every test -- to serve a command only the bot has. The import stays in the bot.


## What landed (2026-12-07) `source`: the sheet's own number, in a channel

**Status: built, tested, green.** `/dice 1d100 crit:ep source:Infosec` reads the number off the
caller's own character sheet and answers with the sheet's word for it -- the shape, from a real
probe of the handler: `… — eclipse phase: Success vs Infosec (62) (31)`. This is the play layer's selector, reached from
a channel instead of a situation page: **one resolution path, two surfaces**
(`sheet_stat_service.option_for`, called by `views._roll_from_form` and by
`_resolve_dice_source_async`). Nothing about the dice moved.

| Where | What |
|---|---|
| `spacemarches/services/dice_roller.py` | `RollSource(label, value)` — a target that arrives with a name. The label rides into the verdict (`vs Infosec (62)`), and `_checked_plan` words its refusals in the word the reader used: `` `source` only means something with `crit:ep` ``. |
| `run_discord_bot.py` → `_resolve_dice_source_async` (`:97`) | The lookup: the caller's own dossier → their generated sheet → `option_for`. Refusals are ephemeral, hand back what was typed, and list what the sheet *does* offer. |
| `run_discord_bot.py` → `handle_dice_command` (`:1512`) | The wiring: `source` together with `target` is refused before the lookup; the resolved source is handed to `roll_message`. |
| `spacemarches/test_dice_roller.py` → `SourceTests` | 7 tests; the module is now 66. |
| `spacemarches/test_discord_bot.py` → `DiceSourceTests` | 9 tests; the module is now 36 with the registration pin below. |

**What it deliberately does not do:** it still writes nothing. A `source` is a reading, not an
action — the same seed rolls the same dice with and without one (pinned by a test), and a channel
roll is not a `TestRecord`. What the command *knows and then discards* is the interesting part for
Q3: by the time the sentence is posted, the dossier, the sheet and the entry the number came from
are all out of scope.

**The refusals, each ephemeral and writing nothing** (the last three quote the sheet in the
reader's own words): `source` together with `target`; a number typed into `source`, pointing at
`target` instead; `source` without `crit:ep`; an account with no linked dossier, pointing at
`/link`; a dossier with no generated sheet; a name the sheet does not offer, answered with up to
twelve names it does; an empty sheet, whose own reason is printed verbatim.


## What landed (2026-12-07b) — the registration a server never got

**Status: fixed, tested, green.** Reported as "the dice commands aren't registered on my discord
server". Two unrelated things were true at once, and only one of them was in our code: nothing was
running to register anything, *and* two descriptions in the tree were over the cap Discord applies
at registration, so the next successful start would have registered nothing either.

| Where | What |
|---|---|
| `run_discord_bot.py:2736` (`on_ready`) | Registration lives here, not in `build_bot`: guild copy, stale-global clear, then `tree.sync`. A stopped bot registers nothing; the server keeps whatever landed last. |
| `run_discord_bot.py:2701` | `/lifepath choose`'s *subcommand* description: **128** characters -> 98. A subcommand rides as an **option** of its group, so its text is read against the option cap (100), and `@app_commands.describe()`'s clamp (`utils._shorten`, 100 + `…`) never sees it -- it is on the decorator's own `description=` argument, which goes out raw. |
| `run_discord_bot.py:2477` | `/dice`'s `source` description: **104** -> 69. This one *was* clamped, silently, to 97 characters plus a mid-word `…` ("...needs crit: eclipse…"). A description that has to be reworded is better worded by its author than by a text wrapper. |
| `spacemarches/test_discord_bot.py` -> `RegistrationLimitsTests` | 1 test: walks every payload `to_dict()` produces and fails naming the offending path (`lifepath.choose: description is 128 characters (limit 100)`). The module is now 36. |

**Why 1276 tests missed it.** Nothing in the suite had ever looked at what actually goes on the
wire. `DiscordGuildSyncTests` pins *which* commands sync and that the stale globals are cleared;
the payload's own size was nobody's business. It is now the payload that is asserted on, because
that object is what `tree.sync` sends, and because the failure is three files away from the string
that caused it.

**What could not be proven from here.** I did not exercise the live endpoint: that needs the bot
token, which stays out of an agent session. So "Discord answers the whole batch with a 400" is
inference from Discord's documented 100-character cap **plus** the fact that `discord.py` clamps to
exactly 100 in its own code (`utils._shorten`) -- strong evidence, not an observation of the API.
The code fix and the test hold under either reading, because a payload over the cap is wrong
whether or not the registration of everything else survives it.

**What the user has to do, and what to watch:** run `start_discord.cmd` (it loads `.env`, and with
`DISCORD_GUILD_ID` set it passes `--guild-id`, so the sync is instant on that server rather than
globally propagated over up to an hour). The console is the only place a rejected sync shows up:
`discord.py` logs the exception from `on_ready` and the bot keeps running, which is exactly how a
server can show no commands while the bot looks perfectly healthy. A bot already running the old
file must be restarted -- `--noreload` is not a thing for `bot.run`, but the process holds the
tree it built at startup.

## Open questions

*(Numbered entries, one per number, each carrying its own status -- the same convention as
`play-layer.md`. Numbers are citable from commits.)*

**Q1 -- Does a general dice command show a notion of a critical?** *(closed 2026-12-06: option (b),
generalized — see D3 for what was built)* `d20` marks one: its
`CritType` is not `NONE` only when the leftmost node is a **single kept d20**, and then only on a 20
or a 1 (`dice.py`, `RollResult.crit`) -- which is D&D's rule, not this game's. Spacemarches' own
criticals are in `success_test` (both digits agree, with the target consulted) and apply to a test
with a target, which a `/roll` has none of. The renderer currently prints neither, and the engine's
own bold marking of the minimum and maximum face of a die *is* shown, because it is part of how the
engine draws a set. Options: **(a)** leave it -- a general roll shows dice and a total, and crits
belong to the rules engine; **(b)** print the engine's crit for a single kept d20 ("critical!"),
accepting D&D language at a Spacemarches table; **(c)** print it only when the expression is exactly
`1d20`-shaped *and* the channel is the table's. *Decides: user.*

**Closed:** the user asked for the generalization instead of a binary — *"Perhaps 'crit mode' is a
type of additional (optional) command? D&D vs Exploding vs Eclipse Phase"* -- so (b) was taken as an
**opt-in reading** rather than a default verdict: `crit:none` prints nothing, `crit:dnd` prints the
engine's verdict, and the other two systems get readings of their own (D3). The part of (c) that
survives is its complaint, without the channel: D&D wording is never imposed on a table that did not
ask for it. Still open, and not this command's: what a *stored* test's crit looks like (that is
`success_test` on the play layer, unchanged by this slice).

**Q2 -- Should a roll ever be written down?** This slice deliberately writes nothing, so a `/dice`
in a channel has no situation, no actor and no target, and is not a `TestRecord`. If a future slice
wants the table's rolls on a situation, that is a *new write path* decision and it would have to be
the existing one or a stated second one -- not the command quietly posting into `roll_service`.
Options: **(a)** stay a message forever; **(b)** let a roll name a situation and record itself as a
test, which needs a target and therefore the whole rules flow; **(c)** record it as an event, not a
test. *Decides: user.*

**Q3 -- Does a sheet-sourced roll deserve to be written down more than a bare one?** *(opened
2026-12-07, out of Q2)* A ``source`` roll already knows three of the things Q2(b) says a
`TestRecord` needs — which dossier, which sheet revision the number was read from, and which entry
— and throws all three away after the sentence. That makes Q2(b) cheaper than it looked in 2026-12,
and also makes the *asymmetry* visible: two callers type the same expression, one gets recorded and
one does not, purely because one named their sheet. Options: **(a)** unchanged — a reading is a
reading wherever it is typed, and Q2 stands as written; **(b)** let a source-carrying roll reach
`roll_service` only when it also names a situation, feeding the existing selector rather than a
new field; **(c)** record it as an event, not a test (Q2(c)). *Decides: user.*
