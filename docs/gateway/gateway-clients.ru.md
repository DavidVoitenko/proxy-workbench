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

Каждый пример читает до трёх необязательных переменных окружения и оставляет проверку TLS включённой:

- `PROXY_WORKBENCH_GATEWAY` по умолчанию равен `http://127.0.0.1:8899` (без логина и пароля в адресе).
- `PROXY_WORKBENCH_GATEWAY_TOKEN` нужен только если у вашего шлюза задан пароль. Все четыре примера отправляют имя пользователя `workbench`, которое принимает защищённый паролем личный порт.
- `PROXY_WORKBENCH_TEST_URL` заменяет `https://example.com/` другим адресом HTTP или HTTPS (удобно для локальных проверок).

OpenJDK по умолчанию отключает обычную проверку подлинности (Basic) для HTTPS-туннелей через прокси. Поэтому `GatewayClient.java` при запуске сбрасывает `jdk.http.auth.tunneling.disabledSchemes` для своей JVM и отвечает только на запросы указанного адреса и порта шлюза. Используйте доверенный местный шлюз, потому что Basic передаёт обратимый пароль.

Не вписывайте пароли и токены прямо в код. Настройка автоматической смены адреса за шлюзом описана на странице [Менять адрес шлюза](gateway-rotation.ru.md).

Не получилось? Спросите ИИ или напишите проекту в [Telegram](https://t.me/david1799) или на [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
