import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

from cogs.chat_cog import ChatCog, has_active_rp_session
from cogs.gm_cog import (
    GMCog,
    filter_reserved_npc_turns,
    is_in_character_rp_prompt,
    is_reserved_bot_name,
)


class NormalChatRoutingTests(unittest.IsolatedAsyncioTestCase):
    def _message(self, channel, *, webhook_id=None):
        return SimpleNamespace(
            channel=channel,
            webhook_id=webhook_id,
            content="<@123> hello",
        )

    async def test_active_channel_and_thread_parent_block_normal_chat(self):
        bot = SimpleNamespace(user=SimpleNamespace(id=123))
        bot.user.mentioned_in = Mock(return_value=True)
        bot.get_context = AsyncMock()
        cog = ChatCog(bot)
        channel = SimpleNamespace(id=20, parent=SimpleNamespace(id=10))

        with patch("cogs.chat_cog.get_nochat_channels", return_value=[]), patch(
            "cogs.chat_cog.load_session",
            side_effect=lambda channel_id: {"scene_info": {}} if channel_id == 10 else None,
        ):
            await cog.handle_normal_chat(self._message(channel))

        bot.user.mentioned_in.assert_not_called()
        bot.get_context.assert_not_awaited()

    async def test_active_channel_is_checked_from_loaded_session_data(self):
        channel = SimpleNamespace(id=10, parent=None)
        with patch("cogs.chat_cog.load_session", return_value={"scene_info": {}}):
            self.assertTrue(has_active_rp_session(channel))

    async def test_webhook_message_is_ignored_outside_rp(self):
        bot = SimpleNamespace(user=SimpleNamespace(id=123))
        bot.user.mentioned_in = Mock(return_value=True)
        bot.get_context = AsyncMock()
        cog = ChatCog(bot)
        message = self._message(SimpleNamespace(id=20, parent=None), webhook_id=456)

        with patch("cogs.chat_cog.get_nochat_channels", return_value=[]), patch(
            "cogs.chat_cog.load_session", return_value=None
        ):
            await cog.handle_normal_chat(message)

        bot.user.mentioned_in.assert_not_called()

    async def test_normal_chat_is_disabled_outside_rp(self):
        bot = SimpleNamespace(user=SimpleNamespace(id=123))
        bot.user.mentioned_in = Mock(return_value=True)
        bot.get_context = AsyncMock(return_value=SimpleNamespace())
        cog = ChatCog(bot)
        cog.chat = AsyncMock()

        with patch("cogs.chat_cog.get_nochat_channels", return_value=[]), patch(
            "cogs.chat_cog.load_session", return_value=None
        ):
            await cog.handle_normal_chat(self._message(SimpleNamespace(id=20, parent=None)))

        bot.user.mentioned_in.assert_not_called()
        cog.chat.assert_not_awaited()


class RpPromptAndPlayerFlowTests(unittest.IsolatedAsyncioTestCase):
    def test_ooc_prompt_and_reserved_name_contract(self):
        self.assertFalse(is_in_character_rp_prompt("  (OOC: pause)"))
        self.assertFalse(is_in_character_rp_prompt("meta: update the scene"))
        self.assertTrue(is_in_character_rp_prompt("*I draw my blaster.*"))
        self.assertTrue(is_reserved_bot_name("r0-u41"))
        self.assertTrue(is_reserved_bot_name("R0 U41"))
        turns = [
            SimpleNamespace(character="R0-U41"),
            SimpleNamespace(character="Imperial Officer"),
        ]
        self.assertEqual(filter_reserved_npc_turns(turns), turns[1:])

    async def test_long_second_player_add_keeps_state_and_limits_embed_fields(self):
        session = {
            "scene_info": {"character": "First Player", "difficulty": "realistic"},
            "summary": "",
            "recent": [],
            "char_list": {},
        }
        interaction = SimpleNamespace(
            channel=SimpleNamespace(id=55, send=AsyncMock()),
            response=SimpleNamespace(defer=AsyncMock()),
            followup=SimpleNamespace(send=AsyncMock()),
        )
        cog = GMCog(SimpleNamespace())
        long_player = "Second Player " + ("x" * 1100)

        with patch("cogs.gm_cog.load_session", return_value=session), patch(
            "cogs.gm_cog.save_session", return_value=True
        ):
            command = GMCog.gamemaster_add_player
            await command.callback(cog, interaction, long_player)

        interaction.followup.send.assert_awaited_once()
        embed = interaction.followup.send.await_args.kwargs["embed"]
        self.assertTrue(all(len(field.value) <= 1024 for field in embed.fields))
        self.assertIn("First Player", session["scene_info"]["character"])
        self.assertIn("Second Player", session["scene_info"]["character"])

    async def test_player_add_reports_save_failure(self):
        session = {
            "scene_info": {"character": "First Player", "difficulty": "realistic"},
            "summary": "",
            "recent": [],
            "char_list": {},
        }
        interaction = SimpleNamespace(
            channel=SimpleNamespace(id=55, send=AsyncMock()),
            response=SimpleNamespace(defer=AsyncMock()),
            followup=SimpleNamespace(send=AsyncMock()),
        )
        cog = GMCog(SimpleNamespace())

        with patch("cogs.gm_cog.load_session", return_value=session), patch(
            "cogs.gm_cog.save_session", return_value=False
        ):
            await GMCog.gamemaster_add_player.callback(cog, interaction, "New Player")

        message = interaction.followup.send.await_args.args[0]
        self.assertIn("could not be saved", message)
        self.assertNotIn("embed", interaction.followup.send.await_args.kwargs)


if __name__ == "__main__":
    unittest.main()
