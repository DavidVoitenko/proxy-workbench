# Переезд с Scrapoxy / Moving from Scrapoxy

[English](#english) · [Примеры / Examples](#examples)

Переносите только свои выгруженные списки и доступы, которые вам разрешено использовать. Здесь описана версия Proxy Workbench из этой рабочей копии. Импорт настроек, сессий или базы Scrapoxy и совместимость его API не предполагаются.

## Русский

1. **Подготовьте копию списка.** Оставьте протокол, адрес, порт и, если нужны, логин и пароль. Сохраните в UTF-8, до 1000 строк и 2 МиБ за один импорт. Выберите один из [примеров](#examples). Не загружайте пароли в публичные списки.
2. **Импортируйте через «Источники → Добавить свои прокси».** Проверьте числа и отклонённые строки. Выберите хранилище ОС, открытый зашифрованный файл или «Только на время сеанса» и подтвердите импорт. Два логина на одном адресе останутся отдельными записями. Добавьте к ним разные заметки без секретов. Для смены пароля используйте отдельное действие в [«Моих прокси»](personal.ru.md).
3. **Проверьте доступы.** Укажите разрешённый URL без секретов и проверьте выбранные строки. Для страны выхода включите локальное определение и используйте HTTPS-сервис, возвращающий один публичный IP текстом или в поле JSON `ip` либо `origin`. Нужна локальная база стран. Пустое поле означает, что страна неизвестна.
4. **Переключите один клиент.** Выберите один прошедший проверку доступ с паролем и нажмите «Запустить личный шлюз». Укажите в клиенте выданный адрес `127.0.0.1` и временный порт. Пароль провайдера использует сам шлюз. Любая программа на компьютере может подключиться без пароля. Проверьте работу до переноса остальных клиентов. Остановите шлюз, когда закончите.

**Личные доступы и публичный пул разделены.** Личный шлюз не переключается на публичные прокси при ошибке. Для ротации свежих адресов из опубликованного экспорта есть основной шлюз и [порты групп](group-ports.md). Фильтр группы учитывает страну адреса. Локальные порты групп доступны без пароля. На основном шлюзе можно задать отдельный пароль через `PROXY_WORKBENCH_GATEWAY_TOKEN`. Для закреплённых сессий параметр CLI `gateway --session-ttl 10` задаёт срок в минутах. Сам по себе он не создаёт сессию. При отказе адрес может смениться.

**Для интеграций.** В [шаблоне экспорта](export-templates.md) используйте `{scheme}://{host}:{port}` для адресов без реквизитов. Логин и пароль требуют явного подтверждения, после которого файл читается открытым текстом. [API Workbench](api.md) проверяет существующую коллекцию через `POST /v1/checks/check`. Используйте ключ API с правами на эту коллекцию и новый `Idempotency-Key` для каждого нового задания. Состояние доступно через `GET /v1/jobs/{id}?progress=true`. Это задание не проверяет записи из «Моих прокси».

## Examples

Вымышленные строки. Оба варианта описывают те же два доступа. В URI знак `@` внутри пароля записан как `%40`, в отдельной ячейке CSV он передаётся буквально.

These fictional examples describe the same two accounts. Choose one format. Encode `@` inside a URI password as `%40`. In a separate CSV cell, keep the literal `@`.

```text
https://demo-a:sample%40one@edge.invalid:8443
https://demo-b:sample%40two@edge.invalid:8443
```

```csv
protocol,host,port,username,password
https,edge.invalid,8443,demo-a,sample@one
https,edge.invalid,8443,demo-b,sample@two
```

## English

Use a copy of your own exported list and accounts you are authorized to use. This guide describes the current source checkout. It assumes no compatibility with Scrapoxy configuration files, saved sessions, databases or API calls.

1. **Prepare the file.** Keep the protocol, host, port and any required username and password. Use UTF-8, up to 1,000 lines and 2 MiB per import. Choose either [example format](#examples). Keep credentials out of public feeds.
2. **Open Sources → Add my proxies.** Review counts and rejected lines. Select the OS vault, an unlocked encrypted file or **This session only** and confirm. Two logins on the same endpoint remain separate. Use distinct notes without secrets to tell them apart. Update an existing password with **Change password** in [My proxies](personal.md).
3. **Check the selected accounts.** Use an authorized URL without secrets. For exit country, enable local lookup and use an HTTPS target that returns one public IP as text or in a JSON field named `ip` or `origin`. This requires a local country database. A blank country means unknown.
4. **Switch one client first.** Select one passing account with credentials and choose **Start private gateway**. Use the displayed `127.0.0.1` address and temporary port. The gateway handles provider authentication. Any application on your computer can use this listener without a password. Test the client before switching others. Stop the listener when finished.

**Private accounts and public pools stay separate.** A failed private connection never falls back to public proxies. For rotation across fresh published addresses, use the main gateway or [group ports](group-ports.md). Group country filters use the endpoint country. Local group ports require no password. For one password-protected main gateway, set `PROXY_WORKBENCH_GATEWAY_TOKEN` before launch. For sticky sessions, the CLI option `gateway --session-ttl 10` sets the lifetime in minutes. It does not create a session by itself. Failover can change the address.

**For integrations.** Use `{scheme}://{host}:{port}` in an [export template](export-templates.md) for addresses without credentials. Including login details requires explicit confirmation and produces a readable plaintext file. The [Workbench API](api.md) checks an existing collection with `POST /v1/checks/check`. Use an API key scoped to that collection and a fresh `Idempotency-Key` for each new job. Poll `GET /v1/jobs/{id}?progress=true` for progress. This job does not check entries from **My proxies**.
