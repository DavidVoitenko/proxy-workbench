---
layout: guide
lang: ru
title: "Minecraft с другом по приглашению"
description: "Minecraft с другом · WireGuard · minecraft_java"
entrance: open
order: 34.5
---

# Minecraft с другом по приглашению

[English](minecraft-with-friend.md)

Для мира в локальной сети замените 51234 на номер из чата игры. Запустите мир перед подключением. Для общедоступного сервера см. [Minecraft](minecraft.ru.md).

Java · `--preset minecraft_java` → `10.66.0.1:25565` (TCP)

LAN · `--port 51234` → `10.66.0.1:51234`

Bedrock · `--preset minecraft_bedrock` → `10.66.0.1:19132` (UDP)

## 1. WireGuard · UDP 51820

Оставьте домашний компьютер включённым и не давайте ему уснуть. Вместо HOST укажите доступный извне адрес WireGuard. За NAT провайдера может понадобиться уже настроенный посредник (`--relay HOST:PORT` вместо `--endpoint`). Просмотр проверяет введённые данные. Он не открывает порты и не проверяет доступность. Если адрес не указать, профиль будет вести на этот же компьютер.

```sh
proxy-workbench peers presets
proxy-workbench peers preview --preset minecraft_java --endpoint HOST:51820
```

## 2. CODE → WireGuard

На том же домашнем компьютере с той же папкой данных замените CODE на код из плана в течение двух минут. Выполните команды по очереди. Когда вторая ждёт ввода, вставьте одноразовое приглашение. По умолчанию оно действует 15 минут.

```sh
proxy-workbench peers invite --confirm CODE
proxy-workbench peers claim --ticket-stdin
```

Передайте на другое устройство по закрытому каналу только полученный профиль клиента и добавьте его в WireGuard. Профиль из следующей команды оставьте на домашнем компьютере. Примените его там и ограничьте доступ в сетевом экране до подключения. Команды готовят настройки. Запуск WireGuard, маршруты и ограничения портов настраиваются отдельно. Прямая связь идёт мимо текущего VPN. Если это мешает защите, оставьте её выключенной.

```sh
proxy-workbench peers wg-host
```

## 3. PEER_ID

Выключите туннель. Найдите номер и подставьте его вместо PEER_ID. После отзыва или окончания срока примените обновлённый профиль дома или удалите устройство в WireGuard. Ранее установленная копия действует до обновления.

```sh
proxy-workbench peers status --json
proxy-workbench peers revoke --peer PEER_ID
proxy-workbench peers wg-host
```

Не получилось? Спросите ИИ или напишите проекту в [Telegram](https://t.me/david1799) или на [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
