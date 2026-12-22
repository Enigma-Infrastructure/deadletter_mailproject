from django.urls import path

from . import views
from . import bucket_views
from . import lifepath_views as lp_views
from . import hex_views

app_name = "spacemarches"

urlpatterns = [
    # Public routes
    path("about/", views.about_page, name="about"),
    path("", views.portal, name="portal"),
    path("archives/", views.archive_list, name="archive_list"),
    path("archives/<slug:slug>/", views.archive_detail, name="archive_detail"),
    path("compendium/", views.compendium_list, name="compendium_list"),
    path("compendium/<str:entry_id>/", views.compendium_detail, name="compendium_detail"),
    path(
        "compendium/<str:entry_id>/erratum/",
        views.compendium_entry_erratum,
        name="compendium_entry_erratum",
    ),
    path("packs/", views.design_pack_list, name="design_pack_list"),
    path(
        "packs/ep2-import-template.csv",
        views.ep2_csv_template,
        name="ep2_csv_template",
    ),
    path("packs/<slug:slug>/", views.design_pack_detail, name="design_pack_detail"),
    path("packs/<slug:slug>/export/", views.design_pack_export, name="design_pack_export"),
    path("forums/", views.forum_list, name="forum_list"),
    path("forums/new/", views.forum_new, name="forum_new"),
    path("forums/<slug:slug>/", views.forum_detail, name="forum_detail"),
    path("forums/<slug:slug>/reply/", views.forum_reply, name="forum_reply"),
    # Public MeshNet / Point-Buy v2 character generator (anonymous export + optional cloud save CTA)
    path("meshnet/", views.generator, name="meshnet"),
    path("generator/", views.generator, name="generator"),
    # Legacy authenticated shell alias & cloud sync
    path("terminal/", views.terminal, name="terminal"),
    path("api/sync/", views.api_sync, name="api_sync"),
    path("characters/", views.character_roster, name="character_roster"),
    path("characters/<int:pk>/export/", views.character_export, name="character_export"),
    path("characters/<int:pk>/link/", views.character_link_dossier, name="character_link_dossier"),
    path("characters/<int:pk>/sync-profile/", views.character_sync_profile, name="character_sync_profile"),
    path("characters/<int:pk>/delete/", views.character_delete, name="character_delete"),
    path("characters/<int:pk>/notes/", views.character_notes, name="character_notes"),
    path("characters/<int:pk>/complete/", views.character_complete, name="character_complete"),
    path("characters/<int:pk>/public/", views.character_public_toggle, name="character_public_toggle"),
    path("characters/<int:pk>/protection/", views.character_protection, name="character_protection"),
    path("api/ep2/", views.api_ep2_entries, name="api_ep2_data"),
    path("api/ep2/meta/", views.api_ep2_meta, name="api_ep2_meta"),
    path("api/ep2/<str:entry_id>/", views.api_ep2_entries, name="api_ep2_entry"),
    path("api/packs/", views.api_design_packs, name="api_design_packs"),
    path("api/packs/<slug:slug>/", views.api_design_pack_detail, name="api_design_pack_detail"),
    path("api/meshnet/packs/", views.api_meshnet_packs, name="api_meshnet_packs"),
    path("api/characters/", views.api_characters, name="api_characters"),
    # SCP-style dossier bucket: clearance-filtered JSON (sealed blocks are stripped server-side)
    path("api/dossier/<int:pk>/bucket/", views.api_dossier_bucket, name="api_dossier_bucket"),
    path(
        "api/characters/<int:pk>/secret-overlays/",
        views.api_character_secret_overlays,
        name="api_character_secret_overlays",
    ),
    # The single authorized payload an embedded MeshNet sheet may read.
    path("api/characters/<int:pk>/sheet/", views.api_character_sheet, name="api_character_sheet"),
    path("api/characters/<int:pk>/", views.api_character_detail, name="api_character_detail"),
    path("api/characters/<int:pk>/link-dossier/", views.api_character_link_dossier, name="api_character_link_dossier"),
    # Authenticated character dossiers & Discord linking
    path("dossier/", views.dossier_list, name="dossier_list"),
    path("dossier/discord-link/", views.generate_discord_code, name="generate_discord_code"),
    # The character's holding cell: identity, governance, and the exploration menu.
    path("dossier/id/<int:pk>/", views.dossier_hub_by_id, name="dossier_hub_by_id"),
    path("dossier/id/<int:pk>/questionnaire/", views.dossier_detail_by_id, name="dossier_detail_by_id"),
    path(
        "dossier/id/<int:pk>/census/<int:census_pk>/",
        views.dossier_census_by_id,
        name="dossier_census_by_id",
    ),
    path(
        "dossier/id/<int:pk>/sheet/<int:sheet_pk>/",
        views.dossier_sheet_embed_by_id,
        name="dossier_sheet_embed_by_id",
    ),
    path("dossier/id/<int:pk>/answer/", views.dossier_answer_by_id, name="dossier_answer_by_id"),
    path("dossier/id/<int:pk>/export/", views.dossier_export_by_id, name="dossier_export_by_id"),
    path(
        "dossier/id/<int:pk>/toggle-sensitive/",
        views.dossier_toggle_sensitive_by_id,
        name="dossier_toggle_sensitive_by_id",
    ),
    path("dossier/id/<int:pk>/reassign/", views.dossier_reassign_by_id, name="dossier_reassign_by_id"),
    path("dossier/<slug:slug>/", views.dossier_hub, name="dossier_hub"),
    path("dossier/<slug:slug>/questionnaire/", views.dossier_detail, name="dossier_detail"),
    path(
        "dossier/<slug:slug>/census/<int:census_pk>/",
        views.dossier_census,
        name="dossier_census",
    ),
    path(
        "dossier/<slug:slug>/sheet/<int:sheet_pk>/",
        views.dossier_sheet_embed,
        name="dossier_sheet_embed",
    ),
    path(
        "dossier/<slug:slug>/sheet/<int:sheet_pk>/line/add/",
        views.dossier_sheet_line_add,
        name="dossier_sheet_line_add",
    ),
    path(
        "dossier/<slug:slug>/sheet/<int:sheet_pk>/template/apply/",
        views.dossier_sheet_apply_template,
        name="dossier_sheet_apply_template",
    ),
    path(
        "dossier/<slug:slug>/sheet/<int:sheet_pk>/lines/",
        views.dossier_sheet_lines,
        name="dossier_sheet_lines",
    ),
    path(
        "dossier/<slug:slug>/sheet/<int:sheet_pk>/line/<int:line_id>/points/",
        views.dossier_sheet_line_points,
        name="dossier_sheet_line_points",
    ),
    path(
        "dossier/<slug:slug>/sheet/<int:sheet_pk>/line/<int:line_id>/upgrade/",
        views.dossier_sheet_line_upgrade,
        name="dossier_sheet_line_upgrade",
    ),
    path(
        "dossier/<slug:slug>/sheet/<int:sheet_pk>/line/<int:line_id>/remove/",
        views.dossier_sheet_line_remove,
        name="dossier_sheet_line_remove",
    ),
    path("dossier/<slug:slug>/relation/add/", views.dossier_relation_add, name="dossier_relation_add"),
    path(
        "dossier/<slug:slug>/relation/<int:relation_pk>/remove/",
        views.dossier_relation_remove,
        name="dossier_relation_remove",
    ),
    path("dossier/<slug:slug>/answer/", views.dossier_answer, name="dossier_answer"),
    path("dossier/<slug:slug>/export/", views.dossier_export, name="dossier_export"),
    path("dossier/<slug:slug>/toggle-sensitive/", views.dossier_toggle_sensitive, name="dossier_toggle_sensitive"),
    path("dossier/<slug:slug>/protection/", views.dossier_protection, name="dossier_protection"),
    # One node on a dossier's narrative rail, on its own page, with the fork paths it links to.
    path("dossier/<slug:slug>/anchor/<int:pk>/", views.dossier_anchor, name="dossier_anchor"),
    path("dossier/<slug:slug>/review/", views.dossier_review, name="dossier_review"),
    path("dossier/id/<int:pk>/review/", views.dossier_review_by_id, name="dossier_review_by_id"),
    # SCP dossier bucket — owner authoring console (sections, timeline, secret overlays)
    path("dossier/id/<int:pk>/bucket/", bucket_views.dossier_bucket_manage, name="dossier_bucket_manage"),
    path("dossier/id/<int:pk>/bucket/section/", bucket_views.bucket_section_save, name="bucket_section_create"),
    path(
        "dossier/id/<int:pk>/bucket/section/<int:section_pk>/",
        bucket_views.bucket_section_save,
        name="bucket_section_save",
    ),
    path(
        "dossier/id/<int:pk>/bucket/section/<int:section_pk>/delete/",
        bucket_views.bucket_section_delete,
        name="bucket_section_delete",
    ),
    path("dossier/id/<int:pk>/bucket/timeline/", bucket_views.bucket_timeline_save, name="bucket_timeline_create"),
    path(
        "dossier/id/<int:pk>/bucket/timeline/<int:event_pk>/",
        bucket_views.bucket_timeline_save,
        name="bucket_timeline_save",
    ),
    path(
        "dossier/id/<int:pk>/bucket/timeline/<int:event_pk>/delete/",
        bucket_views.bucket_timeline_delete,
        name="bucket_timeline_delete",
    ),
    path("dossier/id/<int:pk>/bucket/overlay/", bucket_views.bucket_overlay_save, name="bucket_overlay_create"),
    path(
        "dossier/id/<int:pk>/bucket/overlay/<int:overlay_pk>/",
        bucket_views.bucket_overlay_save,
        name="bucket_overlay_save",
    ),
    path(
        "dossier/id/<int:pk>/bucket/overlay/<int:overlay_pk>/delete/",
        bucket_views.bucket_overlay_delete,
        name="bucket_overlay_delete",
    ),
    # Guided Eclipse Phase Life-Path character creator (anonymous-allowed)
    path("lifepath/", lp_views.lifepath_index, name="lifepath"),
    path("lifepath/start/", lp_views.lifepath_start, name="lifepath_start"),
    path("lifepath/<int:session_id>/", lp_views.lifepath_wizard, name="lifepath_detail"),
    path("lifepath/<int:session_id>/roll/", lp_views.lifepath_roll, name="lifepath_roll"),
    path("lifepath/<int:session_id>/choice/", lp_views.lifepath_choice, name="lifepath_choice"),
    path("lifepath/<int:session_id>/skip/", lp_views.lifepath_skip, name="lifepath_skip"),
    path("lifepath/<int:session_id>/reroll/", lp_views.lifepath_reroll, name="lifepath_reroll"),
    path("lifepath/<int:session_id>/gear-packs/", lp_views.lifepath_gear_packs, name="lifepath_gear_packs"),
    path("lifepath/<int:session_id>/finalize/", lp_views.lifepath_finalize, name="lifepath_finalize"),
    path("lifepath/<int:session_id>/overflow/", lp_views.lifepath_overflow, name="lifepath_overflow"),
    path("lifepath/<int:session_id>/export/", lp_views.lifepath_export, name="lifepath_export"),
    # Guided Eclipse Phase Census (community questionnaire walkthrough)
    path("census/", views.census_list, name="census_list"),
    path("census/<int:pk>/", views.census_detail, name="census_detail"),
    path("census/<int:pk>/answer/", views.census_answer, name="census_answer"),
    path("census/<int:pk>/settings/", views.census_settings, name="census_settings"),
    path("census/<int:pk>/protection/", views.census_protection, name="census_protection"),
    path("census/<int:pk>/export/", views.census_export, name="census_export"),
    path("character/<int:pk>/review/", views.character_review_by_id, name="character_review_by_id"),
    # One state of one sheet, read by the server out of the document it was stored in.
    path(
        "character/<int:pk>/revision/<int:revision>/",
        views.character_sheet_revision,
        name="character_sheet_revision",
    ),
    # Continue from a state: a new revision holding it, on top of the latest (D74 slice 2b).
    path(
        "character/<int:pk>/revision/<int:revision>/continue/",
        views.character_sheet_continue,
        name="character_sheet_continue",
    ),
    path("situations/", views.situation_list, name="situation_list"),
    path("situation/<int:pk>/", views.situation_detail, name="situation_detail"),
    path("census/<int:pk>/review/", views.census_review, name="census_review"),
    path("census/<int:pk>/delete/", views.census_delete, name="census_delete"),
    # The Mesh App: public hub where a Hex-Bingo board is built and its challenges chosen.
    path("meshapp/", hex_views.mesh_app, name="mesh_app"),
    # Simulspace Hex-Bingo / Goals-Map (dark-HUD canvas + JSON API)
    path("api/hex/mastery/", hex_views.api_hex_mastery, name="api_hex_mastery"),
    path("api/hex/<str:code>/", hex_views.api_hex_session, name="api_hex_session"),
    path("api/hex/<str:code>/claim/", hex_views.api_hex_claim, name="api_hex_claim"),
    path("api/hex/<str:code>/tile/", hex_views.api_hex_tile_update, name="api_hex_tile_update"),
    path("api/hex/<str:code>/update/", hex_views.api_hex_board_update, name="api_hex_board_update"),
    path("api/hex/<str:code>/grid/", hex_views.api_hex_grid, name="api_hex_grid"),
    # Curating a board's content after it exists (D26): the library a curator picks from, and the
    # one write path that places, changes or clears what a node holds.
    path("api/hex/<str:code>/library/", hex_views.api_hex_library, name="api_hex_library"),
    path("api/hex/<str:code>/curate/", hex_views.api_hex_curate, name="api_hex_curate"),
    path("api/hex/<str:code>/stewards/", hex_views.api_hex_stewards, name="api_hex_stewards"),
    path(
        "api/hex/<str:code>/submissions/",
        hex_views.api_hex_submissions,
        name="api_hex_submissions",
    ),
    path("hex/<str:code>/", hex_views.hex_canvas, name="hex_canvas"),
]
