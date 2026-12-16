"""D97 -- identity for a sub-strain's two grants (docs/ep2-content-import.md §22).

This is increment A of §21.4, not the bundle itself: no sheet line is written, no option is
chosen, no constraint is enforced and no surface is changed. The pins assert the **row** a grant
names, because §21.2 measured that the corpus's display names and slugs are not identities. The
hard case is the export uid that points at a row with a different name (`Implant Skill` in the
corpus, `Implant Memory` in the table): a name-first resolver would pass every other grant and
still be wrong there.
"""

from __future__ import annotations

from django.test import TestCase

from spacemarches.models import Ep2Entry
from spacemarches.services.strain_grant_service import (
    RESOLVED_BY_NAME,
    RESOLVED_BY_UID,
    GrantResolution,
    resolve_grant,
)


def make_row(entry_id: str, name: str, category: str, *, pack: str = "ep-crb") -> Ep2Entry:
    return Ep2Entry.objects.create(
        source="meshnet",
        pack=pack,
        entry_id=entry_id,
        name=name,
        entry_type="test",
        category=category,
    )


def make_strain(*, options: str, export: dict | None = None, name: str = "The Architect") -> Ep2Entry:
    system = {"corpus": {"free_sleight_options": options}}
    if export is not None:
        system["freeSleightOptions"] = export
    return Ep2Entry.objects.create(
        source="meshnet",
        pack="psi-substrains",
        entry_id=f"ep-crb:exovirusSubstrain:{name}",
        name=name,
        entry_type="exovirusSubstrain",
        category=Ep2Entry.CATEGORY_EXOVIRUS_SUBSTRAIN,
        system=system,
    )


class StrainGrantResolutionTests(TestCase):
    def test_export_uid_beats_a_name_collision(self) -> None:
        """The corpus says 'Implant Skill'; the export uid names 'Implant Memory'."""
        strain = make_strain(
            options="Grok | Implant Skill",
            export={
                "k000000000000000": {"design": {"uid": "chiSleight:ep-crb:grok-uid"}},
                "k000000000000001": {"design": {"uid": "gammaSleight:ep-crb:implant-uid"}},
            },
        )
        intended = make_row(
            "ep-crb:gammaSleight:implant-uid", "Implant Memory", Ep2Entry.CATEGORY_SLEIGHT
        )
        decoy = make_row(
            "ep-crb:implant-skill", "Implant Skill", Ep2Entry.CATEGORY_SLEIGHT
        )

        result = resolve_grant(strain, "free_sleight", "Implant Skill")

        self.assertTrue(result.resolved)
        self.assertEqual(result.entry, intended)
        self.assertNotEqual(result.entry, decoy)
        self.assertEqual(result.reason, RESOLVED_BY_UID)

    def test_bracketed_trait_option_resolves_through_the_uid(self) -> None:
        strain = Ep2Entry.objects.create(
            source="meshnet",
            pack="psi-substrains",
            entry_id="ep-crb:exovirusSubstrain:architect",
            name="The Architect",
            entry_type="exovirusSubstrain",
            category=Ep2Entry.CATEGORY_EXOVIRUS_SUBSTRAIN,
            system={
                "corpus": {"negative_trait_options": "Mental Disorder [Bipolar Disorder]"},
                "negativeTraitOptions": {
                    "k000000000000000": {"design": {"uid": "trait:ep-crb:bipolar-uid"}}
                },
            },
        )
        intended = make_row(
            "ep-crb:trait:bipolar-uid", "Bipolar Disorder", Ep2Entry.CATEGORY_TRAIT
        )
        make_row(
            "ep-crb:mental-disorder-bipolar",
            "Mental Disorder [Bipolar Disorder]",
            Ep2Entry.CATEGORY_TRAIT,
        )

        result = resolve_grant(strain, "negative_trait", "Mental Disorder [Bipolar Disorder]")

        self.assertEqual(result.entry, intended)
        self.assertEqual(result.reason, RESOLVED_BY_UID)

    def test_corpus_only_strain_falls_back_to_a_unique_exact_name(self) -> None:
        """The Swarm has no export dict; its sleight is the one ep-mult row named 'Swarm Mind'."""
        strain = make_strain(options="Swarm Mind", name="The Swarm")
        swarm_mind = make_row(
            "ep-mult:swarm-mind", "Swarm Mind", Ep2Entry.CATEGORY_SLEIGHT, pack="psi-chi-sleights"
        )

        result = resolve_grant(strain, "free_sleight", "Swarm Mind")

        self.assertEqual(result.entry, swarm_mind)
        self.assertEqual(result.reason, RESOLVED_BY_NAME)

    def test_unresolvable_trait_is_reported_not_guessed(self) -> None:
        """'Swarm Unity' has no row; a substring hit is not an identity."""
        strain = Ep2Entry.objects.create(
            source="custom",
            pack="psi-substrains",
            entry_id="ep-crb:the-swarm",
            name="The Swarm",
            entry_type="psi-substrain",
            category=Ep2Entry.CATEGORY_EXOVIRUS_SUBSTRAIN,
            system={
                "corpus": {"negative_trait_options": "Enhanced Behavior [Swarm Unity]=2"}
            },
        )
        make_row("ep-crb:trait:near", "Swarm Unity Protocol", Ep2Entry.CATEGORY_TRAIT)

        result = resolve_grant(
            strain, "negative_trait", "Enhanced Behavior [Swarm Unity]=2"
        )

        self.assertFalse(result.resolved)
        self.assertIsNone(result.entry)
        self.assertIn("no trait row named 'Swarm Unity'", result.reason)

    def test_an_ambiguous_exact_name_is_not_a_first_hit(self) -> None:
        strain = make_strain(options="Grok", name="The Swarm")
        make_row("ep-crb:chiSleight:one", "Grok", Ep2Entry.CATEGORY_SLEIGHT)
        make_row("ep-mult:grok", "Grok", Ep2Entry.CATEGORY_SLEIGHT, pack="psi-chi-sleights")

        result = resolve_grant(strain, "free_sleight", "Grok")

        self.assertFalse(result.resolved)
        self.assertIsNone(result.entry)
        self.assertIn("2 sleight rows named 'Grok'", result.reason)

    def test_disagreeing_option_lists_are_reported_not_zip_truncated(self) -> None:
        strain = make_strain(
            options="Grok | Implant Skill",
            export={"k000000000000000": {"design": {"uid": "chiSleight:ep-crb:grok-uid"}}},
        )
        make_row("ep-crb:chiSleight:grok-uid", "Grok", Ep2Entry.CATEGORY_SLEIGHT)

        result = resolve_grant(strain, "free_sleight", "Implant Skill")

        self.assertFalse(result.resolved)
        self.assertIsNone(result.entry)
        self.assertIn("export lists 1 options, the corpus lists 2", result.reason)

    def test_an_unknown_option_is_not_resolved_to_the_first_grant(self) -> None:
        strain = make_strain(
            options="Grok",
            export={"k000000000000000": {"design": {"uid": "chiSleight:ep-crb:grok-uid"}}},
        )
        make_row("ep-crb:chiSleight:grok-uid", "Grok", Ep2Entry.CATEGORY_SLEIGHT)

        result = resolve_grant(strain, "free_sleight", "Not Offered")

        self.assertIsInstance(result, GrantResolution)
        self.assertFalse(result.resolved)
        self.assertIn("is not an option", result.reason)
