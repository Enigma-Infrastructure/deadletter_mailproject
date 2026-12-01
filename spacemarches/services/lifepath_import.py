"""Parse a Life-Path markdown export back into a sheet record.

The .md export is the portable, documented summary of a Life Path walkthrough.
This module re-parses it into a LifepathSession-ready state dict so the import
path builds the same GeneratedCharacter as the wizard's finalize -- minus the
step-by-step history (the export keeps a readable event trail, stored verbatim
in the sheet's notes/history section).
"""
from __future__ import annotations

import re
from typing import Any

_TITLE_RE = re.compile(r"^#\s+(?P<name>.+?)\s*$")
_KV_RE = re.compile(r"^-\s*\*\*(?P<key>[^:*]+?):\*\*\s*(?P<value>.*?)\s*$")
_SECTION_RE = re.compile(r"^##\s*(?P<title>.+?)\s*$")
_APTITUDES_RE = re.compile(
    r"^\|\s*(?P<cog>\d{1,3})\s*\|\s*(?P<int>\d{1,3})\s*\|\s*(?P<ref>\d{1,3})\s*\|\s*(?P<sav>\d{1,3})\s*"
    r"\|\s*(?P<som>\d{1,3})\s*\|\s*(?P<wil>\d{1,3})\s*\|\s*(?P<init>\d{1,3})\s*\|\s*(?P<luc>\d{1,3})\s*"
    r"\|\s*(?P<tt>\d{1,3})\s*\|\s*(?P<ir>\d{1,3})\s*\|\s*$"
)
_ACTIVE_RE = re.compile(
    r"^-\s*\*\*(?P<name>[^*:]+?):\*\*\s*(?P<total>\d{1,3})\s*\(base\s+(?P<base>\d{1,3})\s*\+\s*(?P<apt>[A-Za-z]+)\s+(?P<bonus>\d{1,3})\)\s*$"
)
_KNOW_RE = re.compile(
    r"^-\s*\*\*Know:\s*(?P<name>[^:*]+?):\*\*\s*(?P<total>\d{1,3})\s*\(base\s+(?P<base>\d{1,3})\s*\+\s*COG\s+(?P<bonus>\d{1,3})\)\s*$"
)
_REP_RE = re.compile(r"^-\s*\*\*(?P<name>[^:*]+?):\*\*\s*(?P<value>\d{1,3})\s*$")
_TRAIT_RE = re.compile(r"^-\s*Trait:\s*(?P<name>.+?)\s*\(Level\s+(?P<level>\d{1,3})\)\s*$", re.IGNORECASE)
_SLEIGHT_RE = re.compile(r"^-\s*Sleight:\s*(?P<name>.+?)\s*\((?P<type>[^)]+?)\)\s*$", re.IGNORECASE)
_GEAR_LINE_RE = re.compile(r"^-\s*(?P<value>.+?)\s*$")
_FLEX_RE = re.compile(r"(\d{1,3})\s*\(Rerolls unused:\s*(\d{1,3})\)")
_FLEX_FALLBACK_RE = re.compile(r"(\d{1,3})")


def _split_group_sub(text: str) -> tuple[str, str]:
    parts = [p.strip() for p in (text or "").split("—", 1)]
    if len(parts) == 2 and parts[1]:
        return parts[0], parts[1]
    return (text or "").strip(), ""


def parse_lifepath_markdown(text: str) -> dict[str, Any]:
    """Parse a Life-Path markdown export. Raises ValueError when not a valid export."""
    if not isinstance(text, str) or not text.strip():
        raise ValueError("Empty file — that is not a Life Path export.")

    name = ""
    background = age_label = career = interest = faction = morph_name = ""
    flex = 1
    flex_rerolls = 0
    section = ""
    aptitudes: dict[str, int] = {}
    derived: dict[str, int] = {}
    skills: dict[str, int] = {}
    know_skills: dict[str, int] = {}
    rep: dict[str, int] = {}
    traits: list[dict[str, Any]] = []
    sleights: list[dict[str, Any]] = []
    languages: list[str] = []
    motivations: list[str] = []
    campaign_pack = profession_pack = ""
    gear: list[dict[str, Any]] = []
    events_block: list[str] = []

    for raw_line in text.splitlines():
        line_s = raw_line.strip()
        if not line_s:
            continue
        if not name:
            m = _TITLE_RE.match(line_s)
            if m:
                name = m.group("name").strip()
                name = re.sub(r"\s*[—-]\s*EP2e Life Path\s*$", "", name, flags=re.IGNORECASE).strip()
                continue
        sec = _SECTION_RE.match(line_s)
        if sec:
            section = sec.group("title").strip().lower()
            continue
        if section == "":
            kv = _KV_RE.match(line_s)
            if kv:
                key = kv.group("key").strip().lower()
                value = kv.group("value").strip()
                if key == "background":
                    background = value
                elif key == "age":
                    age_label = value
                elif key == "career":
                    career = value
                elif key == "interest":
                    interest = value
                elif key == "faction":
                    faction = value
                elif key == "morph":
                    morph_name = "" if value in ("—", "-", "") else value
                elif key == "flex":
                    flex_match = _FLEX_RE.search(value)
                    if flex_match:
                        flex = int(flex_match.group(1))
                        flex_rerolls = int(flex_match.group(2))
                    else:
                        m2 = _FLEX_FALLBACK_RE.search(value)
                        flex = int(m2.group(1)) if m2 else 1
            continue
        if section.startswith("events"):
            if line_s.lower().startswith("- _no events"):
                events_block = []
            else:
                events_block.append(raw_line.rstrip())
            continue

        if section.startswith("aptitudes"):
            m = _APTITUDES_RE.match(line_s)
            if m:
                aptitudes = {
                    "cog": int(m.group("cog")),
                    "int": int(m.group("int")),
                    "ref": int(m.group("ref")),
                    "sav": int(m.group("sav")),
                    "som": int(m.group("som")),
                    "wil": int(m.group("wil")),
                }
                derived = {
                    "initiative": int(m.group("init")),
                    "lucidity": int(m.group("luc")),
                    "trauma_threshold": int(m.group("tt")),
                    "insanity_rating": int(m.group("ir")),
                }
            continue

        if section.startswith("active skills"):
            m = _ACTIVE_RE.match(line_s)
            if m:
                skills[m.group("name").strip()] = int(m.group("base"))
            continue

        if section.startswith("know skills"):
            m = _KNOW_RE.match(line_s)
            if m:
                know_skills[m.group("name").strip()] = int(m.group("base"))
            continue

        if section.startswith("reputations"):
            m = _REP_RE.match(line_s)
            if m:
                rep[m.group("name").strip()] = int(m.group("value"))
            continue

        if section.startswith("traits"):
            m = _TRAIT_RE.match(line_s)
            if m:
                traits.append({"name": m.group("name").strip(), "level": int(m.group("level"))})
                continue
            m = _SLEIGHT_RE.match(line_s)
            if m:
                sleights.append({"name": m.group("name").strip(), "type": m.group("type").strip()})
            continue

        if section.startswith("motivations"):
            kv = _KV_RE.match(line_s)
            if kv:
                key = kv.group("key").strip().lower()
                value = kv.group("value").strip()
                if key == "languages" and value:
                    languages = [p.strip() for p in value.split(",") if p.strip()]
                elif key == "motivations" and value:
                    motivations = [p.strip() for p in value.split(",") if p.strip()]
            continue

        if section.startswith("starting gear"):
            kv = _KV_RE.match(line_s)
            if kv:
                key = kv.group("key").strip().lower()
                value = kv.group("value").strip()
                if key == "campaign pack":
                    campaign_pack = "" if value in ("—", "-") else value
                elif key == "profession pack":
                    profession_pack = "" if value in ("—", "-") else value
            else:
                m = _GEAR_LINE_RE.match(line_s)
                if m and m.group("value").strip() not in ("—", "-"):
                    gear.append({"name": m.group("value").strip()})
            continue
    if not name:
        raise ValueError("That file does not look like an EP2e Life Path export (missing title).")
    if not aptitudes:
        raise ValueError("That Life Path export has no aptitudes — parsing failed.")

    bg_group, bg_sub = _split_group_sub(background)
    career_group, career_sub = _split_group_sub(career)

    return {
        "character_name": name[:160],
        "notes": ("## History & Events\n" + "\n".join(events_block)) if events_block else "",
        "state": {
            "character_name": name[:160],
            "background_group": bg_group,
            "background_sub": bg_sub,
            "career_group": career_group,
            "career_sub": career_sub,
            "interest": interest,
            "faction": faction,
            "age_label": age_label,
            "flex_total": flex,
            "flex_rerolls_remaining": flex_rerolls,
            "aptitudes": aptitudes,
            "derived": derived,
            "skills": skills,
            "know_skills": know_skills,
            "rep": rep,
            "traits": traits,
            "sleights": sleights,
            "languages": languages,
            "motivations": motivations,
            "motivations_pool": motivations,
            "morph": {"name": morph_name} if morph_name else {},
            "gear_pack_campaign": campaign_pack,
            "gear_pack_profession": profession_pack,
            "gear": gear,
            "history": [],
        },
    }


def save_lifepath_import(user, text: str, *, dossier_id: int | str | None = None):
    """Parse a Life Path markdown export and save it as a GeneratedCharacter.

    The same `life_path` envelope the wizard's finalize writes is rebuilt:
    a completed LifepathSession plus its GeneratedCharacter (source_system =
    'life_path'), with the event trail stored in the sheet's notes section.
    Returns the GeneratedCharacter instance.
    """
    from django.core.exceptions import ValidationError  # noqa: F401

    from spacemarches.models import CharacterDossier, GeneratedCharacter, LifepathSession
    from spacemarches.services.lifepath_service import finalize_and_export_session

    parsed = parse_lifepath_markdown(text)
    name = str(parsed["character_name"]).strip()[:160]

    dossier_obj = None
    has_dossier_arg = dossier_id is not None and str(dossier_id).strip() != ""
    if has_dossier_arg:
        try:
            dossier_pk = int(str(dossier_id).strip())
        except (TypeError, ValueError):
            raise ValueError("Dossier link is not a valid id.")
        dossier_obj = CharacterDossier.objects.filter(pk=dossier_pk, user=user).first()
        if dossier_obj is None:
            raise ValueError("Dossier not found.")

    session = LifepathSession(
        user=user,
        character_name=name,
        status=LifepathSession.STATUS_COMPLETED,
        current_step=15,
        state=parsed["state"],
        dossier=dossier_obj,
    )
    session.save()
    session, gen_char = finalize_and_export_session(session, user=user, character_name=name)
    if not isinstance(gen_char, GeneratedCharacter):
        raise ValueError("Life-Path import produced no sheet.")

    notes = str(parsed.get("notes") or "").strip()
    if notes:
        gen_char.notes = notes
        gen_char.save(update_fields=["notes", "updated_at"])
    return gen_char
