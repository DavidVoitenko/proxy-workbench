---
layout: guide
lang: uk
title: "Віддалений доступ до домашнього комп’ютера"
description: "Залиште комп’ютер увімкненим. Замість HOST укажіть доступну ззовні адресу. Перегляд не відкриває портів. За CGNAT може знадобитися посередник."
entrance: open
order: 34.4
---

# Віддалений доступ до домашнього комп’ютера

[English](home-pc-remote.md)

Moonlight · `--preset moonlight` → `10.66.0.1`

Steam Link · `--preset steam_link` → `10.66.0.1`

TCP · `--preset single --port 3389 --protocol tcp`

## 1. WireGuard · UDP 51820

Залиште комп’ютер увімкненим. Замість HOST укажіть доступну ззовні адресу. Перегляд не відкриває портів. За CGNAT може знадобитися посередник.

```sh
proxy-workbench peers presets
proxy-workbench peers preview --preset moonlight --endpoint HOST:51820
```

## 2. CODE → WireGuard

На тому самому комп’ютері протягом двох хвилин замініть CODE на код підтвердження. Коли друга команда чекатиме на введення, вставте одноразове запрошення.

```sh
proxy-workbench peers invite --confirm CODE
proxy-workbench peers claim --ticket-stdin
```

Передайте на інший пристрій приватним каналом лише профіль клієнта. Наступний профіль застосуйте вдома. Налаштуйте WireGuard і брандмауер з обох боків. Пряме з’єднання оминає VPN.

```sh
proxy-workbench peers wg-host
```

## 3. PEER_ID

Вимкніть тунель. Замініть PEER_ID на ідентифікатор пристрою. Після відкликання чи завершення строку застосуйте вдома новий профіль.

```sh
proxy-workbench peers status --json
proxy-workbench peers revoke --peer PEER_ID
proxy-workbench peers wg-host
```

[Домашній інтернет у подорожі](home-exit.uk.md) · [Гра в Minecraft із другом](minecraft-with-friend.uk.md)

Щось не працює? Запитайте ШІ або напишіть проєкту в [Telegram](https://t.me/david1799) чи на [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
