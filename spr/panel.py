"""Compact callback data for the inline settings dashboard."""
import re
from dataclasses import dataclass

from telethon import Button

_PREFIX = "set"
_PART = re.compile(r"^[a-z0-9_]*$")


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
