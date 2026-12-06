"""Rolling dice notation: the general roller, and the parts of it that are ours.

The parser and the arithmetic are **`d20`** -- MIT, Andrew Zhu 2020, PyPI 1.1.2,
``github.com/avrae/formaldice`` -- which is the engine behind Avrae and therefore the notation
players of a tabletop bot already know: ``2d6+3``, ``4d6kh3`` (keep the highest three), ``2d6e6``
(explode), ``1d20ro1`` (reroll ones once), ``1d20+5 [to hit]`` (a comment in brackets), ``d%``.

**One deliberate divergence from Avrae.** The engine can read a bare comment -- ``1d20+5 to hit``
-- but with that switch on it reads anything it cannot parse as a comment, so ``2d6!`` quietly
rolls ``2d6`` and says nothing about the ``!``. We parse strictly instead: a bare comment and a
stray character are both refused, and the refusal shows the bracket form. A silent loss of what
the reader typed is worse than a refusal that teaches the notation.

What is this module's, and not the library's:

* **the limits** -- input length, expressions, repeats and dice per command, stated in one place
  (:func:`limits_text`) and enforced *before* anything is rolled;
* **the vocabulary of refusals** -- :class:`DiceError`, whose message is written for the reader and
  hands back what they typed, rather than the parser's own complaint (which names lark tokens);
* **the sentence the command prints** -- :func:`render_rolls`, including what it does when the
  answer would not fit in one Discord message.

It is not the play layer's roller, and it does not become one. ``success_test.roll_digit()`` rolls
the Eclipse Phase percentile die -- two digits kept apart because criticals and flip-flops read
them -- and ``lifepath_service._roll_d10()`` rolls a table's dice from an *injected* seed so a life
path is reproducible. Neither takes notation, and neither is a rule consulted here.

Nothing in this module writes a row, and nothing should start to. A roll typed into a Discord
channel has no situation, no actor, no target and no sheet revision behind it, so it is not a
``TestRecord``: ``roll_service`` stays the only path that writes one, and this stays a message.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Sequence

import d20

# --------------------------------------------------------------------------------------
# Limits: named here, quoted in the refusal, and tested at the boundary
# --------------------------------------------------------------------------------------

#: Characters accepted in one command. Generous for ``4d6kh3 + 2; 1d20+5 [to hit]``.
MAX_INPUT_CHARS = 500
#: Independent expressions in one command, separated by ``;``.
MAX_EXPRESSIONS = 5
#: Times one expression may be repeated by ``repeat``.
MAX_REPEAT = 20
#: Dice one command may ask for, counting the dice each expression says it will roll.
MAX_DICE = 500
#: Characters one answer may take, under Discord's own 2000-character message limit.
MAX_MESSAGE_CHARS = 1800
#: The engine's own bound per expression, and the net under our count: an explosion or a reroll
#: asks for dice the syntax does not show, and this is what stops one.
ENGINE_MAX_ROLLS = 200

ADVANTAGE_NONE = "none"
ADVANTAGE_ADVANTAGE = "advantage"
ADVANTAGE_DISADVANTAGE = "disadvantage"
#: The names the command offers, in the engine's own vocabulary.
ADVANTAGES = (ADVANTAGE_NONE, ADVANTAGE_ADVANTAGE, ADVANTAGE_DISADVANTAGE)
_ADVANTAGE_TYPES = {
    ADVANTAGE_NONE: d20.AdvType.NONE,
    ADVANTAGE_ADVANTAGE: d20.AdvType.ADV,
    ADVANTAGE_DISADVANTAGE: d20.AdvType.DIS,
}

#: What a reader may type, in one line, for a refusal to hand back.
NOTATION_EXAMPLES = "`2d6+3`, `4d6kh3`, `2d6e6`, `1d20+5 [to hit]`"

#: Independent expressions in one command are separated by this.
SEPARATOR = ";"

# One roller, reused. It holds the parsed-expression cache and the counter that stops a runaway
# explosion; ``Roller.roll()`` resets that counter at the start of every call, so a shared instance
# cannot leak a budget from one roll into the next. It is shared without a lock because nothing
# here can interleave: the bot runs one event loop, and a roll never awaits between its first die
# and its total.
_ROLLER = d20.Roller(d20.RollContext(max_rolls=ENGINE_MAX_ROLLS))


class DiceError(ValueError):
    """A roll that cannot be made. The message is written for the reader and may be shown as-is."""


@dataclass(frozen=True)
class RolledDice:
    """One expression, rolled once."""

    expression: str
    """What the reader typed for this roll, trimmed -- and what labels the line it belongs to when
    one command holds more than one expression."""

    detail: str
    """The engine's rendering: every die, every modifier, and the total -- ``4d6kh3 (4, 4,
    ~~**1**~~, 4) + 2 = `14` ``. Kept as the engine wrote it rather than reassembled here."""

    total: int
    """The same total as a number, so that no caller has to parse the sentence for it."""


def limits_text() -> str:
    """The limits as one sentence, for a reader who asked for too much."""
    return (
        f"One roll takes up to {MAX_INPUT_CHARS} characters, {MAX_EXPRESSIONS} expressions "
        f"separated by `{SEPARATOR}`, {MAX_REPEAT} repeats, and {MAX_DICE} dice in total."
    )


def _count_dice(node: Any) -> int:
    """The dice an expression *shows*, summed over the parsed tree.

    A lower bound on what will be rolled, and treated as one: ``2d6e6`` explodes and ``1d20rr1``
    rerolls, each asking for dice the syntax does not show. ``ENGINE_MAX_ROLLS`` is the net under
    that per expression, which is why the refusal below says "at least".
    """
    total = getattr(node, "num", 0) if isinstance(node, d20.ast.Dice) else 0
    return total + sum(_count_dice(child) for child in getattr(node, "children", ()))


def _unreadable(part: str) -> DiceError:
    return DiceError(
        f"I cannot read `{part.strip('`')}` -- notation looks like {NOTATION_EXAMPLES}."
    )


def _checked_plan(text: str, *, repeat: int) -> list[str]:
    """Validate everything first: return the expressions, or raise before rolling anything.

    Nothing is rolled until every part of the command has been read. A refusal costs no dice and
    leaves no half-answer behind. The dice each expression asks for are counted here and used here,
    for the budget: a caller that wants the numbers wants the roll itself.
    """
    raw = (text or "").strip()
    if not raw:
        raise DiceError(f"Give me something to roll, like {NOTATION_EXAMPLES}.")
    if len(raw) > MAX_INPUT_CHARS:
        raise DiceError(
            f"That is {len(raw)} characters; the limit is {MAX_INPUT_CHARS}. {limits_text()}"
        )
    if not isinstance(repeat, int) or isinstance(repeat, bool) or not 1 <= repeat <= MAX_REPEAT:
        raise DiceError(f"`repeat` must be a whole number from 1 to {MAX_REPEAT}.")

    parts = [part.strip() for part in raw.split(SEPARATOR)]
    if any(not part for part in parts):
        raise DiceError(f"One of the expressions was empty -- check the `{SEPARATOR}` separators.")
    if len(parts) > MAX_EXPRESSIONS:
        raise DiceError(
            f"That is {len(parts)} expressions; the limit is {MAX_EXPRESSIONS}. {limits_text()}"
        )

    total_dice = 0
    for part in parts:
        try:
            # The engine's own parse, so that the notation this module advertises is read by the
            # same rules that will read it a moment later. Strict: see the module docstring for why
            # a bare comment is refused rather than swallowed as one.
            tree = _ROLLER.parse(part)
        except d20.RollError:
            raise _unreadable(part) from None
        total_dice += _count_dice(tree) * repeat
        if total_dice > MAX_DICE:
            raise DiceError(
                f"That is at least {total_dice} dice after `repeat`; the limit is {MAX_DICE}. "
                f"{limits_text()}"
            )
    return parts


def roll_notation(
    text: str,
    *,
    advantage: str = ADVANTAGE_NONE,
    repeat: int = 1,
) -> list[RolledDice]:
    """Roll what the reader typed: one result per expression, ``repeat`` times each.

    Raises :class:`DiceError` with a message meant for the reader. The dice come from the engine's
    own module-level ``random``, which is what makes a seeded test reproducible and is also what
    makes a roll predictable to anything else in the process that seeds it -- recorded as a
    tradeoff rather than a defect, because a table's dice are not a security property.
    """
    if advantage not in _ADVANTAGE_TYPES:
        raise DiceError(f"Unknown advantage {advantage!r}; one of {', '.join(ADVANTAGES)}.")
    rolled: list[RolledDice] = []
    for expression in _checked_plan(text, repeat=repeat):
        for _ in range(repeat):
            try:
                result = _ROLLER.roll(expression, advantage=_ADVANTAGE_TYPES[advantage])
            except d20.TooManyRolls:
                raise DiceError(
                    f"`{expression}` keeps asking for dice once it rerolls or explodes: the "
                    f"engine stops at {ENGINE_MAX_ROLLS} per expression."
                ) from None
            except d20.RollError:
                raise _unreadable(expression) from None
            rolled.append(
                RolledDice(expression=expression, detail=result.result, total=result.total)
            )
    return rolled


def render_rolls(
    rolled: Sequence[RolledDice],
    *,
    actor: str,
    advantage: str = ADVANTAGE_NONE,
    repeat: int = 1,
) -> str:
    """The message: who rolled, what they rolled, and every die of it.

    Past :data:`MAX_MESSAGE_CHARS` the answer stops -- at a whole roll, never mid-roll -- and says
    how many rolls it left out, because an answer that is quietly short reads as "that is all of
    it".
    """
    header = f"**{actor}** rolls"
    if advantage in (ADVANTAGE_ADVANTAGE, ADVANTAGE_DISADVANTAGE):
        header += f" at {advantage}"
    header += ":"

    distinct = {roll.expression for roll in rolled}
    lines = [header]
    # `rolled` is expression-major and `repeat` long per expression, so counting inside each group
    # is what keeps `[2/3]` meaning "the second of three" and not "the second of everything".
    for start in range(0, len(rolled), repeat):
        group = rolled[start : start + repeat]
        for index, roll in enumerate(group, start=1):
            # A repeat already numbers its lines, so labelling them with the expression as well
            # would be saying one thing twice; the detail names the dice either way.
            if repeat > 1:
                lines.append(f"[{index}/{repeat}] {roll.detail}")
            elif len(distinct) > 1:
                lines.append(f"`{roll.expression}` → {roll.detail}")
            else:
                lines.append(roll.detail)

    # Trim a whole roll at a time, counting the notice as part of the answer: the notice is what
    # makes the answer honest, so it must not be the thing that pushes it over the limit. The floor
    # is the header and one roll, which is as short as an answer can honestly be.
    kept = lines
    while True:
        withheld = len(lines) - len(kept)
        notice = (
            f"_...and {withheld} more roll(s), which do not fit in one message._"
            if withheld
            else ""
        )
        text = "\n".join([*kept, notice] if notice else kept)
        if len(text) <= MAX_MESSAGE_CHARS or len(kept) <= 2:
            return text
        kept = kept[:-1]


def roll_message(
    text: str,
    *,
    actor: str,
    advantage: str = ADVANTAGE_NONE,
    repeat: int = 1,
) -> str:
    """Roll and render in one call, or raise :class:`DiceError`."""
    rolled = roll_notation(text, advantage=advantage, repeat=repeat)
    return render_rolls(rolled, actor=actor, advantage=advantage, repeat=repeat)
