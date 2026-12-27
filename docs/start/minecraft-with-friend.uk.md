---
layout: guide
lang: uk
title: "Гра в Minecraft із другом"
description: "Залиште комп’ютер увімкненим. Замість HOST укажіть доступну ззовні адресу. Перегляд не відкриває портів. За CGNAT може знадобитися посередник."
entrance: open
order: 34.5
---

# Гра в Minecraft із другом

[English](minecraft-with-friend.md)

Java · `--preset minecraft_java` → `10.66.0.1:25565` (TCP)

LAN · `--port 51234` → `10.66.0.1:51234`

Bedrock · `--preset minecraft_bedrock` → `10.66.0.1:19132` (UDP)

## 1. WireGuard · UDP 51820

Залиште комп’ютер увімкненим. Замість HOST укажіть доступну ззовні адресу. Перегляд не відкриває портів. За CGNAT може знадобитися посередник.

```sh
proxy-workbench peers presets
proxy-workbench peers preview --preset minecraft_java --endpoint HOST:51820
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

[Сервер Minecraft не пускає з VPN або проксі](minecraft.uk.md) · [Домашній інтернет у подорожі](home-exit.uk.md)

Щось не працює? Запитайте ШІ або напишіть проєкту в [Telegram](https://t.me/david1799) чи на [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
