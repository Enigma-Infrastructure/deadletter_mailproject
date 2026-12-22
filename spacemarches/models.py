from django.conf import settings
from django.db import models
from django.utils.text import slugify


class AgentSaveSlot(models.Model):
    """Persists client-side mesh-net localStorage / engine state per user slot."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="spacemarches_save_slots",
    )
    slot_name = models.CharField(max_length=64, default="auto")
    raw_state = models.JSONField(default=dict, blank=True)
    clearance_summary = models.JSONField(default=dict, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = (("user", "slot_name"),)
        ordering = ["-updated_at"]

    def __str__(self) -> str:
        return f"{self.user} [{self.slot_name}]"


class GeneratedCharacter(models.Model):
    """Persists an Eclipse Phase 2E Point-Buy v2 (or future Life-Path) character sheet and optional Dossier link."""

    SOURCE_POINT_BUY_V2 = "point_buy_v2"
    SOURCE_LIFE_PATH = "life_path"
    SOURCE_SYSTEM_CHOICES = [
        (SOURCE_POINT_BUY_V2, "Point-Buy (v2)"),
        (SOURCE_LIFE_PATH, "Life-Path"),
    ]
    STATUS_DRAFT = "draft"
    STATUS_COMPLETED = "completed"
    STATUS_CHOICES = [
        (STATUS_DRAFT, "Draft"),
        (STATUS_COMPLETED, "Completed"),
    ]
    PROTECTION_NONE = "none"
    PROTECTION_SECRET = "secret"
    PROTECTION_ST_ONLY = "st_only"
    PROTECTION_CHOICES = [
        (PROTECTION_NONE, "None"),
        (PROTECTION_SECRET, "Secret"),
        (PROTECTION_ST_ONLY, "ST-Only"),
    ]

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="generated_characters",
    )
    discord_owner_id = models.CharField(
        max_length=64,
        blank=True,
        db_index=True,
        help_text="Discord user that authored this sheet (unclaimed until linked on the web).",
    )
    dossier = models.ForeignKey(
        "CharacterDossier",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="generated_characters",
    )
    external_id = models.CharField(max_length=64, blank=True, db_index=True)
    character_name = models.CharField(max_length=160)
    source_system = models.CharField(
        max_length=32,
        choices=SOURCE_SYSTEM_CHOICES,
        default=SOURCE_POINT_BUY_V2,
    )
    raw_data = models.JSONField(default=dict, blank=True)
    summary = models.JSONField(default=dict, blank=True)
    status = models.CharField(
        max_length=16,
        choices=STATUS_CHOICES,
        default=STATUS_DRAFT,
        help_text="Draft until the sheet is Finalized; completion is a soft, reviewable state.",
    )
    completed_at = models.DateTimeField(null=True, blank=True)
    notes = models.TextField(
        blank=True,
        default="",
        help_text="Free-form notes and imported/saved history/events for the sheet (markdown).",
    )
    public_view = models.BooleanField(
        default=False,
        help_text="Allow the completed sheet to be publicly Reviewed (with protected sections locked).",
    )
    protection = models.CharField(
        max_length=16,
        choices=PROTECTION_CHOICES,
        default=PROTECTION_NONE,
    )
    secret_puzzle_prompt = models.TextField(
        blank=True,
        help_text="Secret lock: the puzzle/prompt shown to viewers.",
    )
    secret_answer_hash = models.CharField(
        max_length=256, blank=True,
        help_text="Secret lock: hashed answer. Never exposed to clients.",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["user", "external_id"],
                condition=models.Q(external_id__gt=""),
                name="spacemarches_uniq_user_genchar_ext_id",
            ),
        ]

    @property
    def is_claimed(self) -> bool:
        return self.user_id is not None

    @property
    def owner_display(self) -> str:
        if self.user_id is not None:
            return str(self.user)
        if self.discord_owner_id:
            return f"Unclaimed (Discord:{self.discord_owner_id})"
        return "Unclaimed"

    def __str__(self) -> str:
        return f"{self.character_name} ({self.owner_display})"


class NarrativeCondition(models.Model):
    """One named state a character can be in, as data rather than as an enum.

    The durable conditions are the coarse ones a campaign actually carries between
    sessions -- unscathed, hobbled, captured, dead -- and a sheet holds exactly one of
    them at a time. The fine-grained state of a fight (a wound track, what is in a hand,
    what time it is) belongs to the scenario where it happened, and only what outlives
    the scenario reaches the sheet.

    The situational ones are the states of being *in* something -- a chase, a fight, a
    planning session -- and they are deliberately not acceptable on a sheet: they exist
    inside a scenario and end with it. Keeping them in the same table makes that rule
    legible (`scope`) rather than a comment somewhere.

    Wording lives here and is resolved at read time, so re-titling a condition re-titles
    every sheet that carries it; a sheet stores the slug. Mechanical notes are text: this
    is a record, not a rules engine, and nothing here is enforced.
    """

    SCOPE_DURABLE = "durable"
    SCOPE_SITUATIONAL = "situational"
    SCOPE_CHOICES = [
        (SCOPE_DURABLE, "Durable (carried between sessions)"),
        (SCOPE_SITUATIONAL, "Situational (ends with the scenario)"),
    ]

    slug = models.SlugField(max_length=64, unique=True)
    name = models.CharField(max_length=120)
    description = models.TextField(blank=True, help_text="What this state means in play.")
    mechanical_note = models.CharField(
        max_length=200,
        blank=True,
        help_text="Text only, never enforced: what the state does mechanically.",
    )
    scope = models.CharField(
        max_length=16,
        choices=SCOPE_CHOICES,
        default=SCOPE_DURABLE,
        db_index=True,
    )
    severity = models.PositiveSmallIntegerField(
        default=0,
        help_text="Higher is worse. Orders conditions, and decides which one a scenario"
        " collapse lands on when a character ends up in several.",
    )
    is_terminal = models.BooleanField(
        default=False,
        help_text="The character is out of play in this state (dead, written off).",
    )
    is_active = models.BooleanField(default=True)
    order = models.IntegerField(default=0)

    class Meta:
        ordering = ["scope", "order", "severity", "slug"]

    def __str__(self) -> str:
        return f"{self.name} ({self.scope})"


class SheetRevision(models.Model):
    """One accepted save, kept as a state a timeline can point at.

    The character record itself is overwritten in place -- it is the sheet as it now
    stands -- so this is where the states it passed through live. A revision is a
    *state*, not a judgement about one: what a save meant (sleeved into a new morph, a
    wound that healed, a mind-wipe) belongs to the anchors, which are their own rows.

    Storing the document whole, as it stood after the save, is the point: a state has
    to be readable on its own terms years later, and ``changes`` records what that save
    did to reach it, so the state before it is recoverable from the diff.
    """

    character = models.ForeignKey(
        GeneratedCharacter,
        on_delete=models.CASCADE,
        related_name="sheet_revisions",
    )
    revision = models.PositiveIntegerField(
        help_text="Matches the revision marker stored inside the document.",
    )
    from_revision = models.PositiveIntegerField(
        null=True,
        blank=True,
        help_text=(
            "The revision this state was continued from, when it was (D74 slice 2b). Null is not a "
            'fork: zero is already taken by the marker\'s "before the first write".'
        ),
    )
    document = models.JSONField(
        default=dict,
        help_text="The whole sheet as it stood after this save.",
    )
    changes = models.JSONField(
        default=list,
        blank=True,
        help_text="What this save changed, as JSON paths with both sides of each change.",
    )
    saved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="sheet_revisions",
    )
    # When the row was written (wall clock, for audit). The in-fiction dates a
    # character carries are authored, not stamped here.
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["character", "-revision"]
        constraints = [
            models.UniqueConstraint(
                fields=["character", "revision"],
                name="spacemarches_uniq_sheet_revision",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.character_id} r{self.revision}"


class SheetEntry(models.Model):
    """One line on a character's sheet: a design it names, or something it carries itself.

    D72 puts the authority for a sheet on Django rather than on MeshNet's document, which makes a
    sheet rows. A row either **references** a design in the compendium (``entry``) or **carries**
    its own content (``payload``). The reference is the point: a row that holds a name instead of a
    link keeps a stale name the day the design is renamed.

    The rows hang off `Sheet` rather than off the dossier or the character, so that neither anchor
    has to be settled twice. `Sheet` itself belongs to the **dossier** -- the tracked entity, which
    is where the timeline, the anchors and the throughlines already land (BD1,
    `spacemarches-dossier-bucket-spec.md` section 7) -- and it names the character wearing it when
    it is a character's (`Sheet.character`), because not every sheet is one: a location's has no
    actor. `GeneratedCharacter.raw_data` is still the document these rows replace, and
    `SheetRevision` still versions it, which is why the character is named here even though the
    dossier owns the sheet.

    ``reference`` is the identity as the source document stated it, and it is kept even when
    nothing resolves it. An unmatched reference has to stay *reportable* -- the sheet says it
    cannot name a line rather than quietly losing it (``docs/play-layer.md`` Q9, and Q19 for where
    a design's name may come from at all). ``entry`` is the resolved convenience and is
    ``SET_NULL``: deleting a compendium row leaves the reference behind to be reported, rather than
    cascading a player's sheet or refusing the delete.

    ``kind`` is the **sheet's own line vocabulary** -- which part of a sheet the row is drawn in --
    and is not the document's design-type vocabulary (``activeSkill``, ``knowSkill``, ``morph``,
    ...). A keyed design keeps its document type because its ``reference`` uid carries it.

    ``provenance`` is where the line sat in the document it was converted from: which half, and the
    collection key when the collection was keyed. That is metadata about the row's origin rather
    than part of what the row is, and it exists so the export direction can put a line back where it
    was -- MeshNet has to stay able to read what we hand back (the D71 rule).

    ``source`` is which of the four population methods put the line here (D72 Q1). It is per row
    rather than per sheet because a hand-edited sheet holds lines from more than one of them.
    ``GeneratedCharacter.source_system`` names the same idea with document-era values
    (``point_buy_v2``, ``life_path``) and two of the four; unifying the two vocabularies is a later
    slice, deliberately not this one.
    """

    KIND_APTITUDE = "aptitude"
    KIND_SKILL = "skill"
    KIND_MORPH = "morph"
    KIND_TRAIT = "trait"
    KIND_SLEIGHT = "sleight"
    KIND_GEAR = "gear"
    KIND_LANGUAGE = "language"
    KIND_MOTIVATION = "motivation"
    KIND_REP = "rep"
    KIND_SKILL_PACK = "skill_pack"
    # D100: the async box. A sub-strain is one design in `pointBuy.substrains` -- the same keyed shape a
    # sleight or a morph has, and the box the documents already carry (18 of the 22 sheets on this box).
    KIND_SUBSTRAIN = "substrain"
    KIND_CHOICES = [
        (KIND_APTITUDE, "Aptitude"),
        (KIND_SKILL, "Skill"),
        (KIND_MORPH, "Morph"),
        (KIND_TRAIT, "Trait"),
        (KIND_SLEIGHT, "Sleight"),
        (KIND_GEAR, "Gear"),
        (KIND_LANGUAGE, "Language"),
        (KIND_MOTIVATION, "Motivation"),
        (KIND_REP, "Reputation"),
        (KIND_SKILL_PACK, "Skill pack"),
        (KIND_SUBSTRAIN, "Sub-strain"),
    ]

    SOURCE_LIFEPATH = "lifepath"
    SOURCE_POINTBUY = "pointbuy"
    SOURCE_IMPORT = "import"
    SOURCE_HAND_SUBMITTED = "hand_submitted"
    SOURCE_CHOICES = [
        (SOURCE_LIFEPATH, "Life Path"),
        (SOURCE_POINTBUY, "Point Buy"),
        (SOURCE_IMPORT, "Imported"),
        (SOURCE_HAND_SUBMITTED, "Hand submitted"),
    ]

    sheet = models.ForeignKey(
        "Sheet",
        on_delete=models.CASCADE,
        related_name="entries",
    )
    kind = models.CharField(max_length=32, choices=KIND_CHOICES)
    entry = models.ForeignKey(
        "Ep2Entry",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="sheet_entries",
        help_text="The compendium design this line names, when one resolves it.",
    )
    reference = models.CharField(
        max_length=200,
        blank=True,
        default="",
        help_text="The identity as the source document stated it, resolvable or not.",
    )
    payload = models.JSONField(
        default=dict,
        blank=True,
        help_text="What this line carries itself, rather than borrowing from the compendium.",
    )
    points = models.IntegerField(
        null=True,
        blank=True,
        help_text="The one number a sheet line shows, where it has one.",
    )
    source = models.CharField(max_length=32, choices=SOURCE_CHOICES)
    provenance = models.JSONField(
        default=dict,
        blank=True,
        help_text="Which half of the source document the line came from, and its collection key.",
    )
    entry_version = models.PositiveIntegerField(
        default=0,
        help_text=(
            "Which version of the referenced entry this line's own copy came from (0 = no copy). "
            "A line that names a design keeps the name it was added with, so an erratum reaches "
            "new lines and leaves old sheets showing what they said."
        ),
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        # Insertion order is document order: the renderer keeps a readout list in the order the
        # document held it, so rows have to come back out the way they went in.
        ordering = ["id"]
        indexes = [
            models.Index(fields=["sheet", "kind"], name="sm_sheet_entry_s_kind_idx"),
        ]

    def __str__(self) -> str:
        return f"{self.kind} on sheet {self.sheet_id}: {self.reference or self.payload}"


class Sheet(models.Model):
    """One tracked entity's sheet as a record: its lines as rows, and what a row cannot carry.

    D72 makes Django the authority for a sheet, and the lines live in `SheetEntry`. This is the
    record they hang off, and it holds the three things a row has no place for:

    - ``remainder``, the parts of the source document that are not lines: ``packs``, ``type``, and
      the ``lifePath`` audit trail a character was built from. It is kept rather than modelled so
      that a document read into rows and written back out is *exactly* what it was, which is what
      keeps MeshNet able to read what we hand it (the round-trip pin in `test_sheet_entries`).
      Modelling it is a later slice; until then nothing may delete `GeneratedCharacter.raw_data`.
    - ``source``, which of the four population methods produced the sheet (D72 Q1). Rows carry their
      own as well, because a hand-edited sheet holds lines from more than one of them.
    - ``revision``, the marker the document carried. `sheet-lifecycle-model.md` requires it to be
      stored rather than inferred: the timeline, the forks and the throughline are graphs built from
      markers, not from timestamps.

    The sheet belongs to the **dossier** (BD1: a dossier is the tracked entity and a character is
    one kind of it), so a dossier of any kind can have one and a dossier may have several -- one per
    actor, which is the snapshot model `sheet-lifecycle-model.md` records in the user's own words:
    *"each sheet is an 'actor' of the larger bucket"*. `character` names that actor when there is
    one, and stays null for a sheet that has none (a location's, a polity's). Deleting the dossier
    takes its sheets and their lines; deleting a character leaves the dossier's sheet standing,
    unnamed. `SheetRevision` keeps the *states* one sheet passed through; this is the state it is in
    now.
    """

    dossier = models.ForeignKey(
        "CharacterDossier",
        on_delete=models.CASCADE,
        related_name="sheets",
        help_text="The tracked entity this sheet belongs to (BD1). One dossier may have several.",
    )
    character = models.OneToOneField(
        "GeneratedCharacter",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="sheet",
        help_text="The character wearing this sheet, when it is a character's. A location has none.",
    )
    remainder = models.JSONField(
        default=dict,
        blank=True,
        help_text="The source document's parts that are not lines, kept so a round trip is exact.",
    )
    source = models.CharField(
        max_length=32,
        choices=SheetEntry.SOURCE_CHOICES,
        help_text="Which method produced the sheet. The same four the rows use.",
    )
    revision = models.PositiveIntegerField(
        default=0,
        help_text="The revision marker the document carried, stored rather than inferred.",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["dossier_id", "id"]

    def __str__(self) -> str:
        actor = f"character {self.character_id}" if self.character_id else "no actor"
        return f"sheet of dossier {self.dossier_id}, {actor} (r{self.revision})"


class OperationSession(models.Model):
    """Server-authoritative multiplayer TRPG campaign session."""

    story_slug = models.SlugField(max_length=120)
    title = models.CharField(max_length=200, blank=True)
    game_master = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="spacemarches_gm_sessions",
    )
    invite_code = models.CharField(max_length=32, unique=True)
    party_state = models.JSONField(default=dict, blank=True)
    is_public_declassified = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return self.title or f"{self.story_slug} ({self.invite_code})"


class FieldAgent(models.Model):
    """Links an authenticated player to an OperationSession campaign."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="spacemarches_field_agents",
    )
    campaign = models.ForeignKey(
        OperationSession,
        on_delete=models.CASCADE,
        related_name="field_agents",
    )
    callsign = models.CharField(max_length=80)
    clearance_level = models.CharField(max_length=40, default="LEVEL-1")
    sheet_data = models.JSONField(default=dict, blank=True)
    joined_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = (("user", "campaign"),)
        ordering = ["callsign"]

    def __str__(self) -> str:
        return f"{self.callsign} ({self.user})"


class ArchiveEntry(models.Model):
    """Public or classified containment/lore archive entry."""

    slug = models.SlugField(max_length=140, unique=True)
    title = models.CharField(max_length=255)
    classification_level = models.CharField(max_length=64, default="DECLASSIFIED")
    body = models.TextField()
    is_public = models.BooleanField(default=False)
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="spacemarches_archives",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name_plural = "Archive entries"

    def save(self, *args, **kwargs):
        if not self.slug and self.title:
            self.slug = slugify(self.title)[:140]
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        return f"[{self.classification_level}] {self.title}"


class ForumThread(models.Model):
    """Discussion thread optionally linked to a declassified archive entry."""

    title = models.CharField(max_length=255)
    slug = models.SlugField(max_length=160, unique=True)
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="spacemarches_forum_threads",
    )
    related_archive = models.ForeignKey(
        ArchiveEntry,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="forum_threads",
    )
    is_public = models.BooleanField(default=True)
    body = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def save(self, *args, **kwargs):
        if not self.slug and self.title:
            base = slugify(self.title)[:140] or "thread"
            candidate = base
            counter = 1
            while ForumThread.objects.filter(slug=candidate).exclude(pk=self.pk).exists():
                counter += 1
                candidate = f"{base[:140]}-{counter}"
            self.slug = candidate
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        return self.title


class ForumPost(models.Model):
    """Reply inside a ForumThread."""

    thread = models.ForeignKey(
        ForumThread,
        on_delete=models.CASCADE,
        related_name="posts",
    )
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="spacemarches_forum_posts",
    )
    is_public = models.BooleanField(default=True)
    body = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]

    def __str__(self) -> str:
        return f"Reply on {self.thread} by {self.author or 'Unknown'}"


class DiscordLink(models.Model):
    """Maps a website user account to their Discord user ID via one-time link code."""

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="discord_link",
    )
    discord_user_id = models.CharField(max_length=64, unique=True, null=True, blank=True)
    link_code = models.CharField(max_length=32, unique=True, null=True, blank=True)
    active_dossier = models.ForeignKey(
        "CharacterDossier",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="active_discord_links",
    )
    linked_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def save(self, *args, **kwargs):
        if self.discord_user_id == "":
            self.discord_user_id = None
        if self.link_code == "":
            self.link_code = None
        super().save(*args, **kwargs)

    @property
    def active_or_latest_status(self) -> str:
        return self.discord_user_id or f"pending:{self.link_code}"

    def __str__(self) -> str:
        return f"{self.user} ({self.active_or_latest_status})"


class CharacterDossier(models.Model):
    """Narrativized Eclipse Phase / Spacemarches character questionnaire dossier."""

    VOICE_FIRST_PERSON = "FIRST_PERSON"
    VOICE_OMNISCIENT = "OMNISCIENT"
    NARRATIVE_VOICE_CHOICES = [
        (VOICE_FIRST_PERSON, "First-person agent log"),
        (VOICE_OMNISCIENT, "Omniscient institutional dossier"),
    ]

    # A dossier is the tracked entity, and a character is one kind of it (D81).
    # Locations, threats and NPCs are records too; the storyteller door makes those.
    RECORD_CHARACTER = "character"
    RECORD_LOCATION = "location"
    RECORD_THREAT = "threat"
    RECORD_KIND_CHOICES = [
        (RECORD_CHARACTER, "Character"),
        (RECORD_LOCATION, "Location"),
        (RECORD_THREAT, "Threat"),
    ]

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="character_dossiers",
    )
    discord_owner_id = models.CharField(max_length=64, blank=True, db_index=True)
    invited_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="invited_character_dossiers",
    )
    character_name = models.CharField(max_length=160)
    # Globally unique, not unique per user: the page resolves by slug alone
    # (`_get_accessible_dossier`, `dossier_review`), so a per-user constraint let another
    # dossier shadow a public address. Fixed 2026-12-14 (section 7.3 of the bucket spec).
    slug = models.SlugField(max_length=160, unique=True)
    narrative_voice = models.CharField(
        max_length=20,
        choices=NARRATIVE_VOICE_CHOICES,
        default=VOICE_FIRST_PERSON,
    )
    record_kind = models.CharField(
        max_length=16,
        choices=RECORD_KIND_CHOICES,
        default=RECORD_CHARACTER,
        help_text="What the record is: a character, a location, or a threat.",
    )
    responses = models.JSONField(default=dict, blank=True)
    show_sensitive_appendix = models.BooleanField(default=False)
    private_keys = models.JSONField(default=list, blank=True)
    protection = models.CharField(
        max_length=16,
        choices=GeneratedCharacter.PROTECTION_CHOICES,
        default=GeneratedCharacter.PROTECTION_NONE,
        help_text="Whole-section protection: none / secret / ST-only.",
    )
    secret_puzzle_prompt = models.TextField(
        blank=True,
        help_text="Secret lock: the puzzle/prompt shown to viewers.",
    )
    secret_answer_hash = models.CharField(
        max_length=256, blank=True,
        help_text="Secret lock: hashed answer. Never exposed to clients.",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        # No unique_together: `slug` is unique on its own, which is what the URL route
        # means. Two dossiers could otherwise share a public address.
        ordering = ["-updated_at"]

    @property
    def is_claimed(self) -> bool:
        return self.user_id is not None

    @property
    def owner_display(self) -> str:
        if self.user_id is not None:
            return str(self.user)
        if self.discord_owner_id:
            return f"Unclaimed (Discord:{self.discord_owner_id})"
        return "Unclaimed"

    @property
    def carries_voice(self) -> bool:
        """Whether this record carries a voice at all.

        D89, from Ari on 2026-12-16: the voice is "a thing from the original census document
        (representing how people talk about their character when answering questions). It's
        purely a log-detail." So it belongs to the log -- the questionnaire answers about a
        character -- and a record with no character behind it has no log to carry one: a
        location, a threat, or an intake recruit that has not been onboarded yet. The value stays
        on the row, because the column is not the question; this is what says whether the voice
        is worth showing, or is only a default nobody chose.
        """
        return self.generated_characters.exists()

    def save(self, *args, **kwargs):
        if not self.slug and self.character_name:
            base = slugify(self.character_name)[:140] or "character"
            candidate = base
            counter = 1
            # Global, matching the constraint and the route: a slug is an address anyone can
            # type, so a different dossier under a different owner may not reuse it.
            qs = CharacterDossier.objects.all()
            while qs.filter(slug=candidate).exclude(pk=self.pk).exists():
                counter += 1
                candidate = f"{base[:140]}-{counter}"
            self.slug = candidate
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        return f"{self.character_name} ({self.owner_display})"


class EclipsePhaseCensus(models.Model):
    """Guided Eclipse Phase setting walkthrough & character census (ShadowDragon8685 / GearheadLydia)."""

    PROTECTION_TARGET_KIND = "census"

    VOICE_FIRST_PERSON = "FIRST_PERSON"
    VOICE_OMNISCIENT = "OMNISCIENT"
    NARRATIVE_VOICE_CHOICES = [
        (VOICE_FIRST_PERSON, "First-person (as character)"),
        (VOICE_OMNISCIENT, "Omniscient narrative"),
    ]

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="eclipse_phase_censuses",
        help_text="Null for unclaimed censuses created by anonymous visitors (bound to the browser session).",
    )
    dossier = models.ForeignKey(
        "CharacterDossier",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="censuses",
    )
    character = models.ForeignKey(
        "GeneratedCharacter",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="censuses",
    )
    character_name = models.CharField(max_length=160)
    slug = models.SlugField(max_length=160)
    narrative_voice = models.CharField(
        max_length=20,
        choices=NARRATIVE_VOICE_CHOICES,
        default=VOICE_FIRST_PERSON,
    )
    responses = models.JSONField(default=dict, blank=True)
    show_sexuality_sections = models.BooleanField(
        default=True,
        help_text="Include optional sexuality and sexual-experience sections (13c, 13e).",
    )
    show_sensitive_appendix = models.BooleanField(
        default=False,
        help_text="Opt in to the Moved Questions appendix (13d1-13d6).",
    )
    public_view = models.BooleanField(
        default=False,
        help_text="Allow this Census to be publicly reviewed (respecting protection locks).",
    )
    protection = models.CharField(
        max_length=16,
        choices=GeneratedCharacter.PROTECTION_CHOICES,
        default=GeneratedCharacter.PROTECTION_NONE,
        help_text="Whole-section protection: none / secret / ST-only.",
    )
    secret_puzzle_prompt = models.TextField(
        blank=True,
        help_text="Secret lock: the puzzle/prompt shown to viewers.",
    )
    secret_answer_hash = models.CharField(
        max_length=256,
        blank=True,
        help_text="Secret lock: hashed answer. Never exposed to clients.",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = (("user", "slug"),)
        ordering = ["-updated_at"]

    def save(self, *args, **kwargs):
        if not self.slug and self.character_name:
            base = slugify(self.character_name)[:140] or "census"
            candidate = base
            counter = 1
            qs = EclipsePhaseCensus.objects.filter(user=self.user)
            while qs.filter(slug=candidate).exclude(pk=self.pk).exists():
                counter += 1
                candidate = f"{base[:140]}-{counter}"
            self.slug = candidate
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        return f"{self.character_name} Census ({self.user})"


class CensusWalk(models.Model):
    """Where a guided Census walk is: the position a reader comes back to.

    The Census already holds *what* was answered (``responses``) and *who was speaking*
    (``narrative_voice``). What it never held was **where the walk is**: the position lived in a
    URL, so a walk could not be resumed, counted, or read back as something that happened. This
    row is that cursor, advanced by the answer path and by nothing else.

    Not a ``Situation`` (decision N11a): a Census is a questionnaire about a character, not a
    scene at a table. It has no cast, no rolls and no wrap -- and if one of those is wanted, the
    Census is what a situation *reads*, not what it is.
    """

    STATUS_ACTIVE = "active"
    STATUS_COMPLETED = "completed"
    STATUS_CHOICES = [
        (STATUS_ACTIVE, "Active"),
        (STATUS_COMPLETED, "Completed"),
    ]

    census = models.ForeignKey(
        EclipsePhaseCensus,
        on_delete=models.CASCADE,
        related_name="walks",
    )
    controller = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="census_walks",
        help_text=(
            "Who is driving: the owner, or a narrator answering on the character's behalf. "
            "Null for an anonymous walk, which the constraint below cannot deduplicate."
        ),
    )
    chapter_id = models.CharField(max_length=32, blank=True)
    question_id = models.CharField(max_length=32, blank=True)
    tick = models.PositiveIntegerField(
        default=0,
        help_text="Answers taken on this walk: the walk's own clock, never the table's timestamp.",
    )
    status = models.CharField(max_length=16, choices=STATUS_CHOICES, default=STATUS_ACTIVE)
    anchored_chapters = models.JSONField(
        default=list,
        blank=True,
        help_text="Chapter ids this walk has already left a rail line for: one chapter, one line.",
    )
    started_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-updated_at"]
        constraints = [
            # One active walk per controller. An anonymous controller (NULL) is not
            # deduplicated, because both SQLite and MySQL treat NULLs as distinct -- stated in
            # the field's help text rather than pretended away.
            models.UniqueConstraint(
                fields=["census", "controller"],
                condition=models.Q(status="active"),
                name="spacemarches_one_active_census_walk",
            ),
        ]

    def __str__(self) -> str:
        where = self.question_id or "done"
        return f"{self.census.character_name} walk at {where} (tick {self.tick})"


class CensusAnswerState(models.Model):
    """One accepted answer, kept as a state -- the sheet's rule, applied to a questionnaire.

    ``save_census_answer`` rewrote ``responses[qid]`` in place, so a walk had a present and no
    past: the first thing a reader asks of a questionnaire ("what did we say before?") had no
    answer. ``revision`` is monotone per census and is **derived under the census row's lock**,
    so two callers cannot both write the same number.

    An empty ``answer`` is a *clear*, and a clear is a state too: nothing is dropped, and a
    question that was answered and then emptied reads as exactly that.
    """

    census = models.ForeignKey(
        EclipsePhaseCensus,
        on_delete=models.CASCADE,
        related_name="answer_states",
    )
    question_id = models.CharField(max_length=32)
    revision = models.PositiveIntegerField(
        help_text="Monotone per census, derived under the census row's lock."
    )
    answer = models.TextField(blank=True)
    voice = models.CharField(max_length=20, blank=True)
    recorded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="census_answer_states",
    )
    recorded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["census", "revision"]
        constraints = [
            models.UniqueConstraint(
                fields=["census", "revision"],
                name="spacemarches_census_state_unique_revision",
            ),
        ]

    def __str__(self) -> str:
        return f"state {self.revision} of [{self.question_id}]"


class ProtectionAccessLog(models.Model):
    """Append-only log of ST-only / secret view access (an Eclipse Phase-themed security log).

    Entries are created when an ST-only protected section is viewed and when a secret
    section is unlocked. The content owner can review the log when they come back.
    """

    TARGET_CHARACTER = "character"
    TARGET_DOSSIER = "dossier"
    TARGET_CENSUS = "census"
    TARGET_DOSSIER_SECTION = "dossier_section"
    TARGET_SECRET_OVERLAY = "secret_overlay"
    TARGET_TIMELINE_EVENT = "timeline_event"
    TARGET_CHOICES = [
        (TARGET_CHARACTER, "Character Sheet"),
        (TARGET_DOSSIER, "Character Dossier"),
        (TARGET_CENSUS, "Eclipse Phase Census"),
        (TARGET_DOSSIER_SECTION, "Dossier Section"),
        (TARGET_SECRET_OVERLAY, "Secret Sub-Sheet Overlay"),
        (TARGET_TIMELINE_EVENT, "Timeline Event"),
    ]

    target_kind = models.CharField(max_length=16, choices=TARGET_CHOICES)
    target_pk = models.IntegerField()
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True, blank=True,
        on_delete=models.SET_NULL,
        related_name="protection_access_log_entries",
    )
    viewer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True, blank=True,
        on_delete=models.SET_NULL,
        related_name="protection_accesses_by_viewer",
    )
    protection_type = models.CharField(max_length=16)
    note = models.CharField(max_length=200, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"{self.get_target_kind_display()} #{self.target_pk} by {self.viewer} ({self.protection_type})"


class DiscordIntakeInvite(models.Model):
    """Authorizes an unlinked Discord user to create and edit character dossiers after ST/linked-user /intake."""

    discord_user_id = models.CharField(max_length=64, unique=True)
    invited_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="sent_discord_intake_invites",
    )
    active_dossier = models.ForeignKey(
        CharacterDossier,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="active_intake_invites",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at"]

    def __str__(self) -> str:
        inviter = str(self.invited_by) if self.invited_by_id else "Discord ST"
        return f"IntakeInvite(discord:{self.discord_user_id}, by={inviter})"


class DesignPack(models.Model):
    """Rulebook or custom content pack grouping Ep2Entry records for Compendium & MeshNet."""

    TIER_CRB = "crb"
    TIER_CRB_STORYTELLER = "crb_storyteller"
    TIER_COPT = "copt"
    TIER_MULT = "mult"
    TIER_FLEXBOT = "flexbot"
    TIER_SPACEMARCHES = "spacemarches"
    TIER_CUSTOM = "custom"
    TIER_CHOICES = [
        (TIER_CRB, "EP2e Core Rulebook"),
        (TIER_CRB_STORYTELLER, "EP2e CRB (Storyteller)"),
        (TIER_COPT, "EP2e Character Options"),
        (TIER_MULT, "EP2e Multiplicity and Synthesis"),
        (TIER_FLEXBOT, "EP2e Flexbot Confidential"),
        (TIER_SPACEMARCHES, "Spacemarches Official"),
        (TIER_CUSTOM, "Custom Pack"),
    ]

    slug = models.SlugField(max_length=64, unique=True)
    name = models.CharField(max_length=120)
    description = models.TextField(blank=True, default="")
    tier = models.CharField(max_length=24, choices=TIER_CHOICES, default=TIER_CUSTOM)
    is_storyteller_only = models.BooleanField(default=False)
    is_official = models.BooleanField(default=False)
    is_public = models.BooleanField(default=True)
    is_active = models.BooleanField(default=True)
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="design_packs",
    )
    source_url = models.URLField(blank=True, default="")
    metadata = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-is_official", "tier", "name"]

    def __str__(self) -> str:
        return f"{self.name} ({self.slug})"


class Ep2Entry(models.Model):
    """A seeded or custom Eclipse Phase 2e reference data entry (item, tech, morph, trait, …).

    Sourced from the Bubz43/ep2e Foundry packs (Eclipse Phase content, CC BY-NC-SA 4.0,
    Copyright Posthuman Studios LLC -- see ``spacemarches/fixtures/ATTRIBUTION.md``) or custom
    DesignPacks. One row per pack entry; the full pack ``system`` payload is preserved in the
    ``system`` JSONField so data is lossless even before dedicated typed fields exist.
    """

    CATEGORY_MORPH = "morph"
    CATEGORY_GEAR = "gear"
    CATEGORY_TRAIT = "trait"
    CATEGORY_SUBSTANCE = "substance"
    CATEGORY_SLEIGHT = "sleight"
    CATEGORY_CHARACTER = "character"
    CATEGORY_SPECIAL = "special"
    CATEGORY_MISC = "misc"
    CATEGORY_SKILL = "skill"
    CATEGORY_KNOW_SKILL = "know_skill"
    CATEGORY_EGO = "ego"
    CATEGORY_SKILL_PACK = "skill_pack"
    CATEGORY_REP = "rep"
    CATEGORY_MOVEMENT = "movement"
    CATEGORY_ENVIRONMENT = "environment"
    CATEGORY_MODIFIER = "modifier"
    CATEGORY_WEAPON_ACCESSORY = "weapon_accessory"
    CATEGORY_ABILITY = "ability"
    # The two the corpus's own words needed (D88). An aptitude template is a starting-aptitude
    # package (7 rows, EP2e pp. 45); a sub-strain is what an async's exsurgent strain grants
    # (6 rows, EP2e pp. 126-127). Both are core 2e content, and neither fits a category the model
    # had -- `special` was where the sub-strains sat, which is a bucket and not a kind.
    CATEGORY_APTITUDE_TEMPLATE = "aptitude_template"
    CATEGORY_EXOVIRUS_SUBSTRAIN = "exovirus_substrain"

    CATEGORY_CHOICES = [
        (CATEGORY_MORPH, "Morph"),
        (CATEGORY_GEAR, "Gear / Tech"),
        (CATEGORY_TRAIT, "Trait"),
        (CATEGORY_SUBSTANCE, "Substance"),
        (CATEGORY_SLEIGHT, "Sleight"),
        (CATEGORY_CHARACTER, "Character / Creature"),
        (CATEGORY_SPECIAL, "Special"),
        (CATEGORY_MISC, "Other"),
        (CATEGORY_SKILL, "Active Skill"),
        (CATEGORY_KNOW_SKILL, "Know Skill"),
        (CATEGORY_EGO, "Ego"),
        (CATEGORY_SKILL_PACK, "Skill Pack"),
        (CATEGORY_REP, "Rep"),
        (CATEGORY_MOVEMENT, "Movement"),
        (CATEGORY_ENVIRONMENT, "Environment"),
        (CATEGORY_MODIFIER, "Success-Test Modifier"),
        (CATEGORY_WEAPON_ACCESSORY, "Weapon Accessory"),
        (CATEGORY_ABILITY, "Ability"),
        (CATEGORY_APTITUDE_TEMPLATE, "Aptitude Template"),
        (CATEGORY_EXOVIRUS_SUBSTRAIN, "Sub-strain"),
    ]

    design_pack = models.ForeignKey(
        DesignPack,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="entries",
    )
    source = models.CharField(max_length=64, default="bubz-ep2e")
    pack = models.CharField(max_length=64)
    entry_id = models.CharField(max_length=64, unique=True)
    name = models.CharField(max_length=255)
    entry_type = models.CharField(max_length=64, blank=True, default="")
    # 32 rather than 16: `aptitude_template` (17) and `exovirus_substrain` (18) are longer than the
    # longest word the model carried (`weapon_accessory`, 16). Nothing stored changes -- the field is
    # SQLite TEXT either way -- but a choice that cannot be stored is not a choice (D88).
    category = models.CharField(max_length=32, choices=CATEGORY_CHOICES)
    description = models.TextField(blank=True, default="")
    reference = models.CharField(max_length=255, blank=True, default="")
    is_storyteller_only = models.BooleanField(default=False)
    is_custom = models.BooleanField(default=False)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="custom_ep2_entries",
    )
    system = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["category", "pack", "name"]
        indexes = [
            models.Index(fields=["category"]),
            models.Index(fields=["pack"]),
            models.Index(fields=["name"]),
            models.Index(fields=["is_storyteller_only"], name="sm_ep2_st_idx"),
            models.Index(fields=["is_custom"], name="sm_ep2_custom_idx"),
        ]

    def __str__(self) -> str:
        return f"{self.name} ({self.pack})"


class Ep2EntryAlias(models.Model):
    """Another id one design is known by -- the losing side of a merge, kept addressable (D111).

    A document states an id. A merge that deleted the row an id names would leave that id resolving to
    nothing, and a design that has become unresolvable is not a merge, it is a loss. So a merge records
    the id here and `sheet_entry_service.resolve_entries` consults these rows as further spellings. The
    resolver's rule is unchanged: **exactly one entry or nothing** across the whole candidate set, so an
    alias can add a link and never a guess -- the property D98's fourth spelling was built on. It also
    makes a merge reversible, which a deletion is not, and gives the next lane that has three id spaces
    for one design (`substance`) somewhere to put two of them (docs/mesh-app.md section 127.8.1).
    """

    entry = models.ForeignKey(Ep2Entry, on_delete=models.CASCADE, related_name="aliases")
    #: The id, verbatim -- the form a document or a corpus column carried.
    alias = models.CharField(max_length=255, unique=True)
    #: Where it came from, in prose: the command and the rule that recorded it.
    note = models.CharField(max_length=255, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["alias"]

    def __str__(self):
        return f"{self.alias} -> {self.entry.name}"


class Ep2EntryRevision(models.Model):
    """One erratum: a version of a compendium entry (D115, docs/mesh-app.md section 135).

    Ari, 2026-12-20: *"Errata is specifically regarding compendium data across game version.
    Multiple character sheet revisions should be part of the timeline tracking/forks."* and *"Replace
    (using a similar timeline tracking for the compendium data)."* So an erratum belongs to the
    **entry** and not to a character's line: the entry is updated to the new values in place -- one
    read gives the active text -- and the state it held *after* each erratum stays readable here.

    That is deliberately the shape ``SheetRevision`` gives a sheet, and it is what makes the two
    histories one read model rather than two: a compendium entry's versions and a character's states
    are the same kind of fact at two depths. ``changes`` holds the diff against the version before,
    with both sides of every change (``[{path, op, before, after}]``), so the state a version
    superseded is recoverable even though the entry itself no longer holds it.

    D94 built this one level down, as ``SheetEntryRevision`` on a sheet line, which put the
    compendium's version on the character's copy. It is retired here; its one live row was converted
    (migration 0057), and with it went the write path's worst property -- ``write_sheet`` replaces a
    sheet's rows wholesale, so a builder save silently destroyed every erratum hanging off them.
    """

    entry = models.ForeignKey(Ep2Entry, on_delete=models.CASCADE, related_name="revisions")
    version = models.PositiveIntegerField(
        help_text="Which version of this entry this is, counting from 1.",
    )
    #: The entry's revisable fields **as the erratum left them**, so the newest row is the active text.
    state = models.JSONField(
        default=dict,
        blank=True,
        help_text="The entry's fields after this version, and only the revisable ones.",
    )
    #: The diff against the version before, with both sides of every change.
    changes = models.JSONField(
        default=list,
        blank=True,
        help_text="[{path, op, before, after}] against the version before this one.",
    )
    note = models.TextField(
        blank=True,
        default="",
        help_text="Why the entry was revised -- the erratum's own text.",
    )
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="ep2_entry_revisions",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["entry_id", "version"]
        constraints = [
            models.UniqueConstraint(
                fields=["entry", "version"], name="sm_ep2_entry_revision_unique"
            ),
        ]

    def __str__(self) -> str:
        return f"version {self.version} of {self.entry.name}"


class ContentKind(models.Model):
    """One kind of content, and what a sheet does with it (D110, docs/mesh-app.md sections 121-122).

    Ari, 2026-12-17: *"I think we need a content-kind registry? For the long term submission of content
    to the database, organization into custom 'types'? Am I incorect?"* -- and the bug that proves the
    need: ``design_pack_service`` defaulted an **unknown category to** ``KIND_SKILL``, which is D100's
    second bug verbatim (``KIND_BY_CATEGORY`` had no ``exovirus_substrain`` entry, so a sub-strain
    arrived as a skill and an async's box produced no rows).

    This is the one vocabulary the hand-maintained lists become readers of. A kind is a **row**, so
    opening the set later (Ari: *"closed set, extension point"*) is a data change plus a visibility
    decision rather than a rewrite -- and the closed set is enforced by a pin that fails when a category
    is added to ``Ep2Entry.CATEGORY_CHOICES`` without an alias here.

    ``sheet_kind`` is blank when the kind is **not a sheet line** -- a compendium kind, or a design that
    describes something rather than something a character carries. Blank is a statement and not a hole:
    the page offers the line kind a design names, and offers nothing when there is nothing to offer.
    """

    slug = models.SlugField(max_length=32, unique=True)
    label = models.CharField(max_length=64)
    #: The sheet's own order, which is what the kind select presents in -- not the alphabet.
    order = models.PositiveSmallIntegerField(default=0)
    sheet_kind = models.CharField(max_length=32, blank=True, default="")
    #: The collection the document holds this kind's designs in (`pointBuy.gear` -> ``"gear"``), or
    #: ``""`` when no document field holds it. **The document's spelling**, because that is what a
    #: reader looks up and where a merged row has to land. A card reads a *summary*, whose keys D101
    #: fixed and which are stored, so the two words it spells differently are named in one place
    #: (`character_card_service.SUMMARY_ALIASES`) rather than renamed across a migration.
    collection = models.CharField(max_length=32, blank=True, default="")
    #: The one heading a collection shows under, on **every** surface. Two surfaces used to disagree:
    #: the sheet page said "Traits" and "Sleights" where a card said "Ego Traits" and "Psi Sleights"
    #: (measured 2026-12-19). The more informative word won.
    heading = models.CharField(max_length=64, blank=True, default="")

    class Meta:
        ordering = ["order", "label"]

    def __str__(self) -> str:
        return self.label


class ContentKindAlias(models.Model):
    """The corpus's own word for a kind: one ``Ep2Entry.category`` -> one ``ContentKind``.

    Twenty categories, and the aliases are why **nothing stored has to change**: every row keeps its
    ``category`` value and its kind is read through here. Seven of the twenty had no kind at all before
    D110 (measured, section 122): substance 74 rows, character 70, special 5, misc 11, movement 21,
    environment 9, modifier 16 -- and an unmapped one became a *skill* silently.

    Most aliases point at a kind a sheet has a line for; three do not, because the rows they cover are
    not things a character carries (``character`` is an Actor Type, ``environment`` is a place,
    ``modifier`` is a rule about a Test).
    """

    kind = models.ForeignKey(ContentKind, on_delete=models.CASCADE, related_name="aliases")
    category = models.CharField(max_length=32, unique=True)

    class Meta:
        ordering = ["category"]
        verbose_name_plural = "content kind aliases"

    def __str__(self) -> str:
        return self.category


class LifepathTable(models.Model):
    """Adjustable Eclipse Phase 2e Life Path table (steps, sub-tables, reference tables, gear packs)."""

    CAT_PACKAGE = "package"
    CAT_EVENT = "event"
    CAT_SUBTABLE = "subtable"
    CAT_REFERENCE = "reference"
    CAT_GEAR_PACK = "gear_pack"
    CATEGORY_CHOICES = [
        (CAT_PACKAGE, "Package / Path Selection"),
        (CAT_EVENT, "Life / Campaign Event"),
        (CAT_SUBTABLE, "Sub-Background / Sub-Career Table"),
        (CAT_REFERENCE, "Reference Roll Table"),
        (CAT_GEAR_PACK, "Starting Gear Pack"),
    ]

    DIE_D10 = "d10"
    DIE_D100 = "d100"
    DIE_D10_PAIR = "d10_pair"
    DIE_CHOICE = "choice"
    DIE_FIXED = "fixed"
    DIE_D6 = "d6"
    DIE_CHOICES = [
        (DIE_D10, "1d10 (1-0)"),
        (DIE_D100, "1d100 (00-99)"),
        (DIE_D10_PAIR, "1d10 #1 + 1d10 #2"),
        (DIE_CHOICE, "Player Choice"),
        (DIE_FIXED, "Fixed / Package"),
        (DIE_D6, "1d6"),
    ]

    slug = models.SlugField(max_length=80, unique=True)
    step_number = models.PositiveSmallIntegerField(
        default=0,
        db_index=True,
        help_text="Life Path step (1-15), or 0 for Reference / Gear Pack tables.",
    )
    code = models.CharField(max_length=32, blank=True, default="")
    name = models.CharField(max_length=160)
    category = models.CharField(max_length=24, choices=CATEGORY_CHOICES, default=CAT_EVENT)
    die_type = models.CharField(max_length=16, choices=DIE_CHOICES, default=DIE_D100)
    description = models.TextField(blank=True, default="")
    allow_choice = models.BooleanField(
        default=True,
        help_text="Whether players may pick an entry directly instead of rolling.",
    )
    rules_meta = models.JSONField(default=dict, blank=True)
    is_active = models.BooleanField(default=True, db_index=True)
    is_custom = models.BooleanField(
        default=False,
        help_text="Mark custom to protect Storyteller edits during re-seeding.",
    )
    sort_order = models.IntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["step_number", "sort_order", "name"]
        indexes = [
            models.Index(fields=["step_number", "category"], name="sm_lp_tbl_step_cat_idx"),
        ]

    def __str__(self) -> str:
        prefix = f"Step {self.step_number}" if self.step_number else "Ref"
        return f"[{prefix}] {self.name} ({self.slug})"


class LifepathEntry(models.Model):
    """Adjustable row inside a LifepathTable (roll range, narrative text, and mechanical effects)."""

    table = models.ForeignKey(
        LifepathTable,
        on_delete=models.CASCADE,
        related_name="entries",
    )
    code = models.CharField(max_length=64, db_index=True)
    roll_min = models.IntegerField(null=True, blank=True, db_index=True)
    roll_max = models.IntegerField(null=True, blank=True, db_index=True)
    sub_roll_min = models.IntegerField(null=True, blank=True)
    sub_roll_max = models.IntegerField(null=True, blank=True)
    title = models.CharField(max_length=255)
    summary = models.TextField(blank=True, default="")
    next_table_slug = models.CharField(
        max_length=80,
        blank=True,
        default="",
        help_text="Optional table slug triggered directly after selecting/rolling this row.",
    )
    effects = models.JSONField(
        default=dict,
        blank=True,
        help_text="Structured mechanical effects JSON (aptitudes, skills, rep, traits, flex, morph, choices, sub_rolls, gear, flags).",
    )
    raw_source = models.JSONField(default=dict, blank=True)
    is_active = models.BooleanField(default=True, db_index=True)
    is_custom = models.BooleanField(
        default=False,
        help_text="Mark custom to protect Storyteller edits during re-seeding.",
    )
    sort_order = models.IntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["table", "sort_order", "roll_min", "sub_roll_min", "title"]
        unique_together = (("table", "code"),)
        indexes = [
            models.Index(fields=["table", "is_active", "roll_min", "roll_max"], name="sm_lp_entry_roll_idx"),
        ]

    @property
    def roll_display(self) -> str:
        if self.roll_min is None:
            return "—"
        if self.table.die_type == LifepathTable.DIE_D100:
            fmt = lambda n: f"{int(n):02d}"
        elif self.table.die_type in (LifepathTable.DIE_D10, LifepathTable.DIE_D10_PAIR):
            fmt = lambda n: "0" if int(n) == 10 else str(int(n))
        else:
            fmt = str
        base = fmt(self.roll_min) if self.roll_max in (None, self.roll_min) else f"{fmt(self.roll_min)}–{fmt(self.roll_max)}"
        if self.sub_roll_min is not None:
            sfmt = lambda n: "0" if int(n) == 10 else str(int(n))
            sub = sfmt(self.sub_roll_min) if self.sub_roll_max in (None, self.sub_roll_min) else f"{sfmt(self.sub_roll_min)}–{sfmt(self.sub_roll_max)}"
            return f"{base} / {sub}"
        return base

    def __str__(self) -> str:
        return f"{self.table.slug} [{self.roll_display}] {self.title}"


class LifepathSession(models.Model):
    """Persistent player Life Path character creation session (Steps 1-15 + Flex reroll tracking)."""

    STATUS_IN_PROGRESS = "in_progress"
    STATUS_COMPLETED = "completed"
    STATUS_ARCHIVED = "archived"
    STATUS_CHOICES = [
        (STATUS_IN_PROGRESS, "In Progress"),
        (STATUS_COMPLETED, "Completed"),
        (STATUS_ARCHIVED, "Archived"),
    ]

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="lifepath_sessions",
    )
    discord_user_id = models.CharField(max_length=64, blank=True, db_index=True)
    discord_channel_id = models.CharField(max_length=64, blank=True, default="")
    discord_message_id = models.CharField(max_length=64, blank=True, default="")
    character_name = models.CharField(max_length=160, default="Unnamed Lifepath Ego")
    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default=STATUS_IN_PROGRESS,
        db_index=True,
    )
    current_step = models.PositiveSmallIntegerField(default=1)
    hardcore_flex = models.BooleanField(
        default=False,
        help_text="If enabled, spending Flex to reroll permanently reduces final starting Flex.",
    )
    state = models.JSONField(default=dict, blank=True)
    generated_character = models.ForeignKey(
        GeneratedCharacter,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="lifepath_sessions",
    )
    dossier = models.ForeignKey(
        CharacterDossier,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="lifepath_sessions",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at"]

    def __str__(self) -> str:
        owner = str(self.user) if self.user_id else (f"discord:{self.discord_user_id}" if self.discord_user_id else "anon")
        return f"{self.character_name} (Step {self.current_step}, {owner})"


# --------------------------------------------------
# SCP-style dossier bucket: clearance-gated sections, secret sub-sheet
# overlays, and the narrative timeline rail.
#
# Design rule (the reason this lives in Django at all): a viewer only ever
# receives content the server cleared for them. Locked blocks are reduced to
# a redacted stub (label + public puzzle prompt) *before* the payload leaves
# Django, so nothing secret is ever shipped to the browser to be "hidden".
# --------------------------------------------------


class ClearanceGated(models.Model):
    """Abstract base for a content block whose visibility Django decides.

    Clearance kinds:
      none          - visible inside its container (default).
      rep           - viewer needs ``required_rep_value`` in ``required_rep_network``.
      secret        - viewer needs the bypass cipher (answer is hashed; only the prompt is public).
      rep_or_secret - either of the above clears it ("hack it or earn it").
      st_only       - Storyteller accounts only; every access is logged.
    """

    CLEARANCE_NONE = "none"
    CLEARANCE_REP = "rep"
    CLEARANCE_SECRET = "secret"
    CLEARANCE_REP_OR_SECRET = "rep_or_secret"
    CLEARANCE_ST_ONLY = "st_only"
    CLEARANCE_CHOICES = [
        (CLEARANCE_NONE, "None (public in container)"),
        (CLEARANCE_REP, "Reputation gate"),
        (CLEARANCE_SECRET, "Secret cipher"),
        (CLEARANCE_REP_OR_SECRET, "Reputation or cipher"),
        (CLEARANCE_ST_ONLY, "Storyteller only"),
    ]

    clearance_kind = models.CharField(max_length=16, choices=CLEARANCE_CHOICES, default=CLEARANCE_NONE)
    required_rep_network = models.CharField(
        max_length=64,
        blank=True,
        help_text="EP2e reputation network the viewer must hold, e.g. Firewall (case-insensitive).",
    )
    required_rep_value = models.PositiveIntegerField(
        default=0,
        help_text="Reputation score needed in that network, e.g. 30 for Firewall >= 30.",
    )
    secret_puzzle_prompt = models.TextField(
        blank=True,
        help_text="Secret lock: the puzzle/prompt shown publicly while the block stays sealed.",
    )
    secret_answer_hash = models.CharField(
        max_length=256,
        blank=True,
        help_text="Secret lock: hashed bypass cipher. Never exposed to clients.",
    )
    redaction_label = models.CharField(
        max_length=120,
        blank=True,
        default="REDACTED",
        help_text="SCP-style stamp shown in place of locked content.",
    )

    class Meta:
        abstract = True

    @property
    def is_gated(self) -> bool:
        return self.clearance_kind not in ("", self.CLEARANCE_NONE)


class DossierRelation(ClearanceGated):
    """A typed, one-way link between two records, in the storyteller's own hand.

    "Like obsidian.md relations": a plain ``related_to`` edge is one click, and a
    storyteller can say what it means when it matters. A relation can leak a secret,
    so it inherits ClearanceGated; visibility is judged against the source record,
    whose hub is being read. The target's name is only shown when it can be read too.
    """
    PROTECTION_TARGET_KIND = "dossier_relation"

    KIND_RELATED_TO = "related_to"
    KIND_LOCATED_IN = "located_in"
    KIND_THREATENS = "threatens"
    KIND_ALLY_OF = "ally_of"
    KIND_MEMBER_OF = "member_of"
    KIND_CHOICES = [
        (KIND_RELATED_TO, "Related to"),
        (KIND_LOCATED_IN, "Located in"),
        (KIND_THREATENS, "Threatens"),
        (KIND_ALLY_OF, "Ally of"),
        (KIND_MEMBER_OF, "Member of"),
    ]

    source = models.ForeignKey(
        CharacterDossier,
        on_delete=models.CASCADE,
        related_name="outgoing_relations",
    )
    target = models.ForeignKey(
        CharacterDossier,
        on_delete=models.CASCADE,
        related_name="incoming_relations",
    )
    kind = models.CharField(max_length=16, choices=KIND_CHOICES, default=KIND_RELATED_TO)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="created_dossier_relations",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["source", "target", "kind"],
                name="spacemarches_uniq_dossier_relation",
            ),
        ]
        ordering = ["kind", "id"]

    def __str__(self) -> str:
        return f"{self.source} {self.get_kind_display()} {self.target}"


class DossierSection(ClearanceGated):
    """Clearance-tiered BIO / writeup / appendix block inside a dossier bucket.

    Designed to carry SCP-style redacted sub-blocks (a hidden Async strain, a
    Firewall-only debrief) that the owner can seal behind reputation or a cipher.
    """

    PROTECTION_TARGET_KIND = "dossier_section"

    KIND_BIO = "bio"
    KIND_WRITEUP = "writeup"
    KIND_SECRET_NOTE = "secret_note"
    KIND_APPENDIX = "appendix"
    KIND_CHOICES = [
        (KIND_BIO, "BIO"),
        (KIND_WRITEUP, "Dossier writeup"),
        (KIND_SECRET_NOTE, "Secret note"),
        (KIND_APPENDIX, "Appendix"),
    ]

    dossier = models.ForeignKey(
        CharacterDossier,
        on_delete=models.CASCADE,
        related_name="sections",
    )
    kind = models.CharField(max_length=16, choices=KIND_CHOICES, default=KIND_BIO)
    title = models.CharField(max_length=200)
    body = models.TextField(blank=True, help_text="Markdown body, rendered server-side.")
    order = models.IntegerField(default=0)
    is_published = models.BooleanField(
        default=True,
        help_text="Unpublished sections are visible to the owner only.",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["order", "id"]

    def __str__(self) -> str:
        return f"{self.title} [{self.get_kind_display()}] ({self.dossier.character_name})"


class CharacterSecretOverlay(ClearanceGated):
    """A hidden sub-sheet merged onto the base character sheet once cleared.

    Example: a concealed Async virus — its traits/sleights live here, not in the
    sheet the browser normally receives. Django merges the payload only for
    viewers who hold the reputation or submitted the cipher.
    """

    PROTECTION_TARGET_KIND = "secret_overlay"

    character = models.ForeignKey(
        GeneratedCharacter,
        on_delete=models.CASCADE,
        related_name="secret_overlays",
    )
    dossier = models.ForeignKey(
        CharacterDossier,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="secret_overlays",
    )
    label = models.CharField(max_length=200, help_text="What the sheet reveals once cleared, e.g. Hidden Async Virus.")
    payload = models.JSONField(
        default=dict,
        blank=True,
        help_text="Shallow-merged onto the sheet payload when cleared: traits, sleights, morph mods, notes.",
    )
    note = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["id"]

    def __str__(self) -> str:
        return f"{self.label} -> {self.character.character_name}"


class DossierTimelineEvent(ClearanceGated):
    """One node on the narrative rail: a mission log, decision, fork, or throughline.

    Individual entries carry their own clearance, so a redacted event can unlock
    when a cipher found elsewhere (another dossier's public BIO, say) is submitted.
    """

    PROTECTION_TARGET_KIND = "timeline_event"

    KIND_EVENT = "event"
    KIND_FORK = "fork"
    KIND_MISSION_LOG = "mission_log"
    KIND_DEBRIEF = "debrief"
    KIND_THROUGHLINE = "throughline"
    #: A guided walk's own line: a Census chapter that was completed. Not a mission and not a
    #: note on a save -- the questionnaire's own act, which the rail had no word for before.
    KIND_CENSUS = "census"
    #: The one kind that belongs to a save rather than standing on its own: a note like "1 rez" or
    #: "skyworm ate my leg", attached to the state it happened at. Paired with ``revision``.
    KIND_NOTE = "note"
    KIND_CHOICES = [
        (KIND_EVENT, "Event"),
        (KIND_NOTE, "Note on a save"),
        (KIND_FORK, "Fork"),
        (KIND_MISSION_LOG, "Mission log"),
        (KIND_DEBRIEF, "Debrief"),
        (KIND_THROUGHLINE, "Throughline"),
        (KIND_CENSUS, "Census chapter"),
    ]

    dossier = models.ForeignKey(
        CharacterDossier,
        on_delete=models.CASCADE,
        related_name="timeline_events",
    )
    character = models.ForeignKey(
        GeneratedCharacter,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="timeline_events",
    )
    parent = models.ForeignKey(
        "self",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="branches",
        help_text="Set for forks: the event this branch diverges from.",
    )
    kind = models.CharField(max_length=16, choices=KIND_CHOICES, default=KIND_EVENT)
    title = models.CharField(max_length=200)
    body = models.TextField(blank=True, help_text="Markdown body, rendered server-side.")
    occurred_on = models.DateField(null=True, blank=True)
    revision = models.PositiveIntegerField(
        null=True,
        blank=True,
        help_text=(
            "The sheet state this node is about, by its revision marker. Set together with the "
            "sheet: a node with a revision is what the save at that revision *meant*, and it is "
            "where a note like \"skyworm ate my leg\" belongs. Null for a node about no one save."
        ),
    )
    sort_order = models.IntegerField(default=0, help_text="Tie-breaker within the same date.")
    cipher_hint = models.CharField(
        max_length=200,
        blank=True,
        help_text="Optional public hint pointing at where the bypass cipher is hidden.",
    )
    is_published = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["occurred_on", "sort_order", "id"]
        constraints = [
            # A revision is a marker *on one character's sheet*, so an event that names a state has
            # to name the character it is a state of. Enforced here rather than in a form, because
            # the console, the admin and any future write path all reach the same table.
            models.CheckConstraint(
                condition=models.Q(revision__isnull=True) | models.Q(character__isnull=False),
                name="spacemarches_event_revision_needs_character",
            ),
            # A node that names the state a save produced is what that save *meant*, and the
            # vocabulary has exactly one kind for that. Left to the write paths, two of them
            # disagreed: the console coerced an ``event`` to a note only when the operator had
            # happened to leave the kind alone, so a fork with a state chosen became the save's
            # note and stopped reading as a fork anywhere on the rail. Same table, same reason as
            # the constraint above: the console, the admin and every future write path reach it.
            # ("note" is KIND_NOTE written out: a nested ``Meta`` cannot see the enclosing
            # class body's names, and the constant is not yet bound while that body runs.)
            models.CheckConstraint(
                condition=models.Q(revision__isnull=True) | models.Q(kind="note"),
                name="spacemarches_event_revision_is_a_note",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.title} [{self.get_kind_display()}]"

    @property
    def is_note_on_a_state(self) -> bool:
        """Whether this node is what one save *meant*, rather than a node in its own right."""
        return self.revision is not None and self.character_id is not None


class ReputationGrant(models.Model):
    """Append-only clearance reputation ledger for a viewer (the "play the database" currency).

    Distinct from the EP reputation printed on a character sheet: this is what a
    *player* holds site-side, so Firewall/other networks can gate content the way
    the SCP-style dossiers need. Dossier clearance sums these grants and the
    viewer's own claimed sheet reputations, and never stores a running total.
    """

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="spacemarches_reputation_grants",
    )
    network = models.CharField(max_length=64, help_text="Reputation network, e.g. Firewall.")
    points = models.IntegerField(help_text="Signed points; negative values are corrections.")
    reason = models.CharField(max_length=200, blank=True)
    granted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="spacemarches_reputation_granted",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["user", "network"], name="sm_repgrant_user_net_idx")]

    def __str__(self) -> str:
        return f"{self.user} {self.network} {self.points:+d}"


class Situation(models.Model):
    """Where play happens: a simulspace, an encounter, or an interactive scene.

    A situation is a *place tests live*, not a block on a sheet. It is its own record because
    the same character rolls in many of them and one of them involves many characters. The
    kinds nest through ``parent`` -- a simulspace holds scenes, a scene holds encounters --
    and a situation with no parent is one that was simply not placed inside anything. A test
    with no situation at all is a demo roll made from a character's own sheet.

    Its clock is its own: outside a tracked situation there is no shared clock and dates are
    authored, so ``clock_label`` is written by hand rather than stamped. ``status`` is what
    lets a wrapped situation commit its outcomes while keeping everything that happened in it
    readable -- wrapping is not deletion.
    """

    KIND_SIMULSPACE = "simulspace"
    KIND_SCENE = "scene"
    KIND_ENCOUNTER = "encounter"
    KIND_CHOICES = [
        (KIND_SIMULSPACE, "Simulspace"),
        (KIND_SCENE, "Interactive scene"),
        (KIND_ENCOUNTER, "Encounter"),
    ]

    STATUS_ACTIVE = "active"
    STATUS_WRAPPED = "wrapped"
    STATUS_CHOICES = [
        (STATUS_ACTIVE, "Active"),
        (STATUS_WRAPPED, "Wrapped"),
    ]

    kind = models.CharField(
        max_length=24,
        choices=KIND_CHOICES,
        default=KIND_SIMULSPACE,
        help_text="Which kind of situation this is. More kinds are expected.",
    )
    title = models.CharField(max_length=200, blank=True)
    parent = models.ForeignKey(
        "self",
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="children",
        help_text="The situation this one happens inside, if it was placed in one.",
    )
    status = models.CharField(max_length=16, choices=STATUS_CHOICES, default=STATUS_ACTIVE)
    clock_label = models.CharField(
        max_length=120,
        blank=True,
        help_text="This situation's own in-fiction time, authored: 'Day 3, 06:40 station time'.",
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="spacemarches_situations",
        help_text="Whoever started it. A situation is not owned: its participants are in it.",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["kind", "status"], name="sm_situation_kind_status_idx"),
            models.Index(fields=["parent"], name="sm_situation_parent_idx"),
        ]

    @property
    def is_wrapped(self) -> bool:
        return self.status == self.STATUS_WRAPPED

    def chain(self) -> list["Situation"]:
        """The situations this one happens inside, outermost first, itself included."""
        chain: list[Situation] = []
        node: Situation | None = self
        guard = 0
        while node is not None and guard < 32:
            chain.append(node)
            node = node.parent
            guard += 1
        return list(reversed(chain))

    def __str__(self) -> str:
        return f"{self.get_kind_display()}: {self.title or '(untitled)'}"


class SituationParticipant(models.Model):
    """Who is in a situation: a character, or an extra who is only a name.

    Play needs both. A character brings a sheet to roll against; an extra -- an NPC, a drone,
    a crowd -- brings nothing but a name and a role, and demanding a record before anyone can
    be in a scene would make the common case the expensive one. So the link to a character is
    optional and the row stands on its own.

    ``label`` is stored rather than read through the character, and that is the point: a
    situation is a record of what happened, so it keeps the words it was written with.
    Renaming a character, or letting a sheet go, does not rewrite a scene that already
    describes who was in it -- the link goes, the description stays.

    ``role`` is free text because the table's vocabulary is not mine to fix ("security
    contractor", "the station's cat", "nine drones in one body").

    ``revealed`` is the table's line rather than the situation's: a player always sees their own
    part, and sees the others only once the storytellers have said them out loud. An extra nobody
    has been told about yet is a reveal waiting to happen, not a name being withheld.
    """

    situation = models.ForeignKey(
        Situation,
        on_delete=models.CASCADE,
        related_name="participants",
        help_text="The situation they are in. Removing it removes the cast list with it.",
    )
    character = models.ForeignKey(
        "GeneratedCharacter",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="situation_participations",
        help_text="The sheet this participant plays as, when there is one. An extra has none.",
    )
    label = models.CharField(
        max_length=200,
        help_text="What the situation calls them, kept in the situation's own words.",
    )
    role = models.CharField(max_length=120, blank=True)
    revealed = models.BooleanField(
        default=False,
        db_index=True,
        help_text=(
            "Whether this part has been shown to the table. A player always sees their own; "
            "this decides what everyone else is shown."
        ),
    )
    order = models.PositiveIntegerField(default=0, help_text="Where they sit in the cast list.")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["order", "id"]
        indexes = [
            models.Index(fields=["situation"], name="sm_part_situation_idx"),
            models.Index(fields=["character"], name="sm_part_character_idx"),
        ]
        constraints = [
            # One row per character per situation: a scene a character is in twice is one scene,
            # and the row is what a roll points at. Extras are exempt, having no character to
            # collide over -- two people called "Guard" are two people.
            models.UniqueConstraint(
                fields=["situation", "character"],
                condition=models.Q(character__isnull=False),
                name="sm_part_one_row_per_character",
            ),
        ]

    def __str__(self) -> str:
        return self.label or f"Participant #{self.pk or 'unsaved'}"


class TestRecord(models.Model):
    """One rolled test: the number, what it was for, and where it happened.

    The rules are deterministic given ``(roll, target, defaulting)``, so this row is enough to
    reproduce a roll and to settle an argument about it years later -- which is why the roll is
    stored with its target and its modifier parts rather than as a sentence. The die itself is
    never the client's: the server rolls it here.

    A test is always somebody's. ``character`` covers sheets; ``actor_label`` covers the
    participants that are not records -- an NPC, a drone, a crowd.
    """

    TEST_TYPE_SKILL = "skill"
    TEST_TYPE_APTITUDE = "aptitude"
    TEST_TYPE_REPUTATION = "reputation"
    TEST_TYPE_PSI = "psi"
    TEST_TYPE_DAMAGE = "damage"
    TEST_TYPE_INITIATIVE = "initiative"
    TEST_TYPE_OTHER = "other"
    TEST_TYPE_CHOICES = [
        (TEST_TYPE_SKILL, "Skill test"),
        (TEST_TYPE_APTITUDE, "Aptitude test"),
        (TEST_TYPE_REPUTATION, "Reputation test"),
        (TEST_TYPE_PSI, "Psi test"),
        (TEST_TYPE_DAMAGE, "Damage roll"),
        (TEST_TYPE_INITIATIVE, "Initiative"),
        (TEST_TYPE_OTHER, "Other"),
    ]

    situation = models.ForeignKey(
        Situation,
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="tests",
        help_text="The simulspace, scene or encounter it happened inside. Empty is a demo roll.",
    )
    character = models.ForeignKey(
        GeneratedCharacter,
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="tests",
    )
    actor_label = models.CharField(
        max_length=160,
        blank=True,
        help_text="Who rolled, when they are not a character record.",
    )
    test_type = models.CharField(max_length=24, choices=TEST_TYPE_CHOICES, default=TEST_TYPE_OTHER)
    label = models.CharField(
        max_length=200,
        blank=True,
        help_text="What was being attempted, in the words used at the table.",
    )
    sheet_revision = models.PositiveIntegerField(
        null=True,
        blank=True,
        help_text="The revision of the sheet this test used, so it reads against those numbers.",
    )
    roll = models.PositiveSmallIntegerField(help_text="0-99, two digits.")
    base_points = models.SmallIntegerField(
        default=0,
        help_text="What the test started at, before modifiers -- the character's own number.",
    )
    target = models.PositiveSmallIntegerField(help_text="The clamped target the roll faced.")
    defaulting = models.BooleanField(default=False)
    # One of the ladder's names (spacemarches.services.success_test owns that vocabulary);
    # no choices table here, so the rules can gain a result without a migration.
    result = models.CharField(max_length=32, default="success")
    succeeded = models.BooleanField(default=False)
    superior_effects = models.PositiveSmallIntegerField(default=0)
    # Who may read the number. The vocabulary is the one a virtual tabletop uses for the same
    # decision -- an announcement to the table, a roll shared with the storytellers and the person
    # who made it, one the storytellers keep, one only the roller sees -- because the table
    # already knows those words.
    # Three modes, because three is how many mean something while the roller is the
    # Storyteller's: a virtual tabletop offers a fourth ("only the roller") that here would be
    # the same as the second for every roll a character owns. If players ever roll for
    # themselves, that is the mode to add back, not to carry in advance.
    VISIBILITY_PUBLIC = "public"
    VISIBILITY_GM_AND_ROLLER = "gm_and_roller"
    VISIBILITY_GM = "gm"
    VISIBILITY_CHOICES = [
        (VISIBILITY_PUBLIC, "Announced to the table"),
        (VISIBILITY_GM_AND_ROLLER, "Storytellers and the roller"),
        (VISIBILITY_GM, "Storytellers only"),
    ]
    visibility = models.CharField(
        max_length=16,
        choices=VISIBILITY_CHOICES,
        default=VISIBILITY_GM_AND_ROLLER,
        db_index=True,
        help_text=(
            "Who may read the number. The default discloses it to the roller and to the "
            "storytellers, and to nobody else."
        ),
    )
    modifier_parts = models.JSONField(
        default=list,
        blank=True,
        help_text="Named modifiers the target was built from: [{'name': .., 'value': ..}].",
    )
    pools = models.JSONField(
        default=list,
        blank=True,
        help_text="Pool spends attached to this test, in order: [{'pool': .., 'action': ..}].",
    )
    in_fiction_time = models.CharField(
        max_length=120,
        blank=True,
        help_text="When it happened in the fiction, authored. The wall clock is not the story.",
    )
    rolled_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="spacemarches_tests",
        help_text="Who asked for the roll (audit).",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["situation", "created_at"], name="sm_test_situation_idx"),
            models.Index(fields=["character", "created_at"], name="sm_test_character_idx"),
        ]

    def __str__(self) -> str:
        who = self.character.character_name if self.character_id else (self.actor_label or "somebody")
        return f"{who}: {self.roll} vs {self.target} ({self.result})"

    def reproduce(self) -> str:
        """The stored result, recomputed from the stored numbers. A roll that disagrees with
        this was written by something other than the rules."""
        # Imported here rather than at module level: the services package imports models.
        from spacemarches.services.success_test import get_success_test_result

        return get_success_test_result(self.roll, self.target, defaulting=self.defaulting)


# =============================================================================
# Hex-Bingo / Simulspace Mesh App (Phase 1)
# =============================================================================
# A live Simulspace Mesh App instance: axial-coordinate hex grids, ring-weighted
# difficulty tiers, knockout / goals-map mechanics, and cross-session category
# meta-progression. Integrates with accounts.User, Ep2Entry, and ReputationEvent
# via optional links; supports unlinked Discord community members via
# discord_user_id.

import secrets
import string


def generate_session_code(length=6):
    alphabet = string.ascii_uppercase + string.digits
    return "".join(secrets.choice(alphabet) for _ in range(length))


class HexCategory(models.Model):
    """Thematic domain/field for meta-progression and achievement tracking."""

    slug = models.SlugField(max_length=64, unique=True)
    name = models.CharField(max_length=120)
    icon = models.CharField(max_length=16, default="⬡")
    color_hex = models.CharField(max_length=7, default="#00E5FF")
    description = models.TextField(blank=True)
    sort_order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["sort_order", "name"]
        verbose_name_plural = "Hex categories"

    def __str__(self):
        return self.name


class HexChallengeItem(models.Model):
    """Master prompt / objective item slotted onto hex boards and tracked over time."""

    # Tier names follow Eclipse Phase's Zone Stalkers sector-surveillance colours, in the
    # sector table's escalating order: Green -> Orange -> Red -> White (White is the deep-TQZ
    # no-go, so it is the prime tier). `hex_layout.TIER_NAMES` is the single source; these
    # labels are what a form shows. There is deliberately no choice for band 0:
    # `hex_layout.UNCHARTED_BAND` is what a *drawn* cell shows when it holds nothing and has
    # nothing beside it (D22a) — not a difficulty an item may carry. `hex_layout.CONTENT_BANDS`
    # is the four that an item may.
    DIFFICULTY_CHOICES = [
        (1, "Green — Routine / Entry"),
        (2, "Orange — Escalated / Operative"),
        (3, "Red — Hardened / Specialist"),
        (4, "White — TQZ / Prime"),
    ]

    category = models.ForeignKey(
        HexCategory, on_delete=models.CASCADE, related_name="items"
    )
    slug = models.SlugField(max_length=96, unique=True)
    title = models.CharField(max_length=140)
    description_md = models.TextField(
        blank=True,
        help_text="Markdown flavor text, skill prompt, or VTT handout instructions.",
    )
    difficulty = models.PositiveSmallIntegerField(
        choices=DIFFICULTY_CHOICES, default=1, db_index=True
    )
    # REZ is the score a claim on this item is worth: single digits, one per tier
    # (1 -> 2 -> 3 -> 4). A tier-clear adds +1 in the engine. See `docs/mesh-app.md` D2.
    rez_value = models.PositiveIntegerField(
        default=1, help_text="REZ awarded when this item is claimed (1–4)."
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="authored_hex_challenges",
    )
    ep2_entry = models.ForeignKey(
        "spacemarches.Ep2Entry",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="hex_challenges",
    )
    prerequisite_item = models.ForeignKey(
        "self",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="unlocks_items",
    )
    is_active = models.BooleanField(default=True, db_index=True)

    class Meta:
        ordering = ["category", "difficulty", "title"]

    def __str__(self):
        return f"[{self.category.name} · T{self.difficulty}] {self.title} ({self.rez_value} REZ)"


class HexSession(models.Model):
    """A live Simulspace Mesh App instance (Hex-Knockout Bingo or Session Goals-Map)."""

    MODE_CHOICES = [
        ("bingo_knockout", "Hex-Grid Knockout Bingo"),
        ("bingo_standard", "Hex-Grid Standard Bingo"),
        ("goals_map", "Session Goals / Objective Map"),
        ("simulspace_net", "Simulspace Intrusion Topology"),
    ]
    # The **difficulty layer** a board is built on (D21). The choices' labels are the short names
    # every surface prints — the builder's select, the canvas's meta strip, the PNG's caption — and
    # the prose that used to *be* the label lives in `help_text` below. A label that is a paragraph
    # cannot be printed as a name, which is exactly why the canvas used to guess between two.
    RING_PROFILE_CHOICES = [
        ("outward", "Outward Frontier"),
        ("inward", "Inward Core Breach"),
        ("hotspot", "Hotspot Elites"),
    ]
    # D34: the seed pattern a board is generated from. The three the user chose as selectable
    # options (docs/mesh-app.md §24.3) — each places a handful of anchors and grades the ground
    # between them, rather than rolling a value for every cell.
    GENERATION_ALGORITHM_CHOICES = [
        ("rimcore", "Rim & Core Anchors"),
        ("coarse", "Coarse Anchor Grid"),
        ("jitter", "Ring Anchors with Jitter"),
    ]
    STATUS_CHOICES = [
        ("lobby", "Lobby / Staging"),
        ("active", "Active"),
        ("complete", "Complete"),
    ]
    # D41: how a chart becomes content. **Custom** is every chart waiting for the Storyteller's
    # ruling (the behaviour the rail shipped with); **All** is the board pre-approving them, so a
    # chart lands as it is submitted. A third — a reputation tally deciding — was named in the ask
    # and is deliberately **not** here: nothing in this app reads a tally to make a ruling (Q31),
    # and a choice that answered with a mechanism the code does not have would be a label lying
    # about a behaviour.
    CHART_APPROVAL_CUSTOM = "st_custom"
    CHART_APPROVAL_ALL = "st_all"
    CHART_APPROVAL_CHOICES = [
        (CHART_APPROVAL_CUSTOM, "Storyteller Approve Custom"),
        (CHART_APPROVAL_ALL, "Storyteller Approve All"),
    ]

    code = models.CharField(
        max_length=12, unique=True, default=generate_session_code, db_index=True
    )
    title = models.CharField(max_length=160, default="Mesh Protocol: Hex-Knockout")
    mode = models.CharField(
        max_length=24, choices=MODE_CHOICES, default="bingo_knockout"
    )
    ring_profile = models.CharField(
        max_length=16,
        choices=RING_PROFILE_CHOICES,
        default="outward",
        help_text=(
            "Outward: the core is Green and the outer edge is Red/White. Inward: the reverse. "
            "Hotspot Elites: Outward, plus seeded White pockets inside the board with the "
            "difficulty boundary propagating outward from each."
        ),
    )
    status = models.CharField(
        max_length=16, choices=STATUS_CHOICES, default="active", db_index=True
    )
    chart_approval = models.CharField(
        max_length=16,
        choices=CHART_APPROVAL_CHOICES,
        default=CHART_APPROVAL_CUSTOM,
        help_text=(
            "Custom: every chart waits for the Storyteller to accept or reject it. "
            "All: the board pre-approves, so a chart is written to the node as it is submitted "
            "and the submission records that no person ruled on it."
        ),
    )
    # Archiving is a timestamp, not a status: a board that was `complete` (or still in `lobby`)
    # must come back as exactly what it was. Nothing else in the status machine moves for it.
    archived_at = models.DateTimeField(null=True, blank=True, db_index=True)
    # The default is the smallest radius the product offers (D37, `hex_engine.MIN_GRID_RADIUS`) —
    # not spelled from the constant because a model field default is a migration, and the engine's
    # range is a product decision that a test pins (`test_hex_bingo.RadiusRangeTests`).
    grid_radius = models.PositiveSmallIntegerField(
        default=3, help_text="3 = 37 hexes, 7 = 169 hexes (the supported range is 3-7)"
    )
    starting_integrity = models.PositiveSmallIntegerField(default=3)
    # The frontier's grace period (D59). 0 means no window at all, which is how every board built
    # before this behaved -- so the window is opt-in per board, like the fog it belongs to.
    window_hours = models.PositiveSmallIntegerField(
        default=0,
        help_text=(
            "Hours a player who charts a front-line node holds the edge before they are free to "
            "move on. 0 = no window. Read once, at creation (D27)."
        ),
    )
    generation_algorithm = models.CharField(
        max_length=16,
        choices=GENERATION_ALGORITHM_CHOICES,
        default="coarse",
        help_text=(
            "How the board's difficulty is seeded: Rim & Core Anchors grades from the edge "
            "inward, the Coarse Anchor Grid plants anchors on a lattice, Ring Anchors with "
            "Jitter follows the ring law with seeded variation. Every cell is then graded "
            "from the anchors around it (D34)."
        ),
    )
    generation_seed = models.CharField(
        max_length=40,
        blank=True,
        default="",
        help_text=(
            "The shareable seed: the same seed with the same settings builds the same board "
            "for everyone, and a different seed builds a different one."
        ),
    )

    # Optional Discord & Campaign anchors
    discord_guild_id = models.CharField(max_length=32, blank=True, db_index=True)
    discord_channel_id = models.CharField(max_length=32, blank=True, db_index=True)
    discord_message_id = models.CharField(max_length=32, blank=True)

    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="created_hex_sessions",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.code} — {self.title} ({self.get_mode_display()})"

    @property
    def is_shared_board(self) -> bool:
        """True when tiles are marked by each member for themselves (vs. one owner per tile).

        The classification lives in the engine (`SHARED_MODES`); imported here rather than at
        module level because the services package imports models.
        """
        from spacemarches.services.hex_engine import is_shared_board

        return is_shared_board(self)

    @property
    def is_archived(self) -> bool:
        """True once the board has been archived: hidden from the hub, still readable."""
        return self.archived_at is not None


class HexParticipant(models.Model):
    """Player or Storyteller participating in a HexSession."""

    session = models.ForeignKey(
        HexSession, on_delete=models.CASCADE, related_name="participants"
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="hex_participations",
    )
    discord_user_id = models.CharField(max_length=32, blank=True, db_index=True)
    display_name = models.CharField(max_length=80)
    faction_color = models.CharField(max_length=7, default="#00E5FF")
    focus_category = models.ForeignKey(
        HexCategory, on_delete=models.SET_NULL, null=True, blank=True
    )
    mesh_integrity = models.PositiveSmallIntegerField(default=3)
    is_eliminated = models.BooleanField(default=False)
    is_winner = models.BooleanField(default=False)
    joined_at = models.DateTimeField(auto_now_add=True)

    # D39: the board's **Audience** — the one seat every anonymous reader charts as. `user` is
    # NULL (a shape the schema already allowed: a Discord-only member is the same row), the name
    # is spelled by `hex_service.AUDIENCE_DISPLAY_NAME`, and the constraint below keeps it to one
    # row per board. Created on the first anonymous chart, never before, so a board nobody has
    # charted anonymously has no such seat rather than an empty one.
    is_audience = models.BooleanField(default=False)

    class Meta:
        ordering = ["joined_at"]
        # One row per account per session. Unlocked, two simultaneous first-claims could each
        # create one (the old read-then-create race); anonymous viewers never claim, so the
        # condition is `user` only and NULLs stay out of the way.
        constraints = [
            models.UniqueConstraint(
                fields=["session", "user"],
                condition=models.Q(user__isnull=False),
                name="uniq_hex_participant_session_user",
            ),
            # The Audience seat is single, and the database is where that is true rather than
            # hoped for: two anonymous readers charting the same board at once would otherwise
            # mint two "Audience" rows, and the roster would show the audience twice.
            models.UniqueConstraint(
                fields=["session"],
                condition=models.Q(is_audience=True),
                name="uniq_hex_audience_per_session",
            ),
        ]

    def __str__(self):
        return f"{self.display_name} ({self.session.code})"


class HexSteward(models.Model):
    """A named co-Storyteller on a board: may edit it, may not name further stewards.

    No powers live here. Who may edit is answered once, in `services/hex_access.is_storyteller`,
    which reads ownership and this table; this table is only the name list. Only the owner writes
    it (see `hex_edit_service`), so stewardship cannot promote itself.
    """

    session = models.ForeignKey(HexSession, on_delete=models.CASCADE, related_name="stewards")
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="hex_stewardships",
    )
    granted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="hex_stewards_granted",
    )
    granted_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["granted_at", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["session", "user"], name="uniq_hex_steward_session_user"
            )
        ]

    def __str__(self):
        return f"{self.user} stewards {self.session.code}"


class HexTile(models.Model):
    """Individual axial hex node (q, r) inside a HexSession."""

    STATE_CHOICES = [
        ("locked", "Locked / Fog of War"),
        ("open", "Open"),
        ("contested", "Contested / Firewalled"),
        ("claimed", "Claimed"),
        ("burned", "Burned / Knocked Out"),
    ]

    session = models.ForeignKey(
        HexSession, on_delete=models.CASCADE, related_name="tiles"
    )
    q = models.SmallIntegerField()
    r = models.SmallIntegerField()
    ring = models.PositiveSmallIntegerField(default=0)
    target_difficulty = models.PositiveSmallIntegerField(default=1)

    challenge_item = models.ForeignKey(
        HexChallengeItem,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="placed_tiles",
    )
    custom_title = models.CharField(max_length=140, blank=True)
    custom_body_md = models.TextField(blank=True)

    state = models.CharField(max_length=16, choices=STATE_CHOICES, default="open")
    # **A node that may be attempted more than once** (D62). A repeatable node is the *same* node and
    # not a copy of it: every attempt lands in the same ledger (`HexTileSubmission`), and one attempt
    # disclosing the fog stands for all of them — disclosure is monotone, and `_mark_shared_tile`
    # already implements it: it opens locked neighbours and touches nothing else, so a repeat finds its
    # neighbours open and changes no state at all. (While claims were unique the second mark was refused
    # instead, which was the same law by a blunter route; corrected when D62's second half landed.)
    #
    # What the flag actually changes is the **one live submission per person per kind** rule, and that
    # rule now lives in `hex_submission_service._live_submission` rather than in a constraint. The
    # `Meta` block below records where it was and what moving it cost.
    #
    # It is set when a node is made, and **nothing in `hex_edit_service` sets it yet**: whether curation
    # may flip it after the fact, and what that does to the attempts already standing on the node, is an
    # open ruling (`docs/mesh-app.md` §42.3) and not an oversight.
    #
    # **Corrected in place when D66 landed (2026-12-13).** Two things above were wrong as written and
    # are left standing rather than quietly rewritten. *"It is set when a node is made"* was never true:
    # neither `HexTile(...)` in `hex_engine` sets it, so a created node is one-shot by `default=False`
    # and nothing has ever written the flag at creation. And the ruling is no longer open — §44.1
    # answered it: curation **may** flip it after the fact, because the flag is **read live**, and the
    # writer is now in `hex_edit_service.TILE_FIELDS` (`_update_tile`), beside the tier and the state.
    # Nothing that was already recorded is touched by a flip: the attempts standing on the node are
    # read at their own moment, and `docs/mesh-app.md` §49 records that.
    is_repeatable = models.BooleanField(default=False)
    owner = models.ForeignKey(
        HexParticipant,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="owned_tiles",
    )
    clearance_required = models.PositiveSmallIntegerField(default=0)
    claimed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        unique_together = [("session", "q", "r")]
        ordering = ["ring", "q", "r"]

    @property
    def s(self):
        return -self.q - self.r

    @property
    def is_empty(self) -> bool:
        """This cell carries nothing authored: no challenge and no hand-written title (D22).

        The one spelling of "empty". `label` reads it, the display band asks the neighbours of it
        (`hex_engine.display_bands`), and the payload ships it to the canvas, so the border the
        reader sees and the drawer that names it cannot disagree at the edges. It never loads the
        `challenge_item` row — an empty cell is exactly the case where there is none to load.
        A tile someone has *marked* is still empty: the mark (`HexTileClaim` / `owner`) is its own
        layer, not content.
        """
        return self.challenge_item_id is None and not (self.custom_title or "").strip()

    @property
    def label(self):
        """What is written *inside* the hex: the Storyteller's text, the challenge, or neither.

        A tile with no content is named `Unassigned` (D16) — a position the reader can see and a
        later charting pass can write into. It used to fall back to the raw axial pair; the tile's
        name for a reader is its selector (`<Tier>-<Letter>`, drawn beside this label), which is
        read off the whole board and so does not belong in a per-row property.
        """
        if self.is_empty:
            return "Unassigned"
        if (self.custom_title or "").strip():
            return self.custom_title
        return self.challenge_item.title

    def __str__(self):
        return f"{self.session.code} ({self.q},{self.r}) [R{self.ring}/T{self.target_difficulty}]"


class PlayerCategoryProgress(models.Model):
    """Persistent meta-progression & escalating tier achievements per category."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="hex_category_progress",
    )
    discord_user_id = models.CharField(max_length=32, blank=True, db_index=True)
    category = models.ForeignKey(
        HexCategory, on_delete=models.CASCADE, related_name="player_progress"
    )
    rez_points = models.PositiveIntegerField(default=0)
    highest_tier_cleared = models.PositiveSmallIntegerField(default=0)
    completed_items = models.ManyToManyField(HexChallengeItem, blank=True)
    unlocked_rank_title = models.CharField(max_length=80, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = [("user", "discord_user_id", "category")]

    def __str__(self):
        ident = self.user.username if self.user else f"discord:{self.discord_user_id}"
        return f"{ident} — {self.category.name} (Tier {self.highest_tier_cleared}, {self.rez_points} REZ)"


class HexTileClaimQuerySet(models.QuerySet):
    """The one place the retraction question is answered (D65).

    **Claim rows are never deleted.** Taking a mark back dates the row instead, because the history is
    what rep and the narrative tools the user has in mind will read: *"keep the record in the history
    (important to rep tracking later)"*, and *"things like 'user lost a tile due to virus and had to
    recapture it'"*. The cost of that is a question every reader now has to ask — *does this claim
    still stand?* — and this method is the answer, spelled once so eleven readers cannot spell it
    eleven ways. The readers that want every row are history readers, and there are deliberately none
    of those yet: when one arrives it should say so out loud rather than use `objects` by habit.
    """

    def standing(self):
        return self.filter(retracted_at__isnull=True)


class HexTileClaim(models.Model):
    """One participant's own completion of one field on a **shared** board.

    On a non-knockout board a tile is not owned; each member marks it complete for
    themselves, so one board can be posted and the whole community tracks against it.
    The `participant` may be backed by an account or by a Discord user; a Discord mark is
    adopted by the account if that member later links (see `hex_service`).
    """

    tile = models.ForeignKey(HexTile, on_delete=models.CASCADE, related_name="claims")
    participant = models.ForeignKey(
        HexParticipant, on_delete=models.CASCADE, related_name="claims"
    )
    claimed_at = models.DateTimeField(auto_now_add=True)
    # When the mark was taken back, or NULL while it stands (D65). A timestamp rather than `is_active`,
    # matching `archived_at` and `resolved_at`: the record should say *when*, and "still standing" is
    # exactly what NULL already means.
    retracted_at = models.DateTimeField(null=True, blank=True)

    objects = HexTileClaimQuerySet.as_manager()

    class Meta:
        ordering = ["claimed_at"]
        # **`unique_together = [["tile", "participant"]]` used to be here.** D62 removed it for the
        # same structural reason the submission rule moved: "one claim per person per node" is what a
        # one-shot node wants, and the flag that says otherwise is a column on `HexTile` — which a
        # unique index cannot read. The rule is asked in `hex_engine._mark_shared_tile`, the one writer
        # of this table, and `claim_or_knockout_tile` still refuses in the same words.
        #
        # **What a repeat claim is worth was already decided, in code, and the user's ruling then
        # confirmed it.** `check_bingos` builds a *set of coordinates*, so any number of claims on one
        # tile is still one cell; `record_category_progression(..., first_only=True)` pays only the
        # first completion, and `_mark_shared_tile` has always passed that on a shared board — its own
        # comment says retracting and re-marking must not farm REZ. So a repeat **documents the repeat
        # and is worth nothing by default**: "documentation/archiving, and 'look I made 10x' cred" in
        # the user's words, with re-scoring an explicit act rather than a default.
        #
        # What *did* have to change is the reader that counted **rows** rather than cells: the cell
        # payload in `hex_views` counted mark rows as members, and a repeatable node would have made
        # one person read as two.

    def __str__(self):
        return f"{self.participant.display_name} @ {self.tile}"


class HexBingo(models.Model):
    """A pattern a participant has finished on a board: a line, a tier, the board.

    Append-only: an achieved bingo is a fact about what happened, so retracting a mark does
    not take it back (the same rule the rail uses for an anchor).
    """

    KIND_LINE = "line"
    KIND_TIER = "tier"
    KIND_BOARD = "board"
    KIND_CHOICES = [
        (KIND_LINE, "Axial line"),
        (KIND_TIER, "Full tier"),
        (KIND_BOARD, "Full board"),
    ]

    participant = models.ForeignKey(
        HexParticipant, on_delete=models.CASCADE, related_name="bingos"
    )
    kind = models.CharField(max_length=16, choices=KIND_CHOICES)
    # e.g. "2" when kind == tier; empty otherwise. Kept out of the key's meaning otherwise.
    detail = models.CharField(max_length=16, blank=True)
    achieved_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = [["participant", "kind", "detail"]]
        ordering = ["achieved_at"]

    def __str__(self):
        suffix = f" {self.detail}" if self.detail else ""
        return f"{self.participant.display_name} — {self.get_kind_display()}{suffix}"


class HexTileSubmission(models.Model):
    """One player's act on one node, awaiting (or carrying) a Storyteller's ruling (D28–D31).

    A submission is a **record, not an edit**: the node is untouched until a *chart* is accepted, and
    acceptance goes through `hex_edit_service` — the writer that already exists for that kind of
    content — so a node still has exactly two write paths and this table is neither of them.

    Two kinds share the row because they share a shape: something one player submits about one node,
    with a **reason**, that a Storyteller may rule on. Only the fields its kind uses are ever set —
    a `chart` carries content and a claimed tier and no link; `evidence` carries a link and a capture
    and no tier — and `kind` is what tells a reader which half to read.

    `session` is denormalised from `tile.session` so a board's rail is one bounded query instead of a
    join through tiles. The service sets both together and never lets them disagree.
    """

    KIND_CHART = "chart"
    KIND_EVIDENCE = "evidence"
    # **The frontier's own submission** (D61): a proposal about an **empty** node on the edge of the
    # fog, which must carry the evidence for saying so. It lives in this table and not a third one
    # because the row already has both halves — the content fields a chart uses *and* the capture
    # fields evidence uses — so a suggestion is the one row that fills both.
    KIND_SUGGESTION = "suggestion"
    KIND_CHOICES = [
        (KIND_CHART, "Chart a node"),
        (KIND_EVIDENCE, "Document a mark"),
        (KIND_SUGGESTION, "Suggest a frontier node"),
    ]

    STATE_PROPOSED = "proposed"
    STATE_ACCEPTED = "accepted"
    STATE_REJECTED = "rejected"
    STATE_CHOICES = [
        (STATE_PROPOSED, "Open"),
        (STATE_ACCEPTED, "Accepted"),
        (STATE_REJECTED, "Rejected"),
    ]

    # **The reason vocabulary (D64b).** The user's shape for a ruling was Reddit-mod behaviour —
    # *"duplicate is a type of response for a approval/rejection response? Like how Reddit mod
    # behaviour approve/deny (with reason)"* — so a ruling is a **type** plus an optional note. Kept
    # small and fixed on purpose: a list long enough to search is a note with extra steps, and the
    # point of codes is that a later reader can *count* rulings rather than parse prose. Not a
    # duplicate of `CONTENT_BANDS`, which rate how good something is; these say what was wrong with
    # it. Blank is meaningful — a board's own pre-approval (D41) fits into no category because no
    # person decided anything.
    RESOLUTION_DUPLICATE = "duplicate"
    RESOLUTION_NOT_EVIDENCE = "not-evidence"
    RESOLUTION_WRONG_NODE = "wrong-node"
    RESOLUTION_INSUFFICIENT = "insufficient"
    RESOLUTION_OTHER = "other"
    RESOLUTION_CODE_CHOICES = [
        (RESOLUTION_DUPLICATE, "Duplicate of evidence already here"),
        (RESOLUTION_NOT_EVIDENCE, "This is not evidence of the mark"),
        (RESOLUTION_WRONG_NODE, "This is the wrong node"),
        (RESOLUTION_INSUFFICIENT, "Not enough to go on"),
        (RESOLUTION_OTHER, "Something else"),
    ]

    session = models.ForeignKey(
        HexSession, on_delete=models.CASCADE, related_name="submissions"
    )
    tile = models.ForeignKey(
        HexTile, on_delete=models.CASCADE, related_name="submissions"
    )
    # Who submitted. One per (session, user); favouring the participant rather than the account means
    # a Discord-only member who later links their account keeps the same row (D28).
    participant = models.ForeignKey(
        HexParticipant, on_delete=models.CASCADE, related_name="submissions"
    )
    kind = models.CharField(max_length=16, choices=KIND_CHOICES)
    state = models.CharField(max_length=16, choices=STATE_CHOICES, default=STATE_PROPOSED)
    # Why this, and why this tier. The one field both kinds always carry.
    reason = models.TextField(blank=True)

    # --- a chart's own content (D29): a *selection* fills `challenge_item`, a *written* chart fills
    # the text. Acceptance hands whichever is set to `place_tile_challenge` / `update_tile`.
    challenge_item = models.ForeignKey(
        HexChallengeItem,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="submissions",
        help_text="Set when the chart selects a library challenge rather than writing one.",
    )
    title = models.CharField(max_length=140, blank=True)
    body_md = models.TextField(blank=True)
    claimed_difficulty = models.PositiveSmallIntegerField(
        null=True,
        blank=True,
        help_text="The tier the chart claims this node is. 1-4, or null for evidence.",
    )

    # --- the window (D59): the frontier's grace period, stamped when this chart opened one. A
    # **stored instant**, never a remaining duration (D43) -- nothing in production can sweep, so
    # the state is derived at read time. Null means this chart opened no window, which is a
    # different fact from an expired one and must never read as one.
    window_ends_at = models.DateTimeField(
        null=True,
        blank=True,
        help_text=(
            "When the frontier grace period this chart opened runs out, or null if it opened none "
            "(a node off the front line, or a board with no window)."
        ),
    )

    # --- evidence (D31): what the message said when it was captured, so a deletion cannot unscore it.
    link = models.CharField(max_length=500, blank=True)
    message_id = models.CharField(max_length=32, blank=True, db_index=True)
    channel_id = models.CharField(max_length=32, blank=True)
    guild_id = models.CharField(max_length=32, blank=True)
    captured_text = models.TextField(blank=True)
    captured_author = models.CharField(max_length=120, blank=True)
    # When the *message* was written (not when it was captured) — two clocks, and both are shown.
    captured_at = models.DateTimeField(null=True, blank=True)
    captured_from = models.CharField(
        max_length=16,
        blank=True,
        help_text="`pasted` when the submitter gave the text, `bot` when the bot fetched it.",
    )
    captured_attachments = models.JSONField(
        default=list,
        blank=True,
        help_text="A list of {name, url}. A link, not a file: nothing is stored (Q34).",
    )

    resolved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="resolved_hex_submissions",
    )
    resolved_at = models.DateTimeField(null=True, blank=True)
    resolution_reason = models.TextField(blank=True)
    resolution_code = models.CharField(max_length=24, choices=RESOLUTION_CODE_CHOICES, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["session", "state", "-created_at"]),
        ]
        constraints = [
            # **The one-live-submission rule used to be here** — a partial unique index on
            # `(tile, participant, kind)` excluding `rejected` rows, because a second chart of the same
            # node by the same person is a revision of the first and stacking them would let one voice
            # fill a rail. A *rejected* row was deliberately outside it: a refusal must not take the
            # node away from the person who tried, and their rejected attempt stays on the record
            # rather than being overwritten by the retry.
            #
            # **D62 moved it to `hex_submission_service._live_submission`, and the reason is
            # structural rather than a preference.** An index condition can only see its *own* row, so
            # "unless the node is repeatable" — `HexTile.is_repeatable`, another table's column — is
            # not expressible in it. Three costs come with the move and are recorded rather than
            # glossed:
            #
            # 1. The rule is now something **every door must ask**. It used to be the database's, so a
            #    new door could not get it wrong; now a new door that forgets is a hole. The three doors
            #    ask one function for exactly that reason.
            # 2. The **rejected-row exclusion** is the part most easily lost in a move, and it is the
            #    part a refusal depends on. It has its own pin, by name.
            # 3. The index was also the only guard against two submissions racing past the pre-check in
            #    `atomic()` at the same instant, since the check does not lock the rows it reads. Dev is
            #    SQLite (one writer) and the two doors that matter are per-participant, so this is noted
            #    rather than answered.
        ]

    def __str__(self):
        return f"{self.get_kind_display()} @ {self.tile} — {self.participant.display_name}"

    @property
    def is_open(self) -> bool:
        return self.state == self.STATE_PROPOSED

    @property
    def is_chart(self) -> bool:
        return self.kind == self.KIND_CHART

    @property
    def is_evidence(self) -> bool:
        return self.kind == self.KIND_EVIDENCE

    @property
    def is_suggestion(self) -> bool:
        return self.kind == self.KIND_SUGGESTION

    @property
    def is_selection(self) -> bool:
        """A chart that picks a library challenge, rather than writing one (D29)."""
        return self.is_chart and self.challenge_item_id is not None


class HexSubmissionRating(models.Model):
    """One participant's advisory view of a charted node's tier (D30).

    A rating decides nothing yet — Q31 is open, and Q15/Q16 are what will make it mean something.
    It is *about the tier* on purpose: "the community determines it was really Orange" is the only
    claim either of those questions can ever charge for, so a rating records the tier a rater thinks
    the node should be, not a bare agree/disagree that would have to be thrown away later.

    One per participant per submission (a rater changing their mind edits their row), and nobody may
    rate a chart they wrote.
    """

    submission = models.ForeignKey(
        HexTileSubmission, on_delete=models.CASCADE, related_name="ratings"
    )
    participant = models.ForeignKey(
        HexParticipant, on_delete=models.CASCADE, related_name="submission_ratings"
    )
    # The tier the rater thinks this node is: CONTENT_BANDS, enforced at the service boundary.
    tier = models.PositiveSmallIntegerField()
    note = models.CharField(max_length=200, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = [["submission", "participant"]]
        ordering = ["created_at"]

    def __str__(self):
        return f"{self.participant.display_name} rates {self.submission_id} at {self.tier}"
