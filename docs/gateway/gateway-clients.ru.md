---
layout: guide
lang: ru
title: "Примеры клиентов для местного шлюза"
description: "Короткие примеры на Java, C#, PHP и Puppeteer для запроса через местный шлюз."
entrance: proxies
order: 30
---

# Примеры клиентов для местного шлюза

[English](gateway-clients.md)

В папке `examples/gateway-clients/` лежат четыре коротких примера, которые отправляют один HTTPS-запрос через местный шлюз Proxy Workbench на `http://127.0.0.1:8899`.

## Какие примеры есть

| Файл | Среда | Сторонние пакеты | Запуск |
| --- | --- | --- | --- |
| `examples/gateway-clients/GatewayClient.java` | JDK 11+ | Нет | `java GatewayClient.java` |
| `examples/gateway-clients/GatewayClient.cs` | .NET 6+ | Нет | Скопируйте в консольный проект и выполните `dotnet run` |
| `examples/gateway-clients/gateway_client.php` | PHP 8+ с `ext-curl` | Нет | `php gateway_client.php` |
| `examples/gateway-clients/puppeteer.mjs` | Node 18+ | `puppeteer` | `node puppeteer.mjs` |

## Настройки

Каждый пример читает переменные окружения, если вы их задали, и оставляет проверку TLS включённой:

- `PROXY_WORKBENCH_GATEWAY` — адрес шлюза без логина и пароля, по умолчанию `http://127.0.0.1:8899`.
- `PROXY_WORKBENCH_GATEWAY_TOKEN` — пароль, если он у шлюза есть. Имя пользователя `workbench` примеры называют сами.
- `PROXY_WORKBENCH_TEST_URL` — страница, которую открыть вместо `https://example.com/`.

Java по умолчанию не отправляет пароль прокси, когда страница открывается по HTTPS. `GatewayClient.java` снимает этот запрет только для себя и называет пароль только вашему шлюзу. До шлюза пароль идёт без шифрования, поэтому подключайтесь так к шлюзу на своём компьютере или в своей домашней сети.

Не вписывайте пароли и токены прямо в код. Настройка автоматической смены адреса за шлюзом описана на странице [Менять адрес шлюза](gateway-rotation.ru.md).

Не получилось? Спросите ИИ или напишите проекту в [Telegram](https://t.me/david1799) или на [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
