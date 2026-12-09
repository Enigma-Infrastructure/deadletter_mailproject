"""Seed initial Hex-Bingo categories and the tiered Eclipse Phase challenges.

Tiers are Green -> Orange -> Red -> White (EP Zone Stalkers sector surveillance); an item's
tier is also its REZ value (1..4, single digits). Keyed by slug, so a second run creates
nothing.

Two modes, because "idempotent" and "non-destructive" are not the same thing:

- **default** — ``update_or_create``: refreshes the fields the seed owns on existing rows. This
  is what you want while iterating on the catalogue, and it *will* overwrite a title or a tier
  that was edited in the admin.
- **``--create-only``** — fills gaps and touches nothing that already exists. Safe to run on
  every deploy, which is how a fresh server gets a catalogue without a routine deploy ever
  rewriting content someone edited.

Neither mode ever looks at a row whose slug is not in ``SEED_DATA``: challenges authored in the
app are never touched (`docs/mesh-app.md` D6).
"""
from django.core.management.base import BaseCommand

from spacemarches.models import HexCategory, HexChallengeItem


def _apply(model, key: dict, defaults: dict, create_only: bool):
    """Create the row, or update it in place -- unless `create_only`, which only fills gaps.

    One place decides what "seeding" means, so the two modes cannot drift apart. Returns
    ``(obj, created)``.
    """
    if create_only:
        # get_or_create with defaults creates a missing row and never touches an existing one.
        return model.objects.get_or_create(**key, defaults=defaults)
    return model.objects.update_or_create(**key, defaults=defaults)

# (difficulty/tier, slug, title, description). REZ is the tier.
SEED_DATA = [
    {
        "slug": "infosec-intrusion",
        "name": "Infosec & Mesh Intrusion",
        "icon": "◈",
        "color_hex": "#00E5FF",
        "description": "Subverting firewalls, spoofing mesh IDs, and surviving Black ICE.",
        "items": [
            (1, "mesh-handshake", "Spoof a Public Mesh ID", "Pass an Infosec or Interface check to mask your active panopticon signature."),
            (2, "subvert-ali", "Hijack a Local ALI", "Gain admin access over an automated habitat subsystem or drone."),
            (3, "counter-intrusion", "Trace & Counter-Hack an Intruder", "Defeat an active hostile hacker in opposed cyberwarfare."),
            (4, "black-ice-breach", "Survive Lethal Black ICE", "Breach a restricted hypercorp or Firewall black-vault without ego-death."),
        ],
    },
    {
        "slug": "ego-forks",
        "name": "Ego-Casting & Fork Dynamics",
        "icon": "⬡",
        "color_hex": "#B388FF",
        "description": "Resleeving under pressure, managing beta forks, and surviving continuity loss.",
        "items": [
            (1, "routine-egocast", "Clean Ego-Cast Transfer", "Transmit your ego across a planetary or orbital link without continuity drift."),
            (2, "combat-beta-fork", "Deploy a Tactical Beta Fork", "Spin up a short-term fork to run parallel tasks during an active scene."),
            (3, "emergency-resleeve", "Blind Emergency Resleeve", "Sleeve into an unfamiliar or suboptimal morph mid-crisis."),
            (4, "fork-divergence", "Reintegrate a Divergent Fork", "Merge back a fork carrying critical trauma or conflicting loyalties."),
        ],
    },
    {
        "slug": "gatecrashing",
        "name": "Gatecrashing & Exoplanet Ops",
        "icon": "✦",
        "color_hex": "#69F0AE",
        "description": "Traversing Pandora Gates, surviving alien biospheres, and recovering Factors/Iktomi tech.",
        "items": [
            (1, "gate-transit", "Survive a Pandora Gate Transit", "Complete a gate jump and pass initial xenobiological quarantine."),
            (2, "xeno-sample", "Catalog an Unclassified Xeno-Phenomenon", "Secure viable sensor or biological data from an exoplanet anomaly."),
            (3, "off-grid-survive", "48 Hours Without Mesh Relay", "Survive hostile alien conditions cut off from orbital support."),
            (4, "gate-lockout", "Escape a Collapsing Gate Window", "Extract your team before the Pandora Gate lock closes or goes hostile."),
        ],
    },
    {
        "slug": "firewall-ops",
        "name": "Firewall & Exsurgent Containment",
        "icon": "☢",
        "color_hex": "#FF5252",
        "description": "Containing existential threats, resisting Watts-MacLeod strain, and burning compromised assets.",
        "items": [
            (1, "dead-drop-verify", "Verify a Firewall Dead Drop", "Decrypt a coded router message without tripping hypercorp surveillance."),
            (2, "async-manifest", "Channel or Resist a Psi-Sleight", "Use an Async sleight under pressure or resist an external psi intrusion."),
            (3, "basilisk-scrub", "Purge a Basilisk / Memetic Vector", "Isolate and wipe an active memetic contagion before habitat spread."),
            (4, "scorched-earth", "Execute an Omega Containment Protocol", "Destroy an exsurgent artifact or compromised stack at personal cost."),
        ],
    },
]


class Command(BaseCommand):
    help = "Seed Hex-Bingo categories and the four tiered (Green/Orange/Red/White) challenge sets."

    def add_arguments(self, parser):
        parser.add_argument(
            "--create-only",
            action="store_true",
            dest="create_only",
            help=(
                "Only create rows that are missing; never modify a row that already exists. "
                "Safe to run on every deploy."
            ),
        )

    def handle(self, *args, **options):
        create_only = bool(options.get("create_only"))
        created_cats = 0
        created_items = 0
        kept_cats = 0
        kept_items = 0
        for idx, cat_data in enumerate(SEED_DATA):
            cat, c_created = _apply(
                HexCategory,
                {"slug": cat_data["slug"]},
                {
                    "name": cat_data["name"],
                    "icon": cat_data["icon"],
                    "color_hex": cat_data["color_hex"],
                    "description": cat_data["description"],
                    "sort_order": idx,
                },
                create_only,
            )
            if c_created:
                created_cats += 1
            else:
                kept_cats += 1

            prev_item = None
            for diff, slug, title, desc in cat_data["items"]:
                item, i_created = _apply(
                    HexChallengeItem,
                    {"slug": slug},
                    {
                        "category": cat,
                        "title": title,
                        "description_md": desc,
                        "difficulty": diff,
                        "rez_value": diff,  # REZ is one per tier
                        "prerequisite_item": prev_item,
                        "is_active": True,
                    },
                    create_only,
                )
                prev_item = item
                if i_created:
                    created_items += 1
                else:
                    kept_items += 1

        if create_only:
            message = (
                f"Hex-Bingo seed (create-only): {created_cats} categories created, "
                f"{created_items} items created; "
                f"{kept_cats} category/ies and {kept_items} item(s) already existed and were "
                f"left untouched."
            )
        else:
            message = (
                f"Hex-Bingo seed complete: {created_cats} categories created, "
                f"{created_items} items created ({kept_cats + kept_items} existing row(s) refreshed)."
            )
        self.stdout.write(self.style.SUCCESS(message))
