"""Inline settings dashboard: entry prompt, menu callbacks.

Anonymous admins can't receive a private button in the group (Telegram
resolves it as the group), so both entry points lead to a DM link that
carries a single-use proof token instead of the chat ID."""
import logging
import re

from telethon import Button, events, utils
from telethon.errors import RPCError

from spr.core.commands import command, get_bot_username
from spr.modules.panel_editors import (MODULES, cancel_edit, preview_module,
                                       render_module, start_edit, toggle_module)
from spr.panel import (ENTRY_TEXT, ENTRY_TEXT_ANONYMOUS, MAIN_TEXT,
                       decode_callback, encode_callback, entry_menu, main_menu,
                       other_menu)
from spr.panel_state import mint_proof, proof_link, redeem_proof

logger = logging.getLogger(__name__)

EXPIRED_PROOF_TEXT = "That link has expired. Send /settings in the group again."
PANEL_START_PATTERN = re.compile(r"^/start(?:@\w+)?\s+set_(\w+)\s*$", re.IGNORECASE)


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
    token = await mint_proof(event.client.db, event.chat_id)
    link = proof_link(get_bot_username(), token)
    text = ENTRY_TEXT_ANONYMOUS if anonymous else ENTRY_TEXT
    buttons = entry_menu(event.chat_id, link, anonymous=anonymous)
    await event.reply(text, buttons=buttons, link_preview=False)


async def private_start(event):
    """`/start set_<token>` in DM: redeem the proof and open the dashboard."""
    match = PANEL_START_PATTERN.match(event.raw_text)
    if match is None:
        return
    chat_id = await redeem_proof(event.client.db, match.group(1), event.sender_id)
    if chat_id is None:
        return await event.reply(EXPIRED_PROOF_TEXT)
    if not await is_panel_admin(event, chat_id):
        return await event.reply("You don't have enough permissions")
    await event.reply(MAIN_TEXT, buttons=main_menu(chat_id), link_preview=False)


def in_group(event) -> bool:
    return not event.is_private


def in_private(event) -> bool:
    return event.is_private


@events.register(events.NewMessage(pattern=command("settings"), func=in_group))
async def settings_command_handler(event):
    await settings_command(event)


@events.register(events.NewMessage(pattern=PANEL_START_PATTERN, func=in_private))
async def private_start_handler(event):
    await private_start(event)


async def panel_callback(event):
    """Route one `set:` callback after verifying the sender may manage the chat."""
    parsed = decode_callback(event.data)
    if parsed is None:
        return
    # A crafted callback could name any chat; the button lives in one message
    if parsed.chat_id != event.chat_id:
        return

    if not await is_panel_admin(event, parsed.chat_id):
        await event.answer("You don't have enough permissions")
        return

    key = (parsed.module, parsed.action)
    if key in (("main", "open"), ("main", "menu")):
        await event.answer()
        return await render_main(event, parsed.chat_id)
    if key == ("other", "menu"):
        await event.answer()
        return await render_other(event, parsed.chat_id)
    if key == ("main", "close"):
        await event.answer()
        return await event.delete()
    if key == ("lang", "menu"):
        await event.answer()
        return await render_lang(event, parsed.chat_id)

    if parsed.module in MODULES:
        await event.answer()
        if key[1] == "menu":
            return await render_module(event, parsed.chat_id, parsed.module)
        if key[1] == "toggle":
            return await toggle_module(event, parsed.chat_id, parsed.module, parsed.value)
        if key[1] == "preview":
            return await preview_module(event, parsed.chat_id, parsed.module)
        if key[1] == "edit":
            return await start_edit(event, parsed.chat_id, parsed.module)
        if key[1] == "cancel":
            return await cancel_edit(event, parsed.chat_id, parsed.module, parsed.value)

    await event.answer("This menu isn't available yet.")


@events.register(events.CallbackQuery(pattern=re.compile(rb"^set:")))
async def panel_callback_handler(event):
    await panel_callback(event)
