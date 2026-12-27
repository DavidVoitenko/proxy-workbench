---
layout: guide
lang: tr
title: "Apple aygıtları için kendi IKEv2 sunucunuz"
description: "Apple aygıtları için kendi IKEv2 sunucunuz · iPhone, iPad, Mac, Apple TV · strongSwan, Debian / Ubuntu, SSH, UDP 500/4500"
entrance: open
order: 14.95
---

# Apple aygıtları için kendi IKEv2 sunucunuz

[English](iphone-own-server.md)

iPhone · iPad · Mac · Apple TV

## 1. Debian / Ubuntu · systemd · SSH · UDP 500/4500

Parmak izini barındırma paneliyle karşılaştırın. Adresi, SSH anahtarı yolunu ve sunucunun açık anahtarını değiştirin. Kurulumu onaylamadan önce planı inceleyin.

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

Kodu aynı Wi-Fi ağında tarayın ve kimseyle paylaşmayın. VPN ayarlarından bağlanın. Yalnızca elle bağlanmak için profil oluştururken `--no-always` ekleyin.

```sh
proxy-workbench unblock ikev2 profile iPhone --page
```

IKEv2 sunucunuz size bir `.mobileconfig` dosyası veriyorsa onu **Safari** ile açın (diğer tarayıcılar dosyayı yalnızca kaydeder), **İzin Ver** seçeneğine dokunun ve 8 dakika içinde **Ayarlar → Profil İndirildi → Yükle** yolunu izleyin ([Apple](https://support.apple.com/102400)).

- Mac · `proxy-workbench unblock ikev2 add Mac --platform mac --output mac.mobileconfig` → System Settings → General → Device Management
- Apple TV · `proxy-workbench unblock ikev2 add TV --platform appletv --output tv.mobileconfig` → Apple Configurator / MDM

## 3. VPN · iPhone

```sh
proxy-workbench unblock ikev2 status
proxy-workbench unblock ikev2 devices
```

iPhone erişimini iptal etmek için VPN bağlantısını kesin, profili silin ve son komutu çalıştırın.

```sh
proxy-workbench unblock ikev2 revoke iPhone
```

[iPhone'un yerleşik VPN'i: neler yapabilir, neler yapamaz](iphone-built-in-vpn.tr.md) · [iPhone’da sunucuyu otomatik değiştiren VPN](iphone-auto-switch.tr.md)

Bir şey çalışmıyor mu? Bir yapay zekâya sorun ya da [Telegram](https://t.me/david1799) veya [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) üzerinden projeye yazın.
