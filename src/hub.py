"""Muse Stack hub: access gate, token vault, live console, and /muse/* proxy."""
from __future__ import annotations

import base64
import hashlib
import hmac
import html
import json
import os
import posixpath
import re
import threading
import time
from typing import Optional
from urllib.parse import unquote

import requests
import websocket
from fastapi import FastAPI, Request, Response
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, StreamingResponse
from pydantic import BaseModel

HUB_VERSION = "2.0.0"
PREFIX = "/" + os.environ.get("MUSE_PREFIX", "/muse").strip("/")
if PREFIX == "/":
    PREFIX = ""
API_KEY = os.environ.get("MUSE2API_KEY", "").strip()
ACCESS_CODE = os.environ.get("MUSE_ACCESS_CODE", "").strip()
SESSION_SECRET = os.environ.get("MUSE_SESSION_SECRET", "").strip()
UPSTREAM = os.environ.get("MUSE_UPSTREAM_URL", "http://127.0.0.1:18610").rstrip("/")
CDP_URL = os.environ.get("MUSE_CDP_URL", "http://127.0.0.1:19210").rstrip("/")
PUBLIC_BASE = os.environ.get("MUSE_PUBLIC_BASE", "").rstrip("/")
COOKIE = "muse_session"
COOKIE_PATH = (PREFIX + "/") if PREFIX else "/"
COOKIE_MAX_AGE = 30 * 24 * 3600
SESSION_VALUE = hmac.new(SESSION_SECRET.encode(), b"muse-access-ok-v1", hashlib.sha256).hexdigest()
HOP = {
    "connection", "keep-alive", "proxy-authenticate", "proxy-authorization",
    "te", "trailers", "transfer-encoding", "upgrade", "host", "content-length",
}

app = FastAPI(title="Muse Stack Hub", docs_url=None, redoc_url=None, openapi_url=None)


def is_authed(request: Request) -> bool:
    return hmac.compare_digest(request.cookies.get(COOKIE, ""), SESSION_VALUE)


def is_https(request: Request) -> bool:
    proto = request.headers.get("x-forwarded-proto", "").split(",")[0].strip().lower()
    return proto == "https" or request.url.scheme == "https"


def set_session(response: Response, request: Request) -> None:
    response.set_cookie(COOKIE, SESSION_VALUE, max_age=COOKIE_MAX_AGE, path=COOKIE_PATH,
                        httponly=True, samesite="lax", secure=is_https(request))


def clear_session(response: Response) -> None:
    response.delete_cookie(COOKIE, path=COOKIE_PATH)


def current_api_base(request: Request) -> str:
    scheme = request.headers.get("x-forwarded-proto", "").split(",")[0].strip() or request.url.scheme
    host = request.headers.get("x-forwarded-host") or request.headers.get("host") or request.url.netloc
    return f"{scheme}://{host}{PREFIX}/v1"


BASE_CSS = r"""
:root{--bg:#0b1020;--bg2:#111936;--card:#151d3d;--line:#2b3663;--txt:#eef2ff;--mut:#a8b3d6;--acc:#7c9cff;--acc2:#39d3a7;--bad:#ff6b7a;--warn:#ffbf5a}
*{box-sizing:border-box}html,body{margin:0;padding:0}
body{min-height:100vh;background:radial-gradient(1200px 600px at 15% -10%,#1c2a66 0%,transparent 60%),radial-gradient(900px 500px at 110% 10%,#143d47 0%,transparent 55%),var(--bg);color:var(--txt);font-family:Inter,"Segoe UI",Tahoma,"Vazirmatn",sans-serif;line-height:1.55}
a{color:var(--acc);text-decoration:none}a:hover{text-decoration:underline}
.wrap{max-width:1080px;margin:0 auto;padding:22px 18px 56px}
.top{display:flex;align-items:center;gap:12px;flex-wrap:wrap;margin-bottom:22px}
.brand{font-weight:800;font-size:20px;letter-spacing:.2px;display:flex;align-items:center;gap:9px}
.dot{width:10px;height:10px;border-radius:50%;background:var(--acc2);display:inline-block;box-shadow:0 0 12px var(--acc2)}
.nav{display:flex;gap:8px;flex-wrap:wrap;margin-inline-start:8px}
.nav a,.nav button{border:1px solid var(--line);background:transparent;color:var(--txt);padding:6px 12px;border-radius:10px;font-size:14px;cursor:pointer}
.nav a:hover,.nav button:hover{border-color:var(--acc);text-decoration:none;background:#ffffff10}
.spacer{flex:1}
.lang{display:flex;border:1px solid var(--line);border-radius:10px;overflow:hidden}
.lang button{border:0;background:transparent;color:var(--mut);padding:6px 11px;cursor:pointer;font-size:13px}
.lang button.on{background:var(--acc);color:#08102a;font-weight:700}
.card{background:linear-gradient(180deg,#182248dd,#121a37ee);border:1px solid var(--line);border-radius:18px;padding:24px;box-shadow:0 18px 50px #00000033}
h1{font-size:26px;margin:0 0 8px}h2{font-size:18px;margin:0 0 10px}
.sub{color:var(--mut);margin:0 0 18px;font-size:14.5px}
label{display:block;color:var(--mut);font-size:13px;margin:0 0 6px}
input[type=text],input[type=password],input[type=url]{width:100%;background:#0b1230;border:1px solid var(--line);border-radius:10px;color:var(--txt);padding:11px 13px;font-size:15px;outline:none}
input:focus{border-color:var(--acc);box-shadow:0 0 0 3px #7c9cff22}
.btn{display:inline-flex;align-items:center;justify-content:center;gap:6px;border:1px solid var(--line);background:#1b2650;color:var(--txt);padding:9px 15px;border-radius:10px;font-size:14.5px;cursor:pointer}
.btn:hover{border-color:var(--acc);background:#24346b}
.btn.primary{background:linear-gradient(135deg,#6f8fff,#4f6eea);border-color:#7c9cff;color:#06102b;font-weight:700}
.btn.ghost{background:transparent}
.btn.small{padding:6px 10px;font-size:13px;border-radius:8px}
.btn.danger{background:#3a1a26;border-color:#6d3040;color:#ffd9df}
.row{display:flex;gap:10px;align-items:center;flex-wrap:wrap}
.mt{margin-top:14px}.mb{margin-bottom:12px}
.codebox{display:flex;gap:8px;align-items:center;background:#0b1230;border:1px solid var(--line);border-radius:10px;padding:8px 10px;flex-wrap:wrap}
.codebox code{font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;font-size:13.5px;color:#cfe0ff;word-break:break-all;flex:1;min-width:180px;direction:ltr;text-align:left}
.kv{display:grid;gap:14px}
.k{font-size:13px;color:var(--mut);margin-bottom:5px}
.badge{display:inline-block;padding:2px 9px;border-radius:999px;font-size:12px;border:1px solid var(--line);color:var(--mut)}
.badge.ok{color:#8cf0cf;border-color:#1d6e59;background:#0e3a3110}.badge.bad{color:#ffb3bd;border-color:#6d3040;background:#3a1a2610}
.ok{color:var(--acc2)}.bad{color:var(--bad)}.mut{color:var(--mut)}
.small{font-size:13px}.err{background:#3a1a26;border:1px solid #6d3040;color:#ffd9df;padding:9px 12px;border-radius:10px;margin-bottom:12px}
.foot{margin-top:22px;color:#7f8ab0;font-size:12.5px;text-align:center}
.note{background:#0b1230;border:1px dashed var(--line);border-radius:12px;padding:12px 14px;color:var(--mut);font-size:13px}
[dir=rtl] .codebox code{direction:ltr;text-align:left}
[dir=rtl] body{font-family:"Vazirmatn",Tahoma,"Segoe UI",sans-serif}
@media(max-width:720px){.wrap{padding:14px 12px 40px}.card{padding:18px}}
"""

I18N_SCRIPT = r"""
const MUSE_LANG_KEY='muse_stack_lang';
let MUSE_LANG='en';
try{MUSE_LANG=localStorage.getItem(MUSE_LANG_KEY)||'en';}catch(e){}
const MUSE_I18N={
en:{
 brand:'Muse Stack', vault:'Token vault', console:'Live console', admin:'Admin', logout:'Sign out', back:'Back',
 access_title:'Access vault', access_sub:'Enter the access code to unlock the API token and the other pages.',
 access_label:'Access code', access_btn:'Unlock', access_err:'Wrong access code. Try again.',
 vault_title:'Access & API token', vault_sub:'You are signed in. Keep these values private.',
 api_key:'API key (Bearer token)', api_base_public:'Public API base URL', api_base_here:'API base URL on this address',
 open_console:'Open live console', open_admin:'Open admin', copy:'Copy', copied:'Copied', models:'Models: muse-spark (chat), muse-image, muse-video',
 vault_note:'The access code is only requested once per browser. You can also reach this server on its internal IP as printed by the installer.',
 console_title:'Live browser', console_sub:'View and control the server-side Chromium. Sign in to muse.ai here; then save the session as an account.',
 go:'Go', reload:'Reload', type_ph:'Type text into the focused field…', send:'Send text', enter:'Enter', tab:'Tab', backspace:'Backspace', scroll_up:'Page up', scroll_down:'Page down',
 save_label:'Account label', save_account:'Save this login as account', saving:'Saving…', saved_ok:'Account saved successfully.', save_fail:'Could not save the account:',
 status_connected:'Connected', status_waiting:'Waiting for browser…', status_url:'Current page', session_ready:'Browser is ready.',
 footer:'Muse Stack · self-hosted'
},
fa:{
 brand:'موس استک', vault:'گاوصندوق توکن', console:'کنسول زنده', admin:'مدیریت', logout:'خروج', back:'بازگشت',
 access_title:'ورود به گاوصندوق', access_sub:'کد دسترسی را وارد کنید تا توکن API و بقیهٔ صفحه‌ها باز شوند.',
 access_label:'کد دسترسی', access_btn:'باز کن', access_err:'کد دسترسی اشتباه است؛ دوباره امتحان کنید.',
 vault_title:'دسترسی و توکن API', vault_sub:'وارد شده‌اید. این مقدارها را محرمانه نگه دارید.',
 api_key:'کلید API (توکن Bearer)', api_base_public:'آدرس پایهٔ عمومی API', api_base_here:'آدرس پایهٔ API روی همین نشانی',
 open_console:'باز کردن کنسول زنده', open_admin:'باز کردن مدیریت', copy:'کپی', copied:'کپی شد', models:'مدل‌ها: muse-spark (گفتگو)، muse-image، muse-video',
 vault_note:'کد دسترسی در هر مرورگر فقط یک بار پرسیده می‌شود. همین سرور از طریق IP داخلی هم که نصب‌کننده چاپ می‌کند در دسترس است.',
 console_title:'مرورگر زنده', console_sub:'کرومیومِ سرور را ببینید و کنترل کنید. ورود muse.ai را همین‌جا انجام دهید، سپس نشست را به‌عنوان حساب ذخیره کنید.',
 go:'برو', reload:'بارگذاری', type_ph:'متن را در کادر انتخاب‌شده بنویسید…', send:'ارسال متن', enter:'Enter', tab:'Tab', backspace:'Backspace', scroll_up:'صفحه بالا', scroll_down:'صفحه پایین',
 save_label:'نام حساب', save_account:'ذخیرهٔ این ورود به‌عنوان حساب', saving:'در حال ذخیره…', saved_ok:'حساب با موفقیت ذخیره شد.', save_fail:'ذخیرهٔ حساب نشد:',
 status_connected:'متصل', status_waiting:'در انتظار مرورگر…', status_url:'صفحهٔ کنونی', session_ready:'مرورگر آماده است.',
 footer:'موس استک · خودمیزبان'
}};
function t(k){return (MUSE_I18N[MUSE_LANG]&&MUSE_I18N[MUSE_LANG][k])||k;}
function applyLang(){
  document.documentElement.lang=MUSE_LANG==='fa'?'fa':'en';
  document.documentElement.dir=MUSE_LANG==='fa'?'rtl':'ltr';
  document.querySelectorAll('[data-i18n]').forEach(el=>{const k=el.getAttribute('data-i18n');const v=t(k); if(v) el.textContent=v;});
  document.querySelectorAll('[data-i18n-ph]').forEach(el=>{const v=t(el.getAttribute('data-i18n-ph')); if(v) el.setAttribute('placeholder',v);});
  document.querySelectorAll('[data-lang]').forEach(b=>b.classList.toggle('on',b.getAttribute('data-lang')===MUSE_LANG));
}
function setLang(l){MUSE_LANG=l;try{localStorage.setItem(MUSE_LANG_KEY,l);}catch(e){};applyLang();}
document.addEventListener('DOMContentLoaded',applyLang);
"""


def page(title: str, body: str, script: str = "", extra_css: str = "", nav: Optional[str] = None) -> HTMLResponse:
    top = ""
    if nav is not None:
        top = f"""<div class="top">
<div class="brand"><span class="dot"></span><span data-i18n="brand">Muse Stack</span></div>
{nav}
<div class="spacer"></div>
<div class="lang"><button type="button" data-lang="en" onclick="setLang('en')">EN</button><button type="button" data-lang="fa" onclick="setLang('fa')">فارسی</button></div>
</div>"""
    doc = f"""<!doctype html><html lang="en" dir="ltr"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="robots" content="noindex,nofollow">
<title>{html.escape(title)}</title>
<style>{BASE_CSS}{extra_css}</style></head><body><div class="wrap">{top}{body}
<div class="foot" data-i18n="footer">Muse Stack · self-hosted</div></div>
<script>{I18N_SCRIPT}{script}</script></body></html>"""
    return HTMLResponse(doc, headers={"Cache-Control": "no-store"})


def nav_html(active: str = "") -> str:
    return f"""<nav class="nav">
<a href="{PREFIX}/access">{'● ' if active=='vault' else ''}<span data-i18n="vault">Token vault</span></a>
<a href="{PREFIX}/console">{'● ' if active=='console' else ''}<span data-i18n="console">Live console</span></a>
<a href="{PREFIX}/admin">{'● ' if active=='admin' else ''}<span data-i18n="admin">Admin</span></a>
<form method="post" action="{PREFIX}/logout" style="display:inline;margin:0"><button type="submit" data-i18n="logout">Sign out</button></form>
</nav>"""

LOGIN_CSS = r"""
.login{max-width:470px;margin:7vh auto 0}.login .card{padding:30px}
.seal{width:54px;height:54px;border-radius:16px;background:linear-gradient(135deg,#7c9cff,#39d3a7);display:flex;align-items:center;justify-content:center;font-size:26px;margin-bottom:14px}
"""


@app.get(PREFIX + "/access")
def access_get(request: Request, e: Optional[str] = None):
    if is_authed(request):
        return vault_page(request)
    body = f"""<div class="login"><div class="card">
<div class="seal" aria-hidden="true"><svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="#06102b" stroke-width="2.3" stroke-linecap="round" stroke-linejoin="round"><circle cx="7.5" cy="15.5" r="4"/><path d="M10.6 12.4 20 3"/><path d="M15 8l3 3"/></svg></div>
<h1 data-i18n="access_title">Access vault</h1>
<p class="sub" data-i18n="access_sub">Enter the access code to unlock the API token and the other pages.</p>
{('<div class="err" data-i18n="access_err">Wrong access code. Try again.</div>' if e else '')}
<form method="post" action="{PREFIX}/access">
<label for="code" data-i18n="access_label">Access code</label>
<input id="code" name="code" type="password" autocomplete="off" autofocus required>
<div class="row mt"><button class="btn primary" type="submit" style="width:100%" data-i18n="access_btn">Unlock</button></div>
</form></div></div>"""
    return page("Muse Stack · Access", body, extra_css=LOGIN_CSS)


@app.post(PREFIX + "/access")
async def access_post(request: Request):
    form = await request.form()
    code = str(form.get("code", "")).strip()
    if ACCESS_CODE and hmac.compare_digest(code, ACCESS_CODE):
        r = RedirectResponse(PREFIX + "/access", status_code=303)
        set_session(r, request)
        return r
    return RedirectResponse(PREFIX + "/access?e=1", status_code=303)


@app.post(PREFIX + "/logout")
def logout(request: Request):
    r = RedirectResponse(PREFIX + "/access", status_code=303)
    clear_session(r)
    return r


def vault_page(request: Request):
    key = html.escape(API_KEY)
    public = html.escape(PUBLIC_BASE + "/v1")
    here = html.escape(current_api_base(request))
    nav = nav_html("vault")
    body = f"""<div class="card">
<h1 data-i18n="vault_title">Access &amp; API token</h1>
<p class="sub" data-i18n="vault_sub">You are signed in. Keep these values private.</p>
<div class="kv">
 <div><div class="k" data-i18n="api_key">API key (Bearer token)</div>
  <div class="codebox"><code id="apikey">{key}</code><button class="btn small" type="button" onclick="copyEl('apikey',this)" data-i18n="copy">Copy</button></div></div>
 <div><div class="k" data-i18n="api_base_public">Public API base URL</div>
  <div class="codebox"><code id="puburl">{public}</code><button class="btn small" type="button" onclick="copyEl('puburl',this)" data-i18n="copy">Copy</button></div></div>
 <div><div class="k" data-i18n="api_base_here">API base URL on this address</div>
  <div class="codebox"><code id="hereurl">{here}</code><button class="btn small" type="button" onclick="copyEl('hereurl',this)" data-i18n="copy">Copy</button></div></div>
</div>
<div class="row mt" style="margin-top:20px">
 <a class="btn primary" href="{PREFIX}/console" data-i18n="open_console">Open live console</a>
 <a class="btn" href="{PREFIX}/admin" data-i18n="open_admin">Open admin</a>
</div>
<p class="note mt" data-i18n="models">Models: muse-spark (chat), muse-image, muse-video</p>
<p class="note mt" data-i18n="vault_note">The access code is only requested once per browser.</p>
</div>"""
    script = r"""
async function copyEl(id,btn){const el=document.getElementById(id);let ok=false;try{await navigator.clipboard.writeText(el.textContent);ok=true;}catch(e){const r=document.createRange();r.selectNodeContents(el);const s=getSelection();s.removeAllRanges();s.addRange(r);try{ok=document.execCommand('copy');}catch(_){}}
if(ok){btn.textContent=t('copied');setTimeout(()=>{btn.textContent=t('copy');},1200);}}
"""
    return page("Muse Stack · Token vault", body, script=script, nav=nav)

class CDPError(RuntimeError):
    pass


class CDPPage:
    def __init__(self):
        self.lock = threading.Lock()
        self.ws = None
        self.next_id = 0
        self.target_id = None

    def _connect(self):
        r = requests.get(CDP_URL + "/json/list", timeout=4)
        targets = [t for t in r.json() if t.get("type") == "page" and t.get("webSocketDebuggerUrl")]
        if not targets:
            try:
                r = requests.put(CDP_URL + "/json/new?about:blank", timeout=4)
                targets = [r.json()]
            except Exception as exc:
                raise CDPError(f"no page target: {exc}") from exc
        t = None
        if self.target_id:
            for cand in targets:
                if cand.get("id") == self.target_id:
                    t = cand
                    break
        if t is None:
            t = targets[0]
            for cand in targets:
                if "devtools" not in (cand.get("url") or ""):
                    t = cand
                    break
        self.target_id = t.get("id")
        self.ws = websocket.create_connection(t["webSocketDebuggerUrl"], timeout=30,
                                             suppress_origin=True, enable_multithread=True)
        self.ws.settimeout(1.0)

    def _close(self):
        try:
            if self.ws is not None:
                self.ws.close()
        except Exception:
            pass
        self.ws = None

    def call(self, method: str, params: Optional[dict] = None, timeout: float = 25):
        with self.lock:
            last = None
            for attempt in range(2):
                try:
                    if self.ws is None:
                        self._connect()
                    self.next_id += 1
                    mid = self.next_id
                    self.ws.send(json.dumps({"id": mid, "method": method, "params": params or {}}))
                    end = time.time() + timeout
                    while time.time() < end:
                        try:
                            raw = self.ws.recv()
                        except websocket.WebSocketTimeoutException:
                            continue
                        if not raw:
                            continue
                        msg = json.loads(raw)
                        if msg.get("id") == mid:
                            if "error" in msg:
                                raise CDPError(str(msg["error"]))
                            return msg.get("result", {})
                    raise CDPError(f"timeout waiting for {method}")
                except Exception as exc:
                    last = exc
                    self._close()
            raise CDPError(str(last))

    def healthy(self) -> bool:
        try:
            r = requests.get(CDP_URL + "/json/version", timeout=2)
            return r.ok and "webSocketDebuggerUrl" in r.json()
        except Exception:
            return False


cdp = CDPPage()

CONSOLE_CSS = r"""
.console-layout{display:grid;grid-template-columns:minmax(0,1fr) 280px;gap:16px;align-items:start}
@media(max-width:980px){.console-layout{grid-template-columns:1fr}}
.viewport{background:#05091a;border:1px solid var(--line);border-radius:14px;overflow:hidden;position:relative;min-height:260px;display:flex;align-items:center;justify-content:center}
.viewport img{display:block;width:100%;height:auto;cursor:crosshair;user-select:none;-webkit-user-drag:none}
.waiting{position:absolute;inset:0;display:flex;align-items:center;justify-content:center;color:var(--mut);font-size:14px;background:#05091acc;text-align:center;padding:20px}
.toolbar{display:flex;gap:8px;align-items:center;flex-wrap:wrap;margin-bottom:10px}
.bar{display:flex;gap:8px;align-items:center;flex-wrap:wrap;margin:10px 0}
.bar input[type=url]{flex:1;min-width:220px;padding:9px 12px;font-size:14px}
.side{display:flex;flex-direction:column;gap:12px}
.panel{background:linear-gradient(180deg,#182248dd,#121a37ee);border:1px solid var(--line);border-radius:14px;padding:16px}
.status{font-size:13px;color:var(--mut);word-break:break-all}
.keygrid{display:grid;grid-template-columns:1fr 1fr;gap:8px}
.msg{font-size:13px;margin-top:8px;min-height:20px}
.msg.ok{color:var(--acc2)}.msg.bad{color:var(--bad)}
.fieldrow{display:flex;gap:8px;flex-wrap:wrap}
.fieldrow input{flex:1;min-width:0}
"""

# ---- v2 console block ----
CONSOLE_CSS = r"""
.console-layout{display:grid;grid-template-columns:minmax(0,1fr) 330px;gap:16px;align-items:start}
@media(max-width:1100px){.console-layout{grid-template-columns:1fr}}
.viewport{background:#05091a;border:1px solid var(--line);border-radius:14px;overflow:hidden;position:relative;min-height:260px;display:flex;align-items:center;justify-content:center}
.viewport img{display:block;width:100%;height:auto;cursor:default;user-select:none;-webkit-user-select:none;-webkit-user-drag:none;touch-action:none}
.waiting{position:absolute;inset:0;display:flex;align-items:center;justify-content:center;color:var(--mut);font-size:14px;background:#05091acc;text-align:center;padding:20px}
.toolbar{display:flex;gap:8px;align-items:center;flex-wrap:wrap;margin-bottom:10px}
.bar{display:flex;gap:8px;align-items:center;flex-wrap:wrap;margin:10px 0}
.bar input[type=url]{flex:1;min-width:220px;padding:9px 12px;font-size:14px}
.side{display:flex;flex-direction:column;gap:12px}
.panel{background:linear-gradient(180deg,#182248dd,#121a37ee);border:1px solid var(--line);border-radius:14px;padding:16px}
.status{font-size:13px;color:var(--mut);word-break:break-all}
.keygrid{display:grid;grid-template-columns:1fr 1fr;gap:8px}
.msg{font-size:13px;margin-top:8px;min-height:18px;word-break:break-word}
.msg.ok{color:var(--acc2)}.msg.bad{color:var(--bad)}
.fieldrow{display:flex;gap:8px;flex-wrap:wrap}
.fieldrow input{flex:1;min-width:0}
.acctbar{display:flex;gap:8px;align-items:center;flex-wrap:wrap;margin:2px 0 12px}
.acctlabel{color:var(--mut);font-size:13px}
.tabs{display:flex;gap:6px;flex-wrap:wrap}
.tab{display:inline-flex;align-items:center;gap:6px;border:1px solid var(--line);background:#0e1533;color:var(--txt);padding:6px 13px;border-radius:999px;font-size:13.5px;cursor:pointer}
.tab:hover{border-color:var(--acc)}
.tab.on{background:linear-gradient(135deg,#6f8fff,#4f6eea);border-color:#7c9cff;color:#06102b;font-weight:700}
.tab.off{opacity:.55}
.tdot{width:8px;height:8px;border-radius:50%;display:inline-block;background:#8892b8}
.tdot.ok{background:var(--acc2)} .tdot.bad{background:var(--bad)} .tdot.dim{background:#5a648c}
.hint{font-size:12.5px;color:var(--mut);margin:0;line-height:1.7}
textarea.clip{width:100%;background:#0b1230;border:1px solid var(--line);border-radius:10px;color:var(--txt);padding:9px 11px;font-size:13px;line-height:1.6;font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;resize:vertical;direction:ltr;text-align:left;outline:none}
textarea.clip:focus{border-color:var(--acc)}
"""

CONSOLE_BODY = """<div class="card">
<div class="row" style="justify-content:space-between">
 <div><h1 data-i18n="console_title">Live browser</h1><p class="sub" data-i18n="console_sub">View and control the server-side Chromium.</p></div>
 <div><span id="conn" class="badge bad">●</span></div>
</div>
<div class="acctbar"><span class="acctlabel" data-i18n="accounts_label">Accounts</span><div id="tabs" class="tabs"></div><span id="acctmsg" class="msg small"></span></div>
<div class="toolbar"><button class="btn small" onclick="act('/console/back')" data-i18n="back">Back</button><button class="btn small" onclick="act('/console/reload')" data-i18n="reload">Reload</button></div>
<div class="bar"><input id="url" type="url" placeholder="https://muse.ai/" autocomplete="off" spellcheck="false"><button class="btn primary" onclick="go()" data-i18n="go">Go</button></div>
<div class="console-layout">
 <div class="viewport"><img id="screen" alt="live browser"><div id="waiting" class="waiting" data-i18n="status_waiting">Waiting for browser…</div></div>
 <div class="side">
  <div class="panel"><h2 data-i18n="console_title">Live browser</h2>
   <div class="status"><span data-i18n="status_url">Current page</span>: <span id="cururl">—</span></div>
   <div class="status"><span data-i18n="active_acc">Account in browser</span>: <span id="curacct">—</span></div>
  </div>
  <div class="panel"><h2 data-i18n="mouse_title">Mouse</h2><p class="hint" data-i18n="mouse_hint"></p></div>
  <div class="panel"><h2 data-i18n="text_title">Text &amp; clipboard</h2>
   <div class="fieldrow"><button class="btn small" type="button" onclick="copySelection()" data-i18n="copy_selection">Copy selected text</button><button class="btn small" type="button" onclick="readPageText()" data-i18n="page_text">Read page text</button></div>
   <textarea id="clipbox" class="clip mt" rows="6" spellcheck="false" data-i18n-ph="clip_ph" placeholder="Text from the page or the server clipboard appears here…"></textarea>
   <div class="fieldrow mt"><button class="btn small" type="button" onclick="clipRead()" data-i18n="clip_read">Read server clipboard</button><button class="btn small" type="button" onclick="clipWrite()" data-i18n="clip_write">Send to server clipboard</button><button class="btn small" type="button" onclick="copyLocal()" data-i18n="copy_local">Copy to my clipboard</button></div>
   <div id="clipmsg" class="msg"></div>
  </div>
  <div class="panel"><label data-i18n="save_label">Account label</label><div class="fieldrow"><input id="label" type="text" value="acc1"><button class="btn primary" type="button" onclick="saveAccount()" data-i18n="save_account">Save this login as account</button></div>
   <div class="fieldrow mt"><button class="btn small" type="button" onclick="updateAccount()" data-i18n="update_account">Update this tab’s saved cookies</button></div>
   <div id="savemsg" class="msg"></div></div>
  <div class="panel"><label data-i18n="type_ph">Type text…</label><div class="fieldrow"><input id="text" type="text" autocomplete="off" data-i18n-ph="type_ph"><button class="btn" type="button" onclick="sendText()" data-i18n="send">Send text</button></div>
   <div class="keygrid mt"><button class="btn small" type="button" onclick="key('Enter')" data-i18n="enter">Enter</button><button class="btn small" type="button" onclick="key('Tab')" data-i18n="tab">Tab</button><button class="btn small" type="button" onclick="key('Backspace')" data-i18n="backspace">Backspace</button><button class="btn small" type="button" onclick="scrollBy(-700)" data-i18n="scroll_up">Page up</button><button class="btn small" type="button" onclick="scrollBy(700)" data-i18n="scroll_down">Page down</button></div>
  </div>
 </div>
</div>
</div>"""

CONSOLE_SCRIPT = r'''Object.assign(MUSE_I18N.en,{
 accounts_label:'Accounts', no_accounts:'No saved accounts yet.', switching:'Switching account…', switched:'Now viewing:', acct_none:'not recognised', active_acc:'Account in browser', tab_current:'Current browser session', tab_disabled:'Disabled in pool',
 mouse_title:'Mouse', mouse_hint:'Left click: click. Double-click: twice. Right click: opens the context menu. Drag: hold and move to select text or drag items. Hover moves the pointer.',
 text_title:'Text & clipboard', copy_selection:'Copy selected text', page_text:'Read page text', clip_ph:'Text from the page or the server clipboard appears here…', clip_read:'Read server clipboard', clip_write:'Send to server clipboard', copy_local:'Copy to my clipboard', copied_local:'Copied to your clipboard.', copy_fallback:'Text is in the box — press Ctrl+C or the Copy button.', nothing_selected:'Nothing is selected on the page. Drag over the text first.', reading:'Reading…', clip_ok:'Copied to your clipboard.', clip_wrote:'Sent to the server clipboard.', clip_failed:'Clipboard failed:', no_text:'Nothing to copy.', update_account:'Update this tab’s saved cookies', updating:'Updating…', updated_ok:'Saved cookies updated for:', update_fail:'Could not update:', no_active:'No active account tab.', page_label:'Page text loaded.', text_len:'characters'
});
Object.assign(MUSE_I18N.fa,{
 accounts_label:'حساب‌ها', no_accounts:'هنوز حسابی ذخیره نشده.', switching:'در حال جابه‌جایی حساب…', switched:'در حال نمایش:', acct_none:'نامشخص', active_acc:'حساب فعال در مرورگر', tab_current:'نشست فعلی مرورگر', tab_disabled:'در استخر غیرفعال است',
 mouse_title:'موس', mouse_hint:'کلیک چپ: کلیک. دوکلیک: دوبار. راست‌کلیک: باز شدن منوی راست‌کلیک. درگ: نگه داشتن و کشیدن برای انتخاب متن یا جابه‌جایی. هاور: جابه‌جایی نشانگر.',
 text_title:'متن و کلیپ‌برد', copy_selection:'کپی متن انتخاب‌شده', page_text:'خواندن متن صفحه', clip_ph:'متنی که از صفحه یا کلیپ‌برد سرور می‌آید اینجا نمایش داده می‌شود…', clip_read:'آوردن از کلیپ‌برد سرور', clip_write:'فرستادن به کلیپ‌برد سرور', copy_local:'کپی در کلیپ‌برد من', copied_local:'در کلیپ‌برد شما کپی شد.', copy_fallback:'متن در کادر است — Ctrl+C یا دکمهٔ کپی را بزنید.', nothing_selected:'چیزی در صفحه انتخاب نشده. اول روی متن درگ کنید.', reading:'در حال خواندن…', clip_ok:'در کلیپ‌برد شما کپی شد.', clip_wrote:'به کلیپ‌برد سرور فرستاده شد.', clip_failed:'خطای کلیپ‌برد:', no_text:'چیزی برای کپی نیست.', update_account:'ذخیرهٔ کوکی‌های همین تب', updating:'در حال ذخیره…', updated_ok:'کوکی‌های ذخیره‌شده به‌روز شد برای:', update_fail:'به‌روزرسانی نشد:', no_active:'هیچ تب فعالی نیست.', page_label:'متن صفحه آمد.', text_len:'نویسه'
});
if(typeof applyLang==='function'){try{applyLang();}catch(e){}}
const P=__PREFIX_JS__;
const img=document.getElementById('screen'), waitEl=document.getElementById('waiting'), conn=document.getElementById('conn'), cururl=document.getElementById('cururl');
let objUrl=null, busy=false, fails=0;
function setConn(ok){conn.className='badge '+(ok?'ok':'bad');conn.textContent='● '+t(ok?'status_connected':'status_waiting');}
async function tick(){
 if(busy)return; busy=true;
 try{
  const r=await fetch(P+'/console/screen?t='+Date.now(),{cache:'no-store'});
  if(r.ok){ const b=await r.blob(); const u=URL.createObjectURL(b); const old=objUrl; img.src=u; objUrl=u; if(old)URL.revokeObjectURL(old); waitEl.style.display='none'; fails=0; setConn(true); }
  else { fails++; if(fails>=2){setConn(false);waitEl.style.display='flex';} }
 }catch(e){ fails++; if(fails>=2){setConn(false);waitEl.style.display='flex';} }
 finally{ busy=false; }
}
setInterval(tick,700); tick();
async function tickStatus(){
 try{ const r=await fetch(P+'/console/status',{cache:'no-store'}); if(!r.ok) return; const j=await r.json(); cururl.textContent=j.url?j.url:'\u2014'; }catch(e){}
}
setInterval(tickStatus,2000); tickStatus();

async function post(path,data){ try{ const r=await fetch(P+path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data||{})}); return r; }catch(e){ return null; } }
async function act(path){ const r=await post(path,{}); if(r) setTimeout(tick,400); }
function go(){ let u=document.getElementById('url').value.trim(); if(!u)return; if(!/^https?:\/\//i.test(u)) u='https://'+u; post('/console/go',{url:u}); setTimeout(tick,600); }
document.getElementById('url').addEventListener('keydown',e=>{if(e.key==='Enter'){e.preventDefault();go();}});
function sendText(){ const el=document.getElementById('text'); const v=el.value; if(!v)return; post('/console/type',{text:v}); el.value=''; setTimeout(tick,300); }
document.getElementById('text').addEventListener('keydown',e=>{if(e.key==='Enter'){e.preventDefault();sendText();}});
function key(k){ post('/console/key',{key:k}); setTimeout(tick,300); }
function scrollBy(dy){ post('/console/scroll',{dy:dy}); setTimeout(tick,300); }

/* ---------- accounts: one tab per saved account ---------- */
let ACCOUNTS=[], CUR_MATCH=null, ACTIVE=null, switching=false;
function activeId(){ return CUR_MATCH || ACTIVE || null; }
async function loadAccounts(){
 try{
  const r=await fetch(P+'/console/accounts',{cache:'no-store'}); if(!r.ok) return;
  const j=await r.json();
  ACCOUNTS=j.accounts||[]; CUR_MATCH=j.matched||null; ACTIVE=j.active||null;
  renderTabs(); renderCurrent();
 }catch(e){}
}
function renderTabs(){
 const bar=document.getElementById('tabs'); bar.innerHTML='';
 if(!ACCOUNTS.length){ const s=document.createElement('span'); s.className='mut small'; s.textContent=t('no_accounts'); bar.appendChild(s); return; }
 const act=activeId();
 for(const a of ACCOUNTS){
  const b=document.createElement('button'); b.type='button';
  b.className='tab'+(a.id===act?' on':'')+(!a.enabled?' off':'');
  const dot=document.createElement('span'); dot.className='tdot '+(a.enabled?(a.ok===false?'bad':'ok'):'dim');
  b.appendChild(dot); b.appendChild(document.createTextNode(a.label||a.id));
  let tip=(a.id===CUR_MATCH?t('tab_current')+'\n':'')+(a.note||'');
  if(!a.enabled) tip+=(tip?'\n':'')+t('tab_disabled');
  if(tip) b.title=tip;
  b.addEventListener('click',()=>switchTo(a.id));
  bar.appendChild(b);
 }
}
function renderCurrent(){ const el=document.getElementById('curacct'); const a=ACCOUNTS.find(x=>x.id===CUR_MATCH); el.textContent = a ? (a.label||a.id) : t('acct_none'); }
async function switchTo(id){
 if(switching) return;
 switching=true; const m=document.getElementById('acctmsg'); m.className='msg small'; m.textContent=t('switching');
 try{
  const r=await post('/console/switch',{id:id}); let j={}; try{ j=await r.json(); }catch(e){}
  if(r&&r.ok&&j.ok){ m.className='msg small ok'; m.textContent=t('switched')+' '+(j.label||''); setTimeout(tick,500); await loadAccounts(); setTimeout(loadAccounts,2000); setTimeout(loadAccounts,5000); }
  else { m.className='msg small bad'; m.textContent=(j.error||('HTTP '+(r?r.status:'network'))); }
 }catch(e){ m.className='msg small bad'; m.textContent='network error'; }
 switching=false;
}
setInterval(loadAccounts,6000); loadAccounts();

/* ---------- mouse: left, right, double, hover, drag ---------- */
let down=null, pendingClick=null, clickTimer=null, lastHover=0;
function pos(e){ const r=img.getBoundingClientRect(); const nw=img.naturalWidth||r.width, nh=img.naturalHeight||r.height; return {x:Math.round((e.clientX-r.left)*nw/r.width), y:Math.round((e.clientY-r.top)*nh/r.height)}; }
img.addEventListener('pointerdown', e=>{
 if(e.button!==0) return;
 e.preventDefault();
 const p=pos(e);
 down={x:p.x,y:p.y,cx:e.clientX,cy:e.clientY,dragging:false,pid:e.pointerId};
 try{ img.setPointerCapture(e.pointerId); }catch(_){}
});
img.addEventListener('pointermove', e=>{
 if(down && down.pid===e.pointerId){
  if(!down.dragging && Math.hypot(e.clientX-down.cx, e.clientY-down.cy)>4) down.dragging=true;
 } else if(!down){
  const n=Date.now(); if(n-lastHover>140){ lastHover=n; const p=pos(e); fetch(P+'/console/move',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(p)}).catch(()=>{}); }
 }
});
img.addEventListener('pointerup', e=>{
 if(!down || e.button!==0) return;
 const d=down; down=null;
 const p=pos(e);
 try{ img.releasePointerCapture(e.pointerId); }catch(_){}
 if(d.dragging){ post('/console/drag',{from_x:d.x,from_y:d.y,to_x:p.x,to_y:p.y}).then(()=>setTimeout(tick,300)); }
 else queueClick(p);
});
img.addEventListener('pointercancel', ()=>{ down=null; });
img.addEventListener('contextmenu', e=>{ e.preventDefault(); const p=pos(e); post('/console/click',{x:p.x,y:p.y,button:'right'}).then(()=>setTimeout(tick,250)); });
function queueClick(p){
 const now=Date.now();
 if(pendingClick && now-pendingClick.t<380 && Math.hypot(p.x-pendingClick.x,p.y-pendingClick.y)<14){
  clearTimeout(clickTimer); pendingClick=null;
  post('/console/click',{x:p.x,y:p.y,button:'left',count:2}).then(()=>setTimeout(tick,300));
 } else {
  if(pendingClick){ clearTimeout(clickTimer); const q=pendingClick; pendingClick=null; post('/console/click',{x:q.x,y:q.y,button:'left'}).then(()=>setTimeout(tick,250)); }
  pendingClick={x:p.x,y:p.y,t:now};
  clickTimer=setTimeout(()=>{ if(pendingClick){ const q=pendingClick; pendingClick=null; post('/console/click',{x:q.x,y:q.y,button:'left'}).then(()=>setTimeout(tick,250)); } },270);
 }
}

/* ---------- text & clipboard ---------- */
const clipBox=document.getElementById('clipbox'), clipMsg=document.getElementById('clipmsg');
function setClipMsg(s,ok){ clipMsg.className='msg '+(ok===true?'ok':ok===false?'bad':''); clipMsg.textContent=s; }
async function copyToLocal(text){
 try{ await navigator.clipboard.writeText(text); return true; }catch(e){
  try{ const t0=clipBox.value; clipBox.value=text; clipBox.focus(); clipBox.select(); const ok=document.execCommand('copy'); clipBox.value=t0; return ok; }catch(_){ return false; }
 }
}
async function copySelection(){
 setClipMsg(t('reading'),null);
 try{
  const r=await fetch(P+'/console/selection',{cache:'no-store'}); const j=await r.json();
  if(!j.ok){ setClipMsg(t('clip_failed')+' '+(j.error||''),false); return; }
  const txt=j.text||''; if(!txt){ setClipMsg(t('nothing_selected'),false); return; }
  clipBox.value=txt; const ok=await copyToLocal(txt); setClipMsg(ok?t('clip_ok'):t('copy_fallback'),ok);
 }catch(e){ setClipMsg(t('clip_failed')+' '+e,false); }
}
async function readPageText(){
 setClipMsg(t('reading'),null);
 try{
  const r=await fetch(P+'/console/text',{cache:'no-store'}); const j=await r.json();
  if(j.ok){ clipBox.value=j.text||''; setClipMsg(t('page_label')+' '+clipBox.value.length+' '+t('text_len'),null); }
  else setClipMsg(t('clip_failed')+' '+(j.error||''),false);
 }catch(e){ setClipMsg(t('clip_failed')+' '+e,false); }
}
async function clipRead(){
 setClipMsg(t('reading'),null);
 try{
  const r=await fetch(P+'/console/clipboard',{cache:'no-store'}); const j=await r.json();
  if(j.ok){ clipBox.value=j.text||''; if(j.text){ const ok=await copyToLocal(j.text); setClipMsg(ok?t('clip_ok'):t('copy_fallback'),ok); } else setClipMsg(t('no_text'),false); }
  else setClipMsg(t('clip_failed')+' '+(j.error||''),false);
 }catch(e){ setClipMsg(t('clip_failed')+' '+e,false); }
}
async function clipWrite(){
 try{
  const r=await post('/console/clipboard',{text:clipBox.value}); const j=await r.json();
  if(r&&r.ok&&j.ok) setClipMsg(t('clip_wrote'),true); else setClipMsg(t('clip_failed')+' '+(j.error||''),false);
 }catch(e){ setClipMsg(t('clip_failed')+' '+e,false); }
}
async function copyLocal(){
 const v=clipBox.value; if(!v){ setClipMsg(t('no_text'),false); return; }
 const ok=await copyToLocal(v); setClipMsg(ok?t('clip_ok'):t('copy_fallback'),ok);
}

/* ---------- account save / cookie refresh ---------- */
async function saveAccount(){ const msg=document.getElementById('savemsg'); const label=document.getElementById('label').value.trim()||'acc1'; msg.className='msg'; msg.textContent=t('saving'); const r=await post('/console/save',{label:label}); if(!r){msg.className='msg bad';msg.textContent='network error';return;} let j={}; try{j=await r.json();}catch(e){} if(r.ok&&j.ok){msg.className='msg ok';msg.textContent=t('saved_ok')+(j.count?' ('+j.count+')':''); await loadAccounts();} else {msg.className='msg bad';msg.textContent=t('save_fail')+' '+(j.error||r.status);} }
async function updateAccount(){
 const msg=document.getElementById('savemsg');
 const id=activeId(); if(!id){ msg.className='msg bad'; msg.textContent=t('no_active'); return; }
 msg.className='msg'; msg.textContent=t('updating');
 const r=await post('/console/update',{id:id}); let j={}; try{ j=await r.json(); }catch(e){}
 if(r&&r.ok&&j.ok){ msg.className='msg ok'; msg.textContent=t('updated_ok')+' '+(j.label||''); await loadAccounts(); }
 else { msg.className='msg bad'; msg.textContent=t('update_fail')+' '+((j&&j.error)||(r?r.status:'network')); }
}
'''

@app.get(PREFIX + "/console")
def console_get(request: Request):
    if not is_authed(request):
        return RedirectResponse(PREFIX + "/access", status_code=303)
    script = CONSOLE_SCRIPT.replace("__PREFIX_JS__", json.dumps(PREFIX))
    return page("Muse Stack · Live console", CONSOLE_BODY, script=script, extra_css=CONSOLE_CSS, nav=nav_html("console"))

class ClickReq(BaseModel):
    x: float
    y: float
    button: str = "left"
    count: int = 1


class TextReq(BaseModel):
    text: str


class KeyReq(BaseModel):
    key: str


class GoReq(BaseModel):
    url: str


class ScrollReq(BaseModel):
    dy: float


class SaveReq(BaseModel):
    label: str = "acc1"


class MoveReq(BaseModel):
    x: float
    y: float


class DragReq(BaseModel):
    from_x: float
    from_y: float
    to_x: float
    to_y: float
    button: str = "left"


class IdReq(BaseModel):
    id: Optional[str] = None


class ClipReq(BaseModel):
    text: str = ""


def _need_auth(request: Request):
    if not is_authed(request):
        return JSONResponse({"error": "not signed in"}, status_code=401)
    return None


_BUTTONS = {"left": ("left", 1), "right": ("right", 2), "middle": ("middle", 4)}


@app.get(PREFIX + "/console/screen")
def console_screen(request: Request):
    unauth = _need_auth(request)
    if unauth:
        return unauth
    try:
        res = cdp.call("Page.captureScreenshot", {"format": "jpeg", "quality": 72, "fromSurface": True}, timeout=12)
        raw = base64.b64decode(res.get("data", ""))
        if not raw:
            raise CDPError("empty screenshot")
        return Response(raw, media_type="image/jpeg", headers={"Cache-Control": "no-store"})
    except Exception as exc:
        return JSONResponse({"cdp": False, "error": str(exc)}, status_code=503)


@app.get(PREFIX + "/console/status")
def console_status(request: Request):
    unauth = _need_auth(request)
    if unauth:
        return unauth
    out = {"cdp": cdp.healthy(), "url": "", "title": ""}
    if out["cdp"]:
        try:
            res = cdp.call("Runtime.evaluate", {"expression": "JSON.stringify({url:location.href,title:document.title})", "returnByValue": True}, timeout=6)
            val = res.get("result", {}).get("value")
            if val:
                d = json.loads(val)
                out["url"] = d.get("url", "")
                out["title"] = d.get("title", "")
        except Exception:
            pass
    return JSONResponse(out)


@app.post(PREFIX + "/console/click")
def console_click(req: ClickReq, request: Request):
    unauth = _need_auth(request)
    if unauth:
        return unauth
    button, mask = _BUTTONS.get(req.button, _BUTTONS["left"])
    count = max(1, min(int(req.count or 1), 3))
    try:
        cdp.call("Input.dispatchMouseEvent", {"type": "mouseMoved", "x": req.x, "y": req.y})
        for i in range(1, count + 1):
            cdp.call("Input.dispatchMouseEvent", {"type": "mousePressed", "x": req.x, "y": req.y,
                                                  "button": button, "buttons": mask, "clickCount": i})
            cdp.call("Input.dispatchMouseEvent", {"type": "mouseReleased", "x": req.x, "y": req.y,
                                                  "button": button, "buttons": 0, "clickCount": i})
        return {"ok": True, "button": button, "count": count}
    except Exception as exc:
        return JSONResponse({"ok": False, "error": str(exc)}, status_code=503)


@app.post(PREFIX + "/console/move")
def console_move(req: MoveReq, request: Request):
    unauth = _need_auth(request)
    if unauth:
        return unauth
    try:
        cdp.call("Input.dispatchMouseEvent", {"type": "mouseMoved", "x": req.x, "y": req.y, "button": "none", "buttons": 0})
        return {"ok": True}
    except Exception as exc:
        return JSONResponse({"ok": False, "error": str(exc)}, status_code=503)


@app.post(PREFIX + "/console/drag")
def console_drag(req: DragReq, request: Request):
    unauth = _need_auth(request)
    if unauth:
        return unauth
    button, mask = _BUTTONS.get(req.button, _BUTTONS["left"])
    dx = req.to_x - req.from_x
    dy = req.to_y - req.from_y
    steps = max(8, min(40, int(max(abs(dx), abs(dy)) / 12) + 4))
    try:
        cdp.call("Input.dispatchMouseEvent", {"type": "mouseMoved", "x": req.from_x, "y": req.from_y})
        cdp.call("Input.dispatchMouseEvent", {"type": "mousePressed", "x": req.from_x, "y": req.from_y,
                                              "button": button, "buttons": mask, "clickCount": 1})
        time.sleep(0.06)
        for i in range(1, steps + 1):
            t_ = i / steps
            cdp.call("Input.dispatchMouseEvent", {"type": "mouseMoved", "x": round(req.from_x + dx * t_, 1),
                                                  "y": round(req.from_y + dy * t_, 1), "button": button,
                                                  "buttons": mask})
            time.sleep(0.012)
        cdp.call("Input.dispatchMouseEvent", {"type": "mouseReleased", "x": req.to_x, "y": req.to_y,
                                              "button": button, "buttons": 0, "clickCount": 1})
        return {"ok": True, "steps": steps}
    except Exception as exc:
        return JSONResponse({"ok": False, "error": str(exc)}, status_code=503)


@app.post(PREFIX + "/console/type")
def console_type(req: TextReq, request: Request):
    unauth = _need_auth(request)
    if unauth:
        return unauth
    try:
        cdp.call("Input.insertText", {"text": req.text})
        return {"ok": True}
    except Exception as exc:
        return JSONResponse({"ok": False, "error": str(exc)}, status_code=503)


KEYS = {
    "Enter": ("Enter", "Enter", 13, "\r"),
    "Tab": ("Tab", "Tab", 9, None),
    "Backspace": ("Backspace", "Backspace", 8, None),
    "Escape": ("Escape", "Escape", 27, None),
    "ArrowUp": ("ArrowUp", "ArrowUp", 38, None),
    "ArrowDown": ("ArrowDown", "ArrowDown", 40, None),
    "ArrowLeft": ("ArrowLeft", "ArrowLeft", 37, None),
    "ArrowRight": ("ArrowRight", "ArrowRight", 39, None),
}


@app.post(PREFIX + "/console/key")
def console_key(req: KeyReq, request: Request):
    unauth = _need_auth(request)
    if unauth:
        return unauth
    key, code, vk, text = KEYS.get(req.key, (req.key, req.key, 0, None))
    try:
        down = {"type": "rawKeyDown", "key": key, "code": code, "windowsVirtualKeyCode": vk, "nativeVirtualKeyCode": vk}
        if text is not None:
            down["type"] = "keyDown"; down["text"] = text; down["unmodifiedText"] = text
        cdp.call("Input.dispatchKeyEvent", down)
        cdp.call("Input.dispatchKeyEvent", {"type": "keyUp", "key": key, "code": code, "windowsVirtualKeyCode": vk, "nativeVirtualKeyCode": vk})
        return {"ok": True}
    except Exception as exc:
        return JSONResponse({"ok": False, "error": str(exc)}, status_code=503)


@app.post(PREFIX + "/console/go")
def console_go(req: GoReq, request: Request):
    unauth = _need_auth(request)
    if unauth:
        return unauth
    url = req.url.strip()
    if not re.match(r"^https?://", url, re.I):
        url = "https://" + url
    try:
        cdp.call("Page.navigate", {"url": url})
        return {"ok": True}
    except Exception as exc:
        return JSONResponse({"ok": False, "error": str(exc)}, status_code=503)


@app.post(PREFIX + "/console/back")
def console_back(request: Request):
    unauth = _need_auth(request)
    if unauth:
        return unauth
    try:
        cdp.call("Runtime.evaluate", {"expression": "history.back()"})
        return {"ok": True}
    except Exception as exc:
        return JSONResponse({"ok": False, "error": str(exc)}, status_code=503)


@app.post(PREFIX + "/console/reload")
def console_reload(request: Request):
    unauth = _need_auth(request)
    if unauth:
        return unauth
    try:
        cdp.call("Page.reload", {"ignoreCache": True})
        return {"ok": True}
    except Exception as exc:
        return JSONResponse({"ok": False, "error": str(exc)}, status_code=503)


@app.post(PREFIX + "/console/scroll")
def console_scroll(req: ScrollReq, request: Request):
    unauth = _need_auth(request)
    if unauth:
        return unauth
    try:
        cdp.call("Input.dispatchMouseEvent", {"type": "mouseWheel", "x": 500, "y": 400, "deltaX": 0, "deltaY": req.dy})
        return {"ok": True}
    except Exception as exc:
        return JSONResponse({"ok": False, "error": str(exc)}, status_code=503)


def _eval_value(expr: str, await_promise: bool = False, user_gesture: bool = False, timeout: float = 15):
    res = cdp.call("Runtime.evaluate", {"expression": expr, "returnByValue": True, "awaitPromise": await_promise,
                                        "userGesture": user_gesture}, timeout=timeout)
    if res.get("exceptionDetails"):
        d = res["exceptionDetails"]
        raise CDPError(str(d.get("text") or (d.get("exception") or {}).get("description") or "evaluate failed"))
    return (res.get("result") or {}).get("value")


def _prepare_clipboard():
    origin = "https://muse.ai"
    try:
        cur = _eval_value("location.origin")
        if isinstance(cur, str) and cur.startswith(("http://", "https://")):
            origin = cur
    except Exception:
        pass
    for method, params in (("Emulation.setFocusEmulationEnabled", {"enabled": True}),
                           ("Page.bringToFront", {}),
                           ("Browser.grantPermissions", {"origin": origin,
                                                         "permissions": ["clipboardReadWrite", "clipboardSanitizedWrite"]}),
                           ("Browser.setPermission", {"permission": {"name": "clipboard-read"}, "setting": "granted",
                                                      "origin": origin}),
                           ("Browser.setPermission", {"permission": {"name": "clipboard-write"}, "setting": "granted",
                                                      "origin": origin})):
        try:
            cdp.call(method, params, timeout=6)
        except Exception:
            pass


@app.get(PREFIX + "/console/selection")
def console_selection(request: Request):
    unauth = _need_auth(request)
    if unauth:
        return unauth
    try:
        val = _eval_value("(function(){try{return (window.getSelection&&window.getSelection().toString())||''}catch(e){return ''}})()")
        return {"ok": True, "text": val if isinstance(val, str) else ""}
    except Exception as exc:
        return JSONResponse({"ok": False, "error": str(exc)}, status_code=503)


@app.get(PREFIX + "/console/text")
def console_text(request: Request):
    unauth = _need_auth(request)
    if unauth:
        return unauth
    try:
        val = _eval_value("(function(){try{return document.body?document.body.innerText:''}catch(e){return ''}})()", timeout=20)
        text = val if isinstance(val, str) else ""
        return {"ok": True, "text": text[:400000], "truncated": len(text) > 400000}
    except Exception as exc:
        return JSONResponse({"ok": False, "error": str(exc)}, status_code=503)


_CLIP_READ_JS = ("(async()=>{try{if(!navigator.clipboard||!navigator.clipboard.readText)return JSON.stringify({ok:false,error:'clipboard API unavailable on this page'});"
                 "const t=await navigator.clipboard.readText();return JSON.stringify({ok:true,text:t});}"
                 "catch(e){return JSON.stringify({ok:false,error:String((e&&e.message)||e)});}})()")


def _clip_write_js(text: str) -> str:
    t = json.dumps(text)
    return ("(async()=>{try{await navigator.clipboard.writeText(" + t + ");return JSON.stringify({ok:true});}"
            "catch(e){try{var a=document.createElement('textarea');a.value=" + t + ";a.style.position='fixed';a.style.left='-9999px';"
            "document.body.appendChild(a);a.focus();a.select();var ok=document.execCommand('copy');a.remove();"
            "return JSON.stringify({ok:!!ok,error:ok?'':'execCommand copy failed'});}catch(e2){return JSON.stringify({ok:false,error:String((e&&e.message)||e)});}}})()")


@app.get(PREFIX + "/console/clipboard")
def console_clipboard_get(request: Request):
    unauth = _need_auth(request)
    if unauth:
        return unauth
    try:
        _prepare_clipboard()
        val = _eval_value(_CLIP_READ_JS, await_promise=True, user_gesture=True, timeout=15)
        data = json.loads(val) if isinstance(val, str) and val else {"ok": False, "error": "empty clipboard result"}
        if data.get("ok"):
            return {"ok": True, "text": data.get("text", "")}
        return JSONResponse({"ok": False, "error": data.get("error", "clipboard read failed")}, status_code=502)
    except Exception as exc:
        return JSONResponse({"ok": False, "error": str(exc)}, status_code=503)


@app.post(PREFIX + "/console/clipboard")
def console_clipboard_set(req: ClipReq, request: Request):
    unauth = _need_auth(request)
    if unauth:
        return unauth
    try:
        _prepare_clipboard()
        val = _eval_value(_clip_write_js(req.text), await_promise=True, user_gesture=True, timeout=15)
        data = json.loads(val) if isinstance(val, str) and val else {"ok": False, "error": "empty clipboard result"}
        if data.get("ok"):
            return {"ok": True}
        return JSONResponse({"ok": False, "error": data.get("error", "clipboard write failed")}, status_code=502)
    except Exception as exc:
        return JSONResponse({"ok": False, "error": str(exc)}, status_code=503)


# ----------------------- accounts: tabs + switch + cookie refresh -----------------------
ACCOUNTS_FILE = os.environ.get("MUSE_ACCOUNTS_FILE") or os.path.join(
    os.environ.get("MUSE2API_HOME", "/opt/muse-stack/app/muse2api"), "data", "accounts.json")
_CONSOLE_STATE = {"active_id": None}
_AUTH_COOKIE_NAMES = ("hatch_sess", "hatch_vml", "hatch_native_auth_device", "__Host-hatch_one_tap")
_EPHEMERAL_COOKIES = frozenset({
    "hatch_native_auth_csrf", "hatch_native_auth_state", "hatch_native_auth_temp",
    "hatch_native_auth_save_login", "hatch_native_auth_provider_sso",
    "hatch_native_auth_provider_disclosure", "hatch_native_auth_provider_completion",
    "oauth_csrf_token", "hatch_post_login_oauth_url",
})


def _load_accounts_raw() -> list:
    try:
        with open(ACCOUNTS_FILE, encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, list) else []
    except Exception:
        return []


def _browser_muse_cookies() -> dict:
    try:
        res = cdp.call("Network.getCookies", {"urls": ["https://muse.ai/", "https://www.muse.ai/"]}, timeout=8)
    except Exception:
        return {}
    out = {}
    for c in res.get("cookies") or []:
        name = c.get("name")
        dom = (c.get("domain") or "").lstrip(".").lower()
        if name and (dom == "muse.ai" or dom.endswith(".muse.ai")):
            out[name] = c.get("value", "")
    return out


def _match_account(browser_ck: dict, accounts: list):
    best = None
    best_score = 0
    for a in accounts:
        ck = a.get("cookies") or {}
        if not ck or not browser_ck:
            continue
        score = sum(1 for n, v in ck.items() if v and browser_ck.get(n) == v)
        strong = any(ck.get(n) and browser_ck.get(n) == ck.get(n) for n in _AUTH_COOKIE_NAMES)
        if strong and score > best_score:
            best, best_score = a, score
    return best


def _keep_active(accounts: list):
    aid = _CONSOLE_STATE.get("active_id")
    if aid and not any(a.get("id") == aid for a in accounts):
        _CONSOLE_STATE["active_id"] = None


@app.get(PREFIX + "/console/accounts")
def console_accounts(request: Request):
    unauth = _need_auth(request)
    if unauth:
        return unauth
    accounts = _load_accounts_raw()
    _keep_active(accounts)
    m = _match_account(_browser_muse_cookies(), accounts)
    pub = []
    for a in accounts:
        q = a.get("quota") or {}
        pub.append({"id": a.get("id"), "label": a.get("label") or a.get("id"),
                    "enabled": bool(a.get("enabled", True)), "ok": a.get("ok"),
                    "note": (a.get("note") or "")[:300], "expires_at": a.get("expires_at"),
                    "use_count": a.get("use_count"), "plan": q.get("plan") if isinstance(q, dict) else None,
                    "created_at": a.get("created_at")})
    return {"accounts": pub, "matched": m.get("id") if m else None, "active": _CONSOLE_STATE.get("active_id")}


def _apply_account_cookies(cookies: dict, expires: dict) -> None:
    try:
        cur = cdp.call("Network.getCookies", {"urls": ["https://muse.ai/", "https://www.muse.ai/"]}, timeout=10)
        seen = set()
        for c in cur.get("cookies") or []:
            dom = (c.get("domain") or "").lstrip(".").lower()
            if not (dom == "muse.ai" or dom.endswith(".muse.ai")):
                continue
            key = (c.get("name"), c.get("domain"), c.get("path"))
            if key in seen:
                continue
            seen.add(key)
            try:
                cdp.call("Network.deleteCookies", {"name": c.get("name"), "domain": c.get("domain"),
                                                   "path": c.get("path") or "/"}, timeout=10)
            except Exception:
                pass
    except Exception:
        pass
    now = time.time()
    for name, value in cookies.items():
        if not name or not value or name in _EPHEMERAL_COOKIES:
            continue
        ev = None
        try:
            raw = float((expires or {}).get(name))
            if raw > 0:
                ev = raw if raw > now + 300 else now + 300
        except (TypeError, ValueError):
            ev = None
        try:
            if name.startswith("__Host-"):
                params = {"name": name, "value": value, "url": "https://muse.ai/", "path": "/",
                          "secure": True, "httpOnly": True, "sameSite": "Strict"}
                if ev is not None:
                    params["expires"] = ev
                cdp.call("Network.setCookie", params, timeout=10)
            else:
                for dom in (".muse.ai", "muse.ai"):
                    params = {"name": name, "value": value, "domain": dom, "path": "/", "secure": True}
                    if ev is not None:
                        params["expires"] = ev
                    cdp.call("Network.setCookie", params, timeout=10)
        except Exception:
            pass


@app.post(PREFIX + "/console/switch")
def console_switch(req: IdReq, request: Request):
    unauth = _need_auth(request)
    if unauth:
        return unauth
    accs = _load_accounts_raw()
    acc = next((a for a in accs if a.get("id") == req.id), None)
    if not acc:
        return JSONResponse({"ok": False, "error": "account not found"}, status_code=404)
    cookies = acc.get("cookies") or {}
    if not cookies:
        return JSONResponse({"ok": False, "error": "account has no saved cookies"}, status_code=400)
    try:
        _apply_account_cookies(cookies, acc.get("cookies_exp") or {})
        cdp.call("Page.navigate", {"url": "https://muse.ai/"})
    except Exception as exc:
        return JSONResponse({"ok": False, "error": str(exc)}, status_code=503)
    _CONSOLE_STATE["active_id"] = acc.get("id")
    return {"ok": True, "id": acc.get("id"), "label": acc.get("label") or acc.get("id")}


def _harvest_browser_cookies():
    """Return ({name: value}, {name: expires}) for every muse.ai cookie in the console browser."""
    try:
        res = cdp.call("Network.getAllCookies", {})
        all_cookies = res.get("cookies", [])
    except Exception:
        res = cdp.call("Storage.getCookies", {})
        all_cookies = res.get("cookies", [])
    cookies = {}
    expires = {}
    for c in all_cookies:
        dom = (c.get("domain") or "").lstrip(".").lower()
        if dom == "muse.ai" or dom.endswith(".muse.ai"):
            name = c.get("name")
            if name and name not in _EPHEMERAL_COOKIES and c.get("value"):
                cookies[name] = c.get("value", "")
                if c.get("expires") and c["expires"] > 0:
                    expires[name] = int(c["expires"])
    return cookies, expires


@app.post(PREFIX + "/console/save")
def console_save(req: SaveReq, request: Request):
    unauth = _need_auth(request)
    if unauth:
        return unauth
    try:
        cookies, expires = _harvest_browser_cookies()
    except Exception as exc2:
        return JSONResponse({"ok": False, "error": str(exc2)}, status_code=503)
    if not cookies:
        return JSONResponse({"ok": False, "error": "No muse.ai cookies found. Sign in on the live browser first."}, status_code=400)
    payload = {"label": req.label.strip() or "acc1", "cookies": cookies, "expires": expires}
    try:
        r = requests.post(UPSTREAM + "/admin/accounts", json=payload,
                          headers={"Authorization": "Bearer " + API_KEY}, timeout=30)
    except Exception as exc:
        return JSONResponse({"ok": False, "error": f"muse2api unreachable: {exc}"}, status_code=502)
    if not r.ok:
        return JSONResponse({"ok": False, "error": f"muse2api {r.status_code}: {r.text[:300]}"}, status_code=502)
    data = r.json()
    missing = data.get("essential_missing") or []
    if missing:
        return JSONResponse({"ok": False, "error": "Missing essential cookies: " + ", ".join(missing)}, status_code=400)
    added = data.get("added") or []
    if added and added[0].get("id"):
        _CONSOLE_STATE["active_id"] = added[0]["id"]
    return {"ok": True, "count": data.get("count", 0), "added": added}


@app.post(PREFIX + "/console/update")
def console_update(req: IdReq, request: Request):
    """Write the console browser's current muse.ai cookies back into one saved account."""
    unauth = _need_auth(request)
    if unauth:
        return unauth
    aid = (req.id or "").strip() or _CONSOLE_STATE.get("active_id")
    if not aid:
        return JSONResponse({"ok": False, "error": "no active account tab"}, status_code=400)
    accs = _load_accounts_raw()
    acc = next((a for a in accs if a.get("id") == aid), None)
    if not acc:
        return JSONResponse({"ok": False, "error": "account not found"}, status_code=404)
    try:
        cookies, expires = _harvest_browser_cookies()
    except Exception as exc:
        return JSONResponse({"ok": False, "error": str(exc)}, status_code=503)
    if not cookies:
        return JSONResponse({"ok": False, "error": "No muse.ai cookies found in the browser."}, status_code=400)
    try:
        r = requests.post(UPSTREAM + "/admin/accounts/" + aid + "/cookies",
                          json={"cookies": cookies, "expires": expires},
                          headers={"Authorization": "Bearer " + API_KEY}, timeout=30)
    except Exception as exc:
        return JSONResponse({"ok": False, "error": f"muse2api unreachable: {exc}"}, status_code=502)
    if not r.ok:
        return JSONResponse({"ok": False, "error": f"muse2api {r.status_code}: {r.text[:300]}"}, status_code=502)
    return {"ok": True, "id": aid, "label": acc.get("label") or aid, "cookie_count": len(cookies)}


def rewrite_text(text: str) -> str:
    if not PREFIX:
        return text
    for seg in ("admin", "v1", "healthz", "readyz", "docs", "openapi.json", "redoc"):
        for q in ('"', "'", "`"):
            text = text.replace(f"{q}/{seg}", f"{q}{PREFIX}/{seg}")
    return text


@app.get(PREFIX + "/")
@app.get(PREFIX)
def root(request: Request):
    return RedirectResponse(PREFIX + "/access", status_code=303)


@app.get(PREFIX + "/_hub/health")
def hub_health():
    return {"ok": True, "version": HUB_VERSION, "prefix": PREFIX, "upstream": UPSTREAM, "cdp": cdp.healthy()}


@app.api_route(PREFIX + "/{full_path:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS", "HEAD"])
async def proxy_all(full_path: str, request: Request):
    raw_seg = unquote(full_path)
    if ".." in raw_seg.split("/") or "/./" in raw_seg or "//" in raw_seg:
        norm = posixpath.normpath("/" + raw_seg).lstrip("/")
        if raw_seg.endswith("/") and norm and not norm.endswith("/"):
            norm += "/"
        full_path = norm
    if not is_authed(request) and not full_path.startswith("v1/"):
        if full_path not in ("healthz", "readyz"):
            return RedirectResponse(PREFIX + "/access", status_code=303)
    if full_path == "admin/":
        return RedirectResponse(PREFIX + "/admin", status_code=307)

    qs = request.url.query
    target = UPSTREAM + "/" + full_path + (("?" + qs) if qs else "")
    headers = {}
    for k, v in request.headers.items():
        if k.lower() in HOP or k.lower() in ("accept-encoding", "content-length"):
            continue
        headers[k] = v
    headers["Accept-Encoding"] = "identity"
    body = await request.body()

    def do_request():
        return requests.request(request.method, target, headers=headers, data=body,
                                stream=True, allow_redirects=False, timeout=(15, 900))

    try:
        from starlette.concurrency import run_in_threadpool
        resp = await run_in_threadpool(do_request)
    except Exception as exc:
        return JSONResponse({"error": f"upstream unavailable: {exc}"}, status_code=502)

    ctype = (resp.headers.get("content-type") or "").lower()
    out_headers = {}
    for k, v in resp.headers.items():
        lk = k.lower()
        if lk in HOP or lk in ("content-encoding", "content-length"):
            continue
        if lk == "location" and PREFIX:
            if v.startswith(UPSTREAM):
                v = PREFIX + (v[len(UPSTREAM):] or "/")
            elif v.startswith("/"):
                v = PREFIX + v
        out_headers[k] = v

    is_text = "text/html" in ctype or "javascript" in ctype or "text/css" in ctype
    if is_text and ctype != "text/event-stream":
        raw = await run_in_threadpool(lambda: resp.content)
        text = raw.decode("utf-8", errors="replace")
        if "text/html" in ctype or "javascript" in ctype:
            text = rewrite_text(text)
        return Response(content=text.encode("utf-8"), status_code=resp.status_code,
                        headers=out_headers, media_type=resp.headers.get("content-type"))

    def gen():
        try:
            for chunk in resp.iter_content(chunk_size=8192):
                if chunk:
                    yield chunk
        finally:
            resp.close()

    return StreamingResponse(gen(), status_code=resp.status_code, headers=out_headers,
                             media_type=resp.headers.get("content-type"))
