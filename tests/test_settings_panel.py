import unittest

from telethon import utils

from spr.modules import discover_modules
from spr.modules.settings_panel import panel_callback, settings_command
from tests.fakes import (ADMIN_ID, SUDO_ID, FakeCallbackEvent, FakeClient, FakeMessageEvent,
                         make_channel, make_settings, make_user, setup_bot_username)


class PanelCallbackTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        setup_bot_username()
        self.client = FakeClient()
        self.client.participants[-1001] = [(ADMIN_ID, object())]

    async def test_non_admin_is_denied_without_edit(self):
        event = FakeCallbackEvent(self.client, 999, b"set:-1001:main:open:")
        await panel_callback(event)
        self.assertEqual(event.edits, [])
        self.assertEqual(event.answers, ["You don't have enough permissions"])

    async def test_admin_can_open_other_and_back(self):
        self.client.settings = make_settings(sudoers=frozenset({ADMIN_ID}))
        event = FakeCallbackEvent(self.client, ADMIN_ID, b"set:-1001:other:menu:")
        await panel_callback(event)
        self.assertIn("Group Settings", event.edits[-1][0])
        self.assertEqual(event.edits[-1][1]["buttons"][0][0].text, "🔤 Banned Words")

        event2 = FakeCallbackEvent(self.client, ADMIN_ID, b"set:-1001:main:menu:")
        await panel_callback(event2)
        self.assertEqual(event2.edits[-1][1]["buttons"][0][0].text, "💬 Welcome")

    async def test_bad_callback_is_ignored(self):
        event = FakeCallbackEvent(self.client, ADMIN_ID, b"set:bad:main:open:")
        await panel_callback(event)
        self.assertEqual(event.edits, [])


class SettingsEntryTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        setup_bot_username()
        self.client = FakeClient()
        self.client.participants[-1001] = [(ADMIN_ID, object())]

    async def test_admin_gets_buttons(self):
        event = FakeMessageEvent(self.client, make_user(SUDO_ID), "/settings", chat_id=-1001)
        await settings_command(event)
        self.assertEqual(event.reply_texts()[0], "Where do you want to open the settings menu?")
        buttons = event.replies[0][1]["buttons"]
        self.assertEqual(buttons[0][0].text, "👥 Open here")

    async def test_anonymous_admin_gets_private_only(self):
        group = make_channel(-1001, megagroup=True)
        self.client.participants[utils.get_peer_id(group)] = [(ADMIN_ID, object())]
        event = FakeMessageEvent(
            self.client, group, "/settings",
            chat_id=utils.get_peer_id(group), chat=group,
        )
        await settings_command(event)
        buttons = event.replies[0][1]["buttons"]
        self.assertEqual([b.text for row in buttons for b in row], ["👤 Open in Private Chat"])

    async def test_regular_user_is_denied(self):
        event = FakeMessageEvent(self.client, make_user(999), "/settings", chat_id=-1001)
        await settings_command(event)
        self.assertEqual(event.reply_texts(), ["You don't have enough permissions"])


class RegistrationTest(unittest.TestCase):
    def test_panel_module_is_discoverable(self):
        from spr.modules import settings_panel
        self.assertIn(settings_panel, discover_modules())
        self.assertEqual(settings_command.__module__, "spr.modules.settings_panel")

    def test_old_settings_text_handler_removed(self):
        from spr.modules import manage
        self.assertFalse(hasattr(manage, "settings_command"))
