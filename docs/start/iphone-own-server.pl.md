---
layout: guide
lang: pl
title: "Własny serwer IKEv2 dla urządzeń Apple"
description: "Własny serwer IKEv2 dla urządzeń Apple · iPhone, iPad, Mac, Apple TV · strongSwan, Debian / Ubuntu, SSH, UDP 500/4500"
entrance: open
order: 14.95
---

# Własny serwer IKEv2 dla urządzeń Apple

[English](iphone-own-server.md)

iPhone · iPad · Mac · Apple TV

## 1. Debian / Ubuntu · systemd · SSH · UDP 500/4500

Porównaj odcisk klucza z panelem hostingu. Podstaw adres, ścieżkę klucza SSH i klucz publiczny serwera. Przeczytaj plan przed zatwierdzeniem instalacji.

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

Zeskanuj kod w tej samej sieci Wi-Fi. Zachowaj go dla siebie. Połącz się w ustawieniach VPN. Aby łączyć się tylko ręcznie, dodaj `--no-always` przy tworzeniu profilu.

```sh
proxy-workbench unblock ikev2 profile iPhone --page
```

Jeśli Twój serwer IKEv2 daje plik `.mobileconfig`, otwórz go w **Safari** (inne przeglądarki tylko zapisują plik), naciśnij **Zezwól**, a w ciągu 8 minut otwórz **Ustawienia → Pobrano profil → Zainstaluj** ([Apple](https://support.apple.com/102400)).

- Mac · `proxy-workbench unblock ikev2 add Mac --platform mac --output mac.mobileconfig` → System Settings → General → Device Management
- Apple TV · `proxy-workbench unblock ikev2 add TV --platform appletv --output tv.mobileconfig` → Apple Configurator / MDM

## 3. VPN · iPhone

```sh
proxy-workbench unblock ikev2 status
proxy-workbench unblock ikev2 devices
```

Aby odebrać dostęp iPhone’owi, rozłącz VPN, usuń profil i wykonaj ostatnie polecenie.

```sh
proxy-workbench unblock ikev2 revoke iPhone
```

[Wbudowany VPN na iPhonie: co potrafi, a czego nie](iphone-built-in-vpn.pl.md) · [VPN na iPhonie, który sam zmienia serwer](iphone-auto-switch.pl.md)

Coś nie działa? Zapytaj AI albo napisz do projektu na [Telegramie](https://t.me/david1799) lub [GitHubie](https://github.com/DavidVoitenko/proxy-workbench/discussions).
