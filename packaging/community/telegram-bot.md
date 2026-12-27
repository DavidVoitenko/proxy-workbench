# Бот для iPhone в Telegram: настройка без сервера

Эта инструкция для владельца проекта. В ней нет ключа бота, потому что **ключ бота (HTTP API Token) нигде не нужен**.

Бот работает без сервера: у него есть только название, описание, ссылка на политику конфиденциальности и кнопка, которая открывает нашу страницу как Mini App прямо с GitHub Pages (`proxyworkbench.com`).

> [!IMPORTANT]
> Ключ бота, который @BotFather пришлёт после команды `/newbot`, никуда не вставляйте, не добавляйте в репозиторий и никому не отправляйте. Сайт, страница `iphone.html` / `iphone.ru.html` и Mini App его не используют.

## Готовые тексты для @BotFather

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

## Точные шаги в @BotFather

Откройте официального бота **@BotFather** (с синей галочкой проверки).

1. **Создайте бота**
   - Отправьте `/newbot`.
   - Вставьте имя: `Proxy Workbench для iPhone` (или `Proxy Workbench for iPhone`).
   - Вставьте username, оканчивающийся на `bot` (например, `ProxyWorkbenchBot`).
   - Сохранённый токен никуда не копируйте и никому не передавайте: он не нужен.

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

## Проверка перед публикацией ссылки

1. Откройте бота на настоящем iPhone и нажмите кнопку открытия Mini App.
2. Убедитесь, что цвета подстроились под тему Telegram (светлую и тёмную).
3. Нажмите **Добавить в Karing** (или Hiddify / Happ) и убедитесь, что открылся Safari с одной кнопкой и без данных Telegram в адресной строке.
4. Нажмите кнопку в Safari и подтвердите добавление подписки в приложении.
5. Проверьте, что после переезда сайта на другой домен адрес страницы обновлён в шагах 4 и 5, а политика в шаге 6.
6. Укажите единственную официальную ссылку на бота на сайте и в `docs/start/telegram*.md`, чтобы люди отличали его от двойников.

## Ограничения и правила

- Если Telegram заблокирован, Mini App не загрузится: на странице есть ссылка на бесплатные прокси для Telegram (`start/free-telegram-proxy.ru.md` и `.md`), а сама страница всегда открывается напрямую в Safari.
- Telegram вправе ограничить или удалить бота по общим правилам разработчиков ботов (например, если в имени есть слово `Telegram`, нет политики конфиденциальности или бот выдаёт себя за официальный сервис Telegram).
- Бот не может сам писать людям и не хранит переписку.
