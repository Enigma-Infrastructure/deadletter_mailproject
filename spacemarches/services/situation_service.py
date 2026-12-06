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

from django.db.models import Q

from spacemarches.models import GeneratedCharacter, Situation, SituationParticipant
from spacemarches.services import roles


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


def may_read(viewer, situation: Situation | None) -> bool:
    """Whether this viewer may open a situation at all.

    A situation is not owned, so this is not ownership. Storytellers and admins read every one;
    a player reads the scene they are in and nothing else, and "they" means a character they own,
    because that is who a player is at the table. Everyone else is refused -- the situation
    answers 404 rather than 403, since a section a reader has no part in is not a door being held
    shut, and a refusal that admits there is something here is itself a disclosure.

    Asked of one situation here and of a whole subtree in ``readable_situation_ids``, which is
    where the answer is spelled out -- one expression, because two answers to one access question
    is how a page and the list beside it start to disagree.
    """
    if situation is None:
        return False
    return situation.pk in readable_situation_ids(viewer, [situation.pk])


def readable_situation_ids(viewer, situation_ids) -> set[int]:
    """Which of these situations this viewer has a part in, in one query.

    The bulk form of ``may_read``, and the reason it exists: the roll filter walks a situation's
    subtree, and asking the question once about the parent is not the same question as asking it
    about each situation it draws from. A caller that walks must ask per situation; doing that one
    query at a time is how a bound turns into an N+1.
    """
    ids = {int(pk) for pk in situation_ids if pk is not None}
    if not ids:
        return set()
    if roles.runs_the_play_layer(viewer):
        return ids
    if not getattr(viewer, "is_authenticated", False):
        return set()
    return set(
        SituationParticipant.objects.filter(
            situation_id__in=ids, character__user=viewer
        ).values_list("situation_id", flat=True)
    )


def _visible_parts_q(viewer) -> Q:
    """"A part this viewer may see", as one expression.

    Two callers ask it about different things -- ``cast_for`` about one situation's cast,
    ``visible_character_ids`` about every character in a subtree -- and a second copy of it is how
    a page and the list beside it start to disagree about who is on it.
    """
    return Q(character__user=viewer) | Q(revealed=True)


def hidden_character_ids(viewer, situation_ids) -> set[int]:
    """The characters in these situations whose names this viewer's cast list is hiding.

    The bulk form of ``cast_for``'s filter, asked the other way round, for a caller holding records
    that name a character: a roll is legible because it was announced, which says nothing about
    whether the part it names has been brought on yet. A storyteller hides nothing, so this is
    empty for them.

    **Only a part that is there and unrevealed counts.** A character whose participant row was
    removed is in neither half of the answer, because the cast list is not a history: the tests
    they rolled happened, and the row that said they were in the scene is what went
    (``remove_participant``). Asking "may this viewer see the character" instead would have taken
    the name off those rolls as well, which is the opposite of that promise.
    """
    ids = {int(pk) for pk in situation_ids if pk is not None}
    if not ids or roles.runs_the_play_layer(viewer):
        return set()
    hidden = (
        SituationParticipant.objects.filter(situation_id__in=ids, character__isnull=False)
        .exclude(_visible_parts_q(viewer))
        .values_list("character_id", flat=True)
    )
    return set(hidden)


def readable_situations(viewer, queryset=None):
    """The situations this viewer may read, as a queryset they can still order and annotate."""
    situations = Situation.objects.all() if queryset is None else queryset
    if roles.runs_the_play_layer(viewer):
        return situations
    if not getattr(viewer, "is_authenticated", False):
        return situations.none()
    # ``distinct`` because a character can only be in a situation once, but a *player* can have
    # more than one character in it, and the join would then return the situation twice.
    return situations.filter(participants__character__user=viewer).distinct()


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


# --- what a viewer is shown

def cast_for(viewer, situation: Situation):
    """The parts of a situation this viewer may see.

    Storytellers see the whole cast; everyone else sees their own part and the parts that have
    been revealed. This lives here rather than in the view for the same reason the roll filter
    does: a surface that forgets to filter is a leak, and the way that happens is by making the
    filter something a caller opts into.
    """
    queryset = situation.participants.select_related("character", "character__dossier")
    if roles.runs_the_play_layer(viewer):
        return queryset
    # A row with no character can never be "mine": an extra is the narrators' to bring on.
    return queryset.filter(_visible_parts_q(viewer))


def set_revealed(participant: SituationParticipant, revealed: bool = True) -> SituationParticipant:
    """Show a part to the table, or hide it again.

    The write path for the one field a player's own page reads: revealing is a decision about
    what everyone else is shown, so it is a small deliberate act rather than a form detail that
    came along with something else. Who revealed it, and when, is the kind of thing the timeline
    will want and this does not invent.
    """
    if participant.revealed == revealed:
        return participant
    participant.revealed = revealed
    participant.save(update_fields=["revealed"])
    return participant
