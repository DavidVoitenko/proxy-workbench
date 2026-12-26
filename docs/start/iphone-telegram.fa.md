---
layout: guide
lang: fa
title: "VPN رایگان در iPhone از راه Telegram Mini App"
description: "صفحهٔ یک‌ضربهٔ iPhone ما چطور در Safari و داخل Telegram کار می‌کند، چرا Safari پیش از برنامهٔ VPN باز می‌شود و اگر Telegram مسدود باشد چه‌کار کنید."
entrance: open
order: 14.8
---

# VPN رایگان در iPhone از راه Telegram Mini App

[English](iphone-telegram.md)

Telegram به‌تنهایی نمی‌تواند روی iPhone یک VPN را روشن کند: Apple این کار را فقط برای برنامه‌های نصب‌شده مجاز می‌داند. یک Telegram Mini App حتی نمی‌تواند برنامهٔ دیگری را مستقیم باز کند، چون Telegram فقط به آن اجازه می‌دهد پیوندهای معمولی `http` و `https` را باز کند.

[صفحهٔ VPN در iPhone](https://proxyworkbench.com/iphone.fa.html) ما هم مستقیم در Safari و هم به‌عنوان Telegram Mini App بدون نیاز به سرور یا بک‌اند ربات کار می‌کند.

## چطور وصل شوید

1. [صفحهٔ VPN در iPhone](https://proxyworkbench.com/iphone.fa.html) را باز کنید (یا پس از انتشار، آن را از ربات پروژه داخل Telegram باز کنید).
2. **Karing**، **Hiddify** یا **Happ** را انتخاب کنید و اگر هنوز ندارید، آن را از App Store نصب کنید.
3. یک کشور انتخاب کنید (بهتر است کشور خودتان نباشد) یا **All countries** (همهٔ کشورها) را نگه دارید.
4. روی **Add to Karing** (افزودن به Karing، یا برنامهٔ انتخابی‌تان) بزنید.
   - در **Safari**، مرورگر بلافاصله می‌پرسد که برنامه را باز کند.
   - در **Telegram**، ابتدا Safari با یک دکمه باز می‌شود. آنجا **Open** را بزنید و سپس پیام تأیید را قبول کنید.
5. افزودن اشتراک را در برنامه تأیید کنید و دکمهٔ اتصال را بزنید. بار اول، iPhone اجازهٔ پیکربندی VPN را می‌خواهد: **Allow** را بزنید و رمز عبور (passcode) خود را وارد کنید.

برای تصویرهای گام‌به‌گام و عیب‌یابی هر برنامه، [VPN رایگان در iPhone بدون رایانه](iphone-without-computer.fa.md)، [جدول پنج برنامهٔ رایگان](iphone-apps.fa.md) و [انتخاب‌گر روش iPhone](iphone.fa.md) را ببینید.

## امنیت و حریم خصوصی

- غریبه‌ها سرورهای رایگان را اداره می‌کنند و می‌بینند کدام سایت‌ها را باز می‌کنید. از راه آن‌ها گذرواژه وارد نکنید و بانک خود را باز نکنید.
- **این برنامه‌ها را افراد دیگر می‌سازند.** نام سازنده را در App Store بررسی کنید (Supernova Nebula LLC برای Karing، Holistic Resilience برای Hiddify، Flyfrog LLC برای Happ).
- **هیچ چیزی از Telegram خوانده نمی‌شود.** صفحهٔ ما هیچ اسکریپت خارجی از `telegram.org` بارگیری نمی‌کند. وقتی داخل Telegram باز می‌شود، بلافاصله داده‌های راه‌اندازی Telegram (نام، شناسهٔ حساب و زبان) را از نشانی صفحه حذف می‌کند، هیچ‌وقت آن‌ها را نمی‌خواند و هیچ چیزی برای پروژه نمی‌فرستد. GitHub هنگام بارگیری صفحه و فهرست سرورها نشانی IP شما را مثل هر وب‌سایت دیگری می‌بیند.

## Telegram باز نمی‌شود؟

وقتی خود Telegram مسدود باشد، Mini App بارگیری نمی‌شود. [صفحهٔ VPN در iPhone](https://proxyworkbench.com/iphone.fa.html) را مستقیم در Safari باز کنید، یا برای پروکسی‌های رایگان SOCKS5 و پل محلی رایانه، [پروکسی رایگان و فعال برای Telegram](free-telegram-proxy.fa.md) را ببینید.

چیزی کار نمی‌کند؟ از یک هوش مصنوعی بپرسید یا در [Telegram](https://t.me/david1799) یا [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) برای پروژه بنویسید.
