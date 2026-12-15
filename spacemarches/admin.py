from django.contrib import admin

from .models import (
    AgentSaveSlot,
    ArchiveEntry,
    CharacterDossier,
    CharacterSecretOverlay,
    DesignPack,
    DiscordIntakeInvite,
    HexCategory,
    HexChallengeItem,
    DiscordLink,
    DossierSection,
    DossierTimelineEvent,
    EclipsePhaseCensus,
    Ep2Entry,
    FieldAgent,
    ForumPost,
    ForumThread,
    GeneratedCharacter,
    LifepathEntry,
    LifepathSession,
    LifepathTable,
    OperationSession,
    ProtectionAccessLog,
    ReputationGrant,
    Sheet,
    SheetEntry,
    Situation,
    SituationParticipant,
    TestRecord,
)


@admin.register(AgentSaveSlot)
class AgentSaveSlotAdmin(admin.ModelAdmin):
    list_display = ("user", "slot_name", "updated_at")
    search_fields = ("user__username", "slot_name")


@admin.register(GeneratedCharacter)
class GeneratedCharacterAdmin(admin.ModelAdmin):
    list_display = ("character_name", "user", "dossier", "status", "public_view", "protection", "source_system", "updated_at")
    list_filter = ("source_system", "status", "protection")
    search_fields = ("character_name", "external_id", "user__username", "dossier__character_name")


class SituationParticipantInline(admin.TabularInline):
    model = SituationParticipant
    extra = 0
    fields = ("order", "label", "role", "character", "revealed", "created_at")
    readonly_fields = ("created_at",)
    ordering = ("order", "id")
    autocomplete_fields = ("character",)


@admin.register(Situation)
class SituationAdmin(admin.ModelAdmin):
    list_display = ("title", "kind", "status", "parent", "clock_label", "created_by", "created_at")
    list_filter = ("kind", "status")
    search_fields = ("title", "clock_label")
    inlines = [SituationParticipantInline]


@admin.register(SituationParticipant)
class SituationParticipantAdmin(admin.ModelAdmin):
    list_display = ("label", "situation", "character", "role", "order", "created_at")
    list_filter = ("role",)
    search_fields = ("label", "role", "character__character_name", "situation__title")
    autocomplete_fields = ("situation", "character")
    readonly_fields = ("created_at",)


@admin.register(TestRecord)
class TestRecordAdmin(admin.ModelAdmin):
    list_display = (
        "created_at",
        "situation",
        "character",
        "actor_label",
        "test_type",
        "label",
        "roll",
        "target",
        "result",
        "succeeded",
        "rolled_by",
    )
    list_filter = ("test_type", "result", "succeeded")
    search_fields = ("label", "actor_label", "character__character_name", "situation__title")
    date_hierarchy = "created_at"
    # The row is the record of a roll: the numbers and the ruling are the server's arithmetic
    # and are not editable here. A correction is a new roll, not an edit to what happened.
    readonly_fields = (
        "situation",
        "character",
        "actor_label",
        "test_type",
        "sheet_revision",
        "roll",
        "base_points",
        "target",
        "defaulting",
        "result",
        "succeeded",
        "superior_effects",
        "modifier_parts",
        "pools",
        "rolled_by",
        "created_at",
    )

    def has_add_permission(self, request):
        # A test is written by roll_service.roll_and_record or not at all; the admin reads.
        return False


@admin.register(DossierSection)
class DossierSectionAdmin(admin.ModelAdmin):
    list_display = ("title", "dossier", "kind", "clearance_kind", "required_rep_network", "required_rep_value", "order", "is_published")
    list_filter = ("kind", "clearance_kind", "is_published")
    search_fields = ("title", "body", "dossier__character_name")


@admin.register(DossierTimelineEvent)
class DossierTimelineEventAdmin(admin.ModelAdmin):
    list_display = (
        "title",
        "dossier",
        "kind",
        "character",
        "revision",
        "occurred_on",
        "sort_order",
        "clearance_kind",
        "is_published",
    )
    list_filter = ("kind", "clearance_kind", "is_published")
    search_fields = ("title", "body", "dossier__character_name")
    list_select_related = ("dossier", "character")


@admin.register(CharacterSecretOverlay)
class CharacterSecretOverlayAdmin(admin.ModelAdmin):
    list_display = ("label", "character", "dossier", "clearance_kind", "required_rep_network", "required_rep_value")
    list_filter = ("clearance_kind",)
    search_fields = ("label", "note", "character__character_name")


@admin.register(ReputationGrant)
class ReputationGrantAdmin(admin.ModelAdmin):
    list_display = ("user", "network", "points", "reason", "granted_by", "created_at")
    list_filter = ("network",)
    search_fields = ("user__username", "network", "reason")


@admin.register(ProtectionAccessLog)
class ProtectionAccessLogAdmin(admin.ModelAdmin):
    list_display = ("created_at", "target_kind", "target_pk", "owner", "viewer", "protection_type", "note")
    list_filter = ("target_kind", "protection_type")
    search_fields = ("owner__username", "viewer__username", "note")
    readonly_fields = ("created_at",)


@admin.register(OperationSession)
class OperationSessionAdmin(admin.ModelAdmin):
    list_display = ("story_slug", "title", "invite_code", "game_master", "is_public_declassified", "created_at")
    list_filter = ("is_public_declassified",)
    search_fields = ("story_slug", "title", "invite_code")


@admin.register(FieldAgent)
class FieldAgentAdmin(admin.ModelAdmin):
    list_display = ("callsign", "user", "campaign", "clearance_level", "joined_at")
    list_filter = ("clearance_level",)
    search_fields = ("callsign", "user__username")


@admin.register(ArchiveEntry)
class ArchiveEntryAdmin(admin.ModelAdmin):
    list_display = ("title", "slug", "classification_level", "is_public", "author", "created_at")
    list_filter = ("is_public", "classification_level")
    search_fields = ("title", "slug", "body")
    prepopulated_fields = {"slug": ("title",)}


@admin.register(ForumThread)
class ForumThreadAdmin(admin.ModelAdmin):
    list_display = ("title", "slug", "author", "related_archive", "is_public", "created_at")
    list_filter = ("is_public",)
    search_fields = ("title", "slug", "body")
    prepopulated_fields = {"slug": ("title",)}


@admin.register(ForumPost)
class ForumPostAdmin(admin.ModelAdmin):
    list_display = ("thread", "author", "is_public", "created_at")
    list_filter = ("is_public",)
    search_fields = ("body", "thread__title")


@admin.register(DiscordLink)
class DiscordLinkAdmin(admin.ModelAdmin):
    list_display = ("user", "discord_user_id", "active_dossier", "link_code", "linked_at")
    search_fields = ("user__username", "discord_user_id", "link_code", "active_dossier__character_name")


@admin.register(DiscordIntakeInvite)
class DiscordIntakeInviteAdmin(admin.ModelAdmin):
    list_display = ("discord_user_id", "invited_by", "active_dossier", "updated_at")
    search_fields = ("discord_user_id", "invited_by__username", "active_dossier__character_name")


@admin.register(CharacterDossier)
class CharacterDossierAdmin(admin.ModelAdmin):
    list_display = (
        "character_name",
        "user",
        "discord_owner_id",
        "invited_by",
        "narrative_voice",
        "show_sensitive_appendix",
        "updated_at",
    )
    list_filter = ("narrative_voice", "show_sensitive_appendix")
    search_fields = ("character_name", "slug", "user__username", "discord_owner_id")


@admin.register(DesignPack)
class DesignPackAdmin(admin.ModelAdmin):
    list_display = ("name", "slug", "tier", "is_official", "is_storyteller_only", "is_public", "is_active", "owner", "updated_at")
    list_filter = ("tier", "is_official", "is_storyteller_only", "is_public", "is_active")
    search_fields = ("name", "slug", "description", "owner__username")
    prepopulated_fields = {"slug": ("name",)}


@admin.register(Ep2Entry)
class Ep2EntryAdmin(admin.ModelAdmin):
    list_display = ("name", "design_pack", "pack", "category", "is_storyteller_only", "is_custom", "reference")
    list_filter = ("design_pack", "category", "is_storyteller_only", "is_custom", "pack")
    search_fields = ("name", "description", "reference", "entry_id")
    readonly_fields = ("entry_id", "source", "system")
    date_hierarchy = "updated_at"


@admin.register(EclipsePhaseCensus)
class EclipsePhaseCensusAdmin(admin.ModelAdmin):
    list_display = (
        "character_name",
        "user",
        "dossier",
        "character",
        "narrative_voice",
        "public_view",
        "protection",
        "updated_at",
    )
    list_filter = ("narrative_voice", "public_view", "protection", "show_sensitive_appendix")
    search_fields = ("character_name", "slug", "user__username", "dossier__character_name")


class LifepathEntryInline(admin.TabularInline):
    model = LifepathEntry
    extra = 0
    fields = ("roll_min", "roll_max", "sub_roll_min", "sub_roll_max", "code", "title", "next_table_slug", "is_active", "is_custom", "sort_order")
    ordering = ("sort_order", "roll_min", "sub_roll_min", "title")


@admin.register(LifepathTable)
class LifepathTableAdmin(admin.ModelAdmin):
    list_display = ("name", "slug", "step_number", "code", "category", "die_type", "allow_choice", "is_active", "is_custom", "sort_order")
    list_filter = ("step_number", "category", "die_type", "allow_choice", "is_active", "is_custom")
    search_fields = ("name", "slug", "code", "description")
    inlines = [LifepathEntryInline]
    ordering = ("step_number", "sort_order", "name")


@admin.register(LifepathEntry)
class LifepathEntryAdmin(admin.ModelAdmin):
    list_display = ("title", "table", "roll_display", "next_table_slug", "is_active", "is_custom", "sort_order")
    list_filter = ("table__step_number", "table__category", "is_active", "is_custom", "table")
    search_fields = ("title", "summary", "code", "table__name", "table__slug")
    ordering = ("table", "sort_order", "roll_min", "sub_roll_min", "title")


@admin.register(LifepathSession)
class LifepathSessionAdmin(admin.ModelAdmin):
    list_display = ("character_name", "user", "discord_user_id", "status", "current_step", "hardcore_flex", "generated_character", "dossier", "updated_at")
    list_filter = ("status", "current_step", "hardcore_flex")
    search_fields = ("character_name", "discord_user_id", "user__username")
    readonly_fields = ("created_at", "updated_at")


class HexChallengeItemInline(admin.TabularInline):
    model = HexChallengeItem
    extra = 1
    fields = ("slug", "title", "difficulty", "rez_value", "is_active")
    ordering = ("difficulty", "title")
    show_change_link = True


@admin.register(HexCategory)
class HexCategoryAdmin(admin.ModelAdmin):
    list_display = ("icon", "name", "slug", "sort_order", "color_hex")
    search_fields = ("name", "slug", "description")
    prepopulated_fields = {"slug": ("name",)}
    inlines = [HexChallengeItemInline]
    ordering = ("sort_order", "name")


@admin.register(HexChallengeItem)
class HexChallengeItemAdmin(admin.ModelAdmin):
    list_display = ("title", "category", "slug", "difficulty", "rez_value", "is_active")
    list_filter = ("category", "difficulty", "is_active")
    search_fields = ("title", "slug", "description_md", "category__name")
    list_select_related = ("category",)
    list_editable = ("difficulty", "rez_value", "is_active")
    prepopulated_fields = {"slug": ("title",)}
    autocomplete_fields = ("ep2_entry",)
    ordering = ("category__sort_order", "category__name", "difficulty", "title")


class SheetEntryInline(admin.TabularInline):
    """A sheet's lines. The rows **are** the record (D72): editing one edits the sheet.

    Neither of the two other places that hold sheet data is a second copy of this. `Sheet.remainder`
    keeps the blocks the rows do not carry, and the character's `raw_data` is the document the first
    save froze as insurance -- so it does not follow an edit made here, deliberately, and that is why
    this page says so. `manage.py check_sheet_rows` reports a row set whose document no longer reads
    back the same way.
    """

    model = SheetEntry
    extra = 0
    fields = ("kind", "reference", "entry", "payload", "points", "source", "provenance")
    readonly_fields = ("provenance",)
    ordering = ("id",)
    show_change_link = True


@admin.register(Sheet)
class SheetAdmin(admin.ModelAdmin):
    list_display = ("id", "dossier", "character", "source", "revision", "lines", "updated_at")
    list_filter = ("source",)
    search_fields = ("dossier__character_name", "dossier__slug", "character__character_name")
    readonly_fields = ("created_at", "updated_at")
    inlines = [SheetEntryInline]

    @admin.display(description="lines")
    def lines(self, sheet):
        return sheet.entries.count()


@admin.register(SheetEntry)
class SheetEntryAdmin(admin.ModelAdmin):
    list_display = ("id", "sheet", "kind", "reference", "entry", "points", "source")
    list_filter = ("kind", "source")
    search_fields = ("reference", "sheet__dossier__character_name")
    readonly_fields = ("created_at", "updated_at")
