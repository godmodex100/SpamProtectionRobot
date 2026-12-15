# Group Dashboard Phase 2 — Menu Shell Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add the Telethon `/settings` inline dashboard shell: entry prompt, main dashboard, Other page, compact callback parser, admin checks, and tests. Phase 2 does not change any stored settings.

**Architecture:** Add a focused `spr/panel.py` for callback encoding and menu builders, and `spr/modules/settings_panel.py` for handlers. Keep SQL and existing feature logic untouched. Replace the old text `/settings` handler and exclude the panel `/start` case from the existing start handler.

**Tech Stack:** Python 3.12, Telethon 1.45.0, `unittest`, existing `tests/fakes.py`.

**Spec:** `docs/superpowers/specs/2026-12-14-group-management-dashboard-design.md`

## Global Constraints

- Use Telethon only. Do not add Pyrogram.
- Every callback must edit the existing message; do not send a new dashboard message.
- Every callback must verify admin rights before changing or navigating menu state.
- Callback data format: `set:<chat_id>:<module>:<action>:<val>`.
- Callback data must stay under 64 bytes for every generated button.
- Do not include Regulation, Captcha, Alphabets, Checks, or Tag buttons.
- Anonymous admins see only the private-chat entry button.
- Phase 2 is UI navigation only. No schema changes and no setting writes.
- Lang and Close can be placeholders in Phase 2; Other must navigate to the supplied page.
- Keep existing AI spam and NSFW engines unchanged.
- Existing test command: `.\.venv\Scripts\python.exe -m unittest discover -s tests -t . -v`.

## Review Focus

- Malformed or crafted callback bytes → reject without edit or crash; test in Task 1.
- Callback data over 64 bytes → never emitted by any menu builder; test in Task 2.
- Non-admin callback → answer with denial and do not edit; test in Task 3.
- Anonymous admin `/settings` → never receives “Open here”; test in Task 4.
- Two `/start` handlers matching one event → dashboard start must be mutually exclusive; test in Task 5.

---

### Task 1: Compact callback codec

**Files:**
- Create: `spr/panel.py`
- Create: `tests/test_panel.py`

**Interfaces:**
- Consumes: nothing.
- Produces:
  - `PanelCallback` dataclass with `chat_id: int`, `module: str`, `action: str`, `value: str`.
  - `encode_callback(chat_id: int, module: str, action: str, value: str = "") -> bytes`.
  - `decode_callback(data: bytes) -> PanelCallback | None`.
  - `panel_button(text: str, chat_id: int, module: str, action: str, value: str = "")` returns a Telethon `Button.inline`.

- [ ] **Step 1: Write failing codec tests**

Create `tests/test_panel.py` with:

```python
import unittest

from spr.panel import decode_callback, encode_callback


class PanelCallbackTest(unittest.TestCase):
    def test_round_trip(self):
        raw = encode_callback(-1001234567890, "aispam", "sens", "75")
        self.assertEqual(
            decode_callback(raw).__dict__,
            {"chat_id": -1001234567890, "module": "aispam", "action": "sens", "value": "75"},
        )

    def test_empty_value(self):
        raw = encode_callback(-1001234567890, "main", "menu")
        self.assertEqual(decode_callback(raw).value, "")

    def test_rejects_bad_data(self):
        for raw in (b"", b"help_back", b"set:x:main:open:", b"set:1:main", b"set:1:main:open:v:extra", b"set:1:main:open:\xff"):
            with self.subTest(raw=raw):
                self.assertIsNone(decode_callback(raw))

    def test_encoded_data_fits_telegram_limit(self):
        raw = encode_callback(-1001234567890, "welcome", "edit", "a1b2c3d4")
        self.assertLessEqual(len(raw), 64)
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.\.venv\Scripts\python.exe -m unittest tests.test_panel -v`

Expected: FAIL with `ModuleNotFoundError: No module named 'spr.panel'`.

- [ ] **Step 3: Implement `spr/panel.py`**

Implement exact signatures from Interfaces. Rules:
- encode as UTF-8 ASCII with colon separators.
- `chat_id` must parse as int; reject non-int on decode.
- `module`, `action`, `value` must contain only `[a-z0-9_]` (value may be empty).
- decode accepts both `bytes` and `str`; rejects anything else.
- `panel_button()` wraps Telethon `Button.inline(text, data=encode_callback(...))`.

- [ ] **Step 4: Run test to verify it passes**

Run: `.\.venv\Scripts\python.exe -m unittest tests.test_panel -v`

Expected: PASS (4 tests).

- [ ] **Step 5: Commit**

```bash
git add spr/panel.py tests/test_panel.py
git commit -m "feat: add compact dashboard callback codec"
```

---

### Task 2: Menu builders for main and Other pages

**Files:**
- Modify: `spr/panel.py`
- Modify: `tests/test_panel.py`

**Interfaces:**
- Consumes: `panel_button()` from Task 1.
- Produces:
  - `main_menu(chat_id: int) -> list[list]`
  - `other_menu(chat_id: int) -> list[list]`
  - `entry_menu(chat_id: int, bot_username: str, anonymous: bool = False) -> list[list]`
  - `MAIN_TEXT = "<b>Group Settings</b>\nChoose a module below. Changes apply to this chat."`
  - `ENTRY_TEXT = "Where do you want to open the settings menu?"`
  - `ENTRY_TEXT_ANONYMOUS = "Open the settings menu in private chat."`

- [ ] **Step 1: Write failing menu tests**

Append to `tests/test_panel.py`:

```python
from spr.panel import (ENTRY_TEXT, ENTRY_TEXT_ANONYMOUS, MAIN_TEXT,
                       entry_menu, main_menu, other_menu)


class MenuTest(unittest.TestCase):
    def button_texts(self, rows):
        return [[button.text for button in row] for row in rows]

    def test_main_menu_exact_layout(self):
        rows = self.button_texts(main_menu(-1001))
        self.assertEqual(rows[0], ["💬 Welcome", "📨 Anti-Spam"])
        self.assertEqual(rows[6], ["📬 Approval mode"])
        self.assertEqual(rows[7], ["🗑️ Deleting Messages"])
        self.assertEqual(rows[8], ["🇬🇧 Lang", "✅ Close", "▶️ Other"])

    def test_other_menu_exact_layout(self):
        rows = self.button_texts(other_menu(-1001))
        self.assertEqual(rows[0], ["🔤 Banned Words"])
        self.assertEqual(rows[5], ["🤖 AI Anti-Spam", "🛡️ AI NSFW Scan"])
        self.assertEqual(rows[7], ["◀️ Back", "✅ Close", "🇬🇧 Lang"])

    def test_entry_hides_open_here_for_anonymous(self):
        rows = self.button_texts(entry_menu(-1001, "testbot", anonymous=False))
        self.assertEqual(rows[0][0].text, "👥 Open here")
        rows = self.button_texts(entry_menu(-1001, "testbot", anonymous=True))
        self.assertEqual([b.text for row in rows for b in row], ["👤 Open in Private Chat"])

    def test_all_callback_data_fits_64_bytes(self):
        for rows in (main_menu(-1001234567890), other_menu(-1001234567890), entry_menu(-1001234567890, "testbot")):
            for row in rows:
                for button in row:
                    if hasattr(button, "data"):
                        self.assertLessEqual(len(button.data), 64)

    def test_entry_private_url(self):
        button = entry_menu(-1001, "testbot")[1][0]
        self.assertEqual(button.url, "https://t.me/testbot?start=set_-1001")
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.\.venv\Scripts\python.exe -m unittest tests.test_panel.MenuTest -v`

Expected: FAIL for missing menu functions.

- [ ] **Step 3: Implement menu builders**

Use `panel_button()` for inline buttons and Telethon `Button.url()` for the private link. Follow supplied spec exactly:
- Main rows 1-6 are two columns.
- Main approval and deleting messages rows are full width.
- Main footer has Lang / Close / Other.
- Other rows 1-5 and 7 are full width; row 6 has AI Anti-Spam and AI NSFW.
- Other footer has Back / Close / Lang.
- Do not add forbidden buttons.

- [ ] **Step 4: Run tests**

Run: `.\.venv\Scripts\python.exe -m unittest tests.test_panel -v`

Expected: PASS (9 tests).

- [ ] **Step 5: Commit**

```bash
git add spr/panel.py tests/test_panel.py
git commit -m "feat: add dashboard menu builders"
```

---

### Task 3: Callback router and admin gate

**Files:**
- Create: `spr/modules/settings_panel.py`
- Create: `tests/test_settings_panel.py`

**Interfaces:**
- Consumes: `decode_callback`, `main_menu`, `other_menu`, `MAIN_TEXT` from `spr/panel.py`; `AdminCache.is_privileged()`.
- Produces:
  - `settings_command(event)` — `/settings` in group.
  - `panel_callback(event)` — handler for callbacks starting `set:`.
  - `render_main(event, chat_id: int)` — edits callback message into main menu.
  - `render_other(event, chat_id: int)` — edits callback message into Other page.

- [ ] **Step 1: Write failing router tests**

Create `tests/test_settings_panel.py`:

```python
import unittest

from spr.modules.settings_panel import panel_callback
from tests.fakes import (ADMIN_ID, FakeCallbackEvent, FakeClient,
                         make_user, setup_bot_username)


class PanelCallbackTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        setup_bot_username()
        self.client = FakeClient()
        self.client.participants[-1001] = [(ADMIN_ID, object())]

    async def test_non_admin_is_denied_without_edit(self):
        event = FakeCallbackEvent(self.client, 999, b"set:-1001:main:open:")
        await panel_callback(event)
        self.assertEqual(event.edits, [])
        self.assertEqual(event.answers, ["You don't have enough permissions"])

    async def test_admin_can_open_other_and_back(self):
        self.client.settings.sudoers = frozenset({ADMIN_ID})
        event = FakeCallbackEvent(self.client, ADMIN_ID, b"set:-1001:other:menu:")
        await panel_callback(event)
        self.assertIn("Group Settings", event.edits[-1][0])
        self.assertEqual(event.edits[-1][1]["buttons"][0][0].text, "🔤 Banned Words")

        event2 = FakeCallbackEvent(self.client, ADMIN_ID, b"set:-1001:main:menu:")
        await panel_callback(event2)
        self.assertEqual(event2.edits[-1][1]["buttons"][0][0].text, "💬 Welcome")

    async def test_bad_callback_is_ignored(self):
        event = FakeCallbackEvent(self.client, ADMIN_ID, b"set:bad:main:open:")
        await panel_callback(event)
        self.assertEqual(event.edits, [])
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.\.venv\Scripts\python.exe -m unittest tests.test_settings_panel -v`

Expected: FAIL for missing module.

- [ ] **Step 3: Implement router**

Rules:
- `panel_callback` first calls `await event.answer()` for valid callbacks, then decodes.
- Invalid decode: return silently.
- Admin gate uses `await event.client.admins.is_privileged(chat_id, event.sender_id)`.
  - On denial or `RPCError`, call `event.answer("You don't have enough permissions")` and return.
- Supported actions in Phase 2:
  - `main:open`, `main:menu` → `render_main`.
  - `other:menu` → `render_other`.
  - `main:close` → `await event.delete()`.
  - `lang:menu` → edit current menu text with a short “Language selection comes later.” row and Back to main.
- Unknown module/action: answer “This menu isn't available yet.” and return.
- All navigation uses `event.edit(text, buttons=..., link_preview=False)`.

- [ ] **Step 4: Run router tests**

Run: `.\.venv\Scripts\python.exe -m unittest tests.test_settings_panel -v`

Expected: PASS (3 tests).

- [ ] **Step 5: Commit**

```bash
git add spr/modules/settings_panel.py tests/test_settings_panel.py
git commit -m "feat: add dashboard callback router"
```

---

### Task 4: `/settings` entry prompt and anonymous-admin detection

**Files:**
- Modify: `spr/modules/settings_panel.py`
- Modify: `tests/test_settings_panel.py`

**Interfaces:**
- Consumes: `entry_menu`, `ENTRY_TEXT`, `ENTRY_TEXT_ANONYMOUS` from Task 2; `AdminCache.is_privileged()`.
- Produces: `settings_command(event)` with anonymous-admin detection.

- [ ] **Step 1: Write failing entry tests**

Append to `tests/test_settings_panel.py`:

```python
from spr.modules.settings_panel import settings_command
from tests.fakes import FakeMessageEvent, make_channel, make_user


class SettingsEntryTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        setup_bot_username()
        self.client = FakeClient()
        self.client.participants[-1001] = [(ADMIN_ID, object())]

    async def test_admin_gets_buttons(self):
        event = FakeMessageEvent(self.client, make_user(ADMIN_ID), "/settings")
        await settings_command(event)
        text = event.reply_texts()[0]
        self.assertEqual(text, "Where do you want to open the settings menu?")
        buttons = event.replies[0][1]["buttons"]
        self.assertEqual(buttons[0][0].text, "👥 Open here")

    async def test_anonymous_admin_gets_private_only(self):
        event = FakeMessageEvent(self.client, make_channel(-1001, megagroup=True), "/settings")
        await settings_command(event)
        buttons = event.replies[0][1]["buttons"]
        self.assertEqual([b.text for row in buttons for b in row], ["👤 Open in Private Chat"])

    async def test_regular_user_is_denied(self):
        event = FakeMessageEvent(self.client, make_user(999), "/settings")
        await settings_command(event)
        self.assertEqual(event.reply_texts(), ["You don't have enough permissions"])
```

- [ ] **Step 2: Run tests**

Run: `.\.venv\Scripts\python.exe -m unittest tests.test_settings_panel.SettingsEntryTest -v`

Expected: FAIL for missing behavior.

- [ ] **Step 3: Implement `settings_command`**

Rules:
- Call `event.client.admins.is_privileged(event.chat_id, event.sender_id)`.
- Anonymous admin detection: sender is a channel/chat whose id equals `event.chat_id`. Use `utils.get_peer_id(await event.get_sender()) == event.chat_id` or fake equivalent.
- Deny regular users with reply “You don't have enough permissions”.
- Group command replies with `ENTRY_TEXT` / `ENTRY_TEXT_ANONYMOUS` and `entry_menu(event.chat_id, get_bot_username(), anonymous=...)`.
- Use `link_preview=False`.

- [ ] **Step 4: Run tests**

Run: `.\.venv\Scripts\python.exe -m unittest tests.test_settings_panel -v`

Expected: PASS (6 tests).

- [ ] **Step 5: Commit**

```bash
git add spr/modules/settings_panel.py tests/test_settings_panel.py
git commit -m "feat: add dashboard settings entry"
```

---

### Task 5: Register handler and remove duplicate `/settings`

**Files:**
- Modify: `spr/modules/manage.py:175-197`
- Modify: `tests/test_manage.py`
- Modify: `tests/test_start.py`

**Interfaces:**
- Consumes: `settings_command` and `panel_callback` from Task 4.
- Produces: automatic handler registration through `discover_modules()`.

- [ ] **Step 1: Write failing registration tests**

In `tests/test_settings_panel.py`, append:

```python
from spr.modules import discover_modules
from spr.modules.settings_panel import panel_callback, settings_command


class RegistrationTest(unittest.TestCase):
    def test_panel_module_is_discoverable(self):
        from spr.modules import settings_panel
        self.assertIn(settings_panel, discover_modules())
        self.assertEqual(settings_command.__module__, "spr.modules.settings_panel")

    def test_old_settings_text_handler_removed(self):
        from spr.modules import manage
        self.assertFalse(hasattr(manage, "settings_command"))
```

Update `tests/test_manage.py`: remove imports and tests for `settings_command` text output. Keep legacy toggle tests unchanged.

- [ ] **Step 2: Run tests**

Run: `.\.venv\Scripts\python.exe -m unittest tests.test_settings_panel tests.test_manage -v`

Expected: FAIL because old handler still exists.

- [ ] **Step 3: Implement registration changes**

- Move `/settings` support fully to `spr/modules/settings_panel.py` with `@events.register(events.NewMessage(pattern=command("settings"), func=in_group))`.
- Add `@events.register(events.CallbackQuery(data=re.compile(rb"^set:")))` for `panel_callback`.
- Delete `spr/modules/manage.py:175-197` `settings_command`.
- Remove `settings_command` from `spr/modules/manage.py` help text line 21, replacing it with `/settings - Open the inline settings dashboard.`
- Do not change other manage handlers.

- [ ] **Step 4: Run full local test suite**

Run: `.\.venv\Scripts\python.exe -m unittest discover -s tests -t . -v`

Expected: existing tests pass except any DB-backed tests explicitly skipped due to environment. Phase exit requires DB-backed tests to run; set `DATABASE_URL` if needed.

- [ ] **Step 5: Commit**

```bash
git add spr/modules/settings_panel.py spr/modules/manage.py tests/test_settings_panel.py tests/test_manage.py tests/test_start.py
git commit -m "feat: register inline settings dashboard"
```

---

### Task 6: Phase 2 end-to-end verification

**Files:**
- No production files.

**Interfaces:**
- Consumes: all previous tasks.

- [ ] **Step 1: Run complete test suite**

Run: `.\.venv\Scripts\python.exe -m unittest discover -s tests -t . -v`

Expected: PASS. If `DatabaseTestCase` skipped, set a valid test `DATABASE_URL` and rerun.

- [ ] **Step 2: Manual smoke test**

Run: `.\.venv\Scripts\python.exe -m spr`

In a private test group:
1. Standard admin sends `/settings`.
2. Press “Open here”. Dashboard must edit the same message.
3. Press “Other”. Message must edit in place to Other page.
4. Press “Back”. Message returns to main menu.
5. Press “Close”. Message disappears.
6. Anonymous admin sends `/settings`. Only private button appears.
7. Non-admin presses an old callback. Bot answers denial and does not edit.

Expected: no new dashboard messages after the initial `/settings` reply.

- [ ] **Step 3: Mark Phase 2 complete**

No commit needed if no files changed. Report results and wait for approval before Phase 3.
