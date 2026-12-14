"""Panel-facing state: editor sessions and private-chat proof tokens.

SQL stays in spr/db.py; this module owns token lifetime rules."""
import secrets
from datetime import timedelta

from spr.db import utc_now
from spr.models import PanelEditSession, PanelProofToken

EDIT_SESSION_TTL = timedelta(minutes=15)
PROOF_TTL = timedelta(minutes=10)
TOKEN_LENGTH = 8


def new_token() -> str:
    """Short enough to fit in callback_data next to the chat ID."""
    return secrets.token_urlsafe(6)[:TOKEN_LENGTH]


async def open_edit_session(db, chat_id: int, user_id: int, module: str, field: str) -> str:
    """Start an editor. The admin is expected to send the new value next."""
    token = new_token()
    async with db._sessions.begin() as session:
        session.add(
            PanelEditSession(
                token=token,
                chat_id=chat_id,
                user_id=user_id,
                module=module,
                field=field,
                expires_at=utc_now() + EDIT_SESSION_TTL,
            )
        )
    return token


async def _valid_session(session, token: str, chat_id: int, user_id: int):
    """The session row, marked used, or None when it may not be used"""
    row = await session.get(PanelEditSession, token, with_for_update=True)
    if row is None or row.used_at is not None or row.expires_at <= utc_now():
        return None
    if row.chat_id != chat_id or row.user_id != user_id:
        return None
    row.used_at = utc_now()
    return row


async def take_edit_session(db, token: str, chat_id: int, user_id: int) -> bool:
    """True when this is the session's one valid use"""
    async with db._sessions.begin() as session:
        return await _valid_session(session, token, chat_id, user_id) is not None


async def save_edit(db, token, chat_id, user_id, module, field, value) -> bool:
    """Store the admin's new value if the session is still valid for it"""
    async with db._sessions.begin() as session:
        row = await _valid_session(session, token, chat_id, user_id)
        if row is None or row.module != module or row.field != field:
            return False
    await db.set_dashboard_fields(chat_id, **{field: value})
    return True


async def mint_proof(db, chat_id: int, user_id: int | None = None) -> str:
    """Proof for a `/start set_<token>` link. user_id None accepts any admin."""
    token = new_token()
    async with db._sessions.begin() as session:
        session.add(
            PanelProofToken(
                token=token,
                chat_id=chat_id,
                user_id=user_id,
                expires_at=utc_now() + PROOF_TTL,
            )
        )
    return token


async def redeem_proof(db, token: str, user_id: int) -> int | None:
    """The chat the token proves admin access to, or None"""
    async with db._sessions.begin() as session:
        row = await session.get(PanelProofToken, token, with_for_update=True)
        if row is None or row.used_at is not None or row.expires_at <= utc_now():
            return None
        if row.user_id is not None and row.user_id != user_id:
            return None
        row.used_at = utc_now()
        return row.chat_id


def proof_link(bot_username: str, token: str) -> str:
    return f"https://t.me/{bot_username}?start=set_{token}"
