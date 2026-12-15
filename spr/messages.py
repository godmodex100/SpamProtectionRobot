"""Welcome/goodbye/recurring templates: variables, custom buttons, preview.

The admin writes plain text. `{VARIABLE}` is replaced at send time and
`[Label - https://url]` lines become URL buttons. Everything the admin
typed is escaped, so a template can never inject HTML."""
import re

from telethon import Button
from telethon.tl import types

from spr.core.entities import display_name, get_username, mention
from spr.core.formatting import esc

VARIABLES = (
    "ID",
    "NAME",
    "SURNAME",
    "NAMESURNAME",
    "USERNAME",
    "MENTION",
    "GROUPNAME",
    "RULES",
)

MAX_BUTTONS = 20
MAX_LABEL = 64
MAX_URL = 512

# A whole line that is only one button: [Label - https://url]
_BUTTON_LINE = re.compile(r"^\[(.*)\]$")
# Splits one button row into buttons; `&&` keeps them on the same row
_BUTTON_SEPARATOR = "&&"
# Escaped brackets that must stay literal text
_ESCAPED_OPEN = "\\["
_ESCAPED_CLOSE = "\\]"


class TemplateError(ValueError):
    """The admin's template cannot be sent as written."""


def _split_button(fragment: str):
    """(label, url) from one `Label - https://url` fragment"""
    label, separator, url = fragment.rpartition(" - ")
    if not separator:
        raise TemplateError(
            "A button must look like [Label - https://example.com]. "
            "Use \\[ and \\] for a literal bracket."
        )
    label, url = label.strip(), url.strip()
    if not label:
        raise TemplateError("A button needs a label before the URL.")
    if len(label) > MAX_LABEL:
        raise TemplateError(f"A button label can be at most {MAX_LABEL} characters.")
    if not url.startswith("https://"):
        raise TemplateError("A button link must start with https://")
    if len(url) > MAX_URL:
        raise TemplateError(f"A button link can be at most {MAX_URL} characters.")
    return label, url


def parse_template(text: str):
    """(body, button rows). Raises TemplateError for input that cannot be sent."""
    body_lines = []
    rows = []
    total = 0
    for line in (text or "").splitlines():
        match = _BUTTON_LINE.fullmatch(line.strip())
        if match is None:
            body_lines.append(line)
            continue
        row = []
        for fragment in match.group(1).split(_BUTTON_SEPARATOR):
            # `a && [B - url]`: the outer brackets were already removed once
            fragment = fragment.strip()
            if fragment.startswith("["):
                fragment = fragment[1:]
            if fragment.endswith("]"):
                fragment = fragment[:-1]
            total += 1
            if total > MAX_BUTTONS:
                raise TemplateError(f"A message can have at most {MAX_BUTTONS} buttons.")
            row.append(_split_button(fragment.strip()))
        rows.append(row)
    body = "\n".join(body_lines).strip()
    # The admin escaped these so they stay text, not buttons
    body = body.replace(_ESCAPED_OPEN, "[").replace(_ESCAPED_CLOSE, "]")
    return body, rows


def _plain(value) -> str:
    return "" if value is None else str(value)


def _values(user, chat, rules) -> dict:
    """Already-escaped replacements, so {MENTION} can carry its own link"""
    username = get_username(user) if user is not None else None
    return {
        "ID": _plain(getattr(user, "id", None)),
        "NAME": esc(_plain(getattr(user, "first_name", None))),
        "SURNAME": esc(_plain(getattr(user, "last_name", None))),
        "NAMESURNAME": esc(display_name(user) if user is not None else ""),
        "USERNAME": esc("@" + username) if username else "",
        "MENTION": mention(user) if user is not None else "",
        "GROUPNAME": esc(_plain(getattr(chat, "title", None))),
        "RULES": esc(_plain(rules)),
    }


def render_body(body: str, user, chat, rules: str | None) -> str:
    """Telegram HTML for the message body, with every variable replaced"""
    # Escape first: whatever the admin typed is text, never markup
    html = esc(body or "")
    # Then restore the brackets the admin escaped
    html = html.replace(_ESCAPED_OPEN, "[").replace(_ESCAPED_CLOSE, "]")
    for name, value in _values(user, chat, rules).items():
        html = html.replace("{" + name + "}", value)
    return html


def render_buttons(rows) -> list:
    """Telethon button rows from parse_template's output"""
    return [[Button.url(label, url) for label, url in row] for row in rows]


def preview(text: str, user, chat, rules: str | None):
    """(html, buttons) for an admin preview. Raises TemplateError."""
    body, rows = parse_template(text)
    return render_body(body, user, chat, rules), render_buttons(rows)


def sample_user(user):
    """The user a preview shows: the admin themselves, or a stand-in in DMs"""
    if isinstance(user, types.User):
        return user
    return types.User(
        id=1, first_name="John", last_name="Doe", username="johndoe", access_hash=1
    )
