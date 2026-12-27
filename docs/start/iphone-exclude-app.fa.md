---
layout: guide
lang: fa
title: "خاموش کردن VPN برای یک برنامه در iPhone"
description: "چرا iOS معمولاً اجازه نمی‌دهد یک برنامه را از VPN جدا کنید و چه راه‌حل‌های عملی در iPhone هست."
entrance: open
order: 14.4
---

# خاموش کردن VPN برای یک برنامه در iPhone

[English](iphone-exclude-app.md)

سیستم iOS معمولاً به یک برنامهٔ عادی VPN اجازه نمی‌دهد برنامهٔ دیگری را بر اساس نام جدا کند. Apple قواعد Per-App VPN را به دستگاه‌هایی محدود کرده که یک سازمان با MDM مدیریت می‌کند ([Apple](https://support.apple.com/guide/deployment/depae3d361d0/web)). به همین دلیل نه [Hiddify](https://apps.apple.com/app/id6596777532) و نه [Karing](https://apps.apple.com/app/id6472431552) فهرست استثنای برنامه‌ها مانند Android ندارند.

## به‌جای آن از چه چیزی استفاده کنید

### ۱. قاعده بر اساس نام سایت (دامنه)

اگر یک سرویس VPN را رد می‌کند، دامنهٔ آن (مثلاً دامنهٔ بانکتان) را به قواعد مسیر مستقیم در [Karing](https://apps.apple.com/app/id6472431552) یا [Streisand](https://apps.apple.com/app/id6450534064) اضافه کنید. درخواست‌های آن دامنه مستقیم می‌روند و بقیهٔ ترافیک داخل VPN می‌ماند.

### ۲. خاموش کردن VPN تا وقتی آن برنامه باز است

با برنامهٔ **Shortcuts** شرکت Apple ([Apple](https://support.apple.com/guide/shortcuts/apdfbdbd7123/ios)) و **Karing** دو اتوماسیون بسازید:

1. **Automation → + → App**: برنامه را انتخاب کنید، **Is Opened** و **Run Immediately** را برگزینید و فرمان **Karing** را برای خاموش کردن VPN اضافه کنید.
2. اتوماسیون دومی با **Is Closed** بسازید که **Karing** را دوباره روشن کند.

مراحل کامل را در [شروع خودکار VPN در iPhone](iphone-auto-vpn.fa.md) ببینید. توجه کنید که تا وقتی آن برنامه باز است، همهٔ ترافیک iPhone بدون VPN و مستقیم می‌رود.

### ۳. قواعد منطقه‌ای داخل برنامه

هنگام راه‌اندازی، کشوری را که الان در آن هستید انتخاب کنید: **منطقه** (Region) در [Hiddify](https://apps.apple.com/app/id6596777532) یا **کشور یا منطقه** (Country Or Region) در [Karing](https://apps.apple.com/app/id6472431552). این کار بسیاری از سایت‌های محلی را بدون نیاز به ساختن فهرست شخصی، خودکار مستقیم عبور می‌دهد.

### ۴. از راه رایانه در خانه

وقتی iPhone از راه Proxy Workbench و با روش **Without apps, over this Wi-Fi** (بدون برنامه، از راه این Wi-Fi؛ [راهنما](phone-iphone.fa.md#2-بدون-برنامه-از-طریق-این-wi-fi)) وصل است، در رایانه مسیر **All ways and settings → Choose which sites go through the connection → All except** (همهٔ راه‌ها و تنظیمات ← انتخاب سایت‌هایی که از اتصال عبور می‌کنند ← همه به‌جز) را باز کنید، دامنه‌ها را اضافه کنید و **Save** (ذخیره) را بزنید.

در Android و رایانه‌ها، جدا کردن یک برنامه بر اساس نام مستقیم کار می‌کند ([یک برنامه از راه VPN](one-program.fa.md)).

## به یاد داشته باشید

هر سایت یا برنامه‌ای که مستقیم برود، نشانی IP واقعی شما را می‌بیند و ارائه‌دهندهٔ اینترنتتان می‌بیند آن را باز می‌کنید. برای بانکداری، گذرواژه‌ها و پرداخت‌ها، رفتن مستقیم معمولاً امن‌تر از استفاده از سرورهای رایگان غریبه‌ها است.

چیزی کار نمی‌کند؟ از یک هوش مصنوعی بپرسید یا در [Telegram](https://t.me/david1799) یا [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) برای پروژه بنویسید.
