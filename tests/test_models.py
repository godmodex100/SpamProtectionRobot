import unittest

from spr.models import ChatDashboardSettings

COLUMNS = ChatDashboardSettings.__table__.c


def python_default(name):
    return COLUMNS[name].default.arg


def server_default(name):
    return COLUMNS[name].server_default.arg.text


class ChatDashboardSettingsTest(unittest.TestCase):
    """A bare instance gets None: SQLAlchemy applies `default` on INSERT.
    The defaults that matter are on the column, and the server default must
    match them for rows created outside the ORM."""

    def test_defaults(self):
        self.assertIs(python_default("welcome_enabled"), True)
        self.assertIs(python_default("goodbye_enabled"), True)
        self.assertIs(python_default("ai_spam_scan_enabled"), True)
        self.assertEqual(python_default("spam_action"), "delete")
        self.assertEqual(python_default("spam_sensitivity"), 50)
        self.assertEqual(python_default("nsfw_action"), "delete")
        self.assertEqual(python_default("language"), "en")

    def test_server_defaults_match(self):
        self.assertEqual(server_default("welcome_enabled"), "true")
        self.assertEqual(server_default("ai_spam_scan_enabled"), "true")
        self.assertEqual(server_default("spam_action"), "'delete'")
        self.assertEqual(server_default("spam_sensitivity"), "50")
        self.assertEqual(server_default("language"), "'en'")

    def test_text_starts_empty(self):
        self.assertIsNone(COLUMNS["welcome_text"].default)
        self.assertIsNone(COLUMNS["welcome_buttons"].default)
        self.assertIsNone(COLUMNS["rules_text"].default)

    def test_every_media_type_is_scanned_by_default(self):
        for name in ("scan_photos", "scan_stickers", "scan_gifs", "scan_videos"):
            self.assertIs(python_default(name), True)
            self.assertEqual(server_default(name), "true")
