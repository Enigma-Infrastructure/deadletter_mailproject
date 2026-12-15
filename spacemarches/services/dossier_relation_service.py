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

# D86: only the two tiers that need no extra input can be given a seal on the add form.
# rep needs a network and a score; secret needs a plaintext answer to hash. Both are a
# different slice. The service still accepts the whole vocabulary (unknown -> none).
SEAL_CHOICES = [
    (DossierRelation.CLEARANCE_NONE, "Open (anyone who can read this record)"),
    (
        DossierRelation.CLEARANCE_ST_ONLY,
        # D87: the target is no longer blind to a sealed link -- it is shown a tag, and this label
        # has to say what it does rather than what D86 made it do.
        "Storyteller only (the record it points at sees an anonymous tag)",
    ),
]


def may_edit_relations(dossier, viewer) -> bool:
    """The record's owner, or the play layer, may change its links."""
    if viewer is None or not getattr(viewer, "is_authenticated", False):
        return False
    if dossier.user_id == viewer.pk:
        return True
    from spacemarches.services import roles

    return roles.runs_the_play_layer(viewer)


def _link_visible_to(rel, viewer) -> bool:
    """D81's reading rule, stated once so the row list and the count cannot drift: a sealed
    link is shown to the source's owner and the play layer, and to nobody else."""
    return (
        rel.clearance_kind == DossierRelation.CLEARANCE_NONE
        or may_edit_relations(rel.source, viewer)
    )


def _link_render_kind(rel, dossier, viewer) -> str:
    """D87: the reading rule, stated once, with three outcomes instead of two.

    visible    -- D81's rule holds: the link is open, or the viewer may edit the source record.
    anonymous  -- the link is sealed and the viewer may edit *this* record, the end it points at:
                  they are told something is there and nothing about what.
    hidden     -- everybody else, including a stranger reading this record's own page.

    Scoped to the record's own owner rather than to every reader of the page: a stranger learning
    that a sealed claim exists would make it public the moment two records are readable. Stated
    here rather than in the template so the row list and the count cannot answer differently.
    """
    if _link_visible_to(rel, viewer):
        return "visible"
    if rel.target_id == dossier.pk and may_edit_relations(dossier, viewer):
        return "anonymous"
    return "hidden"


def relations_for(dossier, request, viewer) -> list[dict]:
    """Renderable rows for the hub. Source gates the link; each target gates its own name."""
    rows = (
        DossierRelation.objects.filter(Q(source=dossier) | Q(target=dossier))
        .select_related("source", "target")
        .order_by("kind", "id")
    )
    items = []
    for rel in rows:
        render_kind = _link_render_kind(rel, dossier, viewer)
        if render_kind == "hidden":
            continue
        if render_kind == "anonymous":
            # D87: presence and nothing else -- no name, no kind, no URL, no control, so the tag
            # cannot be read backwards to the record behind the seal.
            items.append(
                {
                    "relation": rel,
                    "anonymous": True,
                    "outgoing": False,
                    "kind_label": "",
                    "readable": False,
                    "other_name": "",
                    "other_url": "",
                    "may_remove": False,
                }
            )
            continue
        outgoing = rel.source_id == dossier.pk
        other = rel.target if outgoing else rel.source
        readable = protection_state(other, request, viewer=viewer)["unlocked"]
        items.append(
            {
                "relation": rel,
                "anonymous": False,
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


def hidden_relation_count(dossier, viewer) -> int:
    """D86, narrowed by D87: links on this record that this reader gets nothing for at all.

    The hub's empty line has to distinguish 'there are no links' from 'there are links you
    cannot see', or a sealed claim makes the target's page state a falsehood. D87 leaves the
    count meaning strictly 'hidden': a link the target's owner is shown a tag for is not one of
    these, and counting it would make the line claim invisibility on a page that shows a tag.
    Same helper as relations_for, through the same statement, so the two cannot disagree.
    """
    rows = DossierRelation.objects.filter(Q(source=dossier) | Q(target=dossier))
    return sum(1 for rel in rows if _link_render_kind(rel, dossier, viewer) == "hidden")


def relation_targets_for(dossier, request, viewer) -> list[CharacterDossier]:
    """Candidates for the add form: only dossiers this reader may actually name."""
    rows = CharacterDossier.objects.exclude(pk=dossier.pk).order_by("character_name")[:100]
    return [row for row in rows if protection_state(row, request, viewer=viewer)["unlocked"]]


def add_relation(*, source, target, kind="", clearance_kind="", user=None) -> DossierRelation:
    """One plain link by default; a duplicate of the same triple is refused, not merged.

    D86: the seal is written at birth, because a link has no re-seal path. An unknown value
    falls back to open, exactly as an unknown kind falls back to related_to.
    """
    if source.pk == target.pk:
        raise ValueError("A record cannot relate to itself.")
    kind = kind if kind in dict(DossierRelation.KIND_CHOICES) else DossierRelation.KIND_RELATED_TO
    clearance_kind = (
        clearance_kind
        if clearance_kind in dict(DossierRelation.CLEARANCE_CHOICES)
        else DossierRelation.CLEARANCE_NONE
    )
    if DossierRelation.objects.filter(source=source, target=target, kind=kind).exists():
        raise ValueError("That link already exists.")
    return DossierRelation.objects.create(
        source=source,
        target=target,
        kind=kind,
        clearance_kind=clearance_kind,
        created_by=user,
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
