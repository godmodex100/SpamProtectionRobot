from datetime import timedelta

import asyncio
from sqlalchemy.exc import DBAPIError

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

    async def test_failed_write_does_not_burn_the_token(self):
        token = await open_edit_session(self.db, -1001, 7, "antispam", "spam_sensitivity")
        with self.assertRaises(DBAPIError):
            await save_edit(self.db, token, -1001, 7, "antispam", "spam_sensitivity", "abc")
        self.assertTrue(
            await save_edit(self.db, token, -1001, 7, "antispam", "spam_sensitivity", 60)
        )
        self.assertEqual((await self.db.get_dashboard_settings(-1001)).spam_sensitivity, 60)

    async def test_only_one_concurrent_use_of_a_token_succeeds(self):
        token = await open_edit_session(self.db, -1001, 7, "welcome", "welcome_text")
        results = await asyncio.gather(
            *[take_edit_session(self.db, token, -1001, 7) for _ in range(5)]
        )
        self.assertEqual(sum(results), 1)
        self.assertEqual(await self.sql(
            "SELECT count(*) FROM panel_edit_sessions "
            f"WHERE token = '{token}' AND used_at IS NOT NULL"
        ), 1)

    async def test_expired_token_save_writes_nothing(self):
        token = await open_edit_session(self.db, -1001, 7, "welcome", "welcome_text")
        await self.sql(
            "UPDATE panel_edit_sessions SET expires_at = now() - interval '1 second' "
            f"WHERE token = '{token}'"
        )
        self.assertFalse(
            await save_edit(self.db, token, -1001, 7, "welcome", "welcome_text", "hello")
        )
        self.assertIsNone((await self.db.get_dashboard_settings(-1001)).welcome_text)

    async def test_save_edit_rejects_the_wrong_field_or_module(self):
        token = await open_edit_session(self.db, -1001, 7, "welcome", "welcome_text")
        self.assertFalse(
            await save_edit(self.db, token, -1001, 7, "antispam", "welcome_text", "hello")
        )
        self.assertTrue(
            await save_edit(self.db, token, -1001, 7, "welcome", "welcome_text", "hello")
        )

    async def test_save_edit_chat_mismatch_writes_nothing(self):
        token = await open_edit_session(self.db, -1001, 7, "welcome", "welcome_text")
        self.assertFalse(
            await save_edit(self.db, token, -1002, 7, "welcome", "welcome_text", "hello")
        )
        self.assertIsNone((await self.db.get_dashboard_settings(-1002)).welcome_text)

    def test_ttl_is_short(self):
        self.assertEqual(EDIT_SESSION_TTL, timedelta(minutes=15))


from spr.panel_state import PROOF_TTL, mint_proof, proof_link, redeem_proof


class ProofTokenTest(DatabaseTestCase):
    async def test_redeem_returns_the_chat(self):
        token = await mint_proof(self.db, -1001)
        self.assertEqual(await redeem_proof(self.db, token, 7), -1001)

    async def test_token_is_single_use(self):
        token = await mint_proof(self.db, -1001)
        await redeem_proof(self.db, token, 7)
        self.assertIsNone(await redeem_proof(self.db, token, 7))

    async def test_bound_to_the_named_admin(self):
        token = await mint_proof(self.db, -1001, user_id=7)
        self.assertIsNone(await redeem_proof(self.db, token, 8))
        self.assertEqual(await redeem_proof(self.db, token, 7), -1001)

    async def test_unknown_token_is_rejected(self):
        self.assertIsNone(await redeem_proof(self.db, "wrong", 7))

    async def test_only_one_concurrent_redeem_succeeds(self):
        token = await mint_proof(self.db, -1001)
        results = await asyncio.gather(
            *[redeem_proof(self.db, token, 7) for _ in range(5)]
        )
        self.assertEqual(results.count(-1001), 1)
        self.assertEqual(results.count(None), 4)
        self.assertEqual(await self.sql(
            "SELECT count(*) FROM panel_proof_tokens "
            f"WHERE token = '{token}' AND used_at IS NOT NULL"
        ), 1)

    async def test_expired_token_is_rejected(self):
        token = await mint_proof(self.db, -1001)
        await self.sql(
            "UPDATE panel_proof_tokens SET expires_at = now() - interval '1 second' "
            f"WHERE token = '{token}'"
        )
        self.assertIsNone(await redeem_proof(self.db, token, 7))

    def test_link_and_ttl(self):
        self.assertEqual(proof_link("mybot", "abc12345"), "https://t.me/mybot?start=set_abc12345")
        self.assertEqual(PROOF_TTL, timedelta(minutes=10))
