from datetime import timedelta

from spr.panel_state import (EDIT_SESSION_TTL, open_edit_session, save_edit,
                             take_edit_session)
from tests.fakes import DatabaseTestCase


class EditSessionTest(DatabaseTestCase):
    async def test_token_round_trip(self):
        token = await open_edit_session(self.db, -1001, 7, "welcome", "text")
        self.assertEqual(len(token), 8)
        self.assertTrue(await take_edit_session(self.db, token, -1001, 7))

    async def test_token_is_single_use(self):
        token = await open_edit_session(self.db, -1001, 7, "welcome", "text")
        self.assertTrue(await take_edit_session(self.db, token, -1001, 7))
        self.assertFalse(await take_edit_session(self.db, token, -1001, 7))

    async def test_wrong_chat_or_user_is_rejected(self):
        token = await open_edit_session(self.db, -1001, 7, "welcome", "text")
        self.assertFalse(await take_edit_session(self.db, token, -1002, 7))
        self.assertFalse(await take_edit_session(self.db, token, -1001, 8))

    async def test_expired_token_is_rejected(self):
        token = await open_edit_session(self.db, -1001, 7, "welcome", "text")
        await self.sql(
            "UPDATE panel_edit_sessions SET expires_at = now() - interval '1 second' "
            f"WHERE token = '{token}'"
        )
        self.assertFalse(await take_edit_session(self.db, token, -1001, 7))

    async def test_unknown_token_is_rejected(self):
        self.assertFalse(await take_edit_session(self.db, "notatoken", -1001, 7))

    async def test_save_edit_writes_the_value(self):
        token = await open_edit_session(self.db, -1001, 7, "welcome", "welcome_text")
        self.assertTrue(await save_edit(self.db, token, -1001, 7, "welcome", "welcome_text", "hello"))
        self.assertEqual((await self.db.get_dashboard_settings(-1001)).welcome_text, "hello")

    async def test_save_edit_with_a_used_token_writes_nothing(self):
        token = await open_edit_session(self.db, -1001, 7, "welcome", "welcome_text")
        await take_edit_session(self.db, token, -1001, 7)
        self.assertFalse(await save_edit(self.db, token, -1001, 7, "welcome", "welcome_text", "hello"))
        self.assertIsNone((await self.db.get_dashboard_settings(-1001)).welcome_text)

    def test_ttl_is_short(self):
        self.assertEqual(EDIT_SESSION_TTL, timedelta(minutes=15))
