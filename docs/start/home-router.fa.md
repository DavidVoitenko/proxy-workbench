---
layout: guide
lang: fa
title: "آماده کردن فایل مسیریاب برای سرور VPN خودتان"
description: "یک نمایهٔ WireGuard برای شش خانوادهٔ مسیریاب یا نمایهٔ VLESS برای OpenClash بسازید. فایل را آفلاین بررسی کنید و راه بازگشت داشته باشید."
entrance: open
order: 34.1
---

# آماده کردن فایل مسیریاب برای سرور VPN خودتان

[English](home-router.md)

به [سرور خودتان](own-server.fa.md) و یک نمایهٔ کلاینت جداگانه برای مسیریاب نیاز دارید. از همان کلاینت WireGuard هم‌زمان روی گوشی استفاده نکنید. فهرست‌های عمومی و رایگان را روی مسیریاب نگذارید. این فرمان فقط یک فایل محلی می‌گیرد و نمی‌تواند تأیید کند چه کسی صاحب سرور است.

## آماده کردن فایل

1. **ابتدا یک نسخهٔ پشتیبان روی رایانه ذخیره کنید.** DNS، مسیرها (routes)، قاعده‌های دستگاه‌ها و تنظیمات VPN فعلی را یادداشت کنید. هنگام آزمایش، اتصال سیمی به مسیریاب را نگه دارید. از یک نام نمایهٔ تازه استفاده کنید.
2. روی Linux یا macOS که Proxy Workbench روی آن نصب است، نمایهٔ شخصی خودتان را با نام `input.conf` در یک پوشهٔ محلی خصوصی ذخیره کنید. حداکثر اندازه 16 KiB است. از یک فایل معمولی استفاده کنید و کلید را در خط فرمان ننویسید.
3. نامی را از ستون اول جدول پایین انتخاب کنید. مثلاً برای Keenetic این فرمان را اجرا کنید:

   ```sh
   chmod 600 input.conf
   python -m proxy_workbench.vpn.home_router --own-server keenetic input.conf router-kit
   ```

4. پیش از وارد کردن فایل، `router-kit/steps.txt` را باز کنید. برنامه نمایه را آفلاین بررسی می‌کند، فایل واردکردنی را با مجوز `0600` می‌نویسد و تغییری در مسیریاب نمی‌دهد. هر بار یک پوشهٔ تازه انتخاب کنید. پوشه و نسخهٔ پشتیبان را خصوصی نگه دارید.

WireGuard به یک فایل کلاینت استاندارد با یک interface، یک peer، یک نشانی IPv4 و `AllowedIPs = 0.0.0.0/0` نیاز دارد. اگر نشانی IPv6 اضافه می‌کنید، `::/0` را هم همراهش بگذارید. یک نمایهٔ فقط IPv4 هم می‌تواند `::/0` را فهرست کند تا ترافیک IPv6 تونل را دور نزند. اسکریپت‌ها، دامنه‌های جست‌وجو، AmneziaWG و مسیرهای هم‌پوشان رد می‌شوند. برنامه یک فایل تمیز `home.conf` می‌نویسد و دوباره آن را می‌خواند. پیش از وارد کردن، پشتیبانی مدل خودتان از IPv6، DNS و کادرهای اضافه را بررسی کنید.

VLESS برای `openwrt` همراه با [OpenClash](https://github.com/vernesong/OpenClash) و هستهٔ سازگار Mihomo است. یک پیوند VLESS تکی با بررسی گواهی TLS یا Reality را در فایل ورودی ذخیره کنید. فرمان، فایل `home.yaml` را می‌سازد. در OpenClash از **Config Manage → Upload** استفاده کنید. پیش از روشن کردن، تنظیمات مسیریابی و DNS آن را بررسی کنید. این بسته جداگانه برای OpenWrt است و هیچ گزینهٔ دیگری در جدول زیر VLESS را در این فرمان نمی‌پذیرد.

## کجا WireGuard را وارد کنید

از راهنمای سازنده برای مدل خودتان استفاده کنید. اگر کلاینت نام‌برده یا گزینهٔ وارد کردن وجود ندارد، همین‌جا متوقف شوید.

| نام | وارد کردن و مسیریابی |
| --- | --- |
| `openwrt` | [OpenWrt](https://openwrt.org/docs/guide-user/services/vpn/wireguard/client) با [LuCI WireGuard](https://github.com/openwrt/luci/blob/master/protocols/luci-proto-wireguard/htdocs/luci-static/resources/protocol/wireguard.js). در Network → Interfaces یک رابط WireGuard VPN با نام `pwhome` اضافه کنید. از Load configuration استفاده کنید. ناحیهٔ دیوار آتش (firewall zone)، forwarding و Route Allowed IPs را بررسی کنید. یک مسیر پیش‌فرض می‌تواند کل خانه را تحت تأثیر قرار دهد. |
| `keenetic` | [KeeneticOS](https://support.keenetic.com/peak/kn-2710/en/16937-wireguard-vpn.html) با WireGuard. در Other connections → WireGuard گزینهٔ Import from a file را انتخاب کنید. [دسترسی اینترنت از راه تونل](https://support.keenetic.com/peak/kn-2710/en/21424-internet-access-through-a-wireguard-vpn-tunnel.html) و اولویت اتصال‌ها را بررسی کنید. |
| `mikrotik` | [RouterOS](https://manual.mikrotik.com/docs/virtual-private-networks/wireguard/) با `wg-import config-file`. فایل `home.conf` را در Files بارگذاری کنید و سپس فرمان وارد کردن داخل `steps.txt` را اجرا کنید. پس از وارد کردن، فایل بارگذاری‌شده را پاک کنید. نشانی رابط، مسیرها، دیوار آتش و source NAT را بررسی کنید. وارد کردن به‌تنهایی تلویزیون را مسیریابی نمی‌کند. |
| `asus-merlin` | [Asuswrt-Merlin](https://www.asuswrt-merlin.net/changelog) با WireGuard Client. در VPN → VPN Client گزینهٔ WireGuard را برگزینید، فایل را وارد کنید و قاعدهٔ دستگاه را در VPN Director تنظیم کنید. |
| `gl-inet` | [سیستم‌عامل GL.iNet 4](https://docs.gl-inet.com/router/en/4/interface_guide/wireguard_client/). در VPN → WireGuard Client یک نمایه به‌صورت دستی اضافه کنید و فایل را بارگذاری کنید. نمایه و دستگاه‌ها را در VPN Dashboard انتخاب کنید. |
| `fritzbox` | [FRITZ!OS با وارد کردن WireGuard ارائه‌دهنده](https://fritz.com/en/apps/knowledge-base/FRITZ-Box-7590/3688_Setting-up-a-WireGuard-connection-to-a-VPN-provider-in-the-FRITZ-Box/). در Internet → Permit Access → VPN (WireGuard) یک اتصال شبکه اضافه کنید. برای سمت مقابل یک پیکربندی موجود انتخاب کنید و فایل را وارد کنید. بررسی کنید کدام دستگاه‌ها از آن استفاده خواهند کرد. |

## بررسی و بازگرداندن

پیش از روشن کردن، DNS، IPv6 و گزینهٔ بستن ترافیک هنگام قطع شدن تونل را بررسی کنید. وگرنه مسیریاب ممکن است ترافیک را مستقیم بفرستد. اگر شد، اول با یک دستگاه شروع کنید. [نشانی آن را بررسی کنید](check-connection.fa.md) و مطمئن شوید وقتی سرور VPN را قطع می‌کنید یک صفحهٔ تازه دیگر باز نمی‌شود.

برای بازگرداندن، قاعدهٔ تازهٔ دستگاه را پاک کنید، نمایهٔ تازه را خاموش و حذف کنید و سپس مسیرها، دیوار آتش و DNS اصلی را برگردانید. در OpenWrt، فرمان `ifdown pwhome` فقط رابطی را که با آن نام ساخته‌اید متوقف می‌کند. برای OpenClash آن را متوقف کنید و فایل و حالت قبلی‌اش را برگردانید. در MikroTik پیش از غیرفعال کردن، نام رابط را بررسی کنید. بازگرداندن کل نسخهٔ پشتیبان تغییرات بعدی را هم برمی‌گرداند و مسیریاب را دوباره راه‌اندازی می‌کند. اول مراحل جداگانهٔ `steps.txt` را بخوانید.

چیزی کار نمی‌کند؟ از یک هوش مصنوعی بپرسید یا در [Telegram](https://t.me/david1799) یا [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) به پروژه پیام بدهید.
