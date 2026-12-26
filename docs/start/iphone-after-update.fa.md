---
layout: guide
lang: fa
title: "VPN بعد از به‌روزرسانی iPhone خراب شد: گام‌به‌گام بررسی کنید"
description: "شش بررسی از ساده تا پیشرفته برای وقتی که VPN بعد از به‌روزرسانی iOS وصل نمی‌شود یا سایت‌ها را باز نمی‌کند."
entrance: open
order: 14.3
---

# VPN بعد از به‌روزرسانی iPhone خراب شد: گام‌به‌گام بررسی کنید

[English](iphone-after-update.md)

بعد از به‌روزرسانی iOS، VPN بیشتر وقت‌ها به این دلیل از کار می‌افتد که فهرست سرورهای رایگان منقضی شده، برنامه به به‌روزرسانی از App Store نیاز دارد یا تنظیمات ذخیره‌شدهٔ VPN باید دوباره ساخته شود. مراحل زیر را از ساده تا پیشرفته پیش ببرید و هر جا سایت‌ها باز شدند متوقف شوید.

## ۱. اینترنت عادی را امتحان کنید و iPhone را دوباره راه‌اندازی کنید

VPN را داخل برنامه خاموش کنید و یک سایت عادی را باز کنید. اگر چیزی بارگذاری نمی‌شود، اول Wi-Fi یا اینترنت همراه را بررسی کنید و سپس iPhone را دوباره راه‌اندازی کنید.

## ۲. فهرست سرورها را تازه کنید

سرورهای رایگان دوام زیادی ندارند.

- در [Hiddify](https://apps.apple.com/app/id6596777532)، روی دکمهٔ دو فلش در کارت پروفایل بزنید.
- در [Karing](https://apps.apple.com/app/id6472431552)، **پروفایل‌ها** (My Profiles) را باز کنید و روی ابرِ دارای فلش بزنید.
- اگر کمک نکرد، کشور دیگری (به‌جز کشور خودتان) را از [صفحهٔ سرورها](https://proxyworkbench.com/servers.fa.html) انتخاب کنید.

## ۳. برنامه را در App Store به‌روزرسانی کنید

App Store را باز کنید و اگر برای [Hiddify](https://apps.apple.com/app/id6596777532)، [Karing](https://apps.apple.com/app/id6472431552)، [Happ - Proxy Utility](https://apps.apple.com/app/id6504287215)، [Streisand](https://apps.apple.com/app/id6450534064) یا [V2Box - V2ray Client](https://apps.apple.com/app/id6446814690) به‌روزرسانی هست، نصبش کنید. بعد از انتشار نسخهٔ جدید iOS، توسعه‌دهندگان معمولاً اصلاح‌هایی برای تونل شبکه منتشر می‌کنند.

## ۴. VPN دوم، پروکسی Wi-Fi، DNS و تاریخ را بررسی کنید

- **Settings → General → VPN & Device Management** را باز کنید ([Apple](https://support.apple.com/guide/platform-support/sup7e57396ba/web)). هر VPN دیگری را خاموش کنید و **DNS** را ببینید: یک پروفایل قدیمی DNS می‌تواند تداخل ایجاد کند.
- **Settings → Wi-Fi** را باز کنید، روی «i» کنار شبکه‌تان بزنید و **Configure Proxy** را بررسی کنید. اگر اینترنت را از رایانه به اشتراک نمی‌گذارید، آن را روی **Off** بگذارید.
- مطمئن شوید تاریخ و ساعت روی حالت خودکار هستند: ساعت اشتباه اتصال‌های رمزگذاری‌شده را خراب می‌کند.

## ۵. پیکربندی VPN را پاک کنید و دوباره بسازید

1. **Settings → General → VPN & Device Management → VPN** را باز کنید ([Apple](https://support.apple.com/guide/platform-support/sup7e57396ba/web)).
2. روی «i» کنار برنامه بزنید، **Delete VPN** را بزنید و تأیید کنید.
3. دوباره برنامه را باز کنید، دکمهٔ اتصال را بزنید، **Allow** را انتخاب کنید و رمز iPhone را وارد کنید.

اگر از پروفایل IKEv2 استفاده می‌کنید، در نظر داشته باشید که Apple از iOS 26 رمزهای قدیمی (DES، 3DES، SHA-1 و گروه‌های کلید ضعیف) را کنار گذاشته است. به پروفایل جدید با AES-256-GCM و SHA2-256 نیاز دارید.

## ۶. برنامهٔ دومی را امتحان کنید یا تنظیمات شبکه را بازنشانی کنید

اگر یک برنامه هنوز کار نمی‌کند، همان فهرست را به برنامهٔ دومی از [جدول پنج برنامه](iphone-apps.fa.md) اضافه کنید. به‌عنوان آخرین راه، **Settings → General → Transfer or Reset iPhone → Reset → Reset Network Settings** را باز کنید ([Apple](https://support.apple.com/guide/iphone/iphea1c2fe48/ios)). این کار رمزهای ذخیره‌شدهٔ Wi-Fi و VPNهای دستی را پاک می‌کند، اما عکس‌ها، برنامه‌ها و فایل‌هایتان سر جایشان می‌مانند.

راهنماهای مرتبط: [چگونه هر VPN را خاموش یا حذف کنید](turn-off-vpn.fa.md) · [متصل است، اما چیزی باز نمی‌شود](connected-but-nothing-opens.fa.md).

چیزی کار نمی‌کند؟ از یک هوش مصنوعی بپرسید یا در [Telegram](https://t.me/david1799) یا [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) برای پروژه بنویسید.
