---
layout: guide
lang: fa
title: "Spotify از راه Proxy Workbench"
description: "آدرس پروکسی محلی را در Spotify روی رایانه وارد کنید یا Spotify را روی Android وصل کنید."
entrance: open
order: 25
---

# Spotify از راه Proxy Workbench

[English](spotify.md)

Spotify در شبکهٔ شما باز نمی‌شود، یا می‌خواهید فقط برنامهٔ دسکتاپ Spotify از Proxy Workbench استفاده کند.

برنامهٔ رایانه هنوز به زبان فارسی در دسترس نیست و انگلیسی را نشان می‌دهد. بنابراین نام دکمه‌های آن اینجا به انگلیسی و معنایشان داخل پرانتز آمده است.

## در رایانه

1. Proxy Workbench را باز کنید و از سمت چپ **Internet** (اینترنت) را انتخاب کنید. هنوز برنامه را ندارید؟ [آن را بارگیری کنید](https://proxyworkbench.com/download.fa.html) و [با خیال راحت بازش کنید](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. **All ways and settings** (همهٔ روش‌ها و تنظیمات) و سپس **Choose which sites go through the connection** (انتخاب سایت‌هایی که از اتصال عبور می‌کنند) را بزنید.
3. **Only programs that I set up myself** (فقط برنامه‌هایی که خودم تنظیم می‌کنم) را انتخاب کنید و **Save** (ذخیره) را بزنید (یا اگر برنامه‌های دیگر هم لازم دارند، حالت معمولی VPN را روشن بگذارید؛ ببینید [یک برنامه از راه VPN](one-program.fa.md)).
4. در صورت نیاز یک **Country** (کشور) انتخاب کنید. **Connect** (اتصال) را بزنید. برنامه‌های دیگر اتصال معمولی‌شان را نگه می‌دارند و ممکن است آدرس شما را نشان دهند.
5. **Details** (جزئیات) را باز کنید و **Local address** (آدرس محلی؛ یعنی `127.0.0.1` و شمارهٔ درگاه) را کپی کنید.
6. در برنامهٔ دسکتاپ Spotify، منوی پروفایل ← Settings را باز کنید، تا بخش Proxy settings پایین بروید، HTTP یا SOCKS5 را انتخاب کنید، `127.0.0.1` و همان درگاه را وارد کنید و Spotify را دوباره باز کنید.

## در گوشی Android

Spotify روی Android بخش پروکسی ندارد. [Workbench VPN](phone-android.fa.md) را باز کنید، از زیر **کشورها** یک کشور پشتیبانی‌شده انتخاب کنید و روی **اتصال** بزنید.

## قوانین Spotify چه می‌گویند

[بخش تشخیص سوءاستفادهٔ Spotify](https://support.spotify.com/us/article/abuse-detection/) می‌گوید که VPN یا پروکسی ممکن است باعث خطای محافظتی شود و از کاربران می‌خواهد آن‌ها را خاموش کنند. کشور حساب شما به جایی که ثبت‌نام کرده‌اید و روش پرداختتان گره خورده است ([تنظیمات کشور یا منطقه در Spotify](https://support.spotify.com/us/article/country-region-settings/)). گذرواژهٔ Spotify یا کارت بانکی‌تان را از راه سرورهای رایگان عمومی وارد نکنید ([چقدر امن است؟](is-it-safe.fa.md)).

## اگر کار نکرد

- Spotify می‌گوید نمی‌تواند درخواست را پردازش کند. **Another server** (سرور دیگر) را بزنید یا اگر آدرس مشترک علامت‌گذاری شده، [پروکسی خودتان](own-proxy.fa.md) را امتحان کنید.
- بخش Proxy وجود ندارد یا کار نمی‌کند. پروکسی Spotify را دوباره روی No Proxy یا Auto-detect بگذارید، سپس Proxy Workbench را به **Everything** (همه‌چیز) برگردانید و **Entire computer** (کل رایانه) را روشن کنید ([انتخاب کنید چه چیزی از VPN بگذرد](whole-computer.fa.md)).
- پس از بستن Proxy Workbench برنامهٔ Spotify از کار می‌افتد. وقتی برنامه اجرا نیست، تنظیمات پروکسی Spotify را دوباره روی Auto-detect یا No Proxy بگذارید.

چیزی کار نمی‌کند؟ از یک هوش مصنوعی بپرسید یا در [Telegram](https://t.me/david1799) یا [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) برای پروژه بنویسید.
