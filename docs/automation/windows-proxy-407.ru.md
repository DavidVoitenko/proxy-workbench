---
layout: guide
lang: ru
title: "Когда рабочий прокси просит учётную запись Windows (407 NTLM / Negotiate)"
description: "Как понять, что прокси требует NTLM или Negotiate, без ввода и сохранения пароля, и что делать дальше."
entrance: proxies
order: 27
---

# Когда рабочий прокси просит учётную запись Windows (407 NTLM / Negotiate)

[In English](windows-proxy-407.md)

Рабочий прокси часто отвечает `HTTP 407 Proxy Authentication Required` с заголовком `NTLM` или `Negotiate`. Proxy Workbench **не спрашивает и не хранит ваш пароль Windows**.

Проверить, что именно просит прокси, можно одной командой (`http://HOST:PORT`, пароль не запрашивается и не отправляется):

```sh
proxy-workbench tools check-proxy --proxy http://proxy.company.example:8080
```

Флаг `--json` выводит результат в формате JSON. Если передать `user:password@` в адресе, команда сразу откажется без подключения.

## Что означает ответ

- **Negotiate (Kerberos).** Используйте режим [Kerberos PAC](../gateway/corporate-pac.md). Он работает с одобренным HTTPS-прокси для указанных сервисов на порту 443, берёт текущий билет вашей сессии без сохранения пароля в файлах и открывает локальный порт с разовым ключом (`local_user` и `local_key`).
- **NTLM (или Negotiate с NTLMSSP).** Большинство консольных программ не умеют NTLM. Не вписывайте пароль Windows в переменные окружения или файлы настроек. Попросите ИТ-отдел включить Kerberos (Negotiate) или выдать одобренный локальный прокси без NTLM. Подробнее: [использование в компании](../start/use-at-work.ru.md).
- **Basic.** Прокси просит обычный логин и пароль, а не учётную запись Windows. Добавьте его в **Источники →** [Мои прокси](../proxies/personal.ru.md) и откройте локальный порт без пароля для инструментов.

Не получилось? Спросите ИИ или напишите проекту в [Telegram](https://t.me/david1799) или на [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
