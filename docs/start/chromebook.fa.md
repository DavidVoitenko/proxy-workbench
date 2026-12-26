---
layout: guide
lang: fa
title: "VPN در Chromebook: پروکسی یا برنامهٔ Android"
description: "Chromebook را از راه پروکسی گوشی یا رایانه وصل کنید، یا در دستگاه شخصی Workbench VPN را با Linux و ADB نصب کنید."
entrance: open
order: 3.6
---

# VPN در Chromebook: پروکسی یا برنامهٔ Android

[English](chromebook.md)

می‌خواهید روی Chromebook یک VPN داشته باشید، اما ChromeOS فایل‌های `.apk` را مثل گوشی Android با یک ضربه نصب نمی‌کند.

## ساده‌ترین راه: پروکسی از گوشی یا رایانه

به Linux یا گزینه‌های برنامه‌نویس نیاز نیست ([تنظیمات Wi-Fi در ChromeOS](https://support.google.com/chromebook/answer/1047420)):

1. اشتراک‌گذاری را از یک [گوشی Android](share-from-phone.fa.md) یا یک [رایانه](tv-console-router.fa.md) روی همان Wi-Fi (نه شبکهٔ مهمان) شروع کنید.
2. در Chromebook، روی ساعت پایین سمت راست کلیک کنید → Settings → Network → Wi-Fi → نام شبکهٔ خودتان.
3. بخش Proxy را باز کنید، Manual proxy configuration را انتخاب کنید و Use the same proxy for all protocols را روشن کنید (یا اگر پیوند `/proxy.pac` داده شد، آن را بچسبانید).
4. **آدرس** و **درگاه** نمایش‌داده‌شده در گوشی Android یا رایانه را وارد کنید و نام کاربری و گذرواژه را خالی بگذارید.
5. یک سایت باز کنید و در گوشی Android یا رایانه روی **بله** بزنید.

وقتی کارتان تمام شد، Proxy را دوباره روی Direct internet connection بگذارید، وگرنه اینترنت Chromebook قطع می‌شود. فقط برنامه‌هایی که از پروکسی استفاده می‌کنند ترافیک خود را از آن می‌فرستند.

## نصب برنامهٔ Android با Linux و ADB

در یک Chromebook شخصی (غیرمدیریتی) که از [برنامه‌های Android](https://support.google.com/chromebook/answer/7021273) و [Linux](https://support.google.com/chromebook/answer/9145439) پشتیبانی می‌کند، می‌توانید Workbench VPN را از راه [اشکال‌زدایی ADB](https://chromeos.dev/en/android-environment/deploying-apps) نصب کنید:

پیش از فعال کردن ADB، از فایل‌های محلی نسخهٔ پشتیبان بگیرید. خاموش کردن آن در آینده ممکن است به بازنشانی کارخانه (Powerwash) نیاز داشته باشد.

1. Settings → Developers → Linux development environment را باز کنید و Turn on را بزنید.
2. زیر Linux development environment، بخش Develop Android apps را باز کنید و ADB debugging را روشن کنید. Chromebook دوباره راه‌اندازی می‌شود.
3. فایل `.apk` را از [صفحهٔ بارگیری](https://proxyworkbench.com/download.fa.html#android) بگیرید: برای Chromebook با پردازندهٔ Intel/AMD فایل `x86-64` و برای ARM فایل `ARM64` را انتخاب کنید. آن را در Linux files ذخیره کنید.
4. در ترمینال Linux، در صورت نیاز بستهٔ `adb` را نصب کنید. دستور `adb connect arc` را اجرا کنید، پیام تأیید را بپذیرید و `adb install filename.apk` را اجرا کنید.
5. Workbench VPN را از فهرست برنامه‌ها باز کنید، **شروع** و **اتصال** را بزنید.

Chromebookهای مدرسه یا محل کار اغلب هم تغییر پروکسی و هم ADB را می‌بندند.

## اگر کار نکرد

- گزینهٔ ADB نیست یا کم‌رنگ است. Chromebookهای مدیریتی مدرسه یا محل کار ADB محلی را خاموش می‌کنند؛ اگر مجاز است از روش پروکسی استفاده کنید یا از [روتر با سرور خودتان](home-router.fa.md).
- برنامه نصب نمی‌شود. مطمئن شوید فایل با پردازنده هماهنگ است (`x86-64` یا `ARM64`).
- نکتهٔ حریم خصوصی. از راه سرورهای رایگان غریبه‌ها گذرواژه وارد نکنید و بانک باز نکنید ([چقدر امن است؟](is-it-safe.fa.md)).

چیزی کار نمی‌کند؟ از یک هوش مصنوعی بپرسید یا در [Telegram](https://t.me/david1799) یا [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) برای پروژه بنویسید.
