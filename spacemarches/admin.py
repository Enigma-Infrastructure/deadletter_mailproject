from django.contrib import admin

from .models import (
    AgentSaveSlot,
    ArchiveEntry,
    CharacterDossier,
    CharacterSecretOverlay,
    DesignPack,
    DiscordIntakeInvite,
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


@admin.register(DossierSection)
class DossierSectionAdmin(admin.ModelAdmin):
    list_display = ("title", "dossier", "kind", "clearance_kind", "required_rep_network", "required_rep_value", "order", "is_published")
    list_filter = ("kind", "clearance_kind", "is_published")
    search_fields = ("title", "body", "dossier__character_name")


@admin.register(DossierTimelineEvent)
class DossierTimelineEventAdmin(admin.ModelAdmin):
    list_display = ("title", "dossier", "kind", "occurred_on", "sort_order", "clearance_kind", "is_published")
    list_filter = ("kind", "clearance_kind", "is_published")
    search_fields = ("title", "body", "dossier__character_name")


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
