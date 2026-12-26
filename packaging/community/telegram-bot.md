# Бот Proxy Workbench в Telegram

Для ответов в чате выберите один способ запуска на одного бота. Для открытого списка подойдёт Cloudflare Workers. Для своих серверов запустите программу на компьютере. Если нужна только кнопка Mini App, перейдите к последнему разделу.

[English setup](#english-setup) · [Инструкция для iPhone](../../docs/start/iphone-telegram.ru.md)

## Открытый список на Cloudflare Workers за 10 минут

1. В официальном **@BotFather** отправьте `/newbot`, выберите имя и короткое имя с окончанием `bot`. В `/setjoingroups` нажмите **Disable**. Сохраните токен как пароль. Не вставляйте его в адрес, исходный код или команды.
2. В панели Cloudflare откройте **Workers & Pages**, выберите бесплатный план и создайте Worker с адресом на `workers.dev`. Отключите **Workers Logs**, трассировку и запись запросов. Удалите пример и вставьте целиком [worker.js](../telegram-bot/worker.js). Это один файл, сборка и сервер проекта не нужны.
3. В **Settings → Variables and Secrets** задайте два значения с типом **Secret**. В `BOT_TOKEN` вставьте токен от BotFather. Для `WEBHOOK_SECRET` создайте в менеджере паролей отдельную случайную строку из 40 латинских букв и цифр. В обычную текстовую переменную `WORKER_URL` вставьте HTTPS-адрес Worker без косой черты в конце. Сохраните изменения и нажмите **Deploy**.
4. В редакторе Worker на вкладке **HTTP** выберите **POST**, к адресу Worker добавьте `/enable`. В заголовок `X-Telegram-Bot-Api-Secret-Token` вставьте только значение `WEBHOOK_SECRET`. Отправьте пустой запрос. Ответ `200` означает, что Telegram принял адрес `/telegram`. Очистите заголовок. Токен бота остаётся в секретах Worker.
5. В личном чате отправьте `/start`. Проверьте время, число серверов и предупреждение. Смените страну. Ссылка в подписи и QR-код должны указывать на один профиль. На iPhone откройте кнопку в Safari и проверьте страну перед добавлением. Не объявляйте бота официальным до проверки на устройстве.
6. Чтобы отключить ответы, повторите шаг 4 с `/disable` и выключите Worker. При утечке токена отзовите его в BotFather. При замене секрета обновите его в Worker и повторите шаг 4.

Укажите в `/setdescription`, что бот отвечает на команды, а бесплатные серверы держат незнакомые люди. Перед публикацией задайте через `/setprivacypolicy` свою страницу с описанием обработки сообщений Telegram и Cloudflare. Политика статической страницы не описывает вашего бота.

Команды для `/setcommands` можно скопировать целиком. Кнопки в чате берут язык из Telegram.

```text
iphone - VPN на iPhone
android - Android
desktop - Компьютер
country - Сменить страну
proxy - Прокси для Telegram
help - Не работает
```

Время относится к последней проверке всего списка в `fresh.json`. Для стран бот показывает только варианты, которые есть на странице и в списке профилей. Если файл проверки недоступен, общий адрес остаётся, но число серверов не показывается. Если проверка была больше суток назад, бот предупреждает об этом. Бесплатный план Cloudflare имеет лимиты.

## Личный бот на компьютере

Нужны отдельный бот без webhook, установленный пакет Proxy Workbench для Python и системное хранилище паролей. По умолчанию опрос выключен. Для HTTPS должен быть уже настроен местный HTTP-прокси VPN на `127.0.0.1` или `localhost`. Программа не меняет прокси и не переходит на прямое соединение при обрыве.

1. В разделе **Интернет → Все способы и настройки → Близкие** выберите **Дать сервер или прислать замену**. Скопируйте ссылку на выбранный личный сервер или гостя. Предпочтите гостевой ключ, который можно отключить отдельно.
2. Выполните `python -m proxy_workbench.integrations.telegram_bot save`. В скрытое поле введите токен своего бота. Команда сохраняет его как пароль и не начинает опрос.
3. Выполните `python -m proxy_workbench.integrations.telegram_bot run`. Введите две латинские буквы страны, пробел и ссылку. Повторите для других стран. Первая ссылка будет основной. Можно добавить до 12 стран, по одной ссылке из «Близких» на каждую. Нажмите Enter на пустой строке.
4. Введите по одному новому случайному коду на человека, до 16 человек. Используйте от 16 до 64 латинских букв, цифр, `_` или `-`. Закончите пустой строкой. После сообщения о начале опроса передайте каждому его код лично. Не используйте пароль или код входа в Telegram.
5. Близкий человек отправляет вашему боту в личном чате `/start`, пробел и код. Первый чат занимает код. Бот даёт ссылку и QR-код выбранного сервера. Для очень длинных ссылок доступен только QR-код. Адреса серверов не передаются сайту. Через Telegram проходят сами ключи и коды. Если это не подходит, не пользуйтесь этим способом.
6. Получатель может закрыть свой доступ командой `/stop`. Для остановки и отзыва всех приглашений нажмите **Ctrl+C**. Через восемь часов сеанс заканчивается сам. При следующем запуске задайте новые коды. Чтобы удалить сохранённый пароль, после остановки выполните `python -m proxy_workbench.integrations.telegram_bot forget`. Для отзыва уже полученного ключа отключите гостя или замените ключ на самом сервере.

Бот отвечает только в личном чате. Он не ведёт журнал сообщений, имён и номеров. Для ограничений и проверки доступа в памяти остаются временные метки без открытых номеров. Предел составляет 12 запросов за минуту на человека. В Worker предел и защита от повторов действуют отдельно в каждой запущенной копии и сбрасываются при её перезапуске. Telegram, Cloudflare и получатели могут сохранить свою копию данных.

## English setup

Choose just one mode per bot. Create a bot with `/newbot` in the verified **@BotFather** and disable groups with `/setjoingroups`. Keep the token out of code, URLs and command arguments.

### Public list on a free Cloudflare Worker

1. In **Workers & Pages**, create a free Worker on `workers.dev`. Turn off **Workers Logs**, tracing and request recording. Replace the sample with the complete [worker.js](../telegram-bot/worker.js). No packages or project server are needed.
2. Under **Settings → Variables and Secrets**, add two **Secret** values. Use the BotFather token for `BOT_TOKEN` and a separate random string of 40 letters and digits for `WEBHOOK_SECRET`. Add the Worker's HTTPS origin without a trailing slash as the plain variable `WORKER_URL`. Save and deploy.
3. In the editor's **HTTP** tab, send an empty **POST** to the Worker URL followed by `/enable`. Set the header `X-Telegram-Bot-Api-Secret-Token` to the webhook secret. Clear the header afterwards. A `200` means Telegram accepted the webhook at `/telegram`. Repeat with `/disable` before turning the Worker off.
4. Try `/start`, `/iphone`, `/android`, `/desktop`, `/country`, `/proxy` and `/help` in a private chat. Compare the QR code with the profile link and check the country in Safari on an iPhone. The count is for the last list check. A missing count means the check was unavailable.
5. Before sharing, explain that strangers run the free servers. Set your own privacy notice with `/setprivacypolicy`. Include how Telegram and Cloudflare process messages. The Mini App description below covers only a menu without chat replies.

### Private bot on a computer

1. Use a separate bot without a webhook. Install the Proxy Workbench Python package. Polling is off by default and requires an existing local VPN HTTP proxy for HTTPS on `127.0.0.1` or `localhost`. There is no direct fallback.
2. Run `python -m proxy_workbench.integrations.telegram_bot save`. Enter the token at the hidden prompt to store it in the system password store.
3. Copy a personal or guest link from **Internet → All ways and settings → Family and friends**. Run `python -m proxy_workbench.integrations.telegram_bot run`. Enter a two-letter country code, a space and the link. Add up to 12 countries, one link each, default first. Finish with an empty line.
4. Enter up to 16 new one-time codes, one per person. Use 16 to 64 random letters, digits, underscores or hyphens. Finish with an empty line. Once polling starts, give each recipient their code privately. They send `/start` followed by a space and the code. The first chat claims it. Telegram handles the codes and server keys. Long links may only fit in the QR code.
5. A recipient can leave with `/stop`. **Ctrl+C** ends all grants. A session lasts up to eight hours. Use new codes next time. Run `python -m proxy_workbench.integrations.telegram_bot forget` after stopping to remove the token. To cancel a key already delivered, disable the guest or change the server key.

The bot keeps no chat log. Temporary access and rate checks stay in memory without raw account numbers. The limit of 12 requests per person per minute and duplicate checks apply per Worker instance and reset when it restarts. Telegram, Cloudflare and recipients may retain data.

For a menu alone, use **Configure Mini App** and `/setmenubutton` with `https://proxyworkbench.com/iphone.html`. This page needs no bot token and does not reply in chat.

[Read the iPhone guide](../../docs/start/iphone-telegram.md). Ask an AI or write to the project if you need help.

## Только Mini App без ответов в чате

Здесь **ключ бота (HTTP API Token) нигде не нужен**. Страница на GitHub Pages работает без него. Сохраните ключ у себя как пароль. Не вставляйте его в адрес страницы или в код. Описания ниже подходят только для этого режима.

### Готовые тексты для @BotFather

Проверены ограничения Telegram:
- имя бота: до 64 символов, **без слова `Telegram`** (требование правил для разработчиков ботов);
- короткое описание (`About`): до 120 символов;
- описание (`Description`): до 512 символов;
- в описании честно сказано, что бот не отвечает на `/start`, а серверы держат незнакомые люди.

### Русский (RU)

| Поле | Готовый текст | Длина |
| --- | --- | --- |
| **Имя бота (Name)** | `Proxy Workbench для iPhone` | 26 |
| **Короткое имя (Username)** | `ProxyWorkbenchBot` (или `pw_iphone_bot`, если занято; без слова `telegram`, должно оканчиваться на `bot`) | 17 |
| **Короткое описание (`About`)** | `Бесплатный открытый список VPN-серверов для iPhone. Без сервера, без регистрации. Нажмите кнопку меню.` | 102 |
| **Описание (`Description`)** | `Открывает страницу Proxy Workbench со свежим списком бесплатных VPN-серверов для iPhone. Выберите страну и бесплатное приложение из App Store (Karing, Hiddify или Happ), затем добавьте серверы через Safari. Бот работает без сервера и не отвечает на команду /start. Бесплатные серверы держат незнакомые люди: не вводите через них пароли и не открывайте банк. Страница не читает ваше имя или номер аккаунта.` | 406 |
| **Текст кнопки меню** | `Открыть серверы` | 15 |
| **Адрес страницы (Mini App URL)** | `https://proxyworkbench.com/iphone.ru.html` | 41 |
| **Политика конфиденциальности** | `https://proxyworkbench.com/privacy.ru.html` | 42 |

### English (EN)

| Field | Ready text | Length |
| --- | --- | --- |
| **Name** | `Proxy Workbench for iPhone` | 26 |
| **Username** | `ProxyWorkbenchBot` (same bot; must end in `bot`, no `telegram`) | 17 |
| **About** | `Free open VPN server list for iPhone. No backend, no account. Tap the menu button to open.` | 90 |
| **Description** | `Opens the Proxy Workbench page with a fresh list of free VPN servers for iPhone. Choose a country and a free App Store app (Karing, Hiddify or Happ), then add the list via Safari. This bot has no server and does not reply to /start. Strangers run free servers: do not enter passwords or open your bank through them. The page never reads your name or account ID.` | 360 |
| **Menu button text** | `Open servers` | 12 |
| **Mini App URL** | `https://proxyworkbench.com/iphone.html` | 38 |
| **Privacy Policy URL** | `https://proxyworkbench.com/privacy.html` | 39 |

### Точные шаги для Mini App в @BotFather

Откройте официального бота **@BotFather** (с синей галочкой проверки).

1. **Создайте бота**
   - Отправьте `/newbot`.
   - Вставьте имя: `Proxy Workbench для iPhone` (или `Proxy Workbench for iPhone`).
   - Вставьте username, оканчивающийся на `bot` (например, `ProxyWorkbenchBot`).
   - Для одной кнопки меню токен больше не понадобится.

2. **Задайте короткое описание (About)**
   - Отправьте `/setabouttext`.
   - Выберите своего бота.
   - Вставьте текст из строки `About` выше.

3. **Задайте описание (Description)**
   - Отправьте `/setdescription`.
   - Выберите своего бота.
   - Вставьте текст из строки `Description` выше.

4. **Подключите Main Mini App (кнопка в профиле бота)**
   - Отправьте `/mybots` и выберите своего бота.
   - Нажмите **Bot Settings** → **Configure Mini App** → **Enable Mini App**.
   - Когда @BotFather попросит URL, вставьте `https://proxyworkbench.com/iphone.ru.html` (или `https://proxyworkbench.com/iphone.html` для английской версии по умолчанию).

5. **Настройте кнопку меню рядом с полем ввода**
   - Отправьте `/setmenubutton`.
   - Выберите своего бота.
   - Вставьте тот же URL: `https://proxyworkbench.com/iphone.ru.html` (или `https://proxyworkbench.com/iphone.html`).
   - Вставьте текст кнопки: `Открыть серверы` (или `Open servers`).

6. **Укажите политику конфиденциальности**
   - Отправьте `/setprivacypolicy` (или откройте `/mybots` → ваш бот → **Bot Settings** → **Privacy Policy** / **Edit Privacy Policy**).
   - Вставьте `https://proxyworkbench.com/privacy.ru.html` (или `https://proxyworkbench.com/privacy.html`).

7. **Запретите добавлять бота в группы (по желанию, для безопасности)**
   - Отправьте `/setjoingroups`.
   - Выберите своего бота и нажмите **Disable**.

### Проверка перед публикацией ссылки

1. Откройте бота на настоящем iPhone и нажмите кнопку открытия Mini App.
2. Убедитесь, что цвета подстроились под тему Telegram (светлую и тёмную).
3. Нажмите **Добавить в Karing** (или Hiddify / Happ) и убедитесь, что открылся Safari с одной кнопкой и без данных Telegram в адресной строке.
4. Нажмите кнопку в Safari и подтвердите добавление подписки в приложении.
5. Проверьте, что после переезда сайта на другой домен адрес страницы обновлён в шагах 4 и 5, а политика в шаге 6.
6. Укажите единственную официальную ссылку на бота на сайте и в `docs/start/telegram*.md`, чтобы люди отличали его от двойников.

### Ограничения и правила

- Если Telegram заблокирован, Mini App не загрузится: на странице есть ссылка на бесплатные прокси для Telegram (`start/free-telegram-proxy.ru.md` и `.md`), а сама страница всегда открывается напрямую в Safari.
- Telegram вправе ограничить или удалить бота по общим правилам разработчиков ботов (например, если в имени есть слово `Telegram`, нет политики конфиденциальности или бот выдаёт себя за официальный сервис Telegram).
- В режиме одной кнопки бот не читает чат и не присылает ответы.

Не получилось? Спросите ИИ или напишите проекту.
