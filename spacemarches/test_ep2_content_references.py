"""The corpus's own references must resolve — the guard the premade reconciliation widens.

Every ``{"design": {"uid": "<type>:<pack>:<key>"}}`` inside a row's ``system``, and every ``*Uid``
key beside them, is a reference the source wrote down. This module walks all of them and asserts
each resolves through the one fixed map stated in ``docs/ep2-content-model.md`` —
``<type>:<pack>:<key>`` in the source, ``<pack>:<type>:<key>`` in our ``entry_id``.

It also pins the three shape facts measured while writing that brief, because each of them is a
claim in a document and a claim nobody can check is not documentation:

* the corpus holds an **ego** layer (``category="ego"``) and a **body** layer (``category="morph"``,
  shells), and **no row carries both** — a ``character`` is where an ego and a body meet;
* the ego rows' ``skills``/``traits``/``reps``/``substrains`` and one ``defaultDigitalFormUid``
  resolve through the *same* map the bodies use;
* the 16 ``premade-characters`` rows are the book's sample characters and carry **no possession
  relation at all** — the gap CM12 names. That one is written to fail the day the Bubz equipment
  import lands, which is the point: the baseline must not change silently.

Nothing here asserts a shape without naming the key the seam can break.
"""

import json

from django.core.management import call_command
from django.test import TestCase

from spacemarches.models import Ep2Entry
from spacemarches.services.design_pack_service import ensure_canonical_design_packs

# The keys the source uses for an ego's own part of the record, and for a body's.
BODY_KEYS = ("physicalHealth", "meshHealth", "inherentArmor", "size", "movementRates", "shellType")
EGO_KEY = "aptitudes"

# The book's sample characters, as published at /en/05/00-sample-characters.html (checked 2026-12-09).
SAMPLE_CHARACTERS = (
    "Amaru Timoti", "Astika", "Berk", "Chi", "Dante", "Elis", "Hex", "Jinx",
    "Killjoy", "Njál", "Pivo", "Qi", "Sava", "Shrike", "Whisper", "Zahiri",
)

# A premade with equipment would carry at least one of these non-empty.
POSSESSION_KEYS = ("assets", "favoriteItems", "purchaseLog", "tasks", "temporary")


# The source writes an unset reference as `<type>::` rather than omitting the key. Two rows carry
# it today, both on a trait level's effect selector (`repUid`). "Absent is not empty": these are
# not references, and they are pinned by name below rather than filtered away quietly.
PLACEHOLDER_UIDS = {"rep::"}


def is_reference(uid):
    """True when a uid is a reference at all — three non-empty parts, not a placeholder."""
    return entry_id_for_uid(uid) is not None


def entry_id_for_uid(uid):
    """Map a source uid (``<type>:<pack>:<key>``) onto our ``entry_id`` (``<pack>:<type>:<key>``).

    Returns ``None`` when the uid is not three non-empty parts, which is itself a finding: a
    reference we cannot even read is a reference we cannot resolve.
    """
    kind, _, rest = uid.partition(":")
    pack, _, key = rest.partition(":")
    if not (kind and pack and key):
        return None
    return f"{pack}:{kind}:{key}"


def walk_references(payload, path="system"):
    """Yield ``(path, uid)`` for every design reference and every ``*Uid`` scalar in a payload.

    The source writes a reference two ways and both are edges: a ``{"design": {"uid": ...}}`` map
    (traits, ware, skills, reps, sleights, substrains) and a bare ``*Uid`` string
    (``defaultDigitalFormUid``). Anything else that looks like an id — ``_id``, ``itemId``,
    ``actorId`` — is a Foundry document id for an *instance*, not a reference to a design, and is
    deliberately not walked: treating it as an edge would invent a relationship.
    """
    if isinstance(payload, dict):
        design = payload.get("design")
        if isinstance(design, dict) and isinstance(design.get("uid"), str) and design["uid"]:
            yield path, design["uid"]
        for key, value in payload.items():
            if key == "design" and isinstance(value, dict):
                continue
            if isinstance(key, str) and key.endswith("Uid") and isinstance(value, str) and value:
                yield f"{path}.{key}", value
            yield from walk_references(value, f"{path}.{key}")
    elif isinstance(payload, list):
        for index, value in enumerate(payload):
            yield from walk_references(value, f"{path}[{index}]")


class Ep2ContentReferenceTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        # Both lanes, because the references are in the *second* one: the bubz-ep2e fixture
        # (`seed_ep2_data`) carries the pack designs, and the meshnet lane (`seed_meshnet_data`)
        # carries the ego rows, the `digitalForm` morphs and every `design.uid` in the corpus.
        # Seeding only the fixture is how this guard first passed vacuously.
        ensure_canonical_design_packs()
        call_command("seed_meshnet_data", verbosity=0)
        call_command("seed_ep2_data", verbosity=0)

    def _all_references(self):
        """Every (entry_id, path, uid) triple the corpus writes."""
        found = []
        for entry in Ep2Entry.objects.all().only("entry_id", "system"):
            for path, uid in walk_references(entry.system or {}):
                found.append((entry.entry_id, path, uid))
        return found

    def test_the_walk_finds_the_references_it_claims_to_guard(self):
        """A walk that finds nothing passes vacuously, so it has to name what it found."""
        refs = self._all_references()
        uids = sorted({uid for _, _, uid in refs})
        kinds = sorted({uid.split(":", 1)[0] for uid in uids})

        self.assertGreaterEqual(len(uids), 9, f"the walk found only {len(uids)} uids: {uids}")
        # The two kinds the brief's §1 table quotes by name.
        self.assertIn("trait", kinds, f"kinds seen: {kinds}")
        self.assertIn("software", kinds, f"kinds seen: {kinds}")

    def test_every_referenced_design_uid_resolves(self):
        """Every reference resolves, through one map, with the dangling ones named."""
        dangling = []
        checked = 0
        for entry_id, path, uid in self._all_references():
            if not is_reference(uid):
                continue  # a placeholder, pinned in its own test rather than silently ignored
            target = entry_id_for_uid(uid)
            checked += 1
            if not Ep2Entry.objects.filter(entry_id=target).exists():
                dangling.append(f"{entry_id}{path} -> {uid} (as {target})")

        self.assertEqual(
            dangling, [],
            "references that do not resolve:\n  " + "\n  ".join(dangling),
        )
        self.assertGreaterEqual(checked, 9, f"only {checked} references were checked")

    def test_muses_digital_form_uid_resolves_to_the_infomorph_body(self):
        """The one ego -> body link the corpus contains, named so it cannot break quietly."""
        muse = Ep2Entry.objects.get(entry_id="ep-crb:ego:puSJMqJfpC9NFmvm")
        uid = (muse.system or {}).get("defaultDigitalFormUid")
        self.assertEqual(uid, "digitalForm:ep-crb:wBQIwk2Tyq4C0Wlc")

        target = Ep2Entry.objects.get(entry_id=entry_id_for_uid(uid))
        self.assertEqual((target.pack, target.name, target.category, target.entry_type),
                         ("ep-crb", "ALI", "morph", "digitalForm"))

    def test_the_walk_leaves_out_instance_ids(self):
        """`_id`/`itemId`/`actorId` are Foundry document ids, not references to a design."""
        payload = {
            "_id": "abc", "homeDevice": {"actorId": "x", "itemId": "y"},
            "defaultDigitalFormUid": "digitalForm:ep-crb:wBQIwk2Tyq4C0Wlc",
            "traits": {"k0": {"design": {"uid": "trait:ep-crb:KEY"}}},
        }
        found = {(path, uid) for path, uid in walk_references(payload)}

        self.assertEqual(found, {
            ("system.defaultDigitalFormUid", "digitalForm:ep-crb:wBQIwk2Tyq4C0Wlc"),
            ("system.traits.k0", "trait:ep-crb:KEY"),
        })

    def test_no_row_carries_both_a_body_and_an_ego(self):
        """The three layers: an ego has no body, a body has no ego, and nothing is both."""
        offenders = []
        for entry in Ep2Entry.objects.all().only("entry_id", "category", "system"):
            system = entry.system or {}
            has_body = any(key in system for key in BODY_KEYS)
            has_ego = EGO_KEY in system
            if has_body and has_ego:
                offenders.append(f"{entry.entry_id} ({entry.category})")

        self.assertEqual(
            offenders, [],
            "rows carrying both a body and an ego — the layers stopped being separable:\n  "
            + "\n  ".join(offenders),
        )

    def test_placeholder_uids_are_absent_not_references(self):
        """Two rows write an unset rep as `rep::`. Pin them so a third cannot appear unnoticed."""
        placeholders = {}
        for entry_id, path, uid in self._all_references():
            if not is_reference(uid):
                placeholders.setdefault(uid, []).append(entry_id)

        self.assertEqual(
            sorted(placeholders), sorted(PLACEHOLDER_UIDS),
            "the set of placeholder uids changed — re-read the content-model brief's register, then "
            f"update it and this test together: {placeholders}",
        )
        self.assertEqual(
            sorted(placeholders["rep::"]),
            ["ep-copt:trait:VSsY0z935mJers68", "ep-crb:trait:536MloIt3WGIY6xj"],
            "the rows carrying `rep::` changed",
        )

    def test_the_ego_layer_comes_from_the_meshnet_lane(self):
        """Where the layer lives is part of the finding: the bubz-ep2e fixture has no ego rows."""
        sources = set(Ep2Entry.objects.filter(category="ego").values_list("source", flat=True))
        self.assertEqual(sources, {"meshnet"}, f"ego rows now come from {sorted(sources)}")

    def test_the_ego_layer_is_present(self):
        """Egos as things: five rows declare themselves, and Muse is one of them (the digital form)."""
        egos = Ep2Entry.objects.filter(category="ego")
        self.assertGreaterEqual(egos.count(), 5)
        self.assertEqual(
            set(egos.values_list("system__type", flat=True).distinct()) - {None},
            {"ego"},
            "an ego row that does not declare system.type='ego'",
        )
        self.assertIn("Muse", set(egos.values_list("name", flat=True)))

    def test_premades_are_the_published_sample_characters(self):
        """The 16 rows are the book's samples — additions may come, removals are a finding."""
        names = set(Ep2Entry.objects.filter(pack="premade-characters").values_list("name", flat=True))
        missing = sorted(set(SAMPLE_CHARACTERS) - names)
        self.assertEqual(missing, [], f"sample characters missing from premade-characters: {missing}")

    def test_premades_carry_no_possession_relation_yet(self):
        """The gap CM12 names, written so the day the equipment import lands this fails.

        `docs/ep2-content-model.md` §1: the premades are the model's oracle and the fixture holds
        no `items` key anywhere, because a Foundry actor's embedded Items live outside `system`.
        When the Bubz actors are imported with their equipment, this test fails — deliberately —
        so the brief, the matrix row and this baseline are updated rather than quietly bypassed.
        """
        carried = []
        for entry in Ep2Entry.objects.filter(pack="premade-characters"):
            system = entry.system or {}
            non_empty = [key for key in POSSESSION_KEYS if system.get(key)]
            references = list(walk_references(system))
            if non_empty or references:
                carried.append(f"{entry.name}: {non_empty} refs={len(references)}")

        self.assertEqual(
            carried, [],
            "a premade now carries possessions — update docs/ep2-content-model.md (CM12) and this "
            "test to assert what it carries instead:\n  " + "\n  ".join(carried),
        )

    def test_the_fixture_still_holds_no_items_key(self):
        """The cause, pinned at the fixture rather than inferred from the premades being empty."""
        from pathlib import Path

        fixture = Path(__file__).resolve().parent / "fixtures" / "ep2_entries.json"
        raw = fixture.read_text(encoding="utf-8")
        for probe in ('"items"', "wearables", "inventory", "equippedItem"):
            self.assertNotIn(
                probe, raw,
                f"the fixture now contains {probe} — the possession relation is being imported, "
                "so the lane and CM12 need writing up together with this change",
            )
        # And the fixture is still the one this guard describes.
        self.assertGreater(len(json.loads(raw)), 1000)
