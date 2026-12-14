"""Inline settings dashboard: entry prompt, menu callbacks."""
import logging
import re

from telethon import Button, events, utils
from telethon.errors import RPCError

from spr.core.commands import command, get_bot_username
from spr.panel import (ENTRY_TEXT, ENTRY_TEXT_ANONYMOUS, MAIN_TEXT,
                       decode_callback, encode_callback, entry_menu, main_menu,
                       other_menu)

logger = logging.getLogger(__name__)


async def is_panel_admin(event, chat_id: int) -> bool:
    """True when the callback sender may manage this chat."""
    try:
        return await event.client.admins.is_privileged(chat_id, event.sender_id)
    except RPCError:
        return False


async def render_main(event, chat_id: int):
    await event.edit(MAIN_TEXT, buttons=main_menu(chat_id), link_preview=False)


async def render_other(event, chat_id: int):
    await event.edit(MAIN_TEXT, buttons=other_menu(chat_id), link_preview=False)


async def render_lang(event, chat_id: int):
    await event.edit(
        "Language selection comes later.",
        buttons=[[Button.inline("◀️ Back", data=encode_callback(chat_id, "main", "menu"))]],
        link_preview=False,
    )


async def is_anonymous_admin(event) -> bool:
    """True when the sender is the group itself (an anonymous admin)."""
    sender = await event.get_sender()
    return sender is not None and utils.get_peer_id(sender) == event.chat_id


async def settings_command(event):
    """Open the dashboard entry prompt. Anonymous admins get the private link only."""
    if not await is_panel_admin(event, event.chat_id):
        return await event.reply("You don't have enough permissions")

    anonymous = await is_anonymous_admin(event)
    text = ENTRY_TEXT_ANONYMOUS if anonymous else ENTRY_TEXT
    buttons = entry_menu(event.chat_id, get_bot_username(), anonymous=anonymous)
    await event.reply(text, buttons=buttons, link_preview=False)


def in_group(event) -> bool:
    return not event.is_private


@events.register(events.NewMessage(pattern=command("settings"), func=in_group))
async def settings_command_handler(event):
    await settings_command(event)


async def panel_callback(event):
    """Route one `set:` callback after verifying the sender may manage the chat."""
    parsed = decode_callback(event.data)
    if parsed is None:
        return

    if not await is_panel_admin(event, parsed.chat_id):
        await event.answer("You don't have enough permissions")
        return

    await event.answer()

    key = (parsed.module, parsed.action)
    if key in (("main", "open"), ("main", "menu")):
        return await render_main(event, parsed.chat_id)
    if key == ("other", "menu"):
        return await render_other(event, parsed.chat_id)
    if key == ("main", "close"):
        return await event.delete()
    if key == ("lang", "menu"):
        return await render_lang(event, parsed.chat_id)

    await event.answer("This menu isn't available yet.")


@events.register(events.CallbackQuery(pattern=re.compile(rb"^set:")))
async def panel_callback_handler(event):
    await panel_callback(event)
