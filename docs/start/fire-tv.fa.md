---
layout: guide
lang: fa
title: "Fire TV Stick: نصب برنامهٔ VPN ما"
description: "Workbench VPN را روی Fire TV دارای Fire OS 7 یا جدیدتر نصب کنید، با کنترل از راه دور از آن استفاده کنید و حذفش کنید."
entrance: open
order: 20.6
---

# Fire TV Stick: نصب برنامهٔ VPN ما

[English](fire-tv.md)

**دکمهٔ موردنیاز: اتصال**

## آیا روی Fire TV من نصب می‌شود

Settings → My Fire TV (یا Device & Software) → About را باز کنید و نسخهٔ سیستم را پیدا کنید.

- **Fire OS 7 یا جدیدتر:** برنامه قابل نصب است. طبق [فهرست Amazon](https://developer.amazon.com/docs/device-specs/device-specifications-fire-tv-streaming-media-player.html) این شامل Fire TV Stick 4K (2023)، 4K Max (2023) و 4K Plus (2025) می‌شود. این شامل Stick نسل سوم، Stick Lite و اولین 4K Max می‌شود.
- **Fire OS 6 یا قدیمی‌تر:** نصب نمی‌شود، چون برنامهٔ ما به Android 8 نیاز دارد و [Fire OS 6 همان Android 7.1 است](https://developer.amazon.com/docs/fire-tv/fire-os-overview.html).
- **Vega OS:** فایل Android ما روی آن نصب نمی‌شود. این دستگاه‌ها مثلاً 4K Select و استیک‌های 2026 هستند؛ [فهرست](https://developer.amazon.com/docs/device-specs/device-specifications-fire-tv-streaming-media-player.html) را ببینید.

اگر مناسب نیست، از کابل HDMI از یک رایانه یا از [روتر با سرور خودتان](tv-console-router.fa.md#برای-کاربران-باتجربه-روتر) استفاده کنید.

## نصب برنامهٔ Android ما

1. Settings → My Fire TV → About را باز کنید، نام دستگاه را انتخاب کنید و دکمهٔ وسط را ۷ بار بزنید. Developer Options ظاهر می‌شود.
2. از Amazon Appstore برنامه‌ای نصب کنید که فایل‌ها را از نشانی بارگیری کند، مثل Downloader.
3. در Developer Options، گزینهٔ [اجازه به برنامه‌ها از منابع ناشناخته](https://developer.amazon.com/docs/fire-tv/connecting-adb-to-device.html) (یا Install unknown apps) را برای آن برنامه روشن کنید.
4. درون آن، [صفحهٔ بارگیری](https://proxyworkbench.com/download.fa.html) را باز کنید و فایل `android-armv7.apk` را بردارید ([کدام فایل](../phone/personal-vpn-android.md#which-file-to-take)). اگر Fire TV آن را رد کرد، `android-arm64.apk` را بردارید.
5. آن را نصب کنید، **Workbench VPN** را باز کنید و اجازهٔ گام ۳ را دوباره خاموش کنید.
6. **اتصال** را بزنید، **متوجه شدم، وصل شوید** (شامل سرورهای غریبه‌ها) یا **بدون سرورهای غریبه‌ها** را انتخاب کنید و با درخواست VPN موافقت کنید.

از راه سرورهای غریبه‌ها گذرواژه وارد نکنید و بانک باز نکنید.

## کنترل از راه دور در برنامهٔ Android ما

- پیکان‌ها کادر روشن را جابه‌جا می‌کنند، دکمهٔ وسط انتخاب می‌کند و Back به صفحهٔ قبلی برمی‌گردد.
- برای رسیدن به **خانه**، **کشورها** و **بیشتر**، پایین‌تر از آخرین سطر دکمهٔ پایین را بزنید.
- تلویزیون دوربین ندارد: نمی‌توان کد QR سرور خودتان را آنجا اسکن کرد.
- اگر برنامه می‌گوید Android پنجرهٔ اجازه نشان نداده است، VPN نمی‌تواند شروع شود. VPN دیگری را که دائمی تنظیم شده خاموش کنید؛ اگر کمکی نکرد، از کابل یا روتر استفاده کنید.

## حذف برنامه

**قطع اتصال** را بزنید، سپس در Fire TV بخش Settings → Applications → Manage Installed Applications → Workbench VPN → [Uninstall](https://www.amazon.com/gp/help/customer/display.html?nodeId=G45H7PUWXUSTAY48) را باز کنید.

چیزی کار نمی‌کند؟ از یک هوش مصنوعی بپرسید یا در [Telegram](https://t.me/david1799) یا [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) برای پروژه بنویسید.
