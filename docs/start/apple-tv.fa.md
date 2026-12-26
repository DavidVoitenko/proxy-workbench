---
layout: guide
lang: fa
title: "Apple TV از طریق VPN"
description: "VPN را روی Apple TV (tvOS 17 یا جدیدتر) با یک برنامهٔ رایگان App Store برای سرور خودتان تنظیم کنید، یا بدون نصب برنامه از دروازهٔ خانگی Linux استفاده کنید."
entrance: open
order: 20.8
---

# Apple TV از طریق VPN

[English](apple-tv.md)

برنامهٔ خود ما روی Apple TV اجرا نمی‌شود. دو راه اصلی دارید: یک برنامهٔ رایگان VPN از سازندگان دیگر روی Apple TV نصب کنید (tvOS 17 یا جدیدتر) و سرور خودتان یا فهرست باز ما را به آن اضافه کنید، یا [دروازهٔ خانگی](home-gateway.fa.md) ما را روی یک رایانهٔ Linux متصل با کابل اجرا کنید، بدون اینکه چیزی روی Apple TV نصب شود.

## ۱. برنامهٔ رایگان App Store روی Apple TV (tvOS 17 یا جدیدتر)

از نسخهٔ [tvOS 17](https://developer.apple.com/documentation/tvos-release-notes/tvos-17-release-notes)، مدل‌های Apple TV HD و Apple TV 4K از برنامه‌های بومی VPN پشتیبانی می‌کنند. این برنامه‌ها در App Store رایگان هستند و پرداخت درون‌برنامه‌ای ندارند (در فروشگاه آمریکا بررسی شده‌اند؛ بیرون از این پروژه ساخته شده‌اند و در دسترس بودنشان به کشور حساب Apple شما بستگی دارد):

- **Karing** ([App Store](https://apps.apple.com/app/id6472431552)، سازنده: Supernova Nebula LLC، tvOS 17.0 یا جدیدتر).
- **Happ - Proxy Utility for TV** ([App Store](https://apps.apple.com/app/id6748297274)، سازنده: Flyfrog LLC، tvOS 17.6 یا جدیدتر).

مراحل:

1. در Apple TV، App Store را باز کنید و **Karing** یا **Happ - Proxy Utility for TV** را نصب کنید. نام سازنده را بررسی کنید تا برنامهٔ مشابه و بدلی نصب نکنید.
2. یک پیوند برای [سرور خودتان](i-have-a-key.fa.md) آماده کنید، یا پیوند فهرست یک کشور را از [صفحهٔ سرورها](https://proxyworkbench.com/servers.fa.html) کپی کنید.
3. راهنمای وارد کردن داخل برنامه (از گوشی یا نشانی وب) را دنبال کنید تا پیوندتان به Apple TV اضافه شود.
4. اتصال را شروع کنید و پیام اجازهٔ VPN سیستم tvOS را تأیید کنید.

سرورهای رایگان فهرست باز متعلق به غریبه‌ها هستند و آن‌ها می‌بینند چه سایت‌هایی باز می‌شوند: از طریق آن‌ها وارد حساب‌های حساس یا بانک نشوید ([چقدر امن است؟](is-it-safe.fa.md)).

## ۲. دروازهٔ خانگی روی Linux (بدون برنامه روی Apple TV)

روی هر مدل Apple TV، حتی مدل‌های قدیمی‌تر، بدون تغییر روتر کار می‌کند. به یک رایانهٔ Linux همیشه روشن نیاز دارید که با کابل Ethernet به روتر وصل باشد و Docker روی آن اجرا شود. اول بررسی کنید [آیا برای من مناسب است](home-gateway.fa.md#آیا-برای-من-مناسب-است).

1. کانتینر را راه‌اندازی کنید و دستور `steps` را از راهنمای [VPN برای کل خانه](home-gateway.fa.md#راهاندازی) اجرا کنید.
2. در Apple TV مسیر **Settings → Network** را باز کنید و اتصال **Wi-Fi** یا **Ethernet** خود را انتخاب کنید.
3. **Configure IP** را باز کنید، **Manual** را انتخاب کنید و نشانی IP دستگاه، subnet mask و router (نشانی کانتینر) را که `steps` نشان داده وارد کنید.
4. **Configure DNS** را باز کنید، **Manual** را انتخاب کنید و نشانی کانتینر را وارد کنید.
5. در تنظیمات روتر، IPv6 را خاموش کنید تا ترافیک از دروازهٔ فقط IPv4 عبور نکند ([بررسی IPv6](home-gateway.fa.md#بررسی-ipv6)).

برای برگرداندن Apple TV به اینترنت عادی، **Configure IP** و **Configure DNS** را دوباره روی **Automatic** بگذارید.

## راه‌های دیگر

- **بازتاب تمام صفحه با AirPlay:** VPN را روی Mac، iPhone یا iPad روشن کنید و کل صفحه را روی Apple TV بازتاب دهید ([Apple AirPlay](https://support.apple.com/en-us/102661)). دکمهٔ AirPlay داخل پخش‌کنندهٔ ویدیو از VPN عبور نمی‌کند، چون Apple TV ویدیو را خودش می‌گیرد.
- **کابل HDMI یا روتر:** یک رایانه را با HDMI وصل کنید، یا یک [روتر با سرور خودتان](tv-console-router.fa.md#برای-کاربران-باتجربه-روتر) راه‌اندازی کنید.

مدل‌های خانگی Apple TV منوی پروکسی دستی در تنظیمات Wi-Fi ندارند؛ تنظیم پروکسی دستی در tvOS به پروفایل‌های پیکربندی MDM نیاز دارد.

چیزی کار نمی‌کند؟ از یک هوش مصنوعی بپرسید یا در [Telegram](https://t.me/david1799) یا [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) برای پروژه بنویسید.
