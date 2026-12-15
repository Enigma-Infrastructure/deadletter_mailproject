"""The seven words the lane used to refuse, and the rows they merge onto (D88).

`docs/ep2-content-import.md` §16.2 is the measurement and §17 the brief. All seven words
`REFUSED_CATEGORIES` held are core 2e content; four of them were already in the tree as the `skill_pack`
rows the sheet reads, two needed categories the model did not have, and one (`rep-network`) arrives
beside the code-keyed rows it will be reconciled with in the Rep pass.

What these pins assert is behaviour, not wording:

* every word the corpus declares maps somewhere, and a word nobody has heard of is still refused;
* the corpus's own columns travel with the row instead of being dropped -- that is where a sub-strain's
  grants, a skill package's skill list, and a rep network's code live;
* a row that belongs to an entry the tree already has **merges onto it by name** rather than adding a
  second row with the same name. That is the pin this slice exists for: the sheet reads those rows by
  category, so a duplicate is a second Background in the list, and importing twice must change nothing.
"""

from __future__ import annotations

import io
import tempfile
from pathlib import Path

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase

from spacemarches.models import Ep2Entry
from spacemarches.services.character_sync_service import get_sheet_skill_pack_choices
from spacemarches.services.design_pack_service import VALID_ENTRY_CATEGORIES, create_custom_design_pack
from spacemarches.services.ep2_corpus_service import (
    CATEGORY_MAP,
    REFUSED_CATEGORIES,
    SKILL_PACK_SLOTS,
    mapped_category,
    project_file,
    refusal_reason,
)

User = get_user_model()

#: The corpus's shared block: its first eleven columns are `ep2_csv_service.CSV_COLUMNS` exactly.
SHARED = (
    "key,name,category,pack,entry_type,ware_type,complexity,gear_points,description,reference,"
    "storyteller_only,long_description,source,page,editor_note"
)

#: The word each of the seven was refused as, and where it goes now (D88).
LANE = {
    "disorder": "trait",
    "ware-package": "gear",
    "gear-pack": "gear",
    "background": "skill_pack",
    "career": "skill_pack",
    "interest": "skill_pack",
    "faction": "skill_pack",
    "aptitude-template": "aptitude_template",
    "psi-substrain": "exovirus_substrain",
    "rep-network": "rep",
}


def corpus_file(path: Path, extra: str, rows: list[tuple[str, str, str, str]]) -> Path:
    """One corpus file: the shared block, one category-specific column, and `(key, name, category, value)` rows."""
    lines = [SHARED + "," + extra]
    for key, name, category, value in rows:
        lines.append(
            ",".join(
                [
                    key,
                    name,
                    category,
                    "corpus-word",
                    category,
                    "",
                    "",
                    "",
                    "",  # description: empty in all fifteen real files
                    "EP2e p. 1",
                    "no",
                    "Longer text.",
                    "ep2e-core",
                    "1",
                    "",
                    str(value),
                ]
            )
        )
    path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="")
    return path


class TheSevenWordsTests(TestCase):
    """The vocabulary, and what the lane does with a word it has never seen."""

    def test_every_word_the_lane_used_to_refuse_now_maps_somewhere(self):
        self.assertEqual(REFUSED_CATEGORIES, {})
        self.assertEqual(CATEGORY_MAP, LANE)
        for word, target in LANE.items():
            self.assertEqual(mapped_category(word), target)
        # The model's own words pass through untouched, and keep their own entry_type with them.
        for word in ("gear", "morph", "trait", "sleight", "skill"):
            self.assertEqual(mapped_category(word), word)

    def test_a_word_nobody_has_heard_of_is_still_refused_with_a_reason(self):
        self.assertIsNone(mapped_category("a-category-from-the-future"))
        self.assertTrue(refusal_reason("a-category-from-the-future"))

    def test_the_two_new_categories_are_categories_the_model_can_store(self):
        choices = dict(Ep2Entry.CATEGORY_CHOICES)
        self.assertEqual(choices.get("aptitude_template"), "Aptitude Template")
        self.assertEqual(choices.get("exovirus_substrain"), "Sub-strain")
        self.assertTrue({"aptitude_template", "exovirus_substrain"} <= VALID_ENTRY_CATEGORIES)
        # A choice the field cannot hold is not a choice: `exovirus_substrain` is 18 characters.
        longest = max(category for category, _ in Ep2Entry.CATEGORY_CHOICES)
        self.assertGreaterEqual(Ep2Entry._meta.get_field("category").max_length, len(longest))

    def test_the_four_pack_words_carry_the_slot_the_sheet_groups_on(self):
        header = SHARED.split(",")
        rows = [
            dict(zip(header, ("colonist", "Colonist", "background") + ("corpus-word", "background") + ("",) * 10)),
            dict(zip(header, ("colonist", "Colonist", "career") + ("corpus-word", "career") + ("",) * 10)),
        ]
        projection = project_file(rows)

        self.assertEqual([row["category"] for row in projection.rows], ["skill_pack", "skill_pack"])
        self.assertEqual(
            [row["_system_extra"]["skillPackType"] for row in projection.rows], ["background", "career"]
        )
        self.assertEqual(set(SKILL_PACK_SLOTS), {"background", "career", "interest", "faction"})
        # A word that is not a pack word carries no slot, or every row would claim to be a Background.
        others = project_file([dict(zip(header, ("grip-pads", "Grip Pads", "gear") + ("corpus-word", "ware") + ("",) * 10))])
        self.assertNotIn("_system_extra", others.rows[0])

    def test_the_corpus_columns_outside_the_lane_travel_with_the_row(self):
        header = SHARED.split(",")
        fields = ("architect", "The Architect", "psi-substrain", "corpus-word", "psi-substrain") + ("",) * 10
        row = dict(zip(header, fields))
        row["free_sleight_keys"] = "psychic-stab|psi-sense"
        projection = project_file([row])

        self.assertEqual(projection.rows[0]["category"], "exovirus_substrain")
        self.assertEqual(
            projection.rows[0]["_corpus_bin"], {"free_sleight_keys": "psychic-stab|psi-sense"}
        )


class TheCorpusDoorTests(TestCase):
    """Through the command, onto the model: what a row keeps, and what it merges with."""

    def setUp(self) -> None:
        self.owner = User.objects.create_user(username="corpusowner2", password="pw")
        self.pack = create_custom_design_pack(self.owner, name="D88 Pack", slug="d88-pack")
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.directory = Path(self.tmp.name)

    def _run(self, **over):
        out = io.StringIO()
        call_command(
            "import_ep2_csv",
            corpus=str(self.directory),
            pack=self.pack.slug,
            user=self.owner.username,
            stdout=out,
            **over,
        )
        return out.getvalue()

    def test_a_sub_strains_grants_reach_the_row(self):
        corpus_file(
            self.directory / "ep2e_psi_substrains.csv",
            "free_sleight_keys",
            [("architect", "The Architect", "psi-substrain", "psychic-stab|psi-sense")],
        )
        self._run()

        entry = Ep2Entry.objects.get(design_pack=self.pack, name="The Architect")
        self.assertEqual(entry.category, "exovirus_substrain")
        self.assertEqual(entry.entry_type, "psi-substrain")  # the corpus's word rides through
        self.assertEqual(entry.system["corpus"]["free_sleight_keys"], "psychic-stab|psi-sense")
        self.assertEqual(entry.system["corpus"]["long_description"], "Longer text.")

    def test_a_packs_skill_list_reaches_the_row_under_its_slot(self):
        corpus_file(
            self.directory / "ep2e_backgrounds.csv",
            "skills",
            [("colonist", "Colonist", "background", "Free Fall=40|Survival=30")],
        )
        self._run()

        entry = Ep2Entry.objects.get(design_pack=self.pack, name="Colonist")
        self.assertEqual(entry.category, "skill_pack")
        self.assertEqual(entry.system["skillPackType"], "background")
        self.assertEqual(entry.system["corpus"]["skills"], "Free Fall=40|Survival=30")

    def test_an_aptitude_templates_six_aptitudes_reach_the_row(self):
        corpus_file(
            self.directory / "ep2e_aptitude_templates.csv",
            "cog",
            [("actioneer", "Actioneer", "aptitude-template", "15")],
        )
        self._run()

        entry = Ep2Entry.objects.get(design_pack=self.pack, name="Actioneer")
        self.assertEqual(entry.category, "aptitude_template")
        self.assertEqual(entry.system["corpus"]["cog"], "15")

    def test_a_rep_network_arrives_beside_the_row_keyed_by_its_code(self):
        Ep2Entry.objects.create(
            design_pack=self.pack,
            source="meshnet",
            pack="ep-crb",
            entry_id="ep-crb:c-rep",
            name="c-rep",
            entry_type="rep",
            category="rep",
            is_custom=False,
        )
        corpus_file(
            self.directory / "ep2e_rep_networks.csv",
            "rep_code",
            [("civicnet", "CivicNet", "rep-network", "c-rep")],
        )
        self._run()

        rows = Ep2Entry.objects.filter(design_pack=self.pack, category="rep")
        self.assertEqual(rows.count(), 2)  # the code row stays; the corpus's row arrives beside it
        civicnet = rows.get(name="CivicNet")
        self.assertEqual(civicnet.entry_type, "rep-network")
        self.assertEqual(civicnet.system["corpus"]["rep_code"], "c-rep")


class MergeOntoTheRowThatExistsTests(TestCase):
    """The pin this slice exists for: the sheet reads these rows, so a duplicate is a second Background."""

    def setUp(self) -> None:
        self.owner = User.objects.create_user(username="mergeowner", password="pw")
        self.pack = create_custom_design_pack(self.owner, name="Merge Pack", slug="merge-pack")
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.directory = Path(self.tmp.name)
        # The row the tree already has: MeshNet's Foundry id, and the sheet's own slot marker.
        self.existing = Ep2Entry.objects.create(
            design_pack=self.pack,
            source="meshnet",
            pack="ep-crb",
            entry_id="ep-crb:skillPack:1j8A45u7QK8t3WKv",
            name="Colonist",
            entry_type="skillPack",
            category="skill_pack",
            description="Text the tree already had.",
            reference="EP2e p. 38",
            is_custom=False,
            system={"skillPackType": "background"},
        )

    def _corpus(self, skills: str = "Free Fall=40|Survival=30") -> None:
        corpus_file(
            self.directory / "ep2e_backgrounds.csv",
            "skills",
            [("colonist", "Colonist", "background", skills)],
        )

    def _run(self, **over):
        out = io.StringIO()
        call_command(
            "import_ep2_csv",
            corpus=str(self.directory),
            pack=self.pack.slug,
            user=self.owner.username,
            stdout=out,
            **over,
        )
        return out.getvalue()

    def test_a_corpus_row_merges_onto_the_row_that_already_exists(self):
        self._corpus()
        output = self._run()

        self.assertEqual(Ep2Entry.objects.filter(category="skill_pack").count(), 1)
        merged = Ep2Entry.objects.get(pk=self.existing.pk)
        self.assertEqual(merged.entry_id, "ep-crb:skillPack:1j8A45u7QK8t3WKv")  # the identity stands
        self.assertEqual(merged.system["corpus"]["skills"], "Free Fall=40|Survival=30")
        self.assertIn("1 updated", output)

    def test_a_blank_corpus_column_does_not_blank_the_row_it_merges_onto(self):
        """The corpus's `description` column is empty in all fifteen files; silence is not a claim."""
        self._corpus()
        self._run()

        merged = Ep2Entry.objects.get(pk=self.existing.pk)
        # The corpus is silent on `description` (its column is empty in all fifteen files), so the
        # row keeps what it said. Where the corpus *does* speak, it wins: it is the authority.
        self.assertEqual(merged.description, "Text the tree already had.")
        self.assertEqual(merged.reference, "EP2e p. 1")
        self.assertEqual(merged.system["corpus"]["long_description"], "Longer text.")

    def test_importing_the_same_corpus_twice_adds_nothing(self):
        self._corpus()
        self._run()
        output = self._run()

        self.assertEqual(Ep2Entry.objects.filter(category="skill_pack").count(), 1)
        self.assertIn("Imported 0 new, 1 updated", output)

    def test_the_sheet_offers_the_merged_row_once(self):
        self._corpus()
        self._run()

        offered = [choice["name"] for choice in get_sheet_skill_pack_choices()["background"]]
        self.assertEqual(offered.count("Colonist"), 1)

    def test_a_name_no_row_has_is_created_rather_than_merged(self):
        corpus_file(
            self.directory / "ep2e_backgrounds.csv",
            "skills",
            [("farcaster", "Farcaster", "background", "Interface=40")],
        )
        self._run()

        rows = Ep2Entry.objects.filter(category="skill_pack")
        self.assertEqual(rows.count(), 2)
        farcaster = rows.get(name="Farcaster")
        self.assertEqual(farcaster.entry_id, "merge-pack:farcaster")  # created, key-derived
        self.assertEqual(farcaster.system["skillPackType"], "background")

    def test_a_sub_strain_merges_by_name_once_it_is_in_its_own_category(self):
        Ep2Entry.objects.create(
            design_pack=self.pack,
            source="meshnet",
            pack="ep-crb",
            entry_id="ep-crb:exovirusSubstrain:9xyz",
            name="The Architect",
            entry_type="exovirusSubstrain",
            category="exovirus_substrain",
            is_custom=False,
        )
        corpus_file(
            self.directory / "ep2e_psi_substrains.csv",
            "free_sleight_keys",
            [
                ("architect", "The Architect", "psi-substrain", "psychic-stab"),
                ("swarm", "The Swarm", "psi-substrain", "psi-claws"),
            ],
        )
        self._run()

        rows = Ep2Entry.objects.filter(category="exovirus_substrain")
        self.assertEqual(rows.count(), 2)  # the row it had, and the one only the corpus carries
        self.assertEqual(rows.get(name="The Architect").entry_id, "ep-crb:exovirusSubstrain:9xyz")
        self.assertEqual(rows.get(name="The Architect").system["corpus"]["free_sleight_keys"], "psychic-stab")
        self.assertEqual(rows.get(name="The Swarm").system["corpus"]["free_sleight_keys"], "psi-claws")
