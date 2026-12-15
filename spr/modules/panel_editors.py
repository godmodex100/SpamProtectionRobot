"""Message modules: Welcome, Goodbye, Recurring and Personal Commands.

These render a module menu, toggle its enabled flag, and preview the
saved text with variables substituted. Sending welcome/goodbye messages
when members join is a later phase; this module only stores and previews."""
from spr.messages import TemplateError, preview, sample_user
from spr.panel import message_menu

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
