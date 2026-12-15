import unittest

from spr.modules.panel_editors import (preview_module, render_module,
                                       toggle_module)
from tests.fakes import (ADMIN_ID, DatabaseTestCase, FakeCallbackEvent, FakeClient,
                         make_settings)


class ModuleMenuTest(DatabaseTestCase):
    def make_client(self):
        client = FakeClient(db=self.db, settings=make_settings(sudoers=frozenset({ADMIN_ID})))
        client.participants[-1001] = [(ADMIN_ID, object())]
        return client

    async def test_menu_shows_enabled_without_a_row(self):
        event = FakeCallbackEvent(self.make_client(), ADMIN_ID, b"set:-1001:welcome:menu:",
                                  chat_id=-1001)
        await render_module(event, -1001, "welcome")
        buttons = event.edits[-1][1]["buttons"]
        self.assertEqual(buttons[0][0].text, "✅ Enabled")
        self.assertEqual(buttons[-1][0].text, "◀️ Back")

    async def test_toggle_writes_the_enabled_field(self):
        client = self.make_client()
        event = FakeCallbackEvent(client, ADMIN_ID, b"set:-1001:welcome:toggle:0", chat_id=-1001)
        await toggle_module(event, -1001, "welcome", "0")
        self.assertFalse((await self.db.get_dashboard_settings(-1001)).welcome_enabled)
        self.assertEqual(event.edits[-1][1]["buttons"][0][0].text, "🚫 Disabled")

    async def test_preview_renders_the_saved_text(self):
        await self.db.set_dashboard_fields(-1001, welcome_text="hi {NAME}")
        event = FakeCallbackEvent(self.make_client(), ADMIN_ID,
                                  b"set:-1001:welcome:preview:", chat_id=-1001)
        await preview_module(event, -1001, "welcome")
        self.assertEqual(event.edits[-1][0], "hi Alice")

    async def test_preview_without_text_explains(self):
        event = FakeCallbackEvent(self.make_client(), ADMIN_ID,
                                  b"set:-1001:welcome:preview:", chat_id=-1001)
        await preview_module(event, -1001, "welcome")
        self.assertIn("No text yet", event.edits[-1][0])

    async def test_unbuilt_modules_have_no_edit_button(self):
        event = FakeCallbackEvent(self.make_client(), ADMIN_ID,
                                  b"set:-1001:recurring:menu:", chat_id=-1001)
        await render_module(event, -1001, "recurring")
        texts = [b.text for row in event.edits[-1][1]["buttons"] for b in row]
        self.assertNotIn("✏️ Edit Text", texts)


from spr.modules.panel_editors import cancel_edit, handle_editor_reply, start_edit
from tests.fakes import FakeMessageEvent, make_user


class EditorTest(DatabaseTestCase):
    def make_client(self):
        client = FakeClient(db=self.db, settings=make_settings(sudoers=frozenset({ADMIN_ID})))
        client.participants[-1001] = [(ADMIN_ID, object())]
        return client

    async def test_edit_saves_text_and_returns_to_the_menu(self):
        client = self.make_client()
        event = FakeCallbackEvent(client, ADMIN_ID, b"set:-1001:welcome:edit:", chat_id=-1001)
        token = await start_edit(event, -1001, "welcome")
        self.assertIn("Send the new text", event.edits[-1][0])
        reply = FakeMessageEvent(
            client, make_user(ADMIN_ID), "Hello {NAME}",
            chat_id=-1001, reply_message=event.message,
        )
        self.assertTrue(await handle_editor_reply(reply))
        self.assertEqual(
            (await self.db.get_dashboard_settings(-1001)).welcome_text, "Hello {NAME}"
        )
        self.assertIn("Welcome message", event.edits[-1][0])

    async def test_reply_without_a_session_is_ignored(self):
        client = self.make_client()
        reply = FakeMessageEvent(client, make_user(ADMIN_ID), "random text", chat_id=-1001)
        self.assertFalse(await handle_editor_reply(reply))

    async def test_reply_from_another_user_is_refused(self):
        client = self.make_client()
        event = FakeCallbackEvent(client, ADMIN_ID, b"set:-1001:welcome:edit:", chat_id=-1001)
        await start_edit(event, -1001, "welcome")
        reply = FakeMessageEvent(
            client, make_user(999), "hijack", chat_id=-1001, reply_message=event.message,
        )
        self.assertTrue(await handle_editor_reply(reply))
        self.assertIsNone((await self.db.get_dashboard_settings(-1001)).welcome_text)

    async def test_cancel_restores_the_menu(self):
        client = self.make_client()
        event = FakeCallbackEvent(client, ADMIN_ID, b"set:-1001:welcome:edit:", chat_id=-1001)
        token = await start_edit(event, -1001, "welcome")
        self.assertTrue(await cancel_edit(event, -1001, "welcome", token))
        self.assertIn("Welcome message", event.edits[-1][0])
