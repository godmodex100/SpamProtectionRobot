# Group Dashboard Phase 4 — Message Editors and Custom Modules Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make the Welcome, Goodbye, Recurring, and Personal Commands modules editable from the dashboard: send a text, get it stored, preview it with variables substituted, and use custom URL buttons. Phase 4 stores messages and renders previews; it does not yet send welcome/goodbye messages when members join.

**Architecture:** A new pure module `spr/messages.py` parses templates (variables, `[Button - URL]`, `&&` rows) and renders them to Telegram HTML and button rows. Editors reuse the existing `open_edit_session` / `save_edit` from `spr/panel_state.py`. A new `spr/modules/panel_editors.py` holds the module menus and the "waiting for input" reply handler. `spr/modules/settings_panel.py` routes the new modules to it.

**Tech Stack:** Python 3.12, Telethon 1.45, SQLAlchemy 2.1 async, `unittest`, `tests/fakes.py` (`DatabaseTestCase`, `FakeMessageEvent`, `FakeCallbackEvent`).

**Spec:** `docs/superpowers/specs/2026-12-14-group-management-dashboard-design.md`

## Global Constraints

- Telethon only. No Pyrogram.
- Every callback verifies admin rights before doing work, and compares the callback's chat id with the message's chat id.
- Every navigation edits the existing message; only `/settings` and the editor prompt reply with new messages.
- `callback_data` stays at or under 64 bytes; editor tokens are `[a-z0-9]{8}`.
- All admin-supplied text is escaped with `spr.core.formatting.esc` before it reaches HTML.
- Only `https://` URLs are accepted as custom buttons; anything else is rejected with a reason.
- No watcher, ARQ, `AdminCache`, or spam/NSFW behavior change in Phase 4. `tests/test_watcher.py` must pass unchanged.
- Phase 4 must not send welcome or goodbye messages; join handling is a later phase.
- No new table: Phase 4 uses the columns Phase 3 added (`welcome_text`, `goodbye_text`, `welcome_buttons`, `goodbye_buttons`, `rules_text`, `custom_commands`, and the four `*_enabled` flags).
- DB tests require `DATABASE_URL`; a phase exit gate is not met while they skip.
- Test command: `DATABASE_URL=... ./.venv/Scripts/python.exe -m unittest discover -s tests -t . -v`

## Review Focus

- Admin input containing `<`, `&`, or `{RULES}`-like text must render literally, never as HTML → Task 1.
- A template with a non-https button URL, or with more than 20 buttons, must be rejected, not sent → Task 1.
- Two admins opening the same editor at once: only one save wins → Task 4.
- An editor opened in one chat and answered in another must not write → Task 4.
- A saved template whose buttons cannot be built must not crash the menu → Task 3.

---

### Task 1: Template parser and renderer

**Files:**
- Create: `spr/messages.py`
- Create: `tests/test_messages.py`

**Interfaces:**
- Produces:
  - `VARIABLES: tuple[str, ...]` — `("ID", "NAME", "SURNAME", "NAMESURNAME", "USERNAME", "MENTION", "GROUPNAME", "RULES")`
  - `class TemplateError(ValueError)` — raised for rejected input.
  - `MAX_BUTTONS = 20`
  - `MAX_LABEL = 64`
  - `parse_template(text: str) -> tuple[str, list[list[tuple[str, str]]]]` — returns the body with button lines removed, plus button rows of `(label, url)`.
  - `render_body(body: str, user, chat, rules: str | None) -> str` — substituted HTML.
  - `render_buttons(rows) -> list[list]` — Telethon `Button.url` rows.
  - `preview(text: str, user, chat, rules: str | None) -> tuple[str, list[list]]` — parse + render.

- [ ] **Step 1: Write the failing tests**

`tests/test_messages.py`:

```python
import unittest

from telethon.tl import types

from spr.messages import (MAX_BUTTONS, TemplateError, parse_template,
                          preview, render_body)


def make_user(user_id=7, first_name="Ada", last_name="Lovelace", username="ada"):
    return types.User(
        id=user_id, first_name=first_name, last_name=last_name,
        username=username, access_hash=1, bot=False,
    )


def make_group(group_id=1001, title="Testers", username="testers"):
    return types.Channel(
        id=group_id, title=title, photo=types.ChatPhotoEmpty(),
        date=None, username=username, megagroup=True, access_hash=1,
    )


class ParseTemplateTest(unittest.TestCase):
    def test_plain_text_has_no_buttons(self):
        body, rows = parse_template("hello there")
        self.assertEqual(body, "hello there")
        self.assertEqual(rows, [])

    def test_button_line_is_removed_from_the_body(self):
        body, rows = parse_template("Join us\n[Rules - https://example.com/rules]")
        self.assertEqual(body, "Join us")
        self.assertEqual(rows, [[("Rules", "https://example.com/rules")]])

    def test_ampersand_keeps_buttons_on_one_row(self):
        _, rows = parse_template(
            "[A - https://a.example] && [B - https://b.example]\n[C - https://c.example]"
        )
        self.assertEqual(
            rows,
            [
                [("A", "https://a.example"), ("B", "https://b.example")],
                [("C", "https://c.example")],
            ],
        )

    def test_non_https_urls_are_rejected(self):
        for url in ("http://example.com", "tg://user?id=1", "javascript:alert(1)"):
            with self.subTest(url=url):
                with self.assertRaises(TemplateError):
                    parse_template(f"[x - {url}]")

    def test_empty_label_is_rejected(self):
        with self.assertRaises(TemplateError):
            parse_template("[ - https://example.com]")

    def test_too_many_buttons_are_rejected(self):
        text = "\n".join(f"[b{i} - https://e.example/{i}]" for i in range(MAX_BUTTONS + 1))
        with self.assertRaises(TemplateError):
            parse_template(text)

    def test_escaped_square_bracket_is_literal_text(self):
        body, rows = parse_template(r"literal \[not a button]")
        self.assertEqual(body, "literal [not a button]")
        self.assertEqual(rows, [])


class RenderBodyTest(unittest.TestCase):
    def test_every_variable_substitutes(self):
        html = render_body(
            "{ID} {NAME} {SURNAME} {NAMESURNAME} {USERNAME} {MENTION} "
            "{GROUPNAME} {RULES}",
            make_user(), make_group(), "Be nice.",
        )
        self.assertIn("7", html)
        self.assertIn("Ada", html)
        self.assertIn("Lovelace", html)
        self.assertIn("Ada Lovelace", html)
        self.assertIn("@ada", html)
        self.assertIn('href="tg://user?id=7"', html)
        self.assertIn("Testers", html)
        self.assertIn("Be nice.", html)

    def test_unknown_variables_stay_literal(self):
        self.assertEqual(render_body("{NOPE}", make_user(), make_group(), None), "{NOPE}")

    def test_rules_without_text_renders_empty(self):
        self.assertEqual(render_body("rules:{RULES}", make_user(), make_group(), None), "rules:")

    def test_admin_text_is_escaped(self):
        html = render_body("<b>x</b> & {NAME}", make_user(), make_group(), None)
        self.assertIn("&lt;b&gt;x&lt;/b&gt; &amp;", html)
        self.assertNotIn("<b>x</b>", html)

    def test_user_without_username_or_last_name(self):
        user = types.User(id=9, first_name="Solo", username=None, access_hash=1, bot=False)
        html = render_body("{USERNAME}|{SURNAME}|{NAMESURNAME}", user, make_group(), None)
        self.assertEqual(html, "| |Solo")


class PreviewTest(unittest.TestCase):
    def test_preview_returns_html_and_buttons(self):
        text, buttons = preview(
            "hi {NAME}\n[Rules - https://example.com]", make_user(), make_group(), None
        )
        self.assertIn("Ada", text)
        self.assertEqual(buttons[0][0].text, "Rules")
        self.assertEqual(buttons[0][0].type.url, "https://example.com")

    def test_preview_propagates_template_errors(self):
        with self.assertRaises(TemplateError):
            preview("[x - http://example.com]", make_user(), make_group(), None)
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `./.venv/Scripts/python.exe -m unittest tests.test_messages -v`
Expected: FAIL, `ModuleNotFoundError: No module named 'spr.messages'`.

- [ ] **Step 3: Implement `spr/messages.py`**

Parse rules the tests pin:
- A line whose stripped form fully matches `^\[(.*)\]$` is a button row.
- Inside a row, `&&` separates buttons; each button splits on the last ` - ` into label and URL.
- `\[` and `\]` are literal brackets in the body; the backslashes are stripped when rendering.
- Reject over `MAX_BUTTONS`, non-`https://` URLs, empty labels, labels longer than `MAX_LABEL`, and URLs longer than 512 characters.
- `render_body` escapes the body first, then substitutes variables whose values are already escaped, so `{MENTION}` can insert its own `<a>` tag.
- A missing user field renders as empty, never as "None".

- [ ] **Step 4: Run the tests to verify they pass**

Run: `./.venv/Scripts/python.exe -m unittest tests.test_messages -v`
Expected: PASS, 15 tests.

- [ ] **Step 5: Commit**

```bash
git add spr/messages.py tests/test_messages.py
git commit -m "feat: parse and render dashboard message templates"
```

---

### Task 2: Module menu builders

**Files:**
- Modify: `spr/panel.py`
- Test: `tests/test_panel.py` (append)

**Interfaces:**
- Consumes: `panel_button` (already present).
- Produces: `message_menu(chat_id: int, module: str, enabled: bool, has_text: bool) -> list[list]` — rows: `[✅ Enabled | ✏️ Edit Text]` (or `🚫 Disabled`), then `[👁️ Preview]` only when `has_text`, then `[◀️ Back]`.

- [ ] **Step 1: Write the failing test**

Append to `tests/test_panel.py` inside `MenuTest`:

```python
    def test_message_menu_layout(self):
        rows = self.button_texts(message_menu(-1001, "welcome", enabled=True, has_text=True))
        self.assertEqual(rows[0], ["✅ Enabled", "✏️ Edit Text"])
        self.assertEqual(rows[1], ["👁️ Preview"])
        self.assertEqual(rows[2], ["◀️ Back"])

    def test_message_menu_without_text(self):
        rows = self.button_texts(message_menu(-1001, "welcome", enabled=False, has_text=False))
        self.assertEqual(rows[0], ["🚫 Disabled", "✏️ Edit Text"])
        self.assertEqual(rows[1], ["◀️ Back"])

    def test_message_menu_callbacks_fit_64_bytes(self):
        for module in ("welcome", "goodbye", "recurring", "customcmd"):
            for row in message_menu(-1001234567890, module, True, True):
                for button in row:
                    self.assertLessEqual(len(button.type.data), 64)
```

Add `message_menu` to the `spr.panel` import at the top of the file.

- [ ] **Step 2: Run the test to verify it fails**

Run: `./.venv/Scripts/python.exe -m unittest tests.test_panel -v`
Expected: FAIL, `ImportError: cannot import name 'message_menu'`.

- [ ] **Step 3: Implement `message_menu` in `spr/panel.py`**

Actions: `toggle` with value `"1"`/`"0"`, `edit` with empty value, `preview` with empty value, and `("main", "menu")` for Back.

- [ ] **Step 4: Run the test to verify it passes**

Run: `./.venv/Scripts/python.exe -m unittest tests.test_panel -v`
Expected: PASS, 13 tests.

- [ ] **Step 5: Commit**

```bash
git add spr/panel.py tests/test_panel.py
git commit -m "feat: add message module menus"
```

---

### Task 3: Module routing and preview

**Files:**
- Create: `spr/modules/panel_editors.py`
- Modify: `spr/modules/settings_panel.py`
- Test: `tests/test_panel_editors.py` (create)

**Interfaces:**
- Consumes: `message_menu` (Task 2), `preview` / `TemplateError` (Task 1), `get_dashboard_settings` / `set_dashboard_fields` (existing).
- Produces:
  - `MODULES: dict[str, dict]` — module → `{"title", "enabled", "text"}`: `welcome` → `("Welcome message", "welcome_enabled", "welcome_text")`, `goodbye` → `("Goodbye message", "goodbye_enabled", "goodbye_text")`, `recurring` → `("Recurring messages", "recurring_enabled", None)`, `customcmd` → `("Personal Commands", "custom_commands_enabled", None)`. A `None` text field means the editor is not offered yet; the button is absent.
  - `TEXT_MODULES = ("welcome", "goodbye")`
  - `async def render_module(event, chat_id: int, module: str) -> None`
  - `async def toggle_module(event, chat_id: int, module: str, value: str) -> None`
  - `async def preview_module(event, chat_id: int, module: str) -> None`

- [ ] **Step 1: Write the failing tests**

`tests/test_panel_editors.py`:

```python
import unittest

from spr.modules.panel_editors import (render_module, toggle_module,
                                       preview_module)
from tests.fakes import (ADMIN_ID, DatabaseTestCase, FakeCallbackEvent, FakeClient,
                         make_settings)


class ModuleMenuTest(DatabaseTestCase):
    def make_client(self):
        client = FakeClient(db=self.db, settings=make_settings(sudoers=frozenset({ADMIN_ID})))
        client.participants[-1001] = [(ADMIN_ID, object())]
        return client

    async def test_menu_shows_enabled_without_a_row(self):
        event = FakeCallbackEvent(self.make_client(), ADMIN_ID, b"set:-1001:welcome:menu:",
                                  chat_id=-1001)
        await render_module(event, -1001, "welcome")
        buttons = event.edits[-1][1]["buttons"]
        self.assertEqual(buttons[0][0].text, "✅ Enabled")
        self.assertEqual(buttons[-1][0].text, "◀️ Back")

    async def test_toggle_writes_the_enabled_field(self):
        client = self.make_client()
        event = FakeCallbackEvent(client, ADMIN_ID, b"set:-1001:welcome:toggle:0", chat_id=-1001)
        await toggle_module(event, -1001, "welcome", "0")
        self.assertFalse((await self.db.get_dashboard_settings(-1001)).welcome_enabled)
        self.assertEqual(event.edits[-1][1]["buttons"][0][0].text, "🚫 Disabled")

    async def test_preview_renders_the_saved_text(self):
        await self.db.set_dashboard_fields(-1001, welcome_text="hi {NAME}")
        client = self.make_client()
        event = FakeCallbackEvent(client, ADMIN_ID, b"set:-1001:welcome:preview:",
                                  chat_id=-1001)
        await preview_module(event, -1001, "welcome")
        self.assertEqual(event.edits[-1][0], "hi Ada")

    async def test_preview_without_text_explains(self):
        event = FakeCallbackEvent(self.make_client(), ADMIN_ID,
                                  b"set:-1001:welcome:preview:", chat_id=-1001)
        await preview_module(event, -1001, "welcome")
        self.assertIn("No text yet", event.edits[-1][0])

    async def test_unbuilt_modules_have_no_edit_button(self):
        event = FakeCallbackEvent(self.make_client(), ADMIN_ID,
                                  b"set:-1001:recurring:menu:", chat_id=-1001)
        await render_module(event, -1001, "recurring")
        texts = [b.text for row in event.edits[-1][1]["buttons"] for b in row]
        self.assertNotIn("✏️ Edit Text", texts)
```

The client used by `preview_module` needs a user; `FakeCallbackEvent.get_sender()` returns `make_user(self.sender_id)` = `ADMIN_ID`, which is enough.

- [ ] **Step 2: Run the tests to verify they fail**

Run: `DATABASE_URL=... ./.venv/Scripts/python.exe -m unittest tests.test_panel_editors -v`
Expected: FAIL, `ModuleNotFoundError: No module named 'spr.modules.panel_editors'`.

- [ ] **Step 3: Implement `spr/modules/panel_editors.py` and wire routing**

`render_module` reads the dashboard row, builds `message_menu`, and edits the message to `f"<b>{title}</b>\n{ENABLED_TEXT/DISABLED_TEXT}"`. `toggle_module` writes the flag and re-renders. `preview_module` parses and renders the saved text with the sender as the sample user and the real chat, editing the message; on `TemplateError` it edits to the reason plus a Back button.

Routing in `settings_panel.panel_callback`, before the "not available yet" fallback: when `parsed.module in MODULES`, dispatch `menu` / `toggle` / `preview` / `edit`.

- [ ] **Step 4: Run the tests to verify they pass**

Run: `DATABASE_URL=... ./.venv/Scripts/python.exe -m unittest tests.test_panel_editors -v`
Expected: PASS, 5 tests.

- [ ] **Step 5: Commit**

```bash
git add spr/modules/panel_editors.py spr/modules/settings_panel.py tests/test_panel_editors.py
git commit -m "feat: open message modules from the dashboard"
```

---

### Task 4: Text editor and reply handler

**Files:**
- Modify: `spr/modules/panel_editors.py`
- Modify: `spr/modules/settings_panel.py`
- Modify: `tests/fakes.py` (render captured buttons with their real callback data)
- Test: `tests/test_panel_editors.py` (append)

**Interfaces:**
- Consumes: `open_edit_session`, `save_edit`, `_valid_session` (existing).
- Produces:
  - `EDITOR_PROMPT = "Send the new text, or press Cancel."`
  - `async def start_edit(event, chat_id: int, module: str) -> str` — returns the token.
  - `async def handle_editor_reply(event) -> bool` — True when the message was consumed.
  - `async def cancel_edit(event, chat_id: int, module: str, token: str) -> bool`
  - `editor_reply_handler` registered with `events.NewMessage`.

- [ ] **Step 1: Write the failing tests**

```python
class EditorTest(DatabaseTestCase):
    async def test_edit_saves_text_and_returns_to_the_menu(self):
        client = self.make_client()
        event = FakeCallbackEvent(client, ADMIN_ID, b"set:-1001:welcome:edit:", chat_id=-1001)
        token = await start_edit(event, -1001, "welcome")
        self.assertIn("Send the new text", event.edits[-1][0])
        reply = FakeMessageEvent(
            client, make_user(ADMIN_ID), "Hello {NAME}",
            chat_id=-1001, reply_message=event.message,
        )
        self.assertTrue(await handle_editor_reply(reply))
        self.assertEqual(
            (await self.db.get_dashboard_settings(-1001)).welcome_text, "Hello {NAME}"
        )
        self.assertIn("Welcome message", event.edits[-1][0])

    async def test_reply_without_a_session_is_ignored(self):
        client = self.make_client()
        reply = FakeMessageEvent(client, make_user(ADMIN_ID), "random text", chat_id=-1001)
        self.assertFalse(await handle_editor_reply(reply))

    async def test_reply_from_another_user_is_refused(self):
        client = self.make_client()
        event = FakeCallbackEvent(client, ADMIN_ID, b"set:-1001:welcome:edit:", chat_id=-1001)
        await start_edit(event, -1001, "welcome")
        reply = FakeMessageEvent(
            client, make_user(999), "hijack", chat_id=-1001, reply_message=event.message,
        )
        self.assertTrue(await handle_editor_reply(reply))
        self.assertIsNone((await self.db.get_dashboard_settings(-1001)).welcome_text)

    async def test_cancel_restores_the_menu(self):
        client = self.make_client()
        event = FakeCallbackEvent(client, ADMIN_ID, b"set:-1001:welcome:edit:", chat_id=-1001)
        token = await start_edit(event, -1001, "welcome")
        self.assertTrue(await cancel_edit(event, -1001, "welcome", token))
        self.assertIn("Welcome message", event.edits[-1][0])
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `DATABASE_URL=... ./.venv/Scripts/python.exe -m unittest tests.test_panel_editors.EditorTest -v`
Expected: FAIL, `start_edit` undefined.

- [ ] **Step 3: Implement the editor**

`start_edit` calls `open_edit_session(db, chat_id, event.sender_id, module, text_field)` and edits the prompt message to `EDITOR_PROMPT` with `[❌ Cancel]`, whose callback carries the token. `handle_editor_reply` accepts only a message that is a reply to the prompt (the prompt's message id is stored in `PanelEditSession.state` as `{"prompt": <message_id>}`), re-checks admin rights for the session's chat, and calls `save_edit`. On success it edits the prompt into the module menu; on `TemplateError` it edits the prompt to the reason and keeps Cancel. `cancel_edit` takes the session without saving and restores the menu.

- [ ] **Step 4: Run the tests to verify they pass**

Run: `DATABASE_URL=... ./.venv/Scripts/python.exe -m unittest tests.test_panel_editors -v`
Expected: PASS, 9 tests.

- [ ] **Step 5: Commit**

```bash
git add spr/modules/panel_editors.py spr/modules/settings_panel.py tests/fakes.py tests/test_panel_editors.py
git commit -m "feat: edit message text from the dashboard"
```

---

### Task 5: Full-suite gate

- [ ] **Step 1: Run the whole suite with a real database**

Run: `DATABASE_URL=... ./.venv/Scripts/python.exe -m unittest discover -s tests -t . > /tmp/phase4.log 2>&1; tail -5 /tmp/phase4.log`
Expected: `OK`, zero failures, and `tests/test_watcher.py` still green.

- [ ] **Step 2: Report and stop**

Report the test count and the review findings. Do not start Phase 5 without approval.
