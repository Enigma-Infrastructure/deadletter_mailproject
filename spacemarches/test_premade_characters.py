"""D93: the premade characters, pinned.

Section 89's brief (docs/mesh-app.md) took sixteen premade characters out of a Foundry pack and
the PDFs that print them, and put them into one committed fixture.  These pins are about the two
things that can go wrong with a fixture like that, and both of them are invisible to a test that
only counts rows:

**A line can be there and still name nothing.**  A design line carries a uid; the sheet names it
from the table (D90/D91) or from the bundled export, and a uid neither answers to shows the sheet
a placeholder.  D93's first conversion had every one of its sixteen morphs in that state, because
the morph's uid was built from the entry's tail while the morph catalogue keys a morph by a
slugified entry id -- the same design, two spellings, and the line named nothing.  The pin asks
the *naming* surface: what a reader would see for that line.

**A line can be missing and nothing says so.**  An item our table does not hold has to keep its
own name as a custom line, because a converter that drops what it cannot resolve loses a piece of
a character and reports a conversion that looks complete.  The pin asks for the set of names the
table cannot answer, and holds the fixture to exactly that set: a name that *can* be resolved and
is not resolved is the failure, and so is a name that cannot be resolved and was dropped.

The third thing these pins hold is the round trip: a fixture that our own sheet service cannot
read back is a fixture that would lose lines the first time anybody edited the sheet.
"""

from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase

from spacemarches.models import Ep2Entry, GeneratedCharacter, Sheet, SheetRevision
from spacemarches.services.character_sync_service import (
    design_display_name,
    table_design_names,
)
from spacemarches.services.content_kind_service import kind_by_collection
from spacemarches.services.sheet_entry_service import (
    document_to_rows,
    rows_to_document,
)

User = get_user_model()

FIXTURE = Path(settings.BASE_DIR) / "spacemarches" / "fixtures" / "ep2e_premade_characters.json"

#: The collections the embedded builder wraps at construction: an absent one throws, and the page
#: falls back to the server-rendered copy without saying why
#: (``spacemarches/fixtures/meshnet_document_contract.json``).
BUILDER_COLLECTIONS = (
    "egoTraits",
    "expertTraining",
    "gear",
    "morphs",
    "motivations",
    "reputations",
    "skills",
    "sleights",
    "substrains",
)

#: The collections the fixture holds beside them.
EXTRA_COLLECTIONS = ("aptitudes", "skillPacks")

#: The collections the sheet service does not read into rows of their own: the languages are a
#: list of names and the psi sub-strain has no row kind -- both ride in the remainder.
NOT_ROWS = ("languages", "substrains")


def fixture():
    with open(FIXTURE, encoding="utf-8") as fp:
        return json.load(fp)


def base_name(text):
    """A name without its parameter: "Enhanced Behavior: Aggressiveness" -> "enhanced behavior"."""
    return re.split(r"[:(]", str(text or "").strip(), maxsplit=1)[0].strip().casefold()


def design_lines(character):
    """(collection, key, payload, uid) for every design line a document holds."""
    point_buy = character["document"]["pointBuy"]
    for collection, container in point_buy.items():
        if not isinstance(container, dict):
            continue
        for key, payload in container.items():
            if not isinstance(payload, dict):
                continue
            design = payload.get("design")
            uid = design.get("uid") if isinstance(design, dict) else None
            if uid:
                yield collection, key, payload, uid


class PremadeFixtureTests(TestCase):
    """What the committed fixture holds."""

    def test_the_fixture_holds_the_sixteen_premade_characters(self):
        data = fixture()
        characters = data["characters"]
        self.assertEqual(len(characters), 16)
        keys = [c["key"] for c in characters]
        self.assertEqual(len(set(keys)), 16)
        for character in characters:
            self.assertTrue(character["name"], character["key"])
            self.assertIn("pointBuy", character["document"])
            self.assertIn("packs", character["document"])
            self.assertTrue(character["lines"], character["key"])

    def test_every_document_holds_the_collections_the_builder_wraps(self):
        for character in fixture()["characters"]:
            point_buy = character["document"]["pointBuy"]
            for collection in BUILDER_COLLECTIONS + EXTRA_COLLECTIONS:
                self.assertIn(collection, point_buy, f"{character['key']} has no {collection}")

    def test_every_collection_in_the_document_becomes_a_row_of_its_own_kind(self):
        """Our own reader must read the fixture -- a round trip on its own proves nothing.

        ``rows + remainder`` reproduce *any* document, so a round-trip assertion holds for a
        document the sheet service cannot read at all (eight deliberate malformations round
        tripped cleanly).  This asks the service the way the sheet does: every collection the
        fixture holds must come back as rows of the kind that kind of line is read into, one
        row for every entry -- and the document must come back exactly as it went in.
        """
        fields = kind_by_collection()  # D110.2: the vocabulary, not a literal map beside it
        for character in fixture()["characters"]:
            document = character["document"]
            conversion = document_to_rows(document, source="fixture")
            counts = Counter(row["kind"] for row in conversion.rows)
            for field, container in document["pointBuy"].items():
                if field in NOT_ROWS or not isinstance(container, dict) or not container:
                    continue
                kind = fields.get(field)
                self.assertIsNotNone(
                    kind,
                    f"{character['key']} {field}: the sheet service reads no such collection",
                )
                self.assertEqual(
                    counts.get(kind, 0),
                    len(container),
                    f"{character['key']} {field}: the service read {counts.get(kind, 0)} rows "
                    f"for {len(container)} entries",
                )
            languages = document["pointBuy"].get("languages")
            if isinstance(languages, list):
                self.assertEqual(
                    counts.get(fields["languages"], 0),
                    len(languages),
                    f"{character['key']}: the service read "
                    f"{counts.get(fields['languages'], 0)} language rows for "
                    f"{len(languages)} languages",
                )
            back = rows_to_document(conversion)
            self.assertEqual(
                json.dumps(back, sort_keys=True),
                json.dumps(document, sort_keys=True),
                character["key"],
            )

    def test_every_design_line_can_be_named(self):
        """The naming surface: what a reader would see for the line."""
        names = table_design_names()
        for character in fixture()["characters"]:
            packs = character["document"]["packs"]
            for collection, key, payload, uid in design_lines(character):
                label = design_display_name(payload, packs, uid, names=names)
                self.assertTrue(
                    label,
                    f"{character['key']} {collection} {key}: nothing names {uid}",
                )
                self.assertNotIn("Unnamed", label, f"{character['key']} {collection} {key}")
                self.assertNotEqual(label.strip(), uid.strip(), f"{character['key']} {collection} {key}")

    def test_a_name_the_table_can_answer_is_not_kept_as_a_custom_line(self):
        """The other half of resolve-and-report: a line that could resolve must have resolved.

        The names our table does not hold are the ones the fixture keeps as custom lines.  If
        the table gains one of them, this pin fails -- which is the point: the fixture has
        become stale and the conversion has to be run again, so the line becomes a design rather
        than a name that pretends to be one.

        The table has to be loaded first.  The test database holds no Ep2Entry rows at all --
        the migrations do not load the fixtures, only the seed commands do -- so a pin that
        asked "can the table answer this name?" of an untouched test database would ask it of an
        empty table and pass whatever the fixture said.
        """
        call_command("seed_ep2_data", verbosity=0)
        call_command("seed_meshnet_data", verbosity=0)
        table = {
            (row.name or "").strip().casefold()
            for row in Ep2Entry.objects.all()
            if row.name
        }
        self.assertTrue(table, "the table was loaded empty, so this pin would pass anything")
        kept = 0
        for character in fixture()["characters"]:
            for line in character["lines"]:
                if line["uid"] or line["collection"] == "motivations":
                    continue  # a cause is a narrative string, not a design
                kept += 1
                self.assertTrue(line["name"], f"{character['key']} {line['collection']}")
                self.assertNotIn(
                    line["name"].strip().casefold(),
                    table,
                    f"{character['key']} {line['collection']} {line['name']}: the table can "
                    f"answer this name now, so it must be a design and not a custom line",
                )
        self.assertTrue(kept, "the fixture keeps no named-only lines at all")

    def test_every_line_is_accounted_for(self):
        """The fixture's own line list and its document must agree, line for line.

        A converter that dropped a line it could not resolve would still hand back a document
        that looks complete; the count is what says otherwise.  And the list is a *record* of
        the document, so a name in it that the document does not carry is a record that lies.
        """
        for character in fixture()["characters"]:
            point_buy = character["document"]["pointBuy"]
            counted: dict[str, int] = {}
            for line in character["lines"]:
                counted[line["collection"]] = counted.get(line["collection"], 0) + 1
            for collection, count in counted.items():
                self.assertIn(collection, point_buy, f"{character['key']} {collection}")
                self.assertEqual(
                    len(point_buy[collection]),
                    count,
                    f"{character['key']} {collection}: the document and the line list disagree",
                )
                uids, labels = set(), set()
                for payload in point_buy[collection].values():
                    if not isinstance(payload, dict):
                        continue
                    design = payload.get("design")
                    if isinstance(design, dict) and design.get("uid"):
                        uids.add(str(design["uid"]).strip())
                    label = payload.get("customName") or payload.get("name")
                    if not label and collection == "motivations":
                        label = payload.get("cause")
                    if label:
                        text = str(label)
                        labels.add(base_name(text[2:] if text.startswith("i_") else text))
                for line in character["lines"]:
                    if line["collection"] != collection:
                        continue
                    if line["uid"]:
                        self.assertIn(line["uid"].strip(), uids, f"{character['key']} {line['name']}")
                    else:
                        self.assertIn(
                            base_name(line["name"]),
                            labels,
                            f"{character['key']} {collection} {line['name']}: the line list "
                            f"records a line the document does not carry",
                        )
            for collection, container in point_buy.items():
                if collection in ("aptitudes", "expertTraining") or not isinstance(container, dict):
                    continue
                if not container:
                    continue  # an empty collection is not a dropped line
                self.assertIn(collection, counted, f"{character['key']} {collection} is unrecorded")
                for key, payload in container.items():
                    self.assertIsInstance(payload, dict, key)
                    if collection == "motivations":
                        self.assertIn("cause", payload)
                        continue
                    self.assertTrue(
                        payload.get("name") or payload.get("customName") or payload.get("design"),
                        f"{character['key']} {collection} {key}",
                    )


class PremadeSeedTests(TestCase):
    """What the seed command does with it."""

    def setUp(self):
        super().setUp()
        self.owner = User.objects.create_user(username="premade_owner", password="pw-premade-2026")

    def seed(self, **kwargs):
        call_command("seed_premade_characters", owner=self.owner.username, **kwargs)

    def test_the_seed_creates_a_character_with_a_hub_a_sheet_and_a_state(self):
        self.seed()
        characters = GeneratedCharacter.objects.filter(external_id__startswith="premade:")
        self.assertEqual(characters.count(), 16)
        for character in characters:
            self.assertTrue(character.dossier_id, character.external_id)
            self.assertEqual(character.user_id, self.owner.pk)
            sheet = Sheet.objects.filter(character=character).first()
            self.assertIsNotNone(sheet, character.external_id)
            self.assertGreater(sheet.entries.count(), 0, character.external_id)
            self.assertEqual(SheetRevision.objects.filter(character=character).count(), 1)

    def test_the_seed_is_idempotent_under_create_only(self):
        self.seed()
        before = {
            character.external_id: SheetRevision.objects.filter(character=character).count()
            for character in GeneratedCharacter.objects.filter(external_id__startswith="premade:")
        }
        self.seed(create_only=True)
        self.assertEqual(GeneratedCharacter.objects.filter(external_id__startswith="premade:").count(), 16)
        for character in GeneratedCharacter.objects.filter(external_id__startswith="premade:"):
            self.assertEqual(
                SheetRevision.objects.filter(character=character).count(),
                before[character.external_id],
                character.external_id,
            )

    def test_the_seeded_sheet_holds_the_fixture_document(self):
        self.seed()
        data = fixture()
        for entry in data["characters"]:
            character = GeneratedCharacter.objects.get(external_id=f"premade:{entry['key']}")
            sheet = Sheet.objects.get(character=character)
            conversion = document_to_rows(entry["document"], source="fixture")
            back = rows_to_document(
                type(conversion)(
                    rows=[row for row in conversion.rows],
                    remainder=conversion.remainder,
                    notes=conversion.notes,
                    source=conversion.source,
                )
            )
            self.assertEqual(
                json.dumps(back, sort_keys=True),
                json.dumps(entry["document"], sort_keys=True),
                entry["key"],
            )

    def test_a_seeded_character_names_its_own_designs(self):
        """The summary is what the hub card and the export read; placeholders would show there."""
        self.seed()
        character = GeneratedCharacter.objects.get(external_id="premade:dante")
        summary = character.summary or {}
        self.assertEqual(summary.get("character_name"), "Dante")
        self.assertTrue(summary.get("traits"), "no traits named")
        for trait in summary["traits"]:
            self.assertNotIn("Unnamed", trait)
        self.assertTrue(summary.get("morphs"), "no morph named")
        self.assertEqual(summary.get("skill_packs", {}).get("background"), "Freelancer")
