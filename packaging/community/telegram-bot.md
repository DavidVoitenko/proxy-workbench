# Бот Proxy Workbench в Telegram

## Открытый список за 10 минут

Понадобятся Telegram и бесплатный аккаунт Cloudflare. Выберите отдельного бота. Для личных серверов и кнопки без ответов есть [другие способы](#другие-способы). [English setup](#english-setup)

1. **Создайте бота.** В официальном **@BotFather** отправьте `/newbot`. Задайте имя и короткое имя с окончанием `bot`. В ответ придут ссылка и токен. Храните токен как пароль. В `/setjoingroups` выберите бота и нажмите **Disable**.
2. **Откройте Cloudflare → Workers & Pages → Create → Worker.** Выберите бесплатный вариант. Отключите журналы и трассировку. В **Edit code** замените пример целиком содержимым [worker.js](../telegram-bot/worker.js). Нажмите **Deploy**. Скопируйте появившийся адрес на `workers.dev`.
3. **Задайте три значения** в **Settings → Variables and Secrets → Add**. Выберите тип **Secret** для `BOT_TOKEN` (токен от BotFather) и `WEBHOOK_SECRET` (отдельная случайная строка из 40 латинских букв и цифр). Для `WORKER_URL` выберите **Text** и укажите адрес Worker с `https://` без последней косой черты. После **Deploy** секреты скрыты.
4. **Включите ответы.** В редакторе откройте **HTTP**, выберите **POST**, добавьте к адресу Worker `/enable`. В **Headers** задайте `X-Telegram-Bot-Api-Secret-Token` со значением только из `WEBHOOK_SECRET`. Оставьте тело пустым и нажмите **Send**. Дождитесь `200` и очистите заголовок. [Если код другой](#если-код-другой).
5. **Проверьте чат.** Откройте ссылку от BotFather в Telegram и отправьте `/start`. Появятся имя Proxy Workbench, три шага и кнопки. Нажмите **Выбрать страну**, затем название. На месте списка появится кнопка **Добавить наш VPN**. Команды и оба описания бот задаёт сам.

## English setup

Allow about ten minutes. Use Telegram, a free Cloudflare account and a separate bot for the public list.

1. **Create your bot.** Send `/newbot` to the verified **@BotFather**. Pick a name and a username ending in `bot`. You will receive a link and a token. Keep the token like a password. Use `/setjoingroups`, select your bot and tap **Disable**.
2. **Go to Cloudflare → Workers & Pages → Create → Worker.** Choose the free option. Turn off logs and tracing. Under **Edit code**, replace the entire sample with [worker.js](../telegram-bot/worker.js). Click **Deploy**. Copy the new `workers.dev` address.
3. **Add three values** under **Settings → Variables and Secrets → Add**. Use **Secret** for `BOT_TOKEN` (the BotFather token) and `WEBHOOK_SECRET` (a separate random string of 40 letters and digits). Use **Text** for `WORKER_URL`, the Worker’s `https://` address without a trailing slash. Click **Deploy**. The secrets are now hidden.
4. **Turn on replies.** In the editor’s **HTTP** tab, choose **POST** and add `/enable` to the Worker address. Under **Headers**, set `X-Telegram-Bot-Api-Secret-Token` to the value of `WEBHOOK_SECRET` only. Leave the body empty and click **Send**. Wait for `200`, then clear the header. [Other responses](#other-responses).
5. **Check the chat.** Follow the link from BotFather and send `/start` privately. You should see Proxy Workbench, three steps and buttons. Tap **Choose a country**, then a name. The same message should now offer **Add our VPN**. The bot sets its commands and both descriptions for you.

## Без Cloudflare, на серверах Telegram

Бот проекта [@ProxyWorkbenchBot](https://t.me/ProxyWorkbenchBot) работает так. Нужен доступ к Telegram Serverless и Node.js 18 или новее.

1. В @BotFather откройте своего бота, затем **Serverless**, и включите переключатель.
2. В папке `packaging/telegram-bot/serverless` выполните `npm install --ignore-scripts`, затем `npx tgcloud login`. Ключ из **CLI Access → Access token** вставьте в скрытое поле.
3. Выполните `npx tgcloud push`, затем один раз `npx tgcloud run tasks/introduce`: бот поставит команды и описания на 24 языках.

Код пишет `serverless.py` из `worker.js`. Ключ остаётся в папке `.tgcloud`, в Git она не попадает.

**Without Cloudflare.** The project's own bot [@ProxyWorkbenchBot](https://t.me/ProxyWorkbenchBot) runs on Telegram Serverless. In @BotFather open your bot, then **Serverless**, and turn it on. In `packaging/telegram-bot/serverless` run `npm install --ignore-scripts`, `npx tgcloud login` (paste the token from **CLI Access**), `npx tgcloud push` and once `npx tgcloud run tasks/introduce`.

## Если код другой

- **307** означает, что следующая часть настройки продолжится на том же Worker. Если переход не произошёл, повторите тот же **POST** по пути из заголовка **Location**. Проверьте, что адрес совпадает с вашим, меняется только окончание от `/enable?part=2` до `/enable?part=5`. Никогда не передавайте заголовок на чужой адрес.
- **403** означает, что заголовок не подошёл. Сверьте его имя и значение с `WEBHOOK_SECRET`. **404** означает, что нужно проверить `WORKER_URL` и путь. **405** означает, что нужен **POST**.
- При **400** проверьте, что скопирован весь файл и сохранены три значения. При **503** Telegram мог попросить подождать. Повторите шаг 4 позже. Если ошибка остаётся, проверьте, что у бота действующий токен в поле **Secret**.
- **200** означает, что Telegram принял адрес `/telegram`. На бесплатном плане есть ограничения. Бот обновляет команды и описания частями, по пять языков за запрос. Он задаёт 24 языка и английский по умолчанию. Пока перевода отдельной строки нет, она будет на английском. Вручную выполнять `/setcommands`, `/setdescription` и `/setabouttext` для этого режима не нужно.

## Как отключить ответы и проверить безопасность

Повторите шаг 4 с `/disable` вместо `/enable`. Дождитесь `200`. Telegram перестанет пересылать сообщения этому Worker. Теперь Worker можно выключить. Описания и меню останутся. Для повторного запуска выполните шаг 4.

Токен бота нужен только в поле **Secret** для `BOT_TOKEN`. Держите его вне чатов, адресов, файлов, команд и снимков экрана. Если он стал известен посторонним, отзовите его в BotFather, замените секрет и повторите шаг 4. Для `WEBHOOK_SECRET` используйте генератор менеджера паролей. Отключите **Workers Logs**, трассировку и запись запросов до проверки.

Перед тем как делиться ссылкой, пройдите [три шага на iPhone](../../docs/start/iphone-telegram.ru.md). Проверьте выбранную страну в Safari. QR-код появится только по кнопке для другого телефона. Сравните его с адресом в подписи. В `/setprivacypolicy` укажите свою страницу с описанием того, как Telegram и Cloudflare обрабатывают сообщения. Политика статической страницы этого не описывает.

Число серверов относится к проверке всего списка в `fresh.json`. В профиль попадает часть серверов. Бот показывает страны, для которых есть и выбор на сайте, и профиль. Если список старше суток, появится предупреждение. Когда проверка недоступна, число скрыто. Бот не подставляет другую страну при ошибке.

Бот отвечает только в личном чате. Он не ведёт журнал переписки. В памяти остаются временные метки без открытых номеров. Предел в 12 запросов на человека за минуту и проверка повторов действуют отдельно в каждой копии Worker до её перезапуска. Telegram, Cloudflare и получатели могут сохранить свои копии данных.

## Other responses

- **307** continues setup on the same Worker. If your editor stops there, repeat the same **POST** using the path in **Location**. Only the ending changes, from `/enable?part=2` to `/enable?part=5`. Never forward the header to a different host.
- **403** means the header did not match. Check its name and `WEBHOOK_SECRET`. For **404**, check `WORKER_URL` and the path. For **405**, select **POST**.
- For **400**, check the complete file and all three settings. For **503**, wait and repeat step 4. Telegram may have asked the bot to slow down. If the error persists, check that the token in **Secret** is current.
- **200** means Telegram accepted the `/telegram` address. To stay within the free plan limits, the bot sets commands and descriptions in groups of five languages. It registers 24 languages and an English default. Missing lines appear in English. You can skip `/setcommands`, `/setdescription` and `/setabouttext` for this mode.

## Stop replies and check privacy

Repeat step 4 with `/disable` in place of `/enable`. Wait for `200`. Telegram will stop forwarding messages. You can now turn off the Worker. The descriptions and menu remain. Repeat step 4 to start again.

Use the bot token only in the `BOT_TOKEN` **Secret** field. Keep it out of chats, URLs, files, commands and screenshots. If exposed, revoke it in BotFather, update the secret and repeat step 4. Generate `WEBHOOK_SECRET` in a password manager. Turn off **Workers Logs**, tracing and request recording before testing.

Before sharing, follow the [iPhone guide](../../docs/start/iphone-telegram.md). Check the country in Safari. Request a QR code for another phone and compare it with the address in the caption. Use `/setprivacypolicy` to link your own notice explaining how Telegram and Cloudflare process messages. The static page’s notice covers only that page.

The count comes from the last check of the whole list in `fresh.json`. Only a selection goes into the profile. A country needs both an entry on the page and a profile. The bot warns about lists over a day old and hides counts if it cannot load the check. It never silently substitutes a different country.

The bot keeps no chat log. Temporary access and rate checks stay in memory without raw account numbers. The limit of 12 requests per person per minute and duplicate checks apply per Worker instance and reset when it restarts. Telegram, Cloudflare and recipients may retain data.

## Другие способы

Для личных серверов используйте другого бота без открытого списка. Для кнопки меню без ответов достаточно Mini App.

## Личный бот на компьютере

Нужны отдельный бот без webhook, установленный пакет Proxy Workbench для Python и системное хранилище паролей. По умолчанию опрос выключен. Для HTTPS должен быть уже настроен местный HTTP-прокси VPN на `127.0.0.1` или `localhost`. Программа не меняет прокси и не переходит на прямое соединение при обрыве.

1. В разделе **Интернет → Все способы и настройки → Близкие** выберите **Дать сервер или прислать замену**. Скопируйте ссылку на выбранный личный сервер или гостя. Предпочтите гостевой ключ, который можно отключить отдельно.
2. Выполните `python -m proxy_workbench.integrations.telegram_bot save`. В скрытое поле введите токен своего бота. Команда сохраняет его как пароль и не начинает опрос.
3. Выполните `python -m proxy_workbench.integrations.telegram_bot run`. Введите две латинские буквы страны, пробел и ссылку. Повторите для других стран. Первая ссылка будет основной. Можно добавить до 12 стран, по одной ссылке из «Близких» на каждую. Нажмите Enter на пустой строке.
4. Введите по одному новому случайному коду на человека, до 16 человек. Используйте от 16 до 64 латинских букв, цифр, `_` или `-`. Закончите пустой строкой. После сообщения о начале опроса передайте каждому его код лично. Не используйте пароль или код входа в Telegram.
5. Близкий человек отправляет вашему боту в личном чате `/start`, пробел и код. Первый чат занимает код. Бот даёт ссылку и QR-код выбранного сервера. Для очень длинных ссылок доступен только QR-код. Адреса серверов не передаются сайту. Через Telegram проходят сами ключи и коды. Если это не подходит, не пользуйтесь этим способом.
6. Получатель может закрыть свой доступ командой `/stop`. Для остановки и отзыва всех приглашений нажмите **Ctrl+C**. Через восемь часов сеанс заканчивается сам. При следующем запуске задайте новые коды. Чтобы удалить сохранённый пароль, после остановки выполните `python -m proxy_workbench.integrations.telegram_bot forget`. Для отзыва уже полученного ключа отключите гостя или замените ключ на самом сервере.

### Private bot on a computer

1. Use a separate bot without a webhook. Install the Proxy Workbench Python package. Polling is off by default and requires an existing local VPN HTTP proxy for HTTPS on `127.0.0.1` or `localhost`. There is no direct fallback.
2. Run `python -m proxy_workbench.integrations.telegram_bot save`. Enter the token at the hidden prompt to store it in the system password store.
3. Copy a personal or guest link from **Internet → All ways and settings → Family and friends**. Run `python -m proxy_workbench.integrations.telegram_bot run`. Enter a two-letter country code, a space and the link. Add up to 12 countries, one link each, default first. Finish with an empty line.
4. Enter up to 16 new one-time codes, one per person. Use 16 to 64 random letters, digits, underscores or hyphens. Finish with an empty line. Once polling starts, give each recipient their code privately. They send `/start` followed by a space and the code. The first chat claims it. Telegram handles the codes and server keys. Long links may only fit in the QR code.
5. A recipient can leave with `/stop`. **Ctrl+C** ends all grants. A session lasts up to eight hours. Use new codes next time. Run `python -m proxy_workbench.integrations.telegram_bot forget` after stopping to remove the token. To cancel a key already delivered, disable the guest or change the server key.

### Menu only

For a Mini App without chat replies, use **Configure Mini App** and `/setmenubutton` with `https://proxyworkbench.com/iphone.html`. This page needs no bot token. The names and texts below are for this mode only.

Ask an AI or write to the project if you need help.

## Только Mini App без ответов в чате

Здесь **ключ бота (HTTP API Token) нигде не нужен**. Страница на GitHub Pages работает без него. Сохраните ключ у себя как пароль. Не вставляйте его в адрес страницы или в код. Описания ниже подходят только для этого режима.

### Готовые тексты для @BotFather

Имя бота может содержать до 64 символов. Не включайте в него слово `Telegram`. Короткое описание вмещает до 120 символов, полное до 512. Выберите свободное короткое имя с окончанием `bot`.

### Русский (RU)

| Поле | Готовый текст |
| --- | --- |
| **Имя бота (Name)** | `Proxy Workbench для iPhone` |
| **Короткое описание (`About`)** | `Бесплатный список VPN-серверов для iPhone. Нажмите кнопку меню, чтобы открыть список.` |
| **Описание (`Description`)** | `Откройте страницу Proxy Workbench кнопкой меню. Установите sing-box из App Store, выберите страну и добавьте VPN в Safari. Бот не отвечает на /start. Серверы держат незнакомые люди. Не вводите через них пароли и не открывайте банк.` |
| **Текст кнопки меню** | `Открыть серверы` |
| **Адрес страницы (Mini App URL)** | `https://proxyworkbench.com/iphone.ru.html` |
| **Политика конфиденциальности** | `https://proxyworkbench.com/privacy.ru.html` |

### English (EN)

| Field | Ready text |
| --- | --- |
| **Name** | `Proxy Workbench for iPhone` |
| **About** | `Free VPN server list for iPhone. Tap the menu button to open the list.` |
| **Description** | `Open the Proxy Workbench page with the menu button. Install sing-box from the App Store, choose a country and add the VPN in Safari. The bot does not reply to /start. Strangers run the servers. Avoid passwords and banking.` |
| **Menu button text** | `Open servers` |
| **Mini App URL** | `https://proxyworkbench.com/iphone.html` |
| **Privacy Policy URL** | `https://proxyworkbench.com/privacy.html` |

### Настройка одной кнопки

1. Создайте бота через `/newbot`. В `/mybots` выберите его и откройте **Bot Settings → Configure Mini App → Enable Mini App**. Укажите адрес страницы из таблицы.
2. В `/setmenubutton` задайте тот же адрес и подпись кнопки. В `/setabouttext` и `/setdescription` укажите короткое и полное описание для Mini App.
3. В `/setprivacypolicy` укажите адрес политики из таблицы. В `/setjoingroups` можно отключить добавление в группы.
4. На iPhone проверьте кнопку, светлую и тёмную темы, переход в Safari без данных Telegram и добавление профиля в приложение. При смене домена обновите оба адреса и ссылку на политику.

Если Telegram не открывается, зайдите на [страницу iPhone](https://proxyworkbench.com/iphone.ru.html) в Safari или посмотрите [инструкцию по прокси](../../docs/start/free-telegram-proxy.ru.md). В режиме одной кнопки бот не читает чат и не присылает ответы.

Не получилось? Спросите ИИ или напишите проекту.
