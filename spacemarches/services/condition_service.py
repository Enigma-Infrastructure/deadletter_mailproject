"""The sheet's durable state: one condition at a time, and the one path that moves it.

A character at the table is in exactly one of these at a time -- unscathed, hobbled,
captured, dead -- and it is the coarse state a campaign actually carries between
sessions. The fine-grained state of play (a damage track, what is in a hand, what time it
is inside) belongs to the scenario where it happened; only what outlives the scenario
reaches the sheet, which is why a scenario's wrap comes through here. A wound that heals
in an alley, a favour spent on a corps clinic, time served as someone's prisoner: those
are changes to this block too, and they arrive the same way.

Two rules shape everything below.

**The condition is a slug, the wording is a row.** A sheet stores ``hobbled`` and the
name, description and mechanical note are resolved when it is read, so re-titling a
condition re-titles every sheet carrying it and a sheet never stores a stale sentence.

**Every change here is a state of the record.** Moving a character's condition advances
the sheet's revision and keeps a revision row (see
:mod:`spacemarches.services.sheet_embed_service`), because the document changed and a
timeline reading the history must see every state rather than find one appearing from
nowhere. Where a character has a dossier, the change also leaves an anchor on the
timeline rail; without a dossier there is no rail to leave it on, and the revision is
the record.
"""
from __future__ import annotations

from datetime import date
from typing import Any

from django.db import transaction
from django.utils import timezone

from spacemarches.models import (
    DossierTimelineEvent,
    GeneratedCharacter,
    NarrativeCondition,
)
from spacemarches.services.sheet_embed_service import (
    record_sheet_revision,
    sheet_visibility,
    stamp_sheet_revision,
)
from spacemarches.services.sheet_entry_service import live_document_of, store_document

#: The envelope block holding the durable state. A block, like every other part of the
#: document, so whoever writes it owns only it and the rest of the sheet is untouched.
STATE_BLOCK_KEY = "state"

#: The condition a sheet is in when it says nothing else. Also what a character who was
#: never in a scenario is: unscathed is a state, not the absence of one.
DEFAULT_CONDITION_SLUG = "unscathed"


class ConditionNotAvailable(Exception):
    """The slug is not an active durable condition, so no sheet may be put in it."""


class ConditionNotEditable(Exception):
    """The viewer is neither the sheet's owner nor a storyteller."""


def durable_conditions():
    """The conditions a sheet may hold, worst last."""
    return NarrativeCondition.objects.filter(
        is_active=True, scope=NarrativeCondition.SCOPE_DURABLE
    )


def situational_conditions():
    """The conditions that belong to a scenario, kept here so the rule is legible."""
    return NarrativeCondition.objects.filter(
        is_active=True, scope=NarrativeCondition.SCOPE_SITUATIONAL
    )


def condition_vocabulary() -> dict[str, list[dict[str, Any]]]:
    """Both scopes, for a client that has to offer a choice."""

    def rows(queryset):
        return [
            {
                "slug": condition.slug,
                "name": condition.name,
                "description": condition.description,
                "mechanical_note": condition.mechanical_note,
                "severity": condition.severity,
                "is_terminal": condition.is_terminal,
            }
            for condition in queryset
        ]

    return {
        "durable": rows(durable_conditions()),
        "situational": rows(situational_conditions()),
    }


def resolve_condition(slug: str | None) -> NarrativeCondition | None:
    if not slug:
        return None
    return NarrativeCondition.objects.filter(slug=slug).first()


def character_state(character: GeneratedCharacter) -> dict[str, Any]:
    """The character's durable state, with its wording resolved.

    An unknown slug is reported as itself rather than silently replaced: if a condition
    is renamed out of the vocabulary while a sheet still carries it, that is something a
    reader should see, not something this function should hide.
    """
    block = live_document_of(character).get(STATE_BLOCK_KEY)
    block = block if isinstance(block, dict) else {}
    slug = block.get("condition") or DEFAULT_CONDITION_SLUG
    condition = resolve_condition(slug)
    return {
        "condition": slug,
        "name": condition.name if condition else slug,
        "description": condition.description if condition else "",
        "mechanical_note": condition.mechanical_note if condition else "",
        "is_terminal": bool(condition.is_terminal) if condition else False,
        "is_known": condition is not None,
        "is_default": slug == DEFAULT_CONDITION_SLUG,
        "since": block.get("since", ""),
        "instance": block.get("instance", ""),
        "note": block.get("note", ""),
        "reason": block.get("reason", ""),
        "updated_at": block.get("updatedAt", ""),
    }


def can_set_condition(character: GeneratedCharacter, request, viewer) -> bool:
    """Owner or storyteller. Same rule as the rest of a sheet's writes."""
    if viewer is None or not getattr(viewer, "is_authenticated", False):
        return False
    if getattr(viewer, "is_st", False):
        return True
    return bool(sheet_visibility(character, request, viewer)["is_owner"])


def set_condition(
    character: GeneratedCharacter,
    slug: str,
    *,
    actor,
    request=None,
    since: str = "",
    note: str = "",
    instance: str = "",
    reason: str = "",
    occurred_on: date | None = None,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Move a character into a durable condition. Returns ``(state, changes)``.

    The change is one document write: the state block, the record's markers, a revision
    row, and -- when there is a dossier to hang it on -- an anchor. All of it in one
    transaction, so a refusal changes nothing at all and a failure cannot leave a
    revision describing a state the sheet never reached.

    ``since`` and ``occurred_on`` are the *authored* times: an in-fiction date the
    storyteller or player states, because characters here are written at points all over
    a timeline and no shared clock exists to stamp them with. ``occurred_on`` is only
    used for ordering an anchor that has a dossier; the state block keeps the authored
    ``since`` as written.

    A condition that is already current is left alone, and leaves no anchor: a wrap that
    resolves a scenario the character came through unscathed should not fill the rail
    with notices that nothing happened.
    """
    if not can_set_condition(character, request, actor):
        raise ConditionNotEditable("Only the sheet's owner or a storyteller can set it.")

    condition = NarrativeCondition.objects.filter(slug=slug, is_active=True).first()
    if condition is None:
        raise ConditionNotAvailable(f"Unknown condition: {slug}")
    if condition.scope != NarrativeCondition.SCOPE_DURABLE:
        # A chase ends with the chase. It belongs to the scenario that contains it, and a
        # sheet that could hold one would hold a snapshot of a scene as a permanent fact.
        raise ConditionNotAvailable(
            f"'{condition.name}' is a situational condition and belongs to a scenario."
        )

    before = live_document_of(character)
    previous_block = before.get(STATE_BLOCK_KEY)
    previous_block = previous_block if isinstance(previous_block, dict) else {}
    previous_slug = previous_block.get("condition") or DEFAULT_CONDITION_SLUG

    block: dict[str, Any] = {"condition": condition.slug}
    for key, value in (
        ("since", since),
        ("instance", instance),
        ("note", note),
        ("reason", reason),
    ):
        if value:
            block[key] = value
        elif previous_slug == condition.slug and previous_block.get(key):
            # Re-stating a condition without new detail is not a reason to erase what
            # the state already knew about itself.
            block[key] = previous_block[key]
    block["updatedAt"] = timezone.now().isoformat()

    stored = {**before, STATE_BLOCK_KEY: block}
    stored.update(stamp_sheet_revision(before, character))

    with transaction.atomic():
        # Rows, not `raw_data` (D72): the frozen copy is an insurance copy, and a condition that
        # only reached it would be a condition the sheet itself cannot read back.
        store_document(character, stored)
        # The character's own timestamp is activity on a page, which is not the sheet's business.
        character.save(update_fields=["updated_at"])
        changes = record_sheet_revision(character, before, stored, actor=actor)
        if character.dossier_id and previous_slug != condition.slug:
            _record_anchor(
                character,
                condition,
                previous_slug=previous_slug,
                note=note,
                reason=reason,
                occurred_on=occurred_on,
                # The state this change produced, so the rail reads the anchor against the change
                # report that came with it rather than listing the two as unrelated events. The
                # same join a note written in the console gets -- the two rows are one act.
                revision=stored.get("revision"),
            )

    return character_state(character), changes


def _record_anchor(
    character: GeneratedCharacter,
    condition: NarrativeCondition,
    *,
    previous_slug: str,
    note: str,
    reason: str,
    occurred_on: date | None,
    revision: int | None = None,
) -> DossierTimelineEvent:
    """Leave the change on the timeline rail, in the vocabulary's own words."""
    was = resolve_condition(previous_slug)
    was_name = was.name if was else previous_slug
    body_parts = [part for part in (reason, note) if part]
    if was_name != condition.name:
        body_parts.insert(0, f"{was_name} -> {condition.name}")
    # A node that names the state this change produced is what that save *meant*, and the
    # vocabulary has one kind for it. Written as a plain event, the rail attached an "event" to
    # the save as its note -- two kinds for one act, and the one row a reader can follow no
    # longer matched the words beside it.
    return DossierTimelineEvent.objects.create(
        dossier=character.dossier,
        character=character,
        kind=(
            DossierTimelineEvent.KIND_NOTE
            if revision is not None
            else DossierTimelineEvent.KIND_EVENT
        ),
        title=f"Condition: {condition.name}",
        body="\n\n".join(body_parts),
        occurred_on=occurred_on,
        revision=revision,
    )
