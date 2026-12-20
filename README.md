# برنا — سامانه مدیریت برنامه‌ریزی، فرآیند و تعالی سازمانی (Full-Stack)

**BORNA · Management Studio** | شرکت راه زندگی (رز سفید)

این مخزن پیاده‌سازی Full-Stack پروتوتایپ `Borna_13.html` است: **بک‌اند FastAPI + SQLAlchemy** با بانک داده واقعی، صفحات کامل برنا (پوسته، مدیر، سوئیت، کارپوشه‌ها و مرکز اتصال) و **پوسته راهبر React + Vite**.

## معماری

```
┌──────────────────────────────────────────────────────────────────┐
│  پوسته راهبر React/Vite (پورت 5173)                              │
│  زبانه‌ها: پوسته کامل برنا · مدیر · سوئیت · اتصال · کارپوشه‌ها     │
└──────────────────────────────┬───────────────────────────────────┘
                               │ iframe (هم‌مبدأ با بک‌اند)
┌──────────────────────────────▼───────────────────────────────────┐
│  بک‌اند FastAPI (پورت 8000)                                       │
│                                                                  │
│  ۱) سرو صفحات برنا از app/embedded/                              │
│     /  ·  /manager.html  ·  /suite.html  ·  /integration.html    │
│     /experts/{process,rems,rems-preview,council,workspace}.html  │
│                                                                  │
│  ۲) بانک داده مجازی برنا — پورت سمت سرورِ BornaAPI پروتوتایپ      │
│     /disk/status · /disk/state · /disk/hub · /disk/records       │
│     /disk/plugins · /disk/expert · /disk/file · /disk/commit     │
│     /disk/integration · /disk/export                             │
│     کنترل نسخه (revision) + قواعد یکپارچگی guard12               │
│                                                                  │
│  ۳) API مدیریت فرآیندها (رز سفید)                                │
│     /api/v1/processes · منابع · متن · استخراج مدل · شناسنامه     │
│     انتشار · خروجی BPMN · ممیزی                                  │
│                                                                  │
│  ۴) پل هوش مصنوعی /madar-api/* (در این نسخه آفلاین و شفاف)       │
└──────────────────────────────┬───────────────────────────────────┘
                               │ SQLAlchemy
                    PostgreSQL (docker) / SQLite (محلی)
```

### نکته معماری مهم: دو حالت اجرای صفحات

صفحات برنا دوگانه طراحی شده‌اند و رهگیر درون‌صفحه‌ای (`__bornaHub`) به‌طور هوشمند انتخاب می‌کند:

- **داخل پوسته هاب (Borna_13):** تماس‌های `/disk/*` به بانک مجازی درون‌مرورگری همان پوسته می‌روند (حالت تعاملی/فایل JSON).
- **سرو مستقیم از بک‌اند:** همان تماس‌ها به بانک واقعی سرور (جدول `bank_scopes`) می‌روند و در PostgreSQL/SQLite ذخیره می‌شوند.

به این ترتیب هر دو حالت، با یک کد کلاینت و یک قرارداد API، کار می‌کنند.

## اجرا با Docker

```bash
docker compose up --build
```

- پوسته راهبر React: http://localhost:5173
- بک‌اند و مستندات Swagger: http://localhost:8000/docs
- پوسته کامل برنا: http://localhost:8000/
- PostgreSQL روی 5432 و Redis روی 6379 (سرویس‌های پشتیبان)

## استقرار روی Windows Server بدون داکر (PowerShell)

برای سرورهای ویندوزی بدون Docker، اسکریپت `deploy-borna.ps1` همه‌چیز را خودکار انجام می‌دهد
(نصب پایتون، دانلود کد، ساخت محیط مجازی، باز کردن پورت در فایروال، اجرای خودکار پس از هر بار
روشن شدن سرور). روی سرور، PowerShell را با **Run as Administrator** باز کنید و:

```powershell
Set-ExecutionPolicy Bypass -Scope Process -Force
Invoke-WebRequest "https://raw.githubusercontent.com/sjalilvand/borna/main/deploy-borna.ps1" -OutFile "$env:TEMP\deploy-borna.ps1"
& "$env:TEMP\deploy-borna.ps1" -Port 8225
```

- پوسته کامل برنا: `http://<IP-سرور>:8225/`
- پوسته راهبر React: `http://<IP-سرور>:8225/shell/`
- مستندات API: `http://<IP-سرور>:8225/docs`

این حالت فقط به **پایتون** نیاز دارد (در صورت نبود، خودکار نصب می‌شود)؛ دیتابیس پیش‌فرض
SQLite است و Postgres/Redis/Node لازم نیست. جزئیات:

| موضوع | مقدار |
| --- | --- |
| پوشه نصب | `C:\Borna` (قابل تغییر با `-InstallDir`) |
| سرویس | Scheduled Task با نام `BornaServer` (SYSTEM، اجرای خودکار هنگام بوت) |
| اجراکننده | `deploy\run.ps1` — در صورت توقف، تا ۵ ثانیه بعد دوباره اجرا می‌کند |
| گزارش | `C:\Borna\logs\borna.log` (چرخش خودکار در ۵۰MB) |
| به‌روزرسانی | اجرای دوباره همان دستور — داده‌ها (`backend\borna.db`، `storage`، `logs`) حفظ می‌شوند |
| حذف کامل | `.\deploy-borna.ps1 -Uninstall` |
| تنظیم پورت دیگر | `-Port 8000` (پورت در `deploy\port.txt` ذخیره می‌شود) |

> نکته امنیتی: این سرویس روی HTTP و بدون احراز هویت است؛ در فایروال، دسترسی به پورت را
> ترجیحاً به IPهای سازمان محدود کنید و در صورت نیاز به دسترسی عمومی، از TLS معکوس (Reverse Proxy) استفاده کنید.

## اجرای محلی بدون Docker

```bash
# بک‌اند (نیازمند پایتون ۳)
cd backend
python -m venv .venv
.venv/bin/pip install -r requirements.txt      # ویندوز: .venv\Scripts\pip
.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

یا در ریشه مخزن: `./start.sh` (لینوکس/مک) یا `start.bat` (ویندوز).

سپس فرانت‌اند (اختیاری — فقط برای پوسته راهبر):

```bash
cd frontend
npm install
npm run dev        # http://localhost:5173
```

> بدون فرانت‌اند هم همه چیز از `http://localhost:8000/` در دسترس است؛ React فقط یک پوسته راهبر با زبانه‌های آماده است.

## بانک داده برنا (BORNA-HTML-1)

سند بانک از حوزه‌های زیر تشکیل شده و هر حوزه شماره نسخه مستقل دارد:

| حوزه | محتوا |
| --- | --- |
| `state` | دفتر مدیر: مأموریت‌ها، فعالیت‌ها، طرح‌ها، بررسی‌ها |
| `hub` | تنظیمات پوسته: تم، یادآورها، حالت جمع |
| `records` | پرونده‌های سوئیت: مکاتبه، رویداد، سند (+ پیوست و مصوبات) |
| `experts:<role>` | کارپوشه‌ها: فرایند، شورا، REMS و کارشناسان ۰ تا ۹ |
| `plugins` | افزونه‌های تعاملی |
| `files` | پیوست‌های باینری (base64) |
| `links` | ارتباط‌های بین‌پرونده‌ای مرکز اتصال |

**قواعد یکپارچگی (guard12):** گردش وضعیت مأموریت (جدید → در حال انجام → منتظر تأیید → تکمیل شده) با کنترل خروجی، پیش‌نیازها، ممنوعیت وابستگی حلقوی و «تأیید نهایی فقط از صفحه بررسی مدیر با شش کنترل» محافظت می‌شود؛ ذخیره با شماره نسخهٔ ناسازگار رد می‌گردد.

**مرکز اتصال:** هر پرونده بانک (مکاتبه، رویداد، مصوبه، سند، کارشناسی، فرآیند، نشست شورا، مأموریت) با هر پرونده دیگر قابل اتصال است؛ از دل اتصال‌ها مأموریت ارجاعی ساخته می‌شود و کارتابل مشترک با فیلتر مسئول، گردش وضعیت را مدیریت می‌کند. تاریخ‌های شمسی موعد مصوبات به‌صورت خودکار به میلادی تبدیل می‌شوند (الگوریتم jalaali).

## خلاصه API

### بانک مجازی (`/disk/*`)
| متد و مسیر | توضیح |
| --- | --- |
| `GET /disk/status` | وضعیت بانک و تعداد پرونده‌ها |
| `GET/POST /disk/state` | دفتر مدیر (ذخیره با کنترل نسخه + guard12) |
| `GET/POST /disk/hub` | تنظیمات پوسته |
| `GET /disk/records` · `POST /disk/commit` | پرونده‌ها و تغییرات دسته‌ای (+ پیوست و اتصال خودکار) |
| `GET/POST /disk/expert` | کارپوشه‌ها با کنترل نسخه مستقل |
| `GET/POST /disk/plugins` | افزونه‌ها |
| `GET /disk/integration` · `POST /disk/integration` | کاتالوگ مرکز اتصال و عملیات link/unlink/create/update |
| `GET /disk/file` | پیوست باینری |
| `GET /disk/export` | خروجی کامل سند بانک (BORNA-HTML-1) |

### مدیریت فرآیند (`/api/v1/*`)
| متد و مسیر | توضیح |
| --- | --- |
| `GET/POST /api/v1/processes` | فهرست و ایجاد فرآیند |
| `POST /api/v1/processes/{id}/sources` | بارگذاری منبع (فایل) |
| `PATCH /api/v1/processes/{id}/transcript` | ویرایش/تأیید متن |
| `POST /api/v1/processes/{id}/extract` | استخراج ساختارمند فعالیت، پرسش‌های مسدودکننده، KPI و یافته‌ها |
| `POST /api/v1/processes/{id}/answers` | ثبت پاسخ پرسش‌ها |
| `PATCH /api/v1/processes/{id}/passport` | شناسنامه فرآیند (قفل روی نسخه منتشرشده) |
| `POST /api/v1/processes/{id}/publish` | تصمیم بررسی: انتشار یا برگشت |
| `GET /api/v1/processes/{id}/exports/bpmn` | خروجی BPMN ۲.۰ |
| `GET /api/v1/audit` | ردپای ممیزی |

## ساختار مخزن

```
borna/
├── backend/
│   ├── app/
│   │   ├── main.py            FastAPI: صفحات + /disk/* + /api/v1/* + مونت /shell
│   │   ├── bank.py            بانک داده مجازی (پورت BornaAPI + guard12 + تقویم)
│   │   ├── models.py          مدل‌های SQLAlchemy
│   │   ├── database.py        اتصال DB (Postgres/SQLite با تشخیص خودکار)
│   │   └── embedded/          صفحات کامل برنا (پوسته، مدیر، سوئیت، کارپوشه‌ها)
│   ├── requirements.txt       وابستگی کامل (شامل درایور Postgres برای داکر)
│   ├── requirements-deploy.txt وابستگی استقرار ویندوز (بدون Postgres، با SQLite)
│   └── Dockerfile
├── frontend/
│   ├── src/App.jsx            پوسته راهبر React (زبانه‌ها)
│   ├── dist/                  خروجی build (کامیت‌شده؛ برای استقرار بدون Node)
│   ├── vite.config.js
│   └── Dockerfile
├── deploy/
│   └── run.ps1                اجراکننده پایدار بک‌اند در ویندوز (بوت/بازراه‌اندازی خودکار)
├── deploy-borna.ps1           استقرار خودکار روی Windows Server بدون داکر
├── docker-compose.yml         postgres + redis + backend + frontend
├── start.sh / start.bat       اجرای محلی بک‌اند
└── README.md
```

## نکات

- متغیر `DATABASE_URL` پشتیبانی‌نشده به‌طور خودکار به SQLite محلی برمی‌گردد و دلیل آن گزارش می‌شود.
- پیوست‌های بارگذاری‌شده در پوشه `backend/storage/` نگه‌داری می‌شوند (در داکر: حجم `/app/storage`).
- `JWT_SECRET` در compose مقدار توسعه دارد؛ در استقرار واقعی تغییر دهید.
- پل هوش مصنوعی (`/madar-api`) عمداً آفلاین است و پاسخ شفاف برمی‌گرداند؛ سرویس مدل در نسخه‌های بعدی اضافه می‌شود.
- بانک داده و پیوست‌ها در گیت کامیت نمی‌شوند (`.gitignore`).
