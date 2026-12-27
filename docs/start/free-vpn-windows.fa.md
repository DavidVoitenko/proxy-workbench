---
layout: guide
lang: fa
title: "فیلترشکن و VPN رایگان برای Windows بدون ثبت‌نام"
description: "Proxy Workbench را روی Windows 10 یا 11 بدون حساب کاربری و تبلیغات نصب کنید، فایل را بررسی کنید و با یک دکمه وصل شوید."
entrance: open
order: 61
---

# فیلترشکن و VPN رایگان برای Windows بدون ثبت‌نام

[English](free-vpn-windows.md)

Proxy Workbench یک VPN رایگان و متن‌باز برای Windows 10 و 11 (۶۴ بیتی) بدون حساب کاربری، بدون تبلیغات و بدون مدارک است. **Connect** (اتصال) را بزنید تا برنامه دنبال سرور یا پروکسی فعال بگردد و تنظیمات مرورگرتان را قابل بازگشت نگه دارد.

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.fa.html">بارگیری Proxy Workbench</a></p>

برنامهٔ رایانه هنوز به زبان فارسی در دسترس نیست و انگلیسی را نشان می‌دهد. بنابراین نام دکمه‌های آن اینجا به انگلیسی و معنایشان داخل پرانتز آمده است.

## چطور در Windows وصل شویم

1. نصب‌کنندهٔ Windows (یا نسخهٔ قابل حمل) را از [صفحهٔ بارگیری](https://proxyworkbench.com/download.fa.html) دریافت کنید و پیش از باز کردن، مقدار کنترلی SHA-256 آن را مقایسه کنید. می‌توانید از PowerShell هم استفاده کنید: `irm https://proxyworkbench.com/install.ps1 | iex` ([جزئیات نصب با یک دستور](connect.fa.md#one-command)).
2. فایل را اجرا کنید. اگر Windows پیام «Windows protected your PC» نشان داد، **More info** و سپس **Run anyway** را بزنید ([چرا هشدار می‌دهد](../program/download-warnings.md#if-your-system-warns-about-a-download)).
3. Proxy Workbench را باز کنید، از سمت چپ **Internet** (اینترنت) را انتخاب کنید و **Connect** (اتصال) را بزنید.
4. توضیح نخستین اجرا دربارهٔ سرورهای رایگان را بخوانید: غریبه‌ها آن‌ها را اداره می‌کنند و می‌بینند چه سایت‌هایی را باز می‌کنید. **Got it, connect** (متوجه شدم، وصل شوید) را بزنید یا برای رد شدن از آن‌ها **Only without other people’s servers** (فقط بدون سرورهای دیگران) را بزنید.
5. منتظر **You are connected** (وصل هستید) یا **On, without a server** (روشن، بدون سرور) بمانید. برای برنامه‌های بیرون از مرورگر، [**Entire computer** (کل رایانه)](whole-computer.fa.md) را روشن کنید. وقتی کارتان تمام شد **Disconnect** (قطع اتصال) را بزنید.

سرورهای رایگان متعلق به غریبه‌ها هستند: برای صفحه‌های عمومی و ویدیو خوب‌اند، اما نه برای گذرواژه، بانک یا مدارک کاری ([چقدر امن است؟](is-it-safe.fa.md)). کد منبع تحت مجوز AGPL-3.0-only باز است.

## چرا Windows SmartScreen دربارهٔ نصب‌کننده هشدار می‌دهد؟

نسخهٔ Windows هنوز امضای پولی ناشر ندارد، بنابراین SmartScreen حتی برای فایل اصلی «Unknown publisher» نشان می‌دهد. اول مقدار کنترلی SHA-256 را در صفحهٔ بارگیری بررسی کنید و هرگز Smart App Control یا هشدارهای آنتی‌ویروس را خاموش نکنید.

## آیا روی Windows 7 یا همراه با Smart App Control کار می‌کند؟

Proxy Workbench روی Windows 7 اجرا نمی‌شود. یک رایانهٔ قدیمی‌تر می‌تواند اتصال را از رایانهٔ جدیدتری در همان شبکهٔ خانه بگیرد ([راهنمای Windows 7](windows-7.fa.md)). Smart App Control برنامه‌های بدون امضا را مسدود می‌کند؛ پس آن را روشن نگه دارید و از رایانهٔ دیگر یا [گوشی Android](phone-android.fa.md) استفاده کنید.

## آیا می‌توانم فقط یک برنامهٔ Windows را از راه VPN بفرستم؟

بله. زیر **All ways and settings** (همهٔ روش‌ها و تنظیمات) ← **Choose which sites go through the connection** (انتخاب اینکه کدام سایت‌ها از اتصال بگذرند) ← **Programs** (برنامه‌ها)، گزینهٔ **Only these programs through the VPN** (فقط این برنامه‌ها از طریق VPN) را انتخاب کنید، برنامه را اضافه کنید و **Whole computer, every program (VPN)** (کل رایانه، همهٔ برنامه‌ها (VPN)) را روشن کنید ([جزئیات](one-program.fa.md)).

## اگر کار نکرد

- **آنتی‌ویروس فایل `mihomo-` را حذف می‌کند.** آن ابزار کمکی متن‌باز شبکه است که همراه برنامه می‌آید. به‌جای خاموش کردن آنتی‌ویروس، [مراحل دقیق](../program/download-warnings.md#the-antivirus-removes-only-the-network-component) را دنبال کنید.
- **فقط مرورگر از VPN استفاده می‌کند.** [**Entire computer** (کل رایانه)](whole-computer.fa.md) را روشن کنید و پنجرهٔ اجازهٔ Windows را تأیید کنید.
- **پس از خرابی برنامه اینترنت قطع شد.** Proxy Workbench را دوباره باز کنید تا تنظیمات پروکسی را برگرداند، یا [درست کردن اینترنت پس از VPN](fix-internet.fa.md) را بخوانید.

چیزی کار نمی‌کند؟ از یک هوش مصنوعی بپرسید یا در [Telegram](https://t.me/david1799) یا [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) برای پروژه بنویسید.
