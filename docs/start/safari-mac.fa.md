---
layout: guide
lang: fa
title: "استفاده از Safari در Mac از راه Proxy Workbench"
description: "Safari را با تنظیمات پروکسی سیستم macOS و بدون افزونهٔ مرورگر از راه Proxy Workbench عبور دهید."
entrance: open
order: 41
---

# استفاده از Safari در Mac از راه Proxy Workbench

[English](safari-mac.md)

در Mac با Safari وب‌گردی می‌کنید و می‌خواهید ترافیک آن از راه Proxy Workbench بگذرد، چون افزونهٔ مرورگر ما به‌جای Safari در Chrome و Firefox کار می‌کند.

برنامهٔ رایانه هنوز به زبان فارسی در دسترس نیست و انگلیسی را نشان می‌دهد. بنابراین نام دکمه‌های آن اینجا به انگلیسی و معنایشان داخل پرانتز آمده است.

1. Proxy Workbench را در Mac باز کنید، از سمت چپ **Internet** (اینترنت) را انتخاب کنید و **Connect** (اتصال) را بزنید.
2. منتظر **You are connected** (وصل هستید) یا **On, without a server** (روشن، بدون سرور) بمانید. در حالت پیش‌فرض **Browser and most programs** (مرورگر و بیشتر برنامه‌ها)، Proxy Workbench پروکسی HTTP و HTTPS را در macOS روی سرویس شبکهٔ فعال تنظیم می‌کند و Safari به‌طور خودکار از آن استفاده می‌کند ([تنظیمات پروکسی Apple](https://support.apple.com/guide/mac-help/mchlp2591/mac)).
3. اگر macOS برای تغییر تنظیمات پروکسی شبکه گذرواژهٔ مدیر را خواست، آن را در پنجرهٔ سیستم تأیید کنید.
4. Safari را باز کنید و ببینید سایت‌ها چه نشانی‌ای را می‌بینند ([بررسی سرعت و نشانی](check-connection.fa.md)). وقتی برنامه **On, without a server** (روشن، بدون سرور) را نشان می‌دهد، سایت‌ها همچنان نشانی خودتان را می‌بینند.
5. وقتی کارتان تمام شد، **Disconnect** (قطع اتصال) را در برنامه یا در نوار منوی Mac کنار ساعت بزنید. Proxy Workbench تنظیمات قبلی پروکسی macOS را برمی‌گرداند.

با سرورهای رایگان افراد ناشناس گذرواژه وارد نکنید و به بانک وارد نشوید ([چقدر امن است؟](is-it-safe.fa.md)).

## اگر کار نکرد

- **Safari پروکسی را نادیده می‌گیرد یا کشور قبلی شما را نشان می‌دهد.** [iCloud Private Relay](https://support.apple.com/en-us/102602) را در **System Settings → Apple Account → iCloud → Private Relay** بررسی و هنگام استفاده از Proxy Workbench متوقف کنید، یا [**Entire computer** (کل رایانه)](whole-computer.fa.md) را روشن کنید.
- **می‌خواهید ببینید macOS چه تنظیمی اعمال کرده است.** در Safari مسیر **Safari → Settings → Advanced → Proxies → Change Settings** را باز کنید ([Apple](https://support.apple.com/guide/mac-help/mchlp2591/mac)).
- **یک VPN دیگر از قبل روشن است.** آن را قطع کنید یا [نگه داشتن یک VPN دیگر هنگام وب‌گردی](../vpn/connection-control.md#keep-another-vpn-on-while-browsing) را دنبال کنید.
- **پس از از کار افتادن برنامه اینترنت قطع شد.** Proxy Workbench را دوباره باز کنید تا تنظیمات را برگرداند، یا [درست کردن اینترنت پس از VPN](fix-internet.fa.md) را ببینید.

چیزی کار نمی‌کند؟ از یک هوش مصنوعی بپرسید یا در [Telegram](https://t.me/david1799) یا [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) برای پروژه بنویسید.
