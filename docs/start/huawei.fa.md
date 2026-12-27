---
layout: guide
lang: fa
title: "VPN در گوشی یا تبلت Huawei"
description: "بررسی کنید آیا دستگاه Huawei شما EMUI/HarmonyOS 2 تا 4 دارد یا HarmonyOS NEXT (5+) تا Workbench VPN را نصب کنید یا از پروکسی استفاده کنید."
entrance: open
order: 2.3
---

# VPN در گوشی یا تبلت Huawei

[English](huawei.md)

می‌خواهید Workbench VPN را روی یک دستگاه Huawei نصب کنید و مطمئن نیستید فایل `.apk` نصب می‌شود یا باید از پروکسی رایانه استفاده کنید.

## بررسی سازگاری با Android

مسیر Settings → About phone (تنظیمات ← دربارهٔ تلفن) را بررسی کنید ([پشتیبانی Huawei](https://consumer.huawei.com/en/support/) و [توسعه‌دهندگان Huawei](https://developer.huawei.com/consumer/en/) را ببینید):

| نسخهٔ سیستم | آیا Workbench VPN اجرا می‌شود؟ | چه‌کار کنید |
| --- | --- | --- |
| EMUI 10 تا 14 | اگر دستگاه از Android 10 یا جدیدتر پشتیبانی کند | Workbench VPN را مستقیم طبق مراحل زیر نصب کنید |
| HarmonyOS 2 تا 4 با پشتیبانی از برنامه‌های Android | اگر دستگاه از Android 10 یا جدیدتر پشتیبانی کند | Workbench VPN را مستقیم طبق مراحل زیر نصب کنید |
| EMUI 9 یا قدیمی‌تر (Android 9 یا قدیمی‌تر) | خیر | از پروکسی Wi-Fi از [رایانه](tv-console-router.fa.md#old-phone) یا [گوشی دیگر](share-from-phone.fa.md) استفاده کنید |
| HarmonyOS NEXT / HarmonyOS 5+ | خیر | فایل‌های `.apk` مربوط به Android را اجرا نمی‌کند؛ از پروکسی یک [رایانه](tv-console-router.fa.md)، [گوشی دیگر](share-from-phone.fa.md) یا [مسیریاب](home-router.fa.md) استفاده کنید |

## نصب در EMUI 10+ یا HarmonyOS 2 تا 4 (Android)

1. [صفحهٔ بارگیری](https://proxyworkbench.com/download.fa.html#android) را باز کنید و فایل `.apk` نسخهٔ `ARM64` را بارگیری کنید.
2. مسیر Settings → Security (یا Security & privacy) → More settings → Install apps from external sources را باز کنید و به مرورگر خودتان اجازه دهید.
3. فایل `.apk` بارگیری‌شده را باز کنید. اگر HarmonyOS App Guard هشدار داد برنامه از AppGallery نیست، فقط در صورتی ادامه دهید که آن را از صفحهٔ رسمی ما گرفته‌اید و SHA-256 را بررسی کرده‌اید.
4. Workbench VPN را باز کنید، روی **شروع** و سپس **اتصال** بزنید و با پیام اجازهٔ VPN موافقت کنید.
5. اجازهٔ منابع خارجی مرحلهٔ ۲ را خاموش کنید. در صورت تمایل مسیر Settings → Battery → App launch را باز کنید، Workbench VPN را پیدا کنید، Manage automatically را خاموش کنید و Run in background را روشن نگه دارید تا گوشی VPN را نبندد.

سرورهای رایگان متعلق به افراد غریبه هستند و آن‌ها می‌توانند ببینند چه سایت‌هایی را باز می‌کنید. روی آن‌ها از بانک و گذرواژه استفاده نکنید ([چقدر امن است؟](is-it-safe.fa.md)).

## اگر کار نکرد

- فایل باز نمی‌شود یا می‌گوید ناسازگار است. ممکن است دستگاه شما HarmonyOS NEXT (5+) یا EMUI 9 یا قدیمی‌تر داشته باشد. از پروکسی Wi-Fi یک [رایانه](tv-console-router.fa.md) یا [گوشی Android](share-from-phone.fa.md) یا از یک [مسیریاب با سرور خودتان](home-router.fa.md) استفاده کنید.
- سیستم از بدافزار یا ویروس خبر می‌دهد. فوری متوقف شوید و هشدار را دور نزنید؛ SHA-256 فایل را در صفحهٔ بارگیری بررسی کنید.
- وقتی صفحه خاموش می‌شود VPN قطع می‌شود. تنظیم باتری App launch در مرحلهٔ ۵ را بررسی کنید.

چیزی کار نمی‌کند؟ از یک هوش مصنوعی بپرسید یا در [Telegram](https://t.me/david1799) یا [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) به پروژه پیام بدهید.
