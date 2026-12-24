"""Rolling and recording: the one write path for tests.

`success_test` owns the rules and decides nothing about persistence. This module owns the row:
who rolled, where it happened, what the target was built from, which pool points went into it,
and which revision of the sheet it was read against. It decides nothing about outcomes either --
it asks the rules, then writes down everything needed to disagree with them later.

A test is always somebody's: either a character record or a label for the participants that are
not records. It may have no situation at all, which is what a demo roll from a sheet is.
"""
from __future__ import annotations

from typing import Any, Iterable

from django.db import transaction

from spacemarches.models import Situation, TestRecord
from spacemarches.services import roles
from spacemarches.services import sheet_stat_service
from spacemarches.services import situation_service
from spacemarches.services.success_test import (
    POOL_ACTION_COST,
    POOL_TEST_BONUS,
    POOLS,
    flip_flop,
    clamp_target,
    get_success_test_result,
    roll_percentile,
    succeeded,
    superior_effect_count,
)


class TestNotRecordable(ValueError):
    """A test that cannot honestly be written down: no actor, an unknown pool, a missing rule."""


PRE_TEST_ACTIONS = frozenset({"bonus", "ignore_mods"})
POST_TEST_ACTIONS = frozenset({"improve", "flip_flop"})
POOL_ACTIONS = PRE_TEST_ACTIONS | POST_TEST_ACTIONS

VALID_TEST_TYPES = frozenset(choice[0] for choice in TestRecord.TEST_TYPE_CHOICES)
VALID_VISIBILITIES = frozenset(choice[0] for choice in TestRecord.VISIBILITY_CHOICES)


def normalize_modifiers(modifiers: Iterable[Any] = ()) -> list[dict[str, int | str]]:
    """Named parts, as the sheet will show them. The client submits sources, not a target."""
    parts: list[dict[str, int | str]] = []
    for modifier in modifiers or ():
        if isinstance(modifier, dict):
            name = str(modifier.get("name") or modifier.get("label") or "").strip()[:80]
            raw = modifier.get("value", 0)
        else:
            name, raw = "", modifier
        try:
            value = int(raw or 0)
        except (TypeError, ValueError):
            raise TestNotRecordable(f"A modifier's value must be a whole number: {raw!r}")
        parts.append({"name": name, "value": value})
    return parts


def normalize_pools(pools: Iterable[Any] = ()) -> list[dict[str, int | str]]:
    """Pool spends attached to a test, in the order they were made."""
    spends: list[dict[str, int | str]] = []
    for spend in pools or ():
        if not isinstance(spend, dict):
            raise TestNotRecordable("A pool spend must be a mapping with a 'pool'.")
        pool = str(spend.get("pool") or "").strip().lower()
        action = str(spend.get("action") or "bonus").strip().lower()
        if pool not in POOLS:
            raise TestNotRecordable(f"Unknown pool: {pool!r}. Known pools: {', '.join(POOLS)}.")
        if action not in POOL_ACTIONS:
            raise TestNotRecordable(
                f"Unknown pool action: {action!r}. Known actions: {', '.join(sorted(POOL_ACTIONS))}."
            )
        try:
            points = int(spend.get("points", POOL_ACTION_COST))
        except (TypeError, ValueError):
            raise TestNotRecordable(f"A pool spend's points must be a whole number: {spend!r}")
        if points < 0:
            raise TestNotRecordable("A spend cannot be negative; a refund is a correction, not a spend.")
        entry: dict[str, int | str] = {"pool": pool, "action": action, "points": points}
        spends.append(entry)
    return spends


def parse_modifier_lines(text: str) -> list[dict[str, int | str]]:
    """Named modifiers written one per line, the way they are written on paper.

    "Called shot: -20" and "-20" both mean minus twenty: the name is optional because some
    modifiers are only a number, and losing the name is better than losing the number. What a
    caller submits is still *sources*, never a target -- a roller that let the table hand in its
    own total would be recording an argument rather than a rule.
    """
    parts: list[dict[str, int | str]] = []
    for raw_line in str(text or "").splitlines():
        line = raw_line.strip()
        if not line:
            continue
        name, separator, value = line.rpartition(":")
        if separator and value.strip():
            parts.append({"name": name.strip()[:80], "value": value.strip()})
        else:
            parts.append({"name": "", "value": line})
    return normalize_modifiers(parts)


def current_revision(character) -> int | None:
    """The revision of the character's sheet as it now stands, if it carries one.

    A test records this so it can be read against the numbers it was actually made with: a
    sheet that has been revised since is a different set of numbers, and a roll against the
    wrong ones is an argument nobody can settle.

    Read through the resolver rather than off the row, so a sheet that has been written since D72
    reports the revision it holds now instead of the one frozen in ``raw_data``.
    """
    if character is None:
        return None
    document = sheet_stat_service.raw_document(character)
    if isinstance(document, dict):
        try:
            return int(document.get("revision"))
        except (TypeError, ValueError):
            pass
    newest = (
        character.sheet_revisions.order_by("-revision").values_list("revision", flat=True).first()
    )
    return int(newest) if newest is not None else None


@transaction.atomic
def roll_and_record(
    *,
    character=None,
    situation: Situation | None = None,
    actor_label: str = "",
    test_type: str = TestRecord.TEST_TYPE_OTHER,
    label: str = "",
    base_points: int = 0,
    modifiers: Iterable[Any] = (),
    defaulting: bool = False,
    pools: Iterable[Any] = (),
    in_fiction_time: str = "",
    sheet_revision: int | None = None,
    visibility: str = TestRecord.VISIBILITY_GM_AND_ROLLER,
    actor=None,
    roller=None,
) -> TestRecord:
    """Roll a test, resolve it by the rules, and write the row.

    ``roller`` is the die, not the result: a callable consulted in place of ``roll_percentile``,
    so a test -- or a storyteller reproducing a disputed roll -- hands in a number instead of
    taking one from the world. Everything else is the server's arithmetic.
    """
    actor_label = str(actor_label or "").strip()[:160]
    if character is None and not actor_label:
        raise TestNotRecordable("A test has to be somebody's: give it a character or a label.")
    if test_type not in VALID_TEST_TYPES:
        raise TestNotRecordable(f"Unknown test type: {test_type!r}.")

    try:
        base_points = int(base_points)
    except (TypeError, ValueError):
        raise TestNotRecordable(f"Base points must be a whole number: {base_points!r}")

    visibility = str(visibility or TestRecord.VISIBILITY_GM_AND_ROLLER).strip().lower()
    if visibility not in VALID_VISIBILITIES:
        # Refused rather than defaulted: a roll the table believes is private must never be
        # stored as an announcement because a caller sent a word nobody defined.
        raise TestNotRecordable(
            f"Unknown visibility: {visibility!r}. Known: {', '.join(sorted(VALID_VISIBILITIES))}."
        )

    parts = normalize_modifiers(modifiers)
    spends = normalize_pools(pools)

    improves = [spend for spend in spends if spend["action"] == "improve"]
    if improves:
        # Deliberately refused rather than silently ignored: the ladder that steps a result
        # better was never confirmed from the source system, and a ruling we cannot apply is
        # worse than one we admit we lack. See docs/roll-model.md.
        raise TestNotRecordable(
            "The 'improve' pool action is not ported yet, so it cannot be spent on a test."
        )

    # Pools spent before the test change what it is rolled against.
    ignoring_modifiers = any(spend["action"] == "ignore_mods" for spend in spends)
    bonus = POOL_TEST_BONUS * sum(1 for spend in spends if spend["action"] == "bonus")
    target = base_points if ignoring_modifiers else base_points + sum(
        int(part["value"]) for part in parts
    )
    # The floor is the rules', asked of the rules rather than kept as a second copy of the
    # bound here: the two copies had already drifted (this one clamped to 99 after D120 lifted
    # the ceiling in `success_test`). (D120, 2026-12-23.)
    target = clamp_target(target + bonus)

    roll = int((roller or roll_percentile)()) % 100
    spent: list[dict[str, int | str]] = []
    for spend in spends:
        if spend["action"] != "flip_flop":
            spent.append(spend)
            continue
        # A flip-flop is spent after seeing the roll, and it changes it: both numbers are kept.
        flipped = flip_flop(roll)
        spent.append({**spend, "from": roll, "to": flipped})
        roll = flipped

    result = get_success_test_result(roll, target, defaulting=bool(defaulting))
    record = TestRecord.objects.create(
        situation=situation,
        character=character,
        actor_label=actor_label,
        test_type=test_type,
        label=str(label or "").strip()[:200],
        sheet_revision=sheet_revision if sheet_revision is not None else current_revision(character),
        base_points=base_points,
        target=target,
        roll=roll,
        defaulting=bool(defaulting),
        result=result,
        succeeded=succeeded(result),
        superior_effects=superior_effect_count(result),
        visibility=visibility,
        modifier_parts=parts,
        pools=spent,
        in_fiction_time=str(in_fiction_time or "").strip()[:120],
        rolled_by=actor if getattr(actor, "is_authenticated", False) else None,
    )
    return record


def visible_tests(viewer, situation: Situation | None, *, include_children: bool = True):
    """Every test in a situation this viewer may read, with the numbers they may not read flagged.

    The rules are the three modes the model defines, and they live here rather than in a view,
    because a surface that forgets to filter is a leak: the filter is not something a caller
    opts into. Read from the storyteller's side everything is legible; from a player's side, an
    announced roll is legible, their own roll is legible, and a kept roll tells them it happened
    and not what it was.

    A viewer who may not read the situation at all gets nothing -- the caller is expected to have
    refused them already (``situation_service.may_read``), and this returns nothing rather than
    everything if it has not.

    **Two things the door does not cover, and this does.** A nested situation is a door of its
    own: ``include_children`` walks a subtree, so a player reads the rolls of the situations they
    have a part in, not the parent's whole subtree -- asked of *each* situation, because asking it
    once about the parent is a different question. And an announced roll is legible without its
    subject being introduced: a roll is announced *to a table*, which says nothing about whether
    the part it names has been brought on yet. Such a record is returned with ``name_hidden`` set,
    the way a kept roll comes back with ``numbers_hidden``.
    """
    if situation is None or not situation_service.may_read(viewer, situation):
        return []

    storyteller = roles.runs_the_play_layer(viewer)
    viewer_pk = getattr(viewer, "pk", None)
    walked = situation_ids(situation, include_children=include_children)
    readable_ids = (
        set(walked) if storyteller else situation_service.readable_situation_ids(viewer, walked)
    )
    if not readable_ids:
        return []
    # The parts whose names this viewer's cast list is hiding -- one query, and the same rule
    # `cast_for` filters a cast by, asked the other way round. A storyteller hides nothing.
    hidden_characters = situation_service.hidden_character_ids(viewer, readable_ids)

    readable = []
    # ``select_related`` because the page prints both a record's character and who rolled it, and
    # asking per row is how one query becomes twenty. Added with the filter, since this is the
    # loop that reads them.
    records = TestRecord.objects.filter(situation_id__in=sorted(readable_ids)).select_related(
        "character", "rolled_by"
    )
    for record in records:
        if storyteller:
            readable.append(record)
            continue
        public = record.visibility == TestRecord.VISIBILITY_PUBLIC
        mine = bool(viewer_pk) and (
            (record.character_id and record.character.user_id == viewer_pk)
            or record.rolled_by_id == viewer_pk
        )
        if public or (mine and record.visibility != TestRecord.VISIBILITY_GM):
            if record.character_id in hidden_characters:
                # Announced to the table, and still nobody's name yet: the row stands, and the
                # name the same page hides two panels up is not printed here either. A part with
                # no sheet has only the label the narrators typed, which is theirs to announce --
                # and it is the label the roll carries, not a participant this could look up.
                record.name_hidden = True
            readable.append(record)
        elif mine:
            # A roll the storytellers keep. The roller is told it happened and is not shown the
            # number -- the same trade a blind roll makes at a real table, and the reason this is
            # a flag rather than the record being withheld: a roll nobody can see is a roll
            # nobody can be told about either.
            record.numbers_hidden = True
            readable.append(record)
    return readable


def situation_ids(situation: Situation | None, *, include_children: bool = True) -> list[int]:
    """A situation's pk, and the pks of every situation nested inside it.

    The walk is bounded the way ``Situation.chain`` bounds it -- 32 steps, counted in *steps* and
    not in rows -- because the nesting is a tree a caller builds and nothing in the model forbids
    a ring of them.
    """
    if situation is None:
        return []
    if not include_children:
        return [situation.pk]
    children = list(situation.children.all())
    ids = [situation.pk]
    guard = 0
    while children and guard < 32:
        ids.extend(child.pk for child in children)
        children = [grandchild for child in children for grandchild in child.children.all()]
        guard += 1
    return ids


def situation_chain(situation: Situation) -> list[Situation]:
    """The situations a test inside this one happened inside, outermost first."""
    return situation.chain()


def tests_in(situation: Situation, *, include_children: bool = True):
    """Every test recorded in a situation, optionally including the ones nested inside it.

    A read, not a permission: this returns whatever was recorded, including rolls the
    storytellers keep. Ask ``visible_tests`` what a viewer may be shown.
    """
    ids = situation_ids(situation, include_children=include_children)
    if not ids:
        return TestRecord.objects.none()
    return TestRecord.objects.filter(situation_id__in=ids)
