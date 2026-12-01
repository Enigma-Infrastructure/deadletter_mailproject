"""Server-authorized sheet payloads for the embedded MeshNet sheet.

MeshNet is being narrowed from "the whole app" to one component inside a dossier:
a ``<div id="meshnet-sheet">`` that renders a single sheet and nothing else — no
HashRouter navigation, no roster, no save slots. That component is only allowed to
read what this module hands it, and this module is written on the same rule as the
bucket: **Django decides, the client renders.**

What a viewer may receive:

* the sheet's public ``summary`` (never ``raw_data`` unless they own the sheet),
* the secret overlays they actually cleared, merged onto that summary,
* sealed overlays as stubs only — no label, no payload, just the public puzzle
  prompt and the requirement. The label of a hidden sub-sheet is itself a spoiler.
"""
from __future__ import annotations

from typing import Any

from spacemarches.models import GeneratedCharacter
from spacemarches.services.clearance_service import (
    character_overlays_payload,
    merge_overlay_payload,
)
from spacemarches.services.protection_service import protection_state


class SheetNotVisible(Exception):
    """The viewer is not entitled to this sheet at all (caller should 404)."""


def sheet_visibility(character: GeneratedCharacter, request, viewer) -> dict[str, Any]:
    """Whether ``viewer`` may read this sheet, mirroring the publication rules.

    Unclaimed records never appear on shared surfaces; draft or non-public sheets
    are owner-only; ``st_only`` sheets are for Storytellers and the owner.
    """
    is_owner = bool(
        viewer is not None
        and getattr(viewer, "is_authenticated", False)
        and character.user_id is not None
        and character.user_id == viewer.pk
    )
    if character.user_id is None:
        raise SheetNotVisible("Unclaimed records stay private.")
    if not character.public_view and not is_owner:
        raise SheetNotVisible("Sheet is private.")
    if character.status != GeneratedCharacter.STATUS_COMPLETED and not is_owner:
        raise SheetNotVisible("Sheet is not published.")
    protection = protection_state(character, request, viewer=viewer)
    if protection["locked"] and not is_owner:
        raise SheetNotVisible(protection["reason"] or "Sheet is sealed.")
    return {"is_owner": is_owner, "protection": protection}


def sheet_embed_payload(character: GeneratedCharacter, request, viewer) -> dict[str, Any]:
    """The complete, viewer-specific payload for the embedded sheet.

    Returns ``{sheet, overlays, locked_overlays, merged, clearance, sources}``.
    Raises :class:`SheetNotVisible` when the viewer has no claim on the sheet at
    all, so callers can 404 rather than leak its existence.
    """
    visibility = sheet_visibility(character, request, viewer)
    is_owner = visibility["is_owner"]

    summary = character.summary if isinstance(character.summary, dict) else {}
    sheet: dict[str, Any] = {
        "id": character.pk,
        "character_name": character.character_name,
        "source_system": character.source_system,
        "source_label": character.get_source_system_display(),
        "status": character.status,
        "summary": summary,
        "dossier_id": character.dossier_id,
        "updated_at": character.updated_at.isoformat(),
    }
    # raw_data is the editable sheet state. It is a MeshNet concern, so only the
    # sheet's owner receives it; viewers get the server-rendered summary plus
    # whatever overlays they cleared.
    if is_owner:
        sheet["raw_data"] = character.raw_data if isinstance(character.raw_data, dict) else {}

    overlays = character_overlays_payload(character, request, viewer)["overlays"]
    cleared = [o for o in overlays if not o.get("locked")]
    sealed = [o for o in overlays if o.get("locked")]

    merged = merge_overlay_payload(summary, cleared)

    return {
        "sheet": sheet,
        "overlays": overlays,
        "cleared_overlays": cleared,
        "locked_overlays": sealed,
        "merged": merged,
        "clearance": {
            "is_owner": is_owner,
            "protection": visibility["protection"]["protection"],
            "locked": visibility["protection"]["locked"],
            "editable": is_owner,
        },
        "sources": {
            "overlays_applied": merged.get("secret_overlays_applied", []),
        },
    }
