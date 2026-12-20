"""Cloud persistence, summary extraction, Dossier linking, and sheet export for generated EP2E characters."""
from __future__ import annotations

import copy
import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Any

from django.db import transaction
from django.utils import timezone
from django.urls import reverse
from django.utils.html import escape
from django.utils.text import slugify

from spacemarches.models import CharacterDossier, EclipsePhaseCensus, Ep2Entry, GeneratedCharacter
from spacemarches.services.dossier_service import (
    ensure_dossier_for_character,
    sync_dossier_ownership,
    unique_dossier_slug,
)
from spacemarches.services.point_buy_config_service import config_for

MESHNET_DESIGNS_PATH = Path(__file__).resolve().parent.parent / "fixtures" / "meshnet-pack-designs.json"


@lru_cache(maxsize=1)
def _load_meshnet_design_lookup() -> dict[str, dict[str, Any]]:
    """Index MeshNet pack design rows by key and uid for label/skillPack resolution."""
    lookup: dict[str, dict[str, Any]] = {}
    if not MESHNET_DESIGNS_PATH.exists():
        return lookup
    try:
        rows = json.loads(MESHNET_DESIGNS_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return lookup
    if not isinstance(rows, list):
        return lookup
    for row in rows:
        if not isinstance(row, dict):
            continue
        key = str(row.get("key") or "").strip()
        if not key:
            continue
        lookup[key] = row
    return lookup


def get_sheet_skill_pack_choices() -> dict[str, list[dict[str, str]]]:
    """Return official EP2e skillPack options grouped by background/career/interest/faction."""
    grouped: dict[str, list[dict[str, str]]] = {
        "background": [],
        "career": [],
        "interest": [],
        "faction": [],
    }
    seen: dict[str, set[str]] = {k: set() for k in grouped}

    # Prefer seeded Ep2Entry rows if available
    db_rows = Ep2Entry.objects.filter(category=Ep2Entry.CATEGORY_SKILL_PACK).select_related("design_pack")
    for entry in db_rows:
        sys_data = entry.system if isinstance(entry.system, dict) else {}
        slot = str(sys_data.get("skillPackType") or "").strip().lower()
        eid = str(entry.entry_id or "").strip()
        key = eid.rsplit(":", 1)[-1].strip() if ":" in eid else eid
        pack_slug = entry.design_pack.slug if entry.design_pack_id and entry.design_pack else (entry.pack or "ep-crb")
        if slot in grouped and key and entry.name not in seen[slot]:
            seen[slot].add(entry.name)
            grouped[slot].append(
                {
                    "key": key,
                    "name": entry.name,
                    "pack": pack_slug,
                    "uid": f"skillPack:{pack_slug}:{key}",
                }
            )

    # Supplement / fallback from meshnet-pack-designs.json so unseeded or test DBs work cleanly
    for row in _load_meshnet_design_lookup().values():
        if row.get("design_type") != "skillPack":
            continue
        sys_data = row.get("system") if isinstance(row.get("system"), dict) else {}
        slot = str(sys_data.get("skillPackType") or "").strip().lower()
        key = str(row.get("key") or "").strip()
        name = _unwrap_tagged_text(row.get("name"))
        pack_slug = str(row.get("pack") or "ep-crb").strip()
        if slot in grouped and key and name and name not in seen[slot]:
            seen[slot].add(name)
            grouped[slot].append(
                {
                    "key": key,
                    "name": name,
                    "pack": pack_slug,
                    "uid": f"skillPack:{pack_slug}:{key}",
                }
            )

    for slot in grouped:
        grouped[slot].sort(key=lambda item: item["name"].lower())
    return grouped

EP2_ENTRIES_PATH = Path(__file__).resolve().parent.parent / "fixtures" / "ep2_entries.json"

APTITUDE_TEMPLATES: list[dict[str, Any]] = [
    {"key": "actioneer", "name": "Actioneer", "aptitudes": {"cog": 10, "int": 15, "ref": 20, "sav": 10, "som": 20, "wil": 15}},
    {"key": "extrovert", "name": "Extrovert", "aptitudes": {"cog": 10, "int": 20, "ref": 15, "sav": 20, "som": 15, "wil": 10}},
    {"key": "facilitator", "name": "Facilitator", "aptitudes": {"cog": 15, "int": 15, "ref": 10, "sav": 20, "som": 10, "wil": 20}},
    {"key": "factotum", "name": "Factotum", "aptitudes": {"cog": 15, "int": 15, "ref": 15, "sav": 15, "som": 15, "wil": 15}},
    {"key": "inquirer", "name": "Inquirer", "aptitudes": {"cog": 20, "int": 20, "ref": 10, "sav": 15, "som": 10, "wil": 15}},
    {"key": "survivor", "name": "Survivor", "aptitudes": {"cog": 15, "int": 10, "ref": 15, "sav": 10, "som": 20, "wil": 20}},
    {"key": "thrillSeeker", "name": "Thrill Seeker", "aptitudes": {"cog": 20, "int": 10, "ref": 20, "sav": 15, "som": 15, "wil": 10}},
]


@lru_cache(maxsize=1)
def _load_bubz_ep2_fixture() -> list[dict[str, Any]]:
    if not EP2_ENTRIES_PATH.exists():
        return []
    try:
        rows = json.loads(EP2_ENTRIES_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    return rows if isinstance(rows, list) else []


def get_sheet_rep_choices() -> list[dict[str, str]]:
    """Return official EP2e reputation networks from Ep2Entry or meshnet-pack-designs fallback."""
    reps: list[dict[str, str]] = []
    seen: set[str] = set()
    db_rows = Ep2Entry.objects.filter(category=Ep2Entry.CATEGORY_REP, is_storyteller_only=False).select_related("design_pack")
    for entry in db_rows:
        eid = str(entry.entry_id or "").strip()
        key = eid.rsplit(":", 1)[-1].strip() if ":" in eid else eid
        pack_slug = entry.design_pack.slug if entry.design_pack_id and entry.design_pack else (entry.pack or "ep-crb")
        if key and entry.name and entry.name not in seen:
            seen.add(entry.name)
            reps.append({"key": key, "name": entry.name, "pack": pack_slug, "uid": f"rep:{pack_slug}:{key}"})

    for row in _load_meshnet_design_lookup().values():
        if row.get("design_type") != "rep":
            continue
        key = str(row.get("key") or "").strip()
        name = _unwrap_tagged_text(row.get("name"))
        pack_slug = str(row.get("pack") or "ep-crb").strip()
        if key and name and name not in seen:
            seen.add(name)
            reps.append({"key": key, "name": name, "pack": pack_slug, "uid": f"rep:{pack_slug}:{key}"})

    reps.sort(key=lambda item: item["name"].lower())
    return reps


def get_sheet_morph_choices() -> list[dict[str, str]]:
    """Return available morph options from Ep2Entry (Bubz/MeshNet) with fixture fallback."""
    from spacemarches.services.meshnet_adapter_service import _convert_entry, _SAFE_KEY_RE

    morphs: list[dict[str, str]] = []
    seen_names: set[str] = set()
    db_rows = (
        Ep2Entry.objects.filter(category=Ep2Entry.CATEGORY_MORPH, is_storyteller_only=False)
        .select_related("design_pack")
        .order_by("name")
    )
    for entry in db_rows:
        pack_slug = entry.design_pack.slug if entry.design_pack_id and entry.design_pack else (entry.pack or "bubz-ep2e")
        pack_name = entry.design_pack.name if entry.design_pack_id and entry.design_pack else "EP2e Compendium"
        converted = _convert_entry(entry, pack_name=pack_name)
        if not converted:
            continue
        design_type, _design = converted
        if (entry.source or "").strip().lower() == "meshnet" and ":" in (entry.entry_id or ""):
            key = entry.entry_id.split(":", 2)[2]
        else:
            key = _SAFE_KEY_RE.sub("-", (entry.entry_id or slugify(entry.name) or f"entry-{entry.pk}").strip()).strip("-")[:48]
        uid = f"{design_type}:{pack_slug}:{key}"
        if entry.name and entry.name not in seen_names:
            seen_names.add(entry.name)
            morphs.append(
                {
                    "key": key,
                    "name": entry.name,
                    "design_type": design_type,
                    "pack": pack_slug,
                    "uid": uid,
                    "entry_id": entry.entry_id,
                }
            )

    if not morphs:
        for row in _load_bubz_ep2_fixture():
            fields = row.get("fields") if isinstance(row.get("fields"), dict) else {}
            if fields.get("category") != Ep2Entry.CATEGORY_MORPH or fields.get("is_storyteller_only"):
                continue
            name = str(fields.get("name") or "").strip()
            etype = str(fields.get("entry_type") or "").strip().lower()
            sys_data = fields.get("system") if isinstance(fields.get("system"), dict) else {}
            if etype == "biological":
                dtype = "biologicalBody"
            elif etype == "infomorph":
                dtype = "digitalForm"
            elif sys_data.get("isSwarm"):
                dtype = "swarm"
            else:
                dtype = "syntheticShell"
            eid = str(fields.get("entry_id") or slugify(name)).strip()
            key = _SAFE_KEY_RE.sub("-", eid).strip("-")[:48]
            pack_slug = str(fields.get("pack") or "bubz-ep2e").strip()
            uid = f"{dtype}:{pack_slug}:{key}"
            if name and name not in seen_names:
                seen_names.add(name)
                morphs.append(
                    {
                        "key": key,
                        "name": name,
                        "design_type": dtype,
                        "pack": pack_slug,
                        "uid": uid,
                        "entry_id": eid,
                    }
                )

    morphs.sort(key=lambda item: item["name"].lower())
    return morphs


MAX_RAW_CHARACTER_BYTES = 2_000_000


def _strip_tag_prefix(text: str, default: str = "") -> str:
    """Take a MeshNet type tag (`i_` instance string, `m_`, `h_` html) off the front of a string.

    The tags say what kind of value this is, not what it says, so they belong to the document and
    never to a name. ``"i_"`` with nothing after it is the encoder's sentinel for an empty value
    (see ``_encode_tagged_input``), which decodes to ``default``.
    """
    cleaned = (text or "").strip()
    if cleaned.startswith(("i_", "m_", "h_")):
        cleaned = cleaned[2:].strip()
    return cleaned or default


def _unwrap_tagged_text(value: Any, default: str = "") -> str:
    """Resolve MeshNet TaggedString ({custom, msgId, ...} / string) into readable text.

    Every branch decodes. A TaggedString whose payload is itself tagged - `{"custom": "i_Curi"}` -
    used to come back with the tag still on, because only the string branch stripped it, and the
    dict branch is the shape the schema arrives in (D71, `docs/mesh-app.md` 53).
    """
    if value is None:
        return default
    if isinstance(value, str):
        return _strip_tag_prefix(value, default)
    if isinstance(value, dict):
        for key in ("custom", "text", "value", "name", "en", "en-US"):
            candidate = value.get(key)
            if isinstance(candidate, str) and candidate.strip():
                decoded = _strip_tag_prefix(candidate)
                if decoded:
                    return decoded
        msg_id = value.get("msgId")
        if isinstance(msg_id, str) and msg_id.strip():
            decoded = _strip_tag_prefix(msg_id)
            if decoded:
                return decoded
    return default


def _format_uid_label(uid: Any) -> str:
    """Turn a DesignUid like 'skill-pack:academic' or object into a human-friendly label."""
    if not isinstance(uid, str):
        return _unwrap_tagged_text(uid)
    raw = uid.strip()
    if ":" in raw:
        raw = raw.split(":", 1)[1]
    if "/" in raw:
        raw = raw.rsplit("/", 1)[-1]
    return raw.replace("-", " ").replace("_", " ").strip().title()


def _extract_design_label(entry: Any, packs: dict[str, Any]) -> str:
    """Extract a readable label from a MeshNet design instance or design ref."""
    if not isinstance(entry, dict):
        return _unwrap_tagged_text(entry)
    direct = _unwrap_tagged_text(entry.get("customName")) or _unwrap_tagged_text(entry.get("name"))
    design = entry.get("design") if isinstance(entry.get("design"), dict) else entry
    custom = design.get("custom") if isinstance(design, dict) else None
    if isinstance(custom, dict):
        name = _unwrap_tagged_text(custom.get("name"))
        if name:
            return direct or name
    uid = (design.get("uid") or design.get("id")) if isinstance(design, dict) else (entry.get("uid") or entry.get("id"))
    if isinstance(uid, str) and uid:
        uid_parts = uid.split(":", 2)
        design_type = uid_parts[0] if len(uid_parts) == 3 else ""
        design_key = uid_parts[2] if len(uid_parts) == 3 else ""
        # Attempt lookup inside bundled partial packs if exported
        for pack in packs.values():
            if not isinstance(pack, dict):
                continue
            collections = (
                pack.get("designs")
                if isinstance(pack.get("designs"), dict)
                else (pack.get("collections") if isinstance(pack.get("collections"), dict) else pack)
            )
            if not isinstance(collections, dict):
                continue
            if design_type and design_key and isinstance(collections.get(design_type), dict):
                typed_col = collections[design_type]
                if isinstance(typed_col.get(design_key), dict):
                    raw_name = typed_col[design_key].get("name")
                    if isinstance(raw_name, str) and raw_name.startswith("m_"):
                        resolved = _lookup_design_name_by_key(design_key)
                        if resolved:
                            return direct or resolved
                    label = _unwrap_tagged_text(raw_name)
                    if label:
                        return direct or label
            for col in collections.values():
                if not isinstance(col, dict):
                    continue
                for candidate_key in (uid, design_key):
                    if candidate_key and isinstance(col.get(candidate_key), dict):
                        raw_name = col[candidate_key].get("name")
                        if isinstance(raw_name, str) and raw_name.startswith("m_"):
                            resolved = _lookup_design_name_by_key(design_key)
                            if resolved:
                                return direct or resolved
                        label = _unwrap_tagged_text(raw_name)
                        if label:
                            return direct or label
        key_name = _lookup_design_name_by_key(design_key)
        if key_name:
            return direct or key_name
        return direct or _format_uid_label(uid)
    return direct


def extract_point_buy_summary(
    raw_data: dict[str, Any], *, names: dict[str, str] | None = None
) -> dict[str, Any]:
    """Build a safe, lightweight display summary from a MeshNet Point-Buy v2 JSON payload.

    ``names`` is the table's index of design ids to names (D91), for a caller that has a database:
    with it, a collection entry this site holds a row for is named rather than dropped. Omitting it
    is not an error -- the document's own packs still name what they can, and an entry nothing can
    name keeps the sheet's placeholder instead of vanishing from the summary.
    """
    if not isinstance(raw_data, dict):
        return {}

    pb = raw_data.get("pointBuy") if isinstance(raw_data.get("pointBuy"), dict) else raw_data
    if not isinstance(pb, dict):
        return {}
    packs = raw_data.get("packs") if isinstance(raw_data.get("packs"), dict) else {}

    character_name = _unwrap_tagged_text(pb.get("name"), default="Unnamed Agent")
    full_name = _unwrap_tagged_text(pb.get("fullName"))
    concept = _unwrap_tagged_text(pb.get("concept"))
    ego_type = _unwrap_tagged_text(pb.get("egoType"))
    gender = _unwrap_tagged_text(pb.get("gender"))
    description = _unwrap_tagged_text(pb.get("description"))
    muse_name = _unwrap_tagged_text(pb.get("museName"))

    aptitudes: dict[str, int] = {}
    raw_apts = pb.get("aptitudes")
    if isinstance(raw_apts, dict):
        for short_key in APTITUDE_SHORT_KEYS:
            raw_v = raw_apts.get(short_key, raw_apts.get(APTITUDE_FULL_KEYS[short_key]))
            if isinstance(raw_v, (int, float)):
                aptitudes[short_key] = int(raw_v)
        for k, v in raw_apts.items():
            lk = str(k).strip().lower()
            if lk in APTITUDE_SHORT_KEYS or lk in FULL_APTITUDE_KEYS:
                continue
            if isinstance(v, (int, float)):
                aptitudes[lk] = int(v)

    skill_packs: dict[str, str] = {}
    raw_packs = pb.get("skillPacks")
    if isinstance(raw_packs, dict):
        for slot_key in ("background", "career", "interest", "faction"):
            label = _display_or_placeholder(raw_packs.get(slot_key), packs, names)
            if label:
                skill_packs[slot_key] = label

    morphs: list[str] = []
    raw_morphs = pb.get("morphs")
    if isinstance(raw_morphs, dict):
        for entry in raw_morphs.values():
            label = _display_or_placeholder(entry, packs, names)
            if label:
                morphs.append(label)

    traits: list[str] = []
    raw_traits = pb.get("egoTraits")
    if isinstance(raw_traits, dict):
        for entry in raw_traits.values():
            label = _display_or_placeholder(entry, packs, names)
            if label:
                traits.append(label)

    sleights: list[str] = []
    raw_sleights = pb.get("sleights")
    if isinstance(raw_sleights, dict):
        for entry in raw_sleights.values():
            label = _display_or_placeholder(entry, packs, names)
            if label:
                sleights.append(label)

    # D101, Ari: *"All sheets of a character need to show all information (culling is not good --
    # unless explicitly in 'secrets')."* Gear and the async box were **absent** from this summary
    # entirely, and the skill list was replaced by its count, so the export, the review page and the
    # hub card showed a character with 15 gear rows and ten skills as though it had neither.
    gear: list[str] = []
    raw_gear = pb.get("gear")
    if isinstance(raw_gear, dict):
        for entry in raw_gear.values():
            label = _display_or_placeholder(entry, packs, names)
            if label:
                gear.append(label)

    substrains: list[str] = []
    raw_substrains = pb.get("substrains") or pb.get("subStrains")
    if isinstance(raw_substrains, dict):
        for entry in raw_substrains.values():
            label = _display_or_placeholder(entry, packs, names)
            if label:
                substrains.append(label)

    skills: list[str] = []
    raw_skills_named = pb.get("skills")
    if isinstance(raw_skills_named, dict):
        for entry in raw_skills_named.values():
            label = _display_or_placeholder(entry, packs, names)
            if label:
                skills.append(label)

    reputations: dict[str, int] = {}
    raw_reps = pb.get("reputations")
    if isinstance(raw_reps, dict):
        for entry in raw_reps.values():
            if isinstance(entry, dict):
                rep_label = _display_or_placeholder(entry, packs, names) or "Rep"
                pts = entry.get("score") if entry.get("score") is not None else entry.get("points")
                if isinstance(pts, (int, float)):
                    reputations[rep_label] = int(pts)

    languages: list[str] = []
    raw_langs = pb.get("languages")
    if isinstance(raw_langs, list):
        for lang in raw_langs:
            text = _unwrap_tagged_text(lang)
            if text:
                languages.append(text)

    motivations: list[str] = []
    raw_mots = pb.get("motivations")
    if isinstance(raw_mots, dict):
        for mot in raw_mots.values():
            if isinstance(mot, dict):
                goal = (
                    _unwrap_tagged_text(mot.get("cause"))
                    or _unwrap_tagged_text(mot.get("goal"))
                    or _unwrap_tagged_text(mot.get("description"))
                )
                stance = str(mot.get("stance") or "").strip()
                if not stance and "supportCause" in mot:
                    stance = "+ Support" if mot.get("supportCause") else "- Oppose"
                if goal:
                    motivations.append(f"{stance}: {goal}" if stance else goal)

    raw_skills = pb.get("skills")
    skill_count = len(raw_skills) if isinstance(raw_skills, dict) else 0
    flex_points = pb.get("flexPoints")
    flex = int(flex_points) if isinstance(flex_points, (int, float)) else 0

    # No caps. Every collection is stored whole (D101): the slices here were `morphs[:10]`,
    # `traits[:20]`, `sleights[:20]`, `languages[:15]`, `motivations[:10]`, and a name or a concept long
    # enough was cut mid-word -- silent truncation is culling with nothing on the screen to say so. A
    # surface that wants a short view clamps it in the template, where a reader can see that more is
    # there and open it; the record keeps everything.
    return {
        "character_name": character_name,
        "full_name": full_name,
        "concept": concept,
        "ego_type": ego_type,
        "gender": gender,
        "description": description,
        "muse_name": muse_name,
        "aptitudes": aptitudes,
        "flex": flex,
        "skill_packs": skill_packs,
        "morphs": morphs,
        "traits": traits,
        "sleights": sleights,
        "substrains": substrains,
        "gear": gear,
        "skills": skills,
        "reputations": reputations,
        "languages": languages,
        "motivations": motivations,
        # Kept beside the list rather than instead of it: a stored summary written before D101 has the
        # count and no list, and a surface reading it must not start saying "0 skills".
        "skill_count": skill_count or len(skills),
    }


def _resolve_accessible_dossier_for_user(user, dossier_id: int | str) -> CharacterDossier:
    try:
        pk = int(dossier_id)
    except (TypeError, ValueError) as exc:
        raise ValueError("Invalid dossier_id.") from exc

    qs = CharacterDossier.objects.all()
    if getattr(user, "is_staff", False) or getattr(user, "is_superuser", False):
        dossier = qs.filter(pk=pk).first()
    else:
        dossier = qs.filter(pk=pk, user=user).first()
    if dossier is None:
        raise ValueError("Selected character dossier was not found or is not accessible.")
    return dossier


def save_generated_character(
    user,
    *,
    external_id: str = "",
    character_name: str = "",
    source_system: str = GeneratedCharacter.SOURCE_POINT_BUY_V2,
    raw_data: dict[str, Any] | None = None,
    dossier_id: int | str | None = None,
    character_pk: int | None = None,
    store_document: bool = True,
) -> tuple[GeneratedCharacter, bool]:
    """Create or update a GeneratedCharacter owned by the authenticated user.

    ``store_document=False`` validates and derives without *storing* the document: the row keeps the
    ``raw_data`` it already had, and the returned instance carries the document the pipeline made of
    the incoming one so the caller can store that as rows (D72). Only an update is affected -- a
    character that does not exist yet is created with its document, because a sheet nobody has
    written since lives in ``raw_data`` and the first row-write converts it.

    The caller must therefore not save the returned instance as a whole: it holds a document the row
    deliberately does not, and a later ``save()`` would write it after all.
    """
    if user is None or not getattr(user, "is_authenticated", False):
        raise ValueError("Authenticated user required to save a generated character.")

    payload = {} if raw_data is None else raw_data
    if not isinstance(payload, dict):
        raise ValueError("raw_data must be a JSON object.")

    encoded = json.dumps(payload, separators=(",", ":"))
    if len(encoded.encode("utf-8")) > MAX_RAW_CHARACTER_BYTES:
        raise ValueError("Character payload exceeds maximum allowed size (2 MB).")

    valid_sources = {choice[0] for choice in GeneratedCharacter.SOURCE_SYSTEM_CHOICES}
    norm_source = str(source_system or GeneratedCharacter.SOURCE_POINT_BUY_V2).strip()
    if norm_source not in valid_sources:
        norm_source = GeneratedCharacter.SOURCE_POINT_BUY_V2

    if norm_source == GeneratedCharacter.SOURCE_POINT_BUY_V2:
        payload = ensure_valid_point_buy_payload(payload, character_name=character_name)
    # D91: the summary is written here and stored, so the table's names go in at write time -- a
    # character saved from now on carries names the sheet can also show, not placeholders.
    summary = extract_point_buy_summary(payload, names=table_design_names())
    # A name arriving from a MeshNet client is a tagged string ("i_rain-kannon"), and this is
    # where it stops being one: the body's own `character_name` is trusted for its text and
    # nothing else (D71). The stored document keeps its tags - it has to stay importable.
    resolved_name = (
        _unwrap_tagged_text(character_name)
        or _unwrap_tagged_text(summary.get("character_name"))
        or "Unnamed Agent"
    )
    resolved_name = resolved_name[:160]
    summary["character_name"] = resolved_name

    norm_ext_id = str(external_id or "").strip()[:64]

    dossier_obj: CharacterDossier | None = None
    has_dossier_arg = dossier_id is not None and str(dossier_id).strip() != ""
    if has_dossier_arg:
        dossier_obj = _resolve_accessible_dossier_for_user(user, dossier_id)

    with transaction.atomic():
        existing: GeneratedCharacter | None = None
        if character_pk is not None:
            existing = GeneratedCharacter.objects.filter(pk=character_pk, user=user).first()
        if existing is None and norm_ext_id:
            existing = GeneratedCharacter.objects.filter(user=user, external_id=norm_ext_id).first()
        if existing is None and norm_ext_id:
            # The same draft, saved anonymously before this browser signed in. Django kept it as
            # an unclaimed record, and adopting it here *is* the claim -- anything else writes a
            # second row for one draft, which is how one character becomes two sheets, the
            # second with a hub named after whatever the builder happened to call it.
            #
            # Newest first: if a draft was saved under one id more than once, the later save is
            # the one being continued. Unclaimed only -- a record with an owner is not adopted on
            # the strength of an id somebody can quote back at it.
            #
            # An identity is only accepted when a *client* minted it. The identity we derive from
            # the row (``sm-<pk>``) is enumerable straight off the table, so it is not evidence of
            # anything; accepting it would let any signed-in visitor claim any unclaimed record by
            # counting. A client-minted id is a value this server handed to one browser and has
            # never published, which is the closest thing to proof a quoted string can carry.
            for candidate in GeneratedCharacter.objects.filter(
                user__isnull=True, external_id=norm_ext_id
            ).order_by("-updated_at"):
                if candidate.external_id == derived_identity(candidate):
                    continue
                existing = candidate
                break

        if existing is not None:
            if norm_source == GeneratedCharacter.SOURCE_POINT_BUY_V2 and isinstance(existing.raw_data, dict):
                prev_packs = existing.raw_data.get("packs")
                inc_packs = payload.get("packs") if isinstance(payload.get("packs"), dict) else {}
                if isinstance(prev_packs, dict) and prev_packs:
                    payload["packs"] = {**prev_packs, **inc_packs}
                    summary = extract_point_buy_summary(payload)
                    summary["character_name"] = resolved_name
            existing.character_name = resolved_name
            existing.source_system = norm_source
            existing.raw_data = payload
            existing.summary = summary
            if norm_ext_id:
                existing.external_id = norm_ext_id
            if dossier_id is not None:
                existing.dossier = dossier_obj
            # Adoption is the claim: a record with no owner now has this one. Nothing else in
            # this branch can reach an unowned record -- the other lookups require the caller to
            # own it already.
            if existing.user_id is None:
                existing.user = user
            if store_document:
                existing.save()
            else:
                # The fields the pipeline owns, named exhaustively: `raw_data` is not among them, so
                # the frozen copy survives an edit that changed everything else about the character.
                # See `sheet_entry_service.write_sheet` for where the document goes instead.
                existing.save(
                    update_fields=[
                        "character_name",
                        "source_system",
                        "summary",
                        "external_id",
                        "dossier",
                        "user",
                        "updated_at",
                    ]
                )
            # A hub that came with the draft comes with the claim: same character, same page,
            # no second one -- and a record that somehow has no hub gets one here rather than
            # being left as the one character without a door.
            if existing.dossier_id is None or existing.dossier.user_id is None:
                sync_dossier_ownership(existing, user)
            # The hub holds the character, so the name on its door follows the character.
            if existing.dossier_id and existing.dossier.character_name != resolved_name:
                existing.dossier.character_name = resolved_name
                existing.dossier.save(update_fields=["character_name", "updated_at"])
            return existing, False

        created_obj = GeneratedCharacter.objects.create(
            user=user,
            dossier=dossier_obj,
            external_id=norm_ext_id,
            character_name=resolved_name,
            source_system=norm_source,
            raw_data=payload,
            summary=summary,
            # A saved sheet is finalized: Finalize pushes it to be completed.
            # A sheet that is later re-saved stays at its current status.
            status=GeneratedCharacter.STATUS_COMPLETED,
            completed_at=timezone.now(),
        )
        # A character comes into being with the hub page that holds it, whatever built it.
        ensure_dossier_for_character(created_obj)
        ensure_external_id(created_obj)
        return created_obj, True


def link_character_to_dossier(
    user,
    character: GeneratedCharacter,
    *,
    dossier_id: int | str | None = None,
    create_dossier: bool = False,
    narrative_voice: str = CharacterDossier.VOICE_FIRST_PERSON,
) -> CharacterDossier | None:
    """Attach, unlink, or create-and-link a CharacterDossier for a GeneratedCharacter."""
    if user is None or not getattr(user, "is_authenticated", False):
        raise ValueError("Authenticated user required.")
    if character.user_id != user.pk and not (getattr(user, "is_staff", False) or getattr(user, "is_superuser", False)):
        raise ValueError("You do not have permission to update this character.")

    if create_dossier:
        voice = narrative_voice if narrative_voice in {
            CharacterDossier.VOICE_FIRST_PERSON,
            CharacterDossier.VOICE_OMNISCIENT,
        } else CharacterDossier.VOICE_FIRST_PERSON

        slug = unique_dossier_slug(character.user, character.character_name)

        dossier = CharacterDossier.objects.create(
            user=character.user,
            character_name=character.character_name[:160],
            slug=slug,
            narrative_voice=voice,
        )
        character.dossier = dossier
        character.save(update_fields=["dossier", "updated_at"])
        return dossier

    if dossier_id is None or str(dossier_id).strip() == "":
        character.dossier = None
        character.save(update_fields=["dossier", "updated_at"])
        return None

    dossier = _resolve_accessible_dossier_for_user(user, dossier_id)
    character.dossier = dossier
    character.save(update_fields=["dossier", "updated_at"])
    return dossier


def serialize_generated_character(character: GeneratedCharacter, *, include_raw: bool = False) -> dict[str, Any]:
    """Serialize a GeneratedCharacter into a safe JSON dict for the frontend generator & roster."""
    dossier_data = None
    dossier_id = None
    dossier_slug = ""
    dossier_name = ""
    dossier_url = ""
    if character.dossier_id and character.dossier is not None:
        dossier_id = character.dossier_id
        dossier_slug = character.dossier.slug
        dossier_name = character.dossier.character_name
        dossier_url = reverse("spacemarches:dossier_hub", kwargs={"slug": dossier_slug})
        dossier_data = {
            "id": dossier_id,
            "character_name": dossier_name,
            "slug": dossier_slug,
            "url": dossier_url,
        }

    data: dict[str, Any] = {
        "id": character.pk,
        "external_id": character.external_id,
        "character_name": character.character_name,
        "source_system": character.source_system,
        "summary": character.summary if isinstance(character.summary, dict) else {},
        "dossier": dossier_data,
        "dossier_id": dossier_id,
        "dossier_slug": dossier_slug,
        "dossier_name": dossier_name,
        "dossier_url": dossier_url,
        "created_at": character.created_at.isoformat(),
        "updated_at": character.updated_at.isoformat(),
        "export_html_url": reverse("spacemarches:character_export", kwargs={"pk": character.pk}) + "?format=html",
        "export_json_url": reverse("spacemarches:character_export", kwargs={"pk": character.pk}) + "?format=json",
        "export_md_url": reverse("spacemarches:character_export", kwargs={"pk": character.pk}) + "?format=md",
    }
    if include_raw:
        raw_val = character.raw_data if isinstance(character.raw_data, dict) else {}
        if character.source_system == GeneratedCharacter.SOURCE_LIFE_PATH:
            normalized = normalize_life_path_raw_data(raw_val, character_name=character.character_name)
            normalized.pop("lifePath", None)
            raw_val = ensure_valid_point_buy_payload(normalized, character_name=character.character_name)
        elif character.source_system == GeneratedCharacter.SOURCE_POINT_BUY_V2:
            raw_val = ensure_valid_point_buy_payload(raw_val, character_name=character.character_name)
        data["raw_data"] = raw_val
    return data


def summary_for_export(character: GeneratedCharacter) -> dict[str, Any]:
    """The summary an export reads: what was stored, with anything it does not hold filled in.

    D101. The stored summary is what the character was **saved with** -- that is why both exports
    preferred it -- but a summary written before this slice holds no gear, no skill list and no async
    box, so an export of a character with fifteen gear rows and ten skills read as though it had
    neither. Only what is **missing** is filled here, from the record (the rows, which D72 made the
    record; then ``raw_data``), so every saved value stays exactly as it was saved and no collection
    can be invisible in an export again. `resummarise_characters --apply` writes a fresh one.
    """
    # Imported here rather than at the top: `sheet_entry_service` imports `sheet_render_service`, which
    # imports this module, so a module-level import would close the loop.
    from spacemarches.services.sheet_entry_service import live_document_of

    stored = character.summary if isinstance(character.summary, dict) else {}
    record = live_document_of(character) or character.raw_data
    fresh = extract_point_buy_summary(record, names=table_design_names())
    if not stored:
        return fresh
    filled = dict(stored)
    for key, value in fresh.items():
        if not filled.get(key) and value:
            filled[key] = value
    return filled


def export_generated_character_markdown(character: GeneratedCharacter) -> str:
    """Render a generated EP2E character sheet into clean portable Markdown.

    The stored summary is preferred, deliberately: it is what the character was saved with. D91
    names the collections when there is no stored one to read, and the backfill command
    (``resummarise_characters``) is what refreshes a summary written before D91.
    """
    summary = summary_for_export(character)
    lines: list[str] = [
        f"# {character.character_name}",
        "",
        f"- **System:** {character.get_source_system_display()}",
    ]
    if summary.get("full_name"):
        lines.append(f"- **Full Name:** {summary['full_name']}")
    if summary.get("concept"):
        lines.append(f"- **Concept:** {summary['concept']}")
    if summary.get("ego_type"):
        lines.append(f"- **Ego Type:** {summary['ego_type']}")
    if summary.get("gender"):
        lines.append(f"- **Gender:** {summary['gender']}")
    if summary.get("muse_name"):
        lines.append(f"- **Muse:** {summary['muse_name']}")
    if character.dossier_id and character.dossier is not None:
        lines.append(f"- **Linked Narrative Dossier:** {character.dossier.character_name} (`{character.dossier.slug}`)")

    skill_packs = summary.get("skill_packs") or {}
    if skill_packs:
        lines.extend(["", "## Lifepath Packs"])
        for k in ("background", "career", "interest", "faction"):
            if skill_packs.get(k):
                lines.append(f"- **{k.title()}:** {skill_packs[k]}")

    history = (character.raw_data or {}).get("lifePath", {}).get("history") if isinstance(character.raw_data, dict) else None
    if history:
        from spacemarches.services.lifepath_service import format_lifepath_events
        lines.extend(["", "## Events & Incidents", *format_lifepath_events(history)])

    apts = summary.get("aptitudes") or {}
    if apts:
        lines.extend(["", "## Aptitudes", "", "| COG | INT | REF | SAV | SOM | WIL | Flex |", "| --- | --- | --- | --- | --- | --- | --- |"])
        row = " | ".join(str(apts.get(k, "—")) for k in ("cog", "int", "ref", "sav", "som", "wil"))
        lines.append(f"| {row} | {summary.get('flex', 0)} |")

    morphs = summary.get("morphs") or []
    if morphs:
        lines.extend(["", "## Morphs", *[f"- {m}" for m in morphs]])

    reps = summary.get("reputations") or {}
    if reps:
        lines.extend(["", "## Reputations", *[f"- **{k}:** {v}" for k, v in reps.items()]])

    traits = summary.get("traits") or []
    if traits:
        lines.extend(["", "## Ego Traits", *[f"- {t}" for t in traits]])

    sleights = summary.get("sleights") or []
    if sleights:
        lines.extend(["", "## Psi Sleights", *[f"- {s}" for s in sleights]])

    substrains = summary.get("substrains") or []
    if substrains:
        lines.extend(["", "## Async Powers", *[f"- {s}" for s in substrains]])

    # D101: gear and the skill list were not here at all, so an export of a character with fifteen gear
    # rows and ten skills read as though it had neither.
    gear = summary.get("gear") or []
    if gear:
        lines.extend(["", "## Gear", *[f"- {g}" for g in gear]])

    skills = summary.get("skills") or []
    if skills:
        lines.extend(["", "## Skills", *[f"- {s}" for s in skills]])
    elif summary.get("skill_count"):
        # A summary stored before D101 holds the count and no list: say what is known rather than
        # nothing, and never "0".
        lines.extend(["", "## Skills", f"- {summary['skill_count']} recorded"])

    languages = summary.get("languages") or []
    if languages:
        lines.extend(["", "## Languages", *[f"- {lang}" for lang in languages]])

    motivations = summary.get("motivations") or []
    if motivations:
        lines.extend(["", "## Motivations", *[f"- {mot}" for mot in motivations]])

    if summary.get("description"):
        lines.extend(["", "## Notes & Description", "", summary["description"]])

    lines.append("")
    return "\n".join(lines)


def export_generated_character_html(character: GeneratedCharacter) -> str:
    """Render a standalone printable HTML character sheet for a GeneratedCharacter.

    Same rule as the Markdown export: the stored summary first, and the table's names when there is
    nothing stored (D91).
    """
    summary = summary_for_export(character)
    name = escape(character.character_name)
    concept = escape(summary.get("concept") or "")
    ego_type = escape(summary.get("ego_type") or "")
    full_name = escape(summary.get("full_name") or "")
    muse_name = escape(summary.get("muse_name") or "")
    apts = summary.get("aptitudes") or {}
    skill_packs = summary.get("skill_packs") or {}
    morphs = summary.get("morphs") or []
    traits = summary.get("traits") or []
    sleights = summary.get("sleights") or []
    # D101: the same three collections the markdown export gained, so the two exports cannot disagree
    # about what a character has.
    substrains = summary.get("substrains") or []
    gear_items = summary.get("gear") or []
    skills_items = summary.get("skills") or (
        [f"{summary['skill_count']} recorded"] if summary.get("skill_count") else []
    )
    reps = summary.get("reputations") or {}
    languages = summary.get("languages") or []
    motivations = summary.get("motivations") or []

    apt_cells = "".join(
        f"<td><strong>{k.upper()}</strong><span>{escape(str(apts.get(k, '—')))}</span></td>"
        for k in ("cog", "int", "ref", "sav", "som", "wil")
    )
    apt_cells += f"<td><strong>FLEX</strong><span>{escape(str(summary.get('flex', 0)))}</span></td>"

    def _list_block(title: str, items: list[str]) -> str:
        if not items:
            return ""
        lis = "".join(f"<li>{escape(str(item))}</li>" for item in items)
        return f"<section><h2>{escape(title)}</h2><ul>{lis}</ul></section>"

    packs_items = [f"{k.title()}: {v}" for k, v in skill_packs.items() if v]
    reps_items = [f"{k}: {v}" for k, v in reps.items()]
    notes_html = f"<section><h2>Description</h2><p>{escape(summary.get('description') or '')}</p></section>" if summary.get("description") else ""

    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <title>{name} — Eclipse Phase 2E Character Sheet</title>
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <style>
    :root {{ color-scheme: light dark; --bg: #f8fafc; --card: #ffffff; --fg: #0f172a; --muted: #475569; --border: #cbd5e1; --accent: #0f766e; }}
    @media (prefers-color-scheme: dark) {{
      :root {{ --bg: #0b111a; --card: #111927; --fg: #e2e8f0; --muted: #94a3b8; --border: #263244; --accent: #38bdf8; }}
    }}
    * {{ box-sizing: border-box; }}
    body {{ margin: 0; padding: 2rem 1rem; font-family: system-ui, -apple-system, sans-serif; background: var(--bg); color: var(--fg); line-height: 1.5; }}
    main {{ max-width: 820px; margin: 0 auto; background: var(--card); border: 1px solid var(--border); border-radius: 12px; padding: 2rem; }}
    h1 {{ margin: 0 0 0.25rem; font-size: 1.75rem; }}
    h2 {{ margin: 1.5rem 0 0.5rem; font-size: 1rem; text-transform: uppercase; letter-spacing: 0.04em; color: var(--accent); border-bottom: 1px solid var(--border); padding-bottom: 0.25rem; }}
    .meta {{ color: var(--muted); font-size: 0.9rem; margin-bottom: 1rem; }}
    table.apts {{ width: 100%; border-collapse: collapse; margin: 1rem 0; font-variant-numeric: tabular-nums; }}
    table.apts td {{ border: 1px solid var(--border); padding: 0.5rem; text-align: center; }}
    table.apts strong {{ display: block; font-size: 0.72rem; color: var(--muted); }}
    table.apts span {{ font-size: 1.25rem; font-weight: 700; }}
    .grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(240px, 1fr)); gap: 1rem; }}
    ul {{ margin: 0.25rem 0; padding-left: 1.2rem; }}
    @media print {{ body {{ background: #fff; padding: 0; }} main {{ border: none; padding: 0; }} }}
  </style>
</head>
<body>
  <main>
    <header>
      <h1>{name}</h1>
      <div class="meta">
        {f"Full Name: {full_name} &middot; " if full_name else ""}
        {f"Concept: {concept} &middot; " if concept else ""}
        {f"Ego: {ego_type} &middot; " if ego_type else ""}
        {f"Muse: {muse_name} &middot; " if muse_name else ""}
        System: {escape(character.get_source_system_display())}
      </div>
    </header>
    <table class="apts"><tbody><tr>{apt_cells}</tr></tbody></table>
    <div class="grid">
      {_list_block("Background & Faction", packs_items)}
      {_list_block("Morphs", morphs)}
      {_list_block("Reputations", reps_items)}
      {_list_block("Ego Traits", traits)}
      {_list_block("Psi Sleights", sleights)}
      {_list_block("Async Powers", substrains)}
      {_list_block("Gear", gear_items)}
      {_list_block("Skills", skills_items)}
      {_list_block("Languages", languages)}
      {_list_block("Motivations", motivations)}
    </div>
    {notes_html}
  </main>
</body>
</html>
"""



def _encode_tagged_input(value: str) -> str:
    cleaned = (value or "").strip()
    return f"i_{cleaned}" if cleaned else "i_"


def _find_skill_pack_option(slot: str, selection: str) -> dict[str, str] | None:
    needle = (selection or "").strip()
    if not needle:
        return None
    options = get_sheet_skill_pack_choices().get(slot, [])
    needle_cf = needle.casefold()
    for opt in options:
        if opt["key"] == needle or opt["uid"] == needle or opt["name"].casefold() == needle_cf:
            return opt
    return None


def _find_rep_option(selection: str) -> dict[str, str] | None:
    needle = (selection or "").strip()
    if not needle:
        return None
    needle_cf = needle.casefold()
    for opt in get_sheet_rep_choices():
        if opt["key"].casefold() == needle_cf or opt["uid"].casefold() == needle_cf or opt["name"].casefold() == needle_cf:
            return opt
    return None


def _find_morph_option(selection: str) -> dict[str, str] | None:
    needle = (selection or "").strip()
    if not needle:
        return None
    needle_cf = needle.casefold()
    for opt in get_sheet_morph_choices():
        if opt["uid"].casefold() == needle_cf or opt["key"].casefold() == needle_cf or opt["name"].casefold() == needle_cf:
            return opt
    return None



# --- Aptitude key-family helpers (MeshNet stores full-name keys; local UI uses short keys) -------
APTITUDE_SHORT_KEYS: tuple[str, ...] = ("cog", "int", "ref", "sav", "som", "wil")
APTITUDE_FULL_KEYS: dict[str, str] = {
    "cog": "cognition", "int": "intuition", "ref": "reflexes",
    "sav": "savvy", "som": "somatics", "wil": "willpower",
}
FULL_APTITUDE_KEYS = frozenset(APTITUDE_FULL_KEYS.values())


def _read_aptitude_value(aptitudes: dict | None, short_key: str, default=None):
    if not isinstance(aptitudes, dict):
        return default
    full_key = APTITUDE_FULL_KEYS[short_key]
    for key in (short_key, full_key):
        value = aptitudes.get(key)
        if value is not None:
            return value
    return default


def _aptitude_key_family(aptitudes: dict | None) -> str:
    if isinstance(aptitudes, dict) and aptitudes:
        for key in aptitudes:
            if str(key).strip().lower() in FULL_APTITUDE_KEYS:
                return "full"
    return "short"


def _normalize_aptitudes_short(aptitudes: dict | None, *, default=None):
    if not isinstance(aptitudes, dict) or not aptitudes:
        return {}
    out: dict[str, int] = {}
    for short_key in APTITUDE_SHORT_KEYS:
        raw = _read_aptitude_value(aptitudes, short_key)
        value = None
        if raw is not None:
            try:
                value = int(raw)
            except (TypeError, ValueError):
                value = None
        if value is None and default is not None:
            value = default
        if value is not None:
            out[short_key] = value
    for key, value in aptitudes.items():
        lk = str(key).strip().lower()
        if lk in APTITUDE_SHORT_KEYS or lk in FULL_APTITUDE_KEYS:
            continue
        try:
            out[lk] = int(value)
        except (TypeError, ValueError):
            pass
    return out


def _write_aptitudes(aptitudes: dict, family: str) -> dict[str, int]:
    out: dict[str, int] = {}
    for key, value in (aptitudes or {}).items():
        lk = str(key).strip().lower()
        if lk in APTITUDE_FULL_KEYS:
            target = lk
        elif lk in APTITUDE_SHORT_KEYS and family == "full":
            target = APTITUDE_FULL_KEYS[lk]
        else:
            target = lk
        try:
            out[target] = int(value)
        except (TypeError, ValueError):
            pass
    return out


def _skill_uid_key(uid: str, fallback_name: str) -> str:
    key = str(uid or "").strip()
    if key:
        return key
    return str(fallback_name or "skill").lower().replace(" ", "-")[:60] or "skill"


def _design_uid_for_row(row: dict) -> str:
    key = str(row.get("key") or "").strip()
    pack = str(row.get("pack") or "ep-crb").strip()
    dtype = str(row.get("design_type") or "").strip()
    if not key or not dtype:
        return ""
    return f"{dtype}:{pack}:{key}"


@lru_cache(maxsize=1)
def _meshnet_design_index() -> dict:
    index: dict = {}
    for row in _load_meshnet_design_lookup().values():
        dtype = str(row.get("design_type") or "").strip()
        if not dtype:
            continue
        name = _unwrap_tagged_text(row.get("name"))
        if not name:
            continue
        index.setdefault((dtype, name.casefold()), row)
    return index


def _lookup_design_name_by_key(key: str) -> str:
    """The name a design key has in the designs this server ships with, or "".

    Was defined twice; the second definition silently shadowed the first, which also fell back to
    an ``Ep2Entry`` row whose ``entry_id`` ends in ``":<key>"``. That fallback is gone rather
    than resurrected: a name silently sourced from an *ends-with* match over the whole table is
    worse than an honest "cannot name this".

    **Corrected 2026-12-16 (D90).** The rest of the old docstring -- "738 of 1791 rows", and
    "naming a design outside the bundled set is a data-source question, and Q19 holds that
    decision" -- is now doubly wrong: the table is 2,906 rows and 1,481 of them begin ``ep-crb:``,
    and Q19's naming half was **decided** on 2026-12-16: the table is the authority for what a
    design is called. This function stays the bundle's own reader (the export's names, first
    word); ``_lookup_design_name_by_uid`` below is the resolver that consults both.
    """
    row = _load_meshnet_design_lookup().get(key) or {}
    return _unwrap_tagged_text(row.get("name"))


def table_design_names() -> dict[str, str]:
    """Every name the table holds, by ``entry_id`` -- one query, for a caller that renders a sheet.

    D90 (2026-12-16). The renderer is a pure function of the document and what it is handed -- a pin
    names that property, and the pins that render without a database were the ones this change broke
    first -- so the table is read *here* and passed in, rather than queried from inside a name
    lookup. Ids are compared exactly: this dict is keyed by the real ``entry_id``, and nothing in
    the way it is used is a suffix or a substring scan over the table.

    **D100** adds the document's own spelling of a three-part id as a second key, and it is the same
    seam D98 closed in the resolver: the table writes ``pack:type:key`` and a document states
    ``type:pack:key`` for one design, so a corpus sub-strain stated the document's way was nameable
    from the bundled export and from nothing we hold -- which is how the walk's async box read "The
    Xenomorph" for a design our table calls something else. Still exact, and still no scanning: the
    alias is the flipped three parts and nothing else, and an alias that would name **two** designs
    (or collide with a real id) is dropped rather than guessed at, which is the rule `resolve_entry`
    keeps.
    """
    names: dict[str, str] = {}
    aliases: dict[str, str] = {}
    ambiguous: set[str] = set()
    for entry_id, name in Ep2Entry.objects.values_list("entry_id", "name"):
        if not entry_id or not name:
            continue
        entry_id, name = str(entry_id), str(name)
        names[entry_id] = name
        parts = entry_id.split(":")
        if len(parts) != 3:
            continue
        alias = f"{parts[1]}:{parts[0]}:{parts[2]}"
        if alias in aliases or alias in names:
            ambiguous.add(alias)
        else:
            aliases[alias] = name
    for alias, name in aliases.items():
        if alias not in ambiguous:
            names.setdefault(alias, name)
    return names


def _lookup_design_name_by_uid(uid: str, *, names: dict[str, str] | None = None) -> str:
    """The name of the design a document names by uid, or "" when nothing it was handed can name it.

    Two sources, in this order, and the second one is ours: the bundled packs by key (the export's
    names, unchanged, so nothing that named a design yesterday names it differently today), then
    the index the caller passed -- the table's own, from ``table_design_names``. That second source
    is what makes a corpus row, a curated row and an imported row nameable at all: before D90 a
    sheet could name exactly the 840 rows MeshNet's export listed and none of the other 2,066.
    """
    text = str(uid or "").strip()
    if not text:
        return ""
    bundled = _lookup_design_name_by_key(text.rsplit(":", 1)[-1])
    if bundled:
        return bundled
    if not names:
        return ""
    for candidate in (text, text.rsplit(":", 1)[-1]):
        name = names.get(candidate)
        if name:
            return _unwrap_tagged_text(name)
    return ""


def _uid_from_entry(entry: Any) -> str:
    """The design's uid inside one entry, in the shapes a document uses. "" when there is none."""
    if not isinstance(entry, dict):
        return ""
    design = entry.get("design") if isinstance(entry.get("design"), dict) else entry
    if not isinstance(design, dict):
        return ""
    uid = design.get("uid") or design.get("id")
    return uid.strip() if isinstance(uid, str) else ""


def design_display_name(
    entry: Any, packs: dict[str, Any], uid: str = "", *, names: dict[str, str] | None = None
) -> str:
    """What to call one design where a person will read it: its own label, then the table, then "".

    One implementation for three surfaces (D91): the sheet's renderer, the rail's summaries, and the
    summary the export and the hub read. Measured before this slice, only the first of the three
    asked the table -- so a corpus row was named on the sheet and unnamed everywhere else, and in
    the summary it was not even unnamed: the collections dropped what they could not label, and a
    line could be on the sheet and absent from the export with nothing saying anything was missing.

    A uid is never returned as a name. When nothing can name the design this says so by saying
    nothing, and the caller decides what a reader sees instead (`_placeholder_name`).
    """
    resolved = uid or _uid_from_entry(entry)
    label = _extract_design_label(entry, packs)
    if label and not (resolved and label == _format_uid_label(resolved)):
        return label
    return _lookup_design_name_by_uid(resolved, names=names)


def _display_or_placeholder(
    entry: Any, packs: dict[str, Any], names: dict[str, str] | None = None
) -> str:
    """A summary line's words: the design's name, or the honest placeholder the sheet uses.

    The summary keeps an entry it cannot name rather than dropping it (D91): a morph on the sheet
    and missing from the export is a worse answer than a line that says it could not be named.
    """
    if not isinstance(entry, dict):
        return ""
    return design_display_name(entry, packs, names=names) or _placeholder_name(
        _uid_from_entry(entry)
    )


#: Design-type token -> the words a placeholder uses for it. Only the kinds that appear on a
#: sheet as a *named thing*; anything else is humanised from the token itself.
DESIGN_TYPE_LABELS = {
    "activeSkill": "Active skill",
    "knowSkill": "Know skill",
    "skillPack": "Skill pack",
    "rep": "Reputation",
    "morph": "Morph",
    "trait": "Trait",
    "sleight": "Sleight",
    "gear": "Gear",
    "exovirusSubStrain": "Sub-strain",
    "motivation": "Motivation",
}


def _humanize(token) -> str:
    """``exovirusSubStrain`` -> ``Exovirus sub strain``. For placeholder words only."""
    text = str(token or "").strip()
    if not text:
        return ""
    spaced = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", text)
    return spaced.replace("_", " ").replace("-", " ").strip().capitalize()


def _placeholder_name(uid: str) -> str:
    """What to call a design we cannot name, so a reader never mistakes it for a real name.

    Moved here from `sheet_render_service` in D91, which re-exports it, so that the summary can say
    *unnamed* in the same words the sheet does. The renderer imports this module; the reverse would
    be a cycle, and one vocabulary across the surfaces is the whole point.
    """
    parts = [part for part in str(uid or "").split(":") if part]
    kind = DESIGN_TYPE_LABELS.get(parts[0] if parts else "")
    kind = kind or _humanize(parts[0] if parts else "") or "Design"
    # A tail is an identity only when the uid carries a key that is not the type itself. A uid that
    # is nothing *but* the type -- which is how a skill with no design chosen arrives -- used to have
    # the type's own last four characters shown as if they were a key, so `activeSkill` printed as
    # "Active skill (unnamed ...kill)" and `rep` as "Reputation (unnamed ...rep)". That reads like a
    # word broken in half, not like an identity. Reported on a real sheet; see `docs/play-layer.md`.
    tail = parts[-1] if len(parts) > 1 and parts[-1] != parts[0] else ""
    short = tail[-4:] if len(tail) > 4 else tail
    return f"{kind} (unnamed \u2026{short})" if short else f"{kind} (unnamed)"


# --- One resolver, four public names -------------------------------------------------------
# The summary, the sheet renderer and anything that reads a document later all have to turn a
# design reference into words the same way, or two surfaces of one sheet will disagree about what
# the same skill is called. These are the public names of that one implementation.
design_label = _extract_design_label
format_uid_label = _format_uid_label
plain_text = _unwrap_tagged_text
design_name_by_key = _lookup_design_name_by_key
# D90: the name of a design a document names by uid. Callers that hold the uid want this one;
# `design_name_by_key` answers only what the bundled export knows, and says "" for everything else.
design_name_by_uid = _lookup_design_name_by_uid


def _find_skill_design(name: str, *, prefer_know: bool = False):
    raw = str(name or "").strip()
    if not raw:
        return "", ""
    m = re.match(r"^Know\s*:\s*(.+)$", raw, re.I)
    if m:
        raw = m.group(1).strip()
    prefix = re.match(r"^(?:Hardware|Pilot|Medicine|Exotic Skill)\s*:\s*(.+)$", raw, re.I)
    if prefix:
        raw = prefix.group(1).strip()
    if not raw:
        return "", ""
    index = _meshnet_design_index()
    if prefer_know:
        row = index.get(("knowSkill", raw.casefold()))
        if row:
            return _design_uid_for_row(row), "knowSkill"
        row = index.get(("activeSkill", raw.casefold()))
        if row:
            return _design_uid_for_row(row), "activeSkill"
        return "", ""
    row = index.get(("activeSkill", raw.casefold()))
    if row:
        return _design_uid_for_row(row), "activeSkill"
    row = index.get(("knowSkill", raw.casefold()))
    if row:
        return _design_uid_for_row(row), "knowSkill"
    return "", ""


def normalize_life_path_raw_data(raw_data: dict | None, *, character_name: str = "") -> dict:
    """Rebuild a Life Path GeneratedCharacter raw_data into a loadable MeshNet payload.

    Legacy life-path sheets carry raw point values (skills as {name: int}, skillPacks as
    {slot: {customName: ...}}, morphs/traits/sleights as customName objects). MeshNet requires a
    strict PointBuyExported document with design references; anything MeshNet cannot faithfully
    represent is preserved in the ``lifePath`` audit trail instead of fabricated.
    """
    raw = raw_data if isinstance(raw_data, dict) else {}
    pb = raw.get("pointBuy") if isinstance(raw.get("pointBuy"), dict) else raw
    if not isinstance(pb, dict):
        pb = {}

    life_path = raw.get("lifePath") if isinstance(raw.get("lifePath"), dict) else {}
    sheet = life_path.get("sheet") if isinstance(life_path.get("sheet"), dict) else {}

    name = _unwrap_tagged_text(pb.get("name")) or str(sheet.get("character_name") or character_name or "").strip() or "Unnamed Agent"
    concept_parts = [str(sheet.get("background") or "").strip(), str(sheet.get("career") or "").strip()]
    concept = _unwrap_tagged_text(pb.get("concept")) or " · ".join(p for p in concept_parts if p)
    ego_type = _unwrap_tagged_text(pb.get("egoType")) or str(sheet.get("background_group") or "").strip()
    description = _unwrap_tagged_text(pb.get("description"))

    skills_out: dict = {}
    unmatched_skills: list = []
    used_keys: dict = {}

    def _add_skill(raw_name: str, points):
        pts = None
        uid = ""
        dtype = ""
        if isinstance(points, dict):
            design = points.get("design") if isinstance(points.get("design"), dict) else {}
            uid = str(design.get("uid") or points.get("uid") or "").strip()
            try:
                pts = int(points.get("points") or 0)
            except (TypeError, ValueError):
                return
            if pts <= 0:
                return
        elif isinstance(points, (int, float)):
            pts = int(points)
        else:
            try:
                pts = int(str(points).strip().lstrip("+"))
            except (TypeError, ValueError):
                return
        if pts is None or pts <= 0:
            return
        if not uid:
            uid, dtype = _find_skill_design(raw_name, prefer_know=bool(str(raw_name).strip().lower().startswith("know:")))
        if not uid:
            unmatched_skills.append({"name": raw_name, "points": pts})
            return
        if not dtype:
            dtype = "knowSkill" if str(raw_name).strip().lower().startswith("know:") else "activeSkill"
        base_key = _skill_uid_key(uid, raw_name)
        count = used_keys.get(base_key, 0)
        used_keys[base_key] = count + 1
        key = base_key if count == 0 else f"{base_key}#{count + 1}"
        skills_out[key] = {"design": {"uid": uid}, "points": pts, "type": dtype}

    raw_skills = pb.get("skills") if isinstance(pb.get("skills"), dict) else {}
    raw_know = pb.get("knowSkills") if isinstance(pb.get("knowSkills"), dict) else {}
    for raw_name, raw_pts in raw_skills.items():
        _add_skill(str(raw_name), raw_pts)
    for raw_name, raw_pts in raw_know.items():
        _add_skill(f"Know: {raw_name}", raw_pts)

    skill_packs_out: dict = {}
    unmatched_packs: dict = {}
    raw_packs = pb.get("skillPacks") if isinstance(pb.get("skillPacks"), dict) else {}
    for slot in ("background", "career", "interest", "faction"):
        entry = raw_packs.get(slot)
        label = ""
        uid = ""
        if isinstance(entry, dict):
            design = entry.get("design") if isinstance(entry.get("design"), dict) else {}
            label = _unwrap_tagged_text(entry.get("customName")) or _unwrap_tagged_text(entry.get("name")) or _unwrap_tagged_text(design.get("customName") or design.get("name"))
            uid = str(design.get("uid") or entry.get("uid") or "").strip()
            if uid:
                skill_packs_out[slot] = {"design": {"uid": uid}, "skills": {}}
                continue
        elif isinstance(entry, str):
            label = entry
        if label:
            opt = _find_skill_pack_option(slot, label)
            if opt and opt.get("uid"):
                skill_packs_out[slot] = {"design": {"uid": opt["uid"]}, "skills": {}}
                continue
            unmatched_packs[slot] = label

    reputations_out: dict = {}
    raw_reps = pb.get("reputations") if isinstance(pb.get("reputations"), dict) else {}
    for raw_key, raw_rep in raw_reps.items():
        if not isinstance(raw_rep, dict):
            continue
        try:
            pts = int(raw_rep.get("points") or 0)
        except (TypeError, ValueError):
            continue
        if pts == 0:
            continue
        design = raw_rep.get("design") if isinstance(raw_rep.get("design"), dict) else {}
        uid = str(design.get("uid") or raw_rep.get("uid") or "").strip()
        label = _unwrap_tagged_text(raw_rep.get("customName")) or _unwrap_tagged_text(raw_rep.get("name")) or str(raw_key)
        opt = _find_rep_option(label) or _find_rep_option(str(raw_key).replace("rep_", ""))
        if opt and opt.get("uid"):
            reputations_out[str(opt["key"])] = {
                "design": {"uid": opt["uid"]},
                "points": pts,
                "isTracked": True,
                "spentFavors": {},
            }
            continue
        if uid and ":" in uid and uid.split(":", 2)[0] == "rep":
            reputations_out[str(raw_key)] = {
                "design": {"uid": uid},
                "points": pts,
                "isTracked": True,
                "spentFavors": {},
            }

    languages: list = []
    raw_langs = pb.get("languages")
    if isinstance(raw_langs, list):
        for item in raw_langs:
            text = _unwrap_tagged_text(item)
            if text and text not in languages:
                languages.append(text)
    elif isinstance(raw_langs, dict):
        for _, item in raw_langs.items():
            text = _unwrap_tagged_text(item)
            if text and text not in languages:
                languages.append(text)

    motivations_out: dict = {}
    raw_mots = pb.get("motivations") if isinstance(pb.get("motivations"), dict) else {}
    for idx, (raw_key, item) in enumerate(raw_mots.items()):
        if not isinstance(item, dict):
            continue
        cause_raw = item.get("cause")
        cause = ""
        if isinstance(cause_raw, dict):
            cause = _unwrap_tagged_text(cause_raw.get("custom")) or _unwrap_tagged_text(cause_raw.get("text")) or _unwrap_tagged_text(cause_raw.get("value"))
        elif isinstance(cause_raw, str):
            cause = _unwrap_tagged_text(cause_raw)
        if not cause:
            continue
        try:
            support = bool(item.get("supportCause", True))
        except Exception:
            support = True
        motivations_out[f"mot_{idx}"] = {
            "cause": _encode_tagged_input(cause),
            "description": "h_",
            "goals": {},
            "supportCause": support,
        }

    apt_raw = pb.get("aptitudes") if isinstance(pb.get("aptitudes"), dict) else {}
    short_apts = _normalize_aptitudes_short(apt_raw)
    for short_key in APTITUDE_SHORT_KEYS:
        short_apts.setdefault(short_key, 15)
    apts = _write_aptitudes(short_apts, "full")

    morph_names: list = []
    raw_morphs = pb.get("morphs") if isinstance(pb.get("morphs"), dict) else {}
    for _, entry in raw_morphs.items():
        label = _unwrap_tagged_text(entry.get("customName")) if isinstance(entry, dict) else _unwrap_tagged_text(entry)
        if label:
            morph_names.append(label)
    trait_names: list = []
    raw_traits = pb.get("egoTraits") if isinstance(pb.get("egoTraits"), dict) else {}
    for _, entry in raw_traits.items():
        label = _unwrap_tagged_text(entry.get("customName")) if isinstance(entry, dict) else _unwrap_tagged_text(entry)
        if label:
            trait_names.append(label)
    sleight_names: list = []
    raw_sleights = pb.get("sleights") if isinstance(pb.get("sleights"), dict) else {}
    for _, entry in raw_sleights.items():
        label = _unwrap_tagged_text(entry.get("customName")) if isinstance(entry, dict) else _unwrap_tagged_text(entry)
        if label:
            sleight_names.append(label)

    try:
        flex_val = max(0, min(3, int(pb.get("flexPoints", 1) or 1)))
    except (TypeError, ValueError):
        flex_val = 1

    full_name = _unwrap_tagged_text(pb.get("fullName"))
    gender = _unwrap_tagged_text(pb.get("gender"))
    muse_name = _unwrap_tagged_text(pb.get("museName"))

    norm_pb: dict = {
        "name": _encode_tagged_input(name),
        "fullName": _encode_tagged_input(full_name) if full_name else "i_",
        "concept": _encode_tagged_input(concept) if concept else "i_",
        "egoType": _encode_tagged_input(ego_type) if ego_type else "i_",
        "description": _encode_tagged_input(description) if description else "h_",
        "gender": _encode_tagged_input(gender) if gender else "i_",
        "museName": _encode_tagged_input(muse_name) if muse_name else "i_",
        "aptitudes": apts,
        "flexPoints": flex_val,
        # D108: the point-buy economics the component's model requires. The four flags that
        # stood here are the EgoDesign model's fields -- a morph's ego, not the point buy's
        # budgets -- so the config slot held a model the component does not read.
        "config": config_for(pb),
        "currentStep": "finalize",  # MeshNet must accept this step for export sheets
        "skills": skills_out,
        "skillPacks": skill_packs_out,
        "reputations": reputations_out,
        "languages": [_encode_tagged_input(lang) for lang in languages],
        "motivations": motivations_out,
        "morphs": {},
        "egoTraits": {},
        "sleights": {},
        "gear": pb.get("gear") if isinstance(pb.get("gear"), dict) else {},
        "substrains": pb.get("substrains") if isinstance(pb.get("substrains"), dict) else {},
        "expertTraining": pb.get("expertTraining") if isinstance(pb.get("expertTraining"), dict) else {},
    }
    apt_template = pb.get("aptitudeTemplate")
    if apt_template not in (None, "", "i_"):
        norm_pb["aptitudeTemplate"] = apt_template

    audit = {
        "session_id": life_path.get("session_id"),
        "sheet": sheet or {},
        "history": life_path.get("history") or [],
        "unmatched_skills": unmatched_skills,
        "unmatched_packs": unmatched_packs,
        "morphs": morph_names,
        "traits": trait_names,
        "sleights": sleight_names,
    }
    audit = {k: v for k, v in audit.items() if v not in (None, [], {})}

    return {
        "type": "point-buy-exported",
        "createdAt": str(raw.get("createdAt") or timezone.now().isoformat()),
        "packs": raw.get("packs") if isinstance(raw.get("packs"), dict) else {},
        "pointBuy": norm_pb,
        "lifePath": audit,
    }


def ensure_valid_point_buy_payload(
    raw_data: dict[str, Any] | None,
    *,
    character_name: str = "",
) -> dict[str, Any]:
    """Normalize a partial or bare PointBuy dict into valid PointBuyExported JSON for MeshNet."""
    data = copy.deepcopy(raw_data) if isinstance(raw_data, dict) else {}
    if isinstance(data.get("pointBuy"), dict):
        pb = data["pointBuy"]
    else:
        pb = dict(data)
        data = {}

    short_apts = _normalize_aptitudes_short(pb.get("aptitudes") if isinstance(pb.get("aptitudes"), dict) else {})
    for short_key in APTITUDE_SHORT_KEYS:
        short_apts.setdefault(short_key, 15)
    apt_family = _aptitude_key_family(pb.get("aptitudes") if isinstance(pb.get("aptitudes"), dict) else {})
    norm_apts = _write_aptitudes({k: max(0, min(30, v)) for k, v in short_apts.items() if isinstance(v, int)}, apt_family)

    resolved_name = (
        _unwrap_tagged_text(pb.get("name"))
        or _unwrap_tagged_text(character_name)
        or "Unnamed Agent"
    )
    flex_raw = pb.get("flexPoints", 1)
    try:
        flex_val = max(0, min(3, int(flex_raw)))
    except (TypeError, ValueError):
        flex_val = 1

    norm_pb: dict[str, Any] = {
        **pb,
        "aptitudes": norm_apts,
        "concept": pb.get("concept") if isinstance(pb.get("concept"), str) else _encode_tagged_input(_unwrap_tagged_text(pb.get("concept"))),
        # D108: as above -- the point-buy economics, and the server's when the record's own is
        # not one (the ego design's flags, or nothing at all).
        "config": config_for(pb),
        "currentStep": str(pb.get("currentStep") or "background"),
        "description": pb.get("description") if isinstance(pb.get("description"), str) else "h_",
        "egoTraits": pb.get("egoTraits") if isinstance(pb.get("egoTraits"), dict) else {},
        "egoType": pb.get("egoType") if isinstance(pb.get("egoType"), str) else "i_Transhuman",
        "expertTraining": pb.get("expertTraining") if isinstance(pb.get("expertTraining"), dict) else {},
        "flexPoints": flex_val,
        "fullName": pb.get("fullName") if isinstance(pb.get("fullName"), str) else "i_",
        "gear": pb.get("gear") if isinstance(pb.get("gear"), dict) else {},
        "gender": pb.get("gender") if isinstance(pb.get("gender"), str) else "i_",
        "languages": pb.get("languages") if isinstance(pb.get("languages"), list) else [],
        "morphs": pb.get("morphs") if isinstance(pb.get("morphs"), dict) else {},
        "motivations": pb.get("motivations") if isinstance(pb.get("motivations"), dict) else {},
        "museName": pb.get("museName") if isinstance(pb.get("museName"), str) else "i_",
        "name": pb.get("name") if (isinstance(pb.get("name"), str) and pb["name"] != "i_") else _encode_tagged_input(resolved_name),
        "reputations": pb.get("reputations") if isinstance(pb.get("reputations"), dict) else {},
        "skillPacks": pb.get("skillPacks") if isinstance(pb.get("skillPacks"), dict) else {},
        "skills": pb.get("skills") if isinstance(pb.get("skills"), dict) else {},
        "sleights": pb.get("sleights") if isinstance(pb.get("sleights"), dict) else {},
        "substrains": pb.get("substrains") if isinstance(pb.get("substrains"), dict) else {},
    }

    # Drop keys MeshNet does not accept on the pointBuy (additionalProperties: false)
    for key in ("knowSkills", "lifePath", "importedAt", "source"):
        norm_pb.pop(key, None)

    out = {
        **{k: v for k, v in data.items() if k != "pointBuy"},
        "type": "point-buy-exported",
        "createdAt": str(data.get("createdAt") or timezone.now().isoformat()),
        "packs": data.get("packs") if isinstance(data.get("packs"), dict) else {},
        "pointBuy": norm_pb,
    }
    out.pop("lifePath", None)
    return out


def _embed_morph_pack_design(raw_data: dict[str, Any], opt: dict[str, str]) -> None:
    """Ensure raw_data['packs'] embeds external morph design definitions (e.g., bubz-ep2e)."""
    from spacemarches.services.meshnet_adapter_service import _convert_entry

    entry_id = str(opt.get("entry_id") or "").strip()
    pack_name = "EP2e Compendium"
    design_type = opt.get("design_type") or "biologicalBody"
    design_dict: dict[str, Any] | None = None

    if entry_id:
        entry = Ep2Entry.objects.filter(entry_id=entry_id).select_related("design_pack").first()
        if entry is None:
            for row in _load_bubz_ep2_fixture():
                fields = row.get("fields") if isinstance(row, dict) and isinstance(row.get("fields"), dict) else {}
                if str(fields.get("entry_id") or "").strip() == entry_id:
                    entry = Ep2Entry(
                        entry_id=entry_id,
                        source=str(fields.get("source") or "bubz-ep2e"),
                        name=str(fields.get("name") or opt.get("name") or ""),
                        category=str(fields.get("category") or Ep2Entry.CATEGORY_MORPH),
                        entry_type=str(fields.get("entry_type") or ""),
                        pack=str(fields.get("pack") or opt.get("pack") or "bubz-ep2e"),
                        description=str(fields.get("description") or ""),
                        reference=str(fields.get("reference") or ""),
                        system=fields.get("system") if isinstance(fields.get("system"), dict) else {},
                    )
                    break
        else:
            if entry.design_pack_id and entry.design_pack:
                pack_name = entry.design_pack.name
        if entry is not None:
            converted = _convert_entry(entry, pack_name=pack_name)
            if converted:
                design_type, design_dict = converted

    if design_dict is None:
        design_dict = {
            "name": _encode_tagged_input(opt.get("name") or opt.get("key") or "Morph"),
            "type": design_type,
        }

    raw_packs = raw_data.setdefault("packs", {})
    pack_bucket = raw_packs.setdefault(
        opt["pack"],
        {"name": _encode_tagged_input(pack_name), "designs": {}},
    )
    designs_bucket = pack_bucket.setdefault("designs", {})
    typed_bucket = designs_bucket.setdefault(design_type, {})
    typed_bucket[opt["key"]] = design_dict


def update_sheet_profile_fields(
    user,
    character: GeneratedCharacter,
    *,
    character_name: str | None = None,
    full_name: str | None = None,
    concept: str | None = None,
    ego_type: str | None = None,
    gender: str | None = None,
    muse_name: str | None = None,
    description: str | None = None,
    languages: list[str] | str | None = None,
    skill_packs: dict[str, str] | None = None,
    aptitudes: dict[str, int] | None = None,
    aptitude_template: str | None = None,
    flex_points: int | str | None = None,
    primary_morph: str | None = None,
    reputations: dict[str, int] | None = None,
    motivation_primary: dict[str, Any] | None = None,
    sync_linked_names: bool = True,
    sync_to_narratives: bool = False,
    acknowledge_only: bool = False,
    source: str = "web",
) -> tuple[GeneratedCharacter, list[str]]:
    """Update Point-Buy profile & mechanical tools directly on a GeneratedCharacter.

    Supports identity fields, skillPacks, aptitudes/template/flex, primary morph,
    reputation scores, primary motivation, and languages, keeping summary, PointBuyExported
    payload, MeshNet sync metadata, and optionally Census/Dossier narratives in sync.
    """
    if user is None or not getattr(user, "is_authenticated", False):
        raise ValueError("Authenticated user required.")
    if character.user_id != user.pk and not (getattr(user, "is_staff", False) or getattr(user, "is_superuser", False)):
        raise ValueError("You do not have permission to update this character sheet.")

    raw_data = ensure_valid_point_buy_payload(
        character.raw_data if isinstance(character.raw_data, dict) else {},
        character_name=character.character_name,
    )
    pb = raw_data["pointBuy"]

    changed_fields: list[str] = []
    new_char_name = character.character_name

    if not acknowledge_only:
        text_field_map = [
            ("name", character_name, "Character Name"),
            ("fullName", full_name, "Full Name"),
            ("concept", concept, "Concept"),
            ("egoType", ego_type, "Ego Type"),
            ("gender", gender, "Gender"),
            ("museName", muse_name, "Muse Name"),
        ]
        for pb_key, incoming, label in text_field_map:
            if incoming is None:
                continue
            cleaned = str(incoming).strip()
            existing_val = _unwrap_tagged_text(pb.get(pb_key))
            if cleaned != existing_val:
                pb[pb_key] = _encode_tagged_input(cleaned)
                changed_fields.append(label)
            elif pb_key not in pb and cleaned:
                pb[pb_key] = _encode_tagged_input(cleaned)

        if description is not None:
            desc_clean = str(description).strip()
            existing_desc = _unwrap_tagged_text(pb.get("description"))
            if desc_clean != existing_desc:
                pb["description"] = f"h_{desc_clean}" if desc_clean else "h_"
                changed_fields.append("Description")

        if languages is not None:
            if isinstance(languages, str):
                lang_items = [part.strip() for part in languages.split(",") if part.strip()]
            elif isinstance(languages, list):
                lang_items = [str(part).strip() for part in languages if str(part).strip()]
            else:
                lang_items = []
            # Deduplicate preserving order
            dedup_langs: list[str] = []
            seen_l: set[str] = set()
            for item in lang_items:
                if item.casefold() not in seen_l:
                    seen_l.add(item.casefold())
                    dedup_langs.append(item)
            old_langs = [_unwrap_tagged_text(x) for x in (pb.get("languages") or []) if _unwrap_tagged_text(x)]
            if dedup_langs != old_langs:
                pb["languages"] = [_encode_tagged_input(x) for x in dedup_langs[:15]]
                changed_fields.append("Languages")

        if character_name is not None and str(character_name).strip():
            new_char_name = str(character_name).strip()[:160]

        if aptitude_template is not None:
            tpl_needle = str(aptitude_template or "").strip()
            if not tpl_needle:
                if "aptitudeTemplate" in pb:
                    pb.pop("aptitudeTemplate", None)
                    changed_fields.append("Aptitude Template")
            else:
                tpl = next((t for t in APTITUDE_TEMPLATES if t["key"] == tpl_needle or t["name"].casefold() == tpl_needle.casefold()), None)
                if tpl is None:
                    raise ValueError(f"Unknown aptitude template '{tpl_needle}'.")
                apt_family = _aptitude_key_family(pb.get("aptitudes") if isinstance(pb.get("aptitudes"), dict) else {})
                cur_apts_before = _normalize_aptitudes_short(pb.get("aptitudes") if isinstance(pb.get("aptitudes"), dict) else {}, default=15)
                tpl_changed = pb.get("aptitudeTemplate") != tpl["key"]
                if tpl_changed:
                    pb["aptitudeTemplate"] = tpl["key"]
                    changed_fields.append(f"Aptitude Template ({tpl['name']})")
                # Apply template aptitudes if no explicit override OR form submitted unchanged prior values alongside a new template
                apts_unchanged = bool(aptitudes) and all(
                    int(aptitudes.get(k, cur_apts_before.get(k, 15))) == int(cur_apts_before.get(k, 15))
                    for k in ("cog", "int", "ref", "sav", "som", "wil")
                )
                if not aptitudes or (tpl_changed and apts_unchanged):
                    pb["aptitudes"] = _write_aptitudes(dict(tpl["aptitudes"]), apt_family)
                    aptitudes = None
                    if "Aptitudes" not in changed_fields:
                        changed_fields.append("Aptitudes")

        if isinstance(aptitudes, dict) and aptitudes:
            apt_family = _aptitude_key_family(pb.get("aptitudes") if isinstance(pb.get("aptitudes"), dict) else {})
            cur_apts = _normalize_aptitudes_short(pb.get("aptitudes") if isinstance(pb.get("aptitudes"), dict) else {}, default=15)
            next_apts = {k: int(cur_apts.get(k, 15)) for k in ("cog", "int", "ref", "sav", "som", "wil")}
            apt_changed = False
            for k in ("cog", "int", "ref", "sav", "som", "wil"):
                if k in aptitudes and aptitudes[k] is not None:
                    clamped = max(5, min(30, int(aptitudes[k])))
                    if next_apts[k] != clamped:
                        next_apts[k] = clamped
                        apt_changed = True
            if apt_changed:
                pb["aptitudes"] = _write_aptitudes(next_apts, apt_family)
                if "Aptitudes" not in changed_fields:
                    changed_fields.append("Aptitudes")

        if flex_points is not None and str(flex_points).strip() != "":
            try:
                clamped_flex = max(0, min(3, int(flex_points)))
            except (TypeError, ValueError) as exc:
                raise ValueError("Flex points must be an integer between 0 and 3.") from exc
            if pb.get("flexPoints") != clamped_flex:
                pb["flexPoints"] = clamped_flex
                changed_fields.append("Flex Points")

        if primary_morph is not None:
            req_morph = str(primary_morph or "").strip()
            cur_morphs = pb.get("morphs") if isinstance(pb.get("morphs"), dict) else {}
            first_key = next(iter(cur_morphs), None)
            first_label = _extract_design_label(cur_morphs[first_key], raw_data.get("packs") or {}) if first_key else ""
            if not req_morph:
                if first_key:
                    cur_morphs.pop(first_key, None)
                    pb["morphs"] = cur_morphs
                    changed_fields.append("Morph")
            else:
                morph_opt = _find_morph_option(req_morph)
                if morph_opt is None:
                    raise ValueError(f"Unknown morph option: '{req_morph}'.")
                if morph_opt["name"].casefold() != first_label.casefold():
                    slot_key = first_key or "m1"
                    dtype = morph_opt["design_type"]
                    morph_entry: dict[str, Any] = {
                        "type": dtype,
                        "design": {"uid": morph_opt["uid"]},
                        "rechargeState": {},
                        "spentPools": {},
                    }
                    if dtype == "digitalForm":
                        morph_entry["meshHealthState"] = {}
                    else:
                        morph_entry["physicalHealthState"] = {}
                    if dtype == "biologicalBody":
                        morph_entry["sex"] = "i_"
                    cur_morphs[slot_key] = morph_entry
                    pb["morphs"] = cur_morphs
                    _embed_morph_pack_design(raw_data, morph_opt)
                    changed_fields.append(f"Morph ({morph_opt['name']})")

        if isinstance(reputations, dict):
            cur_reps = pb.get("reputations") if isinstance(pb.get("reputations"), dict) else {}
            rep_choices = get_sheet_rep_choices()
            rep_lookup = {r["key"].casefold(): r for r in rep_choices}
            rep_lookup.update({r["name"].casefold(): r for r in rep_choices})
            rep_changed = False
            for r_needle, pts_raw in reputations.items():
                opt = rep_lookup.get(str(r_needle or "").strip().casefold()) or _find_rep_option(str(r_needle or ""))
                if opt is None:
                    continue
                if pts_raw is None or str(pts_raw).strip() == "":
                    continue
                pts = max(-100, min(100, int(pts_raw)))
                existing_key = next(
                    (
                        k for k, v in cur_reps.items()
                        if isinstance(v, dict)
                        and isinstance(v.get("design"), dict)
                        and (
                            v["design"].get("uid") == opt["uid"]
                            or str(v["design"].get("uid") or "").endswith(f":{opt['key']}")
                        )
                    ),
                    None,
                )
                target_key = existing_key or f"rep_{opt['key']}"
                if pts == 0 and existing_key is None:
                    continue
                old_pts = cur_reps.get(target_key, {}).get("points") if existing_key else None
                if old_pts != pts:
                    cur_reps[target_key] = {
                        "design": {"uid": opt["uid"]},
                        "isTracked": True,
                        "points": pts,
                        "spentFavors": (cur_reps.get(target_key, {}) or {}).get("spentFavors") or {},
                    }
                    rep_changed = True
            if rep_changed:
                pb["reputations"] = cur_reps
                changed_fields.append("Reputations")

        if isinstance(motivation_primary, dict):
            cause_text = str(motivation_primary.get("cause") or "").strip()
            support_cause = bool(motivation_primary.get("support_cause", True))
            cur_mots = pb.get("motivations") if isinstance(pb.get("motivations"), dict) else {}
            first_mot_key = next(iter(cur_mots), None) or "mot1"
            if cause_text:
                existing_mot = cur_mots.get(first_mot_key) if isinstance(cur_mots.get(first_mot_key), dict) else {}
                old_cause = _unwrap_tagged_text(existing_mot.get("cause"))
                old_support = bool(existing_mot.get("supportCause", True))
                if cause_text != old_cause or support_cause != old_support or first_mot_key not in cur_mots:
                    cur_mots[first_mot_key] = {
                        "cause": _encode_tagged_input(cause_text),
                        "description": existing_mot.get("description") or "h_",
                        "goals": existing_mot.get("goals") if isinstance(existing_mot.get("goals"), dict) else {},
                        "supportCause": support_cause,
                    }
                    pb["motivations"] = cur_mots
                    changed_fields.append("Motivations")

        if isinstance(skill_packs, dict):
            pb_packs = pb.get("skillPacks") if isinstance(pb.get("skillPacks"), dict) else {}
            pb["skillPacks"] = pb_packs
            raw_packs = raw_data.get("packs") if isinstance(raw_data.get("packs"), dict) else {}
            design_lookup = _load_meshnet_design_lookup()

            for slot in ("background", "career", "interest", "faction"):
                if slot not in skill_packs:
                    continue
                requested = str(skill_packs.get(slot) or "").strip()
                current_entry = pb_packs.get(slot)
                current_label = _extract_design_label(current_entry, raw_packs) if current_entry else ""

                if not requested:
                    if slot in pb_packs:
                        pb_packs.pop(slot, None)
                        changed_fields.append(slot.title())
                    continue

                opt = _find_skill_pack_option(slot, requested)
                if opt is None:
                    # Preserve the sheet's own custom pack label verbatim (e.g. a Life Path
                    # pack with no official MeshNet design) instead of clobbering it.
                    if current_label and current_label.casefold() == requested.casefold():
                        continue
                    raise ValueError(f"Unknown {slot} skill pack option: '{requested}'.")

                if opt["name"].casefold() != current_label.casefold():
                    pb_packs[slot] = {
                        "design": {"uid": opt["uid"]},
                        "skills": {},
                    }
                    if isinstance(raw_packs, dict):
                        pack_bucket = raw_packs.setdefault(
                            opt["pack"],
                            {"name": "i_EP2e Core Rulebook", "designs": {}},
                        )
                        designs_bucket = pack_bucket.setdefault("designs", {})
                        sp_bucket = designs_bucket.setdefault("skillPack", {})
                        row = design_lookup.get(opt["key"])
                        if row and isinstance(row.get("system"), dict):
                            sys_copy = copy.deepcopy(row["system"])
                            if isinstance(sys_copy.get("name"), str) and sys_copy["name"].startswith("m_"):
                                sys_copy["name"] = _encode_tagged_input(opt["name"])
                            sp_bucket[opt["key"]] = sys_copy
                        else:
                            sp_bucket[opt["key"]] = {
                                "name": _encode_tagged_input(opt["name"]),
                                "description": "h_",
                                "skillPackType": slot,
                                "type": "skillPack",
                                "ratings": {},
                                "references": [],
                            }
                        raw_data["packs"] = raw_packs
                    changed_fields.append(f"{slot.title()} ({opt['name']})")

    now_iso = timezone.now().isoformat()
    sync_meta = raw_data.get("spacemarchesSync") if isinstance(raw_data.get("spacemarchesSync"), dict) else {}
    sync_meta.update(
        {
            "last_synced_at": now_iso,
            "acknowledged_at": now_iso,
            "updated_from": str(source or "web"),
            "changed_fields": changed_fields,
        }
    )
    raw_data["spacemarchesSync"] = sync_meta

    summary = extract_point_buy_summary(raw_data, names=table_design_names())
    summary["character_name"] = new_char_name
    if not summary.get("character_name"):
        summary["character_name"] = character.character_name

    with transaction.atomic():
        character.character_name = new_char_name
        character.raw_data = raw_data
        character.summary = summary
        character.save(update_fields=["character_name", "raw_data", "summary", "updated_at"])

        if sync_linked_names and character_name is not None and str(character_name).strip():
            if character.dossier_id and character.dossier is not None:
                if character.dossier.character_name != new_char_name:
                    character.dossier.character_name = new_char_name
                    character.dossier.save(update_fields=["character_name", "updated_at"])
            for census in EclipsePhaseCensus.objects.filter(character=character):
                if census.character_name != new_char_name:
                    census.character_name = new_char_name
                    census.save(update_fields=["character_name", "updated_at"])

        if sync_to_narratives and changed_fields:
            from spacemarches.services.character_cross_sync import sync_sheet_updates_to_narratives

            sync_sheet_updates_to_narratives(character, changed_fields)

    return character, changed_fields


def save_unclaimed_character(
    session,
    *,
    external_id: str = "",
    character_name: str = "",
    source_system: str = GeneratedCharacter.SOURCE_POINT_BUY_V2,
    raw_data: dict[str, Any] | None = None,
) -> tuple[GeneratedCharacter, bool]:
    """Create or update an *unclaimed* character bound to the browser session.

    Anonymous visitors generate sheets immediately; the record lives on the site
    (documentation/posterity) with ``user=None`` -- never public, never shown
    outside this browser session until claimed on login. Re-saving the same
    ``external_id`` only ever touches the session-bound record (never another
    browser's), so an anon browser cannot overwrite or claim another browser's sheet.
    """
    payload = {} if raw_data is None else raw_data
    if not isinstance(payload, dict):
        raise ValueError("raw_data must be a JSON object.")

    encoded = json.dumps(payload, separators=(",", ":"))
    if len(encoded.encode("utf-8")) > MAX_RAW_CHARACTER_BYTES:
        raise ValueError("Character payload exceeds maximum allowed size (2 MB).")

    valid_sources = {choice[0] for choice in GeneratedCharacter.SOURCE_SYSTEM_CHOICES}
    norm_source = str(source_system or GeneratedCharacter.SOURCE_POINT_BUY_V2).strip()
    if norm_source not in valid_sources:
        norm_source = GeneratedCharacter.SOURCE_POINT_BUY_V2

    if norm_source == GeneratedCharacter.SOURCE_POINT_BUY_V2:
        payload = ensure_valid_point_buy_payload(payload, character_name=character_name)
    summary = extract_point_buy_summary(payload, names=table_design_names())
    # A name arriving from a MeshNet client is a tagged string ("i_rain-kannon"), and this is
    # where it stops being one: the body's own `character_name` is trusted for its text and
    # nothing else (D71). The stored document keeps its tags - it has to stay importable.
    resolved_name = (
        _unwrap_tagged_text(character_name)
        or _unwrap_tagged_text(summary.get("character_name"))
        or "Unnamed Agent"
    )
    resolved_name = resolved_name[:160]
    summary["character_name"] = resolved_name

    norm_ext_id = str(external_id or "").strip()[:64]

    session_bound_pks = [
        int(pk) for pk in (session.get("unclaimed_character_ids") or []) if _is_int_like(pk)
    ]
    existing = None
    if norm_ext_id and session_bound_pks:
        existing = (
            GeneratedCharacter.objects.filter(
                pk__in=session_bound_pks, external_id=norm_ext_id, user__isnull=True
            )
            .first()
        )

    with transaction.atomic():
        if existing is not None:
            existing.character_name = resolved_name
            existing.source_system = norm_source
            existing.raw_data = payload
            existing.summary = summary
            if norm_ext_id:
                existing.external_id = norm_ext_id
            existing.save()
            return existing, False

        created_obj = GeneratedCharacter.objects.create(
            user=None,
            external_id=norm_ext_id,
            character_name=resolved_name,
            source_system=norm_source,
            raw_data=payload,
            summary=summary,
            status=GeneratedCharacter.STATUS_COMPLETED,
            completed_at=timezone.now(),
        )
        # An anonymous draft gets its own page too, unclaimed, so the claim flow lands in
        # a hub that already exists rather than creating one on the way through.
        ensure_dossier_for_character(created_obj)
        ensure_external_id(created_obj)
        ids = list(session.get("unclaimed_character_ids") or [])
        if created_obj.pk not in ids:
            ids.append(created_obj.pk)
            session["unclaimed_character_ids"] = ids
        return created_obj, True


DERIVED_IDENTITY = "sm-{pk}"


def derived_identity(character: GeneratedCharacter) -> str:
    """The identity this record would be given if it arrived with none.

    Stable across saves and equal to the row's own pk, so a client that was handed one can quote
    it back and still be understood. It is deliberately not a secret, and that is exactly why it
    is never treated as one: anything derived from the row is enumerable by reading the table.
    A derived identity is a name, not a claim ticket.
    """
    return DERIVED_IDENTITY.format(pk=character.pk)[:64]


def ensure_external_id(character: GeneratedCharacter) -> str:
    """Give a record the identity a builder quotes back, if it arrived without one.

    A record with no ``external_id`` cannot be matched on its next save: the builder mints a
    fresh id for the draft it is holding, Django sees a stranger, and one character becomes two
    sheets. That is exactly what happened to every life-path character opened in MeshNet -- the
    duplicate carried MeshNet's own name for it, because MeshNet was naming a draft Django had
    never met.

    Derived from the row rather than random, so a client holding an older copy still matches the
    record it came from, and stable across saves, so the id never has to be re-learned.
    """
    if character.external_id or not character.pk:
        return character.external_id or ""
    character.external_id = derived_identity(character)
    character.save(update_fields=["external_id"])
    return character.external_id


def _is_int_like(value) -> bool:
    try:
        int(str(value))
        return True
    except (TypeError, ValueError):
        return False
