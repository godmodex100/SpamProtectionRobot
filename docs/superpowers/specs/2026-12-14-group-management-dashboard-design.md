# Group Management Dashboard Design

Date: 2026-12-14

## Intent

Upgrade the existing SpamProtectionRobot from a spam/NSFW bot into a beginner-friendly Telegram group management bot. Add a clutter-free inline dashboard modeled on the interaction style of @GroupHelpBot, while preserving the existing AI spam and AI NSFW engines.

Target user: group admins who want to configure moderation from buttons instead of memorizing commands.

Success: `/settings` opens a compact menu. Every button edits the same message. Anonymous admins can configure the group only through a verified private chat flow. Existing spam and NSFW detection keep working and are controlled from the new dashboard.

## Goals

- Inline `/settings` entry prompt with “open here” and “open in private chat”.
- Main 2-column dashboard and “Other” page matching the supplied button layout.
- Every callback verifies admin rights before doing work.
- Every menu click edits the existing message in place.
- Callback data stays under 64 bytes using `set:<chat_id>:<module>:<action>:<val>`.
- Preserve and expose existing AI Anti-Spam, AI NSFW, OFD, and alert settings.
- Add persistent settings for the new modules listed in the supplied UI spec.
- Add beginner-friendly moderation commands.
- Work in phases with tests after each phase.

## Non-goals

- Do not port the bot to Pyrogram. The repo uses Telethon.
- Do not recreate GroupHelpBot code, branding, or internal data.
- Do not delete or replace existing AI detection engines.
- Do not expose debug commands or secret-bearing settings through the dashboard.
- Do not put long editor text, URLs, or user input inside `callback_data`.

## Anti-goals

- New messages for every button click.
- Allowing an anonymous admin to act in group through an unverified callback.
- Silent behavior changes to spam/NSFW checks.
- Adding broad new modules without storage, tests, and rollback path.

## Constraints found in code

- Python 3.12, Telethon 1.45.0. `pyproject.toml:7-16`
- PostgreSQL via SQLAlchemy async and Alembic. `spr/models.py`, `spr/db.py`
- Existing chat settings: `spam_enabled`, `nsfw_enabled`, `alerts_enabled`, `ofd_enabled`, `ofd_privacy`. `spr/models.py:39-60`
- Existing admin rights are cached in `AdminCache`; `is_privileged()` covers sudo users, admins, anonymous admins, and linked channel. `spr/admins.py:76-81`
- Current `/settings` is text-only. `spr/modules/manage.py:175-197`
- Existing inline keyboard helpers use `Button.inline()` and `Button.url()`. `spr/core/keyboard.py:15-35`
- Existing help flow already edits callback messages in place. `spr/modules/start.py:80-124`
- Telegram callback data is max 64 bytes. Long editor values therefore need state stored elsewhere.

## Approaches considered

### 1. Thin Telethon dashboard only

Add buttons for existing settings. Other menu buttons show “coming soon”. No schema change.

Rejected for the chosen scope: the supplied spec requires Welcome, Goodbye, Flood, Warns, Words, Recurring, Custom Commands, Approval, Deleting Messages, and message editors. Those need persistence.

### 2. Phased full Telethon build — chosen

Add a new dashboard module, a settings service layer, new tables, and one Alembic migration. Build menu shell and AI panels first. Add other modules one phase at a time with tests after each phase.

Why chosen: preserves existing engines and deployment, keeps the work reviewable, and matches the user’s “phase-by-phase” rule.

### 3. Port to Pyrogram

Rejected. The existing bot, tests, admin cache, alerts, and deployments are Telethon-based. A port would increase risk without serving the requested UX.

## Architecture

### New files

- `spr/modules/settings_panel.py` — `/settings`, callback router, menu renderers.
- `spr/core/panel.py` — callback encoding/decoding, compact IDs, menu constants.
- `spr/panel_state.py` is the panel-facing API. It calls `Database` methods; SQL stays in `spr/db.py`.
- `spr/messages.py` handles variables and custom templates.
- `spr/moderation.py` handles warn/mute/kick/ban/unban/del/purge implementation and audit writes.
- `tests/test_settings_panel.py`, `tests/test_panel_state.py`, `tests/test_messages.py`, `tests/test_moderation.py`.

### Existing files changed

- `spr/models.py` — new tables and columns.
- `spr/db.py` — settings accessors and invalidation.
- `spr/migrations/versions/0008_group_dashboard.py` — new Alembic migration.
- `spr/app.py` — no new background service unless a phase needs one.
- Replace the old `/settings` handler with the new panel handler. Remove or make mutually exclusive any `/start` handler that would also match `set_<token>` or `set_<chat_id>`. Update `tests/test_manage.py` and `tests/test_start.py`.
- Keep legacy `/anti_spam`, `/anti_nsfw`, `/alerts`, `/ofd`, and `/ofd_privacy` commands; panel toggles use the same `Database` methods.
- `README.md`, `spr/modules/manage.py` help text — document new commands.

### Callback contract

Compact format:

```text
set:<chat_id>:<module>:<action>:<val>
```

All values are short numbers, tokens, or enum codes. No raw URLs, text, or media IDs in callbacks.

Examples:

```text
set:-100123:main:open:1
set:-100123:antispam:toggle:1
set:-100123:aispam:sens:75
set:-100123:welcome:edit:a1b2
```

Parser rejects wrong prefixes, bad chat IDs, oversized payloads, and malformed values. `event.answer()` is used for “not allowed” and stale-state feedback.

### Editor state

Message text, button text, URLs, and media input cannot fit in callback data. Add `panel_edit_sessions`:

- `token` — short unique token.
- `chat_id`, `user_id`, `module`, `field`, `state`, `expires_at`.

Flow:

1. User presses `Edit Text`.
2. Bot creates a token and edits the menu to “Send the new text. Cancel: …” with callback `set:<id>:<module>:cancel:<token>`.
3. User replies with text/media.
4. Handler finds the token, checks chat and user, re-checks admin rights, saves value, edits the prompt message back into the parent menu, and marks the token used.
5. Token is single-use and expires. The editor reply handler, not just callbacks, must enforce admin rights and session ownership.

### Admin verification

Every callback handler:

1. Parses `chat_id` from callback data.
2. Resolves the real chat from the callback context.
3. Checks `event.client.admins.is_privileged(chat_id, event.sender_id)`.
4. For anonymous admins in groups, uses only private-chat flow.
5. Rejects stale or wrong-chat sessions.

Group callback from anonymous admin cannot mutate settings. The “open here” button is hidden for anonymous admins.

## UI flow

### `/settings` in group

Standard admin:

```text
Where do you want to open the settings menu?
[👥 Open here] [👤 Open in Private Chat]
```

Anonymous admin:

```text
Open the settings menu in private chat.
[👤 Open in Private Chat]
```

Private link uses a single-use proof token created when the group entry is opened:

```text
https://t.me/<bot_username>?start=set_<token>
```

`/start set_<token>` verifies the token, maps it to the group, checks expiry and single use, then verifies admin rights where possible. Named admins can also use `set_<chat_id>` when their personal ID is in the privileged list. Anonymous admins use the token flow.

### Main dashboard

Message text is not specified in the supplied paste. Default:

```text
<b>Group Settings</b>
Choose a module below. Changes apply to this chat.
```

Buttons exactly as supplied: 2 columns for rows 1-6, full width for approval and deleting messages, footer with Lang / Close / Other.

### Other page

Buttons exactly as supplied. Includes AI Anti-Spam and AI NSFW buttons, log channel, and footer.

### AI Anti-Spam panel

Maps to current engines:

- Status ON/OFF → `spam_enabled`.
- AI Scan ON/OFF → new `ai_spam_scan_enabled`; when off, manual spam commands still work but watcher does not call ARQ.
- Action → new `spam_action` enum. Existing engine deletes/reports; new action field starts as UI metadata until Phase 6 wiring.
- Sensitivity → new `spam_sensitivity` integer; starts as UI-only value until evaluation proves safe.
- Trusted whitelist is a Phase 6 addition. A trusted user is exempt from punishment and trusted-sender sampling, but text is still scanned for history and Federation still sees what the chat settings allow. Admin/sudo precedence stays unchanged.
- Spam Log Channel is displayed as a read-only global value from `SPAM_LOG_CHANNEL`. Per-group log groups are deferred; changing `ReportQueue` routing is not part of this design.

### AI NSFW panel

Maps to current engines:

- Status → `nsfw_enabled`.
- Photos/stickers/GIFs/videos → new per-chat media toggles.
- Action → new `nsfw_action`.
- NSFW Log Channel is displayed as a read-only global value from `NSFW_LOG_CHANNEL`. Per-group log groups are deferred; changing `ReportQueue` routing is not part of this design.

Important: existing NSFW flow already scans supported media and uses `ignored_media` for false positives. New media toggles must be wired into `download_for_scan()` / `get_media()` paths in a later phase, not silently ignored.

## New data model

Add to `chats` or a new `chat_dashboard_settings` table. Chosen: one new table `chat_dashboard_settings`, keyed by `chat_id`, to keep existing migration and watcher logic untouched.

Fields grouped by phase:

- Message modules: welcome, goodbye, recurring, custom commands — text, media id, buttons JSON, enabled.
- Moderation: flood, warns, blocks, night, link, approval, deleting messages, admin SOS, guardian.
- AI: `ai_spam_scan_enabled`, `spam_action`, `spam_sensitivity`, `nsfw_action`, media-type toggles.
- Misc: language, `rules_text`.
- Warns: separate `warns` table keyed by `(chat_id, user_id)` with count and current reason.
- Banned words: separate `banned_words` table keyed by `(chat_id, word)`.
- Edit sessions: `panel_edit_sessions`.
- Dashboard proof tokens: `panel_proof_tokens` for single-use `/start set_<token>` flows.
- Audit log: `moderation_audit` with `(chat_id, target_id, admin_id, action, reason, issued_at)`.

All JSON uses `JSONB`. All IDs are Telegram 64-bit `BigInteger`.

## Message customization

Support variables:

```text
{ID}, {NAME}, {SURNAME}, {NAMESURNAME}, {USERNAME}, {MENTION}, {GROUPNAME}, {RULES}
```

`{RULES}` reads `chat_dashboard_settings.rules_text`. `/rules` is display-only in the first build; an admin sets rules through the dashboard editor.

Support custom buttons:

```text
[Button Text - https://example.com]
```

`&&` keeps buttons on one row. Newline starts a new row.

Parser rules:

- Reject non-HTTPS URLs.
- Escape user-controlled text with `spr.core.formatting.esc`.
- Limit text length and number of buttons.
- Never render raw HTML from admin input.

## Moderation commands

Phase 6 adds:

```text
/warn /unwarn /mute /unmute /kick /ban /unban /del /purge /rules /info /trust /untrust
```

Rules:

- Admin-only for destructive actions.
- Sudo bypass allowed only where existing code allows it.
- Every destructive action writes an audit row.
- `purge` is bounded and rate-limited.
- `/trust` and `/untrust` feed a whitelist table used by the AI spam pipeline.

## Phase plan

### Phase 1 — Inspection and design

Done by this document. No production code.

### Phase 2 — Menu shell

- New `panel.py`, `settings_panel.py`.
- `/settings` entry flow.
- Main dashboard and Other page.
- Callback parser and admin check.
- Close/back/lang placeholder behavior.
- Tests: callback parser, callback byte length, admin gating, edit-in-place.

Exit gate: buttons navigate without new messages; anonymous admins cannot open in group.

### Phase 3 — Schema and state

- Add `chat_dashboard_settings`, `panel_edit_sessions`, base tables.
- Alembic `0008_group_dashboard.py`.
- Accessors in `db.py`.
- Tests: migrations on throwaway DB, read/write defaults, session expiry.

Exit gate: fresh DB migrates; existing DB upgrades; no watcher behavior change.

### Phase 4 — Message editors and custom modules

- Welcome, Goodbye, Recurring, Custom Commands editors.
- Variable substitution and custom button parser.
- Status toggles.
- Tests: templates, escaping, buttons, cancel, expiry.

Exit gate: admins can edit and preview templates in DM and group.

### Phase 5 — AI panels, controls, and wiring

- Add Dashboard, Alerts, Federation, and Log Channels panels for existing `alerts_enabled`, `ofd_enabled`, and `ofd_privacy` settings. Preserve the existing constraints: OFD requires `OFD_HOST`, and OFD settings apply only in public groups. `spr/modules/manage.py:71-90,111-141`
- Wire status to existing DB fields.
- Store action, sensitivity, and media-type toggle values in Phase 3/5 tables. In the first functional version these are clearly labeled preview values; they do not change moderation behavior.
- Wire NSFW media toggles into `spr/utils/media.py` / `spr/modules/watcher.py` only if they are promoted from preview to active in a later phase.
- Tests: existing `test_watcher.py` still passes; panel toggles change watcher behavior only where explicitly active.

Exit gate: AI engines preserved and status controllable; preview values do not change moderation.

### Phase 6 — Moderation commands

- Implement command set.
- Warns, bans, mutes, purge bounds, trust list.
- Tests per command.

Exit gate: no command can act without admin check; destructive actions audited.

### Phase 7 — Placeholder modules and hardening

- Flood, blocks, night, link, approval, deleting messages, admin SOS, guardian, banned words, discussion group, message length, and recurring messages open working navigation and a settings placeholder.
- None of these modules change moderation behavior in Phase 7. Each requires its own behavior spec, defaults, tests, and activation phase.
- Add cleanup for expired tokens and sessions.
- Final docs and live check.

Exit gate: all supplied buttons have working navigation; inactive modules clearly say they are not active yet.

## Verification

Per phase:

```bash
docker compose -f compose.test.yml run --rm --build tests
```

On this Windows PC with the current local venv:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -t . -v
```

A phase exit gate requires DB-backed tests to actually run. `tests/fakes.py:516` skips `DatabaseTestCase` without `DATABASE_URL`; when using the local venv command, set a valid test `DATABASE_URL` first. Do not count a phase as passed if DB tests were skipped.

Live check only after unit tests:

```powershell
.\.venv\Scripts\python.exe -m spr
```

Manual Telegram test group:

- Standard admin `/settings`, open here, navigate back/close.
- Anonymous admin `/settings`, DM-only.
- Non-admin button press rejected.
- Toggle AI Anti-Spam off/on and verify watcher behavior.
- Edit Welcome text and preview.
- Use each moderation command.

## Risks and mitigations

- Callback size overflow → compact codes and state tokens.
- Anonymous admin ambiguity → DM-only flow.
- Stale editor state → expiry and single-use tokens.
- Schema drift → one migration, tested on throwaway DB.
- Watcher regression → no changes to detection core in early phases.
- Unsafe custom templates → escaping, URL allowlist, length caps.
- Purge abuse → bounds and rate limits.

## Decisions made by builder

- Telethon is the only client.
- Dashboard uses new module; legacy commands remain.
- Step 2 message text defaults to a short heading because the supplied spec left it blank.
- Anonymous admin DM flow uses a single-use proof token, not the admin's personal ID.
- Phase 7 broad modules are placeholders first; each module gets its own behavior spec before activation.
- AI Anti-Spam/NSFW action and sensitivity are status/preview values only in the first functional version. No moderation behavior changes from those values until a measured later phase.
- Spam and NSFW log channels are read-only global values in the dashboard. Per-group log groups are deferred to a later phase with explicit routing design.
- `spam_action`, `spam_sensitivity`, and `nsfw_action` are stored first; behavior wiring happens only after tests.
- Lang starts as UI-only; full localization is future work.

## Awaiting approval

Implementation starts only after user approval of this design.
