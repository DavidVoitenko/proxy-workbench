---
layout: guide
lang: fa
title: "iPhone قدیمی: کدام برنامهٔ رایگان روی نسخهٔ iOS شما نصب می‌شود"
description: "جدول برنامه‌های رایگان App Store بر اساس نسخهٔ iOS و کارهایی که در iPhone دارای iOS 12، 13 یا 14 می‌توانید انجام دهید."
entrance: open
order: 14.2
---

# iPhone قدیمی: کدام برنامهٔ رایگان روی نسخهٔ iOS شما نصب می‌شود

[English](iphone-old.md)

نسخهٔ iOS خود را در **Settings → General → About** بررسی کنید ([Apple](https://support.apple.com/109065)). در iOS 15 و جدیدتر، هر پنج برنامهٔ اصلی و رایگان App Store مستقیم نصب می‌شوند. در iOS 12–14، از [Fair VPN](https://apps.apple.com/app/id1533873488)، [OneClick](https://apps.apple.com/app/id1545555197) استفاده کنید، یا از راه یک رایانه در Wi-Fi خانه و بدون نصب برنامه روی iPhone وصل شوید.

| نسخهٔ iOS | برنامهٔ رایگان (سازنده) | خوب است بدانید |
| --- | --- | --- |
| iOS 15.5 یا جدیدتر | [Hiddify Proxy & VPN](https://apps.apple.com/app/id6596777532) (Holistic Resilience) و همهٔ برنامه‌های iOS 15.0 | [صفحهٔ سرورها](https://proxyworkbench.com/servers.fa.html) یک دکمهٔ یک‌لمسی **Hiddify** دارد |
| iOS 15.0 یا جدیدتر | [Karing](https://apps.apple.com/app/id6472431552) (SUPERNOVA NEBULA LLC)، [Happ - Proxy Utility](https://apps.apple.com/app/id6504287215) (Flyfrog LLC)، [Streisand](https://apps.apple.com/app/id6450534064) (ARCADIA ODYSSEY INC.)، [V2Box - V2ray Client](https://apps.apple.com/app/id6446814690) (techlaim) | پیوند اشتراک را از [صفحهٔ سرورها](https://proxyworkbench.com/servers.fa.html) جای‌گذاری کنید؛ [جدول پنج برنامه](iphone-apps.fa.md) را ببینید |
| iOS 14.0–14.8 | [OneClick](https://apps.apple.com/app/id1545555197) (WE MUM PTY LTD)، [Fair VPN](https://apps.apple.com/app/id1533873488) (UltraReach Internet Corp.) | OneClick از Shadowsocks، Trojan و VMess پشتیبانی می‌کند؛ [پروفایل DNS رمزگذاری‌شده](iphone-dns-proxy.fa.md) ما هم کار می‌کند ([Apple](https://support.apple.com/102400)) |
| iOS 13.0–13.7 | [Fair VPN](https://apps.apple.com/app/id1533873488) (UltraReach Internet Corp.)، [1.1.1.1](https://apps.apple.com/app/id1423538627) (Cloudflare Inc.) | 1.1.1.1 قابلیت DNS رمزگذاری‌شده و WARP را دارد، اما شبکه‌های سخت‌گیر ممکن است آن را مسدود کنند |
| iOS 12.0–12.5 | [Fair VPN](https://apps.apple.com/app/id1533873488) (UltraReach Internet Corp.) | از VLESS، VMess، Trojan و Shadowsocks پشتیبانی می‌کند |

کمترین نسخه‌های iOS و رایگان بودن از طریق App Store (`itunes.apple.com/lookup`) بررسی شده‌اند.

## در iOS 12–14 چه‌کار کنید

1. [Fair VPN](https://apps.apple.com/app/id1533873488) (iOS 12+) یا [OneClick](https://apps.apple.com/app/id1545555197) (iOS 14+) را نصب کنید. در دسترس بودن برنامه به کشور حساب Apple شما بستگی دارد.
2. [صفحهٔ سرورها](https://proxyworkbench.com/servers.fa.html) را باز کنید و پیوند هر کشوری به‌جز کشور خودتان را کپی کنید، یا کلید سرور خودتان را جای‌گذاری کنید. برنامه‌های قدیمی‌تر ممکن است پروتکل‌های جدیدتر (مثل REALITY یا Hysteria2) را نادیده بگیرند، پس گزینه‌های سادهٔ VLESS، VMess، Trojan یا Shadowsocks یا سرور خودتان را ترجیح دهید.
3. اگر هیچ برنامه‌ای روی iPhone نصب نمی‌شود، از روش **Without apps, over this Wi-Fi** (بدون برنامه، از راه این Wi-Fi) روی رایانه ([راهنما](phone-iphone.fa.md#2-بدون-برنامه-از-طریق-این-wi-fi)) یا یک [درگاه خانگی](home-gateway.fa.md) با Linux استفاده کنید. هر دو روی هر نسخهٔ iOS دارای Wi-Fi کار می‌کنند.

این برنامه‌ها را افراد دیگری می‌سازند و این پروژه روی آن‌ها کنترلی ندارد. نام سازنده را در App Store بررسی کنید تا برنامهٔ پولی مشابه را نصب نکنید.

غریبه‌ها سرورهای رایگان را اداره می‌کنند و می‌بینند چه سایت‌هایی را باز می‌کنید. از راه آن‌ها گذرواژه وارد نکنید و بانکتان را باز نکنید.

چیزی کار نمی‌کند؟ از یک هوش مصنوعی بپرسید یا در [Telegram](https://t.me/david1799) یا [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) برای پروژه بنویسید.
