"""Compact callback data for the inline settings dashboard."""
import re
from dataclasses import dataclass

from telethon import Button

_PREFIX = "set"
_PART = re.compile(r"^[a-z0-9_]*$")

MAIN_TEXT = "<b>Group Settings</b>\nChoose a module below. Changes apply to this chat."
ENTRY_TEXT = "Where do you want to open the settings menu?"
ENTRY_TEXT_ANONYMOUS = "Open the settings menu in private chat."


@dataclass(frozen=True)
class PanelCallback:
    chat_id: int
    module: str
    action: str
    value: str = ""


def encode_callback(chat_id: int, module: str, action: str, value: str = "") -> bytes:
    """Encode a dashboard callback in `set:<chat>:<module>:<action>:<val>` form."""
    return f"{_PREFIX}:{int(chat_id)}:{module}:{action}:{value}".encode("ascii")


def decode_callback(data) -> PanelCallback | None:
    """Decode dashboard callback bytes, returning None for any malformed value."""
    if isinstance(data, bytes):
        try:
            text = data.decode("ascii")
        except UnicodeDecodeError:
            return None
    elif isinstance(data, str):
        text = data
    else:
        return None

    parts = text.split(":")
    if len(parts) != 5 or parts[0] != _PREFIX:
        return None
    try:
        chat_id = int(parts[1])
    except ValueError:
        return None
    _, chat, module, action, value = parts
    if not _PART.fullmatch(module) or not _PART.fullmatch(action) or not _PART.fullmatch(value):
        return None
    return PanelCallback(chat_id=chat_id, module=module, action=action, value=value)


def panel_button(text: str, chat_id: int, module: str, action: str, value: str = ""):
    """Build a Telethon inline button whose callback fits Telegram's 64-byte cap."""
    return Button.inline(text, data=encode_callback(chat_id, module, action, value))


def main_menu(chat_id: int) -> list[list]:
    """Main dashboard: rows 1-6 are paired, then two full rows and footer."""
    def button(text, module, action="menu", value=""):
        return panel_button(text, chat_id, module, action, value)

    return [
        [button("💬 Welcome", "welcome"), button("📨 Anti-Spam", "antispam")],
        [button("👋 Goodbye", "goodbye"), button("🗣️ Anti-Flood", "antiflood")],
        [button("🆘 @Admin", "admin_sos"), button("🔐 Blocks", "blocks")],
        [button("📸 Media", "media"), button("🔞 Porn", "porn")],
        [button("❗ Warns", "warns"), button("🌒 Night", "night")],
        [button("🔗 Link", "link"), button("🕵️ Guardian Bot 🆕", "guardian")],
        [button("📬 Approval mode", "approval")],
        [button("🗑️ Deleting Messages", "delmsg")],
        [
            button("🇬🇧 Lang", "lang"),
            button("✅ Close", "main", "close"),
            button("▶️ Other", "other"),
        ],
    ]


def other_menu(chat_id: int) -> list[list]:
    """Second dashboard page, including the two existing AI engines."""
    def button(text, module, action="menu", value=""):
        return panel_button(text, chat_id, module, action, value)

    return [
        [button("🔤 Banned Words", "words")],
        [button("🕒 Recurring messages", "recurring")],
        [button("📣 Discussion group 🆕", "discussion")],
        [button("📱 Personal Commands", "customcmd")],
        [button("📏 Message length", "msglen")],
        [button("🤖 AI Anti-Spam", "aispam"), button("🛡️ AI NSFW Scan", "ainsfw")],
        [button("🔍 Log Channel", "logchan")],
        [
            button("◀️ Back", "main"),
            button("✅ Close", "main", "close"),
            button("🇬🇧 Lang", "lang"),
        ],
    ]


def entry_menu(chat_id: int, private_link: str, anonymous: bool = False) -> list[list]:
    """Entry prompt. Anonymous admins get only the private-chat button.

    private_link is a proof link (see spr.panel_state.proof_link), so the
    group ID is not shown to everyone who sees this message."""
    private = Button.url("👤 Open in Private Chat", private_link)
    if anonymous:
        return [[private]]
    return [
        [panel_button("👥 Open here", chat_id, "main", "open", "1")],
        [private],
    ]


def message_menu(chat_id: int, module: str, enabled: bool, has_text: bool,
                 parent: str = "main") -> list[list]:
    """One message module: on/off, editor, preview, back.

    Preview appears only once there is text to preview. `parent` is the
    page the module was opened from: "main" or "other"."""
    def button(text, action, value=""):
        return panel_button(text, chat_id, module, action, value)

    state = button("✅ Enabled" if enabled else "🚫 Disabled", "toggle", "0" if enabled else "1")
    rows = [[state, button("✏️ Edit Text", "edit")]]
    if has_text:
        rows.append([button("👁️ Preview", "preview")])
    rows.append([panel_button("◀️ Back", chat_id, parent, "menu")])
    return rows
