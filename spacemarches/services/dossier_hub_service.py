"""The dossier hub: one character's holding cell and its catalogue of explorations.

A ``CharacterDossier`` is the authoritative record for a character. Everything
else is an *extension* of that character, explored on its own page and nested
under the hub:

* the profile questionnaire answers (the original intake interview),
* one or more Eclipse Phase censuses,
* the narrative rail (mission logs, debriefs, throughlines, branches),
* point-buy sheets and their clearance-tiered files.

This module is the registry that decides what the hub offers and reports each
instrument's state. Adding a new instrument — a scenario-path interview, say — is
one builder here plus one template card, not a new navigation story.
"""
from __future__ import annotations

from typing import Any

from spacemarches.models import CharacterDossier, GeneratedCharacter, LifepathSession
from spacemarches.services.census_service import compute_census_stats
from spacemarches.services.clearance_service import clearance_state
from spacemarches.services.condition_service import character_state

CATEGORY_QUESTIONNAIRES = "Questionnaires"
CATEGORY_SCENARIO_PATHS = "Scenario paths"
CATEGORY_RECORDS = "Records"
CATEGORY_ORDER = (CATEGORY_QUESTIONNAIRES, CATEGORY_SCENARIO_PATHS, CATEGORY_RECORDS)

TONE_OK = "ok"
TONE_WARN = "warn"
TONE_MUTED = "muted"
TONE_SEALED = "sealed"


def _plural(noun: str) -> str:
    """The plural of one noun, by the rule its last word follows.

    D89.1 (2026-12-16): the first version of the count label simply appended an "s", which is
    right for "writeup" and wrong for two of the five nouns this row shows -- a fresh record
    read "0 censuss" and "0 rail entrys". No pin read a plural at all: every count pin in D89
    used a fixture with one of something, so only the singular was ever asserted, and a live
    walk found the plural. The walk found it, not the suite.

    The rule lives on the last word rather than a table of whole nouns, because a table only
    covers the nouns someone remembered -- "rail entry" is right here without being listed.
    """
    word = noun.rsplit(" ", 1)[-1].rsplit("-", 1)[-1]
    if word.endswith(("s", "x", "z", "ch", "sh")):
        return noun + "es"
    if len(word) > 1 and word.endswith("y") and word[-2] not in "aeiou":
        return noun[:-1] + "ies"
    return noun + "s"


def _count_label(count: int, noun: str) -> str:
    """One count and its noun, agreeing with each other: "1 writeup", "2 writeups".

    D89 (2026-12-16): the hub's count row is one sentence, so it has to agree with itself.
    Before this the row said "1 sheets" and "1 BIO files" -- the number and the noun were
    written apart, and nothing corrected them for the singular.
    """
    return f"{count} {noun}" if count == 1 else f"{count} {_plural(noun)}"


def _chips(*pairs) -> list[dict[str, Any]]:
    """Count chips worth showing. A "0 sealed" badge is noise, not information."""
    return [{"label": label, "value": value} for label, value in pairs if value]


def _gate_counts(items, request, viewer) -> tuple[int, int]:
    """(cleared, sealed) for a block list, without logging anything.

    The hub is a summary surface, so it must not fabricate Storyteller reads in
    the security log just by being loaded.
    """
    cleared = sealed = 0
    for obj in items:
        if clearance_state(obj, request, viewer)["allowed"]:
            cleared += 1
        else:
            sealed += 1
    return cleared, sealed


def _census_entries(censuses, *, census_url) -> list[dict[str, Any]]:
    entries = []
    for census in censuses:
        stats = compute_census_stats(census)
        answered = stats.get("answered_count") or 0
        total = stats.get("total_questions") or 0
        pct = stats.get("completion_percent") or 0
        entries.append(
            {
                "label": census.character_name,
                "url": census_url(census),
                "state": f"{answered}/{total} answered ({pct}%)",
                "tone": TONE_OK if answered else TONE_MUTED,
                "meta": [
                    census.get_narrative_voice_display(),
                    f"updated {census.updated_at:%Y-%m-%d}",
                    "shared" if census.public_view else "",
                ],
            }
        )
    return entries


def _questionnaire_instrument(
    *, stats: dict[str, Any], url: str, export_url: str, is_character_record: bool = True
) -> dict[str, Any]:
    whom = "who this character is" if is_character_record else "what this record is"
    answered = stats.get("answered_count") or 0
    core_answered = stats.get("core_answered") or 0
    core_total = stats.get("core_total") or 0
    total = stats.get("total_questions") or 0
    pct = stats.get("completion_percent") or 0
    if not answered:
        state, tone = "Not started", TONE_MUTED
    elif core_answered < core_total:
        state, tone = f"{core_answered}/{core_total} core answered", TONE_WARN
    else:
        state, tone = f"{core_answered}/{core_total} core answered", TONE_OK
    return {
        "key": "profile_questionnaire",
        "category": CATEGORY_QUESTIONNAIRES,
        "kind": "Questionnaire",
        "label": "Profile Questionnaire",
        "summary": (
            f"The intake interview: the questions that narrativize {whom}, "
            "answered question by question with a temporal tag per entry."
        ),
        "state": f"{state} · {answered}/{total} answers ({pct}%)",
        "tone": tone,
        "primary_url": url,
        "primary_label": "Open questionnaire" if answered else "Begin questionnaire",
        "actions": [
            {"label": "Export Markdown", "url": export_url},
            {"label": "Export incl. GM Only", "url": f"{export_url}?include_private=1"},
        ],
        "entries": [],
    }


def _census_instrument(
    *,
    censuses: list,
    census_url,
    start_url: str,
    is_owner: bool,
    is_character_record: bool = True,
) -> dict[str, Any]:
    subject = "this character" if is_character_record else "this record"
    entries = _census_entries(censuses, census_url=census_url)
    if entries:
        state = f"{len(entries)} on file"
        tone = TONE_OK
    else:
        state, tone = "None yet", TONE_MUTED
    instrument = {
        "key": "census",
        "category": CATEGORY_QUESTIONNAIRES,
        "kind": "Questionnaire",
        "label": "Eclipse Phase Census",
        "summary": (
            "The community's guided chapter-by-chapter walkthrough — the wide-angle "
            "questionnaire that sits alongside the intake interview."
        ),
        "state": state,
        "tone": tone,
        "primary_url": entries[0]["url"] if entries else (start_url if is_owner else ""),
        "primary_label": "Open census" if entries else ("Start a census" if is_owner else ""),
        "actions": (
            [{"label": f"New census for {subject}", "url": start_url}]
            if is_owner and entries
            else []
        ),
        "entries": entries,
        "entry_label": "Censuses on file",
        "empty_note": f"No census has been started for {subject} yet.",
        "start_url": start_url,
        "can_start": is_owner,
    }
    return instrument


def _lifepath_entries(sessions, *, session_url) -> list[dict[str, Any]]:
    entries = []
    for session in sessions:
        history = (session.state or {}).get("history") or []
        events = len(history) if isinstance(history, list) else 0
        step = session.current_step or 0
        done = session.status == LifepathSession.STATUS_COMPLETED
        entries.append(
            {
                "label": session.character_name,
                "url": session_url(session),
                "state": f"{events} events" if events else "no events yet",
                "tone": TONE_OK if done else TONE_MUTED,
                "meta": [
                    session.get_status_display(),
                    f"Step {step}/15",
                    f"updated {session.updated_at:%Y-%m-%d}",
                ],
            }
        )
    return entries


def _lifepath_instrument(
    *,
    sessions: list,
    session_url,
    start_url: str,
    is_owner: bool,
    is_character_record: bool = True,
    has_character: bool = False,
) -> dict[str, Any]:
    subject = "this character" if is_character_record else "this record"
    """The character's Life-Path walkthrough(s).

    A walkthrough is a scenario path: it is where the character's chronology was
    rolled -- youth, the Fall, career, the events and incidents that later become
    mission logs. It keeps its own page (the wizard) and is listed here so the hub
    can reach it, the same way it reaches censuses and sheets.
    """
    entries = _lifepath_entries(sessions, session_url=session_url)
    in_progress = sum(1 for s in sessions if s.status == LifepathSession.STATUS_IN_PROGRESS)
    total_events = sum(
        len((s.state or {}).get("history") or [])
        for s in sessions
        if isinstance((s.state or {}).get("history"), list)
    )
    if entries:
        state = f"{len(entries)} on file"
        tone = TONE_OK
        if in_progress:
            state += f" · {in_progress} in progress"
            tone = TONE_WARN
    else:
        state, tone = "None yet", TONE_MUTED
    return {
        "key": "lifepath",
        "category": CATEGORY_SCENARIO_PATHS,
        "kind": "Scenario path",
        "label": "Life Path",
        "summary": (
            f"The fifteen-step EP2e walkthrough that rolled {subject}'s chronology: "
            "youth, the Fall, career, and the events that feed the narrative rail."
        ),
        "state": state,
        "tone": tone,
        "primary_url": entries[0]["url"] if entries else (start_url if is_owner else ""),
        "primary_label": "Open walkthrough" if entries else ("Start a walkthrough" if is_owner else ""),
        # D118 (2026-12-22): the card no longer offers "New walkthrough for {subject}" once the
        # record has a character. It offered it exactly when a walkthrough already existed -- the
        # door the duplicate characters came through. The primary stays: with no walkthrough to
        # open, "Start a walkthrough" is the honest entry to the first one, and a walkthrough on a
        # record that already has a character is a fork, which Ari wants available.
        "actions": (
            [{"label": f"New walkthrough for {subject}", "url": start_url}]
            if is_owner and entries and not has_character
            else []
        ),
        "chips": _chips(
            ("completed", sum(1 for s in sessions if s.status == LifepathSession.STATUS_COMPLETED)),
            ("in progress", in_progress),
            ("events logged", total_events),
        ),
        "entries": entries,
        "entry_label": "Walkthroughs on file",
        "empty_note": f"No Life-Path walkthrough has been run for {subject} yet.",
        "start_url": start_url,
        "can_start": is_owner,
    }


def _rail_instrument(
    *,
    events: list,
    cleared: int,
    sealed: int,
    review_url: str,
    console_url: str,
    is_owner: bool,
    is_character_record: bool = True,
) -> dict[str, Any]:
    owner = "The character's" if is_character_record else "The record's"
    their = "their" if is_character_record else "its"
    by_kind: dict[str, int] = {}
    for event in events:
        by_kind[event.kind] = by_kind.get(event.kind, 0) + 1
    branches = by_kind.get("fork", 0)
    published = sum(1 for event in events if event.is_published)
    if not events:
        state, tone = "Nothing logged", TONE_MUTED
    else:
        state = f"{len(events)} entries · {published} published"
        tone = TONE_OK
        if sealed:
            state += f" · {sealed} sealed"
            tone = TONE_WARN
    actions = []
    if is_owner:
        actions.append({"label": "Bucket console (author the rail)", "url": console_url})
    return {
        "key": "narrative_rail",
        "category": CATEGORY_SCENARIO_PATHS,
        "kind": "Scenario path",
        "label": "Narrative Rail",
        "summary": (
            f"{owner} path through {their} scenarios: mission logs, debriefs and "
            "throughlines, including branches where a scenario forked."
        ),
        "state": state,
        "tone": tone,
        "primary_url": review_url,
        "primary_label": "Open published rail",
        "actions": actions,
        "chips": _chips(
            ("mission logs", by_kind.get("mission_log", 0)),
            ("debriefs", by_kind.get("debrief", 0)),
            ("throughlines", by_kind.get("throughline", 0)),
            ("branches", branches),
            ("sealed", sealed),
        ),
        "entries": [],
    }


def _records_instrument(
    *,
    sections: list,
    overlays: list,
    cleared_blocks: int,
    sealed_blocks: int,
    cleared_overlays: int,
    sealed_overlays: int,
    console_url: str,
    review_url: str,
    is_owner: bool,
) -> dict[str, Any]:
    total = len(sections) + len(overlays)
    if not total:
        state, tone = "No writeups yet", TONE_MUTED
    else:
        state = f"{_count_label(len(sections), 'writeup')} · {_count_label(len(overlays), 'hidden sub-sheet')}"
        tone = TONE_OK
        if sealed_blocks or sealed_overlays:
            state += f" · {sealed_blocks + sealed_overlays} sealed from you"
            tone = TONE_WARN
    actions = []
    if is_owner:
        actions.append({"label": "Bucket console (author files)", "url": console_url})
    actions.append({"label": "Public review", "url": review_url})
    return {
        "key": "clearance_files",
        "category": CATEGORY_RECORDS,
        "kind": "Record",
        "label": "Clearance-Tiered Files",
        "summary": (
            "SCP-style BIO blocks and hidden sub-sheets. Each carries its own lock, and "
            "sealed ones are stripped server-side before they reach a viewer."
        ),
        "state": state,
        "tone": tone,
        "primary_url": console_url if is_owner else review_url,
        "primary_label": "Bucket console" if is_owner else "Public review",
        "actions": actions,
        "chips": _chips(
            ("visible to you", cleared_blocks + cleared_overlays),
            ("sealed from you", sealed_blocks + sealed_overlays),
        ),
        "entries": [],
    }


def _sheet_entries(sheet_states: list[dict[str, Any]], *, sheet_url) -> list[dict[str, Any]]:
    entries = []
    for item in sheet_states:
        sheet: GeneratedCharacter = item["sheet"]
        summary = sheet.summary if isinstance(sheet.summary, dict) else {}
        protection = item["protection"]
        if not item["visible"]:
            entries.append(
                {
                    "label": "Sealed Sheet",
                    "url": "",
                    "state": protection["reason"] or "Protected",
                    "tone": TONE_SEALED,
                    "meta": [],
                }
            )
            continue
        meta = [
            sheet.get_source_system_display(),
            sheet.get_status_display(),
            "public" if sheet.public_view else "private",
        ]
        concept = summary.get("concept")
        # "Sheet on file" is a claim about a `Sheet` row, while this loop walks
        # `GeneratedCharacter` rows. A character exists from the moment it is created; its sheet
        # begins with its first written line (D77). Calling a character with no sheet "on file"
        # is the conflation D79 took out of this card.
        if concept:
            state_label = concept
        elif item.get("has_sheet"):
            state_label = "Sheet on file"
        else:
            state_label = "No sheet yet"
        entries.append(
            {
                "label": sheet.character_name,
                "url": sheet_url(sheet),
                "state": state_label,
                "tone": TONE_OK if sheet.status == GeneratedCharacter.STATUS_COMPLETED else TONE_WARN,
                "meta": [m for m in meta if m],
            }
        )
    return entries


def _sheet_instrument(
    *,
    sheets: list,
    sheet_states: list[dict[str, Any]],
    sheet_url,
    roster_url: str,
    meshnet_url: str,
    is_owner: bool,
    primary_sheet=None,
    primary_has_sheet: bool = False,
    primary_visible: bool = True,
    is_character_record: bool = True,
) -> dict[str, Any]:
    entries = _sheet_entries(sheet_states, sheet_url=sheet_url)
    if not sheets:
        state, tone = "No sheets linked", TONE_MUTED
    else:
        completed = sum(1 for ch in sheets if ch.status == GeneratedCharacter.STATUS_COMPLETED)
        state = f"{len(sheets)} linked · {completed} completed"
        tone = TONE_OK
    # The MeshNet door opens *this* character. A bare builder is not the door a character's own
    # page should offer -- and it is the door the duplicate sheets came through, because an empty
    # MeshNet has no identity to hand back and mints a new one.
    sheet_meshnet_url = meshnet_url
    if primary_sheet is not None:
        identity = (
            f"&external_id={primary_sheet.external_id}" if primary_sheet.external_id else ""
        )
        sheet_meshnet_url = f"{meshnet_url}?load={primary_sheet.pk}{identity}"

    actions = [{"label": "Open MeshNet", "url": sheet_meshnet_url}]
    if is_owner:
        actions.append({"label": "Manage roster", "url": roster_url})

    if is_owner and primary_sheet is not None:
        # For the owner of a sheet the action is the point of the card: the roster is an
        # inventory, and being sent to an inventory from a character's own page is the detour
        # this hub exists to remove.
        if primary_has_sheet or not primary_visible:
            primary_url, primary_label = sheet_meshnet_url, "Open in MeshNet"
            actions = [{"label": "Manage roster", "url": roster_url}]
        else:
            # No sheet yet, and this viewer may read it, so there is nothing in MeshNet to open.
            # The surface that already works is the server's own sheet page, where the first line
            # written on it starts the sheet (D77); MeshNet stays an action beside it rather than
            # the door in front of it (D79). `primary_visible` is the embed service's opinion,
            # because the hub links only what that service would open.
            primary_url, primary_label = sheet_url(primary_sheet), "Start the sheet"
    elif is_owner:
        primary_url, primary_label = roster_url, "Manage roster"
    elif entries:
        primary_url, primary_label = entries[0]["url"], "Open a sheet"
    else:
        primary_url, primary_label = sheet_meshnet_url, "Open in MeshNet"

    return {
        "key": "sheets",
        "category": CATEGORY_RECORDS,
        "kind": "Record",
        "label": "Point-Buy Sheets",
        "summary": (
            "The mechanical side of the same character, held in MeshNet and embedded here "
            "as a read-only sheet the server clears for each viewer."
            if is_character_record
            else "Sheets belong to characters, and no character stands behind this "
            "record yet."
        ),
        "state": state,
        "tone": tone,
        "primary_url": primary_url,
        "primary_label": primary_label,
        "actions": actions,
        "entries": entries,
        "entry_label": "Linked sheets",
        "empty_note": "No point-buy sheet is linked to this dossier yet.",
    }


def _character_state(primary_sheet) -> dict[str, Any] | None:
    """The character's durable state, when a sheet carries one.

    Coarse and narratively driven on purpose -- one condition, not a wound track -- and the hub
    is the surface that shows it without making a reader open the sheet to find out.
    """
    if primary_sheet is None:
        return None
    return character_state(primary_sheet)


def build_dossier_hub(
    request,
    dossier,
    *,
    console: dict[str, Any],
    urls: dict[str, str],
    stats: dict[str, Any],
) -> dict[str, Any]:
    """Assemble the hub's instrument catalogue for one viewer.

    ``console`` is the shared dossier console context (protection, sheet states,
    security log, admin reassignment) and ``urls`` the resolved route set, so the
    hub and the questionnaire page agree on every link.
    """
    viewer = request.user if request.user.is_authenticated else None
    is_owner = console["is_owner_view"]
    # The signal is the record's declared kind, not whether a character row exists yet: a
    # dossier whose kind is "character" is described as one from the moment it is made, and a
    # location or a threat never is. The instruments stay on offer either way -- they are
    # per-record -- and only their copy changes (D83).
    is_character_record = dossier.record_kind == CharacterDossier.RECORD_CHARACTER

    sections = list(dossier.sections.all())
    overlays = list(dossier.secret_overlays.select_related("character").all())
    events = list(dossier.timeline_events.all())

    cleared_blocks, sealed_blocks = _gate_counts(sections, request, viewer)
    cleared_overlays, sealed_overlays = _gate_counts(overlays, request, viewer)
    _, sealed_events = _gate_counts(events, request, viewer)

    instruments = [
        _questionnaire_instrument(
            stats=stats,
            url=urls["questionnaire"],
            export_url=urls["export"],
            is_character_record=is_character_record,
        ),
        _census_instrument(
            censuses=console["linked_censuses"],
            census_url=urls["census"],
            start_url=urls["census_start"],
            is_owner=console["can_start_census"],
            is_character_record=is_character_record,
        ),
        _rail_instrument(
            events=events,
            cleared=cleared_blocks,
            sealed=sealed_events,
            review_url=urls["review"],
            console_url=urls["console"],
            is_owner=is_owner,
            is_character_record=is_character_record,
        ),
        _lifepath_instrument(
            sessions=console["linked_lifepath_sessions"],
            session_url=urls["lifepath_session"],
            start_url=urls["lifepath_start"],
            is_owner=is_owner,
            is_character_record=is_character_record,
            has_character=bool(console["linked_characters"]),
        ),
        _sheet_instrument(
            sheets=console["linked_characters"],
            sheet_states=console["sheet_states"],
            sheet_url=urls["sheet"],
            roster_url=urls["roster"],
            meshnet_url=urls["meshnet"],
            is_owner=is_owner,
            primary_sheet=console.get("primary_sheet"),
            primary_has_sheet=console.get("primary_has_sheet", False),
            primary_visible=console.get("primary_visible", True),
            is_character_record=is_character_record,
        ),
        _records_instrument(
            sections=sections,
            overlays=overlays,
            cleared_blocks=cleared_blocks,
            sealed_blocks=sealed_blocks,
            cleared_overlays=cleared_overlays,
            sealed_overlays=sealed_overlays,
            console_url=urls["console"],
            review_url=urls["review"],
            is_owner=is_owner,
        ),
    ]
    return {
        "state": _character_state(console["primary_sheet"]),
        "instruments": instruments,
        "categories": [
            {
                "label": name,
                "instruments": [i for i in instruments if i["category"] == name],
            }
            for name in CATEGORY_ORDER
            if any(i["category"] == name for i in instruments)
        ],
        "counts": {
            "sections": len(sections),
            "overlays": len(overlays),
            "events": len(events),
            "censuses": len(console["linked_censuses"]),
            "sheets": len(console["linked_characters"]),
            "sealed": sealed_blocks + sealed_overlays + sealed_events,
            # D89: the row's own labels, so the template does not have to join a number and a
            # noun apart. The raw counts stay above for anything that counts rather than shows.
            "sheets_label": _count_label(len(console["linked_characters"]), "sheet"),
            "censuses_label": _count_label(len(console["linked_censuses"]), "census"),
            "writeups_label": _count_label(len(sections), "writeup"),
            "sub_sheets_label": _count_label(len(overlays), "hidden sub-sheet"),
            "rail_label": _count_label(len(events), "rail entry"),
        },
    }
