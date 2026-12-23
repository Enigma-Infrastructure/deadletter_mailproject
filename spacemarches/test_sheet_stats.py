"""Reading a base number out of a sheet document.

Pure functions over the stored document, so these are fast and need no database: the point is what
the document says, and the shapes used here are the ones found in the rows that actually exist
(point_buy_v2 mostly empty, life_path with `aptitude_checks` and either shape of `skills`).
"""
from types import SimpleNamespace

from django.test import SimpleTestCase

from spacemarches.services import sheet_stat_service as stats


def sheet(raw_data):
    """A character-shaped object: these functions read nothing but the document."""
    return SimpleNamespace(raw_data=raw_data)


LIFE_PATH = sheet(
    {
        "pointBuy": {
            "aptitudes": {"cog": 15, "int": 15, "ref": 15, "sav": 15, "som": 15, "wil": 20},
            "skills": {"Athletics": 40, "Interface": 60},
        },
        "lifePath": {
            "sheet": {
                "aptitudes": {"cog": 15, "int": 15, "ref": 15, "sav": 15, "som": 15, "wil": 20},
                "aptitude_checks": {
                    "cog": 45,
                    "int": 45,
                    "ref": 45,
                    "sav": 45,
                    "som": 45,
                    "wil": 60,
                },
            }
        },
    }
)

POINT_BUY = sheet(
    {"pointBuy": {"aptitudes": {"cog": 10, "int": 10, "ref": 10, "sav": 10, "som": 10, "wil": 10}}}
)

IN_PROGRESS = sheet({"pointBuy": {"aptitudes": {}, "skills": {}}})

KEYED = sheet(
    {
        "pointBuy": {
            "aptitudes": {"cog": 15, "int": 10, "ref": 15, "sav": 15, "som": 20, "wil": 20},
            "skills": {
                "activeSkill:ep-crb:7O13YYJMcejRbw1T": {
                    "design": {"uid": "activeSkill:ep-crb:7O13YYJMcejRbw1T"},
                    "points": 90,
                    "type": "activeSkill",
                },
                "Athletics": 40,
            },
        }
    }
)


class AptitudeCheckTests(SimpleTestCase):
    def test_a_stated_check_is_read_rather_than_recomputed(self):
        self.assertEqual(stats.aptitude_checks(LIFE_PATH)["wil"], 60)
        self.assertEqual(stats.aptitude_checks(LIFE_PATH)["cog"], 45)

    def test_a_check_is_the_aptitude_times_three_when_the_sheet_does_not_state_it(self):
        checks = stats.aptitude_checks(POINT_BUY)
        self.assertEqual(set(checks), set(stats.APTITUDE_KEYS))
        self.assertTrue(all(value == 30 for value in checks.values()))

    def test_the_stated_check_wins_over_a_computed_one(self):
        # The document is the authority on its own numbers: a sheet whose aptitudes were edited
        # after the checks were stated must not silently re-derive checks nobody saw.
        edited = sheet(
            {
                "pointBuy": {"aptitudes": {"cog": 20, "int": 20, "ref": 20, "sav": 20, "som": 20, "wil": 20}},
                "lifePath": {"sheet": {"aptitude_checks": {"cog": 45}}},
            }
        )
        self.assertEqual(stats.aptitude_checks(edited)["cog"], 45)

    def test_an_aptitude_that_is_absent_is_absent_not_zero(self):
        partial = sheet({"pointBuy": {"aptitudes": {"cog": 12}}})
        checks = stats.aptitude_checks(partial)
        self.assertEqual(checks, {"cog": 36})

    def test_a_number_written_as_a_string_is_still_a_number(self):
        quoted = sheet({"pointBuy": {"aptitudes": {"cog": "12", "int": " 15 "}}})
        self.assertEqual(stats.aptitude_checks(quoted)["cog"], 36)
        self.assertEqual(stats.aptitude_checks(quoted)["int"], 45)

    def test_a_bool_is_not_a_number(self):
        # Python says True == 1; a sheet saying `true` where a number belongs is a document this
        # cannot read, and inventing a base out of it would be worse than offering none.
        odd = sheet({"pointBuy": {"aptitudes": {"cog": True, "int": 10}}})
        self.assertEqual(stats.aptitudes(odd), {"int": 10})


class NamedSkillTests(SimpleTestCase):
    def test_a_skill_stored_as_a_name_and_a_number_is_offered(self):
        skills = stats.named_skills(LIFE_PATH)
        self.assertEqual(skills["Interface"], 60)
        self.assertEqual(skills["Athletics"], 40)

    def test_a_skill_stored_by_identity_is_offered_under_the_name_the_lane_gives_it(self):
        # Revised in place 2026-12-22 (D119). This pin used to assert that a keyed row was
        # counted and *not* offered, with `named_skills(KEYED) == {"Athletics": 40}`. That was
        # true of the reader and false of the document: the fixture's uid is
        # `activeSkill:ep-crb:7O13YYJMcejRbw1T` and the bundled export already names that key
        # ("Kinesics"), so the row was nameable all along and only this module declined to ask.
        # `keyed_skill_count` still says how the row is *stored*; what changed is that storage
        # is no longer a reason to withhold it.
        self.assertEqual(stats.keyed_skill_count(KEYED), 1)
        self.assertEqual(stats.named_skills(KEYED), {"Athletics": 40, "Kinesics": 90})
        labels = [option.label for option in stats.base_options(KEYED)]
        self.assertIn("Kinesics", labels)
        # The uid is still not a name, and never becomes one.
        self.assertNotIn("activeSkill:ep-crb:7O13YYJMcejRbw1T", stats.named_skills(KEYED))

    def test_a_keyed_row_nothing_can_name_is_counted_and_not_offered(self):
        # D119: the honest half of the pin above. A uid no source can name is left out and
        # counted -- never offered as its uid, and never silently dropped (Q9).
        unnamed = sheet(
            {"pointBuy": {"skills": {"activeSkill:ep-crb:ZZZZnotarealkey": {"points": 90}}}}
        )
        self.assertEqual(stats.named_skills(unnamed), {})
        self.assertEqual(stats.base_options(unnamed), [])
        self.assertEqual(stats.unresolved_skill_count(unnamed), 1)
        self.assertIn("could not be resolved", stats.no_options_reason(unnamed))

    def test_a_keyed_row_with_no_whole_number_is_not_offered_and_not_called_unnameable(self):
        # D119: nameable but numberless is a different sentence from unnameable. Character pk
        # 42 on this box carries one such row ("Fray (corrected)"), which is why a premade
        # offers 16 bases and not 17.
        numberless = sheet(
            {"pointBuy": {"skills": {"activeSkill:ep-crb:7O13YYJMcejRbw1T": {"points": None}}}}
        )
        self.assertEqual(stats.named_skills(numberless), {})
        self.assertEqual(stats.base_options(numberless), [])
        self.assertEqual(stats.unresolved_skill_count(numberless), 0)
        self.assertIn("no numbers", stats.no_options_reason(numberless))

    def test_the_table_names_a_row_the_bundled_export_does_not_know(self):
        # D119: `names` is the table's own index, passed in rather than queried here
        # (`table_design_names`'s rule). A corpus row the export never listed is nameable only
        # this way. Measured on this box: 188 of the 191 keyed rows name, 185 of them from the
        # bundled fixture alone -- so the table earns its place for exactly three.
        corpus = sheet({"pointBuy": {"skills": {"ep-crb:actioneer": {"points": 25}}}})
        self.assertEqual(stats.named_skills(corpus), {})
        self.assertEqual(
            stats.named_skills(corpus, names={"ep-crb:actioneer": "Actioneer"}),
            {"Actioneer": 25},
        )

    def test_a_sheet_with_no_numbers_says_so_in_words(self):
        self.assertEqual(stats.base_options(IN_PROGRESS), [])
        self.assertEqual(stats.keyed_skill_count(IN_PROGRESS), 0)
        self.assertIn("no numbers", stats.no_options_reason(IN_PROGRESS))

        # Keyed skills and nothing else, none of them nameable: the roller has numbers it cannot
        # name, and the message has to say that rather than "no numbers", which is a different
        # and false claim. Revised in place 2026-12-22 (D119): the fixture's uid used to be a
        # real export key ("Kinesics"), so this asserted the message about a row that was
        # nameable -- and D119 made such a row offered instead of explained.
        keyed_only = sheet(
            {"pointBuy": {"skills": {"activeSkill:ep-crb:ZZZZnotarealkey": {"points": 90}}}}
        )
        self.assertEqual(stats.base_options(keyed_only), [])
        self.assertIn("could not be resolved", stats.no_options_reason(keyed_only))

    def test_a_document_that_is_not_a_document_does_not_raise(self):
        for broken in (sheet({}), sheet({"pointBuy": "nonsense"}), sheet({"pointBuy": None})):
            self.assertEqual(stats.base_options(broken), [])
            self.assertEqual(stats.keyed_skill_count(broken), 0)


class BaseOptionTests(SimpleTestCase):
    def test_aptitudes_come_first_then_skills(self):
        kinds = [option.kind for option in stats.base_options(LIFE_PATH)]
        self.assertEqual(kinds[:6], [stats.KIND_APTITUDE] * 6)
        self.assertEqual(set(kinds[6:]), {stats.KIND_SKILL})

    def test_the_aptitude_label_says_check_because_that_is_the_number_it_is(self):
        labels = [option.label for option in stats.base_options(LIFE_PATH)]
        self.assertIn("WIL check", labels)
        self.assertIn("Interface", labels)

    def test_a_base_can_be_looked_up_by_the_label_the_form_sent(self):
        self.assertEqual(stats.base_for(LIFE_PATH, "Interface"), 60)
        self.assertEqual(stats.base_for(LIFE_PATH, "  interface  "), 60)
        self.assertEqual(stats.base_for(LIFE_PATH, "wil CHECK"), 60)

    def test_an_unknown_label_is_none_rather_than_zero(self):
        self.assertIsNone(stats.base_for(LIFE_PATH, "Fencing"))
        self.assertIsNone(stats.base_for(LIFE_PATH, ""))
        self.assertIsNone(stats.base_for(LIFE_PATH, None))


# MeshNet's own schema keys the aptitudes by full name (`cognition`), and a document that
# round-tripped through the embedded component comes back that way. A sheet written in either
# spelling has the same numbers, so both have to be read.
FULL_NAMES = sheet(
    {
        "pointBuy": {
            "aptitudes": {
                "cognition": 10,
                "intuition": 20,
                "reflexes": 30,
                "savvy": 5,
                "somatics": 15,
                "willpower": 25,
            }
        }
    }
)


class FullNameAptitudeTests(SimpleTestCase):
    def test_full_name_keys_are_read_as_the_same_six_aptitudes(self):
        self.assertEqual(
            stats.aptitudes(FULL_NAMES),
            {"cog": 10, "int": 20, "ref": 30, "sav": 5, "som": 15, "wil": 25},
        )

    def test_checks_are_derived_from_full_name_keys(self):
        self.assertEqual(stats.aptitude_checks(FULL_NAMES)["ref"], 90)

    def test_a_full_name_sheet_still_offers_bases(self):
        labels = [option.label for option in stats.base_options(FULL_NAMES)]
        self.assertIn("COG check", labels)
