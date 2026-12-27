---
layout: guide
lang: fa
title: "سرور شخصی IKEv2 برای دستگاه‌های اپل"
description: "سرور شخصی IKEv2 برای دستگاه‌های اپل · iPhone, iPad, Mac, Apple TV · strongSwan, Debian / Ubuntu, SSH, UDP 500/4500"
entrance: open
order: 14.95
---

# سرور شخصی IKEv2 برای دستگاه‌های اپل

[English](iphone-own-server.md)

iPhone · iPad · Mac · Apple TV

## 1. Debian / Ubuntu · systemd · SSH · UDP 500/4500

اثر انگشت را با پنل میزبانی تطبیق دهید. نشانی، مسیر کلید SSH و کلید عمومی سرور را جایگزین کنید. پیش از تأیید نصب، برنامهٔ تغییرات را بخوانید.

```sh
proxy-workbench unblock server host-key SERVER_IP
```

**1.** `preview`

```sh
proxy-workbench unblock ikev2 preview --host SERVER_IP --identity ~/.ssh/id_ed25519 --host-key "ssh-ed25519 AAAA..."
```

**2.** `install` · strongSwan

```sh
proxy-workbench unblock ikev2 install --host SERVER_IP --identity ~/.ssh/id_ed25519 --host-key "ssh-ed25519 AAAA..." --output iphone.mobileconfig
```

## 2. iPhone / iPad · QR

کد را در همان شبکهٔ وای‌فای اسکن کنید و به کسی نشان ندهید. از تنظیمات VPN وصل شوید. برای اتصال دستی هنگام ساخت نمایه `--no-always` را اضافه کنید.

```sh
proxy-workbench unblock ikev2 profile iPhone --page
```

اگر سرور IKEv2 شما فایل `.mobileconfig` می‌دهد، آن را در **Safari** باز کنید (مرورگرهای دیگر فقط فایل را ذخیره می‌کنند)، **Allow** را بزنید و ظرف 8 دقیقه مسیر **Settings → Profile Downloaded → Install** را باز کنید ([Apple](https://support.apple.com/102400)).

- Mac · `proxy-workbench unblock ikev2 add Mac --platform mac --output mac.mobileconfig` → System Settings → General → Device Management
- Apple TV · `proxy-workbench unblock ikev2 add TV --platform appletv --output tv.mobileconfig` → Apple Configurator / MDM

## 3. VPN · iPhone

```sh
proxy-workbench unblock ikev2 status
proxy-workbench unblock ikev2 devices
```

برای لغو دسترسی آیفون، VPN را قطع و نمایه را حذف کنید و فرمان آخر را اجرا کنید.

```sh
proxy-workbench unblock ikev2 revoke iPhone
```

[VPN داخلی iPhone: چه کاری می‌تواند و چه کاری نمی‌تواند انجام دهد](iphone-built-in-vpn.fa.md) · [VPN با تعویض خودکار سرور در iPhone](iphone-auto-switch.fa.md)

چیزی کار نمی‌کند؟ از هوش مصنوعی بپرسید یا در [Telegram](https://t.me/david1799) یا [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) به تیم پروژه پیام بدهید.
