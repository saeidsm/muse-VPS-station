# AGENTS.md — handoff brief: install Muse Stack on any VPS

You are a hands-on infrastructure agent. You have shell access (root or sudo) to a Linux VPS. Your job is to **adapt and install Muse Stack** — a self-hosted, OpenAI-compatible API station for muse.ai — using the repository this file lives in, then verify it and tell the user the one thing they must do in a browser.

The stack is three systemd services behind the host's reverse proxy:

| Service | Runs | Listen |
| --- | --- | --- |
| `muse-hub` | `uvicorn hub:app` (embedded in `install-muse-host.sh`) | one **private/loopback** IPv4, port `18890` |
| `muse2api` | upstream gateway, venv `/opt/muse-stack/venv` | `127.0.0.1:18610` |
| `muse-browser` | Google Chrome / Chromium, logged-in muse.ai profile | CDP `127.0.0.1:19210` |

Public URLs (all under prefix `/muse` by default): `/muse/access` (vault), `/muse/console` (live browser), `/muse/admin` (pool admin), `/muse/v1/…` (OpenAI-compatible API), `/muse/_hub/health`.

## Non-negotiables

1. **Read before you write.** Never clobber an existing web-server config. Back up any file before editing (the installer backs up Caddyfiles itself). Do not restart unrelated services.
2. **Secrets never go to git, issues, chats with third parties or your final answer.** They live in `/opt/muse-stack/secrets/` (0600, root): `api.key`, `access.code`, `session.secret`, `env`. When you must report, give the user the vault URL and the access code (they need it to log in); point to the vault for the API key. Never echo the API key.
3. **This is a community wrapper, not an official Muse API.** Do not promise regions or quotas you have not verified. `muse.ai` currently works from a limited set of regions (reported: US / CA / JP / SG / AU). A VPS outside them (e.g. many EU/IR ranges) fails *inside* Muse with a generic “Something went wrong”. Check `curl -sS -o /dev/null -w '%{http_code}' https://muse.ai/` returns 200; if it does not, tell the user before installing.
4. **A Muse account is required and the login step is human (or needs the user's credentials).** The install completes without it, but chat/image/video only work after an account is saved from the live console.

## 1. Preflight (read-only)

```bash
cat /etc/os-release | head -3; uname -m; systemctl --version | head -1; id -u
free -h | head -2; df -h / | tail -1
curl -4 -fsS -m 10 https://ifconfig.me || hostname -I          # public IP (for DNS comparison, do not print into docs)
curl -sS -m 15 -o /dev/null -w 'muse.ai HTTP %{http_code}\n' https://muse.ai/ || true
command -v caddy; systemctl is-active caddy 2>/dev/null || true
docker ps --format '{{.Names}} {{.Image}}' 2>/dev/null | grep -i caddy || true
grep -RIn --include='Caddyfile*' --include='*.caddy' -m1 'servers\|:80\|:443' /etc/caddy /opt 2>/dev/null | head -5 || true
```

You need: Debian/Ubuntu-style distro with **apt-get + systemd**, **x86_64**, about 2 GB RAM free, internet out to GitHub / PyPI / Google / muse.ai.

### Where is the user's domain served?

- `MUSE_DOMAIN=<their domain>` **must already be a site in the host's Caddy** (so HTTPS is handled). Find candidate site addresses, e.g. `ls /etc/caddy /opt/*/Caddyfile* 2>/dev/null`, `systemctl cat caddy 2>/dev/null | grep -E 'ExecStart|--config'`, `systemctl is-active nginx`.
- Confirm DNS: `getent ahostsv4 <domain> | head -1` should show the VPS public IP (if the host is behind a tunnel/CDN this check may differ — say so).
- **Caddy present:** install normally with `MUSE_DOMAIN=<domain>`. The installer finds the Caddyfile, adds a `# muse-stack begin … end` block, validates, reloads, rolls back on failure. If it reports `CADDY_MANUAL`, add the printed block inside the `<domain> { … }` site (backup first), then `caddy validate` + `systemctl reload caddy` (or `docker exec <caddy> caddy reload --config /etc/caddy/Caddyfile --adapter caddyfile` if it runs in Docker; set `MUSE_CADDYFILE=<host path of that Caddyfile>` for the installer when applicable).
- **No Caddy, but Nginx is serving the domain:** run the installer with `MUSE_SKIP_CADDY=1 MUSE_HUB_BIND=127.0.0.1` (or the host's private/docker IP), add the Nginx locations below inside that server block, then `nginx -t && systemctl reload nginx`. Proxy target must be the printed `HUB_BIND:18890`; **`proxy_pass` must not end with a slash** so the `/muse` prefix is preserved; raise `proxy_read_timeout` and body size for image/video.
- **Neither, or no domain:** either install Caddy (`apt-get install -y caddy` only if it is not already installed and the user agreed to add software) and write a minimal site with the domain, or do a private install: `MUSE_SKIP_CADDY=1` (hub then binds a private IP or `127.0.0.1:18890`; the user reaches it through an SSH tunnel or your proxy). State exactly which mode you chose.

```nginx
location = /muse { return 308 /muse/; }
location /muse/ {
    proxy_pass http://127.0.0.1:18890;
    proxy_http_version 1.1;
    proxy_set_header Host $host;
    proxy_set_header X-Forwarded-Proto $scheme;
    proxy_set_header X-Forwarded-Host $host;
    proxy_read_timeout 900s;
    client_max_body_size 100m;
}
```

## 2. Get and install

```bash
# Option A: clone (also lets you read source/docs)
git clone --depth 1 https://github.com/saeidsm/muse-VPS-station.git /opt/muse-VPS-station
cd /opt/muse-VPS-station && sha256sum -c SHA256SUMS.txt

# Option B: one file
mkdir -p /opt/muse-VPS-station && cd /opt/muse-VPS-station
curl -fsSLO https://raw.githubusercontent.com/saeidsm/muse-VPS-station/main/install-muse-host.sh
curl -fsSLO https://raw.githubusercontent.com/saeidsm/muse-VPS-station/main/SHA256SUMS.txt
grep ' install-muse-host.sh$\|install-muse-host.sh$' SHA256SUMS.txt | sha256sum -c -
```

Then, as root:

```bash
sudo MUSE_DOMAIN=<domain> bash /opt/muse-VPS-station/install-muse-host.sh
# private / own proxy:
# sudo MUSE_SKIP_CADDY=1 bash /opt/muse-VPS-station/install-muse-host.sh
```

What it does (already tested; do not rewrite it unless adapting a failure): apt packages (curl, python3-venv, ffmpeg, fonts), finds/installs Chrome or Chromium, creates `/opt/muse-stack/{app,data,secrets,bin,backups,logs}`, downloads the **pinned** muse2api snapshot, generates random secrets (never overwrites non-empty ones), writes `src/hub.py` from the embedded copy, patches muse2api (English admin title, sandboxed fallback Chrome, restricted CDP Origin, managed-update message), builds a venv and installs requirements, creates the unprivileged user `muse` (or `MUSE_SVC_USER`), writes three systemd units and `muse-host-ctl`, a single sudoers line for `MUSE_CTL_USER`, patches Caddy, restarts and verifies.

Useful overrides when the host differs: `MUSE_HUB_PORT`, `MUSE_API_PORT`, `MUSE_CDP_PORT`, `MUSE_STACK_DIR`, `MUSE_HUB_BIND`, `MUSE_CADDYFILE`, `MUSE_REPO_ZIP`, `MUSE_CHROME_NO_SANDBOX=1` (only if Chrome cannot sandbox). Record anything you override.

The last lines look like:

```
================ MUSE STACK INSTALLED ================
Vault (first page) : https://<domain>/muse/access
Access code        : <8-byte hex — secret>
Verification       : hub@<ip>:ok api:ok api-models:ok hub-v1:ok public:ok
Caddy routing      : done
```

The access code is also in `/opt/muse-stack/secrets/access.code` (`muse-host-ctl code` from root). It is a secret: give it to the user, not to logs you publish.

## 3. Verify (do this before saying it works)

```bash
systemctl is-active muse-browser muse2api muse-hub            # expect: active active active
set -a; . /opt/muse-stack/secrets/env; set +a                 # loads HUB bind, ports, keys into your shell
curl -sS "http://${MUSE_HUB_BIND:-127.0.0.1}:${MUSE_HUB_PORT:-18890}${MUSE_PREFIX:-/muse}/_hub/health"
#   → {"ok":true,"version":"2.0.0","prefix":"/muse","upstream":"http://127.0.0.1:18610","cdp":true}
curl -sS -o /dev/null -w 'vault %{http_code}\n'   "https://<domain>/muse/access"     # 200
curl -sS -o /dev/null -w 'console %{http_code} redirect %{redirect_url}\n' "https://<domain>/muse/console"   # 303 → /muse/access
curl -sS -o /dev/null -w 'health %{http_code}\n'  "https://<domain>/muse/_hub/health" # 200
curl -sS -o /dev/null -w 'api-no-key %{http_code}\n' "https://<domain>/muse/v1/models" # 401
curl -sS -o /dev/null -w 'api-with-key %{http_code}\n' -H "Authorization: Bearer ${MUSE2API_KEY}" "https://<domain>/muse/v1/models"  # 200
curl -sS -o /dev/null -w 'traversal %{http_code} redirect %{redirect_url}\n' -H "Authorization: Bearer ${MUSE2API_KEY}" "https://<domain>/muse/v1/../admin/accounts"  # 303 → /muse/access (key must NOT unlock admin)
```

`${MUSE2API_KEY}` comes from the env file you sourced — never echo it. Also check `muse-host-ctl status` shows all three active and `muse-host-ctl urls` exists. If any check fails, read `muse-host-ctl logs hub 150`, `muse-host-ctl logs api 150`, `muse-host-ctl logs browser 80` before retrying.

Then, only when all green, do a real API smoke test (needs a signed-in account, see next section):

```bash
J=/tmp/muse-smoke.json
curl -sS -m 180 -o "$J" -w 'chat HTTP %{http_code} in %{time_total}s\n' "https://<domain>/muse/v1/chat/completions" \
  -H "Authorization: Bearer ${MUSE2API_KEY}" -H 'Content-Type: application/json' \
  -d '{"model":"muse-spark","messages":[{"role":"user","content":"Reply with exactly: MUSE-OK"}],"stream":false}'
head -c 400 "$J"; echo
```

Expect HTTP 200 with an assistant message. Without a saved Muse account expect 400/502 “no account”; that is not an install failure — it is the human step below.

## 4. The human step — sign in to Muse

Tell the user, in their language and in their units:

1. Open `https://<domain>/muse/` and enter the access code → token vault (shows API key + base URLs).
2. **Open live console** → in the live screen sign in to muse.ai (click a field, use “Type text…” + Send text; right-click and drag are real on the screen).
3. When the logged-in Muse appears, set a label and press **Save this login as account**.
4. Open the vault again for the API key and plug it into any OpenAI client: `base_url = https://<domain>/muse/v1`, `api_key = <vault key>`, model `muse-spark` (list at `/muse/v1/models`).

If the user instead gave you their Muse credentials and a browser you can drive, operate the console yourself: the console is plain HTTP under the vault cookie. `curl -c jar -d 'code=<access code>' https://<domain>/muse/access` then use the `/muse/console/*` endpoints, or open the console in a browser. Never put their password in a repo, report or log.

If the live screen stays on “Waiting for browser…”, `muse-browser` is down or CDP is unreachable: `muse-host-ctl restart browser`, then `journalctl -u muse-browser -n 80`.

## 5. Report back (short, evidence-based)

Use this skeleton in the user's language:

```
✅ Muse Stack نصب شد — نسخهٔ hub 2.0.0
- حالت: دامنهٔ https://<domain>/muse  |  خصوصی http://<ip>:18890/muse
- سرویس‌ها: muse-hub, muse2api, muse-browser → active/active/active
- شواهد: health 200 {ok,version,cdp:true} · access 200 · console 303→access · api/key 200 · traversal 303
- گام شما: https://<domain>/muse/access را باز کنید، کد دسترسی <code> را بزنید، در کنسول حساب muse.ai را وارد و Save کنید.
- تست واقعی chat پس از ورود: <نتیجه یا «هنوز انجام نشده چون حسابی وارد نشده»>
```

Say plainly what is verified and what is not. Do not claim a real chat succeeded until you saw HTTP 200 with an assistant message.

## 6. Update, rollback, remove

- Update: `cd /opt/muse-VPS-station && git pull && sudo bash install-muse-host.sh` (domain and prefix are reused from `secrets/env`; secrets, accounts and Chrome profile are kept; Caddy block is updated not duplicated). Or replace `/opt/muse-stack/install-muse-host.sh` and `sudo muse-host-ctl update` (root shell only; `update` refuses `SUDO_UID` from a non-root sudo route).
- Rebuild from source after edits: `python3 tools/build_installer.py` (regenerates `install-muse-host.sh` with `src/hub.py` embedded).
- Caddy rollback: `/opt/muse-stack/backups/Caddyfile.muse-<timestamp>` → copy back, reload Caddy.
- Full removal: `systemctl disable --now muse-hub muse2api muse-browser`, delete `/etc/systemd/system/muse-hub.service`, `/etc/systemd/system/muse2api.service`, `/etc/systemd/system/muse-browser.service`, `/usr/local/bin/muse-host-ctl`, `/etc/sudoers.d/muse-host`, `/opt/muse-stack`, then remove the `# muse-stack begin … end` block and reload Caddy. User `muse` may remain.

## 7. Pitfalls we already hit

- **Installer stops with “patch did not apply”.** Upstream muse2api changed. The default `MUSE_REPO_ZIP` is pinned to the tested commit `0da513d8e36b591c0e73dd59fabab4668b6a79fb` (v1.6.20). Do not switch to `main`; adapt `src/install-template.sh` patches and rebuild if truly needed.
- **Hub on loopback but another container needs it.** Bind a private bridge IP, e.g. `MUSE_HUB_BIND=172.17.0.1`, allow port 18890 only for that private network; never expose 18890 publicly when the hub exists behind Caddy.
- **Caddy in Docker.** The patcher tries `docker exec <caddy> caddy reload --config /etc/caddy/Caddyfile`. If the config path differs, pass `MUSE_CADDYFILE` and add the block manually; test `curl https://<domain>/muse/access`.
- **Unreachable private IP in no-domain mode.** Rerun with `MUSE_HUB_BIND=127.0.0.1` and use an SSH tunnel, or explicitly `0.0.0.0` only behind a firewall.
- **Chrome sandbox errors on exotic kernels.** `MUSE_CHROME_NO_SANDBOX=1` on the install command (documented fallback, weaker isolation).
- **Public API key can’t reach admin.** `/muse/v1/../admin/...` with Bearer must 303 to the gate in v2.0.0; if it returns 200, the deployed hub is old — reinstall v2.
- **Idempotence.** Re-running the installer is supported and keeps secrets/accounts; use `MUSE_ROTATE_KEYS=1` only when the user wants old keys invalidated.
- **Don’t invent facts.** Region list, plan limits and model list are set by muse.ai / upstream; read `/muse/v1/models` and `/muse/admin` rather than assuming.
