#!/usr/bin/env bash
# Muse Stack host installer for Debian/Ubuntu (systemd). Run as root.
#   sudo MUSE_DOMAIN=muse.example.com bash install-muse-host.sh
# Options: MUSE_DOMAIN MUSE_PREFIX MUSE_HUB_PORT MUSE_API_PORT MUSE_CDP_PORT MUSE_STACK_DIR
#   MUSE_SVC_USER MUSE_CTL_USER MUSE_HUB_BIND MUSE_SKIP_CADDY=1 MUSE_ROTATE_KEYS=1
#   MUSE_REPO_ZIP=<pinned muse2api archive URL> MUSE_CHROME_NO_SANDBOX=1
set -euo pipefail

DOMAIN="${MUSE_DOMAIN:-}"
PREFIX="${MUSE_PREFIX:-/muse}"
PREFIX="/${PREFIX#/}"; PREFIX="${PREFIX%/}"
HUB_PORT="${MUSE_HUB_PORT:-18890}"
API_PORT="${MUSE_API_PORT:-18610}"
CDP_PORT="${MUSE_CDP_PORT:-19210}"
STACK="${MUSE_STACK_DIR:-/opt/muse-stack}"
REPO_ZIP="${MUSE_REPO_ZIP:-https://github.com/czg86389-hub/muse2api/archive/0da513d8e36b591c0e73dd59fabab4668b6a79fb.zip}"
SVC_USER="${MUSE_SVC_USER:-muse}"
CTL_USER="${MUSE_CTL_USER:-$SVC_USER}"
HUB_BIND="${MUSE_HUB_BIND:-}"

say(){ printf '\n\033[1;36m== %s\033[0m\n' "$*"; }
warn(){ printf '\033[1;33mWARN: %s\033[0m\n' "$*"; }

if [ "$(id -u)" -ne 0 ]; then echo "Run as root: sudo bash $0"; exit 1; fi
# Re-running on an existing install (muse-host-ctl update) needs no arguments: reuse the
# public base saved in secrets/env. http:// means a private-only install (no Caddy step).
if [ -z "$DOMAIN" ] && [ -s "$STACK/secrets/env" ]; then
  pb="$(sed -n 's|^MUSE_PUBLIC_BASE=https://\([^/]*\).*|\1|p' "$STACK/secrets/env" | head -1)"
  if [ -n "$pb" ]; then DOMAIN="$pb"; fi
  if [ -z "$DOMAIN" ] && grep -q '^MUSE_PUBLIC_BASE=http://' "$STACK/secrets/env"; then export MUSE_SKIP_CADDY="${MUSE_SKIP_CADDY:-1}"; fi
fi
if [ -z "$DOMAIN" ] && [ "${MUSE_SKIP_CADDY:-0}" != "1" ]; then
  echo "ERROR: set your public domain: sudo MUSE_DOMAIN=muse.example.com bash $0" >&2
  echo "       (or add MUSE_SKIP_CADDY=1 for a private-IP / localhost-only install)" >&2
  exit 1
fi

say "1/9 Installing system packages"
export DEBIAN_FRONTEND=noninteractive
if command -v apt-get >/dev/null 2>&1; then
  apt-get update -qq
  apt-get install -y -qq curl ca-certificates python3 python3-venv python3-pip fonts-dejavu-core ffmpeg procps >/dev/null
else
  warn "apt-get not found; assuming curl/python3/ffmpeg are already installed."
fi

# Hub listens on ONE explicit address, never 0.0.0.0. Automatic selection accepts ONLY
# RFC1918 private IPv4 addresses and loopback; a public IP is never chosen automatically.
is_private_ipv4(){ case "$1" in 10.*|192.168.*|172.1[6-9].*|172.2[0-9].*|172.3[01].*) return 0;; *) return 1;; esac; }
if [ -z "$HUB_BIND" ]; then
  for ip in $(hostname -I 2>/dev/null || true); do
    if is_private_ipv4 "$ip"; then HUB_BIND="$ip"; break; fi
  done
fi
if [ -z "$HUB_BIND" ] && command -v ip >/dev/null 2>&1; then
  ip4="$(ip -4 -o addr show dev docker0 2>/dev/null | awk '{print $4}' | cut -d/ -f1 | head -1 || true)"
  if [ -n "$ip4" ] && is_private_ipv4 "$ip4"; then HUB_BIND="$ip4"; fi
fi
if [ -z "$HUB_BIND" ]; then
  for ip in $(hostname -I 2>/dev/null || true); do
    case "$ip" in 127.*) HUB_BIND="$ip"; break;; esac
  done
fi
if [ -z "$HUB_BIND" ]; then HUB_BIND="127.0.0.1"; fi
case "$HUB_BIND" in
  10.*|192.168.*|172.1[6-9].*|172.2[0-9].*|172.3[01].*|127.*|::1|localhost) ;;
  *) warn "MUSE_HUB_BIND=$HUB_BIND is not a private or loopback address (used only because it was set explicitly)." ;;
esac
echo "Hub bind address: ${HUB_BIND}:${HUB_PORT} (override with MUSE_HUB_BIND=...)"

if [ -n "$DOMAIN" ]; then
  PUBLIC_ORIGIN="https://${DOMAIN}"
  PUBLIC_BASE="${PUBLIC_ORIGIN}${PREFIX}"
else
  PUBLIC_ORIGIN=""
  PUBLIC_BASE="http://${HUB_BIND}:${HUB_PORT}${PREFIX}"
fi

say "2/9 Locating Chromium / Google Chrome"
CHROME_BIN=""
for c in /usr/bin/google-chrome-stable /usr/bin/google-chrome /usr/bin/chromium /usr/bin/chromium-browser /snap/bin/chromium; do
  if [ -x "$c" ]; then CHROME_BIN="$c"; break; fi
done
if [ -z "$CHROME_BIN" ]; then
  echo "No browser found; installing Google Chrome (deb) ..."
  if curl -fsSL -m 120 -o /tmp/muse-google-chrome.deb https://dl.google.com/linux/direct/google-chrome-stable_current_amd64.deb; then
    apt-get install -y -qq /tmp/muse-google-chrome.deb >/dev/null || warn "Chrome deb install failed; will try Chromium."
  fi
  for c in /usr/bin/google-chrome-stable /usr/bin/google-chrome /usr/bin/chromium /usr/bin/chromium-browser; do
    if [ -x "$c" ]; then CHROME_BIN="$c"; break; fi
  done
fi
if [ -z "$CHROME_BIN" ]; then
  apt-get install -y -qq chromium >/dev/null || true
  for c in /usr/bin/chromium /usr/bin/chromium-browser /snap/bin/chromium; do
    if [ -x "$c" ]; then CHROME_BIN="$c"; break; fi
  done
fi
if [ -z "$CHROME_BIN" ]; then echo "ERROR: no Chromium/Chrome binary found."; exit 1; fi
echo "Browser: $CHROME_BIN"
# Chrome's own SUID sandbox helper must stay root-owned + setuid when the package ships one.
for sb in /opt/google/chrome/chrome-sandbox /usr/lib/chromium/chromium-sandbox /usr/lib/chromium-browser/chrome-sandbox; do
  if [ -f "$sb" ]; then chown root:root "$sb" && chmod 4755 "$sb" || true; fi
done

say "3/9 Creating $STACK"
mkdir -p "$STACK"/{app,data,secrets,bin,backups,logs}
chmod 700 "$STACK/secrets"
umask 022

say "4/9 Downloading muse2api"
TMP="$(mktemp -d)"; trap 'rm -rf "$TMP"' EXIT
curl -fsSL -m 180 -o "$TMP/muse2api.zip" "$REPO_ZIP"
python3 - "$TMP/muse2api.zip" "$STACK/app/muse2api" <<'PYZIP'
import sys, zipfile, os, shutil, tempfile
zpath, dest = sys.argv[1], sys.argv[2]
td = tempfile.mkdtemp()
with zipfile.ZipFile(zpath) as z:
    z.extractall(td)
roots = [os.path.join(td, d) for d in os.listdir(td) if os.path.isdir(os.path.join(td, d))]
if not roots:
    raise SystemExit("empty zip")
os.makedirs(dest, exist_ok=True)
for item in os.listdir(roots[0]):
    s = os.path.join(roots[0], item); d = os.path.join(dest, item)
    if os.path.isdir(s):
        shutil.copytree(s, d, dirs_exist_ok=True)
    else:
        shutil.copy2(s, d)
shutil.rmtree(td)
print("extracted to", dest)
PYZIP

say "5/9 Generating secrets and environment"
SEC="$STACK/secrets"
if [ "${MUSE_ROTATE_KEYS:-0}" = "1" ] || [ ! -s "$SEC/api.key" ]; then
  python3 -c 'import secrets; print("m2a_"+secrets.token_urlsafe(32))' > "$SEC/api.key"
fi
if [ "${MUSE_ROTATE_KEYS:-0}" = "1" ] || [ ! -s "$SEC/access.code" ]; then
  python3 -c 'import secrets; print(secrets.token_hex(8))' > "$SEC/access.code"
fi
if [ "${MUSE_ROTATE_KEYS:-0}" = "1" ] || [ ! -s "$SEC/session.secret" ]; then
  python3 -c 'import secrets; print(secrets.token_hex(32))' > "$SEC/session.secret"
fi
chmod 600 "$SEC"/*
API_KEY="$(cat "$SEC/api.key")"
ACCESS_CODE="$(cat "$SEC/access.code")"
SESSION_SECRET="$(cat "$SEC/session.secret")"

umask 077
cat > "$SEC/env" <<EOF
MUSE_PREFIX=$PREFIX
MUSE_PUBLIC_BASE=$PUBLIC_BASE
MUSE2API_KEY=$API_KEY
MUSE2API_HOST=127.0.0.1
MUSE2API_PORT=$API_PORT
MUSE2API_PUBLIC_BASE=$PUBLIC_BASE
MUSE2API_CHROMIUM=$CHROME_BIN
MUSE2API_CDP_PORT=$CDP_PORT
MUSE2API_PROFILE_ROOT=$STACK/data/profiles
MUSE2API_HOME=$STACK/data/muse2api
MUSE2API_CONCURRENCY=2
MUSE2API_MANAGED_DEPLOYMENT=1
MUSE2API_IMAGE_TIMEOUT=240
MUSE2API_VIDEO_TIMEOUT=600
MUSE2API_CHAT_TIMEOUT=300
MUSE_ACCESS_CODE=$ACCESS_CODE
MUSE_SESSION_SECRET=$SESSION_SECRET
MUSE_UPSTREAM_URL=http://127.0.0.1:$API_PORT
MUSE_CDP_URL=http://127.0.0.1:$CDP_PORT
MUSE_CHROME_BIN=$CHROME_BIN
MUSE_CHROME_NO_SANDBOX=${MUSE_CHROME_NO_SANDBOX:-0}
MUSE_HUB_BIND=$HUB_BIND
MUSE_INTERNAL_BASE=http://${HUB_BIND}:${HUB_PORT}${PREFIX}
LANG=en_US.UTF-8
HOME=$STACK/data/home
EOF
chmod 600 "$SEC/env"
umask 022

say "6/9 Writing hub, browser launcher and English admin patch"
base64 -d > "$STACK/app/hub.py" <<'HUB_B64_EOF'
@@HUB_B64@@
HUB_B64_EOF

python3 - "$STACK/app/muse2api/admin.html" "$STACK/app/muse2api/engine.py" "$STACK/app/muse2api/app.py" <<'PYPATCH'
import sys
ap, ep, appp = sys.argv[1], sys.argv[2], sys.argv[3]

# 1) Admin page: English by default with an English title.
a = open(ap, encoding="utf-8").read()
a = a.replace("<html lang=\"zh-CN\">", "<html lang=\"en\">")
a = a.replace("<title>muse2api · 账号池控制台</title>", "<title>Muse Admin · muse2api</title>")
if "<title>Muse Admin · muse2api</title>" not in a:
    raise SystemExit("admin.html title patch did not apply")
open(ap, "w", encoding="utf-8").write(a)

# 2) Engine fallback browser: sandbox ON, Origin allow-list instead of '*', English locale.
e = open(ep, encoding="utf-8").read()
old_sb = '"--headless=new", "--no-sandbox", "--disable-gpu",'
new_sb = '"--headless=new", *(["--no-sandbox"] if os.environ.get("MUSE_CHROME_NO_SANDBOX") == "1" else []), "--disable-gpu",'
if old_sb in e:
    e = e.replace(old_sb, new_sb)
elif new_sb not in e:
    raise SystemExit("engine.py sandbox patch did not apply")
old_or = '"--remote-allow-origins=*",'
new_or = 'f"--remote-allow-origins=http://127.0.0.1:{self.cfg.cdp_port}",'
if old_or in e:
    e = e.replace(old_or, new_or)
elif new_or not in e:
    raise SystemExit("engine.py origin patch did not apply")
old_prof = '"--user-data-dir={self.cfg.profile_dir}",'
new_prof = ('"--user-data-dir={self.cfg.profile_dir}",\n'
            '                "--lang=en-US", "--accept-lang=en-US,en", "--disable-features=Translate,TranslateUI",')
if '--accept-lang=en-US,en' not in e:
    if old_prof not in e:
        raise SystemExit("engine.py locale patch did not apply")
    e = e.replace(old_prof, new_prof, 1)
open(ep, "w", encoding="utf-8").write(e)

# 3) In-app one-click updater is disabled (managed deployment): code is root-owned.
#    Keep its refusal message English so the admin page never shows Chinese.
app_src = open(appp, encoding="utf-8").read()
old_msg = "此实例通过镜像部署，请从配置的仓库分支构建并更新容器"
new_msg = "This instance is managed by the host installer; update it as root: muse-host-ctl update"
if old_msg in app_src:
    app_src = app_src.replace(old_msg, new_msg)
elif new_msg not in app_src:
    raise SystemExit("app.py managed-deployment message patch did not apply")
open(appp, "w", encoding="utf-8").write(app_src)
print("admin.html + engine.py + app.py patched (English admin; sandboxed fallback Chrome; restricted CDP origin; managed update)")
PYPATCH

cat > "$STACK/bin/browser-start.sh" <<EOF
#!/bin/bash
# Dedicated login browser. muse2api reuses this CDP endpoint (same profile).
set -u
PORT=$CDP_PORT
PROFILE="$STACK/data/profiles/generate"
CHROME="$CHROME_BIN"
mkdir -p "\$PROFILE" "$STACK/logs"
# If another browser already owns the CDP port (e.g. muse2api launched it), wait instead of fighting for the port.
while curl -sf -m 1 "http://127.0.0.1:\$PORT/json/version" >/dev/null 2>&1; do sleep 3; done
# Chrome runs as the unprivileged service user WITH its sandbox enabled.
# Set MUSE_CHROME_NO_SANDBOX=1 only as an explicit fallback for kernels that cannot sandbox.
SANDBOX_ARGS=()
if [ "\${MUSE_CHROME_NO_SANDBOX:-0}" = "1" ]; then SANDBOX_ARGS+=(--no-sandbox); fi
exec "\$CHROME" --headless=new --disable-gpu --disable-dev-shm-usage "\${SANDBOX_ARGS[@]}" \\
  --no-first-run --no-default-browser-check --disable-background-networking \\
  --window-size=1440,1000 --remote-debugging-address=127.0.0.1 --remote-debugging-port="\$PORT" \\
  --remote-allow-origins="http://127.0.0.1:\$PORT" \\
  --user-data-dir="\$PROFILE" --lang=en-US --accept-lang=en-US,en --disable-features=Translate,TranslateUI \\
  https://muse.ai/ >>"$STACK/logs/chromium.log" 2>&1
EOF
chmod +x "$STACK/bin/browser-start.sh"

say "7/9 Installing Python environment"
if [ ! -x "$STACK/venv/bin/python" ]; then python3 -m venv "$STACK/venv"; fi
"$STACK/venv/bin/pip" install -q --disable-pip-version-check --upgrade pip >/dev/null
"$STACK/venv/bin/pip" install -q --disable-pip-version-check -r "$STACK/app/muse2api/requirements.txt"

# Dedicated, non-root service account. Only this account owns the stack state.
if ! id -u "$SVC_USER" >/dev/null 2>&1; then
  useradd --system --user-group --home-dir "$STACK" --shell /usr/sbin/nologin "$SVC_USER"
fi
# Only mutable state (data, logs) belongs to the service account. Installed code,
# the virtualenv, helper scripts and the installer stay ROOT-owned so the service
# account can never change what a later root update/install runs.
install -d -m 750 -o "$SVC_USER" -g "$SVC_USER" "$STACK/data" "$STACK/data/home" "$STACK/logs" "$STACK/data/muse2api" "$STACK/data/muse2api/data"
chown -R root:root "$STACK/app" "$STACK/venv" "$STACK/bin" "$STACK/secrets" "$STACK/backups" "$STACK/install-muse-host.sh" 2>/dev/null || true
chmod -R a+rX,go-w "$STACK/app" "$STACK/venv"
chmod 755 "$STACK" "$STACK/bin"
# One-time carry-over for deployments made by the first installer (data used to live under app/).
if [ -f "$STACK/app/muse2api/data/accounts.json" ] && [ ! -f "$STACK/data/muse2api/data/accounts.json" ]; then
  cp -a "$STACK/app/muse2api/data/." "$STACK/data/muse2api/data/" || true
fi
chown -R "$SVC_USER:$SVC_USER" "$STACK/data" "$STACK/logs"

say "8/9 Writing systemd services and control CLI"
cat > /etc/systemd/system/muse-browser.service <<EOF
[Unit]
Description=Muse Stack Chromium (CDP $CDP_PORT)
After=network-online.target
Wants=network-online.target
Before=muse2api.service

[Service]
Type=simple
User=$SVC_USER
Group=$SVC_USER
EnvironmentFile=$STACK/secrets/env
ExecStart=$STACK/bin/browser-start.sh
Restart=always
RestartSec=3
LimitNOFILE=65536

[Install]
WantedBy=multi-user.target
EOF

cat > /etc/systemd/system/muse2api.service <<EOF
[Unit]
Description=Muse 2API (OpenAI-compatible gateway)
After=network-online.target muse-browser.service
Wants=network-online.target

[Service]
Type=simple
User=$SVC_USER
Group=$SVC_USER
WorkingDirectory=$STACK/app/muse2api
EnvironmentFile=$STACK/secrets/env
ExecStart=$STACK/venv/bin/uvicorn app:app --host 127.0.0.1 --port $API_PORT --proxy-headers
Restart=always
RestartSec=4
TimeoutStopSec=30
LimitNOFILE=65536

[Install]
WantedBy=multi-user.target
EOF

cat > /etc/systemd/system/muse-hub.service <<EOF
[Unit]
Description=Muse Stack hub (access vault, console, /muse proxy)
After=network-online.target muse2api.service
Wants=network-online.target

[Service]
Type=simple
User=$SVC_USER
Group=$SVC_USER
WorkingDirectory=$STACK/app
EnvironmentFile=$STACK/secrets/env
ExecStart=$STACK/venv/bin/uvicorn hub:app --host $HUB_BIND --port $HUB_PORT --proxy-headers --forwarded-allow-ips=127.0.0.1,$HUB_BIND
Restart=always
RestartSec=4
LimitNOFILE=65536

[Install]
WantedBy=multi-user.target
EOF

cat > "$STACK/bin/muse-host-ctl" <<'CTL_EOF'
#!/usr/bin/env bash
set -euo pipefail
STACK=/opt/muse-stack
unit_for(){
  case "${1:-}" in
    hub|console) echo muse-hub;;
    api|muse2api) echo muse2api;;
    browser|chromium) echo muse-browser;;
    *) echo "muse-host-ctl: unknown service '${1:-}' (allowed: hub, api, browser)" >&2; return 2;;
  esac
}
usage(){ echo "usage: muse-host-ctl {status|start|stop|restart [hub|api|browser]|logs [hub|api|browser] [lines]|urls|code|update}" >&2; }
cmd="${1:-status}"; shift || true
case "$cmd" in
  status)
    systemctl --no-pager --full status muse-browser muse2api muse-hub || true ;;
  start|stop|restart)
    if [ "$#" -ge 1 ] && [ -n "$1" ]; then
      u="$(unit_for "$1")" || exit 2
      systemctl "$cmd" "$u"
    else
      case "$cmd" in
        start) systemctl start muse-browser muse2api muse-hub ;;
        stop) systemctl stop muse-hub muse2api muse-browser ;;
        restart) systemctl restart muse-browser muse2api muse-hub ;;
      esac
    fi ;;
  logs)
    u="$(unit_for "${1:-hub}")" || exit 2
    n="${2:-120}"
    case "$n" in ''|*[!0-9]*) echo "muse-host-ctl: line count must be a number" >&2; exit 2;; esac
    journalctl -u "$u" -n "$n" --no-pager ;;
  urls) cat "$STACK/URLS.txt" ;;
  code) cat "$STACK/secrets/access.code"; echo ;;
  update)
    # Installer/update is root-only and NOT available through the service account's sudo.
    if [ "$(id -u)" -ne 0 ]; then echo "muse-host-ctl: update needs root: sudo bash $STACK/install-muse-host.sh" >&2; exit 1; fi
    if [ -n "${SUDO_UID:-}" ] && [ "${SUDO_UID}" != "0" ]; then echo "muse-host-ctl: update is not allowed through sudo; run it from a root shell: muse-host-ctl update" >&2; exit 1; fi
    bash "$STACK/install-muse-host.sh" ;;
  -h|--help|help) usage ;;
  *) usage; exit 2 ;;
esac
CTL_EOF
chmod +x "$STACK/bin/muse-host-ctl"
# Bind the control CLI to the chosen stack directory (default /opt/muse-stack).
sed -i "s|^STACK=.*|STACK=\"$STACK\"|" "$STACK/bin/muse-host-ctl"
ln -sf "$STACK/bin/muse-host-ctl" /usr/local/bin/muse-host-ctl
# Exactly ONE dedicated account may run the fixed helper as root (no general sudo).
# Default account is the service account "muse"; choose another existing account with MUSE_CTL_USER.
rm -f /etc/sudoers.d/muse-host
if id -u "$CTL_USER" >/dev/null 2>&1; then
  printf '# muse-stack: only %s may run the fixed control helper\n%s ALL=(root) NOPASSWD: /usr/local/bin/muse-host-ctl\n' "$CTL_USER" "$CTL_USER" > /etc/sudoers.d/muse-host
  chmod 440 /etc/sudoers.d/muse-host
  if command -v visudo >/dev/null 2>&1; then visudo -cf /etc/sudoers.d/muse-host >/dev/null || { echo "WARN: sudoers check failed; removing drop-in"; rm -f /etc/sudoers.d/muse-host; }; fi
else
  warn "Control account $CTL_USER does not exist; no passwordless helper grant was written."
fi
cp -f "$0" "$STACK/install-muse-host.sh" 2>/dev/null || true
chown root:root "$STACK/install-muse-host.sh" 2>/dev/null || true
chmod 755 "$STACK/install-muse-host.sh" 2>/dev/null || true

cat > "$STACK/bin/patch-caddy.py" <<'PYCADDY'
#!/usr/bin/env python3
"""Add /muse/* reverse proxy and /muse redirect to the existing host Caddy site."""
import os, re, sys, shutil, subprocess, time

DOMAIN = os.environ.get("MUSE_DOMAIN", "")
PREFIX = os.environ.get("MUSE_PREFIX", "/muse")
PORT = os.environ.get("MUSE_HUB_PORT", "18890")
HOST = os.environ.get("MUSE_HUB_BIND", "127.0.0.1")
TARGET = HOST + ":" + PORT
STACK = os.environ.get("MUSE_STACK_DIR", "/opt/muse-stack")
BEGIN = "# muse-stack begin"
END = "# muse-stack end"

def run(cmd, **kw):
    try:
        return subprocess.run(cmd, text=True, capture_output=True, timeout=kw.pop("timeout", 40), **kw)
    except Exception as e:
        class R: returncode=1; stdout=""; stderr=str(e)
        return R()

def from_systemctl():
    out = []
    r = run(["systemctl", "cat", "caddy"])
    if r.returncode == 0:
        for m in re.finditer(r'--config(?:=|\s+)["\']?([^\s"\']+)', r.stdout):
            out.append(m.group(1))
        for m in re.finditer(r'EnvironmentFile=["\']?([^\s"\']+)', r.stdout):
            try:
                for line in open(m.group(1), encoding="utf-8", errors="replace"):
                    if line.strip().startswith("CADDY_CONFIG=") or line.strip().startswith("CONFIGFILE="):
                        out.append(line.split("=", 1)[1].strip())
            except Exception:
                pass
    return out

def from_proc():
    out = []
    for p in os.listdir("/proc"):
        if not p.isdigit():
            continue
        try:
            raw = open(f"/proc/{p}/cmdline", "rb").read()
        except Exception:
            continue
        if b"caddy" not in raw:
            continue
        args = [a.decode("utf-8", "replace") for a in raw.split(b"\0") if a]
        if not args or "caddy" not in os.path.basename(args[0]):
            continue
        for i, a in enumerate(args):
            if a == "--config" and i + 1 < len(args):
                out.append(args[i + 1])
            elif a.startswith("--config="):
                out.append(a.split("=", 1)[1])
    return out

def find_config():
    cands = []
    if os.environ.get("MUSE_CADDYFILE"):
        cands.append(os.environ["MUSE_CADDYFILE"])
    cands += from_systemctl() + from_proc()
    cands += ["/etc/caddy/Caddyfile", "/etc/caddy/caddyfile", "/etc/Caddyfile",
              "/usr/local/etc/caddy/Caddyfile", "/opt/caddy/Caddyfile", "/srv/caddy/Caddyfile"]
    seen = set()
    for c in cands:
        c = os.path.expanduser(c.strip())
        if c in seen: continue
        seen.add(c)
        if os.path.isfile(c):
            try:
                t = open(c, encoding="utf-8", errors="replace").read()
            except Exception:
                continue
            if DOMAIN in t:
                return c
    # Search nearby config directories for an imported fragment that holds the site.
    roots = [os.path.dirname(c) for c in seen if c.startswith("/etc") or c.startswith("/opt") or c.startswith("/usr/local/etc") or c.startswith("/srv")]
    roots += ["/etc/caddy", "/etc/caddy.d", "/opt/caddy", "/usr/local/etc/caddy"]
    for root in dict.fromkeys(roots):
        if not os.path.isdir(root): continue
        for dirpath, dirnames, files in os.walk(root):
            dirnames[:] = [d for d in dirnames if d not in ("data", "logs", "locks", "backups")]
            if dirpath.count(os.sep) - root.count(os.sep) > 3: continue
            for fn in files:
                if "bak" in fn or fn.endswith((".log", ".txt")):
                    continue
                p = os.path.join(dirpath, fn)
                try:
                    if os.path.getsize(p) > 2_000_000: continue
                    t = open(p, encoding="utf-8", errors="replace").read()
                except Exception:
                    continue
                if DOMAIN in t and "{" in t:
                    return p
    return None

def site_brace(text):
    for m in re.finditer(r'(?m)^[ \t]*[^\n#]*\b' + re.escape(DOMAIN) + r'\b[^\n{]*\{', text):
        # The line must look like a site label (not e.g. a log line): no directive keyword before the host.
        line = m.group(0)
        if any(line.lstrip().startswith(k) for k in ("#", "header", "log", "rewrite", "redir", "reverse_proxy", "import", "bind", "root", "respond", "handle")):
            continue
        return m.end() - 1
    return -1

def matching_brace(text, open_idx):
    depth = 0; i = open_idx; state = "code"
    while i < len(text):
        ch = text[i]; nxt = text[i+1] if i+1 < len(text) else ""
        if state == "code":
            if ch == "#": state = "comment"
            elif ch == '"': state = "dq"
            elif ch == "'": state = "sq"
            elif ch == "`": state = "bq"
            elif ch == "{": depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0: return i
        elif state == "comment":
            if ch == "\n": state = "code"
        elif state == "dq":
            if ch == "\\": i += 1
            elif ch == '"': state = "code"
        elif state == "sq":
            if ch == "\\": i += 1
            elif ch == "'": state = "code"
        elif state == "bq":
            if ch == "`": state = "code"
        i += 1
    return -1

def reload_caddy(cfg):
    if run(["systemctl", "is-active", "--quiet", "caddy"]).returncode == 0:
        r = run(["systemctl", "reload", "caddy"])
        if r.returncode == 0:
            return True, "systemctl reload caddy"
        err = (r.stderr or r.stdout).strip()
    else:
        err = "caddy.service not active"
    caddy = shutil.which("caddy") or next((p for p in ("/usr/bin/caddy", "/usr/local/bin/caddy") if os.path.isfile(p)), None)
    if caddy:
        for extra in ([], ["--force"]):
            r = run([caddy, "reload", "--config", cfg, "--adapter", "caddyfile"] + extra)
            if r.returncode == 0:
                return True, "caddy reload"
            err = (r.stderr or r.stdout).strip()
    docker = shutil.which("docker")
    if docker:
        r = run([docker, "ps", "--format", "{{.Names}} {{.Image}}"])
        for line in (r.stdout or "").splitlines():
            name = line.split()[0]
            if "caddy" in line.lower():
                rr = run([docker, "exec", name, "caddy", "reload", "--config", "/etc/caddy/Caddyfile", "--adapter", "caddyfile"])
                if rr.returncode == 0:
                    return True, f"docker exec {name} caddy reload"
                err = (rr.stderr or rr.stdout).strip()
    return False, err

def write_and_reload(cfg, text, new):
    ts = time.strftime("%Y%m%d-%H%M%S")
    os.makedirs(os.path.join(STACK, "backups"), exist_ok=True)
    bkp = os.path.join(STACK, "backups", "Caddyfile.muse-" + ts)
    shutil.copy2(cfg, bkp)
    with open(cfg, "w", encoding="utf-8") as f:
        f.write(new)
    ok, how = reload_caddy(cfg)
    if not ok:
        shutil.copy2(bkp, cfg)
        reload_caddy(cfg)
        print("CADDY_ERROR: reload failed, original restored. " + str(how)); print("  backup:", bkp); return 1
    print("CADDY_OK: patched %s and reloaded via %s (backup %s)" % (cfg, how, bkp))
    return 0

def main():
    cfg = find_config()
    if not cfg:
        print("CADDY_MANUAL: Caddyfile not found. Add inside the %s site block:" % DOMAIN)
        print("    redir %s %s/ 308" % (PREFIX, PREFIX))
        print("    handle %s/* {" % PREFIX)
        print("        reverse_proxy %s" % TARGET)
        print("    }")
        return 2
    text = open(cfg, encoding="utf-8").read()
    if BEGIN in text and END in text:
        bi = text.index(BEGIN); ei = text.index(END, bi)
        block = text[bi:ei]
        newblock = re.sub(r"reverse_proxy\s+\S+", "reverse_proxy " + TARGET, block)
        if newblock == block:
            print("CADDY_OK: already routed to %s in %s" % (TARGET, cfg))
            return 0
        return write_and_reload(cfg, text, text[:bi] + newblock + text[ei:])
    oi = site_brace(text)
    if oi < 0:
        print("CADDY_MANUAL: found file %s but no site block for %s." % (cfg, DOMAIN))
        print("    redir %s %s/ 308" % (PREFIX, PREFIX))
        print("    handle %s/* {" % PREFIX)
        print("        reverse_proxy %s" % TARGET)
        print("    }")
        return 2
    ci = matching_brace(text, oi)
    if ci < 0:
        print("CADDY_MANUAL: could not parse the %s site block in %s." % (DOMAIN, cfg)); return 2
    indent = "\t"
    snippet = ("\n" + indent + "# muse-stack begin\n"
               + indent + "redir %s %s/ 308\n" % (PREFIX, PREFIX)
               + indent + "handle %s/* {\n" % PREFIX
               + indent + indent + "reverse_proxy " + TARGET + "\n"
               + indent + "}\n" + indent + "# muse-stack end\n")
    new = text[:oi+1] + snippet + text[oi+1:]
    return write_and_reload(cfg, text, new)

if __name__ == "__main__":
    sys.exit(main())
PYCADDY
chmod +x "$STACK/bin/patch-caddy.py"

say "9/9 Enabling services, routing /muse and verifying"
systemctl daemon-reload
systemctl enable muse-browser muse2api muse-hub >/dev/null 2>&1 || true
systemctl restart muse-browser muse2api muse-hub

export MUSE_DOMAIN="$DOMAIN" MUSE_PREFIX="$PREFIX" MUSE_HUB_PORT="$HUB_PORT" MUSE_HUB_BIND="$HUB_BIND" MUSE_STACK_DIR="$STACK"
CADDY_RESULT="skipped"
if [ "${MUSE_SKIP_CADDY:-0}" != "1" ]; then
  set +e
  python3 "$STACK/bin/patch-caddy.py" > "$STACK/logs/caddy-install.log" 2>&1
  CADDY_RC=$?
  set -e
  cat "$STACK/logs/caddy-install.log"
  if [ "$CADDY_RC" -eq 0 ]; then CADDY_RESULT="done"; elif [ "$CADDY_RC" -eq 2 ]; then CADDY_RESULT="manual-needed"; else CADDY_RESULT="failed"; fi
else
  echo "Caddy step skipped (MUSE_SKIP_CADDY=1)."
fi

echo "Waiting for services ..."
OK=0
for i in $(seq 1 45); do
  if curl -sf -m 2 "http://${HUB_BIND}:${HUB_PORT}${PREFIX}/_hub/health" >/dev/null 2>&1; then OK=1; break; fi
  sleep 2
done
VERIFY="hub@${HUB_BIND}:$( [ "$OK" = 1 ] && echo ok || echo FAIL )"
if curl -sf -m 5 "http://127.0.0.1:${API_PORT}/healthz" >/dev/null 2>&1; then VERIFY="$VERIFY api:ok"; else VERIFY="$VERIFY api:waiting"; fi
if curl -sf -m 8 "http://127.0.0.1:${API_PORT}/v1/models" -H "Authorization: Bearer ${API_KEY}" >/dev/null 2>&1; then VERIFY="$VERIFY api-models:ok"; else VERIFY="$VERIFY api-models:check"; fi
if curl -sf -m 8 "http://${HUB_BIND}:${HUB_PORT}${PREFIX}/v1/models" -H "Authorization: Bearer ${API_KEY}" >/dev/null 2>&1; then VERIFY="$VERIFY hub-v1:ok"; else VERIFY="$VERIFY hub-v1:check"; fi
if [ "$CADDY_RESULT" = "done" ] && [ -n "$DOMAIN" ]; then
  if curl -fsS -m 20 -o /dev/null "https://${DOMAIN}${PREFIX}/access" 2>/dev/null; then VERIFY="$VERIFY public:ok"; else VERIFY="$VERIFY public:unverified"; fi
fi
echo "VERIFY: $VERIFY"

{
  echo "Muse Stack on ${DOMAIN:-${HUB_BIND}:${HUB_PORT}}"
  echo "Public vault : ${PUBLIC_BASE}/access"
  echo "Live console : ${PUBLIC_BASE}/console"
  echo "Admin        : ${PUBLIC_BASE}/admin/"
  echo "API base     : ${PUBLIC_BASE}/v1   (Authorization: Bearer <API key from the vault>)"
  echo "Access code  : file ${STACK}/secrets/access.code (root only)"
  echo "API key      : file ${STACK}/secrets/api.key (also shown in the vault after login)"
  echo
  echo "Hub listens ONLY on ${HUB_BIND}:${HUB_PORT} (not 0.0.0.0)."
  echo "Internal URLs for Muse bot / other containers on this server:"
  echo "  vault: http://${HUB_BIND}:${HUB_PORT}${PREFIX}/access"
  echo "  API  : http://${HUB_BIND}:${HUB_PORT}${PREFIX}/v1"
  if [ "$HUB_BIND" = "127.0.0.1" ]; then echo "  NOTE: loopback only; rerun with MUSE_HUB_BIND=<host-private-ip> to reach it from other containers."; fi
  echo
  echo "Services run as dedicated user ${SVC_USER} (not root)."
  echo "Control: sudo -u ${SVC_USER} sudo muse-host-ctl status | restart [hub|api|browser] | logs [hub|api|browser] | urls | code"
  echo "Passwordless sudo is granted ONLY to account ${CTL_USER} for /usr/local/bin/muse-host-ctl."
} > "$STACK/URLS.txt"
chmod 644 "$STACK/URLS.txt"

printf '\n\033[1;32m================ MUSE STACK INSTALLED ================\033[0m\n'
echo "Vault (first page) : ${PUBLIC_BASE}/access"
echo "Access code        : ${ACCESS_CODE}"
echo "Internal API       : http://${HUB_BIND}:${HUB_PORT}${PREFIX}/v1"
echo "Services run as    : ${SVC_USER} (control account: ${CTL_USER})"
echo "Files              : ${STACK}/URLS.txt  and  ${STACK}/secrets/"
echo "Caddy routing      : ${CADDY_RESULT}"
echo "Verification       : ${VERIFY}"
if [ "$CADDY_RESULT" != "done" ]; then
  echo
  echo "Caddy needs a manual step: add these lines inside the ${DOMAIN:-<your-domain>} site block, then run 'systemctl reload caddy':"
  echo "    redir ${PREFIX} ${PREFIX}/ 308"
  echo "    handle ${PREFIX}/* {"
  echo "        reverse_proxy ${HUB_BIND}:${HUB_PORT}"
  echo "    }"
fi
echo "Done. Run 'muse-host-ctl status' or open the vault."
