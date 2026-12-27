---
layout: guide
lang: uk
title: "Власний сервер IKEv2 для пристроїв Apple"
description: "Власний сервер IKEv2 для пристроїв Apple · iPhone, iPad, Mac, Apple TV · strongSwan, Debian / Ubuntu, SSH, UDP 500/4500"
entrance: open
order: 14.95
---

# Власний сервер IKEv2 для пристроїв Apple

[English](iphone-own-server.md)

iPhone · iPad · Mac · Apple TV

## 1. Debian / Ubuntu · systemd · SSH · UDP 500/4500

Звірте відбиток із панеллю хостингу. Замініть адресу, шлях до ключа SSH і відкритий ключ сервера. Перегляньте план, перш ніж підтвердити встановлення.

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

Відскануйте код у тій самій мережі Wi-Fi. Нікому його не показуйте. Під’єднайтеся в налаштуваннях VPN. Щоб під’єднуватися лише вручну, додайте `--no-always` під час створення профілю.

```sh
proxy-workbench unblock ikev2 profile iPhone --page
```

Якщо ваш сервер IKEv2 видає файл `.mobileconfig`, відкрийте його в **Safari** (інші браузери лише зберігають файл), натисніть **Дозволити**, а протягом 8 хвилин відкрийте **Параметри → Профіль завантажено → Установити** ([Apple](https://support.apple.com/102400)).

- Mac · `proxy-workbench unblock ikev2 add Mac --platform mac --output mac.mobileconfig` → System Settings → General → Device Management
- Apple TV · `proxy-workbench unblock ikev2 add TV --platform appletv --output tv.mobileconfig` → Apple Configurator / MDM

## 3. VPN · iPhone

```sh
proxy-workbench unblock ikev2 status
proxy-workbench unblock ikev2 devices
```

Щоб відкликати доступ iPhone, від’єднайте VPN, видаліть профіль і виконайте останню команду.

```sh
proxy-workbench unblock ikev2 revoke iPhone
```

[Вбудований VPN на iPhone: що він може і чого не може](iphone-built-in-vpn.uk.md) · [VPN на iPhone, який сам змінює сервери](iphone-auto-switch.uk.md)

Щось не працює? Запитайте ШІ або напишіть проєкту в [Telegram](https://t.me/david1799) чи на [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
