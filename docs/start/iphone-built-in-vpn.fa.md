---
layout: guide
lang: fa
title: "VPN داخلی iPhone: چه کاری می‌تواند و چه کاری نمی‌تواند انجام دهد"
description: "چرا تنظیمات iPhone از سرور IKEv2 خودتان پشتیبانی می‌کند، اما از VLESS، WireGuard یا فهرست‌های سرور باز نه."
entrance: open
order: 14.9
---

# VPN داخلی iPhone: چه کاری می‌تواند و چه کاری نمی‌تواند انجام دهد

[English](iphone-built-in-vpn.md)

می‌خواهید فقط با **Settings → VPN** داخلی Apple یا یک پروفایل `.mobileconfig`، بدون نصب هیچ برنامه‌ای از App Store، روی iPhone خود VPN داشته باشید.

## VPN Gate

سرورها را افراد ناشناس اداره می‌کنند. آن‌ها می‌توانند نشانی سایت‌ها را ببینند و ثبت کنند. L2TP/IPsec از رمزگذاری قدیمی و کلید مشترکی استفاده می‌کند که همه آن را می‌دانند.

[بدون برنامه و App Store](https://proxyworkbench.com/iphone.fa.html#builtin) · نمایش آخرین بررسی

تاریخ را بررسی کنید. فهرست خودکار به‌روز نمی‌شود. در Safari نمایه را دانلود و باز کنید و روی «اجازه دادن» بزنید. در تنظیمات، نمایهٔ دانلودشده را باز کنید. نمایه امضا ندارد. پیش از نصب مطمئن شوید که فقط اتصال‌های VPN Gate را دارد و فاقد گواهی و مدیریت دستگاه است.

در «عمومی ← VPN و مدیریت دستگاه ← VPN» سروری انتخاب و VPN را روشن کنید. در صورت قطع اتصال، ممکن است داده‌ها بدون VPN منتقل شوند. سرور دیگری را دستی انتخاب کنید. برای حذف همهٔ اتصال‌ها، Proxy Workbench · VPN Gate را باز کنید و «حذف نمایه» را بزنید.

در [VPN Gate](https://www.vpngate.net/en/) یک سرور L2TP/IPsec انتخاب کنید و شرایط استفاده از آن را بخوانید. در فهرست VPN پیکربندی L2TP را اضافه کنید. نشانی سرور و [اطلاعات ورود](https://www.vpngate.net/en/howto_l2tp.aspx) را وارد کنید. انتخاب کنید که آیا همهٔ داده‌ها از VPN بگذرند و تنظیمات را ذخیره کنید.

## IKEv2

- **چه کاری می‌تواند انجام دهد:** اتصال به **سرور IKEv2 خودتان** (مثلاً strongSwan) به‌صورت دستی یا با پروفایل `.mobileconfig`، همراه با رمزگذاری مدرن (مانند AES-256-GCM و SHA2-256)، نام کاربری و گذرواژه (EAP)، گواهی یا کلید مشترک، MOBIKE و قواعد On-Demand. همچنین iPhone یک پروفایل `.mobileconfig` برای DNS رمزگذاری‌شده (`proxy-workbench unblock share --dns`) می‌پذیرد، هرچند DNS به‌تنهایی VPN نیست.
- **چه کاری نمی‌تواند انجام دهد:** کلاینت داخلی Apple از `VLESS`، `VMess`، `Trojan`، `Shadowsocks`، `Hysteria 2`، `TUIC` یا `WireGuard` پشتیبانی نمی‌کند.

1. اگر هم‌اکنون سرور IKEv2 خودتان را دارید، مسیر **Settings → General → VPN & Device Management → VPN → Add VPN Configuration** را باز کنید، **IKEv2** را انتخاب کنید، Server، Remote ID، Local ID و نام کاربری/گذرواژه یا گواهی خود را وارد کنید و سپس آن را روشن کنید.
2. اگر سرور IKEv2 شما فایل `.mobileconfig` می‌دهد، آن را در **Safari** باز کنید (مرورگرهای دیگر فقط فایل را ذخیره می‌کنند)، **Allow** را بزنید و ظرف 8 دقیقه مسیر **Settings → Profile Downloaded → Install** را باز کنید ([Apple](https://support.apple.com/102400)).
3. برای استفاده از فهرست باز سرورهای ما یا یک کلید VLESS، Trojan، Shadowsocks یا WireGuard روی iPhone بدون رایانه، به‌جای آن یک برنامهٔ رایگان از App Store نصب کنید: [iPhone شما: یک راه مناسب](iphone.fa.md) و [پنج برنامهٔ رایگان برای iPhone](iphone-apps.fa.md) را ببینید.
4. اگر نمی‌توانید برنامه نصب کنید و رایانه‌ای روی همان Wi-Fi دارید، از پروکسی تک‌خطی Wi-Fi یا پروفایل DNS رمزگذاری‌شده استفاده کنید: [DNS رمزگذاری‌شده و پروکسی Wi-Fi](iphone-dns-proxy.fa.md) را ببینید.

## اگر کار نکرد

- **IKEv2 داخلی روی Connecting می‌ماند یا قطع می‌شود.** ممکن است شبکه IKEv2 (پورت‌های UDP 500/4500) را مسدود کرده باشد، یا سرور از رمزنگاری‌های قدیمی‌تری استفاده کند که نسخه‌های جدیدتر iOS کنار گذاشته‌اند. به یک پروتکل با پنهان‌سازی ترافیک در [Hiddify یا Karing](iphone.fa.md) بروید.
- **فایل `.mobileconfig` بارگیری‌شده ناپدید شد.** آن را ظرف 8 دقیقه در **Settings → Profile Downloaded** نصب کنید. پروفایل‌های قدیمی را در **Settings → General → VPN & Device Management** حذف کنید.
- **مطمئن نیستید کدام گزینه برای iPhone شما مناسب است.** به سه سؤال کوتاه در [iPhone شما: یک راه مناسب](iphone.fa.md) پاسخ دهید.

چیزی کار نمی‌کند؟ از یک هوش مصنوعی بپرسید یا در [Telegram](https://t.me/david1799) یا [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) برای پروژه بنویسید.
