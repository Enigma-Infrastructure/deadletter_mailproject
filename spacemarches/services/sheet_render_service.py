"""The sheet as the server renders it: a document in, HTML out.

The authoritative read. A sheet has to be readable on its own terms -- pasted into a channel,
crawled, printed, exported, opened with the bundle's script blocked -- so the *server* renders
it, and this is that renderer (`docs/play-layer.md` Q13, recommendation (A): server-rendered
fragments, with the bundle swapping blocks in when it is there to do so).

Four properties are the whole point, and each one has a test:

* **It takes a document, not a character.** A revision's stored state renders from itself, so a
  sheet taken last week looks like a sheet instead of a row in a history table
  (`docs/sheet-lifecycle-model.md`). This is also what lets it be the embed's fallback and the
  export renderer: one renderer, several doors.
* **It is tolerant.** The documents are not one shape and an unfamiliar one is not an error.
  Every reader here is defensive, nothing raises, and a document nothing can be read from still
  renders -- as a page that says so. Whatever could not be read is *named* rather than quietly
  dropped, because a silent omission reads as "this sheet does not have that", which is a
  different and usually false claim (`docs/play-layer.md` Q9).
* **The rules are the authority for what a number means** (Q17). Aptitude checks and the four
  derived numbers are computed from the aptitudes by the rules in `sheet_stat_service`; where the
  document states one of them and *disagrees*, both are shown instead of one silently winning.
* **Names come from data, never from guesswork.** A design is named from the document's own packs
  and then from the designs this server ships with. When neither can name it the sheet says so
  and shows a placeholder that cannot be mistaken for a name -- never the raw uid, which is a
  wrong answer wearing a right one's clothes.

Clearance is deliberately **not** one of this renderer's arguments. It is asked once, before any
document arrives, by the service that owns the door -- `sheet_embed_service.sheet_visibility` is
the choke point, and `sheet_embed_payload` is the only place a viewer's standing turns into a
document. Handing a viewer in here as well would spread one authorization rule across every call
site and invite a second, disagreeing copy of it; so the contract is narrower and easier to keep:
this draws the document it is *given*, and the caller has already established who may be given it.

It renders *fragments*, not pages: the block the bundle swaps in later is the block this
produced, addressed by the same name. `SHEET_FRAGMENTS` is the whole list and is the only way to
reach a template from outside, so a fragment name arriving over the wire can never name a
template this module does not already know by name.
"""

from django.template.loader import render_to_string
from django.utils.safestring import mark_safe

from spacemarches.markdown_utils import render_markdown_inline_safe
from spacemarches.services.content_kind_service import collection_sections
from spacemarches.services.character_sync_service import (
    _placeholder_name,
    design_display_name,
    plain_text,
)
from spacemarches.services.sheet_stat_service import (
    APTITUDE_CHECK_MULTIPLIER,
    APTITUDE_KEYS,
    APTITUDE_LABELS,
    aptitudes,
    aptitude_checks,
    derived_stats,
    raw_document,
    stated_aptitude_checks,
)

#: Fragment name -> template. The named set of things the bundle may swap (Q13). A name not in
#: here is not a fragment, so no request can name a template of its choosing.
SHEET_FRAGMENTS = {
    "sheet": "spacemarches/sheet/sheet.html",
    "gaps": "spacemarches/sheet/_gaps.html",
    "identity": "spacemarches/sheet/_identity.html",
    "numbers": "spacemarches/sheet/_numbers.html",
    "skills": "spacemarches/sheet/_skills.html",
    "reputations": "spacemarches/sheet/_reputations.html",
    "readouts": "spacemarches/sheet/_readouts.html",
}

#: A collection the record and the wire name differently: the export writes `substrains` and the
#: component's own schema writes `subStrains` (`sheet_embed_service._POINT_BUY_KEYS_TO_MESHNET` is the
#: same pair, the other way round). One box, two names, so a reader has to answer to either. D100's
#: walk is why: the page's read is handed the *remapped* document and the list asked for the stored
#: spelling, so an async's box showed on no page at all. A pin asserts this agrees with the serving
#: map, so the two cannot drift apart.
FIELD_ALIASES: dict[str, str] = {"substrains": "subStrains", "subStrains": "substrains"}

#: Fields this readout does **not** repeat because another part of the same view already states them:
#: the numbers panel reads the aptitudes, the skills section reads the skills, and the identity stripe
#: reads the name, concept, ego type and the rest. D101.
ALREADY_SHOWN = frozenset(
    {
        "aptitudes",
        "skills",
        "reputations",
        "flexPoints",
        "name",
        "fullName",
        "concept",
        "egoType",
        "gender",
        "description",
        "museName",
    }
)

#: The builder's own state rather than the character's: which step the wizard is on, the block the
#: component is configured with, the block of design packs it hydrates from, and the revision stamps.
#: This -- plus `ALREADY_SHOWN` above -- is the **whole** of what a sheet read leaves out, and it is
#: deliberate and written down (D101, §111): everything else the document carries is shown, under its
#: own name if no list names it, because "the page does not show X" must not be found by walking again.
PROCESS_FIELDS = frozenset(
    {"currentStep", "config", "packs", "dependencyPacks", "type", "revision", "createdAt", "revisedAt"}
)

#: Readout sections, in sheet order: (source field in the document, heading).
#: The document's design collections. **One list, two readers**: this module renders a section per
#: entry, and `sheet_entry_service` reads the same list into rows, so a collection cannot be readable
#: on one side and invisible on the other. A collection missing from here is not shown *and* not
#: stored as lines -- which is exactly what `substrains` was until D100, when an async's box showed on
#: no page and could not be written as a line either.
#:
#: Three collections are deliberately not here and are read by their own code below, because they are
#: not one homogeneous list: `languages` (bare strings), `motivations` (a cause and a stance) and
#: `skillPacks` (four named slots). They *are* shown; the list above is only the design collections
#: that share one shape. (§108.1 said the sheet's read had no key for skill packs -- that was measured
#: off the view model's top-level keys rather than off the sections, and it is wrong in place.)
#: The collections the readout shows, **in the reader's own order** -- which collections a sheet shows
#: first is a presentation decision, and a card legitimately differs. Since D110.1 this is a tuple of
#: **document fields** and the heading for each comes from the one vocabulary
#: (`content_kind_service.collection_sections`), so one collection cannot be called two things on two
#: surfaces. Measured 2026-12-19, it was: this page said "Traits" and "Sleights" where a card said
#: "Ego Traits" and "Psi Sleights". The more informative word won, and the card's labels did not change.
READOUT_FIELDS: tuple[str, ...] = (
    # D100, Ari's word for it: a sub-strain maps into an async power box -- `pointBuy.substrains`, the
    # box the Foundry documents already carry.
    "morphs",
    "egoTraits",
    "sleights",
    "substrains",
    "gear",
)


def fragments() -> tuple[str, ...]:
    """The fragment names a caller may ask for, outermost first."""
    return tuple(SHEET_FRAGMENTS)


def _halves(document) -> tuple[dict, dict]:
    """The two halves of a document, each an empty dict when it is not there.

    A bare point-buy half counts as a document: the roller reads it that way
    (`sheet_stat_service._documents`) and the two must not disagree about what a sheet is.
    """
    raw = raw_document(document)
    if "pointBuy" not in raw and "lifePath" not in raw:
        return (raw, {})
    point_buy = raw.get("pointBuy")
    life_path = raw.get("lifePath")
    sheet = life_path.get("sheet") if isinstance(life_path, dict) else None
    return (
        point_buy if isinstance(point_buy, dict) else {},
        sheet if isinstance(sheet, dict) else {},
    )


def _number(value):
    """A number worth showing, or None. A bool is not a number here, whatever Python says."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return int(value)


def _uid_of(entry, fallback: str = "") -> str:
    """The design uid an entry points at, whether it is wrapped in ``design`` or not."""
    if not isinstance(entry, dict):
        return fallback
    for holder in (entry.get("design"), entry):
        if not isinstance(holder, dict):
            continue
        uid = holder.get("uid") or holder.get("id")
        if isinstance(uid, str) and uid.strip():
            return uid.strip()
    return fallback


def _design_name(entry, packs: dict, uid: str = "", names: dict | None = None) -> str:
    """The design's own name, or ``""`` when nothing we hold can name it.

    The document's packs first (a custom name, and the names the document came with), then the
    designs shipped with this server, and then -- as of D90 -- our own table.

    **Corrected 2026-12-16 (D90).** This used to say it was "deliberately *not* the resolver's uid
    fallback". The half of that which still holds: a uid is never rendered as a name -- when
    nothing can name a design, `_placeholder_name` says so in words. What has changed is the end
    of the list, and the guard that went with it: a uid with no colon in it was refused outright,
    which is why a line stored under a bare id ("vW9OmZaWgoVjJyzo") and a corpus id
    ("ep-crb:autocook") both showed as placeholders on the sheet. The resolver now asks our table
    as well as the bundled export, so a design this site holds a row for is named rather than
    refused (Q19, decided 2026-12-16).

    ``names`` is the table's own index, handed in by whoever has a database to read it from. This
    function stays a pure function of the document, the packs and that index -- which is why the
    pins that render a sheet without a database still run.

    **2026-12-16 (D91).** The order of those three now lives in `character_sync_service`
    (`design_display_name`), because the rail's summaries and the summary the export reads have to
    answer the same way this does -- and they could not, while the rule was written here and the
    renderer imported them. This stays the renderer's own door to it.
    """
    return design_display_name(entry, packs, uid, names=names)


def _named_row(entry, packs: dict, fallback_uid: str = "", names: dict | None = None) -> dict:
    """One design on the sheet: its name when we can read one, a placeholder when we cannot.

    ``fallback_uid`` is the collection key, used only when the entry does not name itself.
    """
    uid = _uid_of(entry, fallback=fallback_uid)
    name = _design_name(entry, packs, uid, names)
    return {
        "name": name,
        "named": bool(name),
        "points": None,
        "identity": uid,
        "placeholder": "" if name else _placeholder_name(uid),
    }


def _design_rows(container, packs: dict, names: dict | None = None) -> list[dict]:
    """One row per design in a collection, named where we can name it.

    Anything unrecognised in there is skipped rather than reported: an unfamiliar shape is not
    read as a design, and is not read as a *missing* design either. A collection key counts as an
    identity only when it could be one -- ``m1`` is an instance key, ``activeSkill:ep-crb:x`` is
    not -- so a name is never guessed from a key that never claimed to be an identity.
    """
    if isinstance(container, dict):
        items = list(container.items())
    elif isinstance(container, (list, tuple)):
        items = [(None, value) for value in container]
    else:
        items = []

    rows: list[dict] = []
    for key, entry in items:
        fallback = key if isinstance(key, str) and ":" in key else ""
        if isinstance(entry, dict):
            row = _named_row(entry, packs, fallback_uid=fallback, names=names)
            row["points"] = _number(entry.get("points", entry.get("score")))
            rows.append(row)
        elif isinstance(entry, str) and entry.strip():
            rows.append(
                {"name": plain_text(entry), "named": True, "points": None, "identity": "", "placeholder": ""}
            )
    rows.sort(key=lambda row: (not row["named"], _row_label(row).casefold()))
    return rows


def _row_label(row) -> str:
    """The words a row is sorted and displayed by: its name, or the placeholder standing in."""
    return str(row.get("name") or row.get("placeholder") or "")


def _skill_rows(point_buy: dict, packs: dict, names: dict | None = None) -> list[dict]:
    """Every skill on the document, named ones and identity-keyed ones alike.

    The two shapes are not equal and are not shown as if they were: a skill stated as a name and
    a number is what it says it is, and an identity-keyed one carries a number we have and a name
    we may or may not be able to read. ``named`` says which happened, so the sheet can be honest
    about the difference.
    """
    skills = point_buy.get("skills")
    if not isinstance(skills, dict):
        return []
    rows: list[dict] = []
    for identity_key, value in skills.items():
        if isinstance(value, bool):
            continue
        if isinstance(value, (int, float)):
            rows.append(
                {
                    "name": str(identity_key),
                    "named": True,
                    "points": int(value),
                    "identity": "",
                    "placeholder": "",
                    "keyed": False,
                }
            )
        elif isinstance(value, dict):
            # The collection key is the skill's identity in this shape, so it stands in when the
            # entry itself does not carry one: the key is often all there is.
            row = _named_row(value, packs, fallback_uid=str(identity_key), names=names)
            row["points"] = _number(value.get("points", value.get("score")))
            row["keyed"] = True
            rows.append(row)
    rows.sort(
        key=lambda row: (
            not row["named"],
            _row_label(row).casefold(),
            -(row["points"] or 0),
        )
    )
    return rows


def _readouts(point_buy: dict, sheet: dict, packs: dict, names: dict | None = None) -> list[dict]:
    """The titled lists of things on the sheet: what it has, in the sheet's own words."""
    sections: list[dict] = []
    shown: set[str] = set()
    for field, heading in collection_sections(READOUT_FIELDS):
        container = None
        for name in (field, FIELD_ALIASES.get(field, "")):
            if not name:
                continue
            container = point_buy.get(name) or sheet.get(name)
            if isinstance(container, (dict, list, tuple)) and container:
                shown.add(name)
                break
            container = None
        if not container:
            continue
        rows = _design_rows(container, packs, names=names)
        if rows:
            sections.append({"heading": heading, "rows": rows})

    languages = point_buy.get("languages") or sheet.get("languages")
    if isinstance(languages, list):
        spoken = [plain_text(item) for item in languages if plain_text(item)]
        if spoken:
            sections.append(
                {
                    "heading": "Languages",
                    "rows": [
                        {"name": name, "named": True, "points": None, "placeholder": ""}
                        for name in spoken
                    ],
                }
            )

    motivations = point_buy.get("motivations")
    if isinstance(motivations, dict):
        rows = []
        for entry in motivations.values():
            if not isinstance(entry, dict):
                continue
            cause = plain_text(entry.get("cause")) or plain_text(entry.get("goal"))
            if not cause:
                continue
            if entry.get("supportCause") is True:
                cause = f"Support \u2014 {cause}"
            elif entry.get("supportCause") is False:
                cause = f"Oppose \u2014 {cause}"
            rows.append({"name": cause, "named": True, "points": None, "placeholder": ""})
        if rows:
            sections.append({"heading": "Motivations", "rows": rows})

    # D101: whatever else the document carries is shown under its own name, so a collection no list
    # here knows about cannot be invisible. `substrains` was that collection until this same slice,
    # and `expertTraining` -- real character data the premades hold -- still was.
    own_section = {"languages", "motivations", "skillPacks"}
    for key in sorted(set(point_buy) | set(sheet)):
        if key in shown or key in own_section or key in ALREADY_SHOWN or key in PROCESS_FIELDS:
            continue
        container = point_buy[key] if key in point_buy else sheet.get(key)
        if not isinstance(container, (dict, list, tuple)) or not container:
            continue
        rows = _design_rows(container, packs, names=names)
        if rows:
            shown.add(key)
            sections.append({"heading": key, "rows": rows})

    packs_used = point_buy.get("skillPacks")
    if isinstance(packs_used, dict):
        rows = []
        for slot in ("background", "career", "interest", "faction"):
            entry = packs_used.get(slot)
            if not isinstance(entry, dict):
                continue
            row = _named_row(entry, packs)
            row["slot"] = slot.capitalize()
            rows.append(row)
        if rows:
            sections.append({"heading": "Skill packs", "rows": rows})
    return sections


def _reputation_rows(point_buy: dict, packs: dict, names: dict | None = None) -> list[dict]:
    """Reputation scores, highest first: the sheet's standing with each network."""
    reputations = point_buy.get("reputations")
    if not isinstance(reputations, dict):
        return []
    rows = []
    for entry in reputations.values():
        if not isinstance(entry, dict):
            continue
        row = _named_row(entry, packs, names=names)
        row["points"] = _number(entry.get("score", entry.get("points")))
        row["tracked"] = bool(entry.get("isTracked"))
        rows.append(row)
    rows.sort(key=lambda row: (-(row["points"] or 0), _row_label(row).casefold()))
    return rows


def _description(point_buy: dict) -> tuple[str, bool]:
    """The description and whether it is rich text.

    ``h_``-tagged values are HTML by the app's own convention, so they are rendered through the
    archive's sanitiser rather than escaped into visible angle brackets. A value that was not
    tagged as rich text stays plain and is escaped by the template.
    """
    raw = point_buy.get("description")
    text = plain_text(raw)
    if not text:
        return "", False
    rich = isinstance(raw, str) and raw.strip().startswith("h_")
    if not rich:
        return text, False
    return mark_safe(render_markdown_inline_safe(text)), True  # noqa: S308 (sanitised above)


def _approach_name(key: str) -> str:
    """The approach an aptitude template's key names, for the sheet's own read (D99).

    Ari, on what a template leaves behind: *"afterwards, it's simply a 'Approach trope' on the
    character sheet."* The key is the shipped constant's spelling -- that is the vocabulary the sync
    door writes into `pointBuy.aptitudeTemplate` and the roster posts -- so its display name comes from
    the same constant, and this stays a pure function of the document that asks no database. An
    unknown key is shown as itself rather than swallowed.
    """
    from spacemarches.services.character_sync_service import APTITUDE_TEMPLATES

    for template in APTITUDE_TEMPLATES:
        if template["key"].casefold() == key.casefold():
            return template["name"]
    return key


def sheet_view(document, *, character=None, revision=None, names: dict | None = None) -> dict:
    """Everything the templates need to draw one sheet, and nothing they would have to decide.

    The view model is deliberately flat and mostly pre-formatted: the templates do not resolve
    names, apply rules or judge tolerance, so there is one implementation of each and it is
    testable without going through a page.

    ``names`` is the table's index of design ids to names (D90), for a caller that has a database
    and wants our own rows named on the sheet. Omitting it is not an error: the document and the
    bundled export still name everything they can, and what is left says so honestly.
    """
    raw = raw_document(document)
    point_buy, sheet = _halves(raw)
    packs = raw.get("packs") if isinstance(raw.get("packs"), dict) else {}

    points = aptitudes(raw)
    checks = aptitude_checks(raw)
    stated = stated_aptitude_checks(raw)
    aptitude_rows = [
        {
            "key": key,
            "label": APTITUDE_LABELS.get(key, key.upper()),
            "points": points.get(key),
            "check": checks.get(key),
            "stated_check": stated.get(key),
            "check_disagrees": (
                key in stated
                and points.get(key) is not None
                and stated[key] != points[key] * APTITUDE_CHECK_MULTIPLIER
            ),
        }
        for key in APTITUDE_KEYS
        if key in points or key in checks
    ]

    skills = _skill_rows(point_buy, packs, names=names)
    readouts = _readouts(point_buy, sheet, packs, names=names)
    unnamed = sum(1 for row in skills if not row["named"]) + sum(
        1 for section in readouts for row in section["rows"] if not row["named"]
    )

    document_name = plain_text(point_buy.get("name"))
    record_name = plain_text(getattr(character, "name", "")) if character is not None else ""
    description, description_is_rich = _description(point_buy)
    identity = [
        {"label": label, "value": value}
        for label, value in (
            ("Name", document_name or record_name),
            ("Full name", plain_text(point_buy.get("fullName"))),
            ("Concept", plain_text(point_buy.get("concept"))),
            ("Ego type", plain_text(point_buy.get("egoType"))),
            ("Gender", plain_text(point_buy.get("gender"))),
            ("Muse", plain_text(point_buy.get("museName"))),
        )
        if value
    ]
    if description:
        identity.append(
            {"label": "Description", "value": description, "rich": description_is_rich}
        )

    gaps: list[str] = []
    if not raw:
        gaps.append("This document carries no sheet data at all.")
    elif not points and not skills:
        gaps.append("No aptitudes or skills are recorded on this document yet.")
    if unnamed:
        gaps.append(
            f"{unnamed} design(s) on this sheet are stored by identity and this server cannot "
            "name them, so they are shown under a placeholder that says so."
        )
    if points:
        gaps.append(
            "Insight, Moxie and Vigor are properties of the morph and its effects rather than of "
            "the sheet's stored numbers, so they are not derived here."
        )
    if any(row["keyed"] for row in skills):
        gaps.append(
            "A keyed skill's total is its points plus its linked aptitude, doubled for Fray and "
            "Perceive. The linked aptitude belongs to the design, so the points are shown as "
            "stored rather than totalled."
        )

    return {
        "has_document": bool(raw),
        "document_type": str(raw.get("type") or ""),
        "record": (
            {
                "pk": getattr(character, "pk", None),
                "name": record_name or f"Character {getattr(character, 'pk', '')}",
                "status": str(getattr(character, "status", "") or ""),
            }
            if character is not None
            else None
        ),
        "revision_number": getattr(revision, "revision", None),
        "revision_saved_at": getattr(revision, "created_at", None),
        "identity": identity,
        "aptitudes": aptitude_rows,
        "checks_disagree": any(row["check_disagrees"] for row in aptitude_rows),
        "derived": derived_stats(raw),
        "skills": skills,
        "unnamed_skills": sum(1 for row in skills if not row["named"]),
        "reputations": _reputation_rows(point_buy, packs, names=names),
        "readouts": readouts,
        "flex": _number(point_buy.get("flexPoints")),
        # The trope the six came from, named where the six are read (D99).
        "approach": _approach_name(str(point_buy.get("aptitudeTemplate") or "").strip())
        if str(point_buy.get("aptitudeTemplate") or "").strip()
        else "",
        "gaps": gaps,
    }


def render_sheet(document, *, character=None, revision=None, names: dict | None = None) -> str:
    """The whole sheet, as the server renders it: the fragment named ``sheet``."""
    return render_fragment("sheet", document, character=character, revision=revision, names=names)


def render_fragment(name: str, document, *, character=None, revision=None, names: dict | None = None) -> str:
    """One named fragment of a sheet, rendered from one document.

    ``name`` comes from ``SHEET_FRAGMENTS`` and nowhere else -- a fragment name travels over the
    wire later, and a lookup in a fixed map is the difference between a fragment and a
    template-injection primitive.
    """
    template = SHEET_FRAGMENTS.get(str(name or "").strip())
    if template is None:
        raise KeyError(f"Unknown sheet fragment: {name!r}. Known: {', '.join(fragments())}")
    view = sheet_view(document, character=character, revision=revision, names=names)
    return render_to_string(
        template,
        {"view": view, "sheet_character": character, "sheet_revision": revision},
    )
