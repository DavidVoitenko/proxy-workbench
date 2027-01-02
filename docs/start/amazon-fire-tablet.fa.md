---
layout: guide
lang: fa
title: "VPN روی تبلت Amazon Fire"
description: "بررسی کنید آیا تبلت Fire شما Fire OS 7 دارد یا قدیمی‌تر است، سپس Workbench VPN را نصب کنید یا از پروکسی Wi-Fi استفاده کنید."
entrance: open
order: 3.7
---

# VPN روی تبلت Amazon Fire

[English](amazon-fire-tablet.md)

تبلت‌های Amazon Fire برنامهٔ Google Play ندارند و نسخه‌های قدیمی‌تر Fire OS برای Workbench VPN (برنامهٔ Android) بیش‌ازحد قدیمی‌اند.

## نسخهٔ Fire OS خود را بررسی کنید

مسیر **Settings → Device Options → System Updates** را باز کنید تا نسخهٔ Fire OS را ببینید ([فهرست مدل‌های تبلت Amazon](https://developer.amazon.com/docs/device-specs/ft-identify-tablet-devices)):

- [Fire OS 8](https://developer.amazon.com/docs/fire-tablets/fire-os-8) (بر پایهٔ Android 11، API 30) پیش‌نیاز نسخهٔ Android را دارد. چند نمونه: Fire 7 (نسل ۱۲، ۲۰۲۲)، Fire HD 8 (نسل ۱۲، ۲۰۲۲ و ۲۰۲۴)، Fire HD 10 (نسل ۱۳، ۲۰۲۳) و Fire Max 11 (نسل ۱۳، ۲۰۲۳).
- [Fire OS 7](https://developer.amazon.com/docs/fire-tablets/fire-os-7) (بر پایهٔ Android 9) هم مناسب است.
- Fire OS 6 (بر پایهٔ Android 7.1) یا قدیمی‌تر: Workbench VPN به Android 8 یا بالاتر نیاز دارد و نصب نمی‌شود. از پروکسی Wi-Fi یک [گوشی](share-from-phone.fa.md) یا [رایانه](tv-console-router.fa.md#old-phone)، یا از یک [روتر](home-router.fa.md) استفاده کنید.

## نصب برنامهٔ Android روی Fire OS 7+

1. مرورگر Silk را روی تبلت باز کنید، به [صفحهٔ بارگیری](https://proxyworkbench.com/download.fa.html#android) بروید و فایل `.apk` نسخهٔ `ARM64` را بارگیری کنید. اگر نصب نشد، `ARMv7` را امتحان کنید.
2. مسیر **Settings → Security & Privacy → Apps from Unknown Sources** (یا Install unknown apps) را باز کنید.
3. به مرورگر Silk (یا برنامهٔ Files که فایل `.apk` را با آن باز می‌کنید) اجازه دهید برنامه نصب کند.
4. فایل `.apk` بارگیری‌شده را باز کنید و روی **Install** بزنید.
5. به همان تنظیمات مرحلهٔ ۲ برگردید و این اجازه را دوباره خاموش کنید.
6. Workbench VPN را باز کنید، روی **شروع** بزنید، سپس **اتصال** را بزنید و پیام اجازهٔ VPN را تأیید کنید.

سرورهای رایگان متعلق به غریبه‌ها هستند و آن‌ها می‌توانند ببینند چه سایت‌هایی را باز می‌کنید. از طریق آن‌ها وارد بانک نشوید و گذرواژه وارد نکنید ([چقدر امن است؟](is-it-safe.fa.md)).

## اگر کار نکرد

- **“There was a problem parsing the package.” (مشکلی در تجزیهٔ بسته وجود داشت.)** بیشتر وقت‌ها تبلت روی Fire OS 6 یا قدیمی‌تر (Android 7.1 یا قدیمی‌تر) است، یا فایل کامل بارگیری نشده است. فایل را پاک کنید و اول نسخهٔ Fire OS خود را بررسی کنید.
- خطای ناسازگاری معماری پردازنده. فایل `.apk` نسخهٔ `ARMv7` را از همان صفحهٔ بارگیری امتحان کنید.
- هشدار دربارهٔ سازندهٔ ناشناس. این هشدار بیرون از Amazon Appstore طبیعی است. اگر هشداری از بدافزار یا ویروس نام برد، متوقف شوید و بررسی‌های امنیتی را خاموش نکنید.
- به روش دیگری نیاز دارید. VPN را از طریق پروکسی Wi-Fi از یک [رایانه](tv-console-router.fa.md#old-phone) یا [گوشی Android](share-from-phone.fa.md) به اشتراک بگذارید.

چیزی کار نمی‌کند؟ از یک هوش مصنوعی بپرسید یا در [Telegram](https://t.me/david1799) یا [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) برای پروژه بنویسید.
