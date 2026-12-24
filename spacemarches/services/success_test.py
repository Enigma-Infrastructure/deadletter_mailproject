"""Eclipse Phase success tests: the rules, ported from the Foundry EP2e system.

Read ``docs/roll-model.md`` for where each rule comes from and what we deliberately do
differently. The short version: everything here is deterministic given ``(roll, target,
defaulting)``, which is why the rules belong on the server and the die is the only part
that is not.

Ported from Bubz43/ep2e at ``88474c5``:

* ``src/success-test/success-test.ts`` -- the threshold ladder, ``Percentile``, ``flipFlopRoll``
* ``src/success-test/success-test-base.ts`` -- ``target = basePoints + modifiers``, clamped 0..99
* ``src/features/pool.ts`` -- pool maximum, spend and availability arithmetic
"""
from __future__ import annotations

import secrets
from typing import Any, Callable, Iterable

# --------------------------------------------------------------------------------------
# Results
# --------------------------------------------------------------------------------------

CRITICAL_SUCCESS = "critical_success"
SUPERIOR_SUCCESS_X2 = "superior_success_x2"
SUPERIOR_SUCCESS = "superior_success"
SUCCESS = "success"
FAILURE = "failure"
SUPERIOR_FAILURE = "superior_failure"
SUPERIOR_FAILURE_X2 = "superior_failure_x2"
CRITICAL_FAILURE = "critical_failure"

#: Worst to best, which is also the order the Foundry system shows them in.
SUCCESS_TEST_RESULTS = (
    CRITICAL_FAILURE,
    SUPERIOR_FAILURE_X2,
    SUPERIOR_FAILURE,
    FAILURE,
    SUCCESS,
    SUPERIOR_SUCCESS,
    SUPERIOR_SUCCESS_X2,
    CRITICAL_SUCCESS,
)

RESULT_LABELS = {
    CRITICAL_SUCCESS: "Critical success",
    SUPERIOR_SUCCESS_X2: "Superior success (x2)",
    SUPERIOR_SUCCESS: "Superior success",
    SUCCESS: "Success",
    FAILURE: "Failure",
    SUPERIOR_FAILURE: "Superior failure",
    SUPERIOR_FAILURE_X2: "Superior failure (x2)",
    CRITICAL_FAILURE: "Critical failure",
}

SUCCESSFUL_RESULTS = frozenset(
    {CRITICAL_SUCCESS, SUPERIOR_SUCCESS_X2, SUPERIOR_SUCCESS, SUCCESS}
)

SUPERIOR_RESULTS = frozenset(
    {SUPERIOR_SUCCESS_X2, SUPERIOR_SUCCESS, SUPERIOR_FAILURE, SUPERIOR_FAILURE_X2}
)

# The floor is a rule: a target below zero cannot be made. The ceiling is not one -- a target
# above 99 cannot be missed either, because 99 is a critical failure before the target is
# consulted (see `get_success_test_result`), so the percentile ladder has no upper bound at all.
# `MAX_TARGET` is the bound for *input* instead, so a slipped key cannot store a meaningless
# number. Deliberate divergence from `successTestTargetClamp` (success-test.ts:240), which clamps
# to 0..99 -- recorded in docs/roll-model.md. Ari, 2026-12-23: "Target should not be capped at 99
# (should accept higher numbers, even though 99-crit fail is the only failure option)".
MIN_TARGET = 0
MAX_TARGET = 999

# A pool spent before a test adds this to the target (`pool.testModifier`, pool.ts:79).
POOL_TEST_BONUS = 20
# A pool spent after a test costs one point, and psi can cost more (psi-test.ts).
POOL_ACTION_COST = 1

#: Pools, and which aptitude each is linked to (`Pool.linkedToAptitude`, pool.ts:111).
POOLS = ("insight", "moxie", "vigor", "flex", "threat")
POOL_FROM_APTITUDE = {
    "cog": "insight",
    "int": "insight",
    "ref": "vigor",
    "som": "vigor",
    "sav": "moxie",
    "wil": "moxie",
}


# --------------------------------------------------------------------------------------
# The die: two digits, tens then ones
# --------------------------------------------------------------------------------------


def roll_digit() -> int:
    """One 0-9 digit."""
    return secrets.randbelow(10)


def roll_percentile() -> int:
    """A 0-99 roll in the Eclipse Phase sense: two d10, tens digit then ones digit.

    ``"00"`` reads as zero. This is not the same as rolling a single 1-100 die: the digits
    are kept apart because two rules read them -- a critical is "both digits agree", and a
    flip-flop swaps them -- and because the reader is shown the two digits side by side.
    """
    return roll_digit() * 10 + roll_digit()


def digits(roll: int) -> tuple[int, int]:
    """The tens and ones digits of a roll, as the reader is shown them."""
    tens, ones = divmod(int(roll) % 100, 10)
    return tens, ones


def is_critical_roll(roll: int) -> bool:
    """True when both digits agree: 00, 11, 22 ... 99 (``isCriticalRoll``, success-test.ts:235)."""
    tens, ones = digits(roll)
    return tens == ones


def flip_flop(roll: int) -> int:
    """Swap the digits: 73 becomes 37, 5 becomes 50 (``flipFlopRoll``, success-test.ts:227)."""
    tens, ones = digits(roll)
    return ones * 10 + tens


# --------------------------------------------------------------------------------------
# The threshold ladder
# --------------------------------------------------------------------------------------


def clamp_target(target: int) -> int:
    """The floor only: a target below zero cannot be made, and there is no ceiling to apply.

    Was ``0..99`` (``successTestTargetClamp``, success-test.ts:240). A target above 99 is not a
    special case the ladder has to know about -- ``roll <= target`` is true of every roll but 99,
    which is a critical failure before the target is read -- so the ceiling was doing nothing but
    throwing the number away. The name stays because callers still ask for a usable target.
    """
    return max(MIN_TARGET, int(target))


def target_from(base_points: int, modifiers: Iterable[Any] = ()) -> int:
    """``basePoints + sum(modifiers)``, before clamping.

    Modifiers are parts -- ``{"name": ..., "value": ...}`` -- so the roll can show what moved
    it. A caller should submit *sources* (difficulty, action timeframe, a full move), never a
    final target: the arithmetic is the server's.
    """
    total = int(base_points)
    for modifier in modifiers:
        if isinstance(modifier, dict):
            total += int(modifier.get("value", 0) or 0)
        else:
            total += int(modifier)
    return total


def get_success_test_result(roll: int, target: int, *, defaulting: bool = False) -> str:
    """The result for a roll against a target, as one value from ``SUCCESS_TEST_RESULTS``.

    Ported from ``getSuccessTestResult`` (success-test.ts:248-276). Two details are load
    bearing and easy to get wrong:

    * zero is a critical success *unless* the character is defaulting, in which case it is an
      ordinary success -- and it can never be a critical, because that is gated the same way;
    * 99 is a critical failure before the target is even consulted, so a target of 99 does
      not save you from it.
    """
    roll = int(roll) % 100
    target = clamp_target(target)
    critical = is_critical_roll(roll)

    if roll == 0 and not defaulting:
        return CRITICAL_SUCCESS
    if roll == 99:
        return CRITICAL_FAILURE

    if roll <= target:
        if critical and not defaulting:
            return CRITICAL_SUCCESS
        if roll >= 66:
            return SUPERIOR_SUCCESS_X2
        if roll >= 33:
            return SUPERIOR_SUCCESS
        return SUCCESS

    if critical:
        return CRITICAL_FAILURE
    if roll <= 33:
        return SUPERIOR_FAILURE_X2
    if roll <= 66:
        return SUPERIOR_FAILURE
    return FAILURE


def succeeded(result: str) -> bool:
    """Whether a result counts as a success."""
    return result in SUCCESSFUL_RESULTS


def superior_effect_count(result: str) -> int:
    """How many superior effects a result grants: two for an x2, one for a superior, else none.

    ``grantedSuperiorResultEffects`` (success-test.ts:211 area).
    """
    if result in (SUPERIOR_SUCCESS_X2, SUPERIOR_FAILURE_X2):
        return 2
    if result in (SUPERIOR_SUCCESS, SUPERIOR_FAILURE):
        return 1
    return 0


def roll_success_test(
    target: int,
    *,
    defaulting: bool = False,
    roller: Callable[[], int] | None = None,
) -> dict[str, Any]:
    """Roll it and resolve it. The one function that produces a roll.

    ``roller`` exists so a test -- or a storyteller reproducing a disputed roll -- can supply
    the number instead of taking one from the world.
    """
    roll = int((roller or roll_percentile)()) % 100
    clamped = clamp_target(target)
    result = get_success_test_result(roll, clamped, defaulting=defaulting)
    return {
        "roll": roll,
        "target": clamped,
        "result": result,
        "defaulting": bool(defaulting),
        "critical": is_critical_roll(roll),
        "succeeded": succeeded(result),
        "superiorEffects": superior_effect_count(result),
    }


# --------------------------------------------------------------------------------------
# Pools: maximum, spend, availability
# --------------------------------------------------------------------------------------


def pool_maximum(value: int, bonus: int = 0) -> int:
    """A pool's maximum: its value plus any pool bonus, which is capped at 5 (pool.ts:62)."""
    return max(0, int(value) + max(0, min(5, int(bonus))))


def pool_available(maximum: int, spent: int) -> int:
    """What is left, never below zero and never above the maximum (pool.ts:62-72)."""
    maximum = max(0, int(maximum))
    return max(0, min(maximum, maximum - int(spent)))


def spend_pool(spent: dict[str, int] | None, pool: str, points: int = POOL_ACTION_COST) -> dict[str, int]:
    """Record a spend, returning the new ``spentPools`` map.

    Spending accumulates rather than being clamped here -- clamping is presentation, and the
    Foundry system clamps when it shows ``available`` (``character.ts:433``). Nothing may go
    negative, and psi costs more than one point for some uses.
    """
    if pool not in POOLS:
        raise ValueError(f"Unknown pool: {pool!r}")
    points = int(points)
    if points < 0:
        raise ValueError("A spend cannot be negative; refunds are corrections, not spends.")
    updated = dict(spent or {})
    updated[pool] = max(0, int(updated.get(pool, 0)) + points)
    return updated


def pool_for_aptitude(aptitude: str) -> str | None:
    """Which pool an aptitude is linked to (``Pool.linkedToAptitude``, pool.ts:111)."""
    return POOL_FROM_APTITUDE.get(str(aptitude).strip().lower())
