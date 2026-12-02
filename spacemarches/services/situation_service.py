"""The cast list of a situation: who is in it, and what the situation calls them.

A character and an extra are the same kind of row here. The difference between them is only
whether the row has a sheet behind it, and the play layer does not care: a test rolled by an
NPC and a test rolled by a player's character are the same record, resolved by the same rules.
What the situation needs from a participant is a name to put on the row -- from the sheet when
there is one, from the caller when there is not.

Nothing here writes a test and nothing here rolls. It answers "who is in this scene", which is
the question the roller, the turn tracker and the wrap all ask first.
"""

from typing import Any

from spacemarches.models import GeneratedCharacter, Situation, SituationParticipant


class ParticipantNeedsAName(ValueError):
    """Raised when a row would be added that the situation has nothing to call.

    An extra has no sheet to borrow a name from, so a caller that adds one without a name is
    building a cast list with a blank line in it. Refused rather than filled in.
    """


def add_participant(
    situation: Situation,
    *,
    character: GeneratedCharacter | None = None,
    label: str = "",
    role: str = "",
) -> SituationParticipant:
    """Put someone in a situation, and hand back the row that puts them there.

    Adding a character who is already in the situation is not an error and does not duplicate
    them: it returns the row that is already there, so a caller can add a whole party without
    first asking who is in it. Extras are appended, because a blank sheet and a named stranger
    are both just a row, and two of them are two rows.
    """
    if character is not None:
        existing = situation.participants.filter(character=character).first()
        if existing is not None:
            return existing

    name = str(label or "").strip()
    if not name and character is not None:
        name = str(character.character_name or "").strip()
    if not name:
        raise ParticipantNeedsAName(
            "A participant needs a name; an extra has no sheet to borrow one from."
        )

    return SituationParticipant.objects.create(
        situation=situation,
        character=character,
        label=name[:200],
        role=str(role or "").strip()[:120],
        order=_next_order(situation),
    )


def characters_in(situation: Situation) -> list[GeneratedCharacter]:
    """Just the sheets, for the parts of play that need numbers rather than names."""
    return [
        participant.character
        for participant in participants_in(situation)
        if participant.character_id is not None
    ]


def participants_in(situation: Situation) -> list[SituationParticipant]:
    """The cast list, in the order they joined or were placed."""
    return list(situation.participants.select_related("character").all())


def remove_participant(participant: SituationParticipant) -> None:
    """Take someone out of a situation.

    The situation keeps the tests they rolled: those happened, and a cast list is not a
    history. What goes is the row that said they were there.
    """
    participant.delete()


def _next_order(situation: Situation) -> int:
    last = (
        situation.participants.order_by("-order").values_list("order", flat=True).first()
    )
    return int(last or 0) + 1


def participant_details(participant: SituationParticipant) -> dict[str, Any]:
    """One participant as a plain dict, for the callers that render or serialize them.

    Carries the row's own ``label`` rather than the character's current name: a surface that
    shows a scene should show it in the scene's words.
    """
    character = participant.character
    return {
        "id": participant.pk,
        "label": participant.label,
        "role": participant.role,
        "order": participant.order,
        "character_id": participant.character_id,
        "character_name": character.character_name if character is not None else "",
        "has_sheet": participant.character_id is not None,
    }
