---
layout: guide
lang: fa
title: "دسترسی از راه دور به رایانهٔ خانه"
description: "رایانه را روشن بگذارید. به‌جای HOST نشانی قابل دسترس از بیرون را بنویسید. پیش‌نمایش درگاهی باز نمی‌کند. پشت CGNAT ممکن است به واسطه نیاز داشته باشید."
entrance: open
order: 34.4
---

# دسترسی از راه دور به رایانهٔ خانه

[English](home-pc-remote.md)

Moonlight · `--preset moonlight` → `10.66.0.1`

Steam Link · `--preset steam_link` → `10.66.0.1`

TCP · `--preset single --port 3389 --protocol tcp`

## 1. WireGuard · UDP 51820

رایانه را روشن بگذارید. به‌جای HOST نشانی قابل دسترس از بیرون را بنویسید. پیش‌نمایش درگاهی باز نمی‌کند. پشت CGNAT ممکن است به واسطه نیاز داشته باشید.

```sh
proxy-workbench peers presets
proxy-workbench peers preview --preset moonlight --endpoint HOST:51820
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

[استفاده از اینترنت خانه در سفر](home-exit.fa.md) · [بازی Minecraft با یک دوست](minecraft-with-friend.fa.md)

چیزی کار نمی‌کند؟ از هوش مصنوعی بپرسید یا در [Telegram](https://t.me/david1799) یا [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) به تیم پروژه پیام بدهید.
