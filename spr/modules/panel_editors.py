"""Message modules: Welcome, Goodbye, Recurring and Personal Commands.

These render a module menu, toggle its enabled flag, edit the saved text,
and preview it with variables substituted. Sending welcome/goodbye
messages when members join is a later phase; this module only stores and
previews."""
import re

from telethon import Button, events

from spr.core.commands import command
from spr.messages import TemplateError, preview, sample_user
from spr.panel import message_menu
from spr.panel_state import new_token, save_edit, take_edit_session

# module -> title, enabled column, text column (None = editor not built yet)
MODULES = {
    "welcome": {"title": "Welcome message", "enabled": "welcome_enabled", "text": "welcome_text"},
    "goodbye": {"title": "Goodbye message", "enabled": "goodbye_enabled", "text": "goodbye_text"},
    "recurring": {"title": "Recurring messages", "enabled": "recurring_enabled", "text": None},
    "customcmd": {"title": "Personal Commands", "enabled": "custom_commands_enabled", "text": None},
}

TEXT_MODULES = ("welcome", "goodbye")

ENABLED_TEXT = "Status: ✅ on"
DISABLED_TEXT = "Status: 🚫 off"
NO_TEXT_TEXT = "No text yet. Press Edit Text to write one."
EDITOR_PROMPT = "Send the new text, or press Cancel."
EDITOR_HINT = (
    "Variables: {ID} {NAME} {SURNAME} {NAMESURNAME} {USERNAME} {MENTION} "
    "{GROUPNAME} {RULES}. Buttons: [Label - https://url], && keeps them on one row."
)


def _details(module: str) -> dict:
    return MODULES[module]


def _parent(module: str) -> str:
    """The page the module was opened from (Welcome sits on the main page)"""
    return "main" if module == "welcome" else "other"


def menu_for(chat_id: int, module: str, settings) -> list[list]:
    """The module's button rows from the stored settings"""
    details = _details(module)
    enabled = getattr(settings, details["enabled"])
    text = getattr(settings, details["text"]) if details["text"] else None
    rows = message_menu(chat_id, module, enabled=enabled, has_text=bool(text),
                        parent=_parent(module))
    if details["text"] is None:
        # No editor yet: drop the Edit Text button from the first row
        rows[0] = [button for button in rows[0] if button.text != "✏️ Edit Text"]
    return rows


async def render_module(event, chat_id: int, module: str) -> None:
    """Show one module's menu"""
    details = _details(module)
    settings = await event.client.db.get_dashboard_settings(chat_id)
    enabled = getattr(settings, details["enabled"])
    text = getattr(settings, details["text"]) if details["text"] else None
    lines = [f"<b>{details['title']}</b>", ENABLED_TEXT if enabled else DISABLED_TEXT]
    if details["text"] is None:
        lines.append("The editor for this module is not built yet.")
    elif not text:
        lines.append(NO_TEXT_TEXT)
    await event.edit(
        "\n".join(lines), buttons=menu_for(chat_id, module, settings), link_preview=False
    )


async def toggle_module(event, chat_id: int, module: str, value: str) -> None:
    """Turn the module on or off, then show its menu again"""
    enabled = value != "0"
    await event.client.db.set_dashboard_fields(chat_id, **{_details(module)["enabled"]: enabled})
    await render_module(event, chat_id, module)


async def preview_module(event, chat_id: int, module: str) -> None:
    """Render the saved text as a member would see it"""
    details = _details(module)
    settings = await event.client.db.get_dashboard_settings(chat_id)
    text = getattr(settings, details["text"]) if details["text"] else None
    buttons = menu_for(chat_id, module, settings)
    if not text:
        return await event.edit(
            f"<b>{details['title']}</b>\n{NO_TEXT_TEXT}",
            buttons=buttons,
            link_preview=False,
        )
    user = sample_user(await event.get_sender())
    message = await event.get_message()
    chat = getattr(message, "chat", None) or await event.get_input_chat()
    try:
        body, rows = preview(text, user, chat, settings.rules_text)
    except TemplateError as error:
        return await event.edit(
            f"<b>{details['title']}</b>\nThis text can't be sent: {error}",
            buttons=buttons,
            link_preview=False,
        )
    await event.edit(body, buttons=rows or buttons, link_preview=False)


async def start_edit(event, chat_id: int, module: str) -> str:
    """Ask for the new text. Returns the session token, also in the Cancel button."""
    details = _details(module)
    if details["text"] is None:
        return ""
    message = await event.get_message()
    # The admin answers by replying to this prompt, so remember its id
    token = new_token()
    await event.client.db.open_edit_session_for_prompt(
        chat_id, event.sender_id, module, details["text"], message.id, token
    )
    cancel = Button.inline("❌ Cancel", data=_cancel_data(chat_id, module, token))
    await event.edit(
        f"<b>{details['title']}</b>\n{EDITOR_PROMPT}\n\n{EDITOR_HINT}",
        buttons=[[cancel]],
        link_preview=False,
    )
    return token


def _cancel_data(chat_id: int, module: str, token: str) -> bytes:
    from spr.panel import encode_callback

    return encode_callback(chat_id, module, "cancel", token)


async def cancel_edit(event, chat_id: int, module: str, token: str) -> bool:
    """Drop the pending session and show the module menu again"""
    if not token:
        return False
    used = await take_edit_session(event.client.db, token, chat_id, event.sender_id)
    await render_module(event, chat_id, module)
    return used


async def handle_editor_reply(event) -> bool:
    """Consume a message that answers an editor prompt. False if it is not one.

    The reply must be from the admin who opened the editor, in the
    editor's chat, and answer the prompt message."""
    message = await event.get_reply_message()
    if message is None or not getattr(event, "reply_to_msg_id", None):
        return False
    session = await event.client.db.find_edit_session_by_prompt(event.reply_to_msg_id)
    if session is None:
        return False
    # It answers one of our prompts, so it is ours whether or not it is allowed
    chat_id, user_id, module, field, token = session
    if event.chat_id != chat_id or event.sender_id != user_id:
        return True
    from spr.modules.settings_panel import is_panel_admin

    if not await is_panel_admin(event, chat_id):
        return True
    saved = await save_edit(
        event.client.db, token, chat_id, user_id, module, field, event.raw_text
    )
    if not saved:
        return True
    await message.edit(
        f"<b>{_details(module)['title']}</b>\nSaved.",
        buttons=menu_for(chat_id, module, await event.client.db.get_dashboard_settings(chat_id)),
        link_preview=False,
    )
    return True


@events.register(events.NewMessage(func=lambda event: event.reply_to_msg_id is not None))
async def editor_reply_handler(event):
    await handle_editor_reply(event)
