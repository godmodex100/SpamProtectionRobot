import unittest

from spr.modules.settings_panel import panel_callback
from tests.fakes import (ADMIN_ID, FakeCallbackEvent, FakeClient,
                         make_settings, setup_bot_username)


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
