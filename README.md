# Muse Stack — a self-hosted API station for muse.ai

[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![Hub](https://img.shields.io/badge/muse--hub-v2.0.0-7c9cff)](#repo-layout)
[![Platform](https://img.shields.io/badge/OS-Debian%20%2F%20Ubuntu%20(x86__64)-success)](#requirements)

**فارسی:** [README.fa.md](README.fa.md) — توضیح کامل فارسی

A one-command installer that turns a fresh Linux VPS into an always-on **OpenAI-compatible API for [muse.ai](https://muse.ai/)** — with a locked token vault, a live browser console (real mouse, right-click, drag, text & clipboard), and multi-account tabs.

> Unofficial, community-made. Not affiliated with Meta or muse.ai. Muse is a web app without an official public API; `muse2api` drives a real signed-in Chromium and this project packages the whole station so it runs without you keeping a laptop open.

![Muse Stack architecture](docs/screenshots/00-architecture.png)

## What it does

| Piece | What you get |
| --- | --- |
| **`/muse/access` — access vault** | One access code unlocks everything. After login it shows your **API key (Bearer)**, the public API base URL, and a copy button. The key sits behind an HttpOnly signed cookie — it is never in a URL. |
| **`/muse/console` — live console v2** | See the server-side Chromium live and drive it from any browser: **left click, double click, right click (native Muse context menu), hover, drag** to select text or move things, type, Tab/Enter/Backspace, scroll, go to URL, Back/Reload. |
| **Account tabs** | One tab per saved Muse account (read from the account pool). Click a tab to put that account's cookies into the browser and reopen `muse.ai`. “Save this login as account” captures the current session; “Update this tab’s saved cookies” refreshes the record of the account that is actually Open. |
| **Text & clipboard** | Drag over text → **Copy selected text**; **Read page text** pulls all visible text of the page; read/write the **server clipboard**; one click copies to **your own clipboard**. |
| **`/muse/v1/*` — OpenAI-compatible API** | Chat, images and video through muse2api’s account pool (LRU rotation + fallback). Works with any OpenAI SDK by changing `base_url`, plus `/muse/admin` for the upstream pool dashboard. |
| **One installer, systemd, unprivileged** | Installs Debian/Ubuntu packages, a venv, Google Chrome/Chromium, three hardened systemd units running as a dedicated `muse` user, secrets (0600), and surgically patches your existing Caddyfile under `# muse-stack begin/end`. |

### Screenshots (demo instance)

| | |
| --- | --- |
| **Access vault — the only public page is a code prompt**<br>![access vault](docs/screenshots/01-access-vault.png) | **Unlocked vault — API key + base URLs**<br>![token vault](docs/screenshots/02-token-vault.png) |
| **Live console — tab per account, live screen, mouse, keyboard**<br>![live console](docs/screenshots/03-live-console.png) | **Text & clipboard — page text pulled into the box**<br>![console clipboard](docs/screenshots/04-console-text-clipboard.png) |

*Screenshots come from a test instance with a fake upstream, example domain `muse.example.com`, demo accounts `acc-west` / `acc-east` and a placeholder API key. A real install uses your domain and freshly generated random values.*

## Why it is useful

- **Muse from anywhere.** muse.ai currently serves only some regions (reported: US / CA / JP / SG / AU) and sign-in from elsewhere fails with a generic “Something went wrong”. Put the browser on a VPS that Muse accepts and use it from any country through the console.
- **Always on, no laptop.** The signed-in Chromium lives on the server. Your laptop can sleep.
- **Bots and apps get a normal API.** Point any OpenAI-compatible client at `https://YOUR_DOMAIN/muse/v1` with the bearer key. One key covers the account pool.
- **You keep control of the browser.** When Muse changes its UI or asks for a verification step, open the live console and finish it by hand with a real mouse and keyboard — no VNC, no SSH tunnel to an X server.
- **Copy answers out easily.** Chat text can be dragged and copied, the whole page text read, or moved through the server clipboard.
- **Safe by default.** Only Caddy is public. The hub listens on one private address (never `0.0.0.0` unless you insist). CDP is bound to loopback with a restricted Origin. Services run as the unprivileged system user `muse`.

## Requirements

- Debian 12 / Ubuntu 22.04+ (systemd), **x86_64**, root access, ~2 GB RAM recommended, a few GB disk.
- A **domain pointing to the VPS** (for the automatic HTTPS setup) and an existing **Caddy** serving that domain — the installer finds the Caddyfile and adds a marked `handle /muse/*` block, backing it up first.
- Outbound HTTPS to `github.com`, `dl.google.com` (if Chrome must be installed), PyPI and `muse.ai`.
- The VPS must be in a region where **muse.ai allows sign-in** (see above). A local Iranian IP or a blocked datacenter range will fail inside Muse, not inside this stack.

No Caddy? Run with `MUSE_SKIP_CADDY=1` (private mode) and put your own reverse proxy in front — see [Configuration](#configuration). Nginx snippet is included at the end of this file.

## Quick start

On the VPS, as root (or with `sudo`):

```bash
curl -fsSLO https://raw.githubusercontent.com/saeidsm/muse-VPS-station/main/install-muse-host.sh
sha256sum install-muse-host.sh        # compare with SHA256SUMS.txt from the same repo

sudo MUSE_DOMAIN=muse.example.com bash install-muse-host.sh
```

Replace `muse.example.com` with the domain already served by your Caddy. The script is idempotent and is safe to re-run for updates (it reuses the saved domain; existing keys, accounts and data are kept).

At the end it prints a green **`MUSE STACK INSTALLED`** block with the **Access code**, the vault URL and a `VERIFY:` line, for example:

```
VERIFY: hub@10.x.x.x:ok api:ok api-models:ok hub-v1:ok public:ok
```

Keep the access code private. You can read it again later from a root shell:

```bash
muse-host-ctl code      # the access code
muse-host-ctl urls      # every URL, including the internal API base
```

### Private / no-domain install

```bash
sudo MUSE_SKIP_CADDY=1 bash install-muse-host.sh
```

The hub binds an RFC1918 private IPv4 or loopback and serves the same pages at `http://HUB_BIND:18890/muse/access`. Reach it through an SSH tunnel (`ssh -L 18890:127.0.0.1:18890 root@vps`) or your own reverse proxy. If the installer guesses a private address you cannot reach, pass `MUSE_HUB_BIND=...` explicitly (use `0.0.0.0` only behind a firewall).

### With your own Nginx (instead of Caddy)

```nginx
location = /muse { return 308 /muse/; }
location /muse/ {
    proxy_pass http://127.0.0.1:18890;   # no trailing slash: keep the /muse prefix
    proxy_http_version 1.1;
    proxy_set_header Host $host;
    proxy_set_header X-Forwarded-Proto $scheme;
    proxy_set_header X-Forwarded-Host $host;
    proxy_read_timeout 900s;             # chat/image/video can take minutes
    client_max_body_size 100m;
}
```

Then install with `MUSE_SKIP_CADDY=1 MUSE_HUB_BIND=127.0.0.1 ...` (or the default private IP) and route HTTPS yourself.

## After install — signing a Muse account in

1. Open `https://YOUR_DOMAIN/muse/` (it redirects to `/muse/access`) and enter the access code. You land in the token vault.
2. Click **Open live console**. The left side is a live view of the server's Chromium on `muse.ai`; the right side holds the controls.
3. Sign in to Muse in that view. Useful tools:
   - click / double-click / **right-click** directly on the screen; **drag** to select text; hover by moving the pointer;
   - “Type text…” + **Send text** for fields; **Enter / Tab / Backspace**; Page up/down; the URL bar + **Go**; Back / Reload;
   - on a login form, click the field in the screen first so it has focus, then type.
4. When you see your logged-in Muse, give it a label and press **Save this login as account**. It is written (as cookies) into the account pool that the API uses.
5. For another account: switch to the right tab (or sign out in Muse, sign the next one in), repeat and save with a new label.
6. The **Accounts** tabs above the screen list every saved account. Clicking a tab switches the browser to that account's cookies (`Account in browser` shows which record the real browser matches). **Update this tab’s saved cookies** refreshes the stored cookies for the account currently open.

> The console and the API share the same Chromium profile. Switching an account tab changes the cookies of that one browser, so the pool and the visible browser reflect the same session. The hub identifies the active account from the cookies actually present in the browser, not from what you last clicked.

### First real API call

The vault shows your key (`Authorization: Bearer …`). From your own machine:

```bash
export MUSE_API_KEY='paste-from-vault'
export MUSE_BASE='https://YOUR_DOMAIN/muse/v1'

curl -sS "$MUSE_BASE/models" -H "Authorization: Bearer $MUSE_API_KEY"

curl -sS "$MUSE_BASE/chat/completions" \
  -H "Authorization: Bearer $MUSE_API_KEY" \
  -H 'Content-Type: application/json' \
  -d '{"model":"muse-spark","messages":[{"role":"user","content":"Reply with exactly: HELLO"}],"stream":false}'
```

`muse-spark` is the chat model; call `/models` for the authoritative list of chat/image/video model ids exposed by your installed muse2api version.

### Use it from an OpenAI SDK

```python
from openai import OpenAI

client = OpenAI(base_url="https://YOUR_DOMAIN/muse/v1", api_key="paste-from-vault")
r = client.chat.completions.create(
    model="muse-spark",
    messages=[{"role": "user", "content": "Hello Muse!"}],
)
print(r.choices[0].message.content)
```

## Configuration

All options are environment variables passed on the install/update command line. Defaults work for most servers.

| Variable | Default | Meaning |
| --- | --- | --- |
| `MUSE_DOMAIN` | — (auto-read on update) | Public domain served by your Caddy. Required for a public install. |
| `MUSE_PREFIX` | `/muse` | URL path prefix for every page and the API. |
| `MUSE_HUB_PORT` | `18890` | Port the hub binds on its single private address. |
| `MUSE_API_PORT` | `18610` | Loopback port of muse2api. |
| `MUSE_CDP_PORT` | `19210` | Loopback Chrome DevTools port. |
| `MUSE_STACK_DIR` | `/opt/muse-stack` | Where code, venv, data, secrets and logs live. |
| `MUSE_HUB_BIND` | auto: first RFC1918 private IPv4, else `127.0.0.1` | The one address the hub listens on. |
| `MUSE_SVC_USER` | `muse` | Unprivileged system account running all three services. |
| `MUSE_CTL_USER` | same as `MUSE_SVC_USER` | The only account granted passwordless sudo for the fixed `muse-host-ctl` helper. |
| `MUSE_SKIP_CADDY` | `0` | `1` = do not touch Caddy (private mode / your own proxy). |
| `MUSE_CADDYFILE` | auto-detected | Explicit Caddyfile path if auto-detection is ambiguous. |
| `MUSE_ROTATE_KEYS` | `0` | `1` = regenerate API key, access code and session secret on this run. |
| `MUSE_REPO_ZIP` | pinned muse2api archive (see below) | Override the downloaded muse2api snapshot. |
| `MUSE_CHROME_NO_SANDBOX` | `0` | `1` = fallback if the kernel cannot run Chrome's sandbox. |

**Caddy auto-patch.** The installer looks for a running `caddy` process/unit, common Caddyfile paths, or any small config file containing your domain. It inserts, inside the site block for `MUSE_DOMAIN`:

```caddyfile
# muse-stack begin
redir /muse /muse/ 308
handle /muse/* {
    reverse_proxy <HUB_BIND>:18890
}
# muse-stack end
```

It validates the result and reloads Caddy; on failure it restores the backup from `/opt/muse-stack/backups/Caddyfile.muse-*` and prints the manual lines. If Caddy runs in Docker and is not detected, set `MUSE_CADDYFILE` to the host path of its Caddyfile or add those lines yourself and `caddy reload`.

## Security model

- **Secrets never in git or URLs.** Generated on the server under `/opt/muse-stack/secrets/` (directory `700`, files `600`, root): `api.key`, `access.code`, `session.secret`, `env`.
- **Access gate.** Every hub page except the login form needs a signed HttpOnly cookie (`SameSite=Lax`, `Secure` behind HTTPS). Wrong codes redirect back with an error; logout clears it.
- **API key does not unlock admin.** `/muse/v1/…` is the only prefix allowed without the cookie, and paths are normalised before routing, so `Bearer` requests such as `/muse/v1/../admin/accounts` (with `..`, `%2e%2e`, `..%2f`) redirect to the gate instead of reaching the admin API.
- **Least exposure.** Hub binds one private/loopback IP; muse2api on `127.0.0.1:18610`; Chrome CDP on `127.0.0.1:19210` with `--remote-allow-origins=http://127.0.0.1:19210` (not `*`).
- **Unprivileged services.** `muse-browser`, `muse2api`, `muse-hub` run as `muse`. Code, venv, bin, secrets, backups are root-owned; only `data/` and `logs/` belong to `muse`. The in-app one-click updater is disabled for this reason.
- **No general sudo.** One line in `/etc/sudoers.d/muse-host`: only `MUSE_CTL_USER` may run `/usr/local/bin/muse-host-ctl` as root without a password. `update` still refuses to run through sudo; use a real root shell.
- **Chrome sandbox on.** Chrome runs with its SUID sandbox (the installer fixes ownership/mode of the sandbox helper). `MUSE_CHROME_NO_SANDBOX=1` is only a fallback.

## Operations

```bash
muse-host-ctl status                          # systemctl status of the 3 units
muse-host-ctl restart hub|api|browser         # or: restart, start, stop
muse-host-ctl logs hub 150                    # journal tail (hub|api|browser)
muse-host-ctl urls                            # URLS.txt: all public + internal URLs
muse-host-ctl code                            # print access code (root)
sudo muse-host-ctl update                     # root only: re-run the installed installer
```

Useful paths:

| Path | Content |
| --- | --- |
| `/opt/muse-stack/app/hub.py` | the hub (vault, console, proxy) — embedded in the installer |
| `/opt/muse-stack/app/muse2api/` | upstream gateway source (patched at install) |
| `/opt/muse-stack/data/muse2api/data/accounts.json` | account pool (cookies — sensitive) |
| `/opt/muse-stack/data/profiles/generate` | Chromium profile of the logged-in Muse |
| `/opt/muse-stack/backups/` | Caddyfile backups |
| `/opt/muse-stack/logs/` | install-time helper logs |

### Update

```bash
cd /path/to/muse-VPS-station && git pull
sudo bash install-muse-host.sh          # domain/prefix are reused from secrets/env
```

or replace `/opt/muse-stack/install-muse-host.sh` and run `sudo muse-host-ctl update`. Re-running regenerates app files and units from the installer, keeps existing secrets (pass `MUSE_ROTATE_KEYS=1` to rotate), keeps accounts and the browser profile, reloads services and re-checks Caddy (no duplicate block).

### Backup & uninstall

Back up `/opt/muse-stack/secrets/` and `/opt/muse-stack/data/` (they contain the API key, access code and live Muse cookies). To remove the stack completely:

```bash
systemctl disable --now muse-hub muse2api muse-browser
rm -f /etc/systemd/system/muse-hub.service /etc/systemd/system/muse2api.service /etc/systemd/system/muse-browser.service
rm -f /usr/local/bin/muse-host-ctl /etc/sudoers.d/muse-host
systemctl daemon-reload
rm -rf /opt/muse-stack
# then delete the "# muse-stack begin … # muse-stack end" block from your Caddyfile and reload Caddy
```

## Troubleshooting

| Symptom | What to check / do |
| --- | --- |
| `VERIFY: … public:unverified` | DNS not pointing yet, port 443 blocked, or Caddy did not pick up the block. Check `caddy validate` / `systemctl reload caddy`, compare `/opt/muse-stack/backups/Caddyfile.muse-*`. |
| Console screen says *Waiting for browser…* | `muse-host-ctl status` → is `muse-browser` active? `journalctl -u muse-browser -n 80`. CDP must answer on `127.0.0.1:19210`. |
| Chrome dies on start (sandbox) | `MUSE_CHROME_NO_SANDBOX=1 sudo -E bash install-muse-host.sh` and inspect `journalctl -u muse-browser`. |
| Muse login loops / “Something went wrong” after submitting | The VPS region is not accepted by muse.ai, or the account itself is from a blocked region. Try a VPS in US/CA/JP/SG/AU; a generic proxy on the laptop is not enough because the browser is on the server. |
| API 502 / “no account” | You have not signed in and saved an account yet (console → sign in → Save this login as account), or all pooled accounts are exhausted/cooling. `/muse/admin` shows account status. |
| `401` on `/muse/v1/models` | Missing/incorrect `Authorization: Bearer <key>`; the key is in the vault (or `/opt/muse-stack/secrets/api.key`). |
| Update says *set your public domain* | You passed no domain on a fresh install, or `secrets/env` is missing. Pass `MUSE_DOMAIN=…` (or `MUSE_SKIP_CADDY=1`). |
| Installer stops with *patch did not apply* | Upstream muse2api changed. The default `MUSE_REPO_ZIP` is pinned to the tested commit; restore it (or adapt the patches in `src/install-template.sh` and rebuild). |
| Other containers on the host need the API | Give the hub a docker-bridge/private IP: `MUSE_HUB_BIND=172.17.0.1`, and allow the port for that private network only. |

## Repository layout

```
install-muse-host.sh        ← generated, self-contained installer (hub embedded as base64) — run this on a VPS
src/hub.py                  ← readable source of the hub (vault + console + proxy), v2.0.0
src/install-template.sh     ← installer template with @@HUB_B64@@ placeholder
tools/build_installer.py    ← rebuilds install-muse-host.sh from src/ (python3 tools/build_installer.py)
docs/architecture.svg|png   ← the diagram above
docs/screenshots/*.png      ← UI screenshots (demo instance)
AGENTS.md                   ← handoff brief: give it to your coding agent and it installs/adapts on any VPS
README.fa.md                ← فارسی
SHA256SUMS.txt              ← checksums of the generated installer and hub source
VERSION                     ← 2.0.0
```

**What is upstream, what is ours.** `hub.py`, the installer/template, docs and screenshots are this project (MIT). The gateway `muse2api` is a separate MIT project ([czg86389-hub/muse2api](https://github.com/czg86389-hub/muse2api)); the installer downloads the **pinned snapshot `0da513d8e36b591c0e73dd59fabab4668b6a79fb`** (muse2api 1.6.20, the version tested here) and applies small patches to its `admin.html` (English title), `engine.py` (sandbox + restricted CDP Origin + English locale) and `app.py` (managed-update message). You can override the snapshot with `MUSE_REPO_ZIP`.

## Tested & limitations

- Installed and running on an x86_64 Debian/Ubuntu-style systemd host. The released hub v2.0.0 was re-run in a local Chromium (headless-shell 159) against a mock upstream for the console tests shown here, including clicks, right-click, drag-selection, clipboard and account tabs; account switching was verified against the mock upstream and the live cookie-matching path, not by signing a second real Muse account in from this release.
- `muse.ai` is a closed web app: an update on their side can break automation. This station does not bypass Muse’s terms or region policy — it only runs the browser where Muse works.
- One shared API key for the whole account pool; requests rotate between healthy accounts (least-recently-used). There is no per-bot hard binding to one account yet.
- The install helper targets Debian/Ubuntu + systemd + x86_64. Other distros/arch work in principle but are untested.
- Default ports: if any is taken, set `MUSE_HUB_PORT` / `MUSE_API_PORT` / `MUSE_CDP_PORT` before installing.

## Credits & license

MIT © 2026 Saeid — see [LICENSE](LICENSE). Built on top of the excellent [muse2api](https://github.com/czg86389-hub/muse2api) (MIT) and the Muse web app by Meta. “Muse” and “muse.ai” belong to their owners.
