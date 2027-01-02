---
layout: guide
lang: kk
title: "Apple құрылғыларына арналған жеке IKEv2 сервері"
description: "Apple құрылғыларына арналған жеке IKEv2 сервері · iPhone, iPad, Mac, Apple TV · strongSwan, Debian / Ubuntu, SSH, UDP 500/4500"
entrance: open
order: 14.95
---

# Apple құрылғыларына арналған жеке IKEv2 сервері

[English](iphone-own-server.md)

iPhone · iPad · Mac · Apple TV

## 1. Debian / Ubuntu · systemd · SSH · UDP 500/4500

Саусақ ізін хостинг панеліндегі мәнмен салыстырыңыз. Мекенжайды, SSH кілтінің жолын және сервердің ашық кілтін ауыстырыңыз. Орнатуды растамас бұрын жоспарды оқыңыз.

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

Кодты сол Wi-Fi желісінде сканерлеңіз, ешкімге көрсетпеңіз. VPN баптауларынан қосылыңыз. Тек қолмен қосылу үшін профиль жасағанда `--no-always` қосыңыз.

```sh
proxy-workbench unblock ikev2 profile iPhone --page
```

IKEv2 серверіңіз `.mobileconfig` файлын берсе, оны **Safari** ішінде ашыңыз (басқа браузерлер файлды тек сақтайды), **Allow** түймесін түртіп, 8 минут ішінде **Settings → Profile Downloaded → Install** бөлімін ашыңыз ([Apple](https://support.apple.com/102400)).

- Mac · `proxy-workbench unblock ikev2 add Mac --platform mac --output mac.mobileconfig` → System Settings → General → Device Management
- Apple TV · `proxy-workbench unblock ikev2 add TV --platform appletv --output tv.mobileconfig` → Apple Configurator / MDM

## 3. VPN · iPhone

```sh
proxy-workbench unblock ikev2 status
proxy-workbench unblock ikev2 devices
```

iPhone рұқсатын қайтарып алу үшін VPN байланысын үзіп, профильді жойыңыз да, соңғы пәрменді орындаңыз.

```sh
proxy-workbench unblock ikev2 revoke iPhone
```

[iPhone-дағы кіріктірілген VPN: ол не істей алады және не істей алмайды](iphone-built-in-vpn.kk.md) · [iPhone-да серверді өзі ауыстыратын VPN](iphone-auto-switch.kk.md)

Бірдеңе істемей тұр ма? Жасанды интеллектіден сұраңыз немесе жобаға [Telegram](https://t.me/david1799) не [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) арқылы жазыңыз.
