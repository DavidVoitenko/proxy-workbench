---
layout: guide
lang: ur
title: "Apple آلات کے لیے اپنا IKEv2 سرور"
description: "Apple آلات کے لیے اپنا IKEv2 سرور · iPhone, iPad, Mac, Apple TV · strongSwan, Debian / Ubuntu, SSH, UDP 500/4500"
entrance: open
order: 14.95
---

# Apple آلات کے لیے اپنا IKEv2 سرور

[English](iphone-own-server.md)

iPhone · iPad · Mac · Apple TV

## 1. Debian / Ubuntu · systemd · SSH · UDP 500/4500

فنگرپرنٹ ہوسٹنگ پینل سے ملائیں۔ پتہ، SSH کلید کی فائل کا راستہ اور سرور کی عوامی کلید بدلیں۔ تنصیب کی تصدیق سے پہلے تبدیلیاں پڑھیں۔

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

اسی وائی فائی پر کوڈ اسکین کریں۔ کسی کو نہ دکھائیں۔ VPN کی ترتیبات سے جڑیں۔ صرف دستی طور پر جڑنے کے لیے پروفائل بناتے وقت `--no-always` شامل کریں۔

```sh
proxy-workbench unblock ikev2 profile iPhone --page
```

اگر آپ کا IKEv2 سرور `.mobileconfig` فائل دیتا ہے تو اسے **Safari** میں کھولیں (دوسرے براؤزر صرف فائل محفوظ کرتے ہیں)، **Allow** پر ٹیپ کریں، اور 8 منٹ کے اندر **Settings → Profile Downloaded → Install** کھولیں ([Apple](https://support.apple.com/102400))۔

- Mac · `proxy-workbench unblock ikev2 add Mac --platform mac --output mac.mobileconfig` → System Settings → General → Device Management
- Apple TV · `proxy-workbench unblock ikev2 add TV --platform appletv --output tv.mobileconfig` → Apple Configurator / MDM

## 3. VPN · iPhone

```sh
proxy-workbench unblock ikev2 status
proxy-workbench unblock ikev2 devices
```

iPhone کی رسائی واپس لینے کے لیے VPN منقطع کریں، پروفائل ہٹائیں اور آخری کمانڈ چلائیں۔

```sh
proxy-workbench unblock ikev2 revoke iPhone
```

[iPhone کا اندرونی VPN: یہ کیا کر سکتا ہے اور کیا نہیں](iphone-built-in-vpn.ur.md) · [iPhone پر ایسا VPN جو خود سرور بدلتا ہے](iphone-auto-switch.ur.md)

کچھ کام نہیں کر رہا؟ AI سے پوچھیں یا [Telegram](https://t.me/david1799) یا [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) پر پروجیکٹ کی ٹیم کو لکھیں۔
