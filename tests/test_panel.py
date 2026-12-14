import unittest

from spr.panel import (ENTRY_TEXT, ENTRY_TEXT_ANONYMOUS, MAIN_TEXT,
                       decode_callback, encode_callback, entry_menu, main_menu,
                       other_menu)


class PanelCallbackTest(unittest.TestCase):
    def test_round_trip(self):
        raw = encode_callback(-1001234567890, "aispam", "sens", "75")
        self.assertEqual(
            decode_callback(raw).__dict__,
            {"chat_id": -1001234567890, "module": "aispam", "action": "sens", "value": "75"},
        )

    def test_empty_value(self):
        raw = encode_callback(-1001234567890, "main", "menu")
        self.assertEqual(decode_callback(raw).value, "")

    def test_rejects_bad_data(self):
        for raw in (b"", b"help_back", b"set:x:main:open:", b"set:1:main", b"set:1:main:open:v:extra", b"set:1:main:open:\xff"):
            with self.subTest(raw=raw):
                self.assertIsNone(decode_callback(raw))

    def test_encoded_data_fits_telegram_limit(self):
        raw = encode_callback(-1001234567890, "welcome", "edit", "a1b2c3d4")
        self.assertLessEqual(len(raw), 64)


class MenuTest(unittest.TestCase):
    def button_texts(self, rows):
        return [[button.text for button in row] for row in rows]

    def test_main_menu_exact_layout(self):
        rows = self.button_texts(main_menu(-1001))
        self.assertEqual(rows[0], ["💬 Welcome", "📨 Anti-Spam"])
        self.assertEqual(rows[6], ["📬 Approval mode"])
        self.assertEqual(rows[7], ["🗑️ Deleting Messages"])
        self.assertEqual(rows[8], ["🇬🇧 Lang", "✅ Close", "▶️ Other"])

    def test_other_menu_exact_layout(self):
        rows = self.button_texts(other_menu(-1001))
        self.assertEqual(rows[0], ["🔤 Banned Words"])
        self.assertEqual(rows[5], ["🤖 AI Anti-Spam", "🛡️ AI NSFW Scan"])
        self.assertEqual(rows[7], ["◀️ Back", "✅ Close", "🇬🇧 Lang"])

    def test_entry_hides_open_here_for_anonymous(self):
        rows = self.button_texts(entry_menu(-1001, "testbot", anonymous=False))
        self.assertEqual(rows[0][0], "👥 Open here")
        rows = self.button_texts(entry_menu(-1001, "testbot", anonymous=True))
        self.assertEqual([b for row in rows for b in row], ["👤 Open in Private Chat"])

    def test_all_callback_data_fits_64_bytes(self):
        for rows in (main_menu(-1001234567890), other_menu(-1001234567890), entry_menu(-1001234567890, "testbot")):
            for row in rows:
                for button in row:
                    if hasattr(button, "data"):
                        self.assertLessEqual(len(button.data), 64)

    def test_entry_private_url(self):
        button = entry_menu(-1001, "testbot")[1][0]
        self.assertEqual(button.type.url, "https://t.me/testbot?start=set_-1001")
