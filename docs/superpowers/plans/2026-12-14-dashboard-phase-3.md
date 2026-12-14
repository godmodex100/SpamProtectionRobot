# Group Dashboard Phase 3 — Schema and State Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add the persistent state the dashboard needs: one `chat_dashboard_settings` row per chat, plus `panel_edit_sessions` and `panel_proof_tokens`, with a single Alembic migration `0008` and typed accessors in `spr/db.py`. Phase 3 changes no moderation behavior.

**Architecture:** New SQLAlchemy models in `spr/models.py`, one migration in `spr/migrations/versions/0008_group_dashboard.py`, accessors on `Database` in `spr/db.py`, and a thin panel-facing API in `spr/panel_state.py` that owns token minting, expiry, and single-use semantics. Watcher, ARQ, admin cache, and `spr/modules/manage.py` are untouched.

**Tech Stack:** Python 3.12, SQLAlchemy 2.1 async, asyncpg, Alembic, PostgreSQL 15+, `unittest`, existing `tests/fakes.py` (`DatabaseTestCase`).

**Spec:** `docs/superpowers/specs/2026-12-14-group-management-dashboard-design.md`

## Global Constraints

- Telethon only. No Pyrogram.
- All Telegram IDs are `BigInteger`; every table's primary key is the Telegram ID and none may create a sequence (`tests/test_db.py:155` asserts zero `pg_sequences`).
- All JSON columns are `JSONB`.
- Every column gets a Python default and a matching `server_default`, per `spr/models.py:1-10`.
- No watcher, ARQ, `AdminCache`, or `manage.py` behavior change in Phase 3. `tests/test_watcher.py` and `tests/test_manage.py` must pass unchanged.
- New settings must not alter spam/NSFW detection. Phase 3 stores values only.
- Migration must upgrade an existing 0007 database in place and downgrade back to 0007.
- `tests/test_db.py::MigrationTest::test_migrations_match_the_models` must stay green, so models and migration move in the same commit.
- Tokens and sessions are single-use and expire; expiry is checked on read, not by a background sweeper.
- DB tests require `DATABASE_URL`; a phase exit gate is not met while they skip (`docs/superpowers/specs/2026-12-14-group-management-dashboard-design.md:325-340`).
- Test command: `DATABASE_URL=... .\.venv\Scripts\python.exe -m unittest discover -s tests -t . -v`.

## Review Focus

- An existing 0007 database upgrading in place, with old chat rows keeping their behavior → test in Task 2.
- Unknown chat reading dashboard defaults without writing a row → test in Task 3.
- Two writers setting different columns of the same chat row at once → no lost update → test in Task 3.
- Expired or already-used edit token → rejected, never reused → test in Task 4.
- Expired or already-used proof token → rejected, never reused → test in Task 5.

---

### Task 1: Dashboard settings model

**Files:**
- Modify: `spr/models.py` (append after `SqliteImport`)
- Test: `tests/test_models.py` (create)

**Interfaces:**
- Produces:
  - `class ChatDashboardSettings(Base)` with table `chat_dashboard_settings`, primary key `chat_id: Mapped[int]`.
  - Non-null columns with defaults: `welcome_enabled` (True), `goodbye_enabled` (True), `recurring_enabled` (True), `custom_commands_enabled` (True), `language` (`"en"`), `ai_spam_scan_enabled` (True), `spam_action` (`"delete"`), `spam_sensitivity` (50), `nsfw_action` (`"delete"`), `scan_photos`, `scan_stickers`, `scan_gifs`, `scan_videos` (all True).
  - Nullable columns: `welcome_text`, `goodbye_text`, `welcome_buttons` (JSONB), `goodbye_buttons` (JSONB), `custom_commands` (JSONB), `rules_text`, `moderation` (JSONB, one object for the not-yet-built modules so Phase 7 needs no migration).

- [ ] **Step 1: Write the failing test**

`tests/test_models.py`:

```python
import unittest

from spr.models import ChatDashboardSettings


class ChatDashboardSettingsTest(unittest.TestCase):
    def test_defaults(self):
        row = ChatDashboardSettings(chat_id=-1001)
        self.assertTrue(row.welcome_enabled)
        self.assertTrue(row.goodbye_enabled)
        self.assertTrue(row.ai_spam_scan_enabled)
        self.assertEqual(row.spam_action, "delete")
        self.assertEqual(row.spam_sensitivity, 50)
        self.assertEqual(row.nsfw_action, "delete")
        self.assertEqual(row.language, "en")
        self.assertIsNone(row.welcome_text)
        self.assertIsNone(row.welcome_buttons)

    def test_every_media_type_is_scanned_by_default(self):
        row = ChatDashboardSettings(chat_id=-1001)
        self.assertTrue(row.scan_photos)
        self.assertTrue(row.scan_stickers)
        self.assertTrue(row.scan_gifs)
        self.assertTrue(row.scan_videos)
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.\.venv\Scripts\python.exe -m unittest tests.test_models -v`
Expected: FAIL with `ImportError: cannot import name 'ChatDashboardSettings'`.

- [ ] **Step 3: Add the model**

In `spr/models.py`, import `JSONB` from `sqlalchemy.dialects.postgresql` alongside `ARRAY`, and append:

```python
class ChatDashboardSettings(Base):
    """Dashboard settings of one chat. A row exists only after an admin saves
    something; unknown chats get defaults, like ChatSettings."""

    __tablename__ = "chat_dashboard_settings"

    chat_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=False)
    welcome_enabled: Mapped[bool] = mapped_column(Boolean, default=True, server_default=text("true"))
    goodbye_enabled: Mapped[bool] = mapped_column(Boolean, default=True, server_default=text("true"))
    welcome_text: Mapped[Optional[str]] = mapped_column(Text)
    goodbye_text: Mapped[Optional[str]] = mapped_column(Text)
    welcome_buttons: Mapped[Optional[list]] = mapped_column(JSONB)
    goodbye_buttons: Mapped[Optional[list]] = mapped_column(JSONB)
    recurring_enabled: Mapped[bool] = mapped_column(Boolean, default=True, server_default=text("true"))
    custom_commands_enabled: Mapped[bool] = mapped_column(Boolean, default=True, server_default=text("true"))
    custom_commands: Mapped[Optional[dict]] = mapped_column(JSONB)
    rules_text: Mapped[Optional[str]] = mapped_column(Text)
    language: Mapped[str] = mapped_column(Text, default="en", server_default=text("'en'"))
    ai_spam_scan_enabled: Mapped[bool] = mapped_column(Boolean, default=True, server_default=text("true"))
    spam_action: Mapped[str] = mapped_column(Text, default="delete", server_default=text("'delete'"))
    spam_sensitivity: Mapped[int] = mapped_column(SmallInteger, default=50, server_default=text("50"))
    nsfw_action: Mapped[str] = mapped_column(Text, default="delete", server_default=text("'delete'"))
    scan_photos: Mapped[bool] = mapped_column(Boolean, default=True, server_default=text("true"))
    scan_stickers: Mapped[bool] = mapped_column(Boolean, default=True, server_default=text("true"))
    scan_gifs: Mapped[bool] = mapped_column(Boolean, default=True, server_default=text("true"))
    scan_videos: Mapped[bool] = mapped_column(Boolean, default=True, server_default=text("true"))
    moderation: Mapped[Optional[dict]] = mapped_column(JSONB)
```

- [ ] **Step 4: Run test to verify it passes**

Run: `.\.venv\Scripts\python.exe -m unittest tests.test_models -v`
Expected: PASS, 2 tests.

- [ ] **Step 5: Commit**

```bash
git add spr/models.py tests/test_models.py
git commit -m "feat: add dashboard settings model"
```

---

### Task 2: Alembic migration 0008

**Files:**
- Create: `spr/migrations/versions/0008_group_dashboard.py`
- Modify: `spr/models.py` (add `PanelEditSession`, `PanelProofToken`)
- Test: `tests/test_db.py` (append to `MigrationTest`)

**Interfaces:**
- Consumes: `ChatDashboardSettings` from Task 1.
- Produces: revision `0008`, `down_revision = "0007"`, creating `chat_dashboard_settings` (Task 1 columns), `panel_edit_sessions`, and `panel_proof_tokens`.

- [ ] **Step 1: Write the failing test**

Append to `MigrationTest` in `tests/test_db.py`:

```python
    async def test_dashboard_tables_exist_and_old_rows_still_work(self):
        await self.db.add_spam_prediction(1, 5)
        await self.db.set_chat_feature(-1001, "spam", False)
        for table in ("chat_dashboard_settings", "panel_edit_sessions", "panel_proof_tokens"):
            self.assertIsNotNone(await self.sql(f"SELECT to_regclass('public.{table}')"))
        self.assertFalse((await self.db.get_chat_settings(-1001)).spam_enabled)
        self.assertEqual(await self.count("chat_dashboard_settings"), 0)
```

- [ ] **Step 2: Run test to verify it fails**

Run: `DATABASE_URL=... .\.venv\Scripts\python.exe -m unittest tests.test_db.MigrationTest -v`
Expected: FAIL, `to_regclass` returns `None` for `chat_dashboard_settings`.

- [ ] **Step 3: Write the migration**

Create `spr/migrations/versions/0008_group_dashboard.py`:

```python
"""group dashboard

Revision ID: 0008
Revises: 0007
Create Date: 2026-12-14 12:00:00.000000
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB


revision = '0008'
down_revision = '0007'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'chat_dashboard_settings',
        sa.Column('chat_id', sa.BigInteger(), autoincrement=False, nullable=False),
        sa.Column('welcome_enabled', sa.Boolean(), server_default=sa.text('true'), nullable=False),
        sa.Column('goodbye_enabled', sa.Boolean(), server_default=sa.text('true'), nullable=False),
        sa.Column('welcome_text', sa.Text(), nullable=True),
        sa.Column('goodbye_text', sa.Text(), nullable=True),
        sa.Column('welcome_buttons', JSONB(), nullable=True),
        sa.Column('goodbye_buttons', JSONB(), nullable=True),
        sa.Column('recurring_enabled', sa.Boolean(), server_default=sa.text('true'), nullable=False),
        sa.Column('custom_commands_enabled', sa.Boolean(), server_default=sa.text('true'), nullable=False),
        sa.Column('custom_commands', JSONB(), nullable=True),
        sa.Column('rules_text', sa.Text(), nullable=True),
        sa.Column('language', sa.Text(), server_default=sa.text("'en'"), nullable=False),
        sa.Column('ai_spam_scan_enabled', sa.Boolean(), server_default=sa.text('true'), nullable=False),
        sa.Column('spam_action', sa.Text(), server_default=sa.text("'delete'"), nullable=False),
        sa.Column('spam_sensitivity', sa.SmallInteger(), server_default=sa.text('50'), nullable=False),
        sa.Column('nsfw_action', sa.Text(), server_default=sa.text("'delete'"), nullable=False),
        sa.Column('scan_photos', sa.Boolean(), server_default=sa.text('true'), nullable=False),
        sa.Column('scan_stickers', sa.Boolean(), server_default=sa.text('true'), nullable=False),
        sa.Column('scan_gifs', sa.Boolean(), server_default=sa.text('true'), nullable=False),
        sa.Column('scan_videos', sa.Boolean(), server_default=sa.text('true'), nullable=False),
        sa.Column('moderation', JSONB(), nullable=True),
        sa.PrimaryKeyConstraint('chat_id'),
    )
    op.create_table(
        'panel_edit_sessions',
        sa.Column('token', sa.Text(), nullable=False),
        sa.Column('chat_id', sa.BigInteger(), nullable=False),
        sa.Column('user_id', sa.BigInteger(), nullable=False),
        sa.Column('module', sa.Text(), nullable=False),
        sa.Column('field', sa.Text(), nullable=False),
        sa.Column('state', JSONB(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('used_at', sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint('token'),
    )
    op.create_index('ix_panel_edit_sessions_expires_at', 'panel_edit_sessions', ['expires_at'])
    op.create_table(
        'panel_proof_tokens',
        sa.Column('token', sa.Text(), nullable=False),
        sa.Column('chat_id', sa.BigInteger(), nullable=False),
        sa.Column('user_id', sa.BigInteger(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('used_at', sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint('token'),
    )
    op.create_index('ix_panel_proof_tokens_expires_at', 'panel_proof_tokens', ['expires_at'])


def downgrade():
    op.drop_index('ix_panel_proof_tokens_expires_at', table_name='panel_proof_tokens')
    op.drop_table('panel_proof_tokens')
    op.drop_index('ix_panel_edit_sessions_expires_at', table_name='panel_edit_sessions')
    op.drop_table('panel_edit_sessions')
    op.drop_table('chat_dashboard_settings')
```

- [ ] **Step 4: Add the session and token models**

`test_migrations_match_the_models` compares `Base.metadata` against the migrated schema in the same run, so the two tables need models now. Append to `spr/models.py`:

```python
class PanelEditSession(Base):
    """One open editor: the admin is expected to send the new value next.
    `token` is what goes in callback_data, so it stays short. Single use."""

    __tablename__ = "panel_edit_sessions"

    token: Mapped[str] = mapped_column(Text, primary_key=True)
    chat_id: Mapped[int] = mapped_column(BigInteger)
    user_id: Mapped[int] = mapped_column(BigInteger)
    module: Mapped[str] = mapped_column(Text)
    field: Mapped[str] = mapped_column(Text)
    state: Mapped[Optional[dict]] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, server_default=text("now()")
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    used_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))


class PanelProofToken(Base):
    """Single-use `/start set_<token>` link that proves an admin opened the
    dashboard in this chat, so anonymous admins can continue in private chat."""

    __tablename__ = "panel_proof_tokens"

    token: Mapped[str] = mapped_column(Text, primary_key=True)
    chat_id: Mapped[int] = mapped_column(BigInteger)
    user_id: Mapped[Optional[int]] = mapped_column(BigInteger)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, server_default=text("now()")
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    used_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
```

- [ ] **Step 5: Run the migration tests**

Run: `DATABASE_URL=... .\.venv\Scripts\python.exe -m unittest tests.test_db.MigrationTest -v`
Expected: PASS, including `test_migrations_match_the_models` and the existing `test_downgrade_and_upgrade_again`.

- [ ] **Step 6: Commit**

```bash
git add spr/models.py spr/migrations/versions/0008_group_dashboard.py tests/test_db.py
git commit -m "feat: add dashboard settings migration"
```

---

### Task 3: Settings accessors in `spr/db.py`

**Files:**
- Modify: `spr/db.py` (add dataclass near `ChatSettings`, add methods in the `# Chats` section)
- Test: `tests/test_db.py` (append class)

**Interfaces:**
- Consumes: `ChatDashboardSettings` from Task 1.
- Produces:
  - `@dataclass(frozen=True) class DashboardSettings` mirroring every `ChatDashboardSettings` column except `chat_id`, all with defaults.
  - `async def get_dashboard_settings(self, chat_id: int) -> DashboardSettings` — read-only, no row created.
  - `async def set_dashboard_fields(self, chat_id: int, **fields) -> None` — writes only the given columns in one locked row update; raises `KeyError` on an unknown column name.

- [ ] **Step 1: Write the failing test**

Append to `tests/test_db.py`:

```python
class DashboardSettingsTest(DatabaseTestCase):
    async def test_unknown_chat_gets_defaults_and_stores_nothing(self):
        settings = await self.db.get_dashboard_settings(-1001)
        self.assertTrue(settings.ai_spam_scan_enabled)
        self.assertEqual(settings.spam_action, "delete")
        self.assertEqual(await self.count("chat_dashboard_settings"), 0)

    async def test_writes_read_back(self):
        await self.db.set_dashboard_fields(-1001, spam_sensitivity=75, welcome_text="hi")
        settings = await self.db.get_dashboard_settings(-1001)
        self.assertEqual(settings.spam_sensitivity, 75)
        self.assertEqual(settings.welcome_text, "hi")
        self.assertTrue(settings.scan_photos)

    async def test_different_columns_at_once_do_not_overwrite_each_other(self):
        await asyncio.gather(
            self.db.set_dashboard_fields(-1001, spam_sensitivity=75),
            self.db.set_dashboard_fields(-1001, welcome_text="hi"),
        )
        settings = await self.db.get_dashboard_settings(-1001)
        self.assertEqual(settings.spam_sensitivity, 75)
        self.assertEqual(settings.welcome_text, "hi")

    async def test_unknown_column_is_rejected(self):
        with self.assertRaises(KeyError):
            await self.db.set_dashboard_fields(-1001, not_a_column=True)
```

`asyncio` is already imported at the top of `tests/test_db.py`.

- [ ] **Step 2: Run test to verify it fails**

Run: `DATABASE_URL=... .\.venv\Scripts\python.exe -m unittest tests.test_db.DashboardSettingsTest -v`
Expected: FAIL with `AttributeError: 'Database' object has no attribute 'get_dashboard_settings'`.

- [ ] **Step 3: Add the dataclass and accessors**

In `spr/db.py`, after `ChatSettings`, add:

```python
@dataclass(frozen=True)
class DashboardSettings:
    """Dashboard settings of a chat. Defaults for unknown chats."""

    welcome_enabled: bool = True
    goodbye_enabled: bool = True
    welcome_text: Optional[str] = None
    goodbye_text: Optional[str] = None
    welcome_buttons: Optional[list] = None
    goodbye_buttons: Optional[list] = None
    recurring_enabled: bool = True
    custom_commands_enabled: bool = True
    custom_commands: Optional[dict] = None
    rules_text: Optional[str] = None
    language: str = "en"
    ai_spam_scan_enabled: bool = True
    spam_action: str = "delete"
    spam_sensitivity: int = 50
    nsfw_action: str = "delete"
    scan_photos: bool = True
    scan_stickers: bool = True
    scan_gifs: bool = True
    scan_videos: bool = True
    moderation: Optional[dict] = None
```

In the `# Chats` section of `Database`, after `set_chat_feature`:

```python
    async def get_dashboard_settings(self, chat_id: int) -> DashboardSettings:
        """Read-only: unknown chats get the defaults and are not stored"""
        async with self._sessions() as session:
            row = await session.get(ChatDashboardSettings, chat_id)
        if row is None:
            return DashboardSettings()
        return DashboardSettings(
            **{
                column.key: getattr(row, column.key)
                for column in ChatDashboardSettings.__table__.columns
                if column.key != "chat_id"
            }
        )

    async def set_dashboard_fields(self, chat_id: int, **fields) -> None:
        """Write only the given columns, so two admins editing different
        fields at once do not overwrite each other"""
        columns = set(ChatDashboardSettings.__table__.columns.keys()) - {"chat_id"}
        unknown = set(fields) - columns
        if unknown:
            raise KeyError(f"Unknown dashboard settings: {sorted(unknown)}")
        async with self._sessions.begin() as session:
            row = await _lock_or_create(session, ChatDashboardSettings, chat_id)
            for name, value in fields.items():
                setattr(row, name, value)
```

Import `ChatDashboardSettings` in the existing `from spr.models import ...` line.

- [ ] **Step 4: Run test to verify it passes**

Run: `DATABASE_URL=... .\.venv\Scripts\python.exe -m unittest tests.test_db.DashboardSettingsTest -v`
Expected: PASS, 4 tests.

- [ ] **Step 5: Commit**

```bash
git add spr/db.py tests/test_db.py
git commit -m "feat: add dashboard settings accessors"
```

---

### Task 4: Edit sessions in `spr/panel_state.py`

**Files:**
- Create: `spr/panel_state.py`
- Test: `tests/test_panel_state.py` (create)

**Interfaces:**
- Consumes: `Database.set_dashboard_fields`, `ChatDashboardSettings` columns (Task 3).
- Produces:
  - `EDIT_SESSION_TTL = timedelta(minutes=15)`
  - `async def open_edit_session(db, chat_id: int, user_id: int, module: str, field: str) -> str` — returns an 8-character token.
  - `async def take_edit_session(db, token: str, chat_id: int, user_id: int) -> bool` — `True` only when the token is unexpired, unused, and matches chat and user; marks it used in the same transaction.
  - `async def save_edit(db, token, chat_id, user_id, module, field, value) -> bool` — validates and consumes the session, then writes the field; `False` if the session was not valid.

- [ ] **Step 1: Write the failing test**

`tests/test_panel_state.py`:

```python
from datetime import timedelta

from spr.panel_state import (EDIT_SESSION_TTL, open_edit_session, save_edit,
                             take_edit_session)
from tests.fakes import DatabaseTestCase


class EditSessionTest(DatabaseTestCase):
    async def test_token_round_trip(self):
        token = await open_edit_session(self.db, -1001, 7, "welcome", "text")
        self.assertEqual(len(token), 8)
        self.assertTrue(await take_edit_session(self.db, token, -1001, 7))

    async def test_token_is_single_use(self):
        token = await open_edit_session(self.db, -1001, 7, "welcome", "text")
        self.assertTrue(await take_edit_session(self.db, token, -1001, 7))
        self.assertFalse(await take_edit_session(self.db, token, -1001, 7))

    async def test_wrong_chat_or_user_is_rejected(self):
        token = await open_edit_session(self.db, -1001, 7, "welcome", "text")
        self.assertFalse(await take_edit_session(self.db, token, -1002, 7))
        self.assertFalse(await take_edit_session(self.db, token, -1001, 8))

    async def test_expired_token_is_rejected(self):
        token = await open_edit_session(self.db, -1001, 7, "welcome", "text")
        await self.sql(
            "UPDATE panel_edit_sessions SET expires_at = now() - interval '1 second' "
            f"WHERE token = '{token}'"
        )
        self.assertFalse(await take_edit_session(self.db, token, -1001, 7))

    async def test_unknown_token_is_rejected(self):
        self.assertFalse(await take_edit_session(self.db, "notatoken", -1001, 7))

    async def test_save_edit_writes_the_value(self):
        token = await open_edit_session(self.db, -1001, 7, "welcome", "welcome_text")
        self.assertTrue(await save_edit(self.db, token, -1001, 7, "welcome", "welcome_text", "hello"))
        self.assertEqual((await self.db.get_dashboard_settings(-1001)).welcome_text, "hello")

    async def test_save_edit_with_a_used_token_writes_nothing(self):
        token = await open_edit_session(self.db, -1001, 7, "welcome", "welcome_text")
        await take_edit_session(self.db, token, -1001, 7)
        self.assertFalse(await save_edit(self.db, token, -1001, 7, "welcome", "welcome_text", "hello"))
        self.assertIsNone((await self.db.get_dashboard_settings(-1001)).welcome_text)

    def test_ttl_is_short(self):
        self.assertEqual(EDIT_SESSION_TTL, timedelta(minutes=15))
```

- [ ] **Step 2: Run test to verify it fails**

Run: `DATABASE_URL=... .\.venv\Scripts\python.exe -m unittest tests.test_panel_state -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'spr.panel_state'`.

- [ ] **Step 3: Write `spr/panel_state.py`**

```python
"""Panel-facing state: editor sessions and private-chat proof tokens.

SQL stays in spr/db.py; this module owns token lifetime rules."""
import secrets
from datetime import timedelta

from spr.db import utc_now
from spr.models import PanelEditSession

EDIT_SESSION_TTL = timedelta(minutes=15)
TOKEN_LENGTH = 8


def new_token() -> str:
    return secrets.token_urlsafe(6)[:TOKEN_LENGTH]


async def open_edit_session(db, chat_id: int, user_id: int, module: str, field: str) -> str:
    """Start an editor. The token goes in callback_data, so it stays short."""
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
        await session.flush()
    await db.set_dashboard_fields(chat_id, **{field: value})
    return True
```

`PanelEditSession` is imported at the top: `from spr.models import PanelEditSession` (`spr/db.py` already imports models, so there is no cycle back into `panel_state`).

- [ ] **Step 4: Run test to verify it passes**

Run: `DATABASE_URL=... .\.venv\Scripts\python.exe -m unittest tests.test_panel_state -v`
Expected: PASS, 8 tests.

- [ ] **Step 5: Commit**

```bash
git add spr/panel_state.py tests/test_panel_state.py
git commit -m "feat: add panel edit sessions"
```

---

### Task 5: Proof tokens for the private-chat flow

**Files:**
- Modify: `spr/panel_state.py`
- Test: `tests/test_panel_state.py` (append class)

**Interfaces:**
- Consumes: Task 4's module.
- Produces:
  - `PROOF_TTL = timedelta(minutes=10)`
  - `async def mint_proof(db, chat_id: int, user_id: int | None = None) -> str`
  - `async def redeem_proof(db, token: str, user_id: int) -> int | None` — the `chat_id` when the token was valid and unused, else `None`; marks it used in the same transaction.
  - `def proof_link(bot_username: str, token: str) -> str` — `https://t.me/<bot_username>?start=set_<token>`.

- [ ] **Step 1: Write the failing test**

Append to `tests/test_panel_state.py`:

```python
from spr.panel_state import PROOF_TTL, mint_proof, proof_link, redeem_proof


class ProofTokenTest(DatabaseTestCase):
    async def test_redeem_returns_the_chat(self):
        token = await mint_proof(self.db, -1001)
        self.assertEqual(await redeem_proof(self.db, token, 7), -1001)

    async def test_token_is_single_use(self):
        token = await mint_proof(self.db, -1001)
        await redeem_proof(self.db, token, 7)
        self.assertIsNone(await redeem_proof(self.db, token, 7))

    async def test_bound_to_the_named_admin(self):
        token = await mint_proof(self.db, -1001, user_id=7)
        self.assertIsNone(await redeem_proof(self.db, token, 8))
        self.assertEqual(await redeem_proof(self.db, token, 7), -1001)

    async def test_unknown_token_is_rejected(self):
        self.assertIsNone(await redeem_proof(self.db, "wrong", 7))

    async def test_expired_token_is_rejected(self):
        token = await mint_proof(self.db, -1001)
        await self.sql(
            "UPDATE panel_proof_tokens SET expires_at = now() - interval '1 second' "
            f"WHERE token = '{token}'"
        )
        self.assertIsNone(await redeem_proof(self.db, token, 7))

    def test_link_and_ttl(self):
        self.assertEqual(proof_link("mybot", "abc12345"), "https://t.me/mybot?start=set_abc12345")
        self.assertEqual(PROOF_TTL, timedelta(minutes=10))
```

- [ ] **Step 2: Run test to verify it fails**

Run: `DATABASE_URL=... .\.venv\Scripts\python.exe -m unittest tests.test_panel_state.ProofTokenTest -v`
Expected: FAIL with `ImportError: cannot import name 'mint_proof'`.

- [ ] **Step 3: Add the proof token functions**

Append to `spr/panel_state.py`:

```python
PROOF_TTL = timedelta(minutes=10)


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
```

Import `PanelProofToken` at the top with `PanelEditSession`, and `timedelta` with the existing datetime import.

- [ ] **Step 4: Run test to verify it passes**

Run: `DATABASE_URL=... .\.venv\Scripts\python.exe -m unittest tests.test_panel_state -v`
Expected: PASS, 14 tests.

- [ ] **Step 5: Commit**

```bash
git add spr/panel_state.py tests/test_panel_state.py
git commit -m "feat: add dashboard proof tokens"
```

---

### Task 6: Phase 3 verification

**Files:** none.

- [ ] **Step 1: Run the full suite with a real database**

Run: `DATABASE_URL=... .\.venv\Scripts\python.exe -m unittest discover -s tests -t . -v`
Expected: PASS with zero skips for `DatabaseTestCase`. Record the count.

- [ ] **Step 2: Upgrade a real pre-0008 database**

Run against a database still at 0007: `.\.venv\Scripts\python.exe -m alembic upgrade head` with `DATABASE_URL` set, then confirm `SELECT version_num FROM alembic_version` returns `0008` and `SELECT count(*) FROM chat_dashboard_settings` returns `0`. Expected: no error, old chat settings unchanged.

- [ ] **Step 3: Report and stop**

Report test counts, the migration result, and the review findings. Do not start Phase 4 without approval.

---
