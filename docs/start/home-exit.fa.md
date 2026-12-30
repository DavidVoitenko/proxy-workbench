---
layout: guide
lang: fa
title: "استفاده از اینترنت خانه در سفر"
description: "رایانه را روشن بگذارید. به‌جای HOST نشانی قابل دسترس از بیرون را بنویسید. پیش‌نمایش درگاهی باز نمی‌کند. پشت CGNAT ممکن است به واسطه نیاز داشته باشید."
entrance: open
order: 34.3
---

# استفاده از اینترنت خانه در سفر

[English](home-exit.md)

ترافیک IPv4 از خانه می‌گذرد. IPv6 ممکن است مستقیم برود. در خانه انتقال بسته‌ها، NAT و DNS را تنظیم کنید.

`0.0.0.0/0` · DNS `10.66.0.1`

## 1. WireGuard · UDP 51820

رایانه را روشن بگذارید. به‌جای HOST نشانی قابل دسترس از بیرون را بنویسید. پیش‌نمایش درگاهی باز نمی‌کند. پشت CGNAT ممکن است به واسطه نیاز داشته باشید.

```sh
proxy-workbench peers presets
proxy-workbench peers preview --preset home_exit --endpoint HOST:51820
```

## 2. CODE → WireGuard

در همان رایانه ظرف دو دقیقه کد تأیید را به‌جای CODE بگذارید. وقتی فرمان دوم منتظر ورودی است دعوت یک‌بارمصرف را وارد کنید.

```sh
proxy-workbench peers invite --confirm CODE
proxy-workbench peers claim --ticket-stdin
```

فقط نمایهٔ کاربر را محرمانه به دستگاه دیگر بفرستید. نمایهٔ بعدی را در خانه اعمال کنید. WireGuard و دیوار آتش را در دو طرف تنظیم کنید. ارتباط مستقیم خارج از VPN است.

```sh
proxy-workbench peers wg-host
```

## 3. PEER_ID

تونل را قطع کنید. شناسهٔ دستگاه را به‌جای PEER_ID بگذارید. پس از لغو یا انقضا نمایهٔ تازه را در خانه اعمال کنید.

```sh
proxy-workbench peers status --json
proxy-workbench peers revoke --peer PEER_ID
proxy-workbench peers wg-host
```

[VPN برای کل خانه: کنسول، تلویزیون، iPhone](home-gateway.fa.md) · [راه‌اندازی سرور خودتان](own-server.fa.md)

چیزی کار نمی‌کند؟ از هوش مصنوعی بپرسید یا در [Telegram](https://t.me/david1799) یا [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) به تیم پروژه پیام بدهید.
