"""D81: typed links between records, and who is allowed to see the other end.

A relation is not a bare join table: it inherits ClearanceGated, and the record whose
hub is being read decides the gate. The far end's name is only shown when the reader
may read that record too, so a link can never publish a sealed dossier's title.
"""

from django.db.models import Q
from django.urls import reverse

from spacemarches.models import CharacterDossier, DossierRelation
from spacemarches.services.protection_service import protection_state

KIND_CHOICES = DossierRelation.KIND_CHOICES


def may_edit_relations(dossier, viewer) -> bool:
    """The record's owner, or the play layer, may change its links."""
    if viewer is None or not getattr(viewer, "is_authenticated", False):
        return False
    if dossier.user_id == viewer.pk:
        return True
    from spacemarches.services import roles

    return roles.runs_the_play_layer(viewer)


def relations_for(dossier, request, viewer) -> list[dict]:
    """Renderable rows for the hub. Source gates the link; each target gates its own name."""
    rows = (
        DossierRelation.objects.filter(Q(source=dossier) | Q(target=dossier))
        .select_related("source", "target")
        .order_by("kind", "id")
    )
    items = []
    for rel in rows:
        if (
            rel.clearance_kind != DossierRelation.CLEARANCE_NONE
            and not may_edit_relations(rel.source, viewer)
        ):
            continue
        outgoing = rel.source_id == dossier.pk
        other = rel.target if outgoing else rel.source
        readable = protection_state(other, request, viewer=viewer)["unlocked"]
        items.append(
            {
                "relation": rel,
                "outgoing": outgoing,
                "kind_label": rel.get_kind_display(),
                "readable": readable,
                "other_name": other.character_name if readable else "a record you cannot read",
                "other_url": (
                    reverse("spacemarches:dossier_hub", kwargs={"slug": other.slug})
                    if readable
                    else ""
                ),
                # D85: the linking record's owner owns the link, so the control is offered per row
                # rather than once per page -- and never to the end it merely points at.
                "may_remove": may_edit_relations(rel.source, viewer),
            }
        )
    return items


def relation_targets_for(dossier, request, viewer) -> list[CharacterDossier]:
    """Candidates for the add form: only dossiers this reader may actually name."""
    rows = CharacterDossier.objects.exclude(pk=dossier.pk).order_by("character_name")[:100]
    return [row for row in rows if protection_state(row, request, viewer=viewer)["unlocked"]]


def add_relation(*, source, target, kind="", user=None) -> DossierRelation:
    """One plain link by default; a duplicate of the same triple is refused, not merged."""
    if source.pk == target.pk:
        raise ValueError("A record cannot relate to itself.")
    kind = kind if kind in dict(DossierRelation.KIND_CHOICES) else DossierRelation.KIND_RELATED_TO
    if DossierRelation.objects.filter(source=source, target=target, kind=kind).exists():
        raise ValueError("That link already exists.")
    return DossierRelation.objects.create(
        source=source, target=target, kind=kind, created_by=user
    )


def remove_relation(*, dossier, relation, viewer) -> None:
    """D85: the *linking* record's owner, or the play layer. A link is a claim the source authored,
    so the end it points at may not delete it -- their remedy is the link's clearance, the record's
    protection, or the play layer."""
    if not may_edit_relations(relation.source, viewer):
        raise PermissionError("Only the linking record's owner or the play layer may remove a link.")
    if relation.source_id != dossier.pk and relation.target_id != dossier.pk:
        raise ValueError("That link does not belong to this record.")
    relation.delete()
