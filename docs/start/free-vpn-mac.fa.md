---
layout: guide
lang: fa
title: "VPN رایگان برای Mac بدون ثبت‌نام"
description: "از Proxy Workbench روی macOS (Apple Silicon و Intel) بدون حساب کاربری و تبلیغات، همراه با Safari و حالت کل Mac استفاده کنید."
entrance: open
order: 62
---

# VPN رایگان برای Mac بدون ثبت‌نام

[English](free-vpn-mac.md)

Proxy Workbench یک VPN رایگان و متن‌باز برای macOS (Apple Silicon و Intel) بدون حساب کاربری، بدون تبلیغات و بدون ثبت‌نام است. به‌صورت پیش‌فرض پروکسی سیستم macOS را تنظیم می‌کند تا Safari و مرورگرهای دیگر فوراً کار کنند و هنگام قطع اتصال، تنظیماتتان را برمی‌گرداند.

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.fa.html">بارگیری Proxy Workbench</a></p>

برنامهٔ رایانه هنوز به زبان فارسی در دسترس نیست و انگلیسی را نشان می‌دهد. بنابراین نام دکمه‌های آن اینجا به انگلیسی و معنایشان داخل پرانتز آمده است.

## چطور در Mac وصل شویم

1. فایل `.dmg` مناسب Mac خودتان را از [صفحهٔ بارگیری](https://proxyworkbench.com/download.fa.html) دریافت کنید (یا از راه Terminal نصب کنید: `curl -fsSL https://proxyworkbench.com/install.sh | sh`) و ابتدا مقدار کنترلی SHA-256 آن را بررسی کنید.
2. تصویر دیسک را باز کنید و Proxy Workbench را به پوشهٔ **Applications** بکشید.
3. برنامه را اجرا کنید. اگر macOS گفت نتوانست برنامه را تأیید کند، روی **Done** بزنید، مسیر **System Settings → Privacy & Security → Security** را باز کنید و **Open Anyway** را بزنید ([جزئیات](../program/download-warnings.md#if-your-system-warns-about-a-download)).
4. از سمت چپ **Internet** (اینترنت) را انتخاب کنید و **Connect** (اتصال) را بزنید. اگر سیستم برای تغییر تنظیمات پروکسی گذرواژهٔ مدیر macOS را خواست، آن را تأیید کنید.
5. منتظر **You are connected** (وصل هستید) یا **On, without a server** (روشن، بدون سرور) بمانید. از داخل برنامه یا از نماد نوار منوی کنار ساعت قطع کنید.

سرورهای رایگان را غریبه‌ها اداره می‌کنند: بانک اینترنتی، گذرواژه‌ها یا مدارک کاری را از راه آن‌ها باز نکنید ([چقدر امن است؟](is-it-safe.fa.md)). برای برنامه‌هایی که پروکسی سیستم را نادیده می‌گیرند، [**Entire computer** (کل رایانه)](whole-computer.fa.md) را روشن کنید.

## چرا macOS می‌گوید نتوانست برنامه را تأیید کند؟

نسخهٔ Mac هنوز امضای پولی Apple Developer ندارد، بنابراین Gatekeeper حتی برای فایل‌های واقعی هشدار می‌دهد. این پیام به معنی پیدا شدن بدافزار نیست. پیش از زدن **Open Anyway**، مقدار کنترلی SHA-256 را در صفحهٔ بارگیری بررسی کنید.

## آیا با Safari کار می‌کند؟

بله. در حالت پیش‌فرض **Browser and most programs** (مرورگر و بیشتر برنامه‌ها)، Proxy Workbench تنظیمات پروکسی HTTP و HTTPS در macOS را به‌روز می‌کند، پس Safari بدون هیچ افزونهٔ مرورگری از این اتصال استفاده می‌کند ([راهنمای Safari در Mac](safari-mac.fa.md)).

## آیا می‌توانم در Mac برنامه‌های تکی را برای VPN انتخاب کنم؟

نه. macOS به‌طور قابل‌اعتماد به برنامه نمی‌گوید کدام برنامه یک اتصال را باز کرده است، بنابراین فهرست تک‌تک برنامه‌ها در Mac پنهان است. به‌جایش از **Everything except** (همه‌چیز به‌جز) یا **Only sites from my list** (فقط سایت‌های فهرست من) در **Choose which sites go through the connection** (انتخاب اینکه کدام سایت‌ها از اتصال بگذرند) استفاده کنید ([جزئیات](whole-computer.fa.md#فقط-بعضی-سایتها)).

## اگر کار نکرد

- **Safari هنوز کشور قبلی شما را نشان می‌دهد.** iCloud Private Relay را در تنظیمات macOS متوقف کنید یا [**Entire computer** (کل رایانه)](whole-computer.fa.md) را روشن کنید ([راهنمای Safari](safari-mac.fa.md)).
- **دکمهٔ Open Anyway دیده نمی‌شود.** اول برنامه را یک بار اجرا کنید تا macOS این تلاش را ثبت کند؛ دکمه حدود یک ساعت نشان داده می‌شود.
- **دکمهٔ Done وجود ندارد.** macOS 14 یا قدیمی‌تر دارید. **Cancel** را بزنید، در پوشهٔ **Applications** کلید Control را نگه دارید و روی برنامه کلیک کنید، **Open** و سپس دوباره **Open** را انتخاب کنید.
- **یک VPN دیگر فعال است.** اول آن VPN را قطع کنید یا [وصل است، اما چیزی باز نمی‌شود](connected-but-nothing-opens.fa.md) را ببینید.
- **پس از خرابی برنامه اینترنت قطع شد.** Proxy Workbench را دوباره باز کنید تا تنظیمات پروکسی را برگرداند، یا [درست کردن اینترنت پس از VPN](fix-internet.fa.md) را دنبال کنید.

چیزی کار نمی‌کند؟ از یک هوش مصنوعی بپرسید یا در [Telegram](https://t.me/david1799) یا [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) برای پروژه بنویسید.
