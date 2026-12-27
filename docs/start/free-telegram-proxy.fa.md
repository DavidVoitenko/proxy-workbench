---
layout: guide
lang: fa
title: "پروکسی رایگان و سالم برای Telegram"
description: "Telegram را با پل محلی بدون سرورهای غریبه‌ها، پروکسی‌های رایگان SOCKS5 بررسی‌شده در هر ۳ ساعت، یا VPN تک‌دکمه‌ای راه‌اندازی کنید."
entrance: open
order: 7.5
---

# پروکسی رایگان و سالم برای Telegram

[English](free-telegram-proxy.md)

در Proxy Workbench سه راه دارید: پل محلی در رایانه بدون سرور شخص ثالث، پروکسی‌های رایگان SOCKS5 بررسی‌شده از [صفحهٔ سرورها](https://proxyworkbench.com/servers.fa.html#links-proxies) یا داخل برنامه، و VPN کامل تک‌دکمه‌ای.

**دکمهٔ موردنیاز: Turn on for Telegram (روشن کردن برای Telegram)**

## 1. پل محلی در رایانه (بدون سرور شخص ثالث)

بهترین راه برای پیام‌دادن در رایانه بدون عبور ترافیک از سرور غریبه‌ها:

برنامهٔ رایانه هنوز به زبان فارسی در دسترس نیست و انگلیسی را نشان می‌دهد. بنابراین نام دکمه‌های آن اینجا به انگلیسی و معنایشان داخل پرانتز آمده است.

1. Proxy Workbench را باز کنید و **Internet** (اینترنت) را انتخاب کنید.
2. مسیر **All ways and settings → Free ways: without a server, Telegram → Telegram** (همهٔ روش‌ها و تنظیمات ← روش‌های رایگان: بدون سرور، Telegram ← Telegram) را باز کنید.
3. **Turn on for Telegram** (روشن کردن برای Telegram) و سپس **Open in Telegram** (باز کردن در Telegram) را بزنید.
4. در Telegram دکمهٔ **Connect Proxy** (`127.0.0.1`) را بزنید. تا وقتی چت می‌کنید Proxy Workbench را باز نگه دارید.

مراحل کامل و روش خاموش‌کردن بعدی: [برگرداندن Telegram](telegram.fa.md).

## 2. پروکسی‌های رایگان SOCKS5 بررسی‌شده

- **از صفحهٔ زنده:** [servers.fa.html](https://proxyworkbench.com/servers.fa.html#links-proxies) را باز کنید و `proxies/socks5.txt` را کپی کنید (هر ۳ ساعت با بررسی‌های GitHub به‌روز می‌شود؛ اگر GitHub باز نمی‌شود از پیوند **آینه** استفاده کنید). یک نشانی را در تنظیمات پروکسی Telegram جای‌گذاری کنید.
- **در برنامهٔ رایانه:** مسیر **Check → More settings** (بررسی ← تنظیمات بیشتر) را انتخاب کنید، زیر **What do you need?** (به چه چیزی نیاز دارید؟) گزینهٔ **Telegram web page** (صفحهٔ وب Telegram) را برگزینید و **Find** (پیدا کردن) را بزنید. برای فهرست نشانی‌های فعال **Copy** (کپی) را بزنید، یا **Gateway** (دروازه) (`127.0.0.1:8899`) را روشن کنید و **Open in Telegram Desktop** (باز کردن در Telegram Desktop) را بزنید. راهنماهای [پیدا کردن پروکسی‌های رایگان](find-free-proxies.fa.md) و [یک نشانی برای برنامهٔ من](one-address.fa.md) را ببینید.
- **در گوشی Android:** در **Workbench VPN**، مسیر **بیشتر → پروکسی‌های رایگان → پیدا کردن پروکسی** را باز کنید، روی **SOCKS5** فیلتر کنید، یک نشانی کپی کنید و آن را در تنظیمات پروکسی Telegram جای‌گذاری کنید.

## صادقانه دربارهٔ پروکسی‌های رایگان برای Telegram

- **تماس صوتی و تصویری:** بررسی **Telegram web page** (صفحهٔ وب Telegram) فقط صفحهٔ وب عمومی را می‌سنجد، نه تماس‌ها را. بیشتر پروکسی‌های رایگان SOCKS5 و دروازهٔ محلی از UDP پشتیبانی نمی‌کنند. برای تماس، با یک دکمه وصل شوید و گزینهٔ [**Entire computer** (کل رایانه)](whole-computer.fa.md) را روشن کنید (یا در Android از **Workbench VPN** با سروری که UDP را عبور می‌دهد استفاده کنید).
- **عمر کوتاه:** پروکسی‌های رایگان خیلی زود از کار می‌افتند. درست پیش از استفاده دوباره بررسی‌شان کنید.
- **امنیت:** افراد غریبه پروکسی‌های رایگان را اداره می‌کنند. Proxy Workbench هرگز کد ورود یا گذرواژهٔ Telegram شما را نمی‌خواهد ([پرسش‌های متداول Telegram](https://telegram.org/faq)). Telegram مثل همیشه پیام‌های شما را خودش رمزگذاری می‌کند.
- **پروکسی‌های خودتان:** اگر فهرست SOCKS5 یا MTProto خودتان را دارید، راهنمای [انتقال تنظیمات شخصی SOCKS5 و MTProto](../gateway/telegram-profile.md) را ببینید.

چیزی کار نمی‌کند؟ از یک هوش مصنوعی بپرسید یا در [Telegram](https://t.me/david1799) یا [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) به پروژه پیام بدهید.
