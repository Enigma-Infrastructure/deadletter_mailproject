"""Service helpers for Spacemarches DesignPacks (rulebook tiers + custom packs)."""

from __future__ import annotations

import json
import uuid
from typing import Any

from django.db.models import Count, Q, QuerySet
from django.utils.text import slugify

from spacemarches.models import DesignPack, Ep2Entry, SheetEntry
from spacemarches.services import roles
from spacemarches.services.content_kind_service import alias_map

# The one voice the "may this user write in this pack" question refuses in.  Every door that asks
# it -- the pack form, the CSV lane's dry run and apply -- refuses in these words, so a report path
# cannot promise what an apply path refuses (found 2026-12-09: the CSV dry run promised exactly
# that, because it asked nobody).
EDIT_PACK_REFUSAL = "You do not have permission to edit this design pack."

STORYTELLER_PACK_SLUGS = {"creatures", "psi-epsilon-sleights"}
RESERVED_OFFICIAL_SLUGS = {"ep-crb", "ep-crb-storyteller", "ep-copt", "spacemarches"}
VALID_ENTRY_CATEGORIES = {choice[0] for choice in Ep2Entry.CATEGORY_CHOICES}

CANONICAL_PACK_DEFS: list[dict[str, Any]] = [
    {
        "slug": "ep-crb",
        "name": "EP2e CRB",
        "description": (
            "Player-facing morphs, gear, augmentations, traits, psi sleights, and substances "
            "from the Eclipse Phase 2nd Edition Core Rulebook."
        ),
        "tier": DesignPack.TIER_CRB,
        "is_storyteller_only": False,
        "is_official": True,
        "is_public": True,
        "is_active": True,
        "source_url": "https://github.com/Bubz43/ep2e",
        "metadata": {"dependency_ids": []},
    },
    {
        "slug": "ep-crb-storyteller",
        "name": "EP2e CRB (Storyteller)",
        "description": (
            "Threats, creatures, epsilon sleights, and Storyteller-only material from the "
            "Eclipse Phase 2nd Edition Core Rulebook."
        ),
        "tier": DesignPack.TIER_CRB_STORYTELLER,
        "is_storyteller_only": True,
        "is_official": True,
        "is_public": True,
        "is_active": True,
        "source_url": "https://github.com/Bubz43/ep2e",
        "metadata": {"dependency_ids": ["ep-crb"]},
    },
    {
        "slug": "ep-copt",
        "name": "EP2e Character Options",
        "description": (
            "Trait designs from Eclipse Phase 2e Character Options (91 rows, imported "
            "2026-12-06; the pack's other design types are not in the fixture yet)."
        ),
        "tier": DesignPack.TIER_COPT,
        "is_storyteller_only": False,
        "is_official": True,
        "is_public": True,
        "is_active": True,
        "source_url": "https://github.com/TheGam1ngWizard/ep2e-virtual",
        # The licence travels in the metadata rather than as a new spec key: `defaults=` hands
        # this whole dict to the model, so a key the model does not have is a TypeError.
        "metadata": {
            "dependency_ids": ["ep-crb"],
            "status": "imported",
            "license": "CC BY-NC-SA 4.0",
            "copyright": "Posthuman Studios",
        },
    },
    {
        "slug": "spacemarches",
        "name": "Spacemarches",
        "description": (
            "Official Spacemarches campaign pack for custom setting gear, morph variants, "
            "traits, and homebrew additions."
        ),
        "tier": DesignPack.TIER_SPACEMARCHES,
        "is_storyteller_only": False,
        "is_official": True,
        "is_public": True,
        "is_active": True,
        "source_url": "",
        "metadata": {"dependency_ids": ["ep-crb"]},
    },
]


def ensure_canonical_design_packs() -> dict[str, DesignPack]:
    """Ensure the four canonical DesignPacks exist without clobbering staff customizations."""
    packs: dict[str, DesignPack] = {}
    for spec in CANONICAL_PACK_DEFS:
        pack_obj, _ = DesignPack.objects.get_or_create(
            slug=spec["slug"],
            defaults=spec,
        )
        packs[spec["slug"]] = pack_obj
    return packs


def is_storyteller_entry_payload(pack_slug: str | None, system_data: Any = None) -> bool:
    """Return True if a seeded entry belongs in the Storyteller-only tier."""
    slug = (pack_slug or "").strip().lower()
    if slug in STORYTELLER_PACK_SLUGS:
        return True
    if isinstance(system_data, dict) and bool(system_data.get("isGamemasterOnly")):
        return True
    return False


def may_read_storyteller_content(user) -> bool:
    """Whether this viewer may be served Storyteller-only material at all.

    `include_storyteller` at a call site is a *request*; this is the decision. It is one
    function because two surfaces disagreeing about who reads the staff's material is the hole
    itself: the parameter is how a caller says "I would like it too", never how it gets it.
    """
    return roles.runs_the_play_layer(user)


def _serves_storyteller_content(user, include_storyteller: bool) -> bool:
    """The request and the role together: the flag can only narrow what the role allows."""
    return bool(include_storyteller) and may_read_storyteller_content(user)


def visible_design_packs_qs(user, *, include_storyteller: bool = True) -> QuerySet[DesignPack]:
    """Return active DesignPacks visible to the given user.

    `include_storyteller` asks; the viewer's role answers (`may_read_storyteller_content`).
    A surface that passes True for an anonymous reader therefore narrows to nothing instead of
    serving the Storyteller pack, which is what "access is decided in the service" means here.
    """
    qs = DesignPack.objects.filter(is_active=True)
    if not _serves_storyteller_content(user, include_storyteller):
        qs = qs.filter(is_storyteller_only=False)
    if user and getattr(user, "is_authenticated", False):
        if getattr(user, "is_staff", False):
            return qs
        return qs.filter(Q(is_public=True) | Q(owner=user))
    return qs.filter(is_public=True)


def visible_ep2_entries_qs(
    user, *, include_storyteller: bool = False, count_withheld: bool = False
) -> QuerySet[Ep2Entry]:
    """Return Ep2Entry rows visible to the user, gating private packs and Storyteller items.

    As above, `include_storyteller` is a request and the role decides; a caller that passes True
    for someone who may not read the material gets the same rows as everyone else.

    `count_withheld` exists for the one caller that needs a **number** and never the rows: the
    compendium tells the reader how much it is holding back, which is a disclosure the page makes
    about its own bound rather than access to the material (a silent truncation reads as "this is
    all of it"). It is not a way in: serve rows by asking this function normally, and never hand a
    queryset built with this flag to anything that renders or serialises it.
    """
    qs = Ep2Entry.objects.select_related("design_pack")
    if user and getattr(user, "is_authenticated", False):
        if getattr(user, "is_staff", False):
            qs = qs.filter(Q(design_pack__isnull=True) | Q(design_pack__is_active=True))
        else:
            qs = qs.filter(
                Q(design_pack__isnull=True)
                | Q(design_pack__is_active=True, design_pack__is_public=True)
                | Q(design_pack__is_active=True, design_pack__owner=user)
            )
    else:
        qs = qs.filter(Q(design_pack__isnull=True) | Q(design_pack__is_active=True, design_pack__is_public=True))

    if not (include_storyteller and (count_withheld or may_read_storyteller_content(user))):
        qs = qs.filter(is_storyteller_only=False).exclude(design_pack__is_storyteller_only=True)
    return qs


def can_edit_design_pack(user, pack: DesignPack) -> bool:
    """Return True if user is permitted to create/modify entries inside this DesignPack.

    Three states, and the third is new in D90 (2026-12-16). The project's own pack is open to
    staff; a book pack (``is_official``) now answers with the same rule the rest of the play layer
    uses -- ``roles.runs_the_play_layer``, which is staff or Storyteller -- because Ari's decision
    was *"Staff and Storytellers"* and the alternative was a second definition of who runs the
    table (docs/ep2-content-import.md section 18.6). Anything else belongs to its owner, or to
    staff.

    What this is not: an integrity boundary. All 2,906 rows in the table already sit in official
    packs, 1,024 of them written by an account that is neither staff nor a Storyteller, so this
    widens **who may curate**, and it cannot let in what is already in. The blast radius is every
    edit to a book pack -- a rename, a category, a storyteller-only flag -- not only the corpus's
    imports, and `Ep2EntryAdmin` is a second route that never asks this question at all.
    """
    if not user or not getattr(user, "is_authenticated", False):
        return False
    if pack.slug == DesignPack.TIER_SPACEMARCHES:
        return bool(getattr(user, "is_staff", False))
    if pack.is_official:
        # D90: was `return False` -- every account, staff included. The book packs are the play
        # layer's to curate, and `runs_the_play_layer` is that question's one definition.
        return roles.runs_the_play_layer(user)
    return pack.owner_id == user.id or bool(getattr(user, "is_staff", False))


def ensure_can_edit_design_pack(user, pack: DesignPack) -> None:
    """Ask the access question above and refuse in the one voice (``EDIT_PACK_REFUSAL``).

    A door that asks it must ask *this*: the CSV dry run once reworded nothing and checked nothing,
    so it reported rows it would refuse to write.  The rule stays in ``can_edit_design_pack``.
    """
    if not can_edit_design_pack(user, pack):
        raise PermissionError(EDIT_PACK_REFUSAL)


def _unique_pack_slug(base_text: str) -> str:
    base = slugify(base_text)[:54] or "custom-pack"
    if base in RESERVED_OFFICIAL_SLUGS:
        base = f"custom-{base}"[:54]
    candidate = base
    while DesignPack.objects.filter(slug=candidate).exists():
        candidate = f"{base[:47]}-{uuid.uuid4().hex[:6]}"
    return candidate


def create_custom_design_pack(
    user,
    *,
    name: str,
    slug: str = "",
    description: str = "",
    is_storyteller_only: bool = False,
    is_public: bool = True,
) -> DesignPack:
    """Create a user-owned custom DesignPack."""
    clean_name = (name or "").strip()[:120]
    if not clean_name:
        raise ValueError("Pack name is required.")
    raw_slug = (slug or "").strip()
    if raw_slug:
        normalized = slugify(raw_slug)[:64]
        if not normalized or normalized in RESERVED_OFFICIAL_SLUGS:
            raise ValueError("Invalid or reserved pack slug.")
        if DesignPack.objects.filter(slug=normalized).exists():
            raise ValueError(f"A pack with slug '{normalized}' already exists.")
        final_slug = normalized
    else:
        final_slug = _unique_pack_slug(f"custom-{clean_name}")

    return DesignPack.objects.create(
        slug=final_slug,
        name=clean_name,
        description=(description or "").strip(),
        tier=DesignPack.TIER_CUSTOM,
        is_storyteller_only=bool(is_storyteller_only),
        is_official=False,
        is_public=bool(is_public),
        is_active=True,
        owner=user if (user and getattr(user, "is_authenticated", False)) else None,
        metadata={"dependency_ids": ["ep-crb"]},
    )


def validated_entry_data(design_pack: DesignPack, data: dict[str, Any]) -> dict[str, Any]:
    """Normalise one custom-entry payload and validate it. Reads only — no writes.

    Returns the field dict the write path consumes (plus ``entry_id``, the resolved id).
    Every caller must go through here, so a form, the JSON pack lane and the CSV lane
    cannot disagree about what a legal entry is.
    """
    name = (data.get("name") or "").strip()[:255]
    if not name:
        raise ValueError("Entry name is required.")

    category = (data.get("category") or Ep2Entry.CATEGORY_GEAR).strip().lower()
    if category not in VALID_ENTRY_CATEGORIES:
        raise ValueError(f"Unsupported category '{category}'.")

    pack_group = slugify((data.get("pack") or "").strip())[:64] or design_pack.slug
    entry_type = (data.get("entry_type") or "").strip()[:64]
    reference = (data.get("reference") or "").strip()[:255]
    description = (data.get("description") or "").strip()
    is_storyteller_only = bool(data.get("is_storyteller_only")) or design_pack.is_storyteller_only

    raw_system = data.get("system")
    if isinstance(raw_system, str):
        raw_system = raw_system.strip()
        if raw_system:
            try:
                parsed = json.loads(raw_system)
            except json.JSONDecodeError as exc:
                raise ValueError(f"Invalid system JSON: {exc}") from exc
            if not isinstance(parsed, dict):
                raise ValueError("System JSON must be a JSON object.")
            system_payload = parsed
        else:
            system_payload = {}
    elif isinstance(raw_system, dict):
        system_payload = raw_system
    elif raw_system is None:
        system_payload = {}
    else:
        raise ValueError("System payload must be a JSON object.")

    raw_entry_id = (data.get("entry_id") or "").strip()
    if len(raw_entry_id) > 64:
        raise ValueError(f"Entry ID '{raw_entry_id[:80]}' is longer than the 64-character limit.")
    requested_entry_id = raw_entry_id
    source_name = "spacemarches" if design_pack.slug == DesignPack.TIER_SPACEMARCHES else "custom"

    existing = None
    if requested_entry_id:
        existing = Ep2Entry.objects.filter(entry_id=requested_entry_id).first()
        if existing and existing.design_pack_id != design_pack.id:
            raise ValueError(f"Entry ID '{requested_entry_id}' already belongs to another pack.")
        entry_id = requested_entry_id
    else:
        slug_part = slugify(name)[:24] or "entry"
        entry_id = f"{design_pack.slug[:20]}-{slug_part}-{uuid.uuid4().hex[:6]}"[:64]

    return {
        "source": source_name,
        "pack": pack_group,
        "entry_id": entry_id,
        "name": name,
        "entry_type": entry_type,
        "category": category,
        "description": description,
        "reference": reference,
        "is_storyteller_only": is_storyteller_only,
        "system": system_payload,
        "requested_entry_id": requested_entry_id,
        # True only when a row with this id already exists in this pack: an id that
        # was *asked for* has not been written yet (a CSV file's first import).
        "is_update": existing is not None,
    }


def persist_custom_entry(
    user,
    design_pack: DesignPack,
    fields: dict[str, Any],
    *,
    is_update: bool,
) -> tuple[Ep2Entry, bool]:
    """Write one *already validated* custom entry (the single write implementation).

    Callers own both preconditions: permission (``can_edit_design_pack``) and
    ``validated_entry_data``.  Nothing here validates, so it can be looped over a
    file inside one transaction after the whole file has passed validation.
    """
    if is_update:
        existing = Ep2Entry.objects.get(entry_id=fields["entry_id"])
        existing.name = fields["name"]
        existing.category = fields["category"]
        existing.pack = fields["pack"]
        existing.entry_type = fields["entry_type"]
        existing.reference = fields["reference"]
        existing.description = fields["description"]
        existing.is_storyteller_only = fields["is_storyteller_only"]
        existing.system = fields["system"]
        existing.save()
        return existing, False

    entry = Ep2Entry.objects.create(
        design_pack=design_pack,
        source=fields["source"],
        pack=fields["pack"],
        entry_id=fields["entry_id"],
        name=fields["name"],
        entry_type=fields["entry_type"],
        category=fields["category"],
        description=fields["description"],
        reference=fields["reference"],
        is_storyteller_only=fields["is_storyteller_only"],
        is_custom=True,
        created_by=user if (user and getattr(user, "is_authenticated", False)) else None,
        system=fields["system"],
    )
    return entry, True


def create_or_update_custom_entry(user, design_pack: DesignPack, data: dict[str, Any]) -> tuple[Ep2Entry, bool]:
    """Create or update a custom Ep2Entry inside an editable DesignPack."""
    ensure_can_edit_design_pack(user, design_pack)

    fields = validated_entry_data(design_pack, data)
    return persist_custom_entry(user, design_pack, fields, is_update=fields["is_update"])


def serialize_design_pack(pack: DesignPack, *, entry_count: int | None = None) -> dict[str, Any]:
    """Serialize DesignPack metadata for API and directory views."""
    count_val = entry_count if entry_count is not None else getattr(pack, "entry_count", None)
    if count_val is None:
        count_val = pack.entries.count()
    return {
        "slug": pack.slug,
        "name": pack.name,
        "description": pack.description,
        "tier": pack.tier,
        "tier_label": pack.get_tier_display(),
        "is_storyteller_only": pack.is_storyteller_only,
        "is_official": pack.is_official,
        "is_public": pack.is_public,
        "owner": pack.owner.username if pack.owner_id else "",
        "source_url": pack.source_url,
        "metadata": pack.metadata or {},
        "entry_count": count_val,
        "updated_at": pack.updated_at.isoformat() if pack.updated_at else "",
    }


def export_design_pack_payload(design_pack: DesignPack) -> dict[str, Any]:
    """Export a DesignPack and all of its Ep2Entry records in portable JSON format."""
    entries = list(design_pack.entries.order_by("category", "pack", "name"))
    return {
        "schema": "spacemarches-design-pack/v1",
        "pack": serialize_design_pack(design_pack, entry_count=len(entries)),
        "entries": [
            {
                "entry_id": entry.entry_id,
                "name": entry.name,
                "category": entry.category,
                "pack": entry.pack,
                "entry_type": entry.entry_type,
                "reference": entry.reference,
                "description": entry.description,
                "is_storyteller_only": entry.is_storyteller_only,
                "system": entry.system or {},
            }
            for entry in entries
        ],
    }


def import_design_pack_payload(
    user,
    raw_payload: str | dict[str, Any],
    *,
    target_pack: DesignPack | None = None,
) -> tuple[DesignPack, int, int]:
    """Import a spacemarches-design-pack/v1 JSON payload into a custom or target pack."""
    if not user or not getattr(user, "is_authenticated", False):
        raise PermissionError("Authentication is required to import design packs.")

    if isinstance(raw_payload, str):
        try:
            payload = json.loads(raw_payload)
        except json.JSONDecodeError as exc:
            raise ValueError(f"Invalid pack JSON: {exc}") from exc
    elif isinstance(raw_payload, dict):
        payload = raw_payload
    else:
        raise ValueError("Pack payload must be a JSON object.")

    if not isinstance(payload, dict):
        raise ValueError("Pack payload must be a JSON object.")

    pack_meta = payload.get("pack") if isinstance(payload.get("pack"), dict) else {}
    entries_data = payload.get("entries")
    if not isinstance(entries_data, list):
        raise ValueError("Pack JSON must contain an 'entries' list.")
    if len(entries_data) > 500:
        raise ValueError("Import limit exceeded (maximum 500 entries per pack import).")

    if target_pack is not None:
        if not can_edit_design_pack(user, target_pack):
            raise PermissionError("You do not have permission to import into this design pack.")
        pack_obj = target_pack
    else:
        pack_name = (pack_meta.get("name") or "").strip()[:120]
        if not pack_name:
            raise ValueError("Pack JSON must include 'pack.name'.")
        desired_slug = (pack_meta.get("slug") or "").strip()
        if desired_slug and (
            desired_slug in RESERVED_OFFICIAL_SLUGS or DesignPack.objects.filter(slug=desired_slug).exists()
        ):
            desired_slug = ""
        pack_obj = create_custom_design_pack(
            user,
            name=pack_name,
            slug=desired_slug,
            description=(pack_meta.get("description") or "").strip(),
            is_storyteller_only=bool(pack_meta.get("is_storyteller_only")),
            is_public=bool(pack_meta.get("is_public", True)),
        )

    created = 0
    updated = 0
    for idx, item in enumerate(entries_data):
        if not isinstance(item, dict):
            raise ValueError(f"Entry #{idx + 1} must be a JSON object.")
        # Avoid colliding with official entry IDs from other packs during fresh imports
        item_copy = dict(item)
        raw_id = (item_copy.get("entry_id") or "").strip()
        if raw_id and Ep2Entry.objects.filter(entry_id=raw_id).exclude(design_pack=pack_obj).exists():
            item_copy["entry_id"] = ""
        _, was_created = create_or_update_custom_entry(user, pack_obj, item_copy)
        if was_created:
            created += 1
        else:
            updated += 1

    return pack_obj, created, updated


def get_design_packs_with_counts(user, *, include_storyteller: bool = True) -> list[dict[str, Any]]:
    """Return serialized DesignPacks visible to user with visible entry counts."""
    qs = visible_design_packs_qs(user, include_storyteller=include_storyteller)
    entry_filter = Q() if include_storyteller else Q(entries__is_storyteller_only=False)
    qs = qs.annotate(visible_entry_count=Count("entries", filter=entry_filter)).select_related("owner")
    return [
        serialize_design_pack(pack, entry_count=pack.visible_entry_count)
        for pack in qs
    ]


#: The line kind a design's category implies, where it is obvious. A category with no obvious kind
#: (a substance, a modifier, a movement) is left to the person choosing.
#: **Superseded by D110 (2026-12-17): nothing reads this any more.** The kind a category makes is a
#: row now -- `ContentKindAlias` -> `ContentKind.sheet_kind`, read through
#: `content_kind_service.alias_map()` (docs/mesh-app.md sections 121-122). This map is kept only until
#: the pins whose docstrings describe D99/D100 name the table instead; trusting it would be trusting the
#: silent default it used to be read with (`KIND_BY_CATEGORY.get(category, KIND_SKILL)`).
KIND_BY_CATEGORY = {
    Ep2Entry.CATEGORY_SKILL: SheetEntry.KIND_SKILL,
    Ep2Entry.CATEGORY_KNOW_SKILL: SheetEntry.KIND_SKILL,
    Ep2Entry.CATEGORY_MORPH: SheetEntry.KIND_MORPH,
    Ep2Entry.CATEGORY_GEAR: SheetEntry.KIND_GEAR,
    Ep2Entry.CATEGORY_WEAPON_ACCESSORY: SheetEntry.KIND_GEAR,
    Ep2Entry.CATEGORY_TRAIT: SheetEntry.KIND_TRAIT,
    Ep2Entry.CATEGORY_EGO: SheetEntry.KIND_TRAIT,
    Ep2Entry.CATEGORY_ABILITY: SheetEntry.KIND_TRAIT,
    Ep2Entry.CATEGORY_SLEIGHT: SheetEntry.KIND_SLEIGHT,
    Ep2Entry.CATEGORY_REP: SheetEntry.KIND_REP,
    Ep2Entry.CATEGORY_SKILL_PACK: SheetEntry.KIND_SKILL_PACK,
    # D99: a template does not belong among skills. It assigns the six aptitudes, so it is shown as
    # the kind they are -- and its own path is `apply_aptitude_template`, because one line cannot carry
    # six numbers (Ari, 2026-12-16: "If they're landing in the wrong spot, they can't provide their
    # matching Attributes").
    Ep2Entry.CATEGORY_APTITUDE_TEMPLATE: SheetEntry.KIND_APTITUDE,
    # D100, Ari: "Substrain needs to map into a Async power box (RE: EP2e foundry)." The box is
    # `pointBuy.substrains`, and a sub-strain is one design in it -- so it lands as a `substrain` line
    # and never among the skills, which is where the same missing entry sent it.
    Ep2Entry.CATEGORY_EXOVIRUS_SUBSTRAIN: SheetEntry.KIND_SUBSTRAIN,
}


def find_designs(query: str, *, limit: int = 20) -> list[dict[str, Any]]:
    """The compendium's designs matching one piece of text.

    One field doing name, pack and free search at once, as the user put it: the text is matched
    against a design's name, its pack and its description, and each result says which pack it came
    from so two designs with the same name can be told apart. Nothing is created and nothing is
    changed -- this only finds designs a sheet could name.

    **True again as of D90 (2026-12-16).** Between D88 and D90 that sentence was false: this queried
    the table, which holds 2,906 rows, while the sheet's namer read the 839 bundled Foundry keys, so
    2,066 of the results -- all of the corpus, and every non-book pack -- arrived on a sheet as an
    unnamed placeholder. The namer now consults the table as well (`design_name_by_uid`), so a result
    from here is a design a sheet can name.
    """
    text = (query or "").strip()
    if not text:
        return []
    matches = (
        Ep2Entry.objects.select_related("design_pack")
        .filter(Q(name__icontains=text) | Q(pack__icontains=text) | Q(description__icontains=text))
        .order_by("name", "entry_id")[:limit]
    )
    # One query for the page: category -> (kind label, sheet-line kind).
    _kinds = {category: (kind.label, kind.sheet_kind or "") for category, kind in alias_map().items()}
    return [
        {
            "entry_id": entry.entry_id,
            "name": entry.name,
            "pack": entry.pack,
            "category": entry.category,
            # D110: the kind comes from the one vocabulary (docs/mesh-app.md sections 121-122), and a
            # category with no kind gets "" and its label says what it is instead. This used to
            # default to KIND_SKILL, which is how a sub-strain arrived as a skill in D100.
            "kind": _kinds.get(entry.category, ("", ""))[1],
            "kind_label": _kinds.get(entry.category, ("", ""))[0],
            # A template is *applied*, not added: its six numbers are the whole point of it, and a
            # single line cannot carry six. The page offers "Apply" for one of these and posts to its
            # own route (D99).
            "applies_template": entry.category == Ep2Entry.CATEGORY_APTITUDE_TEMPLATE,
        }
        for entry in matches
    ]
