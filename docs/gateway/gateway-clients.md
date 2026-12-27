---
layout: guide
lang: en
title: "Local gateway client examples"
description: "Minimal Java, C#, PHP and Puppeteer examples that send a request through the local gateway."
entrance: proxies
order: 30
---

# Local gateway client examples

[Русский](gateway-clients.ru.md)

The folder `examples/gateway-clients/` contains four short examples that send one HTTPS request through the local Proxy Workbench gateway at `http://127.0.0.1:8899`.

## Available examples

| File | Runtime | Third-party packages | Command |
| --- | --- | --- | --- |
| `examples/gateway-clients/GatewayClient.java` | JDK 11+ | None | `java GatewayClient.java` |
| `examples/gateway-clients/GatewayClient.cs` | .NET 6+ | None | Copy into a console project and run `dotnet run` |
| `examples/gateway-clients/gateway_client.php` | PHP 8+ with `ext-curl` | None | `php gateway_client.php` |
| `examples/gateway-clients/puppeteer.mjs` | Node 18+ | `puppeteer` | `node puppeteer.mjs` |

## Settings

Every example reads two optional environment variables and leaves TLS verification enabled:

- `PROXY_WORKBENCH_GATEWAY` defaults to `http://127.0.0.1:8899`.
- `PROXY_WORKBENCH_GATEWAY_TOKEN` is used only when your gateway requires a password.

Never hardcode tokens in source files. To configure automatic exit switching behind the gateway, see [Change the address of the gateway](gateway-rotation.md).

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
