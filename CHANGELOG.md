# Changelog

## 2.0.0 — 2026-12-25

First public release of **muse-VPS-station** (hub v2.0.0).

### Hub (`src/hub.py`)
- Access vault (`/muse/access`): access-code login, signed HttpOnly session cookie, API key + base URLs + copy buttons.
- Live console v2 (`/muse/console`): live Chromium screenshot, left/double/right click, hover, drag (selection), typing, keys, scroll, URL bar, back/reload.
- Account tabs from the account pool: switch account cookies in the shared browser, save the current login as an account, update the cookies of the open account; `Account in browser` is detected from the browser's real cookies.
- Text & clipboard panel: copy selected text, read page text, read/write the server clipboard, copy to the visitor's clipboard; English + Persian UI.
- OpenAI-compatible reverse proxy under `/muse/v1/*`; path normalisation closes `/muse/v1/../admin/...` with a Bearer key.
- Polish: the “Current page” field now refreshes from `/console/status`; `/_hub/health` reports `version`; no user-specific default domain is compiled in.

### Installer (`install-muse-host.sh` ← `src/install-template.sh` + `src/hub.py`)
- `MUSE_DOMAIN` is explicit for public installs; `MUSE_SKIP_CADDY=1` gives a private/loopback-only install with no domain.
- Re-running (`muse-host-ctl update`) reuses domain/prefix from `secrets/env`; custom `MUSE_STACK_DIR` is now honoured by `muse-host-ctl`.
- muse2api is pinned to the tested snapshot `0da513d8e36b591c0e73dd59fabab4668b6a79fb` (1.6.20).
- All personal paths, domains, IPs, tokens and account names removed; screenshots use a demo instance.

### Docs
- English + Persian README, architecture diagram, four UI screenshots, AGENTS.md handoff brief for coding agents, SHA256SUMS, VERSION.
