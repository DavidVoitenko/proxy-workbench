---
layout: guide
lang: fa
title: "مدیریت Proxy Workbench از ترمینال"
description: "بدون باز کردن پنجرهٔ برنامه وصل شوید، وضعیت و سایت‌ها را بررسی کنید و اتصال را قطع کنید."
entrance: expert
order: 35
---

# مدیریت Proxy Workbench از ترمینال

[English](terminal-control.md)

می‌خواهید بدون باز کردن پنجرهٔ برنامه، از ترمینال وصل شوید، باز شدن یک سایت را بررسی کنید و قطع شوید، یا اتصالی را که از قبل در حال اجراست کنترل کنید.

با بستهٔ Python فرمان `proxy-workbench` است. با نصب‌کنندهٔ Windows فرمان `proxy-workbench-cli` است.

1. اگر بخش اتصال هنوز نصب نیست، یک بار آن را نصب کنید: `proxy-workbench unblock install`. اگر بارگیری مسدود است، یک آرشیو ذخیره‌شدهٔ Mihomo یا فایل `.pwopen` را با `--file FILE` بدهید.
2. اختیاری: کلید یا پروکسی خودتان را با `proxy-workbench unblock add` (خط را جای‌گذاری کنید و Ctrl+D بزنید) یا `proxy-workbench unblock add --file FILE` ذخیره کنید. برای حالت خودکار این گام را رد کنید.
3. وصل شوید و این ترمینال را باز نگه دارید:

   ```sh
   proxy-workbench unblock up --auto --system-proxy
   ```

   برای اجازه دادن به سرورهای عمومی بدون پرسش `--agree` را اضافه کنید، یا فقط برای کلیدهای خودتان `--own` را بزنید. برای داشتن فقط یک پروکسی محلی `127.0.0.1:PORT` (HTTP و SOCKS5)، گزینهٔ `--system-proxy` را حذف کنید. برای قطع خودکار پس از پنج دقیقه `--try-minutes 5` را اضافه کنید.
4. در ترمینال دوم، وضعیت و سایت‌ها را بررسی کنید:

   ```sh
   proxy-workbench unblock status
   proxy-workbench unblock check example.com
   ```

   بدون نام سایت، `check` سرویس‌های هوش مصنوعی را می‌آزماید.
5. با زدن `Ctrl+C` در ترمینال اول یا اجرای `proxy-workbench unblock down` از ترمینال دیگر اتصال را قطع کنید.
6. برای اسکریپت‌ها، گزینهٔ `--json` را به `up`، `status`، `check` یا `down` اضافه کنید.

## اگر کار نکرد

- **بخش اتصال نیست (`core_missing`).** ابتدا `proxy-workbench unblock install` را اجرا کنید یا `--archive FILE` را به `up` بدهید.
- **هیچ کلیدی ذخیره نشده است.** `proxy-workbench unblock add` را اجرا کنید یا `--auto --agree` را به `up` بدهید.
- **ترمینال دیگر اتصال را نمی‌بیند.** به هر دو فرمان همان مسیر `--data FOLDER` را بدهید.
- **پس از از کار افتادن برنامه تنظیمات شبکه تغییرکرده مانده است.** `proxy-workbench unblock recover` را اجرا کنید.
- **گزینه‌های بیشتر.** [همه‌چیز دربارهٔ اتصال](../vpn/connection-control.md) و [سرور Linux بدون صفحه‌نمایش](../vpn/linux-server.md) را ببینید.

چیزی کار نمی‌کند؟ از یک هوش مصنوعی بپرسید یا در [Telegram](https://t.me/david1799) یا [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) برای پروژه بنویسید.
