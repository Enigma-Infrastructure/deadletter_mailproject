"""Wrapping a situation: the commit that closes a narrative.

`sheet-lifecycle-model.md` settles what this is, and the rule is short: **a wrap is a commit, not a
special write**. Each participant's durable outcome goes to that character's sheet through the
normal accepted save -- so it becomes a revision with its own change report -- and the meaning of
the scenario becomes anchors, rows on each participant's rail. One write path for sheets, one
meaning layer for anchors. Nothing here invents a second one.

That is why this module is small: it decides *when* the two existing writes happen, and what it
refuses. The sheet write is `condition_service.set_condition` (which already owns the durable-state
block, the revision and the condition's own anchor), and the anchors are `DossierTimelineEvent`
rows. What this adds is the act: the status stops being a label nobody sets, and closing a scene
leaves each character with a line that says what the scene was.

Three rules it keeps, each of them from somewhere already written down:

* **Validation first, then one transaction.** Every outcome is checked before anything is applied,
  so a wrap with one bad row in it writes nothing at all -- the same discipline the roller uses when
  it refuses a roll it cannot resolve honestly.
* **A wrap that changed nothing writes nothing.** A participant who came through unscathed gets no
  condition, no revision and no notice: "unscathed" is a state, not the absence of one, and
  `condition_service` already refuses to re-state it. The *scenario* anchor is different and is
  written anyway, because the scene happened and being in it is a fact about the character.
* **Wrapping is not deletion.** Nothing is removed or hidden; the status moves and the situation
  stays readable, which is what its own model docstring asks for.

Which kind of node the scenario's meaning is written as (`KIND_DEBRIEF`) is a judgement recorded
here rather than a decision the model forces: the vocabulary is a `CharField` with choices and "more
kinds are expected", and a debrief is what a closed scene is on a character's rail. If the table
prefers a throughline -- the same thread running across scenarios -- that is one line's change.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Any, Iterable, Sequence

from django.db import transaction

from spacemarches.models import (
    DossierTimelineEvent,
    NarrativeCondition,
    Situation,
    SituationParticipant,
)
from spacemarches.services import roles
from spacemarches.services.condition_service import set_condition


class WrapNotPermitted(Exception):
    """The viewer does not run the play layer, so they cannot close a situation."""


class WrapRefused(Exception):
    """The wrap could not be made honestly, so nothing was written."""


@dataclass(frozen=True)
class ParticipantOutcome:
    """What a scenario left with one participant.

    A condition slug is the durable outcome; leaving it empty means the participant's sheet is not
    touched. ``note``/``reason``/``since`` are the same authored detail `condition_service` takes,
    and they are what the anchor's body is built from.
    """

    participant: SituationParticipant
    condition: str = ""
    note: str = ""
    reason: str = ""
    since: str = ""


def wrap_situation(
    situation: Situation,
    *,
    actor,
    request=None,
    outcomes: Iterable[ParticipantOutcome] = (),
    summary: str = "",
    occurred_on: date | None = None,
) -> dict[str, Any]:
    """Close ``situation``: commit each participant's outcome, then record what the scene was.

    Returns a report of what was written -- ``conditions`` (one per participant whose sheet moved),
    ``anchors`` (the scenario's meaning, one per participant with a dossier) and ``committed``
    (whether any sheet was actually written to). Refuses, writing nothing, when the viewer does not
    run the play layer, when the situation is already wrapped, when a participant is not in this
    situation, when an extra is given a durable outcome (they have no sheet to commit to), or when
    a condition is not an active durable one.
    """
    if not roles.runs_the_play_layer(actor):
        raise WrapNotPermitted("Only a storyteller can close a situation.")
    if situation.is_wrapped:
        raise WrapRefused("This situation is already wrapped.")

    prepared: list[tuple[SituationParticipant, str, ParticipantOutcome]] = []
    stated: set[int] = set()
    for outcome in list(outcomes or []):
        if not outcome.condition:
            continue
        participant = _participant_in(situation, outcome.participant)
        if participant is None:
            raise WrapRefused("That participant is not in this situation.")
        if participant.pk in stated:
            # A wrap commits once per participant. Applied twice it would leave a second state
            # whose only content is a moved timestamp -- a save that says nothing happened,
            # written because the caller said the same thing twice.
            raise WrapRefused(
                f"{participant.label} has two outcomes; a wrap commits once per participant."
            )
        stated.add(participant.pk)
        if participant.character_id is None:
            # An extra is a name, not a record. There is no sheet for a condition to land on, so
            # saying one happened would be inventing a write.
            raise WrapRefused(
                f"{participant.label} has no sheet, so no outcome can be committed to them."
            )
        condition = NarrativeCondition.objects.filter(slug=outcome.condition, is_active=True).first()
        if condition is None:
            raise WrapRefused(f"Unknown condition: {outcome.condition}")
        if condition.scope != NarrativeCondition.SCOPE_DURABLE:
            # The same rule the sheet has: a chase ends with the chase.
            raise WrapRefused(
                f"'{condition.name}' belongs to a scenario and cannot be committed to a sheet."
            )
        prepared.append((participant, condition.slug, outcome))

    conditions: list[dict[str, Any]] = []
    with transaction.atomic():
        # Re-read under a lock, so two storytellers closing the same scene at once cannot both
        # commit it: the second waits, sees the status and refuses. The earlier check above is the
        # cheap refusal; this one is the authoritative one. SQLite ignores the lock and the
        # production database does not, which is where it matters.
        if Situation.objects.select_for_update().get(pk=situation.pk).is_wrapped:
            raise WrapRefused("This situation is already wrapped.")

        for participant, slug, outcome in prepared:
            state, changes = set_condition(
                participant.character,
                slug,
                actor=actor,
                request=request,
                since=outcome.since,
                note=outcome.note,
                reason=outcome.reason,
                occurred_on=occurred_on,
            )
            conditions.append(
                {
                    "participant": participant,
                    "character": participant.character,
                    "condition": slug,
                    "state": state,
                    "changes": changes,
                }
            )

        anchors = _record_scenario_anchors(
            situation, summary=summary, occurred_on=occurred_on
        )
        situation.status = Situation.STATUS_WRAPPED
        situation.save(update_fields=["status", "updated_at"])

    return {
        "situation": situation,
        "conditions": conditions,
        "anchors": anchors,
        "committed": bool(conditions),
    }


def _participant_in(
    situation: Situation, participant: SituationParticipant | int | None
) -> SituationParticipant | None:
    """The participant, if they really are in this situation.

    Re-read from the situation rather than trusted from the caller: a form posts a pk, and a row
    from another scene would otherwise commit somebody else's outcome here.
    """
    if participant is None:
        return None
    pk = getattr(participant, "pk", participant)
    if not pk:
        return None
    return situation.participants.filter(pk=pk).first()


def _record_scenario_anchors(
    situation: Situation, *, summary: str, occurred_on: date | None
) -> list[DossierTimelineEvent]:
    """The scene's meaning, on every participant's rail.

    One row per participant who has a dossier, because an anchor is a character's line and the same
    scene is a different line for each of them. The body names the cast, so a reader who was not at
    the table can see who was. Written with no revision marker: it is the *scene's* meaning, not a
    save, and a save's own line is what carries the commit (see `wrap_situation`).
    """
    cast = [part.label for part in situation.participants.all() if part.label]
    body_parts = [summary.strip()] if summary.strip() else []
    if cast:
        body_parts.append("Cast: " + ", ".join(cast))
    body = "\n\n".join(body_parts)
    title = situation.title.strip() or f"{situation.get_kind_display()} (untitled)"

    anchors: list[DossierTimelineEvent] = []
    for part in situation.participants.select_related("character").all():
        character = part.character
        if character is None or character.dossier_id is None:
            # No dossier, no rail to leave a line on; the revision remains the record.
            continue
        anchors.append(
            DossierTimelineEvent.objects.create(
                dossier=character.dossier,
                character=character,
                kind=DossierTimelineEvent.KIND_DEBRIEF,
                title=title,
                body=body,
                occurred_on=occurred_on,
            )
        )
    return anchors
