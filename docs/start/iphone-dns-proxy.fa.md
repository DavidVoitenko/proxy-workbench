---
layout: guide
lang: fa
title: "DNS رمزگذاری‌شده در یک فایل و پروکسی یک‌خطی Wi-Fi"
description: "کارهایی که Proxy Workbench همین حالا برای iPhone بدون برنامه انجام می‌دهد: پروفایل DNS رمزگذاری‌شده و پروکسی خودکار یک‌خطی Wi-Fi."
entrance: open
order: 14.6
---

# DNS رمزگذاری‌شده در یک فایل و پروکسی یک‌خطی Wi-Fi

[English](iphone-dns-proxy.md)

هر دو گزینه همین حالا در Proxy Workbench هست و از راه یک رایانه در همان Wi-Fi کار می‌کند: پروفایل DNS رمزگذاری‌شده از ترمینال ساخته می‌شود و پروکسی یک‌خطی Wi-Fi مستقیم داخل برنامهٔ رایانه است. هیچ‌کدام بیرون از Wi-Fi خانه جای VPN کامل را نمی‌گیرند.

## DNS رمزگذاری‌شده در یک فایل (iOS 14 و جدیدتر)

یک پروفایل `.mobileconfig` درخواست‌های DNS را از راه Cloudflare (`cloudflare`)، Google (`google`)، Quad9 (`quad9`) یا AdGuard (`adguard`) رمزگذاری می‌کند. این یک VPN نیست: فقط پرس‌وجوهای DNS را از مسدودسازی ساده پنهان می‌کند و نشانی IP شما را عوض نمی‌کند ([پروکسی، VPN، Tor یا DNS](vpn-proxy-tor-dns.fa.md)).

1. در ترمینال رایانه این دستور را اجرا کنید:

   ```sh
   proxy-workbench unblock share --dns cloudflare
   ```

   می‌توانید به‌جای `cloudflare` از `google`، `quad9` یا `adguard` استفاده کنید.
2. کد QR را با دوربین iPhone در همان Wi-Fi اسکن کنید و صفحه را در **Safari** باز کنید (مرورگرهای دیگر پروفایل را نصب نمی‌کنند). هشدار مربوط به گواهی رایانه طبیعی است: فقط اگر نشانی مطابقت دارد ادامه دهید.
3. روی **Download the setting** (بارگیری تنظیم) و **Allow** (اجازه دادن) بزنید.
4. ظرف ۸ دقیقه، **Settings → Profile Downloaded** را باز کنید و **Install** را بزنید ([Apple](https://support.apple.com/102400)).

برای حذف پروفایل در آینده، **Settings → General → VPN & Device Management** را باز کنید و **Remove Profile** را بزنید ([Apple](https://support.apple.com/guide/personal-safety/ips327569a75/web)). هنوز دکمه‌ای در برنامهٔ رایانه یا فایل بارگیری مستقیم `.mobileconfig` در سایت نیست: فعلاً فقط از ترمینال کار می‌کند. جزئیات بیشتر: [اتصال گوشی‌ها از رایانه](../phone/phones-from-the-computer.md#encrypt-dns-requests-on-my-iphone).

## پروکسی یک‌خطی در Wi-Fi

این روش Safari و بیشتر برنامه‌های iPhone را بدون نصب هیچ برنامه‌ای روی iPhone، از اتصال Proxy Workbench رایانه عبور می‌دهد ([Apple](https://support.apple.com/guide/iphone/iphd1cf4268/ios)). برنامهٔ رایانه هنوز به زبان فارسی نیست، بنابراین نام دکمه‌های آن اینجا به انگلیسی و معنایشان داخل پرانتز آمده است.

1. در رایانه، **Internet** (اینترنت) را باز کنید، **Connect** (اتصال) را بزنید و منتظر **You are connected** (وصل شدید) بمانید.
2. **All ways and settings → Connect a phone, a TV, a console or a router → iPhone → Without apps, over this Wi-Fi** (همهٔ راه‌ها و تنظیمات ← اتصال گوشی، تلویزیون، کنسول یا روتر ← iPhone ← بدون برنامه، از راه این Wi-Fi) را بزنید. (در ترمینال: `proxy-workbench unblock share --wifi`.)
3. کد QR را با iPhone اسکن کنید و روی **Copy the address** (کپی نشانی) بزنید.
4. **Settings → Wi-Fi** را باز کنید، روی «i» کنار شبکه‌تان بزنید، پایین صفحه **Configure Proxy** را باز کنید، **Automatic** را انتخاب کنید، نشانی را در **URL** جای‌گذاری کنید و **Save** را بزنید.
5. به صفحهٔ گوشی برگردید و **Check** (بررسی) را بزنید.

**محدودیت‌ها:** فقط تا وقتی کار می‌کند که رایانه در همان Wi-Fi روشن باشد (پروکسی یک‌خطی راه‌دور بدون رایانهٔ نزدیک وجود ندارد). تماس‌ها، بازی‌ها، ایمیل و بعضی پیام‌رسان‌ها از کنار رایانه عبور می‌کنند. وقتی کارتان تمام شد، **Configure Proxy** را دوباره روی **Off** بگذارید تا وقتی رایانه خاموش است سایت‌ها متوقف نشوند. جزئیات بیشتر: [اتصال iPhone: سه روش](phone-iphone.fa.md#2-بدون-برنامه-از-طریق-این-wi-fi).

اگر رایانه از سرورهای رایگان استفاده می‌کند، غریبه‌ها آن‌ها را اداره می‌کنند و می‌بینند چه سایت‌هایی را باز می‌کنید. از راه آن‌ها گذرواژه وارد نکنید و بانکتان را باز نکنید.

چیزی کار نمی‌کند؟ از یک هوش مصنوعی بپرسید یا در [Telegram](https://t.me/david1799) یا [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) برای پروژه بنویسید.
