"""Seed the premade Eclipse Phase characters from the committed fixture.

The fixture (``spacemarches/fixtures/ep2e_premade_characters.json``) holds the sixteen
premade characters from the Foundry ``premade-characters`` pack, converted once into our
point-buy document shape: structure from the actor, items and their costs from the printed
PDFs, identity resolved against our own table.  It was converted by a script that is not in
the tree, on purpose -- what ships is the data and the method is in ``docs/mesh-app.md``
(section 89).

This command is the *only* way the sixteen come into being, and it is a seed: running it on
a database that already holds them changes nothing and says so.  ``--create-only`` is the
additive form -- a character that is absent is created, one that exists is never touched --
so it can run in a routine deploy.  Without it, a character that exists is rewritten with
the fixture's document, which is what "re-seed" means and what will overwrite a sheet
somebody has edited.

A seeded character is a normal character: it is owned, it has a hub, and its sheet holds
rows like any other.  The owner is the user who looks after the table it was handed out
from, so the characters appear on the GM / Admin Roster (site-wide for staff and
storytellers) and not on the roster of the players who are handed one.
"""

from __future__ import annotations

import json
from pathlib import Path

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from spacemarches.models import GeneratedCharacter
from spacemarches.services.character_sync_service import save_generated_character
from spacemarches.services.sheet_embed_service import (
    record_sheet_revision,
    stored_document,
)
from spacemarches.services.sheet_entry_service import live_document_of, store_document

FIXTURE_RELATIVE = "fixtures/ep2e_premade_characters.json"

#: The identity a seeded character carries, so a re-run finds it rather than making another.
EXTERNAL_ID_PREFIX = "premade:"


class Command(BaseCommand):
    help = "Seed the premade Eclipse Phase characters from the committed fixture (idempotent)."

    def add_arguments(self, parser):
        parser.add_argument(
            "--fixture",
            type=str,
            default=None,
            help=f"Override the fixture path (default: spacemarches/{FIXTURE_RELATIVE}).",
        )
        parser.add_argument(
            "--owner",
            type=str,
            default="",
            help=(
                "Username the characters are owned by (default: the first superuser, "
                "else the first staff user, else the first storyteller)."
            ),
        )
        parser.add_argument(
            "--key",
            type=str,
            default="",
            help="Seed one character by its fixture key (default: all of them).",
        )
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Report what would be created/updated without writing to the database.",
        )
        parser.add_argument(
            "--create-only",
            action="store_true",
            dest="create_only",
            help=(
                "Only create characters that are missing; never modify one that already "
                "exists. Safe to run on every deploy."
            ),
        )

    # -- the owner ---------------------------------------------------------------------

    def _resolve_owner(self, username: str):
        """The user the characters belong to, and how that user was chosen.

        The order is the order of what can look after a table of premade characters: a
        superuser, then a staff user, then a storyteller -- the last because the roster
        that shows site-wide records is the one staff and storytellers can see.  The choice
        is reported, because "whose characters are these" is a fact the operator should
        see rather than infer.
        """
        User = get_user_model()
        if username:
            owner = User.objects.filter(username=username).first()
            if owner is None:
                raise CommandError(f"No such user: {username}")
            return owner, "named"
        for field, how in (("is_superuser", "superuser"), ("is_staff", "staff")):
            owner = User.objects.filter(**{field: True}).order_by("pk").first()
            if owner is not None:
                return owner, how
        owner = User.objects.filter(is_st=True).order_by("pk").first()
        if owner is not None:
            return owner, "storyteller"
        raise CommandError(
            "No owner for the premade characters: pass --owner <username>, or give the "
            "database a superuser, a staff user or a storyteller."
        )

    # -- the run ------------------------------------------------------------------------

    def handle(self, *args, **options):
        fixture = Path(settings.BASE_DIR) / "spacemarches" / (options["fixture"] or FIXTURE_RELATIVE)
        if not fixture.is_file():
            raise CommandError(f"Fixture not found: {fixture}")
        with open(fixture, encoding="utf-8") as fp:
            data = json.load(fp)

        characters = data.get("characters") or []
        wanted = (options.get("key") or "").strip().lower()
        if wanted:
            characters = [c for c in characters if str(c.get("key", "")).lower() == wanted]
            if not characters:
                raise CommandError(f"No premade character with the key {wanted!r}.")

        dry = bool(options["dry_run"])
        create_only = bool(options.get("create_only"))
        owner = None
        if not dry:
            owner, how = self._resolve_owner((options.get("owner") or "").strip())
            if options.get("verbosity"):
                self.stdout.write(f"owner: {owner.username} (chosen as {how})")

        created = updated = kept = 0
        notes: list[str] = []
        for entry in characters:
            key = str(entry.get("key") or "").strip()
            name = str(entry.get("name") or "").strip()
            document = entry.get("document") or {}
            if not key or not name or not document:
                continue
            external_id = f"{EXTERNAL_ID_PREFIX}{key}"
            existing = GeneratedCharacter.objects.filter(external_id=external_id).first()
            if existing is not None and create_only:
                kept += 1
                continue
            if dry:
                if existing is None:
                    created += 1
                    self.stdout.write(f"would create {name} ({key})")
                else:
                    updated += 1
                    self.stdout.write(f"would rewrite {name} ({key})")
                continue
            with transaction.atomic():
                character, was_created = self._write(
                    owner=owner,
                    existing=existing,
                    external_id=external_id,
                    name=name,
                    document=document,
                )
            if was_created:
                created += 1
            else:
                updated += 1
            if options.get("verbosity"):
                self.stdout.write(
                    f"{'created' if was_created else 'rewrote'} {name} ({key}) "
                    f"as {character.character_name!r}"
                )

        if options.get("verbosity"):
            summary = (
                f"premade characters: {created} created, {updated} rewritten, "
                f"{kept} already present and left untouched"
            )
            self.stdout.write(self.style.SUCCESS(summary))
        for note in notes:
            self.stderr.write(note)

    def _write(self, *, owner, existing, external_id, name, document):
        """Write one character and its sheet, through the paths the player path uses.

        The character comes first (so it has a hub to own its sheet), then the sheet's rows
        are stored, then the state is recorded as a revision -- the same three steps the
        embedded builder's save takes, so a seeded character is not a different kind of
        character from a made one.
        """
        before = live_document_of(existing) if existing is not None else {}
        if existing is None:
            character, _created = save_generated_character(
                owner,
                external_id=external_id,
                character_name=name,
                raw_data=document,
                store_document=False,
            )
        else:
            # The character's own owner writes it: a re-seed must not move a character to
            # another user's roster, and the write path looks the character up by owner.
            holder = existing.user or owner
            character, _created = save_generated_character(
                holder,
                external_id=external_id,
                character_name=name,
                raw_data=document,
                character_pk=existing.pk,
                store_document=False,
            )
        stored = stored_document(character, document)
        store_document(character, stored)
        record_sheet_revision(character, before, stored, actor=owner)
        return character, existing is None
