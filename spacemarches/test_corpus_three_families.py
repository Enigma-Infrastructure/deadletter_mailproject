"""D92 -- the corpus's three families reach the book pack (docs/ep2-content-import.md §20).

The route was opened in §17.7 and the door in D90; this is the run. The pins are on the **table** and
on the **surface** -- D91's lesson, that a pin on a resolver is not a pin on what a reader sees. The
surface here is `design_pack_service.find_designs`, the function the sheet page calls with its `q`
query (`views.py:2047`), not the name resolver that feeds a rail.

Two things the corpus hands the lane that earlier pins never had to keep apart:

* the five sub-strains already in the tree carry the **export's** uid-keyed options in `system`, while
  the corpus carries its own key-keyed grants. A merge that writes `system` wholesale drops one id
  space; the pin below seeds the export shape and asserts both survive in the same row.
* the seven rep networks arrive **beside** the seven code-keyed rows, not in place of them. That
  reconciliation is the Rep pass, not this slice.

The corpus is not in this repository. These pins build the three families in a temp directory in the
corpus's own column names, so the projection and the map are exercised, not bypassed.
"""

from __future__ import annotations

import csv
import io
import tempfile
from pathlib import Path

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase

from spacemarches.models import Ep2Entry
from spacemarches.services.design_pack_service import create_custom_design_pack, find_designs

User = get_user_model()

COLUMNS = (
    "key",
    "name",
    "category",
    "pack",
    "entry_type",
    "ware_type",
    "complexity",
    "gear_points",
    "description",
    "reference",
    "storyteller_only",
    "long_description",
    "source",
    "page",
    "editor_note",
)

APTITUDES = (
    ("actioneer", "Actioneer"),
    ("extrovert", "Extrovert"),
    ("facilitator", "Facilitator"),
    ("factotum", "Factotum"),
    ("inquirer", "Inquirer"),
    ("survivor", "Survivor"),
    ("thrill-seeker", "Thrill Seeker"),
)
REPS = (
    ("civicnet", "CivicNet", "c-rep"),
    ("explorenet", "ExploreNet", "e-rep"),
    ("fame", "Fame", "f-rep"),
    ("guanxi", "Guanxi", "g-rep"),
    ("research-network-affiliates", "Research Network Affiliates", "r-rep"),
    ("the-circle-a-list", "The Circle-A List", "a-rep"),
    ("the-eye", "The Eye", "i-rep"),
)
SUBSTRAINS = (
    ("the-architect", "The Architect"),
    ("the-beast", "The Beast"),
    ("the-haunter", "The Haunter"),
    ("the-stranger", "The Stranger"),
    ("the-swarm", "The Swarm"),
    ("the-xenomorph", "The Xenomorph"),
)
#: The five the tree already had, seeded from the shipped export (§20.1).
ADOPTED = ("The Architect", "The Beast", "The Haunter", "The Stranger", "The Xenomorph")
KEY_BY_NAME = dict((name, key) for key, name in SUBSTRAINS)

REF_APTITUDE = "Eclipse Phase Second Edition p. 45"
REF_REP = "Eclipse Phase Second Edition p. 307"
REF_SUBSTRAIN = "Eclipse Phase Second Edition p. 273"


def corpus_row(key: str, name: str, category: str, *, reference: str, text: str, **extra: str) -> dict[str, str]:
    """One row in the corpus's own columns. `description` is empty in all fifteen real files."""
    row = {
        "key": key,
        "name": name,
        "category": category,
        "pack": "corpus-word",
        "entry_type": category,
        "ware_type": "",
        "complexity": "",
        "gear_points": "",
        "description": "",
        "reference": reference,
        "storyteller_only": "no",
        "long_description": text,
        "source": "ep2e-core",
        "page": "45",
        "editor_note": "",
    }
    row.update(extra)
    return row


def write_corpus(path: Path, extra: tuple[str, ...], rows: list[dict[str, str]]) -> Path:
    """Write a family's CSV: the shared fifteen columns plus that family's own."""
    header = list(COLUMNS) + list(extra)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(header)
        for row in rows:
            writer.writerow([row.get(column, "") for column in header])
    return path


class ThreeFamiliesTests(TestCase):
    """The three families through the real command and the real projection."""

    def setUp(self) -> None:
        self.owner = User.objects.create_user(username="familyowner", password="pw")
        self.pack = create_custom_design_pack(
            self.owner, name="Three Families Pack", slug="three-families-pack"
        )
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.directory = Path(self.tmp.name)

    def _run(self) -> str:
        out = io.StringIO()
        call_command(
            "import_ep2_csv",
            corpus=str(self.directory),
            pack=self.pack.slug,
            user=self.owner.username,
            stdout=out,
        )
        return out.getvalue()

    def _aptitudes(self) -> None:
        write_corpus(
            self.directory / "ep2e_aptitude_templates.csv",
            ("cog",),
            [
                corpus_row(
                    key,
                    name,
                    "aptitude-template",
                    reference=REF_APTITUDE,
                    text=f"{name} is an aptitude template.",
                    cog="10",
                )
                for key, name in APTITUDES
            ],
        )

    def _reps(self) -> None:
        write_corpus(
            self.directory / "ep2e_rep_networks.csv",
            ("rep_code",),
            [
                corpus_row(
                    key,
                    name,
                    "rep-network",
                    reference=REF_REP,
                    text=f"{name} is a reputation network.",
                    rep_code=code,
                )
                for key, name, code in REPS
            ],
        )

    def _substrains(self) -> None:
        write_corpus(
            self.directory / "ep2e_psi_substrains.csv",
            ("free_sleight_keys", "negative_trait_keys"),
            [
                corpus_row(
                    key,
                    name,
                    "psi-substrain",
                    reference=REF_SUBSTRAIN,
                    text=f"{name} is a sub-strain.",
                    free_sleight_keys=f"sleight-{key}",
                    negative_trait_keys=f"trait-{key}",
                )
                for key, name in SUBSTRAINS
            ],
        )

    def test_seven_aptitude_templates_land_with_reference_and_text(self) -> None:
        self._aptitudes()
        self._run()

        rows = Ep2Entry.objects.filter(design_pack=self.pack, category="aptitude_template")
        self.assertEqual(
            set(rows.values_list("name", flat=True)), set(name for _, name in APTITUDES)
        )
        self.assertEqual(rows.count(), 7)
        for row in rows:
            self.assertEqual(row.entry_type, "aptitude-template")
            self.assertEqual(row.reference, REF_APTITUDE)
            self.assertEqual(row.system["corpus"]["long_description"], f"{row.name} is an aptitude template.")

    def test_merged_sub_strains_keep_export_options_beside_corpus_grants(self) -> None:
        """D92's non-vacuous pin: a wholesale `system` write drops the export's id space."""
        seeded: dict[str, Ep2Entry] = {}
        for index, name in enumerate(ADOPTED):
            seeded[name] = Ep2Entry.objects.create(
                design_pack=self.pack,
                source="meshnet",
                pack="ep-crb",
                entry_id=f"ep-crb:exovirusSubstrain:uid{index}",
                name=name,
                entry_type="exovirusSubstrain",
                category="exovirus_substrain",
                description=f"Export text for {name}.",
                reference="MeshNet export",
                system={
                    "freeSleightOptions": {f"uid{index}": f"Sleight {index}"},
                    "negativeTraitOptions": {f"uid{index}": f"Trait {index}"},
                },
            )

        self._substrains()
        self._run()

        rows = Ep2Entry.objects.filter(design_pack=self.pack, category="exovirus_substrain")
        self.assertEqual(rows.count(), 6)  # five adopted, one new
        for name, original in seeded.items():
            merged = Ep2Entry.objects.get(pk=original.pk)
            self.assertEqual(merged.entry_id, original.entry_id)
            # MERGE_KEEPS_BLANK: the corpus is silent on `description`, so the export's text stands.
            self.assertEqual(merged.description, original.description)
            # Where the corpus does speak it is the authority -- its reference wins (D88).
            self.assertEqual(merged.reference, REF_SUBSTRAIN)
            # Both id spaces, in one row: the export's options and the corpus's grants.
            self.assertEqual(merged.system["freeSleightOptions"], original.system["freeSleightOptions"])
            self.assertEqual(merged.system["negativeTraitOptions"], original.system["negativeTraitOptions"])
            key = KEY_BY_NAME[name]
            self.assertEqual(merged.system["corpus"]["free_sleight_keys"], f"sleight-{key}")
            self.assertEqual(merged.system["corpus"]["negative_trait_keys"], f"trait-{key}")

        swarm = rows.get(name="The Swarm")
        self.assertEqual(swarm.entry_id, f"{self.pack.slug}:the-swarm")  # honest, key-derived
        self.assertEqual(swarm.system["corpus"]["free_sleight_keys"], "sleight-the-swarm")

    def test_seven_named_rep_rows_arrive_beside_the_seven_code_keyed_ones(self) -> None:
        coded = []
        for code in ("@-rep", "c-rep", "e-rep", "g-rep", "i-rep", "r-rep", "x-rep"):
            coded.append(
                Ep2Entry.objects.create(
                    design_pack=self.pack,
                    source="meshnet",
                    pack="ep-crb",
                    entry_id=f"ep-crb:rep:{code}",
                    name=code,
                    entry_type="rep",
                    category="rep",
                    system={},
                )
            )

        self._reps()
        self._run()

        rows = Ep2Entry.objects.filter(design_pack=self.pack, category="rep")
        self.assertEqual(rows.count(), 14)
        for original in coded:
            unchanged = Ep2Entry.objects.get(pk=original.pk)
            self.assertEqual(unchanged.entry_type, "rep")
            self.assertEqual(unchanged.system, {})
        for _, name, code in REPS:
            named = rows.get(name=name)
            self.assertEqual(named.category, "rep")
            self.assertEqual(named.entry_type, "rep-network")  # what the row *is*, not where it lands
            self.assertEqual(named.system["corpus"]["rep_code"], code)

    def test_the_sheet_catalogue_lookup_answers_the_new_names(self) -> None:
        """The surface: `find_designs` is what `views.py:2047` calls for the sheet's `q` field."""
        self._aptitudes()
        self._reps()
        self._run()

        matches = find_designs("Actioneer")
        self.assertTrue(matches)
        self.assertEqual(matches[0]["name"], "Actioneer")
        self.assertEqual(matches[0]["category"], "aptitude_template")
        self.assertEqual(matches[0]["entry_id"], f"{self.pack.slug}:actioneer")

        matches = find_designs("CivicNet")
        self.assertTrue(matches)
        self.assertEqual(matches[0]["name"], "CivicNet")
        self.assertEqual(matches[0]["category"], "rep")
