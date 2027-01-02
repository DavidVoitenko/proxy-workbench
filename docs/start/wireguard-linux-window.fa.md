---
layout: guide
lang: fa
title: "WireGuard در Linux با پنجره"
description: "فایل .conf مربوط به WireGuard یا AmneziaWG را در پنجرهٔ Proxy Workbench در Linux وصل کنید."
entrance: expert
order: 37
---

# WireGuard در Linux با پنجره

[English](wireguard-linux-window.md)

یک فایل `.conf` مربوط به WireGuard در Linux دارید و می‌خواهید به‌جای اجرای دستی `wg-quick` از پنجرهٔ Proxy Workbench وصل شوید.

Proxy Workbench دو روش برای استفاده از فایل `.conf` در Linux دارد: جای‌گذاری آن در پنجرهٔ **اینترنت** (که هم از WireGuard و هم از AmneziaWG پشتیبانی می‌کند)، یا ثبت یک نمایهٔ موقت در NetworkManager.

1. Proxy Workbench را در Linux باز کنید و از سمت چپ **اینترنت** را انتخاب کنید. هنوز برنامه را ندارید؟ [آن را بارگیری کنید](https://proxyworkbench.com/download.fa.html) و [با خیال راحت بازش کنید](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. فایل `.conf` را در یک ویرایشگر متن باز کنید و همه‌اش را کپی کنید (هم `[Interface]` و هم `[Peer]`). اگر ترجیح می‌دهید فایل را یک بار از ترمینال بخوانید، `proxy-workbench unblock add --file tunnel.conf` را اجرا کنید و از گام ۳ بگذرید.
3. **پروکسی خودم را دارم** را بزنید، متن را در کادر جای‌گذاری کنید و **بررسی و اتصال** را بزنید.
4. منتظر **وصل هستید** بمانید. برای اینکه برنامه‌های بیرون از مرورگر هم از راه WireGuard بروند، **همهٔ روش‌ها و تنظیمات** را باز کنید و **کل رایانه** را روشن کنید ([انتخاب کنید چه چیزهایی از VPN بگذرند](whole-computer.fa.md) را ببینید).
5. هر وقت خواستید اینترنت عادی برگردد، **قطع اتصال** را بزنید.

## حالت اصلی NetworkManager (بدون جای‌گذاری کلید)

اگر می‌خواهید NetworkManager در Linux بدون جای‌گذاری کلید در کادر متنی تونل را مدیریت کند، Desktop را با `PROXY_WORKBENCH_HOST_VPN=1` اجرا کنید (نیازمند NetworkManager، `nmcli`، `busctl` با پشتیبانی JSON و PyGObject است). دسترسی LAN به درگاه را خاموش کنید، **درگاه ← WireGuard موقت** را باز کنید، مسیر کامل فایل `.conf` را وارد کنید (با مجوز `0400` یا `0600`)، سپس **بررسی ثبت ← ثبت پروفایل** و **پیش‌نمایش اتصال ← اتصال VPN** را بزنید. نیازمندی‌های کامل: [راهنمای نمایهٔ WireGuard](../vpn/wireguard-profile.md) (به زبان روسی).

## اگر کار نکرد

- **متن شناسایی نمی‌شود.** مطمئن شوید هر دو بخش `[Interface]` (`PrivateKey`، `Address`) و `[Peer]` (`PublicKey`، `Endpoint`) را کامل کپی کرده‌اید.
- **گزینهٔ کل رایانه در Linux پنهان است.** `polkit` (`pkexec`) را نصب کنید و Proxy Workbench را دوباره اجرا کنید.
- **WireGuard موقت فایل را رد می‌کند.** `chmod 600 file.conf` را اجرا کنید، دسترسی LAN به درگاه را ببندید و دستورهای `PreUp`/`PostUp` یا فیلدهای AmneziaWG را حذف کنید. برای AmneziaWG از گام‌های بخش **اینترنت** در بالا استفاده کنید.
- **کلیدها را خصوصی نگه دارید.** هرگز فایل `.conf` یا کلیدهایش را در گفتگوها یا گزارش‌های عمومی نفرستید.

چیزی کار نمی‌کند؟ از یک هوش مصنوعی بپرسید یا در [Telegram](https://t.me/david1799) یا [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) برای پروژه بنویسید.
