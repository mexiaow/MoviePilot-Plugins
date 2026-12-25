# Repository Guidelines

## Overview

A MoviePilot plugin repository (no package manager manifest or build step). Every plugin is a
single-file `__init__.py` containing one `_PluginBase` subclass; the root `package.v2.json` /
`package.v3.json` files are the plugin-marketplace indexes MoviePilot reads. New plugins target
MoviePilot V3 (`app.sdk.*`); existing plugins under `plugins.v2/` keep the V2 layout
(`app.plugins._PluginBase`, `app.log`, `app.utils.http`).

## Project Structure & Module Organization

- V3 plugin: `plugins.v3/<plugin_id_lower>/` with `__init__.py` (main class `<PluginId>`),
  optional `pyproject.toml` for extra dependencies, and `README.md`. Tests live in
  `tests/v3/<plugin_id_lower>/`. Market metadata goes to `package.v3.json`.
- V2 plugin: `plugins.v2/<plugin_id_lower>/` with `__init__.py` and `README.md`, indexed by
  `package.v2.json`.

Adding or changing a plugin means touching several places in lockstep:

- `package.v{2,3}.json`: entry keyed by the **class name** (e.g. `KdocsEpisodeNotify`) with
  `name`, `description`, `version`, `history` (newest entry first), `system_version`.
- The class attribute `plugin_version` must match the `package.*.json` `version`; add a `history`
  entry explaining the user-visible change.
- Root `README.md` plugin table, and the plugin's own `README.md` for config/behavior changes.
- V3 plugins with non-trivial logic get tests under `tests/v3/<plugin_id_lower>/`.

Follow the V3 guide at
`https://github.com/jxxghp/MoviePilot-Plugins/blob/main/docs/Plugin_Development.md`: import from
`app.sdk.*`, register periodic work through `get_service()` instead of self-managed schedulers, use
`add_plugin_once_job()` for one-off runs, and keep runtime state in `save_data()/get_data()`.

Plugin class metadata conventions: `plugin_config_prefix` is the lowercase id with a trailing `_`
(the config-key namespace), `plugin_order` is a small int, `plugin_icon` is a marketplace icon
name (e.g. `Telegram_A.png`), `auth_level = 1`.

## Build, Test, and Development Commands

No lint or build tooling is configured. Lightweight local checks before publishing:

```powershell
# Syntax check without importing MoviePilot runtime modules
python -m py_compile plugins.v3/kdocsepisodenotify/__init__.py
python -m py_compile plugins.v3/dramaradar/__init__.py
python -m py_compile plugins.v2/embydailyreports/__init__.py
python -m py_compile plugins.v2/telegramtopicpush/__init__.py
git diff --check
```

V3 tests import the plugin as `app.plugins.<plugin_id>` and therefore need MoviePilot's host
environment (plain system Python cannot import `app.sdk.*`). When a MoviePilot checkout is
available, run from its venv:

```bash
../MoviePilot/.venv/bin/python -m pytest tests/v3/kdocsepisodenotify
../MoviePilot/.venv/bin/python -m pytest tests/v3/dramaradar
# single test
../MoviePilot/.venv/bin/python -m pytest tests/v3/kdocsepisodenotify/test_plugin.py::test_parse_header_category_pipe_style
```

Tests must stay off the network and import only pure top-level helpers, never instantiate a plugin.
Runtime validation should still be done by loading the plugin in a compatible MoviePilot instance
and exercising the changed configuration path.

## Common plugin shape (both V2 and V3)

All four plugins share the same skeleton:

- `init_plugin(config)` loads private `_xxx` fields from the saved config; for `onlyonce` it
  schedules one immediate run, then clears the flag via `update_config(...)`. The kdocs plugin
  additionally resets every field to defaults at the top of `init_plugin` so it is idempotent.
- `get_state()` gates whether the plugin runs; `get_service()` returns APScheduler dicts
  (`id`, `name`, `trigger=CronTrigger.from_crontab(self._cron)`, `func`, `kwargs`) for periodic work.
  `get_command()` / `get_api()` return `[]` unless needed.
- `get_form()` returns `(Vuetify component tree, default config dict)`; `get_page()` renders the
  detail page from `get_data(...)` snapshots.
- `stop_service()` removes the one-off job via
  `scheduler.remove_plugin_once_job(ClassName, "scan_once")`.
- State lives in `self.save_data(key, value)` / `self.get_data(key)`; files (the downloaded
  workbook) go to `self.get_data_path()`. Do not use ad-hoc databases or files elsewhere.
- Telegram is called directly with `RequestUtils(...).post_res(url, json=payload)` against
  `https://api.telegram.org/bot<token>/sendMessage` (or `sendPhoto`). Shared behaviors: configurable
  `api_base_url` normalized to a scheme, `message_thread_id` for forum topics when a topic id is
  configured, retry/backoff on network errors and HTTP 429/5xx only, proxy from
  `getattr(settings, "PROXY", None)` (V3), message splitting below Telegram's 4096-char limit, and
  never logging tokens/cookies.

### "New drama" plugins (dramaradar, kdocsepisodenotify)

Both pure-logic-with-module-level-functions designs, with parsing/deduplication helpers exposed in
`__all__` for tests:

1. parse source into `DramaItem` / `DocItem`;
2. compare against saved seen-state using a normalized key (first run / first time a section is
   seen only records a baseline and sends nothing);
3. notify only items never recorded before, then commit state (state is written only after a
   successful send so failures retry next round).

Details that matter:

- **kdocsepisodenotify**: downloads an xlsx from the KDocs API using the user's Cookie, parses the
  newest monthly sheet with `openpyxl` (imported lazily so a missing dependency only disables
  scanning). Section headers have two formats: `本月更新【国产剧】` and the newer pipe style
  `本月更新丨国产剧丨…`; only `WATCH_SECTIONS` (`国产剧`, `国外剧`) are monitored. Dedup key is
  normalized name + season (`|S1` default). An unparseable row ends the current section.
- **dramaradar**: scrapes `piaofang.maoyan.com/web-heat` with `urllib`, **forcing TLS 1.2**
  (`build_maoyan_ssl_context`) because Maoyan's bot protection 403s Python/OpenSSL 3.5's default
  TLS 1.3 fingerprint. Dedup strips punctuation/whitespace/NFKC; items older than
  `max_online_days` are skipped for notification but still recorded as seen.

### V2-only plugins

- **embydailyreports**: cron report over `TransferHistoryOper().list_by_date(...)`; HTML-mode
  Telegram message split across multiple messages.
- **telegramtopicpush**: does not poll or schedule; registers
  `@eventmanager.register(EventType.NoticeMessage)` and routes each notice to a topic by ordered
  keyword rules (first match wins, `default_topic_id` fallback), with MarkdownV2 escaping and
  optional `sendPhoto` / buttons. With `only_when_channel_empty` it ignores notices that already
  have a channel (anti-duplication with MoviePilot's built-in Telegram channel).

## Coding Style & Naming Conventions

Use UTF-8 without BOM. Python code uses 4-space indentation, type hints where useful, and the
existing MoviePilot plugin class pattern based on `_PluginBase`. Keep plugin classes in PascalCase,
private helper methods with double-underscore names when following current code, and configuration
keys in snake_case. Keep comments, docstrings and plugin documentation in Chinese unless a specific
contribution requires English. Prefer MoviePilot-provided utilities such as `RequestUtils`, `logger`,
event hooks, and scheduler integrations already used in the plugins; avoid introducing new
dependencies unless declared in the plugin's `pyproject.toml`. Parsing/normalization logic that
needs tests is module-level and listed in `__all__`.

## Testing Guidelines

V3 plugins use `pytest` under `tests/v3/<plugin_id_lower>/`. Keep tests focused on pure logic
(parsing, diffing, configuration normalization) and never let them depend on public network access,
real cookies, or a user database. At minimum, run `py_compile`, `git diff --check`, and the plugin's
tests, then test in MoviePilot with representative settings. For Telegram-related changes, verify
success, retry, invalid configuration, and topic-routing behavior without logging secrets.

## Commit & Pull Request Guidelines

Git history uses emoji-prefixed Conventional Commits, often with scopes, such as
`✨ feat(telegramtopicpush): ...`, `🐛 fix(telegramtopicpush): ...`, and `📝 docs: ...`. Keep commits
scoped to one plugin or documentation change. Pull requests should describe the user-visible
change, list affected plugin directories, mention manual validation performed, and include
screenshots only when configuration UI behavior changes.

## Security & Configuration Tips

Never commit Bot Tokens, Chat IDs from private groups, API keys, or real user notification
payloads. Use placeholders in docs and config defaults, for example `123456:ABCDEF` and
`-1001234567890`. Be careful with retry and fallback behavior around Telegram API calls;
configuration errors should be logged clearly without exposing secrets.
