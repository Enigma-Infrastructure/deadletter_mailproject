from io import StringIO
import random
from unittest.mock import AsyncMock, MagicMock, PropertyMock, patch

from asgiref.sync import async_to_sync
import discord
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase, override_settings

from spacemarches.management.commands.run_discord_bot import (
    CharacterSelect,
    CreateDossierButton,
    CreateDossierModal,
    DebriefQuestionButton,
    DossierAnswerModal,
    DossierEditButton,
    DossierQuestionSelect,
    LaunchIntakeButton,
    OnboardingInviteView,
    SendTargetIntakeButton,
    _claim_interaction,
    build_bot,
    handle_debrief_command,
    handle_dossier_command,
    handle_dossier_create_command,
    handle_dossier_list_command,
    handle_dossier_open_command,
    handle_dossier_swap_command,
    handle_dice_command,
    handle_intake_command,
    handle_link_command,
    handle_persistent_component_interaction,
)
from spacemarches.models import (
    CharacterDossier,
    DiscordIntakeInvite,
    DiscordLink,
    GeneratedCharacter,
    TestRecord,
)
from spacemarches.questionnaire import get_question
from spacemarches.services import dice_roller
from spacemarches.services.character_sync_service import save_generated_character
from spacemarches.services.dossier_service import generate_discord_link_code, save_dossier_answer
from spacemarches.test_roll_ui import NUMBERED

User = get_user_model()


def _mock_interaction(discord_user_id: str, *, channel=None):
    interaction = MagicMock()
    interaction.user = MagicMock()
    interaction.user.id = discord_user_id
    interaction.user.display_name = "TestAgent"
    interaction.channel = channel
    interaction.response = MagicMock()
    interaction.response.send_message = AsyncMock()
    interaction.response.edit_message = AsyncMock()
    interaction.response.send_modal = AsyncMock()
    return interaction


def _mock_member_interaction(
    discord_user_id: str,
    *,
    manage_guild: bool = False,
    role_names: list[str] | None = None,
    display_name: str = "MemberAgent",
    channel=None,
):
    interaction = _mock_interaction(discord_user_id, channel=channel)
    member = MagicMock(spec=discord.Member)
    member.id = discord_user_id
    member.display_name = display_name
    member.mention = f"<@{discord_user_id}>"
    member.guild_permissions = discord.Permissions(manage_guild=manage_guild)
    roles = []
    for rname in role_names or []:
        role = MagicMock()
        role.name = rname
        roles.append(role)
    member.roles = roles
    member.send = AsyncMock()
    interaction.user = member
    return interaction


class DiscordBotTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="discord-player")
        self.dossier = CharacterDossier.objects.create(
            user=self.user,
            character_name="Echo Seven",
            slug="echo-seven",
        )

    def test_management_command_help_runs(self):
        out = StringIO()
        with self.assertRaises(SystemExit) as ctx:
            call_command("run_discord_bot", "--help", stdout=out)
        self.assertEqual(ctx.exception.code, 0)

    def test_build_bot_registers_dossier_group_and_intake(self):
        client = build_bot()
        cmd_names = {cmd.name for cmd in client.tree.get_commands()}
        self.assertIn("link", cmd_names)
        self.assertIn("dossier", cmd_names)
        self.assertIn("intake", cmd_names)
        self.assertIn("debrief", cmd_names)

        dossier_group = next(cmd for cmd in client.tree.get_commands() if cmd.name == "dossier")
        sub_names = {sub.name for sub in dossier_group.commands}
        self.assertEqual(sub_names, {"open", "swap", "list", "create"})

        intake_cmd = next(cmd for cmd in client.tree.get_commands() if cmd.name == "intake")
        cat_param = next(p for p in intake_cmd.parameters if p.name == "category")
        self.assertGreaterEqual(len(cat_param.choices), 20)
        self.assertIn("Campaign Hooks", [c.value for c in cat_param.choices])

    def test_slash_link_and_intake_and_modal_save(self):
        code = generate_discord_link_code(self.user)
        interaction = _mock_interaction("555000111")

        async_to_sync(handle_link_command)(interaction, code)
        interaction.response.send_message.assert_awaited_once()
        self.assertTrue(interaction.response.send_message.call_args.kwargs.get("ephemeral"))

        link = DiscordLink.objects.get(user=self.user)
        self.assertEqual(link.discord_user_id, "555000111")

        # Seed an answer on web, then test /intake (and /dossier alias) published embed + view
        save_dossier_answer(
            self.dossier,
            "15a",
            "Investigating Pandora Gate 4",
            entry_kind="character_creation",
            stardate_era="pre_fall",
            source="web",
        )
        dossier_interaction = _mock_interaction("555000111")
        async_to_sync(handle_dossier_command)(dossier_interaction, category="Campaign Hooks")
        dossier_interaction.response.send_message.assert_awaited_once()
        kwargs = dossier_interaction.response.send_message.call_args.kwargs
        self.assertFalse(kwargs.get("ephemeral"))
        self.assertIn("Echo Seven", kwargs["embed"].title)

        # Simulate submitting a Discord Modal edit with a Post-Fall Sol-date
        async def _submit_modal():
            q = get_question("15a")
            modal = DossierAnswerModal(
                dossier_id=self.dossier.pk,
                question=q,
                current_answer="Investigating Pandora Gate 4",
                sol_date="3.750",
            )
            modal.stardate_input._value = "3.750"
            modal.answer_input._value = "Gate 4 was sabotaged from inside."
            modal_interaction = _mock_interaction("555000111")
            await modal.on_submit(modal_interaction)
            modal_interaction.response.send_message.assert_awaited_once()
            self.assertTrue(modal_interaction.response.send_message.call_args.kwargs.get("ephemeral"))

        async_to_sync(_submit_modal)()
        self.dossier.refresh_from_db()
        entry = self.dossier.responses["15a"]
        self.assertEqual(entry["answer"], "Gate 4 was sabotaged from inside.")
        self.assertEqual(entry["source"], "discord")
        self.assertEqual(entry["version_label"], "Sol 3.750_v1")
        self.assertEqual(len(entry["revisions"]), 1)

        # Verify select formatting avoids collapsing [ ] and renders full unclipped prompt on selection
        async def _select_and_open_modal():
            q_long = get_question("1")
            view = kwargs["view"]
            select = next(item for item in view.children if isinstance(item, DossierQuestionSelect))
            for opt in select.options:
                self.assertNotIn("[ ]", opt.label)
                self.assertRegex(opt.label, r"^(?:✓|○) \[[^\]]+\] ")

            q1_select = DossierQuestionSelect(dossier=self.dossier, questions=[q_long])
            select_interaction = _mock_interaction("555000111")
            with patch.object(DossierQuestionSelect, "values", new_callable=PropertyMock, return_value=["1"]):
                await q1_select.callback(select_interaction)
            select_interaction.response.edit_message.assert_awaited_once()
            edit_kwargs = select_interaction.response.edit_message.call_args.kwargs
            self.assertIn(q_long["prompt"], edit_kwargs["embed"].description)
            self.assertIn(q_long["lore_text"], edit_kwargs["embed"].description)

            edit_btn = next(item for item in edit_kwargs["view"].children if isinstance(item, DossierEditButton))
            btn_interaction = _mock_interaction("555000111")
            await edit_btn.callback(btn_interaction)
            btn_interaction.response.send_modal.assert_awaited_once()
            opened_modal = btn_interaction.response.send_modal.call_args.args[0]
            self.assertEqual(opened_modal.answer_input.label, "Response for [1]")

        async_to_sync(_select_and_open_modal)()

    def test_dossier_create_swap_list_open_and_intake_flow(self):
        DiscordLink.objects.create(user=self.user, discord_user_id="666000222")

        # 1. /dossier create opens CreateDossierModal and creates + activates second character
        create_interaction = _mock_interaction("666000222")
        async_to_sync(handle_dossier_create_command)(create_interaction)
        create_interaction.response.send_modal.assert_awaited_once()

        async def _create_second_character():
            modal = CreateDossierModal()
            modal.character_name_input._value = "Dr. Elena Vance"
            modal.narrative_voice_input._value = "omniscient"
            submit_interaction = _mock_interaction("666000222")
            await modal.on_submit(submit_interaction)
            submit_interaction.response.send_message.assert_awaited_once()
            kwargs = submit_interaction.response.send_message.call_args.kwargs
            self.assertFalse(kwargs.get("ephemeral"))
            self.assertIn("Dr. Elena Vance", kwargs["embed"].title)

        async_to_sync(_create_second_character)()
        vance = CharacterDossier.objects.get(user=self.user, slug="dr-elena-vance")
        self.assertEqual(vance.narrative_voice, CharacterDossier.VOICE_OMNISCIENT)
        link = DiscordLink.objects.get(user=self.user)
        self.assertEqual(link.active_dossier_id, vance.pk)

        # 2. /dossier list shows both characters with Vance active
        list_interaction = _mock_interaction("666000222")
        async_to_sync(handle_dossier_list_command)(list_interaction)
        list_kwargs = list_interaction.response.send_message.call_args.kwargs
        self.assertIn("**[ACTIVE]** **Dr. Elena Vance**", list_kwargs["embed"].description)
        self.assertIn("Echo Seven", list_kwargs["embed"].description)

        # 3. /dossier swap switches active character back to Echo Seven
        swap_interaction = _mock_interaction("666000222")
        async_to_sync(handle_dossier_swap_command)(swap_interaction, "echo-seven")
        link.refresh_from_db()
        self.assertEqual(link.active_dossier_id, self.dossier.pk)
        swap_kwargs = swap_interaction.response.send_message.call_args.kwargs
        self.assertIn("Echo Seven", swap_kwargs["embed"].title)

        # 4. Dropdown CharacterSelect swaps back to Dr. Elena Vance in place via edit_message
        async def _dropdown_swap_and_launch_intake():
            open_interaction = _mock_interaction("666000222")
            await handle_dossier_open_command(open_interaction)
            open_kwargs = open_interaction.response.send_message.call_args.kwargs
            char_select = next(item for item in open_kwargs["view"].children if isinstance(item, CharacterSelect))

            sel_interaction = _mock_interaction("666000222")
            with patch.object(CharacterSelect, "values", new_callable=PropertyMock, return_value=[str(vance.pk)]):
                await char_select.callback(sel_interaction)
            sel_interaction.response.edit_message.assert_awaited_once()
            sel_kwargs = sel_interaction.response.edit_message.call_args.kwargs
            self.assertIn("Dr. Elena Vance", sel_kwargs["embed"].title)

            # Launch /intake right from the dossier hub button
            intake_btn = next(item for item in sel_kwargs["view"].children if isinstance(item, LaunchIntakeButton))
            btn_interaction = _mock_interaction("666000222")
            await intake_btn.callback(btn_interaction)
            btn_interaction.response.edit_message.assert_awaited_once()
            intake_kwargs = btn_interaction.response.edit_message.call_args.kwargs
            self.assertIn("Intake: Dr. Elena Vance", intake_kwargs["embed"].title)
            q_select = next(item for item in intake_kwargs["view"].children if isinstance(item, DossierQuestionSelect))
            self.assertEqual(len(q_select.options), 16)  # Default Core-first intake

        async_to_sync(_dropdown_swap_and_launch_intake)()
        link.refresh_from_db()
        self.assertEqual(link.active_dossier_id, vance.pk)

        # 5. /intake when user has 0 dossiers offers CreateDossierButton
        other_user = User.objects.create_user(username="fresh-player")
        DiscordLink.objects.create(user=other_user, discord_user_id="888000333")
        empty_intake = _mock_interaction("888000333")
        async_to_sync(handle_intake_command)(empty_intake)
        empty_kwargs = empty_intake.response.send_message.call_args.kwargs
        self.assertTrue(any(isinstance(c, CreateDossierButton) for c in empty_kwargs["view"].children))

    def test_slash_debrief_dms_player_interactive_buttons(self):
        DiscordLink.objects.create(user=self.user, discord_user_id="777888999")
        gm_interaction = _mock_interaction("999000111")
        member = MagicMock()
        member.id = "777888999"
        member.display_name = "EchoPlayer"
        member.send = AsyncMock()

        async_to_sync(handle_debrief_command)(
            gm_interaction,
            member=member,
            stardate="5.125",
            question_ids="15a,15b,6.1d",
        )
        member.send.assert_awaited_once()
        dm_kwargs = member.send.call_args.kwargs
        self.assertIn("Sol 5.125", dm_kwargs["embed"].title)
        self.assertEqual(len(dm_kwargs["view"].children), 3)
        gm_interaction.response.send_message.assert_awaited_once()
        self.assertTrue(gm_interaction.response.send_message.call_args.kwargs.get("ephemeral"))

    def test_unlinked_intake_onboarding_dm_channel_fallback_and_claim_on_link(self):
        # 1. Cold unlinked non-ST member is rejected on self /intake, /dossier open, and targeting another member
        cold_interaction = _mock_member_interaction("333444555", manage_guild=False, display_name="NewPlayer")
        async_to_sync(handle_intake_command)(cold_interaction)
        self.assertIn("not linked yet", cold_interaction.response.send_message.call_args.args[0])

        cold_open = _mock_member_interaction("333444555", manage_guild=False, display_name="NewPlayer")
        async_to_sync(handle_dossier_open_command)(cold_open)
        self.assertIn("not linked yet", cold_open.response.send_message.call_args.args[0])

        other_target = MagicMock(spec=discord.Member)
        other_target.id = "999888777"
        other_target.display_name = "Bystander"
        other_target.mention = "<@999888777>"
        other_target.send = AsyncMock()
        cold_target_attempt = _mock_member_interaction("333444555", manage_guild=False)
        async_to_sync(handle_intake_command)(cold_target_attempt, member=other_target)
        self.assertIn("Only linked users or Storytellers/Admins", cold_target_attempt.response.send_message.call_args.args[0])
        other_target.send.assert_not_called()

        # 2. ST member (even without website DiscordLink) prompts unlinked NewPlayer via /intake member:@NewPlayer
        st_interaction = _mock_member_interaction("111222333", role_names=["Storyteller"], display_name="GM-Ari")
        new_player = MagicMock(spec=discord.Member)
        new_player.id = "333444555"
        new_player.display_name = "NewPlayer"
        new_player.mention = "<@333444555>"
        new_player.send = AsyncMock()

        async_to_sync(handle_intake_command)(st_interaction, member=new_player)
        new_player.send.assert_awaited_once()
        invite = DiscordIntakeInvite.objects.get(discord_user_id="333444555")
        self.assertIsNotNone(invite)

        dm_kwargs = new_player.send.call_args.kwargs
        onboarding_view = dm_kwargs["view"]
        self.assertIsInstance(onboarding_view, OnboardingInviteView)

        # Wrong actor clicking the onboarding button is blocked
        bystander_click = _mock_interaction("999888777")
        btn = next(item for item in onboarding_view.children if isinstance(item, CreateDossierButton))
        async_to_sync(btn.callback)(bystander_click)
        self.assertIn("belongs to another player", bystander_click.response.send_message.call_args.args[0])

        # 3. Unlinked NewPlayer clicks Create Character & Start Intake -> creates unclaimed dossier & starts intake
        new_player_click = _mock_member_interaction("333444555", display_name="NewPlayer")
        async_to_sync(btn.callback)(new_player_click)
        new_player_click.response.send_modal.assert_awaited_once()
        opened_modal = new_player_click.response.send_modal.call_args.args[0]
        self.assertIsInstance(opened_modal, CreateDossierModal)
        self.assertTrue(opened_modal.allow_unlinked)
        self.assertTrue(opened_modal.start_intake_on_create)

        async def _submit_new_char():
            opened_modal.character_name_input._value = "Nova Drift"
            opened_modal.narrative_voice_input._value = "first"
            submit_inter = _mock_member_interaction("333444555", display_name="NewPlayer")
            await opened_modal.on_submit(submit_inter)
            submit_inter.response.send_message.assert_awaited_once()
            s_kwargs = submit_inter.response.send_message.call_args.kwargs
            self.assertIn("Created & Starting Intake: Nova Drift", s_kwargs["embed"].title)
            self.assertIn("Unclaimed Onboarding Sheet", s_kwargs["embed"].description)
            q_select = next(item for item in s_kwargs["view"].children if isinstance(item, DossierQuestionSelect))
            self.assertEqual(len(q_select.options), 16)

        async_to_sync(_submit_new_char)()
        unclaimed = CharacterDossier.objects.get(user__isnull=True, discord_owner_id="333444555")

        async def _submit_answer():
            modal = DossierAnswerModal(
                dossier_id=unclaimed.pk,
                question=get_question("1"),
                sol_date="10.000",
            )
            modal.stardate_input._value = "10.000"
            modal.answer_input._value = "Nova Drift // Callsign Relay"
            ans_inter = _mock_member_interaction("333444555", display_name="NewPlayer")
            await modal.on_submit(ans_inter)
            ans_inter.response.send_message.assert_awaited_once()

        async_to_sync(_submit_answer)()

        # 4. Unlinked player can run /dossier list and ST can run /debrief against unclaimed dossier
        list_inter = _mock_member_interaction("333444555", display_name="NewPlayer")
        async_to_sync(handle_dossier_list_command)(list_inter)
        self.assertIn("Unclaimed", list_inter.response.send_message.call_args.kwargs["embed"].description)

        new_player.send.reset_mock()
        async_to_sync(handle_debrief_command)(
            st_interaction,
            member=new_player,
            stardate="10.250",
            question_ids="1",
        )
        new_player.send.assert_awaited_once()
        self.assertIn("Nova Drift", new_player.send.call_args.kwargs["embed"].description)

        # 5. Later, player makes a website account and runs /link <code> -> claims Nova Drift automatically
        late_user = User.objects.create_user(username="late-joiner")
        link_code = generate_discord_link_code(late_user)
        link_inter = _mock_member_interaction("333444555", display_name="NewPlayer")
        async_to_sync(handle_link_command)(link_inter, link_code)
        reply_msg = link_inter.response.send_message.call_args.args[0]
        self.assertIn("Nova Drift", reply_msg)
        self.assertIn("Claimed 1 onboarded character dossier(s)", reply_msg)

        claimed = CharacterDossier.objects.get(character_name="Nova Drift")
        self.assertEqual(claimed.user, late_user)
        self.assertFalse(DiscordIntakeInvite.objects.filter(discord_user_id="333444555").exists())

        # 6. DM Forbidden falls back to channel post when channel.send is async, and explicit delivery='channel' works
        DiscordLink.objects.create(user=self.user, discord_user_id="222111000")
        linked_invoker = _mock_member_interaction("222111000", manage_guild=False, display_name="LinkedFriend")
        channel_mock = MagicMock()
        channel_mock.send = AsyncMock()
        linked_invoker.channel = channel_mock

        closed_dm_target = MagicMock(spec=discord.Member)
        closed_dm_target.id = "444555666"
        closed_dm_target.display_name = "ClosedDMs"
        closed_dm_target.mention = "<@444555666>"
        closed_dm_target.send = AsyncMock(side_effect=discord.Forbidden(MagicMock(), "Cannot send messages"))

        async_to_sync(handle_intake_command)(linked_invoker, member=closed_dm_target)
        channel_mock.send.assert_awaited_once()
        self.assertIn("DMs are closed", channel_mock.send.call_args.kwargs["content"])
        self.assertIn("instead", linked_invoker.response.send_message.call_args.args[0])

    def test_st_creates_named_character_for_target_via_intake_and_dossier_create(self):
        st_inter = _mock_member_interaction("100200300", role_names=["Storyteller"], display_name="ST-Valk")
        target = MagicMock(spec=discord.Member)
        target.id = "900800700"
        target.display_name = "FreshAgent"
        target.mention = "<@900800700>"
        target.send = AsyncMock()

        # 1. /intake member:@FreshAgent character:"Vesper Callsign" initializes the character on FreshAgent
        async_to_sync(handle_intake_command)(
            st_inter,
            member=target,
            character="Vesper Callsign",
        )
        vesper = CharacterDossier.objects.get(
            user__isnull=True,
            discord_owner_id="900800700",
            character_name="Vesper Callsign",
        )
        self.assertFalse(CharacterDossier.objects.filter(discord_owner_id="100200300").exists())
        target.send.assert_awaited_once()
        dm_kwargs = target.send.call_args.kwargs
        self.assertIn("Intake: Vesper Callsign", dm_kwargs["embed"].title)
        self.assertIn("initialized", st_inter.response.send_message.call_args.args[0])

        # 2. Unlinked non-ST cannot /dossier create for another member
        cold_caller = _mock_member_interaction("777666555", manage_guild=False)
        async_to_sync(handle_dossier_create_command)(cold_caller, member=target)
        self.assertIn("Only linked users or Storytellers/Admins", cold_caller.response.send_message.call_args.args[0])

        # 3. ST runs /dossier create member:@FreshAgent -> creates Backup Ego for FreshAgent (not ST)
        create_inter = _mock_member_interaction("100200300", role_names=["Storyteller"], display_name="ST-Valk")
        async_to_sync(handle_dossier_create_command)(create_inter, member=target)
        create_inter.response.send_modal.assert_awaited_once()
        modal = create_inter.response.send_modal.call_args.args[0]
        self.assertEqual(modal.target_discord_user_id, "900800700")

        async def _submit_target_modal():
            modal.character_name_input._value = "Backup Ego"
            modal.narrative_voice_input._value = "omniscient"
            sub_inter = _mock_member_interaction("100200300", role_names=["Storyteller"], display_name="ST-Valk")
            await modal.on_submit(sub_inter)
            sub_inter.response.send_message.assert_awaited_once()
            s_kwargs = sub_inter.response.send_message.call_args.kwargs
            self.assertIn("Initialized for FreshAgent: Backup Ego", s_kwargs["embed"].title)
            send_btn = next(c for c in s_kwargs["view"].children if isinstance(c, SendTargetIntakeButton))
            target.send.reset_mock()
            btn_inter = _mock_member_interaction("100200300", role_names=["Storyteller"], display_name="ST-Valk")
            await send_btn.callback(btn_inter)
            target.send.assert_awaited_once()
            self.assertIn("Intake: Backup Ego", target.send.call_args.kwargs["embed"].title)

        async_to_sync(_submit_target_modal)()
        backup = CharacterDossier.objects.get(
            user__isnull=True,
            discord_owner_id="900800700",
            character_name="Backup Ego",
        )
        self.assertEqual(backup.narrative_voice, CharacterDossier.VOICE_OMNISCIENT)

        # 4. ST runs /dossier list member:@FreshAgent -> sees both Vesper Callsign and Backup Ego
        list_inter = _mock_member_interaction("100200300", role_names=["Storyteller"], display_name="ST-Valk")
        async_to_sync(handle_dossier_list_command)(list_inter, member=target)
        list_embed = list_inter.response.send_message.call_args.kwargs["embed"]
        self.assertIn("FreshAgent's Character Dossiers (2)", list_embed.title)
        self.assertIn(vesper.character_name, list_embed.description)
        self.assertIn(backup.character_name, list_embed.description)

    def test_debrief_channel_fallback_button_guard_and_dossier_open_swap_member(self):
        # 1. ST creates two characters on unclaimed player 901202303
        st_inter = _mock_member_interaction("100200300", role_names=["Storyteller"], display_name="ST-Valk")
        target = MagicMock(spec=discord.Member)
        target.id = "901202303"
        target.display_name = "ClosedAgent"
        target.mention = "<@901202303>"
        target.send = AsyncMock(side_effect=discord.Forbidden(MagicMock(), "DMs disabled"))

        channel_mock = MagicMock()
        channel_mock.send = AsyncMock()
        st_inter.channel = channel_mock

        async_to_sync(handle_intake_command)(st_inter, member=target, character="Alpha Frame")
        # Channel fallback on Forbidden DM should have fired during intake
        channel_mock.send.assert_awaited_once()
        self.assertIn("DMs are closed", channel_mock.send.call_args.kwargs["content"])

        from spacemarches.services.dossier_service import create_character_dossier_for_discord

        beta = create_character_dossier_for_discord(
            "901202303",
            "Beta Frame",
            allow_unlinked=True,
        )

        # 2. Non-ST / unlinked cannot /dossier open or /dossier swap another member
        cold_caller = _mock_member_interaction("777666555", manage_guild=False)
        async_to_sync(handle_dossier_open_command)(cold_caller, member=target)
        self.assertIn("Only linked users or Storytellers/Admins", cold_caller.response.send_message.call_args.args[0])

        cold_swap = _mock_member_interaction("777666555", manage_guild=False)
        async_to_sync(handle_dossier_swap_command)(cold_swap, character="alpha-frame", member=target)
        self.assertIn("Only linked users or Storytellers/Admins", cold_swap.response.send_message.call_args.args[0])

        # 3. ST inspects target's active dossier (Beta Frame) and swaps to Alpha Frame
        open_inter = _mock_member_interaction("100200300", role_names=["Storyteller"], display_name="ST-Valk")
        async_to_sync(handle_dossier_open_command)(open_inter, member=target)
        open_embed = open_inter.response.send_message.call_args.kwargs["embed"]
        self.assertIn("ClosedAgent's Active Dossier: Beta Frame", open_embed.title)

        swap_inter = _mock_member_interaction("100200300", role_names=["Storyteller"], display_name="ST-Valk")
        async_to_sync(handle_dossier_swap_command)(swap_inter, character="alpha-frame", member=target)
        swap_embed = swap_inter.response.send_message.call_args.kwargs["embed"]
        self.assertIn("Swapped ClosedAgent's Active Dossier: Alpha Frame", swap_embed.title)
        invite = DiscordIntakeInvite.objects.get(discord_user_id="901202303")
        self.assertNotEqual(invite.active_dossier_id, beta.pk)

        # 4. /debrief falls back to channel on Forbidden and guards buttons via allowed_user_id
        channel_mock.send.reset_mock()
        debrief_fb = _mock_member_interaction(
            "100200300",
            role_names=["Storyteller"],
            display_name="ST-Valk",
            channel=channel_mock,
        )
        async_to_sync(handle_debrief_command)(
            debrief_fb,
            member=target,
            stardate="10.500",
            question_ids="1",
            character="beta-frame",
        )
        channel_mock.send.assert_awaited_once()
        fb_kwargs = channel_mock.send.call_args.kwargs
        self.assertIn("DMs are closed", fb_kwargs["content"])
        self.assertIn("Beta Frame", fb_kwargs["embed"].description)

        debrief_btn = next(c for c in fb_kwargs["view"].children if isinstance(c, DebriefQuestionButton))
        bystander_click = _mock_member_interaction("999111222")
        async_to_sync(debrief_btn.callback)(bystander_click)
        self.assertIn("belongs to another player", bystander_click.response.send_message.call_args.args[0])

        target_click = _mock_member_interaction("901202303")
        async_to_sync(debrief_btn.callback)(target_click)
        target_click.response.send_modal.assert_awaited_once()

        # 5. Explicit delivery='channel' posts directly without calling member.send
        target.send.reset_mock()
        channel_mock.send.reset_mock()
        debrief_ch = _mock_member_interaction(
            "100200300",
            role_names=["Storyteller"],
            display_name="ST-Valk",
            channel=channel_mock,
        )
        async_to_sync(handle_debrief_command)(
            debrief_ch,
            member=target,
            stardate="10.750",
            question_ids="1",
            delivery="channel",
        )
        target.send.assert_not_called()
        channel_mock.send.assert_awaited_once()
        self.assertIn("requested a Post-Action Report", channel_mock.send.call_args.kwargs["content"])

    def test_persistent_views_timeout_none_and_post_restart_custom_id_recovery(self):
        DiscordLink.objects.create(user=self.user, discord_user_id="123123123")
        second = CharacterDossier.objects.create(
            user=self.user,
            character_name="Backup Mirror",
            slug="backup-mirror",
        )

        # 1. Verify all intake, debrief, archive, and onboarding views never expire (timeout=None)
        st_inter = _mock_member_interaction("100200300", role_names=["Storyteller"], display_name="ST-Valk")
        unlinked = MagicMock(spec=discord.Member)
        unlinked.id = "987987987"
        unlinked.display_name = "LateResponder"
        unlinked.mention = "<@987987987>"
        unlinked.send = AsyncMock()

        async_to_sync(handle_intake_command)(st_inter, member=unlinked, category="Campaign Hooks")
        onboard_view = unlinked.send.call_args.kwargs["view"]
        self.assertIsNone(onboard_view.timeout)
        onboard_btn = next(c for c in onboard_view.children if isinstance(c, CreateDossierButton))
        onboard_cid = onboard_btn.custom_id
        self.assertTrue(onboard_cid.startswith("sm:new:"))

        # 2. Simulate bot restart (dispatch purely via stateless custom_id without the View object)
        late_click = _mock_member_interaction("987987987", display_name="LateResponder")
        handled = async_to_sync(handle_persistent_component_interaction)(
            late_click,
            custom_id=onboard_cid,
            data={"custom_id": onboard_cid},
        )
        self.assertTrue(handled)
        late_click.response.send_modal.assert_awaited_once()
        reconstructed_modal = late_click.response.send_modal.call_args.args[0]
        self.assertIsInstance(reconstructed_modal, CreateDossierModal)
        self.assertEqual(reconstructed_modal.category, "Campaign Hooks")
        self.assertIsNone(reconstructed_modal.timeout)

        # 3. Simulate /intake & /debrief sent to linked user, followed by post-restart dropdown/edit/debrief
        linked_target = MagicMock(spec=discord.Member)
        linked_target.id = "123123123"
        linked_target.display_name = "EchoUser"
        linked_target.mention = "<@123123123>"
        linked_target.send = AsyncMock()

        st_inter2 = _mock_member_interaction("100200300", role_names=["Storyteller"], display_name="ST-Valk")
        async_to_sync(handle_intake_command)(st_inter2, member=linked_target, category="Campaign Hooks")
        intake_view = linked_target.send.call_args.kwargs["view"]
        self.assertIsNone(intake_view.timeout)
        q_select = next(c for c in intake_view.children if isinstance(c, DossierQuestionSelect))
        qsel_cid = q_select.custom_id

        # Wrong actor clicking old message after restart is still blocked
        bystander_sel = _mock_member_interaction("555666777")
        async_to_sync(handle_persistent_component_interaction)(
            bystander_sel,
            custom_id=qsel_cid,
            data={"custom_id": qsel_cid, "values": ["15a"]},
        )
        self.assertIn("belongs to another player", bystander_sel.response.send_message.call_args.args[0])

        # Target selects question [15a] hours later -> edits message with persistent Answer / Edit button
        target_sel = _mock_member_interaction("123123123")
        async_to_sync(handle_persistent_component_interaction)(
            target_sel,
            custom_id=qsel_cid,
            data={"custom_id": qsel_cid, "values": ["15a"]},
        )
        target_sel.response.edit_message.assert_awaited_once()
        updated_view = target_sel.response.edit_message.call_args.kwargs["view"]
        self.assertIsNone(updated_view.timeout)
        edit_btn = next(c for c in updated_view.children if isinstance(c, DossierEditButton))

        # Target clicks Answer / Edit [15a] -> opens DossierAnswerModal
        target_edit = _mock_member_interaction("123123123")
        async_to_sync(handle_persistent_component_interaction)(
            target_edit,
            custom_id=edit_btn.custom_id,
            data={"custom_id": edit_btn.custom_id},
        )
        target_edit.response.send_modal.assert_awaited_once()

        # Debrief view timeout=None + post-restart click recovers Sol-date and opens modal
        linked_target.send.reset_mock()
        st_inter3 = _mock_member_interaction("100200300", role_names=["Storyteller"], display_name="ST-Valk")
        async_to_sync(handle_debrief_command)(
            st_inter3,
            member=linked_target,
            stardate="7.250",
            question_ids="1",
            character="backup-mirror",
        )
        debrief_view = linked_target.send.call_args.kwargs["view"]
        self.assertIsNone(debrief_view.timeout)
        debrief_btn = next(c for c in debrief_view.children if isinstance(c, DebriefQuestionButton))

        debrief_click = _mock_member_interaction("123123123")
        async_to_sync(handle_persistent_component_interaction)(
            debrief_click,
            custom_id=debrief_btn.custom_id,
            data={"custom_id": debrief_btn.custom_id},
        )
        debrief_click.response.send_modal.assert_awaited_once()
        debrief_modal = debrief_click.response.send_modal.call_args.args[0]
        self.assertEqual(debrief_modal.dossier_id, second.pk)
        self.assertEqual(debrief_modal.stardate_input.default, "Sol 7.250")

        # Live interaction_check claims interaction.id so on_interaction never double-handles
        live_inter = _mock_member_interaction("123123123")
        live_inter.id = 42424242
        self.assertTrue(async_to_sync(onboard_view.interaction_check)(live_inter))
        self.assertFalse(_claim_interaction(42424242))

    def test_target_channel_forum_thread_posting_and_published_vs_ephemeral(self):
        DiscordLink.objects.create(user=self.user, discord_user_id="314159265")
        st_inter = _mock_member_interaction("100200300", role_names=["Storyteller"], display_name="ST-Valk")

        forum_thread = MagicMock(spec=discord.Thread)
        forum_thread.id = 777111222
        forum_thread.name = "echo-seven-sheet"
        forum_thread.mention = "<#777111222>"
        sent_msg = MagicMock()
        sent_msg.jump_url = "https://discord.com/channels/1/777111222/999"
        forum_thread.send = AsyncMock(return_value=sent_msg)

        linked_player = MagicMock(spec=discord.Member)
        linked_player.id = "314159265"
        linked_player.display_name = "ThreadPlayer"
        linked_player.mention = "<@314159265>"
        linked_player.send = AsyncMock()

        unlinked_player = MagicMock(spec=discord.Member)
        unlinked_player.id = "271828182"
        unlinked_player.display_name = "ThreadNewbie"
        unlinked_player.mention = "<@271828182>"
        unlinked_player.send = AsyncMock()

        # 1. /intake member:@ThreadNewbie channel:#forum-thread posts OnboardingInviteView in thread + ephemeral receipt
        async_to_sync(handle_intake_command)(st_inter, member=unlinked_player, target_channel=forum_thread)
        unlinked_player.send.assert_not_called()
        forum_thread.send.assert_awaited_once()
        post_kwargs = forum_thread.send.call_args.kwargs
        self.assertIn("<@271828182>", post_kwargs["content"])
        self.assertIsInstance(post_kwargs["view"], OnboardingInviteView)
        st_inter.response.send_message.assert_awaited_once()
        self.assertTrue(st_inter.response.send_message.call_args.kwargs.get("ephemeral"))
        receipt = st_inter.response.send_message.call_args.args[0]
        self.assertIn("<#777111222>", receipt)
        self.assertIn("https://discord.com/channels/1/777111222/999", receipt)

        # 2. /intake member:@ThreadPlayer channel:#forum-thread posts DossierSelectView in thread
        forum_thread.send.reset_mock()
        st_inter2 = _mock_member_interaction("100200300", role_names=["Storyteller"], display_name="ST-Valk")
        async_to_sync(handle_intake_command)(st_inter2, member=linked_player, target_channel=forum_thread)
        linked_player.send.assert_not_called()
        forum_thread.send.assert_awaited_once()
        self.assertIn("<@314159265>", forum_thread.send.call_args.kwargs["content"])
        self.assertIn("Intake: Echo Seven", forum_thread.send.call_args.kwargs["embed"].title)
        self.assertTrue(st_inter2.response.send_message.call_args.kwargs.get("ephemeral"))

        # 3. /debrief member:@ThreadPlayer channel:#forum-thread posts DebriefPromptView in thread
        forum_thread.send.reset_mock()
        st_inter3 = _mock_member_interaction("100200300", role_names=["Storyteller"], display_name="ST-Valk")
        async_to_sync(handle_debrief_command)(
            st_inter3,
            member=linked_player,
            stardate="11.000",
            question_ids="1",
            target_channel=forum_thread,
        )
        linked_player.send.assert_not_called()
        forum_thread.send.assert_awaited_once()
        deb_kwargs = forum_thread.send.call_args.kwargs
        self.assertIn("<@314159265>", deb_kwargs["content"])
        self.assertIn("Sol 11.000", deb_kwargs["embed"].title)
        self.assertTrue(st_inter3.response.send_message.call_args.kwargs.get("ephemeral"))
        self.assertIn("https://discord.com/channels/1/777111222/999", st_inter3.response.send_message.call_args.args[0])

        # 4. /dossier create member:@ThreadPlayer channel:#forum-thread passes target_channel to SendTargetIntakeButton
        forum_thread.send.reset_mock()
        st_create = _mock_member_interaction("100200300", role_names=["Storyteller"], display_name="ST-Valk")
        async_to_sync(handle_dossier_create_command)(st_create, member=linked_player, target_channel=forum_thread)
        modal = st_create.response.send_modal.call_args.args[0]
        self.assertIs(modal.target_channel, forum_thread)

        async def _submit_and_send_to_thread():
            modal.character_name_input._value = "Thread Runner"
            modal.narrative_voice_input._value = "first"
            sub_inter = _mock_member_interaction("100200300", role_names=["Storyteller"], display_name="ST-Valk")
            await modal.on_submit(sub_inter)
            s_kwargs = sub_inter.response.send_message.call_args.kwargs
            self.assertTrue(s_kwargs.get("ephemeral"))
            send_btn = next(c for c in s_kwargs["view"].children if isinstance(c, SendTargetIntakeButton))
            btn_inter = _mock_member_interaction("100200300", role_names=["Storyteller"], display_name="ST-Valk")
            await send_btn.callback(btn_inter)
            forum_thread.send.assert_awaited_once()
            self.assertIn("<@314159265>", forum_thread.send.call_args.kwargs["content"])
            self.assertIn("Intake: Thread Runner", forum_thread.send.call_args.kwargs["embed"].title)
            self.assertTrue(btn_inter.response.send_message.call_args.kwargs.get("ephemeral"))

        async_to_sync(_submit_and_send_to_thread)()

        # 5. /dossier open & list & swap: self publishes ephemeral=False, with channel posts to thread + ephemeral=True, ST without channel stays ephemeral=True
        self_open = _mock_member_interaction("314159265")
        async_to_sync(handle_dossier_open_command)(self_open)
        self.assertFalse(self_open.response.send_message.call_args.kwargs.get("ephemeral"))

        forum_thread.send.reset_mock()
        self_open_thread = _mock_member_interaction("314159265")
        async_to_sync(handle_dossier_open_command)(self_open_thread, target_channel=forum_thread)
        forum_thread.send.assert_awaited_once()
        self.assertTrue(self_open_thread.response.send_message.call_args.kwargs.get("ephemeral"))

        self_list = _mock_member_interaction("314159265")
        async_to_sync(handle_dossier_list_command)(self_list)
        self.assertFalse(self_list.response.send_message.call_args.kwargs.get("ephemeral"))

        st_inspect = _mock_member_interaction("100200300", role_names=["Storyteller"], display_name="ST-Valk")
        async_to_sync(handle_dossier_list_command)(st_inspect, member=linked_player)
        self.assertTrue(st_inspect.response.send_message.call_args.kwargs.get("ephemeral"))

        # 6. Non-sendable channel fails gracefully with ephemeral=True
        bad_channel = MagicMock()
        bad_channel.send = "not-callable"
        bad_inter = _mock_member_interaction("100200300", role_names=["Storyteller"], display_name="ST-Valk")
        async_to_sync(handle_intake_command)(bad_inter, member=linked_player, target_channel=bad_channel)
        self.assertTrue(bad_inter.response.send_message.call_args.kwargs.get("ephemeral"))
        self.assertIn("does not support text messages", bad_inter.response.send_message.call_args.args[0])

        # 7. Onboarding CreateDossierModal (start_intake_on_create=True) publishes DossierSelectView with ephemeral=False
        async def _submit_onboarding_create():
            onboard_modal = CreateDossierModal(allow_unlinked=True, start_intake_on_create=True)
            onboard_modal.character_name_input._value = "Forum Arrival"
            onboard_modal.narrative_voice_input._value = "first"
            player_inter = _mock_member_interaction("271828182", display_name="ThreadNewbie")
            await onboard_modal.on_submit(player_inter)
            p_kwargs = player_inter.response.send_message.call_args.kwargs
            self.assertFalse(p_kwargs.get("ephemeral"))
            self.assertIn("Created & Starting Intake: Forum Arrival", p_kwargs["embed"].title)

        async_to_sync(_submit_onboarding_create)()






class DiceCommandTests(TestCase):
    """`/dice`: the command's surface, and that it posts rather than stores.

    The dice are the engine's shared `random`, so each test starts from a known seed and can name
    the sentence it expects. The engine's own behaviour is `test_dice_roller.py`; what is pinned
    here is the command -- the options, who sees the answer, and that nothing is written down.
    """

    def setUp(self):
        super().setUp()
        self._random_state = random.getstate()
        random.seed(11)

    def tearDown(self):
        random.setstate(self._random_state)
        super().tearDown()

    def rolled(self, **kwargs):
        interaction = _mock_interaction("555000111")
        async_to_sync(handle_dice_command)(interaction, **kwargs)
        interaction.response.send_message.assert_awaited_once()
        return interaction.response.send_message.call_args

    def test_build_bot_registers_dice_with_its_options(self):
        client = build_bot()
        dice_cmd = next(cmd for cmd in client.tree.get_commands() if cmd.name == "dice")
        params = {param.name: param for param in dice_cmd.parameters}
        self.assertEqual(
            set(params),
            {"dice", "repeat", "advantage", "crit", "target", "source", "private", "secret"},
        )
        self.assertTrue(params["dice"].required)
        for optional in ("repeat", "advantage", "crit", "target", "source", "private", "secret"):
            self.assertFalse(params[optional].required, optional)
        self.assertEqual(
            sorted(choice.value for choice in params["advantage"].choices),
            sorted(dice_roller.ADVANTAGES),
        )
        self.assertEqual(
            sorted(choice.value for choice in params["crit"].choices),
            sorted(dice_roller.CRITS),
        )
        # Revised in place, D120 2026-12-23: the target is text now, because it reads a sum
        # (`45+10`), so Discord's own Range is gone and the bounds live in `parse_target`, which
        # the handler calls. The old pin asserted `min_value`/`max_value` on this parameter.
        self.assertIsNone(getattr(params["target"], "min_value", None))
        self.assertIsNone(getattr(params["target"], "max_value", None))
        self.assertEqual(dice_roller.parse_target("45+10"), 55)
        with self.assertRaises(dice_roller.DiceError):
            dice_roller.parse_target(str(dice_roller.MAX_TARGET + 1))

    def test_the_ep_command_presumes_eclipse_phase(self):
        # Nil's ask, verbatim: "on dice that presumes EP dice would be very nice. ex /epdice
        # instead of /dice + crit: eclipse phase". Presumed means *not offered*: there is no
        # `crit` to get wrong, and the roll defaults to the Eclipse Phase one.
        client = build_bot()
        epdice = next(cmd for cmd in client.tree.get_commands() if cmd.name == "epdice")
        by_name = {param.name: param for param in epdice.parameters}
        self.assertNotIn("crit", by_name)
        self.assertIn("target", by_name)
        self.assertIn("secret", by_name)
        self.assertEqual(by_name["dice"].default, "1d100")
        # And `/dice` keeps all four readings for every other game.
        dice = next(cmd for cmd in client.tree.get_commands() if cmd.name == "dice")
        crit = next(param for param in dice.parameters if param.name == "crit")
        self.assertEqual(
            sorted(choice.value for choice in crit.choices), sorted(dice_roller.CRITS)
        )

    def test_epdice_reads_the_ladder_without_being_asked_for_the_reading(self):
        interaction = _mock_interaction("555000111")
        async_to_sync(handle_dice_command)(
            interaction, dice="1d100", crit=dice_roller.CRIT_EP, target="45+10"
        )
        said = interaction.response.send_message.call_args.args[0]
        self.assertIn("eclipse phase:", said)
        self.assertIn("vs 55", said)

    def test_a_secret_roll_is_answered_to_the_roller_and_copied_to_the_storytellers(self):
        channel = MagicMock()
        channel.send = AsyncMock()
        interaction = _mock_interaction("555000111")
        interaction.client = MagicMock()
        interaction.client.get_channel = MagicMock(return_value=channel)
        with override_settings(DISCORD_ST_CHANNEL_ID="987654321"):
            async_to_sync(handle_dice_command)(
                interaction, dice="1d100", crit=dice_roller.CRIT_EP, target=50, secret=True
            )
        interaction.client.get_channel.assert_called_once_with(987654321)
        channel.send.assert_awaited_once()
        copy = channel.send.call_args.kwargs["content"]
        self.assertIn("secret roll", copy)
        self.assertIn("TestAgent", copy)
        said = interaction.response.send_message.call_args.args[0]
        self.assertNotIn("no Storyteller saw this", said)
        self.assertTrue(interaction.response.send_message.call_args.kwargs["ephemeral"])

    def test_a_secret_roll_with_no_channel_configured_says_so(self):
        # Discord's ephemeral replies are visible to one user, so their half needs a
        # destination -- and a silent copy reads as "the Storytellers have seen this".
        interaction = _mock_interaction("555000111")
        interaction.client = MagicMock()
        interaction.client.get_channel = MagicMock()
        with override_settings(DISCORD_ST_CHANNEL_ID=""):
            async_to_sync(handle_dice_command)(
                interaction, dice="1d100", crit=dice_roller.CRIT_EP, target=50, secret=True
            )
        interaction.client.get_channel.assert_not_called()
        said = interaction.response.send_message.call_args.args[0]
        self.assertIn("no Storyteller saw this", said)
        self.assertIn("DISCORD_ST_CHANNEL_ID", said)
        self.assertTrue(interaction.response.send_message.call_args.kwargs["ephemeral"])

    def test_a_secret_roll_whose_copy_cannot_be_posted_says_so(self):
        channel = MagicMock()
        channel.send = AsyncMock(side_effect=RuntimeError("no permission"))
        interaction = _mock_interaction("555000111")
        interaction.client = MagicMock()
        interaction.client.get_channel = MagicMock(return_value=channel)
        with override_settings(DISCORD_ST_CHANNEL_ID="987654321"):
            async_to_sync(handle_dice_command)(
                interaction, dice="1d100", crit=dice_roller.CRIT_EP, target=50, secret=True
            )
        said = interaction.response.send_message.call_args.args[0]
        self.assertIn("no Storyteller saw this", said)
        self.assertIn("could not be posted", said)

    def test_a_private_roll_is_not_copied_anywhere(self):
        # `private` is the ephemeral half on its own: no channel is touched at all.
        interaction = _mock_interaction("555000111")
        interaction.client = MagicMock()
        interaction.client.get_channel = MagicMock()
        with override_settings(DISCORD_ST_CHANNEL_ID="987654321"):
            async_to_sync(handle_dice_command)(
                interaction, dice="1d100", crit=dice_roller.CRIT_EP, target=50, private=True
            )
        interaction.client.get_channel.assert_not_called()
        self.assertTrue(interaction.response.send_message.call_args.kwargs["ephemeral"])

    def test_the_old_roll_name_is_gone(self):
        # One name for one act: `/dice` replaced `/roll` rather than sitting beside it.
        client = build_bot()
        self.assertEqual([cmd.name for cmd in client.tree.get_commands() if cmd.name == "roll"], [])

    def test_a_roll_is_posted_in_the_channel(self):
        args, kwargs = self.rolled(dice="4d6kh3+2")
        self.assertFalse(kwargs.get("ephemeral"))
        self.assertIn("**TestAgent** rolls:", args[0])
        self.assertIn("4d6kh3 (4, 5, 4, ~~4~~) + 2 = `15`", args[0])

    def test_a_private_roll_answers_only_the_roller(self):
        _args, kwargs = self.rolled(dice="1d20", private=True)
        self.assertTrue(kwargs.get("ephemeral"))

    def test_advantage_reaches_the_engine(self):
        args, _kwargs = self.rolled(dice="1d20+3", advantage=dice_roller.ADVANTAGE_ADVANTAGE)
        self.assertIn("at advantage", args[0])
        self.assertIn("2d20kh1", args[0])

    def test_repeat_reaches_the_engine(self):
        args, _kwargs = self.rolled(dice="1d6", repeat=3)
        self.assertEqual(args[0].count("[1/3]"), 1)
        self.assertEqual(len(args[0].splitlines()), 4)

    def test_a_refused_roll_is_answered_privately_and_says_why(self):
        args, kwargs = self.rolled(dice="2d6!")
        self.assertTrue(kwargs.get("ephemeral"))
        self.assertIn("2d6e6", args[0])

    def test_a_crit_reading_reaches_the_answer(self):
        random.seed(5)
        args, _kwargs = self.rolled(dice="1d20", crit=dice_roller.CRIT_DND)
        self.assertIn("1d20 (**20**) = `20` — critical! (20)", args[0])

    def test_an_eclipse_phase_target_reaches_the_ladder(self):
        random.seed(7)
        args, _kwargs = self.rolled(
            dice="1d100", crit=dice_roller.CRIT_EP, target=50
        )
        self.assertIn("Superior success vs 50 (42)", args[0])

    def test_a_target_without_its_mode_is_refused_before_any_die_is_rolled(self):
        args, kwargs = self.rolled(dice="1d20", crit=dice_roller.CRIT_DND, target=50)
        self.assertTrue(kwargs.get("ephemeral"))
        self.assertIn("`target` only means something with `crit:ep`", args[0])

    def test_advantage_that_could_not_apply_is_refused_rather_than_ignored(self):
        args, kwargs = self.rolled(
            dice="4d6kh3", advantage=dice_roller.ADVANTAGE_ADVANTAGE
        )
        self.assertTrue(kwargs.get("ephemeral"))
        self.assertIn("`advantage` would not change `4d6kh3`", args[0])

    def test_the_default_is_a_public_dice_roll_of_a_single_expression(self):
        # The whole point of the slice: `/dice 2d6` with nothing else shows the table the dice.
        args, kwargs = self.rolled(dice="2d6")
        self.assertFalse(kwargs.get("ephemeral"))
        self.assertEqual(len(args[0].splitlines()), 2)

    def test_rolling_stores_nothing(self):
        # A reading is a reading: `crit`/`target` consult the rules and still write nothing, which
        # is what keeps `roll_service` the only path that writes a `TestRecord`.
        interaction = _mock_interaction("555000111")
        with self.assertNumQueries(0):
            async_to_sync(handle_dice_command)(interaction, dice="8d6", repeat=3)
            async_to_sync(handle_dice_command)(
                interaction, dice="1d100", crit=dice_roller.CRIT_EP, target=50
            )
        self.assertEqual(TestRecord.objects.count(), 0)


class DiceSourceTests(TestCase):
    """`/dice source:` reads the caller's own sheet -- the play layer's selector, in a channel.

    The command never resolves a name itself: `_resolve_dice_source_async` goes through
    `sheet_stat_service.option_for`, the same function the situation roller calls, so `infosec` in
    a channel and `Infosec` on a situation page are one question asked of one reader and the
    number that comes back is the sheet's. Every refusal here is ephemeral, hands back what the
    reader typed, and writes nothing: a channel roll is still not a `TestRecord`.
    """

    def setUp(self):
        super().setUp()
        self._random_state = random.getstate()
        random.seed(11)
        self.user = User.objects.create_user(username="sheet-holder")
        self.dossier = CharacterDossier.objects.create(
            user=self.user, character_name="Echo Seven", slug="echo-seven"
        )
        DiscordLink.objects.create(user=self.user, discord_user_id="555000111")
        # The numbered sheet the web roller's tests use: one shape, two surfaces.
        self.character, _created = save_generated_character(
            self.user,
            character_name="Echo Seven",
            source_system=GeneratedCharacter.SOURCE_LIFE_PATH,
            dossier_id=self.dossier.pk,
            raw_data=NUMBERED,
        )

    def tearDown(self):
        random.setstate(self._random_state)
        super().tearDown()

    def rolled(self, discord_user_id="555000111", **kwargs):
        interaction = _mock_interaction(discord_user_id)
        async_to_sync(handle_dice_command)(interaction, **kwargs)
        interaction.response.send_message.assert_awaited_once()
        return interaction.response.send_message.call_args

    def test_a_source_is_resolved_from_the_sheet_and_named_in_the_answer(self):
        # Typed lowercase; the answer says the sheet's own word for the thing it read.
        args, kwargs = self.rolled(
            dice="1d100", crit=dice_roller.CRIT_EP, source="infosec"
        )
        self.assertIn("vs Infosec (62)", args[0])
        self.assertFalse(kwargs.get("ephemeral"))  # the dice still land in front of everyone
        self.assertEqual(TestRecord.objects.count(), 0)

    def test_the_same_seed_rolls_the_same_dice_with_or_without_a_source(self):
        # A source only changes the sentence: two callers of the same expression must not diverge.
        random.seed(11)
        with_source, _ = self.rolled(
            dice="1d100", crit=dice_roller.CRIT_EP, source="Infosec"
        )
        random.seed(11)
        with_target, _ = self.rolled(
            dice="1d100", crit=dice_roller.CRIT_EP, target=62
        )
        self.assertEqual(
            with_source[0].replace("vs Infosec (62)", "vs 62"), with_target[0]
        )

    def test_a_source_and_a_target_together_are_refused(self):
        # Refused in the service's words, before the sheet is even looked at.
        args, kwargs = self.rolled(
            dice="1d100",
            crit=dice_roller.CRIT_EP,
            target=50,
            source="Infosec",
        )
        self.assertTrue(kwargs.get("ephemeral"))
        self.assertIn("Name the target once", args[0])
        self.assertEqual(TestRecord.objects.count(), 0)

    def test_a_number_in_source_points_at_target_instead(self):
        # A number the reader types belongs in `target`; `source` names a thing on the sheet.
        args, _kwargs = self.rolled(
            dice="1d100", crit=dice_roller.CRIT_EP, source="62"
        )
        self.assertIn("a number goes in `target`", args[0])

    def test_a_source_needs_a_mode_that_can_read_one(self):
        args, _kwargs = self.rolled(dice="1d100", source="Infosec")
        self.assertTrue(_kwargs.get("ephemeral"))
        self.assertIn("`source` only means something with `crit:ep`", args[0])

    def test_an_unlinked_caller_is_told_to_link_or_name_a_target(self):
        args, kwargs = self.rolled(
            "444000333", dice="1d100", crit=dice_roller.CRIT_EP, source="Infosec"
        )
        self.assertTrue(kwargs.get("ephemeral"))
        self.assertIn("/link", args[0])
        self.assertIn("target", args[0])

    def test_a_name_the_sheet_does_not_offer_is_answered_with_the_names_it_has(self):
        # A refusal without the list leaves the reader nowhere to go.
        args, _kwargs = self.rolled(
            dice="1d100", crit=dice_roller.CRIT_EP, source="Underwater basket weaving"
        )
        self.assertIn("does not offer `Underwater basket weaving`", args[0])
        self.assertIn("`Infosec`", args[0])
        self.assertIn("`Athletics`", args[0])
        self.assertEqual(TestRecord.objects.count(), 0)

    def test_a_sheet_that_cannot_state_anything_is_quoted_to_the_reader(self):
        # An empty sheet's own words, so the reader is told what is wrong in their own terms.
        empty_user = User.objects.create_user(username="blank-holder")
        empty_dossier = CharacterDossier.objects.create(
            user=empty_user, character_name="Blank Slate", slug="blank-slate"
        )
        DiscordLink.objects.create(user=empty_user, discord_user_id="333222111")
        save_generated_character(
            empty_user,
            character_name="Blank Slate",
            source_system=GeneratedCharacter.SOURCE_LIFE_PATH,
            dossier_id=empty_dossier.pk,
            raw_data={"lifePath": {"sheet": {}}},
        )
        args, kwargs = self.rolled(
            "333222111", dice="1d100", crit=dice_roller.CRIT_EP, source="Infosec"
        )
        self.assertTrue(kwargs.get("ephemeral"))
        self.assertIn("sheet has no numbers on it yet", args[0])

    def test_a_dossier_with_no_generated_sheet_says_so(self):
        # The dossier is linked but nothing has been generated for it: say that, not "not found".
        orphan_user = User.objects.create_user(username="unbuilt-holder")
        orphan = CharacterDossier.objects.create(
            user=orphan_user, character_name="Ghost", slug="ghost"
        )
        DiscordLink.objects.create(user=orphan_user, discord_user_id="222111000")
        args, _kwargs = self.rolled(
            "222111000", dice="1d100", crit=dice_roller.CRIT_EP, source="Infosec"
        )
        self.assertIn("has no character sheet yet", args[0])


class RegistrationLimitsTests(TestCase):
    """The whole tree has to fit Discord's limits, because the whole tree is registered at once.

    `build_bot` registers on `on_ready`: globals are copied onto the guild, the stale global set
    is cleared, and `tree.sync(guild=...)` PUTs every command in one bulk request. One
    description longer than Discord's 100 characters is answered with a 400 *for that request*, so
    the batch -- every command in it -- is rejected while the bot goes on running normally: the
    reader gets a server with no slash commands and a console that printed the API's complaint
    once. A string written in a decorator cannot see that, so what is pinned is the payload
    `to_dict()` produces, which is the same object the sync sends.
    """

    def test_every_payload_fits_discords_limits(self):
        client = build_bot()
        over = []

        def walk(path, payload):
            desc = payload.get("description") or ""
            name = payload.get("name") or ""
            if len(desc) > 100:
                over.append("%s: description is %d characters (limit 100)" % (path, len(desc)))
            if len(name) > 32:
                over.append("%s: name is %d characters (limit 32)" % (path, len(name)))
            for option in payload.get("options", []):
                walk("%s.%s" % (path, option.get("name")), option)
            for choice in payload.get("choices", []):
                if len(str(choice.get("name") or "")) > 100:
                    over.append("%s: choice name over 100 characters" % path)

        # Subcommands ride as options of their group, so a group's subcommand description is read
        # against the same 100-character cap as any other option -- which is how a life-path string
        # ended the whole registration.
        for command in client.tree.get_commands():
            walk(command.name, command.to_dict(client.tree))

        self.assertEqual(
            over,
            [],
            "Discord would reject the bulk registration: " + "; ".join(over),
        )


class DiscordGuildSyncTests(TestCase):
    """Guild-scoped sync must not double-register commands alongside stale global ones."""

    def _build(self, **kwargs):
        client = build_bot(guild_id=kwargs.get("guild_id", 123456789), keep_global=kwargs.get("keep_global", False))
        self.assertGreater(len(client.tree._global_commands), 0)
        return client

    def test_guild_sync_clears_stale_globals_once_on_startup(self):
        client = self._build(guild_id=123456789, keep_global=False)
        tree = client.tree
        with patch.object(tree, "sync", new=AsyncMock()) as sync_mock, patch.object(
            tree, "clear_commands", wraps=tree.clear_commands
        ) as clear_mock:
            async_to_sync(client.on_ready)()
            # Global clear + guild sync in one handler run
            self.assertEqual(sync_mock.call_count, 2)
            self.assertEqual(clear_mock.call_count, 1)
            # Local global set is emptied for the second registration path
            self.assertEqual(len(tree._global_commands), 0)

            # Reconnect: guild re-syncs, but globals are NOT cleared again
            async_to_sync(client.on_ready)()
            self.assertEqual(clear_mock.call_count, 1)
            self.assertEqual(sync_mock.call_count, 3)

    def test_guild_sync_keep_global_preserves_globals(self):
        client = self._build(guild_id=123456789, keep_global=True)
        tree = client.tree
        with patch.object(tree, "sync", new=AsyncMock()) as sync_mock, patch.object(
            tree, "clear_commands", wraps=tree.clear_commands
        ) as clear_mock:
            async_to_sync(client.on_ready)()
            self.assertEqual(clear_mock.call_count, 0)
            # Guild sync only; global state untouched
            self.assertEqual(sync_mock.call_count, 1)
            self.assertGreater(len(tree._global_commands), 0)

    def test_global_sync_path_unchanged(self):
        client = build_bot(guild_id=None)
        tree = client.tree
        with patch.object(tree, "sync", new=AsyncMock()) as sync_mock:
            async_to_sync(client.on_ready)()
            self.assertEqual(sync_mock.call_count, 1)
            sync_mock.assert_called_once_with()
