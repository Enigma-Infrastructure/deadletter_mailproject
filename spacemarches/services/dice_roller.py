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
* **the readings** -- crit modes, judged by the rules that own them: D&D's by the engine's own
  ``crit``, explosions by the engine's own mark on the die, Eclipse Phase's by ``success_test``,
  the same function the play layer's roller calls.
  A reading never touches a die, and a mode that cannot read a roll says so rather than staying
  quiet, because quiet reads as "the rules looked and found nothing";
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

import re

from dataclasses import dataclass
from typing import Any, Iterator, Sequence

import d20

from spacemarches.services import success_test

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

# --------------------------------------------------------------------------------------
# Crit modes: readings of a roll, not actions on it
# --------------------------------------------------------------------------------------

CRIT_NONE = "none"
CRIT_DND = "dnd"
CRIT_EXPLODING = "exploding"
CRIT_EP = "ep"
#: The modes the command offers, and how each is named to a reader.
CRITS = (CRIT_NONE, CRIT_DND, CRIT_EXPLODING, CRIT_EP)
CRIT_LABELS = {
    CRIT_DND: "d&d",
    CRIT_EXPLODING: "exploding",
    CRIT_EP: "eclipse phase",
}

#: An Eclipse Phase target, and the range the rules themselves allow (`success_test`).
MIN_TARGET = success_test.MIN_TARGET
MAX_TARGET = success_test.MAX_TARGET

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

    reading: str | None = None
    """What the chosen crit mode reads off this roll, or ``None`` when the rules say nothing worth
    saying -- no crit. A mode that cannot read the roll at all says so instead of staying quiet,
    because silence would look like "the rules read this and found no crit"."""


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


# --------------------------------------------------------------------------------------
# Reading a roll: one walk of the evaluated tree, three modes
# --------------------------------------------------------------------------------------


def _evaluated_nodes(result: d20.RollResult) -> Iterator[Any]:
    """Every node of the rolled tree, reachable through ``children`` and ``values``.

    The evaluated tree keeps its dice in ``values`` rather than ``children``, so a walk that used
    one of them alone would find nothing to read. Nothing here is a rule -- this is the walk the
    three crit modes share.
    """
    stack: list[Any] = [result.expr]
    while stack:
        node = stack.pop()
        yield node
        stack.extend(getattr(node, "children", ()) or ())
        stack.extend(getattr(node, "values", ()) or ())


def _leftmost(node: Any) -> Any:
    """The leftmost node, which is where both the engine's crit rule and advantage look."""
    while getattr(node, "children", None):
        node = node.children[0]
    return node


def _advantage_would_apply(tree: Any, advantage: str) -> bool:
    """Whether advantage would change *this* expression -- asked of the engine, before rolling.

    ``d20.utils.ast_adv_copy`` is the function ``Roller.roll`` itself calls to apply advantage, and
    it returns the expression untouched unless the leftmost die is a single ``1d20``. So this is
    not a copy of that rule; it is the rule, consulted on a parsed tree, which is why a refusal
    here can cost no dice.
    """
    if advantage == ADVANTAGE_NONE:
        return True
    copied = d20.utils.ast_adv_copy(tree, _ADVANTAGE_TYPES[advantage])
    return str(copied) != str(tree)


def _reading(
    result: d20.RollResult, *, crit: str, target: int | None, target_label: str = ""
) -> str | None:
    """What the chosen crit mode reads off this roll, or ``None`` when it says nothing.

    Two different silences, and only one of them is allowed:

    * a mode that **cannot read the roll at all** -- no dice to look at, a shape the rules were
      never written for, a tens die, a total where EP reads digits -- says so, because a quiet
      non-answer looks like "the rules read it and found no crit";
    * a mode that did read the roll and found nothing worth saying returns ``None``, which is the
      honest quiet: there is no crit here.

    A reading may be a whole verdict rather than a critical -- EP with a target answers with its
    ladder -- but no verdict is ours. D&D crits come from ``RollResult.crit``, explosions from the
    engine's own ``Literal.exploded``, and Eclipse Phase from ``success_test``: the same rules
    function the play layer's roller calls.
    """
    if crit == CRIT_NONE:
        return None

    if crit == CRIT_DND:
        left = _leftmost(result.expr)
        if not (isinstance(left, d20.Dice) and left.size == 20 and len(left.keptset) == 1):
            # `crit` answers NONE for a roll it cannot read *and* for a d20 that was neither a 20
            # nor a 1, so the shape has to be asked separately. The verdict below is still the
            # engine's.
            return f"no {CRIT_LABELS[crit]} reading (needs a single kept d20)"
        if result.crit == d20.CritType.CRIT:
            return "critical! (20)"
        if result.crit == d20.CritType.FAIL:
            return "critical failure! (1)"
        return None

    if crit == CRIT_EXPLODING:
        dice = [node for node in _evaluated_nodes(result) if isinstance(node, d20.Die)]
        if not dice:
            return f"no {CRIT_LABELS[crit]} reading (this expression rolls no dice)"
        # The engine marks the literal that exploded (``Literal.exploded``), whoever's threshold the
        # operator used, and the mark stays even if the roll later dropped that die -- the explosion
        # did happen. Reading the engine's own mark rather than comparing faces to die sizes keeps
        # the rule where it lives: `e5` decides what explodes (a 5, not a maximum), and this only
        # reports what did. A reroll is not an explosion, and sets no mark.
        exploded = [
            literal.number
            for die in dice
            for literal in die.values
            if getattr(literal, "exploded", False)
        ]
        if exploded:
            return f"critical (exploded {', '.join(str(face) for face in exploded)})"
        return None

    # Eclipse Phase: one percentile die, 00-99, read through the play layer's own rules.
    die = _leftmost(result.expr)
    if not (isinstance(die, d20.Dice) and len(die.keptset) == 1 and die.size in (100, "%")):
        return f"no {CRIT_LABELS[crit]} reading (needs a single 1d100 roll)"
    if getattr(result.expr, "roll", None) is not die:
        # The roll must *be* the die. EP's rules read its two digits, not a total, so a modifier
        # here is not part of the reading and quietly dropping it would answer a question nobody
        # asked. (`result.expr` is always an `Expression` wrapper, so the wrapper's own `roll` is
        # what says whether anything else is going on -- asked by identity, not by restating it.)
        return (
            f"no {CRIT_LABELS[crit]} reading -- eclipse phase reads the die's own digits, not a "
            "total: roll `1d100` on its own"
        )
    if die.size == "%":
        return (
            f"no {CRIT_LABELS[crit]} reading -- `d%` here is a tens die (0, 10 ... 90) and cannot "
            "show 99; roll `1d100`"
        )
    # A single d100 reads as EP's two digits: 100 is 00, which is what keeps the range 00-99.
    value = int(die.keptset[0].number) % 100
    shown = f"{value:02d}"
    if target is not None:
        result_key = success_test.get_success_test_result(value, target, defaulting=False)
        # A source brings its name, so the verdict says what the number *is*: the sheet's own word
        # for it, never a value this module invented.
        against = f"{target_label} ({target})" if target_label else f"{target}"
        return f"{CRIT_LABELS[crit]}: {success_test.RESULT_LABELS[result_key]} vs {against} ({shown})"
    if value == 0:
        return f"{CRIT_LABELS[crit]}: critical success ({shown})"
    if value == 99:
        return f"{CRIT_LABELS[crit]}: critical failure ({shown})"
    if success_test.is_critical_roll(value):
        return f"{CRIT_LABELS[crit]}: doubles ({shown}) -- a target says which way"
    return None


def _lowered_notation(part: str) -> str:
    """The notation with its die marker lowercased, and a `[Note]` left exactly as it was typed.

    The engine reads `d` case-sensitively -- `1D6` is not a die to it -- while a reader types
    whichever their keyboard gives them, and a note's capitalisation is theirs, not ours. So case
    is folded only *outside* brackets: `1D6 [To Hit]` becomes `1d6 [To Hit]`, and the note is
    quoted back the way they wrote it.
    """
    out: list[str] = []
    depth = 0
    for character in part:
        if character == "[":
            depth += 1
        elif character == "]":
            depth = max(0, depth - 1)
        out.append(character if depth else character.lower())
    return "".join(out)


def parse_target(text: str, *, word: str = "target") -> int | None:
    """Read a `target` the reader typed: a whole number, or a sum of them like `45+10`.

    Addition and subtraction only, and read here rather than by `eval`: `45+10` is a sum of two
    numbers and `45*10` is refused rather than guessed at, because a target that arrives by a rule
    nobody stated is worse than one that is refused. The number this returns is one a reader could
    have typed by hand -- the arithmetic is a convenience, not a second kind of target.
    """
    raw = (text or "").strip()
    cleaned = raw.replace(" ", "")
    if not cleaned:
        return None
    terms = re.findall(r"[+-]?[0-9]+", cleaned)
    if not terms or "".join(terms) != cleaned:
        raise DiceError(
            f"I cannot read `{raw}` -- `{word}` reads a sum of whole numbers, like `45+10`."
        )
    total = sum(int(term) for term in terms)
    if total > MAX_TARGET:
        # Only the ceiling is refused here. The floor is the rules' job, not the reader's:
        # `clamp_target` reads anything below zero as zero, so `45-50` is a roll that needs a
        # critical rather than a number the command will not accept.
        raise DiceError(
            f"`{word}` must be a whole number no higher than {MAX_TARGET}; `{raw}` is {total}."
        )
    return total


def _unreadable(part: str) -> DiceError:
    return DiceError(
        f"I cannot read `{part.strip('`')}` -- notation looks like {NOTATION_EXAMPLES}."
    )


def _checked_plan(
    text: str,
    *,
    repeat: int,
    advantage: str,
    crit: str,
    target: int | None,
    target_word: str = "target",
) -> list[str]:
    """Validate everything first: return the expressions, or raise before rolling anything.

    Nothing is rolled until every part of the command has been read *and every option has been
    checked against it*, so a refusal costs no dice and leaves no half-answer behind. A refusal for
    an option that cannot apply -- advantage on a roll advantage cannot change, a target for a mode
    that has no use for one -- belongs here rather than after the dice, because there the answer
    would be a lie by omission. The dice each expression asks for are counted here and used here,
    for the budget: a caller that wants the numbers wants the roll itself.

    ``target_word`` is how the caller named it -- ``target`` when they typed a number, ``source``
    when it came from their sheet -- so a refusal is worded in the command they actually used. The
    rule is one rule either way; only the noun changes.
    """
    if advantage not in _ADVANTAGE_TYPES:
        raise DiceError(f"Unknown advantage {advantage!r}; one of {', '.join(ADVANTAGES)}.")
    if crit not in CRITS:
        raise DiceError(f"Unknown crit mode {crit!r}; one of {', '.join(CRITS)}.")
    if target is not None:
        if crit != CRIT_EP:
            raise DiceError(f"`{target_word}` only means something with `crit:{CRIT_EP}`.")
        if (
            not isinstance(target, int)
            or isinstance(target, bool)
            or target > MAX_TARGET
        ):
            # The ceiling only. The floor is the rules': `success_test.clamp_target` reads
            # anything below zero as zero, so `45-50` is a roll that needs a critical rather
            # than a target the command refuses. (D120, 2026-12-23: was `MIN <= t <= 99`.)
            raise DiceError(
                f"`{target_word}` must be a whole number no higher than {MAX_TARGET}."
            )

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
    for index, part in enumerate(parts):
        try:
            # The engine's own parse, so that the notation this module advertises is read by the
            # same rules that will read it a moment later. Strict: see the module docstring for why
            # a bare comment is refused rather than swallowed as one.
            readable = _lowered_notation(part)
            tree = _ROLLER.parse(readable)
        except d20.RollError:
            raise _unreadable(part) from None
        parts[index] = readable
        total_dice += _count_dice(tree) * repeat
        if total_dice > MAX_DICE:
            raise DiceError(
                f"That is at least {total_dice} dice after `repeat`; the limit is {MAX_DICE}. "
                f"{limits_text()}"
            )
        if not _advantage_would_apply(tree, advantage):
            raise DiceError(
                f"`advantage` would not change `{part}`: it only applies to a roll whose leftmost "
                "die is a single `1d20`, so the dice would come out identical. Drop `advantage`, "
                "or roll `1d20`."
            )
    return parts


@dataclass(frozen=True)
class RollSource:
    """A named thing a roll is read against, with the number it resolves to.

    The *name* travels with the number because the answer has to say what the roll was against:
    "Superior success vs Infosec (62)" is a result the table can argue with, and "vs 62" is a number
    nobody can place. The *value* is resolved by the caller -- from a character sheet, by
    `sheet_stat_service.option_for`, the same function the play layer's roller calls -- so this
    module still owns nothing but the dice.
    """

    label: str
    value: int


def roll_notation(
    text: str,
    *,
    advantage: str = ADVANTAGE_NONE,
    repeat: int = 1,
    crit: str = CRIT_NONE,
    target: int | None = None,
    source: RollSource | None = None,
) -> list[RolledDice]:
    """Roll what the reader typed: one result per expression, ``repeat`` times each.

    Raises :class:`DiceError` with a message meant for the reader. The dice come from the engine's
    own module-level ``random``, which is what makes a seeded test reproducible and is also what
    makes a roll predictable to anything else in the process that seeds it -- recorded as a
    tradeoff rather than a defect, because a table's dice are not a security property.

    ``crit``, ``target`` and ``source`` annotate the result and never change a die: they are
    readings, so they are evaluated per roll (a ``repeat`` gets a reading each) and a mode that
    cannot read the roll says so instead of staying quiet. A ``source`` is a ``target`` that came
    with a name, so naming both is refused rather than resolved: ``target`` is a number the reader
    typed and ``source`` is a number their sheet owns, and only one of them can be the answer.
    """
    if source is not None and target is not None:
        raise DiceError(
            "A roll is read against one thing: `target` is a number, `source` is what it is on a "
            "sheet. Name one of them."
        )
    resolved = source.value if source is not None else target
    if resolved is not None and isinstance(resolved, int) and not isinstance(resolved, bool):
        # The rules' own floor, applied where the number is *named* rather than only where it is
        # compared, so the sentence and the ladder agree: `success_test` reads a target of -5 as
        # 0, and printing "-5" beside a ladder that used 0 is exactly the quiet difference this
        # module exists to avoid. (D120, 2026-12-23.)
        #
        # Guarded by type, because `clamp_target` *coerces*: `int(True)`, `int("50")` and
        # `int(50.5)` all succeed, so clamping before the check would sanitise exactly the values
        # `_checked_plan` exists to refuse.
        resolved = success_test.clamp_target(resolved)
    label = source.label if source is not None else ""
    plan = _checked_plan(
        text,
        repeat=repeat,
        advantage=advantage,
        crit=crit,
        target=resolved,
        target_word="source" if source is not None else "target",
    )

    rolled: list[RolledDice] = []
    for expression in plan:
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
                RolledDice(
                    expression=expression,
                    detail=result.result,
                    total=result.total,
                    reading=_reading(result, crit=crit, target=resolved, target_label=label),
                )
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
            # The reading rides on the roll rather than on the answer: with `repeat` each roll is
            # judged for itself, and a mode that cannot read it says so where it was asked about.
            body = roll.detail if roll.reading is None else f"{roll.detail} — {roll.reading}"
            # A repeat already numbers its lines, so labelling them with the expression as well
            # would be saying one thing twice; the detail names the dice either way.
            if repeat > 1:
                lines.append(f"[{index}/{repeat}] {body}")
            elif len(distinct) > 1:
                lines.append(f"`{roll.expression}` → {body}")
            else:
                lines.append(body)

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
    crit: str = CRIT_NONE,
    target: int | None = None,
    source: "RollSource | None" = None,
) -> str:
    """Roll and render in one call, or raise :class:`DiceError`."""
    rolled = roll_notation(
        text, advantage=advantage, repeat=repeat, crit=crit, target=target, source=source
    )
    return render_rolls(rolled, actor=actor, advantage=advantage, repeat=repeat)
