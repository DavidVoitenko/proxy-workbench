---
layout: guide
lang: az
title: "Apple cihazları üçün öz IKEv2 serveriniz"
description: "Apple cihazları üçün öz IKEv2 serveriniz · iPhone, iPad, Mac, Apple TV · strongSwan, Debian / Ubuntu, SSH, UDP 500/4500"
entrance: open
order: 14.95
---

# Apple cihazları üçün öz IKEv2 serveriniz

[English](iphone-own-server.md)

iPhone · iPad · Mac · Apple TV

## 1. Debian / Ubuntu · systemd · SSH · UDP 500/4500

Barmaq izini hostinq paneli ilə tutuşdurun. Ünvanı, SSH açarının yolunu və serverin açıq açarını əvəz edin. Quraşdırmanı təsdiqləməzdən əvvəl plana baxın.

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

Kodu eyni Wi-Fi şəbəkəsində oxudun, başqasına göstərməyin. VPN ayarlarından qoşulun. Yalnız əllə qoşulmaq üçün profil yaradarkən `--no-always` əlavə edin.

```sh
proxy-workbench unblock ikev2 profile iPhone --page
```

IKEv2 serveriniz sizə `.mobileconfig` faylı verirsə, onu **Safari**-də açın (digər brauzerlər faylı yalnız saxlayır), **Allow** düyməsinə toxunun və 8 dəqiqə ərzində **Settings → Profile Downloaded → Install** bölməsini açın ([Apple](https://support.apple.com/102400)).

- Mac · `proxy-workbench unblock ikev2 add Mac --platform mac --output mac.mobileconfig` → System Settings → General → Device Management
- Apple TV · `proxy-workbench unblock ikev2 add TV --platform appletv --output tv.mobileconfig` → Apple Configurator / MDM

## 3. VPN · iPhone

```sh
proxy-workbench unblock ikev2 status
proxy-workbench unblock ikev2 devices
```

iPhone girişini ləğv etmək üçün VPN-i ayırın, profili silin və son əmri işlədin.

```sh
proxy-workbench unblock ikev2 revoke iPhone
```

[iPhone-un daxili VPN-i: nəyi bacarır və nəyi bacarmır](iphone-built-in-vpn.az.md) · [Serveri özü dəyişən iPhone VPN-i](iphone-auto-switch.az.md)

Nəsə işləmir? Süni intellektdən soruşun və ya [Telegram](https://t.me/david1799) və ya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) vasitəsilə layihəyə yazın.
