# Version notifications

The app now [updates itself](auto-update.md), and its section is called **Updates**. The notifications below remain where the page runs without the desktop app, for example after `proxy-workbench gui`.

Open **How it works → Version notifications** to see your installed version.

- **Check now** asks GitHub once for the latest stable release. It leaves the daily setting unchanged.
- **Check GitHub daily** is off by default. When enabled, the running app checks when the last attempt is at least 24 hours old. Closing the browser tab can leave the app running. Clear the checkbox to stop scheduled checks.
- When a newer version is available, select the notice in the header or the macOS menu to read the release notes. **Download on GitHub** opens the project's release page. You choose the file and install it yourself.
- **Skip this version** hides the notice until a newer release appears. If a scheduled check fails, the app stays quiet. You can try again manually at any time.

## Privacy and local data

Each check sends one HTTPS GET request to `api.github.com/repos/DavidVoitenko/proxy-workbench/releases/latest`. GitHub sees the connecting IP address and ordinary request headers, including the product name. The request contains no installed version, device ID, proxy list, credentials or other workspace data. It ignores proxy settings from the environment and follows no redirects. Opening the release page is a separate browser action.

The data folder's `version-notice.json` stores the daily preference, last attempt time, release version, up to 8,192 characters of notes and the skipped version. Turning off daily checks clears the cached result and keeps the skipped version. The app ignores any result still in flight. If the file cannot be read, daily checks default to off.

[Privacy and responsible use](../privacy.md)

## Уведомления о версиях

Теперь программа [обновляется сама](auto-update.ru.md), и раздел называется **Обновления**. Уведомления ниже остались там, где страница работает без настольной программы, например после `proxy-workbench gui`.

В разделе **Как это работает → Уведомления о версиях** указан номер установленной версии.

- **Проверить сейчас** один раз запрашивает последний стабильный релиз на GitHub. Ежедневные проверки от этого не включаются.
- **Проверять GitHub раз в сутки** по умолчанию выключено. Если поставить галочку, работающая программа проверит релиз, когда с последней попытки пройдут сутки. После закрытия вкладки программа может продолжить работу. Чтобы отключить проверки, снимите галочку.
- Нажмите на уведомление в шапке или меню macOS, чтобы прочитать изменения. **Скачать на GitHub** открывает страницу релиза. Файл и способ установки выбираете вы.
- **Пропустить эту версию** скрывает уведомление до следующего релиза. Если фоновая проверка не удалась, программа не показывает предупреждений. Повторить проверку вручную можно в любой момент.

При проверке GitHub получает обычный HTTPS-запрос, видит IP-адрес подключения и название программы. Запрос не содержит номер установленной версии, идентификатор устройства, список прокси или учётные данные. Настройка, время последней попытки, номер релиза, текст изменений и пропущенная версия сохраняются в файле `version-notice.json` в папке данных. При отключении программа очищает результат проверки и запоминает пропущенную версию.

[Конфиденциальность и ответственное использование](../privacy.ru.md)

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).

Не получилось? Спросите ИИ или напишите проекту в [Telegram](https://t.me/david1799) или на [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
