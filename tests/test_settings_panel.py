import unittest

from telethon import utils

from spr.modules import discover_modules
from spr.modules.settings_panel import (EXPIRED_PROOF_TEXT, PANEL_START_PATTERN,
                                        panel_callback, private_start,
                                        settings_command)
from spr.panel import MAIN_TEXT
from spr.panel_state import mint_proof, redeem_proof
from tests.fakes import (ADMIN_ID, SUDO_ID, DatabaseTestCase, FakeCallbackEvent, FakeClient,
                         FakeMessageEvent, make_channel, make_settings, make_user,
                         setup_bot_username)


class PanelCallbackTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        setup_bot_username()
        self.client = FakeClient(settings=make_settings(sudoers=frozenset({ADMIN_ID})))
        self.client.participants[-1001] = [(ADMIN_ID, object())]

    async def test_non_admin_is_denied_without_edit(self):
        event = FakeCallbackEvent(self.client, 999, b"set:-1001:main:open:", chat_id=-1001)
        await panel_callback(event)
        self.assertEqual(event.edits, [])
        self.assertEqual(event.answers, ["You don't have enough permissions"])

    async def test_admin_can_open_other_and_back(self):
        self.client.settings = make_settings(sudoers=frozenset({ADMIN_ID}))
        event = FakeCallbackEvent(self.client, ADMIN_ID, b"set:-1001:other:menu:", chat_id=-1001)
        await panel_callback(event)
        self.assertIn("Group Settings", event.edits[-1][0])
        self.assertEqual(event.edits[-1][1]["buttons"][0][0].text, "🔤 Banned Words")

        event2 = FakeCallbackEvent(self.client, ADMIN_ID, b"set:-1001:main:menu:", chat_id=-1001)
        await panel_callback(event2)
        self.assertEqual(event2.edits[-1][1]["buttons"][0][0].text, "💬 Welcome")

    async def test_bad_callback_is_ignored(self):
        event = FakeCallbackEvent(self.client, ADMIN_ID, b"set:bad:main:open:", chat_id=-1001)
        await panel_callback(event)
        self.assertEqual(event.edits, [])

    async def test_unbuilt_module_button_still_shows_a_toast(self):
        event = FakeCallbackEvent(self.client, ADMIN_ID, b"set:-1001:welcome:menu:", chat_id=-1001)
        await panel_callback(event)
        self.assertEqual(event.edits, [])
        self.assertEqual(event.answers, ["This menu isn't available yet."])

    async def test_callback_for_another_chat_is_ignored(self):
        self.client.settings = make_settings(sudoers=frozenset({ADMIN_ID}))
        event = FakeCallbackEvent(self.client, ADMIN_ID, b"set:-1002:main:menu:", chat_id=-1001)
        await panel_callback(event)
        self.assertEqual(event.edits, [])
        self.assertEqual(event.answers, [])
        self.assertEqual(self.client.fetch_count, 0)


class SettingsEntryTest(DatabaseTestCase):
    """Entry prompt. The DM button carries a proof token, so these need SQL."""

    def make_client(self, **overrides):
        client = FakeClient(db=self.db, settings=make_settings(**overrides))
        client.participants[-1001] = [(ADMIN_ID, object())]
        return client

    async def test_admin_gets_buttons(self):
        event = FakeMessageEvent(
            self.make_client(sudoers=frozenset({SUDO_ID})), make_user(SUDO_ID),
            "/settings", chat_id=-1001,
        )
        await settings_command(event)
        self.assertEqual(event.reply_texts()[0], "Where do you want to open the settings menu?")
        buttons = event.replies[0][1]["buttons"]
        self.assertEqual(buttons[0][0].text, "👥 Open here")

    async def test_anonymous_admin_gets_private_only(self):
        client = self.make_client(sudoers=frozenset({SUDO_ID}))
        group = make_channel(-1001, megagroup=True)
        client.participants[utils.get_peer_id(group)] = [(ADMIN_ID, object())]
        event = FakeMessageEvent(
            client, group, "/settings",
            chat_id=utils.get_peer_id(group), chat=group,
        )
        await settings_command(event)
        buttons = event.replies[0][1]["buttons"]
        self.assertEqual([b.text for row in buttons for b in row], ["👤 Open in Private Chat"])

    async def test_private_link_is_minted_and_does_not_show_the_chat_id(self):
        event = FakeMessageEvent(
            self.make_client(sudoers=frozenset({SUDO_ID})), make_user(SUDO_ID),
            "/settings", chat_id=-1001,
        )
        await settings_command(event)
        url = event.replies[0][1]["buttons"][1][0].type.url
        self.assertNotIn("-1001", url)
        token = url.split("set_", 1)[1]
        self.assertEqual(await redeem_proof(self.db, token, SUDO_ID), -1001)

    async def test_regular_user_is_denied(self):
        event = FakeMessageEvent(
            self.make_client(), make_user(999), "/settings", chat_id=-1001,
        )
        await settings_command(event)
        self.assertEqual(event.reply_texts(), ["You don't have enough permissions"])


class PrivateStartTest(DatabaseTestCase):
    """The private button's link lands in DM and must open the dashboard."""

    def make_client(self, db, **overrides):
        client = FakeClient(db=db, settings=make_settings(**overrides))
        client.participants[-1001] = [(ADMIN_ID, object())]
        return client

    async def test_valid_proof_opens_the_dashboard(self):
        client = self.make_client(self.db, sudoers=frozenset({ADMIN_ID}))
        token = await mint_proof(self.db, -1001)
        event = FakeMessageEvent(
            client, make_user(ADMIN_ID), f"/start set_{token}",
            chat_id=ADMIN_ID, is_private=True,
        )
        await private_start(event)
        self.assertEqual(event.reply_texts(), [MAIN_TEXT])
        self.assertEqual(event.replies[0][1]["buttons"][0][0].text, "💬 Welcome")

    async def test_reused_proof_is_refused(self):
        client = self.make_client(self.db, sudoers=frozenset({ADMIN_ID}))
        token = await mint_proof(self.db, -1001)
        await redeem_proof(self.db, token, ADMIN_ID)
        event = FakeMessageEvent(
            client, make_user(ADMIN_ID), f"/start set_{token}",
            chat_id=ADMIN_ID, is_private=True,
        )
        await private_start(event)
        self.assertEqual(event.reply_texts(), [EXPIRED_PROOF_TEXT])

    async def test_non_admin_with_a_proof_is_refused(self):
        client = self.make_client(self.db)
        token = await mint_proof(self.db, -1001)
        event = FakeMessageEvent(
            client, make_user(999), f"/start set_{token}",
            chat_id=999, is_private=True,
        )
        await private_start(event)
        self.assertEqual(event.reply_texts(), ["You don't have enough permissions"])

    def test_pattern_only_matches_the_panel_payload(self):
        self.assertIsNotNone(PANEL_START_PATTERN.match("/start set_abc12345"))
        self.assertIsNotNone(PANEL_START_PATTERN.match("/start@TestSprBot set_abc12345"))
        for text in ("/start", "/start help", "/start set_"):
            self.assertIsNone(PANEL_START_PATTERN.match(text))


class RegistrationTest(unittest.TestCase):
    def test_panel_module_is_discoverable(self):
        from spr.modules import settings_panel
        self.assertIn(settings_panel, discover_modules())
        self.assertEqual(settings_command.__module__, "spr.modules.settings_panel")

    def test_old_settings_text_handler_removed(self):
        from spr.modules import manage
        self.assertFalse(hasattr(manage, "settings_command"))


class ModuleRoutingTest(DatabaseTestCase):
    """Dashboard buttons for Welcome/Goodbye reach the module editor."""

    async def test_welcome_button_opens_the_module(self):
        client = FakeClient(db=self.db, settings=make_settings(sudoers=frozenset({ADMIN_ID})))
        client.participants[-1001] = [(ADMIN_ID, object())]
        event = FakeCallbackEvent(client, ADMIN_ID, b"set:-1001:welcome:menu:", chat_id=-1001)
        await panel_callback(event)
        self.assertIn("Welcome message", event.edits[-1][0])

    async def test_unbuilt_button_still_says_not_available(self):
        client = FakeClient(db=self.db, settings=make_settings(sudoers=frozenset({ADMIN_ID})))
        client.participants[-1001] = [(ADMIN_ID, object())]
        event = FakeCallbackEvent(client, ADMIN_ID, b"set:-1001:night:menu:", chat_id=-1001)
        await panel_callback(event)
        self.assertEqual(event.answers, ["This menu isn't available yet."])
