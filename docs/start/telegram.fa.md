---
layout: guide
lang: fa
title: "برگرداندن Telegram"
description: "پیام‌های Telegram را بدون سرور و بدون حساب کاربری تا وقتی برنامه اجراست روشن کنید."
entrance: open
order: 7
---

# برگرداندن Telegram

[English](telegram.md)

در رایانه هیچ سروری لازم ندارید. برنامه یک وب‌پروکسی محلی روی `127.0.0.1` (MTProto/SOCKS5) راه‌اندازی می‌کند و Telegram را درون TLS WebSocket به درگاه رسمی وب (`web.telegram.org`، [پروتکل‌های انتقال MTProto در Telegram](https://core.telegram.org/mtproto/mtproto-transports)) می‌برد، بدون سرور افراد دیگر. وقتی دور زدن بدون سرور فعال باشد، درگاه وب از راه آن می‌گذرد و اگر نشانی‌های وب هنگام روشن بودن VPN کار نکنند، به VPN فعال برمی‌گردد. ارائه‌دهندهٔ اینترنتتان می‌تواند آن نشانی را ببیند. Telegram پیام‌هایتان را مثل همیشه خودش رمزگذاری می‌کند. این روش برای پیام‌هاست. برای تماس‌ها، [با یک دکمه وصل شوید](connect.fa.md) و [**Entire computer** (کل رایانه)](whole-computer.fa.md) را روشن کنید. به‌جای آن به یک پروکسی SOCKS5 بررسی‌شده نیاز دارید؟ [پروکسی‌های رایگان و فعال برای Telegram](free-telegram-proxy.fa.md) را ببینید.

**دکمه‌ای که لازم دارید: Turn on for Telegram (روشن کردن برای Telegram)**

برنامهٔ رایانه هنوز به زبان فارسی در دسترس نیست و انگلیسی را نشان می‌دهد. بنابراین نام دکمه‌های آن اینجا به انگلیسی و معنایشان داخل پرانتز آمده است.

## در رایانه

1. Proxy Workbench را باز کنید و از سمت چپ **Internet** (اینترنت) را انتخاب کنید. هنوز برنامه را ندارید؟ [آن را بارگیری کنید](https://proxyworkbench.com/download.fa.html) و [با خیال راحت بازش کنید](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. **All ways and settings** (همهٔ روش‌ها و تنظیمات)، سپس **Free ways: without a server, Telegram** (راه‌های رایگان: بدون سرور، Telegram) و **Telegram** را بزنید.
3. **Turn on for Telegram** (روشن کردن برای Telegram) را بزنید. وقتی دکمه به **Open in Telegram** (باز کردن در Telegram) تغییر کرد، دوباره آن را بزنید.
4. Telegram پنجرهٔ کوچکی دربارهٔ سرور پروکسی با نشانی `127.0.0.1` نشان می‌دهد. آن رایانهٔ خودتان است. **Connect Proxy** را بزنید.
5. پس از چند ثانیه گفتگوهایتان شروع به به‌روزرسانی می‌کنند.

<img src="../assets/screenshots/open/telegram-on.webp" alt="Telegram روشن است، با دکمهٔ Open in Telegram" width="440">

**یک نکته.** Proxy Workbench هرگز کد یا گذرواژهٔ حساب Telegram شما را نمی‌خواهد.

تا وقتی از Telegram استفاده می‌کنید، برنامه را باز نگه دارید. می‌توانید صفحهٔ آن را در مرورگر ببندید: تا وقتی از برنامه خارج نشوید کار می‌کند (در Mac در منوی کنار ساعت، در Windows با **Quit Proxy Workbench** (خروج از Proxy Workbench) در منوی شروع). پس از هر بار اجرای برنامه، آن را اینجا یک بار دیگر روشن کنید. این فقط برای Telegram روی همین رایانه است.

## در گوشی Android

1. [Workbench VPN](phone-android.fa.md) را باز کنید و روی **اتصال** بزنید.
2. منتظر **وصل شد** بمانید و به خط پایین آن نگاه کنید. نام یک کشور را نوشته؟ پس Telegram از راه سرور می‌رود. بازش کنید.
3. خط می‌گوید **بدون سرور**؟ ممکن است سایت‌های دیگر باز شوند، اما Telegram بسته بماند. روی **کشورها** بزنید، کشوری انتخاب کنید و دوباره وصل شوید: حالا برنامه فقط از سرورها استفاده می‌کند.

در iPhone یکی از [این سه روش](phone-iphone.fa.md) را به کار ببرید.

## وقتی دیگر نیازی ندارید

در Telegram، مسیر **Settings → Advanced → Connection type** را باز کنید و **Disable proxy** را انتخاب کنید. اگر Proxy Workbench را پاک کنید و این مرحله را فراموش کنید، Telegram همچنان دنبالش می‌گردد و وصل نمی‌شود.

## اگر کار نکرد

- **Telegram مدام در حال اتصال می‌ماند.** در برنامه **Turn off** (خاموش کردن) و سپس دوباره **Turn on for Telegram** (روشن کردن برای Telegram) و **Open in Telegram** (باز کردن در Telegram) را بزنید.
- **پس از بستن برنامه یا راه‌اندازی دوبارهٔ رایانه، Telegram از کار افتاد.** برنامه را اجرا کنید، همان صفحه را باز کنید و دوباره **Turn on for Telegram** (روشن کردن برای Telegram) را بزنید. Telegram خودش دوباره وصل می‌شود. یا پروکسی را همان‌طور که بالاتر گفته شد خاموش کنید.
- **هیچ‌چیز کمک نمی‌کند.** ممکن است شبکهٔ شما وب‌سایت Telegram را هم مسدود کند. در این صورت [با یک دکمه وصل شوید](connect.fa.md).

چیزی کار نمی‌کند؟ از یک هوش مصنوعی بپرسید یا در [Telegram](https://t.me/david1799) یا [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) برای پروژه بنویسید.
