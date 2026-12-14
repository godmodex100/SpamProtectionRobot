import unittest

from spr.panel import decode_callback, encode_callback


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
