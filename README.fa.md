# استک Muse — ایستگاه API شخصی برای muse.ai

**انگلیسی:** [README.md](README.md)

یک نصب‌کنندهٔ تک‌فرمانی که هر VPS تازهٔ لینوکسی را به یک **API همیشه‌روشن و سازگار با OpenAI برای [muse.ai](https://muse.ai/)** تبدیل می‌کند؛ با گاوصندوق رمزدار توکن، کنسول مرورگر زنده (موس کامل: کلیک چپ/راست/دابل، درگ، خواندن متن و کلیپ‌برد) و تب‌های حساب‌های متعدد.

> غیررسمی و ساختهٔ جامعه. وابسته به Meta یا muse.ai نیست. Muse یک وب‌اپ بدون API عمومی رسمی است؛ `muse2api` یک کرومیوم واقعیِ وارد‌شده را هدایت می‌کند و این پروژه کل ایستگاه را بسته‌بندی می‌کند تا لازم نباشد لپ‌تاپ شما همیشه روشن بماند.

![نمودار معماری Muse Stack](docs/screenshots/00-architecture.png)

## چه کار می‌کند؟

| بخش | چه چیزی می‌گیرید |
| --- | --- |
| **`/muse/access` — گاوصندوق** | یک «کد دسترسی» همه‌جا را باز می‌کند. بعد از ورود، **کلید API (Bearer)**، نشانی عمومی API و دکمهٔ کپی را می‌بینید. کلید پشت کوکی HttpOnly امضاشده است و هرگز در URL نمی‌آید. |
| **`/muse/console` — کنسول زندهٔ نسخهٔ ۲** | کرومیومِ سرور را زنده ببینید و از هر مرورگری کنترلش کنید: **کلیک چپ، دابل‌کلیک، راست‌کلیک (منوی خود Muse)، هاور، درگ** برای انتخاب متن یا جابه‌جایی، تایپ، Enter/Tab/Backspace، اسکرول، رفتن به آدرس، Back/Reload. |
| **تب‌های حساب** | برای هر حساب ذخیره‌شده در استخر یک تب بالای صفحه هست. با کلیک روی تب، کوکی‌های همان حساب در مرورگر گذاشته و `muse.ai` دوباره باز می‌شود. «Save this login as account» نشست فعلی را ذخیره می‌کند و «Update this tab’s saved cookies» رکورد حسابی را که واقعاً در مرورگر باز است به‌روز می‌کند. |
| **متن و کلیپ‌برد** | روی متن درگ کنید → **Copy selected text**؛ **Read page text** تمام متن دیده‌شدهٔ صفحه را می‌آورد؛ کلیپ‌برد سرور را بخوانید یا عوض کنید؛ با یک کلیک در **کلیپ‌برد خودتان** کپی کنید. |
| **`/muse/v1/*` — API سازگار با OpenAI** | چت، تصویر و ویدیو از استخر حساب‌های muse2api (چرخش LRU + fallback). با هر SDK رسمی OpenAI فقط با عوض‌کردن `base_url` کار می‌کند؛ `/muse/admin` هم داشبورد استخر upstream است. |
| **یک نصب‌کننده، systemd، بدون root در زمان اجرا** | بسته‌های Debian/Ubuntu، محیط مجازی پایتون، کروم/کرومیوم، سه سرویس systemd با کاربر اختصاصی و بدون امتیاز `muse`، رازها (0600)، و وصلهٔ دقیق Caddyfile موجود زیر علامت‌های `# muse-stack begin/end`. |

### اسکرین‌شات‌ها (نمونهٔ آزمایشی)

| | |
| --- | --- |
| **گاوصندوق — تنها صفحهٔ عمومی فقط کد دسترسی می‌خواهد**<br>![ورود به گاوصندوق](docs/screenshots/01-access-vault.png) | **گاوصندوقِ باز — کلید API و نشانی‌ها**<br>![گاوصندوق توکن](docs/screenshots/02-token-vault.png) |
| **کنسول زنده — تب هر حساب، تصویر زنده، موس، کیبورد**<br>![کنسول زنده](docs/screenshots/03-live-console.png) | **متن و کلیپ‌برد — متن خوانده‌شده از صفحه داخل کادر**<br>![کلیپ‌برد کنسول](docs/screenshots/04-console-text-clipboard.png) |

*اسکرین‌شات‌ها از یک نمونهٔ آزمایشی با upstream ساختگی گرفته شده‌اند: دامنهٔ نمونهٔ `muse.example.com`، حساب‌های نمایشی `acc-west` و `acc-east` و کلید نمونه. نصب واقعی دامنهٔ خودتان و مقادیر تصادفی تازه دارد.*

## چرا به درد می‌خورد؟

- **Muse از هر جا.** muse.ai فعلاً فقط در چند منطقه سرو می‌شود (گزارش‌شده: آمریکا، کانادا، ژاپن، سنگاپور، استرالیا) و ورود از بیرون با خطای عمومی «Something went wrong» شکست می‌خورد. مرورگر را روی VPS موردقبول Muse بگذارید و از هر کشوری از طریق کنسول استفاده کنید.
- **همیشه روشن، بدون لپ‌تاپ.** کرومیومِ وارد‌شده روی سرور است؛ لپ‌تاپ می‌تواند بخوابد.
- **ربات‌ها و اپ‌ها یک API معمولی می‌گیرند.** هر کلاینت سازگار با OpenAI را به `https://دامنه-شما/muse/v1` با کلید Bearer وصل کنید. یک کلید کل استخر حساب‌ها را پوشش می‌دهد.
- **کنترل مرورگر دست خودتان است.** وقتی رابط Muse عوض شد یا تأیید هویتی خواست، کنسول زنده را باز کنید و با موس و کیبورد واقعی تمامش کنید — بدون VNC و بدون تونل X.
- **کپی راحت پاسخ‌ها.** متن چت را درگ و کپی کنید، کل متن صفحه را بخوانید یا از طریق کلیپ‌برد سرور جابه‌جا کنید.
- **امن به‌صورت پیش‌فرض.** فقط Caddy عمومی است. هاب روی یک نشانی خصوصی گوش می‌دهد (نه `0.0.0.0` مگر خودتان بخواهید). CDP فقط loopback با Origin محدود. سرویس‌ها با کاربر سیستمی بدون امتیاز `muse` اجرا می‌شوند.

## نیازها

- Debian 12 / Ubuntu 22.04 به بالا (systemd)، **x86_64**، دسترسی root، حدود ۲ گیگ رم پیشنهادی، چند گیگ دیسک.
- یک **دامنه که به VPS اشاره کند** (برای HTTPS خودکار) و **Caddy** موجودی که همان دامنه را سرو کند — نصب‌کننده Caddyfile را پیدا می‌کند، بکاپ می‌گیرد و بلوک علامت‌گذاری‌شدهٔ `handle /muse/*` را اضافه می‌کند.
- دسترسی خروجی HTTPS به `github.com`، `dl.google.com` (اگر کروم نصب شود)، PyPI و `muse.ai`.
- VPS باید در منطقه‌ای باشد که **muse.ai ورود را می‌پذیرد** (بالا را ببینید). IP ایران یا رنج دیتاسنتری مسدود، داخل خود Muse خطا می‌دهد نه در این استک.

Caddy ندارید؟ با `MUSE_SKIP_CADDY=1` نصب خصوصی کنید و پراکسی معکوس خودتان را جلو بگذارید (نمونهٔ Nginx آخر همین فایل).

## نصب سریع

روی VPS، با root (یا `sudo`):

```bash
curl -fsSLO https://raw.githubusercontent.com/saeidsm/muse-VPS-station/main/install-muse-host.sh
sha256sum install-muse-host.sh        # با SHA256SUMS.txt همان مخزن مقایسه کنید

sudo MUSE_DOMAIN=muse.example.com bash install-muse-host.sh
```

`muse.example.com` را با دامنه‌ای که Caddy شما همین حالا سرو می‌کند عوض کنید. اسکریپت idempotent است و برای به‌روزرسانی هم بی‌خطر؛ دامنهٔ ذخیره‌شده را خودش می‌خواند و کلیدها، حساب‌ها و داده‌های موجود را نگه می‌دارد.

در پایان کادر سبز **`MUSE STACK INSTALLED`** با **کد دسترسی**، نشانی گاوصندوق و خط `VERIFY:` را چاپ می‌کند؛ مثلاً:

```
VERIFY: hub@10.x.x.x:ok api:ok api-models:ok hub-v1:ok public:ok
```

کد دسترسی را خصوصی نگه دارید. بعداً از شل root:

```bash
muse-host-ctl code      # کد دسترسی
muse-host-ctl urls      # همهٔ نشانی‌ها، از جمله API داخلی
```

### نصب خصوصی / بدون دامنه

```bash
sudo MUSE_SKIP_CADDY=1 bash install-muse-host.sh
```

هاب یک IPv4 خصوصی RFC1918 یا loopback می‌گیرد و همان صفحه‌ها را روی `http://HUB_BIND:18890/muse/access` سرو می‌کند. با تونل SSH (`ssh -L 18890:127.0.0.1:18890 root@vps`) یا پراکسی معکوس خودتان به آن برسید. اگر نشانی خصوصیِ حدس‌زده در دسترس شما نیست، `MUSE_HUB_BIND=...` را صریح بدهید (`0.0.0.0` فقط پشت فایروال).

### با Nginx خودتان (به‌جای Caddy)

```nginx
location = /muse { return 308 /muse/; }
location /muse/ {
    proxy_pass http://127.0.0.1:18890;   # بدون اسلش پایانی: پیشوند /muse حفظ شود
    proxy_http_version 1.1;
    proxy_set_header Host $host;
    proxy_set_header X-Forwarded-Proto $scheme;
    proxy_set_header X-Forwarded-Host $host;
    proxy_read_timeout 900s;             # چت/تصویر/ویدیو ممکن است دقیقه‌ها طول بکشد
    client_max_body_size 100m;
}
```

با `MUSE_SKIP_CADDY=1 MUSE_HUB_BIND=127.0.0.1 ...` نصب کنید (یا نشانی خصوصی پیش‌فرض) و HTTPS را خودتان برقرار کنید.

## بعد از نصب — وارد کردن حساب Muse

1. `https://دامنه-شما/muse/` را باز کنید (به `/muse/access` می‌رود) و کد دسترسی را بزنید. وارد گاوصندوق می‌شوید.
2. **Open live console** را بزنید. سمت چپ تصویر زندهٔ کرومیوم سرور روی `muse.ai` است؛ سمت راست کنترل‌ها.
3. در همان تصویر وارد حسابتان شوید. ابزارها:
   - کلیک / دابل‌کلیک / **راست‌کلیک** مستقیم روی تصویر؛ **درگ** برای انتخاب متن؛ حرکت نشانگر برای هاور؛
   - «Type text…» + **Send text** برای کادرها؛ **Enter / Tab / Backspace**؛ Page up/down؛ نوار آدرس + **Go**؛ Back / Reload؛
   - در فرم ورود اول روی کادر در تصویر کلیک کنید تا فوکوس بگیرد، بعد تایپ کنید.
4. وقتی Museِ وارد‌شده را دیدید، یک برچسب بدهید و **Save this login as account** را بزنید. نشست به‌شکل کوکی در استخر حساب‌های API ذخیره می‌شود.
5. برای حساب بعدی: تب حساب درست را بزنید (یا در Muse خارج شوید، حساب بعدی را وارد کنید)، و با برچسبی تازه ذخیره کنید.
6. تب‌های **Accounts** بالای تصویر همهٔ حساب‌های ذخیره‌شده را نشان می‌دهند. کلیک روی هر تب، مرورگر را به کوکی‌های همان حساب می‌برد (`Account in browser` می‌گوید مرورگر واقعاً با کدام رکورد مطابقت دارد). **Update this tab’s saved cookies** کوکی‌های ذخیره‌شده را برای حسابی که همین حالا باز است تازه می‌کند.

> کنسول و API همان یک پروفایل کرومیوم را مشترک استفاده می‌کنند. عوض‌کردن تب حساب، کوکی‌های همان مرورگر را عوض می‌کند؛ پس استخر و مرورگرِ قابل‌دیدن یک نشست را نشان می‌دهند. هاب حساب فعال را از روی کوکی‌های واقعاً موجود در مرورگر تشخیص می‌دهد، نه از روی آخرین کلیک شما.

### اولین فراخوانی واقعی API

کلید در گاوصندوق است (`Authorization: Bearer …`). از کامپیوتر خودتان:

```bash
export MUSE_API_KEY='paste-from-vault'
export MUSE_BASE='https://دامنه-شما/muse/v1'

curl -sS "$MUSE_BASE/models" -H "Authorization: Bearer $MUSE_API_KEY"

curl -sS "$MUSE_BASE/chat/completions" \
  -H "Authorization: Bearer $MUSE_API_KEY" \
  -H 'Content-Type: application/json' \
  -d '{"model":"muse-spark","messages":[{"role":"user","content":"Reply with exactly: HELLO"}],"stream":false}'
```

`muse-spark` مدل چت است؛ فهرست معتبر مدل‌های چت/تصویر/ویدیوی نسخهٔ نصب‌شدهٔ muse2api را از `/models` بگیرید.

### استفاده با SDK رسمی OpenAI

```python
from openai import OpenAI

client = OpenAI(base_url="https://دامنه-شما/muse/v1", api_key="paste-from-vault")
r = client.chat.completions.create(
    model="muse-spark",
    messages=[{"role": "user", "content": "سلام Muse!"}],
)
print(r.choices[0].message.content)
```

## تنظیمات

همه گزینه‌ها متغیر محیطی روی خط فرمان نصب/به‌روزرسانی‌اند. پیش‌فرض‌ها برای بیشتر سرورها خوب است.

| متغیر | پیش‌فرض | معنی |
| --- | --- | --- |
| `MUSE_DOMAIN` | — (در به‌روزرسانی خودکار از env خوانده می‌شود) | دامنهٔ عمومی روی Caddy. برای نصب عمومی لازم است. |
| `MUSE_PREFIX` | `/muse` | پیشوند مسیر همهٔ صفحه‌ها و API. |
| `MUSE_HUB_PORT` | `18890` | پورت هاب روی همان یک نشانی خصوصی. |
| `MUSE_API_PORT` | `18610` | پورت loopback برای muse2api. |
| `MUSE_CDP_PORT` | `19210` | پورت loopback برای DevTools کروم. |
| `MUSE_STACK_DIR` | `/opt/muse-stack` | محل کد، venv، داده، رازها و لاگ‌ها. |
| `MUSE_HUB_BIND` | خودکار: اولین IPv4 خصوصی RFC1918، وگرنه `127.0.0.1` | تنها نشانی‌ای که هاب روی آن گوش می‌دهد. |
| `MUSE_SVC_USER` | `muse` | حساب سیستمی بدون امتیاز برای سه سرویس. |
| `MUSE_CTL_USER` | همان `MUSE_SVC_USER` | تنها حسابی که برای helper ثابت `muse-host-ctl` sudo بی‌رمز دارد. |
| `MUSE_SKIP_CADDY` | `0` | `1` = به Caddy دست نزن (حالت خصوصی / پراکسی خودتان). |
| `MUSE_CADDYFILE` | تشخیص خودکار | مسیر صریح Caddyfile اگر خودکار گنگ بود. |
| `MUSE_ROTATE_KEYS` | `0` | `1` = تولید دوبارهٔ کلید API، کد دسترسی و رمز نشست در همین اجرا. |
| `MUSE_REPO_ZIP` | آرشیو قفل‌شدهٔ muse2api (پایین را ببینید) | جایگزینی نسخهٔ دانلودی muse2api. |
| `MUSE_CHROME_NO_SANDBOX` | `0` | `1` = fallback اگر کرنل sandbox کروم را نتواند. |

**وصلهٔ خودکار Caddy.** نصب‌کننده دنبال پروسه/یونیت `caddy`، مسیرهای رایج Caddyfile یا هر فایل تنظیمات کوچک حاوی دامنهٔ شما می‌گردد و داخل بلوک سایتِ `MUSE_DOMAIN` این را می‌گذارد:

```caddyfile
# muse-stack begin
redir /muse /muse/ 308
handle /muse/* {
    reverse_proxy <HUB_BIND>:18890
}
# muse-stack end
```

نتیجه را بررسی و Caddy را reload می‌کند؛ اگر شکست بخورد بکاپ `/opt/muse-stack/backups/Caddyfile.muse-*` را برمی‌گرداند و خطوط دستی را چاپ می‌کند. اگر Caddy در داکر است و پیدا نشد، `MUSE_CADDYFILE` را مسیر میزبانِ Caddyfile بدهید یا خودتان این خطوط را اضافه و `caddy reload` کنید.

## مدل امنیتی

- **رازها نه در گیت و نه در URL.** روی سرور در `/opt/muse-stack/secrets/` (پوشه `700`، فایل‌ها `600`، مال root): `api.key`، `access.code`، `session.secret`، `env`.
- **دروازهٔ ورود.** هر صفحهٔ هاب جز فرم ورود کوکی HttpOnly امضاشده می‌خواهد (`SameSite=Lax`، پشت HTTPS با `Secure`). کد غلط با خطا برمی‌گردد؛ خروج کوکی را پاک می‌کند.
- **کلید API به admin راه نمی‌دهد.** فقط پیشوند `/muse/v1/…` بدون کوکی مجاز است و مسیرها پیش از مسیریابی نرمال می‌شوند؛ پس `/muse/v1/../admin/accounts` (با `..`، `%2e%2e`، `..%2f`) با Bearer هم به دروازه هدایت می‌شود نه API ادمین.
- **کمترین سطح تماس.** هاب روی یک IP خصوصی/loopback؛ muse2api روی `127.0.0.1:18610`؛ CDP کروم روی `127.0.0.1:19210` با `--remote-allow-origins=http://127.0.0.1:19210` (نه `*`).
- **سرویس‌های بدون امتیاز.** `muse-browser`، `muse2api`، `muse-hub` با کاربر `muse`. کد، venv، bin، رازها و بکاپ‌ها مال root هستند؛ فقط `data/` و `logs/` مال `muse`. به همین دلیل آپدیتر یک‌کلیکیِ داخل اپ خاموش است.
- **sudo عمومی نیست.** یک خط در `/etc/sudoers.d/muse-host`: فقط `MUSE_CTL_USER` می‌تواند `/usr/local/bin/muse-host-ctl` را بی‌رمز با root اجرا کند. `update` از طریق sudo عمداً رد می‌شود؛ از شل root استفاده کنید.
- **sandbox کروم روشن.** کروم با SUID sandbox اجرا می‌شود (نصب‌کننده مالکیت/مجوز helper را درست می‌کند). `MUSE_CHROME_NO_SANDBOX=1` فقط fallback است.

## عملیات

```bash
muse-host-ctl status                          # وضعیت سه یونیت systemd
muse-host-ctl restart hub|api|browser         # یا restart, start, stop
muse-host-ctl logs hub 150                    # انتهای journal (hub|api|browser)
muse-host-ctl urls                            # فایل URLS.txt: همهٔ نشانی‌های عمومی + داخلی
muse-host-ctl code                            # چاپ کد دسترسی (root)
sudo muse-host-ctl update                     # فقط root: اجرای دوبارهٔ نصب‌کنندهٔ نصب‌شده
```

مسیرهای مهم:

| مسیر | محتوا |
| --- | --- |
| `/opt/muse-stack/app/hub.py` | هاب (گاوصندوق، کنسول، پراکسی) — داخل نصب‌کننده embed شده |
| `/opt/muse-stack/app/muse2api/` | سورس gateway upstream (در نصب وصله‌شده) |
| `/opt/muse-stack/data/muse2api/data/accounts.json` | استخر حساب‌ها (کوکی‌ها — حساس) |
| `/opt/muse-stack/data/profiles/generate` | پروفایل کرومیوم Museِ وارد‌شده |
| `/opt/muse-stack/backups/` | بکاپ‌های Caddyfile |
| `/opt/muse-stack/logs/` | لاگ‌های کمکی زمان نصب |

### به‌روزرسانی

```bash
cd /path/to/muse-VPS-station && git pull
sudo bash install-muse-host.sh          # دامنه/پیشوند از secrets/env خودکار خوانده می‌شود
```

یا `/opt/muse-stack/install-muse-host.sh` را عوض و `sudo muse-host-ctl update` بزنید. اجرای دوباره فایل‌های اپ و یونیت‌ها را از نصب‌کننده از نو می‌سازد، رازهای موجود را نگه می‌دارد (`MUSE_ROTATE_KEYS=1` برای چرخش)، حساب‌ها و پروفایل مرورگر را نگه می‌دارد، سرویس‌ها را reload و Caddy را دوباره بررسی می‌کند (بلوک تکراری ساخته نمی‌شود).

### پشتیبان و حذف

از `/opt/muse-stack/secrets/` و `/opt/muse-stack/data/` بکاپ بگیرید (کلید API، کد دسترسی و کوکی‌های زندهٔ Muse در آن‌هاست). برای حذف کامل:

```bash
systemctl disable --now muse-hub muse2api muse-browser
rm -f /etc/systemd/system/muse-hub.service /etc/systemd/system/muse2api.service /etc/systemd/system/muse-browser.service
rm -f /usr/local/bin/muse-host-ctl /etc/sudoers.d/muse-host
systemctl daemon-reload
rm -rf /opt/muse-stack
# سپس بلوک «# muse-stack begin … # muse-stack end» را از Caddyfile پاک و Caddy را reload کنید
```

## رفع اشکال

| نشانه | چه چیزی را بررسی کنید / چه کنید |
| --- | --- |
| `VERIFY: … public:unverified` | DNS هنوز اشاره نکرده، پورت ۴۴۳ بسته است، یا Caddy بلوک را نخوانده. `caddy validate` / `systemctl reload caddy` و مقایسه با بکاپ `/opt/muse-stack/backups/Caddyfile.muse-*`. |
| تصویر کنسول «Waiting for browser…» | `muse-host-ctl status` → آیا `muse-browser` فعال است؟ `journalctl -u muse-browser -n 80`. CDP باید به `127.0.0.1:19210` جواب دهد. |
| کروم در start می‌میرد (sandbox) | `MUSE_CHROME_NO_SANDBOX=1 sudo -E bash install-muse-host.sh` و `journalctl -u muse-browser`. |
| ورود Muse حلقه می‌زند یا بعد از submit «Something went wrong» | منطقهٔ VPS را muse.ai قبول ندارد، یا خود حساب از منطقهٔ مسدود است. VPS در آمریکا/کانادا/ژاپن/سنگاپور/استرالیا آزموده شده؛ پراکسی لپ‌تاپ کافی نیست چون مرورگر روی سرور است. |
| API خطای ۵۰۲ / «حسابی نیست» | هنوز وارد نشده و حسابی ذخیره نکرده‌اید (کنسول → ورود → Save this login as account)، یا همهٔ حساب‌های استخر تمام/کول‌داون‌اند. `/muse/admin` وضعیت را نشان می‌دهد. |
| `401` روی `/muse/v1/models` | هدر `Authorization: Bearer <key>` نیست/غلط است؛ کلید در گاوصندوق (یا `/opt/muse-stack/secrets/api.key`) است. |
| به‌روزرسانی می‌گوید *set your public domain* | نصب تازه بدون دامنه، یا `secrets/env` نیست. `MUSE_DOMAIN=…` بدهید (یا `MUSE_SKIP_CADDY=1`). |
| نصب با *patch did not apply* می‌ایستد | muse2api عوض شده. `MUSE_REPO_ZIP` پیش‌فرض روی کامیت آزموده‌شده قفل است؛ همان را برگردانید (یا وصله‌های `src/install-template.sh` را تطبیق و دوباره build کنید). |
| کانتینرهای دیگر میزبان API می‌خواهند | به هاب IP پل داکر/خصوصی بدهید: `MUSE_HUB_BIND=172.17.0.1` و پورت را فقط برای همان شبکهٔ خصوصی باز کنید. |

## ساختار مخزن

```
install-muse-host.sh        ← نصب‌کنندهٔ تولیدشده و خودبسنده (hub به‌شکل base64 داخلش) — همین را روی VPS اجرا کنید
src/hub.py                  ← سورس خوانای هاب (گاوصندوق + کنسول + پراکسی)، نسخهٔ 2.0.0
src/install-template.sh     ← قالب نصب‌کننده با جای‌نگهدار @@HUB_B64@@
tools/build_installer.py    ← بازساخت install-muse-host.sh از src/ (python3 tools/build_installer.py)
docs/architecture.svg|png   ← نمودار بالا
docs/screenshots/*.png      ← اسکرین‌شات‌های رابط (نمونهٔ آزمایشی)
AGENTS.md                   ← بریف تحویل به ایجنت کدنویس شما برای نصب/تطبیق خودکار روی هر VPS
README.fa.md                ← همین فایل
SHA256SUMS.txt              ← چک‌سام نصب‌کننده و سورس هاب
VERSION                     ← 2.0.0
```

**چه چیزی upstream است و چه چیزی مال ما.** `hub.py`، نصب‌کننده/قالب، مستندات و اسکرین‌شات‌ها متعلق به همین پروژه‌اند (MIT). gateway یعنی `muse2api` پروژهٔ MIT جداگانهٔ [czg86389-hub/muse2api](https://github.com/czg86389-hub/muse2api) است؛ نصب‌کننده اسنپ‌شات **قفل‌شدهٔ `0da513d8e36b591c0e73dd59fabab4668b6a79fb`** (muse2api 1.6.20، نسخهٔ آزموده‌شده) را دانلود و وصله‌های کوچکی روی `admin.html` (عنوان انگلیسی)، `engine.py` (sandbox + Origin محدود CDP + زبان انگلیسی) و `app.py` (پیام update مدیریت‌شده) اعمال می‌کند. با `MUSE_REPO_ZIP` می‌توانید اسنپ‌شات را عوض کنید.

## آزموده‌شده و محدودیت‌ها

- روی یک میزبان systemd از خانوادهٔ Debian/Ubuntu (x86_64) نصب و در حال اجراست. هاب نسخهٔ 2.0.0 علاوه بر آن به‌صورت محلی در کرومیوم (headless-shell 159) مقابل upstream ساختگی آزموده شد: کلیک، راست‌کلیک، انتخاب با درگ، کلیپ‌برد و تب‌های حساب؛ سوییچ حساب مقابل upstream ساختگی و مسیر تشخیص کوکی واقعی بررسی شد، نه با وارد کردن حساب دوم واقعی Muse از همین نسخه.
- `muse.ai` یک وب‌اپ بسته است: تغییر آن می‌تواند automation را بشکند. این ایستگاه قوانین یا سیاست منطقه‌ای Muse را دور نمی‌زند — فقط مرورگر را جایی که Muse کار می‌کند اجرا می‌کند.
- یک کلید API مشترک برای کل استخر حساب‌ها؛ درخواست‌ها بین حساب‌های سالم (کم‌مصرف‌ترین اول) می‌چرخد. اتصال سخت هر ربات به یک حساب خاص فعلاً وجود ندارد.
- نصب‌کننده برای Debian/Ubuntu + systemd + x86_64 است. توزیع‌ها/معماری‌های دیگر در اصل ممکن‌اند ولی آزموده نشده‌اند.
- پورت‌های پیش‌فرض: اگر هر کدام گرفته بود، پیش از نصب `MUSE_HUB_PORT` / `MUSE_API_PORT` / `MUSE_CDP_PORT` را عوض کنید.

## اعتبار و مجوز

MIT © 2026 Saeid — [LICENSE](LICENSE). ساخته‌شده روی [muse2api](https://github.com/czg86389-hub/muse2api) (MIT) و وب‌اپ Muse شرکت Meta. «Muse» و «muse.ai» متعلق به صاحبانشان است.
