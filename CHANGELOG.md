# Changelog / История изменений

The format follows Keep a Changelog and semantic versioning.

## [Unreleased]

- **[Весь компьютер без вопроса каждый раз](docs/start/whole-computer.ru.md#подключаться-без-вопроса-каждый-раз).** Разрешите один раз, и VPN для всех программ будет включаться без вопроса, в том числе после перезагрузки. Программа предложит это после первого включения режима «Весь компьютер». Забрать разрешение можно в любой момент. Кто ничего не менял, того система спрашивает как раньше.
- **[The whole computer without a question each time](docs/start/whole-computer.md#connect-without-a-question-each-time).** Allow it once, and the VPN for all programs turns on without a question, also after a restart. The app offers this after you have used “Entire computer” once. You can take the permission back at any time. For everybody else nothing changes.
- **Второй проход по сообщениям, диагностике, ключам API и iPhone.** Подсказка и руководства для **Проверять сертификаты других сайтов** теперь честно описывают поведение в **Проверке** (включая отдельные коллекции) и в **Моих прокси**; форма нового ключа API отмечает права только на чтение и после перезагрузки страницы; чтение сохранённого контрольного ответа в диагностике больше не возвращает старую запись поверх слишком большой новой и проверяет код ошибки; кнопка **Перейти на него сейчас** очищает уведомление в своей форме; терминал точнее объясняет `store_newer`, `sudo_without_password_required`, `recovery_pending` и `pac_in_use` и не повторяет неизвестный код в выводе смены адреса; `SOURCE_ROBOTS_UNAVAILABLE` больше не винит правила `robots.txt`; на странице iPhone список стран виден при `?country=DE`, а мини-приложение Telegram не падает, если старый WebView не поддерживает `style: 'unit'`.
- **Second pass over messages, diagnostics, API keys and iPhone.** The hint and guides for **Check certificates of other sites** now match **Scan** (including separate collections) and **My proxies**; the new API key form defaults to read-only permissions after a page reload as well; reading the saved control verdict in diagnostics no longer falls back to an older row behind an oversized latest row and validates the error code; **Use it now** clears the notice in its own sheet; the terminal explains `store_newer`, `sudo_without_password_required`, `recovery_pending` and `pac_in_use` accurately and does not repeat unknown codes when reporting an address rotation; `SOURCE_ROBOTS_UNAVAILABLE` no longer blames `robots.txt` rules; the iPhone page keeps the country selector visible for `?country=DE`, and the Telegram mini-app falls back when an older WebView rejects `style: 'unit'`.
- **Понятнее для первого запуска на вкладке «Интернет».** При отказе ввести пароль системы больше не предлагается менять сеть или искать прокси; текст общей ошибки больше не отсылает к скрытым подробностям; в окне «Пауза» кнопка **Отключить через час** отделена от временной паузы понятной подписью; в списке **Что открывается** кнопки **Найти другой сервер** не сжимают подпись причины на широких экранах; в мобильном окне ссылка **Включить «Весь компьютер»** стоит аккуратно на своей строке; в списке стран число и единица времени (`103 д`) не разрываются на разные строки; в настройках маршрутов уточнены подсказки про сайты и программы; блок **Для чего** не растягивается с пустым хвостом; в инструкции по удалению указано точное название галочки подтверждения.
- **Clearer first-time experience on the Internet tab.** Refusing the system password prompt no longer shows unrelated network/proxy cards; the generic error message no longer points to hidden details; **Turn off in an hour** in **Pause** is separated from auto-resuming pauses with a clear hint; **Find another server** buttons in **What opens** no longer squeeze the reason text on desktop; **Turn on “Entire computer”** sits cleanly on its own line on narrow screens; checked-ago numbers and units stay together on one line; route option hints no longer contradict the browser-only scope; the **What for** pill fits its buttons cleanly; the uninstall guide matches the exact confirmation checkbox label.
- **Исправления после обхода 4.8.0 глазами пользователя 4.7.0.** На узких окнах (< 768 px) в строке после обновления больше не скрывается кнопка **что нового**. В карточке **Всё ли в порядке?** на вкладке **Как это работает** убран лишний пустой отступ 280 px. Предложение перейти на более быстрый сервер скрывается во время паузы. Убрано обещание «крупный шрифт» у встроенных инструкций без интернета; уточнены тексты карточек **Что нового** для `.ovpn` и `.pwpack`, кнопка **Выключить совсем через час** в паузе и единое название **значок у часов** в настройках фонового слоя. В поиске **Инструментов** и **Ctrl+K** теперь находятся **Что нового**, **Куда программа ходила сама**, **Что вы меняли**, **Пробный звонок**, **Язык** и **Тема**.
- **Fixes from walking 4.8.0 as a daily 4.7.0 user.** On narrow windows (< 768 px) the post-update bar no longer hides the **what is new** button. Removed the 280 px blank gap inside **Is everything all right?** on **How it works**. The faster-server suggestion hides while paused. Removed the inaccurate “large print” wording on the offline guides card; clarified **What is new** cards for `.ovpn` and `.pwpack`, the **Turn off completely in an hour** button in Pause, and **icon next to the clock** wording in background layer settings. **Tools** and **Ctrl+K** search now find **What is new**, **What the program contacted**, **What you have changed**, **Trial call**, **Language** and **Theme**.
- **Правки по обходу семейного пути.** Ссылка на раздел **Игры** больше не открывает пустое окно, если данные игр недоступны; в **Выход через свой дом** и **Поделиться интернетом** защищена подпись точки встречи от пустого `host`; у поля выбора файла OpenVPN/WireGuard в разметке указаны `.ovpn` и сопутствующие файлы; на узких экранах (390 px) строка «Телевизор и приставка» не оставляет предлог «и» один на строке; на странице «Работает ли сейчас?» убраны технические слова (`history.json`, `opens.json`, «медиана»); в мини-приложении Telegram задержка прокси показывается с локальной единицей («мс» на русском); в поиске инструкций исправлено ранжирование по запросам про `openvpn`/`.ovpn`, приглашение для родных, семейный доступ и статус серверов; в инструкции «Подключить свой сервер» упомянуты файлы `.pem`.
- **Family-path walkthrough fixes.** The **Games** tile no longer opens an empty sheet when game state is unavailable; **Exit through your home** and **Share my internet** guard meeting-point text against a missing `host`; the static file input for OpenVPN/WireGuard lists `.ovpn` and companion files; narrow Russian screens keep “TV and console” from leaving an orphaned conjunction; the “Is it working now?” status page replaces raw JSON filenames and “median” with plain language; the Telegram Mini App proxy view uses localized millisecond units; guide search improves ranking for `openvpn`/`.ovpn`, family invitation, family access and server status queries; the own-server guide mentions `.pem` alongside `.crt` and `.key`.
- **[Запасные места обновлений](docs/development/spare-places.ru.md) на отдельном ключе.** Записка `updates.json` и начало файла `.pwpack` переведены на отдельный ключ Ed25519 (`SPARE_SIGNING_KEY`), не пересекающийся с ключом списков серверов (`LIST_SIGNING_KEY`); подписи не принимаются друг за друга на Python и Android. Добавлена команда координатора `packaging/spare_key.py` и проверка в `release.yml`, не пропускающая выпуск с заглушками. Усилена защита пути обновления (монотонное поле `made`, лимит размера и запрет gzip при чтении, защита от подмены и ссылок `O_NOFOLLOW`, запрет перенаправления на чужой хост или внутренний IP). Адрес `proxyworkbench.com` убран из запасных мест обновлений; публикация включается одной переменной `SPARE_PLACES=on`. Инструкции на всех 24 языках обновлены под 4.8.0.
- **[Spare update places](docs/development/spare-places.md) with a dedicated key.** The update note (`updates.json`) and `.pwpack` head now use a dedicated Ed25519 key (`SPARE_SIGNING_KEY`), completely separate from the server-list key (`LIST_SIGNING_KEY`); cross-key signatures are rejected on Python and Android. Added the coordinator setup tool `packaging/spare_key.py` and a release gate in `release.yml` blocking releases with placeholders. Hardened the spare update path (monotonic `made` anti-replay, streaming size limits and `identity` encoding check, `O_NOFOLLOW` and SHA-256 verification before install/open, strict redirect host/IP blocking in Go). Removed `proxyworkbench.com` from update backup places; publishing enables with a single `SPARE_PLACES=on` variable. Guides updated across all 24 languages for 4.8.0.
- **Исправления в Android, Windows и проверке прокси.** На Android: в самопроверке **Всё ли в порядке** закрытая защита больше не считается двойной для запаса серверов; при выборе «Только игра» показывается точный вопрос; **Другой сервер** в **Скорость и чистота** сразу меняет сервер (а когда сервер один, кнопка называется **Открыть страны**); в **Раздать VPN** добавлен адрес `/proxy.pac`; каналы уведомлений учитывают незаметный режим; английское название экрана выровнено с компьютером. На Windows раздача VPN по Wi-Fi больше не отказывается из-за неактивного `desync_port` в режиме «Весь компьютер». Дополнение Home Assistant убирает пробелы и переносы строк по краям ссылки `server`. Веб-интерфейс передаёт `--check-certificates` для личных списков и показывает лимиты запросов и сохранённый ответ сервиса в диагностике.
- **Fixes in Android, Windows and proxy checks.** On Android: **Is everything all right** no longer treats sealed protection as double protection for the server reserve; choosing only a game asks a specific question; **Another server** in **Speed and cleanliness** switches immediately (or shows **Open countries** when only one server is available); **Share the VPN** shows the `/proxy.pac` address; notification channels respect discreet mode; the English screen and button names match the desktop. On Windows, Wi-Fi sharing no longer refuses an inactive `desync_port` in all-traffic mode. The Home Assistant add-on trims spaces and line breaks around the `server` link. The web UI passes `--check-certificates` for private collections and includes request limits and the saved control verdict in diagnostics.
- **Внешний вид, языки справа налево и узкие окна.** Стрелки выпадающих списков и иконки поиска на арабском и персидском больше не наезжают на текст; в бирманском на телефоне (390 px) поля поиска и списки стран/IPv6 помещаются целиком. Исправлены отступы после двухколоночных форм в листах «Интернет», лишняя рамка фокуса у заголовка «Все способы и настройки», кнопка закрытия в окне антидетект-браузеров и вид кнопки «Всё, что изменилось» в окне «Что нового». На окнах 900 px каталог источников перестроен в широкие карточки, а схема работы — в сетку 2×2. Увеличены цели нажатия на телефоне до 44 px и добавлены отступы перед статусными строками.
- **Visual polish, right-to-left languages and narrow windows.** Dropdown arrows and search icons in Arabic and Persian no longer overlap text; in Burmese on a phone (390 px) the search field and country/IPv6 selectors fit without clipping. Fixed spacing below two-column forms in Internet sheets, the stray focus outline on the “All ways and settings” heading, the close button in the antidetect browser dialog, and the styling of “Everything that changed” in “What is new”. At 900 px width the source catalog switches to full-width rows and the pipeline steps form a 2×2 grid. Touch targets on phones meet 44 px and status lines have spacing below the field above them.
- **[Android на телевизоре и старом телефоне](docs/start/android-tv.ru.md#from-a-phone).** Телефон сам скачает файл, который подходит телевизору, приставке или хромбуку, проверит его и раздаст по Wi-Fi. Помощь за три вопроса теперь есть и в приложении: она работает без интернета и с пульта, а кнопка ведёт прямо к нужному месту. Если сервер отказывает, приложение замечает это через 15 секунд, пока вы смотрите на экран, а телефон просыпается не чаще. Отменить добавление сервера можно и после того, как приложение закрылось. На Android 17 приложение работает, а если доступ к сети Wi-Fi закрыт, страница скажет, где его открыть.
- **[Android on a TV and an old phone](docs/start/android-tv.md#from-a-phone).** A phone fetches the file that fits a TV, a TV box or a Chromebook, checks it and shares it over Wi-Fi. Help in three questions is now in the app too: it works without internet and with a remote, and a button leads to the right place. A server that refuses is noticed after 15 seconds while you look at the screen, and the phone does not wake up more often. Adding a server can be undone even after the app was closed. The app works on Android 17, and if access to your Wi-Fi is closed, the page says where to open it.
- **Понятные причины сбоев, терминал и помощь разработчику.** В окне программы, в терминале (около 150 ошибок) и на Android тексты теперь называют настоящую причину и следующий шаг, а на Android главная кнопка при сбое выполняет то действие, которое помогает. На простом экране **Проверка** появился выбор количества (20, 50, 100), статус экспорта виден внутри окна **Фильтры и экспорт**, кнопка **Сохранить файл** вынесена в шапку списка, `GET /v1/results/top` и `/v1/results/random` принимают `country` и `protocol`, а форма нового ключа API после первого административного ключа сразу предлагает права только на чтение и пример `curl`.
- **Clearer failure causes, terminal messages and developer tools.** Desktop alerts, about 150 terminal errors and Android messages now name the real cause and next step, and the main button on an Android failure runs the action that actually helps. Simple **Check** adds a count selector (20, 50, 100), export status appears inside **Filters and export**, **Save the file** sits in the results header, `GET /v1/results/top` and `/v1/results/random` accept `country` and `protocol`, and after the first admin key the API key form defaults to read-only permissions with a `curl` example.
- **Старый компьютер, экранные дикторы, iPhone и Telegram-бот.** В простом виде отключены размытие и движущийся фон, на слабом компьютере предлагается экономный режим, при запуске пишется «Открываем…», один Escape закрывает окно из поиска, снят ложный `aria-pressed` с кнопок действия. На странице загрузки для телефонов скрыты команды для компьютера. Для iPhone `sing-box` поставлен первым в подборщике, старые карточки на компьютере свёрнуты, на странице передачи через зеркало добавлена подсказка, в мини-приложении Telegram видны номер текущего шага и задержка стран.
- **Older computers, screen readers, iPhone and the Telegram bot.** Simple view removes blur and the moving sky, smaller computers are offered eco mode, startup shows “Opening…”, one Escape closes a dialog from a search box, and misleading `aria-pressed` states were removed from action buttons. The download page hides computer-only commands on phones. For iPhone, `sing-box` moves first in the picker, legacy desktop cards collapse under **Other ways using this computer**, mirror handoff shows a reminder, and the Telegram mini-app displays step progress and country latency.
- **[Куда программа ходила сама](docs/program/what-it-asks.ru.md).** В разделе **Интернет → Все способы и настройки** появился живой список имён сайтов, к которым сама программа обращалась с момента запуска: с причиной, числом обращений, временем и отметкой **напрямую** или **через VPN**. Незнакомые имена показываются честно в группе **Причина не записана**. Список хранится только в памяти и исчезает после закрытия.
- **[What the program contacted](docs/program/what-it-asks.md).** **Internet → All ways and settings** now has a live list of host names that the program itself contacted since start, with the reason, count, last time, and whether each went **direct** or **via VPN**. Unknown names are shown openly under **Reason not recorded**. The list stays in memory only and disappears when the program closes.
- **Страница [«Работает ли сейчас?»](https://proxyworkbench.com/status.ru.html) и команда `/status` в боте Telegram.** По данным роботов с GitHub показывает одно из трёх состояний (работают, работают но меньше, свежих данных нет), график за семь дней с подписями для экранных дикторов, какие сервисы открываются, свежую версию и шаги помощи. При сдвиге часов учитывается заголовок `Date` ответа. Неполные или странные файлы считаются отсутствующими.
- **[“Is it working now?” status page](https://proxyworkbench.com/status.html) and `/status` in the Telegram bot.** Shows one of three states from GitHub robot runs (working, working with fewer than usual, no fresh data), a seven-day bar row with screen-reader labels, which services open, the newest version and troubleshooting steps. Uses the HTTP `Date` header when the visitor clock is off, and treats malformed files as missing.
- **[Инструкции без интернета](docs/start/without-internet.ru.md#читать-инструкции-без-интернета).** 40 главных инструкций на 24 языках и две справки о программе на английском и русском теперь лежат внутри программы (**Как это работает → Инструкции без интернета**). Они открываются, даже когда GitHub и сайт закрыты, с поиском по названиям и заголовкам, крупным шрифтом и печатью. Ссылки из дерева помощи ведут внутрь программы, а картинки остаются на сайте.
- **[Guides without internet](docs/start/without-internet.md#read-the-guides-without-internet).** 40 essential guides in 24 languages plus two program guides in English and Russian now live inside the app (**How it works → Guides without internet**). They open even when GitHub and the site are closed, with search over titles and headings, large type and printing. Links from the help tree stay inside the app, while pictures remain on the website.
- **[Поиск по инструкциям](docs/start/iphone-telegram.ru.md) на сайте и ответы бота своими словами.** На странице инструкций появилось поле поиска: работает без отправки текста на сервер, прощает одну опечатку и окончания, ведёт прямо к нужному разделу. Бот в Telegram отвечает на обычные сообщения карточкой с тремя инструкциями или открывает `/help`, а на личное фото или голосовое отвечает, что пока понимает только текст.
- **[Guide search](docs/start/iphone-telegram.md) on the website and plain-text answers in the bot.** The guides page now has a search field that stays on the device, forgives one typing error and word endings, and links straight to the matching section. The Telegram bot answers plain-text messages with up to three matching guides or opens `/help`, and tells private photo or voice messages that it only reads text for now.
- **[Любой телевизор или приставка через компьютер](docs/start/tv-through-computer.ru.md).** PlayStation, Xbox, Switch, Apple TV, Samsung и LG выходят в интернет через VPN вашего Mac или Windows вместе с играми и голосом. Программа найдёт устройство дома и покажет четыре числа, которые надо в него вписать. Роутер остаётся как был, а если VPN оборвётся, интернет на устройстве закроется.
- **[Any TV or console through a computer](docs/start/tv-through-computer.md).** PlayStation, Xbox, Switch, Apple TV, Samsung and LG go online through the VPN of your Mac or Windows computer, games and voice included. The app finds the device at home and shows four numbers to type into it. The router stays as it was, and when the VPN breaks, the internet on the device closes.
- **[Первая страница](docs/start/connect.ru.md) говорит прямо.** Видно, что идёт через VPN: весь компьютер или только браузер, и одна кнопка это меняет. **Весь компьютер** можно включить ещё до подключения. Если браузер идёт мимо VPN, гостиница ждёт входа в Wi-Fi или сервер не отвечает, об этом сказано крупно, и рядом есть нужная кнопка. Поиск инструментов понимает «отель», «ноутбук», «семья» и «голосовой чат», а слова в окне стали проще.
- **[The first page](docs/start/connect.md) speaks plainly.** It shows what goes through the VPN, the whole computer or only the browser, and one button changes that. **Entire computer** can be turned on before you connect. When the browser goes past the VPN, a hotel waits for the sign-in to its Wi-Fi or a server does not answer, the page says so in large words and has the right button beside it. The search of tools understands hotel, laptop, family and voice chat, and the words in the window are simpler.
- **Защита адреса строже.** Проверка утечек сначала спрашивает и только потом узнаёт адрес браузера. Если вы всегда скрываете адрес и отказались вводить пароль, программа больше не переходит сама на защиту одного браузера. При двойной и закрытой защите щит жёлтый, пока программы и звонки могут идти мимо.
- **The address is protected more strictly.** The check for leaks asks first and only then finds out the address of the browser. When you always hide your address and refuse the password window, the app no longer goes over to protecting the browser alone by itself. With double and sealed protection the shield stays amber while programs and calls can go past it.
- **VPN на компьютере без настройки прокси.** Если система не даёт программе менять прокси, первая страница показывает адрес для ваших программ и кнопку **Включить «Весь компьютер»**. Раздел «Игры» больше не хвалит сервер, пока он не проверен до конца.
- **VPN on a computer without a proxy setting.** When the system does not let the app change the proxy, the first page shows the address for your programs and the button **Turn on “Entire computer”**. The page Games no longer praises a server before the check is complete.
- **[Пауза VPN, значок у часов и возврат прежнего сервера](docs/start/connect.ru.md#pause).** Одно нажатие ставит VPN на паузу на 5, 15 или 60 минут, и он включается сам через тот же сервер. Сон и перезапуск программы паузе не мешают. Если вы прячете адрес, программа сначала спросит. Можно отключить VPN через час. В Windows и Linux программа после подключения предложит значок у часов: в его меню есть пауза, страна и прежний сервер, и говорит он теперь на всех 24 языках. Сам значок не появится. Если игровой сервер замолчал, причина и три кнопки видны на главной странице. Среди инструментов находятся «Minecraft», «пауза» и «зеркало».
- **[A pause of the VPN, the icon next to the clock and the way back to the previous server](docs/start/connect.md#pause).** One press pauses the VPN for 5, 15 or 60 minutes, and it comes back by itself through the same server. A sleep or a restart of the app does not end the pause. If you hide your address, the app asks first. The VPN can end by itself in an hour. On Windows and Linux the app offers an icon next to the clock after you connect: its menu has the pause, the country and the previous server, and now speaks all 24 languages. The icon never appears by itself. When the server of a game goes silent, the reason and three buttons are on the first page. “Minecraft”, “pause” and “mirror” are found among the tools.
- **[Домашний компьютер](docs/start/home-pc-remote.ru.md) и [Minecraft с другом](docs/start/minecraft-with-friend.ru.md) по одному приглашению.** Отправьте сообщение, и другой компьютер получит один ваш порт: экран, файлы или игру. Остальное закрыто, в выбранный час доступ закрывается сам, и видно, кто подключён. Мир Minecraft Java сам появляется у друга в игре. Proxy Workbench нужен на обоих компьютерах, а дом должен быть доступен снаружи.
- **[Your home computer](docs/start/home-pc-remote.md) and [Minecraft with a friend](docs/start/minecraft-with-friend.md) by one invitation.** Send a message, and the other computer gets one port of yours: the screen, files or a game. Everything else stays closed, the access ends by itself at the hour you choose, and you see who is connected. A Minecraft Java world shows up in your friend’s game by itself. Both computers need Proxy Workbench, and your home has to be reachable from outside.
- **Что открывается и что не так с сайтом.** Одна кнопка показывает, открываются ли сейчас YouTube, Telegram, Instagram, ChatGPT и ваши сайты, и ищет другой сервер для закрытого. Для любого сайта программа говорит, в ком дело: в сайте, в сервере или в вашем интернете. За сайтом можно закрепить один сервер. То же умеет команда `proxy-workbench unblock` в готовых файлах. При сравнении прямого пути и VPN все имена одного сайта теперь идут одним путём.
- **What opens and what is wrong with a site.** One button shows whether YouTube, Telegram, Instagram, ChatGPT and your own sites open now, and looks for another server for a closed one. For any site the app says whether the site, the server or your internet is to blame. You can pin one server to a site. The command `proxy-workbench unblock` in the finished files does the same. When the direct way and the VPN are compared, all names of one site now go one way.
- **Найденные прокси сразу в файл для своей программы.** В результатах есть список **Для другой программы**: 3proxy, Squid, nginx, Glider, Xray, ProxyChains, Surge, Quantumult X, Playwright, Prometheus, ZeroOmega, curl, Telegram и Markdown. Окно говорит, сколько прокси вошло в файл и почему не вошли остальные, тот же файл дают командная строка и API, а пустой список никогда не выпускает напрямую. Файл для 3proxy больше не строит цепочку через все прокси сразу. Программа замечает списки, которые перестали обновляться, и предлагает их выключить. Если сеть отвечает за любой адрес, проверка не верит быстрому отсеву и говорит, что делать. Появились готовые проверки WhatsApp и LinkedIn, примеры для Java, C#, PHP и Puppeteer работают с портом под паролем, а сравнение прокси и источников переведено целиком.
- **Found proxies at once as a file for your program.** The results have the list **For another program**: 3proxy, Squid, nginx, Glider, Xray, ProxyChains, Surge, Quantumult X, Playwright, Prometheus, ZeroOmega, curl, Telegram and Markdown. The window says how many proxies are in the file and why the others are not, the command line and the API give the same file, and an empty list never lets anything out directly. The file for 3proxy no longer builds a chain through all proxies at once. The program notices lists that stopped being updated and offers to switch them off. If a network answers for every address, the check does not trust its quick filter and says what to do. There are ready checks for WhatsApp and LinkedIn, the examples for Java, C#, PHP and Puppeteer work with a password-protected port, and the comparisons of proxies and sources are translated as a whole.
- **Обновления доходят до всех.** Раньше программа не могла обновиться, если в адресе вашего списка прокси есть ключ, если её папка на Windows лежит в папке вроде `D:\@Программы` или если папка для временных файлов перенесена на другой диск по ссылке. Если новая версия не запустилась, прежняя получает обратно и свою базу, даже когда место на диске кончилось.
- **Копии базы** находятся, проверяются и восстанавливаются и после того, как папка программы переехала на другой диск. **Отложить и выключить** у [замка для ключей](docs/program/all-tools.ru.md) больше не убирает серверы, которые ещё открываются.
- **Updates reach everybody.** Before, the app could not update when the address of your own proxy list has a key in it, when its folder on Windows lies in a folder such as `D:\@Programs`, or when the folder for temporary files was moved to another disk behind a link. When a new version does not start, the earlier one gets its database back as well, even with a full disk.
- **Copies of the database** are found, checked and restored after the folder of the app has moved to another disk. **Move aside and turn off** for the [lock of the keys](docs/program/all-tools.md) no longer takes away servers that still open.
- **Свой сервер настраивается и с Windows.** Раньше программа на Windows не могла связаться с арендованным сервером и не принимала ключ, который делает `ssh-keygen`. [Сервер IKEv2](docs/start/iphone-own-server.ru.md) теперь работает и после перезапуска, и рядом с ufw или Docker, а потерянный телефон отключается сразу. Если такой сервер у вас уже есть, ещё раз выполните команду `install`: устройства и профили останутся прежними.
- **An own server can be set up from Windows too.** Before, the program on Windows could not reach a rented server and refused the key that `ssh-keygen` makes. [The IKEv2 server](docs/start/iphone-own-server.md) now also works after a restart and next to ufw or Docker, and a lost phone is cut off at once. If you already have such a server, run the `install` command once more: your devices and profiles stay as they are.
- **[Расширение для браузера](docs/start/extension.ru.md).** Источник «Шлюз» теперь подключается: введите пароль, который показывает программа. Ошибка в порту или строке прокси больше не превращается в другой прокси, домены на любом языке не теряются, а если прокси занят другим расширением, окно так и скажет.
- **Бот в Telegram.** «Рассказать другу» сразу открывает выбор чата. У старого списка есть кнопка «Обновить список», а на приветствие или жалобу бот отвечает помощью.
- **Сайт.** Если источник списков замолчал, страницы сами берут запасной, и кнопки Hiddify ведут туда же. Время проверки на главной теперь точное.
- **[Browser extension](docs/start/extension.md).** The source "Gateway" now connects: enter the password that the app shows. A mistake in the port or the proxy line no longer turns into another proxy, domains in any language are kept, and the window says when another extension holds the proxy.
- **Telegram bot.** "Tell a friend" opens the choice of a chat at once. An old list has the button "Update list", and the bot answers a greeting or a complaint with help.
- **Website.** When the source of the lists goes silent, the pages take a spare one, and the Hiddify buttons lead there too. The time of the check on the home page is now exact.
- **[Первая страница открывается быстрее на медленной линии](docs/vpn/server-lists.ru.md#first-page).** Сначала пробуются серверы, которые уже есть, а списки загружаются после подключения. Серверы больше не отбирают линию друг у друга во время проверки. Сама проверка осталась прежней.
- **[The first page opens sooner on a slow line](docs/vpn/server-lists.md#first-page).** The servers that are already there go first, and the lists are read after connecting. During the check the servers no longer take the line from each other. The check itself is the same as before.
- **Исправления в ротирующем прокси.** Долгая загрузка через прокси больше не обрывается через пять минут, а большая отправка без шифрования — через 15 секунд. Опечатка в адресе не выводит рабочие прокси на отдых, и прокси, который снова заработал, используется сразу. По SOCKS5 открываются и сайты с особыми буквами, например straße.de. Адаптер, который только что отключился, больше не мешает раздать прокси телефону. DNS-туннель и сервер для звонков называют настоящую причину отказа.
- **Fixes in the rotating proxy.** A long download through the proxy no longer breaks off after five minutes, and a large unencrypted upload after 15 seconds. A typing error in an address does not put working proxies to rest, and a proxy that works again is used at once. SOCKS5 also opens sites with special letters such as straße.de. An adapter that has just gone away no longer stops you from sharing the proxy with a phone. The DNS tunnel and the call server name the real reason of a refusal.
- **Исправления на страницах прокси и в Docker.** Кнопка «Открыть в Telegram» передаёт и пароль шлюза, поэтому Telegram теперь подключается. Ближайший запуск расписания и срок ключа показаны верно. Экспорт берёт тот список, который открыт в таблице. Шлюз из Docker понимает логин `session-ИМЯ`, а контейнер VPN называет настоящую причину отказа: чужая папка данных, неподходящий пароль, адрес IPv6 вместо IPv4.
- **Fixes on the proxy pages and in Docker.** Use in Telegram hands over the password of the gateway too, so Telegram now connects. The next run of a schedule and the last day of a key are shown right. An export takes the list that is open in the table. The gateway of Docker knows the username `session-NAME`, and the VPN container names the real reason of a refusal: a data folder of somebody else, an unusable password, an IPv6 address in the place of IPv4.
- **Поиск и проверка прокси не сдаются из-за чужих ошибок.** Один список со сломанной переадресацией больше не обрывает сбор остальных. Если на компьютере пропала сеть, программа ставит проверку на паузу и не записывает все прокси в нерабочие, а списки не отдыхают из-за этого часами. Проверка анонимности знает оба ваших адреса, IPv4 и IPv6. Расписание продолжает работать после исправления часов.
- **Searching for and checking proxies no longer gives up because of others.** One list with a broken redirect does not end the collection of the rest. When the computer loses its network, the check pauses instead of marking every proxy as dead, and the lists are not put on hold for hours. The anonymity check knows both of your addresses, IPv4 and IPv6. A schedule goes on after the clock was set right.
- **API и командная строка делают то, что обещают.** Ключ, ограниченный своими списками, больше не меняет чужие пулы и не получает из них адреса. Прежний секрет ключа работает до конца [заданного времени](docs/automation/api-access.ru.md), доступ на чтение заканчивается в срок, а длинные списки читаются по страницам. Предпросмотр импорта больше ничего не записывает, `get` учитывает все параметры, а английский терминал получает английский текст.
- **The API and the command line do what they say.** A key limited to some lists no longer changes foreign pools or receives their addresses. The previous secret of a key works until [the time you set](docs/automation/api-access.md) is over, read access ends when it should, and long lists come in pages. An import preview no longer writes anything, `get` respects every option, and an English terminal gets English text.
- **Windows: своя сборка для ARM, установщик на вашем языке и интернет после отключения света.** [Для ноутбуков с процессором ARM](docs/start/free-vpn-windows.ru.md) есть свой установщик и ZIP, копия x64 перейдёт на них с обновлением. Окна установки говорят на языке вашей Windows. Если свет погас при включённом VPN, [прежний прокси вернётся при следующем входе](docs/start/fix-internet.ru.md#after-a-power-cut). Прежде чем версия станет самой новой, все её файлы смотрит [Microsoft Defender](docs/program/download-warnings.ru.md).
- **Windows: a build of its own for ARM, Setup in your language, and the internet after a power cut.** [Laptops with an ARM processor](docs/start/free-vpn-windows.md) get their own installer and ZIP, and an x64 copy moves to them with an update. Setup speaks the language of your Windows. If the power goes out while the VPN is on, [your previous proxy comes back at the next sign-in](docs/start/fix-internet.md#after-a-power-cut). Before a version becomes the newest one, [Microsoft Defender](docs/program/download-warnings.md) looks at all of its files.
- **[Linux: одна кнопка на любом рабочем столе и установка двойным щелчком](docs/start/free-vpn-linux.ru.md).** Кнопка «Подключить» сама направляет браузер через VPN в KDE, на Linux Mint, Kali и других рабочих столах, а не только в GNOME. Если какой-то браузер не слушается, страница скажет об этом и откроет его отдельное окно через VPN. Для Ubuntu, Debian, Mint, Kali, Zorin OS, Fedora и openSUSE есть файлы .deb и .rpm, для Arch рецепт сборки. Погас свет при включённом VPN? Прежние настройки вернутся [при следующем входе](docs/start/free-vpn-linux.ru.md#power-cut). Запуск из исходников подсказывает [одну нужную команду](docs/start/linux-distributions.ru.md) для вашей системы.
- **[Linux: one button on any desktop and a double click to install](docs/start/free-vpn-linux.md).** Connect points the browser at the VPN on KDE, Linux Mint, Kali and other desktops, not only on GNOME. If a browser does not follow, the page says so and opens a separate window of it through the VPN. Ubuntu, Debian, Mint, Kali, Zorin OS, Fedora and openSUSE get .deb and .rpm files, Arch a recipe to build. The power went out while the VPN was on? Your previous settings come back [at the next login](docs/start/free-vpn-linux.md#power-cut). A start from the sources names [the one command](docs/start/linux-distributions.md) that your system needs.
- **[Файлы OpenVPN и ссылки нажатием](docs/start/i-have-a-key.ru.md#openvpn).** Файл .ovpn от работы, учёбы или другого VPN подключается прямо в программе и в приложении для Android, имя и пароль она спросит сама. На компьютере можно включить переключатель, и ссылка на сервер из чата откроется одним нажатием: программа покажет сервер и спросит, добавить ли его. Читаются и ссылки TrustTunnel (tt://), а в файлах Clash ещё ShadowQUIC и Sudoku.
- **[OpenVPN files and links by a click](docs/start/i-have-a-key.md#openvpn).** An .ovpn file from work, studies or another VPN connects right in the program and in the Android app, which ask for the name and the password themselves. On a computer you can turn on a switch, and a server link from a chat opens by one click: the program shows the server and asks whether to add it. TrustTunnel links (tt://) are read too, and ShadowQUIC and Sudoku in Clash files.
- **[Домашний интернет в поездке](docs/start/home-exit.ru.md#meeting) теперь и без открытого порта.** Провайдер не даёт дому своего адреса или дома два роутера подряд? Компьютер и телефон найдут друг друга через точку встречи, а дальше общаются напрямую. Сменился адрес дома, а код остаётся прежним. Так же можно [поделиться интернетом с близким](docs/vpn/access-for-others.ru.md#поделиться-без-открытого-порта). Точка встречи узнаёт адреса обеих сторон, но не видит трафик, и некоторые сети встретиться не могут: программа скажет об этом сразу. Если вы скрываете свой адрес, она спросит, прежде чем открыть выход.
- **[Your home internet while travelling](docs/start/home-exit.md#meeting) now works without an open port too.** Does your provider give your home no address of its own, or are there two routers in a row? The computer and the phone find each other through a meeting point and then talk directly. When the address of your home changes, the code stays the same. You can [share your internet with someone close](docs/vpn/access-for-others.md#share-without-an-open-port) the same way. The meeting point learns the addresses of both sides but does not see the traffic, and some networks cannot meet: the app says so at once. If you hide your address, it asks before it opens the exit.
- **[Установка на телефон по кабелю](docs/start/phone-android.ru.md#by-cable)** исправлена для Android 10 и новее: система отказывалась от нашей команды. То же касалось телевизоров.
- **[Installing on a phone by cable](docs/start/phone-android.md#by-cable)** is fixed for Android 10 and newer: the system refused our command. Televisions were affected too.
- **[Всё ли в порядке?](docs/start/it-does-not-work.ru.md#health)** На компьютере одно нажатие проверяет интернет, часы, сеть, другой VPN, серверы, место на диске и версию и говорит, что исправить первым. Там же можно [войти в Wi-Fi отеля](docs/start/hotel-wifi.ru.md) в отдельном окне, проверить, уйдёт ли что-нибудь мимо VPN при обрыве связи, и увидеть программы, которые идут мимо него.
- **[Is everything all right?](docs/start/it-does-not-work.md#health)** On a computer one press looks at the internet, the clock, the network, another VPN, the servers, free space and the version, and says what to repair first. From there you can also [sign in to hotel Wi-Fi](docs/start/hotel-wifi.md) in a separate window, check whether anything gets past the VPN when the connection breaks, and see the programs that go past it.
- **[Для чего вам VPN, пробный звонок и сервер быстрее](docs/vpn/test-call.ru.md).** Под страной появилась строка **Для чего**: **Всё**, **Видео**, **Звонки**, **Игры**, **ИИ**. Программа сравнит серверы подключения и возьмёт подходящий, а выбор останется и при смене сервера. В разделе **Скорость и чистота** пробный звонок за десять секунд скажет, пройдёт ли голос, а рядом проверяются Telegram, WhatsApp, Discord и Zoom. Если загрузка долго идёт медленно, программа предложит сервер быстрее, но сама его не сменит.
- **[What you use the VPN for, a trial call and a faster server](docs/vpn/test-call.md).** Under the country there is a line **What for**: **Everything**, **Video**, **Calls**, **Games**, **AI**. The app compares the servers of the connection and takes the one that suits, and the choice stays when the server changes. Under **Speed and cleanliness** a trial call tells in ten seconds whether a voice gets through, next to a check of Telegram, WhatsApp, Discord and Zoom. When a download stays slow, the app offers a faster server but does not change it by itself.
- **[Новая версия и серверы с флешки](docs/start/without-internet.ru.md#один-файл-для-четырёх-систем).** Перетащите файл `.pwpack` или набор для поездки на страницу **Интернет**. Программа без интернета скажет, настоящий ли файл, свежи ли серверы и для каких систем он подходит, обновится из него и добавит серверы. Приложение для Android открывает те же файлы. Чужой, изменённый и старый файл не принимается. Запасные места для новых версий теперь проверяются по подписи проекта. Сами эти места пока пусты, и готового файла `.pwpack` от проекта ещё нет.
- **[A new version and servers from a USB stick](docs/start/without-internet.md#one-file-for-four-systems).** Drop a `.pwpack` file or a travel kit on the page **Internet**. Without internet the app says whether the file is real, how fresh its servers are and for which systems it is, updates itself out of it and adds the servers. The Android app opens the same files. A foreign, changed or older file is refused. The spare places for new versions are now checked by the signature of the project. These places themselves are still empty, and the project does not publish a `.pwpack` file yet.
- **[Бесплатные серверы](docs/vpn/server-lists.ru.md#who-stands-where) стали надёжнее.** Раньше 85 из 100 мест короткого списка занимал один владелец, а из 1828 строк общего списка почти половина вела на одни и те же машины. Теперь разные машины и владельцы идут по очереди, в том числе в профилях для iPhone. Работающий сервер больше не пропадает из списка из-за того, что чужой список не загрузился, а сервер с поддельными страницами уходит на 14 дней. В саму программу и приложение для Android мы теперь кладём серверы, которые работают уже много дней: они нужны, когда GitHub закрыт.
- **[The free servers](docs/vpn/server-lists.md#who-stands-where) are more reliable.** One owner had 85 of the 100 places in the short list, and almost half of the 1,828 entries of the main list led to the same machines. Now different machines and owners take turns, also in the iPhone profiles. A working server no longer disappears because a list of somebody else did not arrive, and a server with false pages is out for 14 days. The servers inside the program and the Android app are now those that have worked for many days: they are needed where GitHub is closed.
- **[Подсказки, когда непонятно, что делать](docs/program/everyday-help.ru.md).** Если закрыть программу, вкладка скажет об этом и вернётся сама, когда вы снова её откроете, а закладка покажет понятную страницу вместо ошибки браузера. Раздел **Что вы меняли** собирает всё, что отличается от обычных настроек, и возвращает их по одной или вместе, а защиту не трогает. После отключения видно, сколько вы были в сети через VPN. Если сервер не нашёлся, программа скажет, работают ли сами серверы.
- **[Help for the moments when you wonder what to do](docs/program/everyday-help.md).** If you close the program, its tab says so and comes back by itself when you open it again, and a bookmark shows a clear page instead of a browser error. **What you have changed** lists everything that differs from the usual settings and takes it back one by one or together, and leaves the protection alone. After a disconnection you see how long you were on the VPN. If no server was found, the program says whether the servers themselves work.
- **[Android: поделиться сайтом, страны под запретом и что происходило](docs/start/phone-android.ru.md#share-a-site).** Сайт не открылся? Нажмите в браузере «Поделиться» и выберите Workbench VPN: приложение узнает причину или найдёт сервер, который его откроет. Можно запретить страны, две минуты возвращать прежний сервер, посмотреть, что было с VPN, и расход трафика по дням со своим лимитом.
- **[Android: поделиться сайтом, страны под запретом и что происходило](docs/start/phone-android.ru.md#share-a-site).** Сайт не открылся? Нажмите в браузере «Поделиться» и выберите Workbench VPN: приложение узнает причину или найдёт сервер, который его откроет. Можно запретить страны, в течение двух минут вернуть прежний сервер, посмотреть, что было с VPN, и расход трафика по дням со своим лимитом.
- **[Android: share a site, leave countries out and see what happened](docs/start/phone-android.md#share-a-site).** A site does not open? Tap “Share” in the browser and choose Workbench VPN: the app finds out why, or finds a server that opens it. You can leave countries out, go back to the previous server for two minutes, see what happened to the VPN, and see traffic by days with your own limit.
- **Страница «Интернет» говорит точнее.** При ошибке сертификата рядом с ответом стоит причина, у звонков и туннелей названа настоящая ошибка, а приставка узнаёт, что сейчас проходят только сайты и Telegram. Формы раздачи помнят прошлый выбор. Настройки с другого компьютера больше не снимают защиту, которая включена на этом. Долгая передача файла с [домашнего компьютера](docs/start/home-pc-remote.ru.md) не обрывается через пять минут.
- **The page Internet says more exactly what happens.** The reason of a certificate error stands beside the answer, calls and tunnels name the real fault, and a console learns that only sites and Telegram pass now. The forms of sharing remember the last choice. Settings from another computer no longer take away a protection that is on here. A long transfer from your [home computer](docs/start/home-pc-remote.md) does not break off after five minutes.
- **Картинки на вашем языке.** На сайте, в инструкциях и в README программа показана на всех 24 языках, раньше половина языков видела английские окна. [Все картинки снимаются заново одной командой](docs/development/pictures.ru.md). На арабских, персидских и урду страницах число найденных прокси больше не читается задом наперёд: 20, а не 02. На азербайджанском, бирманском, казахском и узбекском страны названы на своём языке, раньше их имена были на языке браузера.
- **Pictures in your language.** The website, the guides and the README show the program in all 24 languages. Before, half of them saw English windows. [One command takes every picture again](docs/development/pictures.md). On Arabic, Persian and Urdu pages the number of found proxies no longer reads backwards: 20 and not 02. In Azerbaijani, Burmese, Kazakh and Uzbek the countries have names in these languages. Before, they came in the language of the browser.
- **[Интернет возвращается после сбоев](docs/vpn/when-it-breaks.ru.md).** Мы убивали программу, её компоненты и серверы в каждый момент подключения на настоящих Windows, macOS и Linux, а виртуальному компьютеру выдёргивали питание, усыпляли его и меняли ему сеть. На Mac в режиме **Весь компьютер** упавший компонент возвращается за две секунды вместо 38, а на Windows этот режим больше не сообщает изредка «нет рабочего сервера», когда сервер работает. Если замолчали все серверы, а защита не включена, сайты открываются напрямую самое большее через 20 секунд, и окно за несколько секунд говорит, что связи нет. Если программу закрыл сбой в момент подключения, браузер на Linux с GNOME больше не остаётся без интернета. Если упал помощник, который возвращает настройки, браузер больше не уходит мимо VPN. После отключения света откройте программу: прежние настройки вернёт она.
- **[The internet comes back after a fault](docs/vpn/when-it-breaks.md).** We killed the app, its parts and the servers at every moment of a connection on real Windows, macOS and Linux, and a virtual computer lost its power, fell asleep and changed its network. On a Mac with **Entire computer** a crashed component is back in two seconds instead of 38, and on Windows this mode no longer says now and then that no server works while one does. When every server falls silent and no protection is on, sites open directly after 20 seconds at most, and the window says within seconds that there is no connection. When the app is ended in the middle of connecting, the browser on Linux with GNOME no longer stays without internet. When the helper that puts the settings back crashes, the browser no longer goes past the VPN. After a power cut open the app: it puts the old settings back.
- **[Пауза VPN, значок у часов и возврат прежнего сервера](docs/start/connect.ru.md#pause).** Одно нажатие ставит VPN на паузу на 5, 15 или 60 минут, и он включается сам через тот же сервер, даже после сна и перезапуска программы. Если вы прячете адрес, программа сначала спросит. Можно отключить VPN через час. В Windows и Linux программа после подключения предложит значок у часов: в его меню есть пауза, страна и прежний сервер, и говорит он теперь на всех 24 языках. Сам значок не появится. Если игровой сервер замолчал, причина и три кнопки видны на главной странице. Среди инструментов находятся «Minecraft», «пауза» и «зеркало».
- **[A pause of the VPN, the icon next to the clock and the way back to the previous server](docs/start/connect.md#pause).** One press pauses the VPN for 5, 15 or 60 minutes, and it comes back by itself through the same server, also after a sleep or a restart of the app. If you hide your address, the app asks first. The VPN can end by itself in an hour. On Windows and Linux the app offers an icon next to the clock after you connect: its menu has the pause, the country and the previous server, and now speaks all 24 languages. The icon never appears by itself. When the server of a game goes silent, the reason and three buttons are on the first page. “Minecraft”, “pause” and “mirror” are found among the tools.
- **[Обновление вручную](docs/program/old-versions.ru.md).** Новый AppImage для Linux и новый переносимый комплект для Windows теперь сами берут серверы, ключи и настройки у прежней версии рядом. Раньше они начинали с чистого листа. Если старая программа ещё работает, она закроется, а новая займёт её место и подключится снова. На Windows и Mac запуск вместе с компьютером переходит к новой программе, даже если она лежит в другой папке. Исправлена редкая ошибка, из-за которой программа могла не открыться с первого раза. На Windows «Удалить всё» и очистка результатов теперь убирают и готовые списки прокси. «Замок для ключей» заработал на Mac. Открытая страница программы после обновления открывается заново сама.
- **[Updating by hand](docs/program/old-versions.md).** A new AppImage for Linux and a new portable kit for Windows now take the servers, keys and settings of the earlier version beside them. They used to start empty. If the old app is still running, it closes, and the new one takes its place and connects again. On Windows and Mac, start at login moves to the new app even if it lies in another folder. Fixed a rare error that could keep the app from opening at the first try. On Windows, deleting everything and clearing the results now also removes the finished proxy lists. "Lock keys with the system" now works on a Mac. A page of the app that stayed open opens itself anew after an update.
- **[Экранный диктор читает главное один раз и не теряет место](docs/program/accessibility.ru.md).** NVDA и VoiceOver каждую ночь сами проходят путь от первого запуска до отключения. VoiceOver больше не говорит «Не подключено» в момент подключения, слово «Подключено» не звучит трижды, а после обрыва фокус сразу на кнопке «Попробовать ещё раз». [Сутки непрерывной работы](docs/development/day-check.ru.md) показали: программа не замедляется и не копит память. [Ссылки и файлы от незнакомых людей](SECURITY.md#check-ru) мы каждую ночь портим миллионами способов и чиним всё, что от этого ломается. Испорченный набор в дорогу, список прокси или мостов и файл с другого компьютера теперь получают ясный отказ.
- **[A screen reader says the main thing once and does not lose its place](docs/program/accessibility.md).** Every night NVDA and VoiceOver go the way from the first start to the end of a connection by themselves. VoiceOver no longer says "Not connected" at the moment of the connection, "Connected" is not read three times, and after a break the focus is on **Try again**. [A day without a stop](docs/development/day-check.md) has shown that the app does not slow down and does not pile up memory. Every night we damage [links and files of strangers](SECURITY.md#check) in millions of ways and repair whatever breaks. A damaged kit for a trip, a damaged list of proxies or bridges and a damaged file from another computer now get a clear refusal.
- **[Роутер с OpenWrt](docs/start/openwrt-vpn.ru.md).** Страница с одной кнопкой ставится и на OpenWrt 25.12. На ней можно вставить ссылку на свой сервер, проверить его и подключиться, отметить, какие устройства дома идут напрямую, а какие через VPN, и оставить открытые порты доступными снаружи. Если сервер замолчал, страница говорит об этом раньше, а обновление пакета больше не снимает защиту.
- **[A router with OpenWrt](docs/start/openwrt-vpn.md).** The page with one button now installs on OpenWrt 25.12 too. Paste the link of your own server, check it and connect, choose which devices at home go directly and which through the VPN, and keep opened ports reachable from outside. The page notices a silent server sooner, and an update of the package no longer lifts the protection.
- **[Сквозь блокировки быстрее, и ключ открывается у близкого с первого раза](docs/vpn/server-lists.ru.md#hosting).** Компьютер и Android запоминают, какие хостинги проходят в каждой вашей сети, и раньше спрашивают их серверы. С «Всегда скрывать мой адрес» Android подключается до 15 секунд быстрее. Если в свежем списке одни молчащие серверы, компьютер пробует и встроенные. Ключи своего сервера раз в неделю и перед выпуском проверяются в v2rayNG, sing-box, Hiddify, Xray и Mihomo, профиль для iPhone каждый день проверяется в самой новой версии sing-box. В Hiddify один ключ теперь передаётся копированием или кодом, потому что ссылку на него эта программа не открывает. На странице [«Что работает у операторов»](https://proxyworkbench.com/networks.ru.html) видно, что программа открывает за шестью фильтрами нашей лаборатории, а в отчёте появились крупные операторы ещё 14 стран.
- **[Through blocks sooner, and a key opens for somebody close at once](docs/vpn/server-lists.md#hosting).** The computer and Android remember which hosting companies pass in each of your networks and ask their servers earlier. With “Always hide my address” Android connects up to 15 seconds sooner. When a fresh list has only silent servers, the computer tries those of the package as well. Once a week and before a release, keys of an own server are checked in v2rayNG, sing-box, Hiddify, Xray and Mihomo, and the iPhone profile is read by the newest sing-box every day. A single key now goes into Hiddify by copying or by the code, because that app does not open a link to it. [What works by operator](https://proxyworkbench.com/networks.html) shows what the app opens behind six filters of our laboratory, and the report knows the large operators of 14 more countries.
- **[Пауза VPN, значок у часов и возврат прежнего сервера](docs/start/connect.ru.md#pause).** Поставьте VPN на паузу на 5, 15 или 60 минут — он включится сам через тот же сервер, даже после сна или перезапуска. Если вы прячете адрес, программа сначала спросит. Можно отключить VPN через час или две минуты вернуть прежний сервер одной кнопкой. В Windows и Linux после подключения предлагается значок у часов: пауза, страна и прежний сервер на 24 языках. Если игровой сервер замолчал, причина и три кнопки видны на главной странице.
- **[Весь компьютер без пароля каждый раз](docs/start/whole-computer.ru.md#подключаться-без-вопроса-каждый-раз).** В разделе **Больше не спрашивать** разрешите один раз, и VPN для всех программ включается без запроса системы, в том числе после перезагрузки. Программа предлагает это после первого включения режима «Весь компьютер». Забрать разрешение можно там же кнопкой **Снова спрашивать каждый раз**. По умолчанию ничего не меняется.
- **[Всё ли в порядке?](docs/start/it-does-not-work.ru.md#health)** Одно нажатие проверяет интернет, часы, сеть, другой VPN, серверы, место на диске и версию и говорит, что исправить первым. Там же [вход в Wi-Fi отеля](docs/start/hotel-wifi.ru.md) в отдельном окне, проверка на утечку при обрыве связи и список программ, которые идут мимо VPN.
- **[Что открывается и что не так с сайтом](docs/vpn/site-fit.ru.md).** Одна кнопка показывает, открываются ли YouTube, Telegram, Instagram, ChatGPT и ваши сайты, и ищет другой сервер для закрытого. Для любого сайта программа называет виновника: сайт, сервер или ваш интернет, и позволяет закрепить сервер за сайтом. При сравнении прямого пути и VPN все адреса одного сайта идут одним путём.
- **[Для чего вам VPN, пробный звонок и сервер быстрее](docs/vpn/test-call.ru.md).** Под страной появилась строка **Для чего**: **Всё**, **Видео**, **Звонки**, **Игры**, **ИИ**. В разделе **Скорость и чистота** пробный звонок за десять секунд покажет, пройдёт ли голос, рядом проверяются Telegram, WhatsApp, Discord и Zoom. Если загрузка долго идёт медленно, программа предложит сервер быстрее, но сама его не сменит.
- **[Интернет возвращается после сбоев](docs/vpn/when-it-breaks.ru.md).** Мы обрывали программу, её части и серверы, усыпляли, меняли сеть и отключали питание на настоящих Windows, macOS и Linux. На Mac в режиме **Весь компьютер** упавший компонент возвращается за две секунды вместо 38, на Windows исчезли редкие ложные отказы, без защиты при молчащих серверах сайты открываются напрямую не позже чем через 20 секунд, а на Linux с GNOME браузер не остаётся без сети после сбоя.
- **[Первая страница говорит прямо](docs/start/connect.ru.md) и защита адреса строже.** Видно, идёт ли через VPN весь компьютер или только браузер, и **Весь компьютер** можно включить до подключения. При отказе от пароля с защитой адреса программа больше не переходит сама на защиту одного браузера. Проверка утечек сначала спрашивает разрешение.
- **[Первая страница открывается быстрее](docs/vpn/server-lists.ru.md#first-page) и бесплатные серверы надёжнее.** Сначала пробуются уже сохранённые серверы, а списки загружаются позже. Разные машины и владельцы теперь идут по очереди (в том числе в профилях для iPhone), работающий сервер не пропадает из-за сбоя чужого списка, серверы с подменой страниц откладываются на 14 дней, а во встроенный запас попадают давно работающие серверы.
- **[Любой телевизор или приставка через этот компьютер](docs/start/tv-through-computer.ru.md).** PlayStation, Xbox, Switch, Apple TV, Samsung и LG выходят в интернет через VPN вашего Mac или Windows вместе с играми и голосом. Программа находит устройство и показывает четыре числа для ввода; роутер остаётся прежним, а при обрыве VPN интернет на устройстве закрывается.
- **[Домашний компьютер](docs/start/home-pc-remote.ru.md) и [Minecraft с другом](docs/start/minecraft-with-friend.ru.md) по одному приглашению.** Гость получает только один выбранный порт: экран, файлы или игру. В назначенный час доступ закрывается сам, видно, кто подключён, долгая передача файла не обрывается через пять минут, а мир Minecraft Java сам появляется у друга в игре.
- **[Домашний интернет в поездке](docs/start/home-exit.ru.md#meeting) без открытого порта.** Если провайдер не даёт дому своего адреса или дома два роутера подряд, компьютер и телефон находят друг друга через точку встречи, а код остаётся прежним при смене адреса дома. Так же можно [поделиться интернетом с близким](docs/vpn/access-for-others.ru.md#поделиться-без-открытого-порта). Если вы скрываете адрес, программа сначала спросит.
- **[Домашние устройства рядом с VPN](docs/vpn/nearby-devices.ru.md).** Принтер, AirPlay, Chromecast, камера и умный дом работают при включённом VPN всего компьютера без утечек наружу; это проверяется каждую ночь на Linux. Если принтер закрыт, на странице **Интернет** появляется плитка **Принтер дома**.
- **[Роутер с OpenWrt](docs/start/openwrt-vpn.ru.md).** Страница с одной кнопкой ставится и на OpenWrt 25.12. Можно вставить ссылку на свой сервер, выбрать, какие устройства дома идут напрямую, а какие через VPN, и оставить открытые порты доступными снаружи. Молчащий сервер замечается раньше, а обновление пакета не снимает защиту.
- **[Файлы OpenVPN и ссылки нажатием](docs/start/i-have-a-key.ru.md#openvpn).** Файл `.ovpn` от работы, учёбы или другого VPN подключается прямо в программе и на Android. На компьютере по переключателю ссылки на серверы из чата открываются одним нажатием с показом сервера и вопросом. Поддерживаются TrustTunnel (`tt://`), ShadowQUIC и Sudoku в файлах Clash.
- **[Сквозь блокировки быстрее](docs/vpn/server-lists.ru.md#hosting) и проверка чужих приложений.** Компьютер и Android запоминают, какие хостинги проходят в каждой вашей сети, и спрашивают их серверы раньше; на Android с защитой адреса подключение до 15 секунд быстрее. Ключи своего сервера регулярно проверяются в v2rayNG, sing-box, Hiddify, Xray и Mihomo, профиль для iPhone — каждый день в самом новом sing-box. В Hiddify один ключ передаётся копированием или кодом. На странице [«Что работает у операторов»](https://proxyworkbench.com/networks.ru.html) видна таблица лаборатории и крупные операторы ещё 14 стран.
- **[Свой сервер с Windows](docs/start/own-server.ru.md) и [сервер IKEv2](docs/start/iphone-own-server.ru.md).** Настройка арендованного сервера из программы на Windows теперь работает и принимает ключи от `ssh-keygen`. Сервер IKEv2 переживает перезапуск, уживается с ufw и Docker и сразу отключает потерянный телефон: если он у вас уже есть, выполните команду `install` ещё раз.
- **[Обновление без потерь и вручную](docs/program/old-versions.ru.md).** С 4.3, 4.5, 4.6 и 4.7 переходят серверы, ключи, настройки и защиты. Новый AppImage и переносимый ZIP подхватывают данные рядом, запуск вместе с компьютером переходит к новой папке, а открытая вкладка обновляется сама. Если новая версия не запустилась, прежняя возвращает и свою базу. Исправлен сбой обновления из 4.7.0, «Замок для ключей» работает на Mac и не убирает рабочие серверы, копии базы находятся после переноса папки.
- **[Новая версия и серверы с флешки](docs/start/without-internet.ru.md#один-файл-для-четырёх-систем) и [запасные места](docs/development/spare-places.ru.md).** Перетащите `.pwpack` или набор для поездки на страницу **Интернет** или откройте на Android: без сети видно, настоящий ли файл, свежи ли серверы и для каких систем он подходит. Запасные места обновлений переведены на отдельный ключ подписи, отделённый от ключа списков серверов, усилена защита от подмены и старых записок; сами места включаются отдельно после выпуска 4.8.0.
- **[Windows](docs/start/free-vpn-windows.ru.md):** своя сборка для процессоров ARM (копия x64 перейдёт на неё с обновлением), установщик на вашем языке и проверка всех файлов выпуска через [Microsoft Defender](docs/program/download-warnings.ru.md). Погас свет при включённом VPN? Прежние настройки вернутся [при следующем входе](docs/start/fix-internet.ru.md#after-a-power-cut). Раздача по Wi-Fi работает и в режиме «Весь компьютер».
- **[Linux](docs/start/free-vpn-linux.ru.md):** файлы `.deb` и `.rpm` (x86_64 и arm64) и рецепт сборки для Arch. Кнопка «Подключить» сама направляет браузер через VPN в KDE, на Mint, Kali и других рабочих столах, а не только в GNOME. Прежние настройки возвращаются и [после отключения света](docs/start/free-vpn-linux.ru.md#power-cut). Запуск из исходников подсказывает [одну нужную команду](docs/start/linux-distributions.ru.md) для вашей системы.
- **[Android: поделиться сайтом, запрет стран и история](docs/start/phone-android.ru.md#share-a-site).** Сайт не открылся? Нажмите в браузере «Поделиться» и выберите Workbench VPN: приложение узнает причину или найдёт сервер. Можно запретить страны, две минуты возвращать прежний сервер, смотреть историю событий без адресов и расход по дням за 60 дней со своим лимитом. В **Раздать VPN** появился адрес `/proxy.pac`, уведомления учитывают незаметный режим, а [установка по кабелю](docs/start/phone-android.ru.md#by-cable) исправлена для Android 10 и новее.
- **[Android на телевизоре и старом телефоне](docs/start/android-tv.ru.md#from-a-phone).** Телефон сам скачает, проверит и раздаст по Wi-Fi файл для телевизора, приставки или хромбука. Внутри приложения работает помощь за три вопроса без интернета и с пульта. Отказ сервера виден через 15 секунд на включённом экране, добавление сервера можно отменить даже после закрытия, а на Android 17 приложение подсказывает, где открыть доступ к Wi-Fi.
- **[Найденные прокси сразу для вашей программы](docs/proxies/export-formats.ru.md):** 14 форматов — 3proxy, Squid, nginx, Glider, Xray, ProxyChains, Surge, Quantumult X, Playwright, Prometheus, ZeroOmega, curl, Telegram и Markdown. Окно, командная строка и API отдают одинаковый файл, 3proxy больше не строит цепочку через все прокси, а пустой список не выпускает напрямую. Программа замечает заброшенные списки и предупреждает о сети, где «открывается» любой адрес. Добавлены проверки WhatsApp и LinkedIn, примеры для Java, C#, PHP и Puppeteer работают с паролем.
- **Ротирующий прокси, Docker и [API](docs/automation/api-access.ru.md).** Долгие загрузки не обрываются через пять минут, а опечатка в адресе не отправляет рабочие прокси на отдых. «Открыть в Telegram» передаёт и пароль, проверка не сдаётся при потере сети и учитывает оба адреса (IPv4 и IPv6). Ключ, ограниченный своими списками, не меняет чужие; выборки `top` и `random` фильтруются по стране и протоколу, а контейнер VPN называет настоящую причину отказа и закрывает запросы имён мимо VPN.
- **[Инструкции без интернета](docs/start/without-internet.ru.md#читать-инструкции-без-интернета).** 40 главных инструкций на 24 языках и две справки о программе на английском и русском теперь лежат внутри программы (**Как это работает → Инструкции без интернета**) с поиском по названиям и заголовкам, крупным шрифтом и печатью.
- **Страница [«Работает ли сейчас?»](https://proxyworkbench.com/status.ru.html)** показывает состояние бесплатных серверов, график за семь дней, какие сервисы открываются, свежую версию и шаги помощи, даже если часы на устройстве сбиты.
- **[Куда программа ходила сама](docs/program/what-it-asks.ru.md).** В разделе **Интернет → Все способы и настройки** появился живой список имён сайтов, к которым сама программа обращалась с момента запуска: причина, число обращений, время и отметка **напрямую** или **через VPN**. Хранится только в памяти и исчезает после закрытия.
- **[Поиск по инструкциям](https://proxyworkbench.com/guides.ru.html) на сайте** работает на вашем устройстве без отправки текста на сервер, прощает одну опечатку и окончания и ведёт прямо к нужному разделу.
- **[«Что нового» внутри программы](docs/program/about-page.ru.md).** После обновления открывается список главных изменений с кнопкой **Показать**, которая ведёт прямо к нужному месту и ничего не включает сама.
- **[Подсказки на каждый день](docs/program/everyday-help.ru.md) и слабые компьютеры.** Закрытая программа оставляет понятную вкладку и сама возвращается при запуске, раздел **Что вы меняли** возвращает обычные настройки, а сообщения в окне, терминале и на Android называют причину и следующий шаг. В простом виде убраны тяжёлые эффекты и предлагается экономный режим, а на простом экране **Проверка** есть выбор количества (20, 50, 100).
- **[Экранные дикторы](docs/program/accessibility.ru.md), [сутки работы](docs/development/day-check.ru.md) и [поиск ошибок](SECURITY.md#check-ru).** NVDA и VoiceOver каждую ночь проходят путь от запуска до отключения без лишних повторов. Сутки работы на Linux и Windows не тормозят и не копят память. Чужие ссылки и файлы каждую ночь проверяются миллионами испорченных вариантов и получают ясный отказ.
- **Слова и картинки на 24 языках.** Программу, Android, инструкции, сайт и расширение перечитали на всех 24 языках, [снимки сделаны на языке страницы](docs/development/pictures.ru.md). Исправлены числа в языках справа налево, названия стран, выпадающие списки, узкие экраны на телефонах и отступы. Для iPhone `sing-box` поставлен первым в подборщике.
- **[Расширение для браузера](docs/start/extension.ru.md)** подключается к шлюзу программы по паролю, не подменяет неверный прокси другим, сохраняет домены на любом языке и говорит, когда прокси занят другим расширением.
- **[Бот в Telegram](docs/start/iphone-telegram.ru.md) и сайт.** В боте появились `/status`, выбор языка, ответы на обычные сообщения подборкой до трёх инструкций, подсказки шагов и задержки стран в мини-приложении, кнопка обновления старого списка и быстрый переход «Рассказать другу». На сайте запасной источник списков включается автоматически.

- **[A pause for the VPN, the icon next to the clock and the previous server](docs/start/connect.md#pause).** Pause the VPN for 5, 15 or 60 minutes — it comes back by itself through the same server, even after sleep or a restart. If you hide your address, the app asks first. You can turn it off in an hour or return to the previous server with one button for two minutes. On Windows and Linux an icon by the clock is offered after connecting: pause, country and previous server in 24 languages. If a game server goes silent, the reason and three buttons appear on the main page.
- **[The whole computer without a password each time](docs/start/whole-computer.md#connect-without-a-question-each-time).** In **Do not ask any more**, allow it once and the VPN for all programs turns on without a system prompt, including after a restart. The app offers this after you use “Entire computer” once. You can revoke it in the same place with **Ask me every time again**. By default nothing changes.
- **[Is everything all right?](docs/start/it-does-not-work.md#health)** One press checks the internet, the clock, the network, another VPN, the servers, free disk space and the version, and names what to repair first. It also holds [hotel Wi-Fi sign-in](docs/start/hotel-wifi.md) in a separate window, a break check for leaks and the list of programs going past the VPN.
- **[What opens and what is wrong with a site](docs/vpn/site-fit.md).** One button shows whether YouTube, Telegram, Instagram, ChatGPT and your own sites open, and looks for another server for a closed one. For any site the app names who is to blame: the site, the server or your internet, and lets you pin a server to a site. When comparing direct and VPN paths, all addresses of one site go the same way.
- **[What you need the VPN for, a trial call and a faster server](docs/vpn/test-call.md).** Under the country there is a line **What for**: **Everything**, **Video**, **Calls**, **Games**, **AI**. Under **Speed and cleanliness** a ten-second trial call shows whether voice gets through, beside checks of Telegram, WhatsApp, Discord and Zoom. If a download stays slow, the app offers a faster server without switching by itself.
- **[The internet comes back after a failure](docs/vpn/when-it-breaks.md).** We killed the app, its parts and the servers, suspended, changed networks and cut power on real Windows, macOS and Linux machines. On a Mac with **Entire computer**, a crashed part returns in two seconds instead of 38; on Windows rare false refusals are gone; without protection and with silent servers, sites open directly within 20 seconds; and on Linux with GNOME a crash no longer leaves the browser offline.
- **[The first page speaks plainly](docs/start/connect.md) and address protection is stricter.** You see whether the whole computer or only the browser uses the VPN, and **Entire computer** can be turned on before connecting. When you always hide your address and refuse the password prompt, the app no longer switches to browser-only protection by itself. The leak check asks permission first.
- **[A faster first page](docs/vpn/server-lists.md#first-page) and more reliable free servers.** Saved servers are tried first and lists load afterwards. Different machines and owners now take turns (including in iPhone profiles), a working server no longer vanishes because someone else’s list failed, servers that forge pages rest for 14 days, and the built-in reserve keeps long-lived servers.
- **[Any TV or console through this computer](docs/start/tv-through-computer.md).** PlayStation, Xbox, Switch, Apple TV, Samsung and LG go online through the VPN of your Mac or Windows computer, games and voice included. The app finds the device and shows four numbers to enter; the router stays unchanged, and when the VPN drops the device’s internet closes.
- **[Your home computer](docs/start/home-pc-remote.md) and [Minecraft with a friend](docs/start/minecraft-with-friend.md) by one invitation.** The guest gets only the one chosen port: screen, files or a game. Access closes by itself at the chosen hour, you see who is connected, long file transfers no longer stop after five minutes, and a Minecraft Java world appears in your friend’s game automatically.
- **[Your home internet while travelling](docs/start/home-exit.md#meeting) without an open port.** If your provider gives your home no address of its own or you have two routers in a row, computer and phone find each other through a meeting point and the code stays the same when your home address changes. You can [share your internet with someone close](docs/vpn/access-for-others.md#share-without-an-open-port) the same way. If you hide your address, the app asks first.
- **[Home devices beside the VPN](docs/vpn/nearby-devices.md).** Printers, AirPlay, Chromecast, cameras and smart-home devices work with the whole-computer VPN on and no leaks outside, checked nightly on Linux. If a printer is blocked, a **Home printer** tile appears on the **Internet** page.
- **[A router with OpenWrt](docs/start/openwrt-vpn.md).** The one-button page installs on OpenWrt 25.12 too. Paste the link of your own server, choose which home devices go directly and which through the VPN, and keep opened ports reachable from outside. A silent server is noticed sooner, and updating the package no longer lifts protection.
- **[OpenVPN files and links by a click](docs/start/i-have-a-key.md#openvpn).** An `.ovpn` file from work, university or another VPN connects right in the app and on Android. On a computer, a switch lets server links from chats open with one click, showing a preview and asking first. TrustTunnel (`tt://`), ShadowQUIC and Sudoku in Clash files are supported too.
- **[Through blocks sooner](docs/vpn/server-lists.md#hosting) and checks in other apps.** Computer and Android remember which hosting companies pass in each network and ask their servers earlier; on Android with address protection, connecting is up to 15 seconds faster. Own-server keys are regularly checked in v2rayNG, sing-box, Hiddify, Xray and Mihomo, and the iPhone profile daily in the newest sing-box. A single key goes into Hiddify by copy or code. [What works by operator](https://proxyworkbench.com/networks.html) shows the lab table and large operators of 14 more countries.
- **[Your own server from Windows](docs/start/own-server.md) and the [IKEv2 server](docs/start/iphone-own-server.md).** Setting up a rented server from Windows now works and accepts keys from `ssh-keygen`. The IKEv2 server survives a restart, works alongside ufw and Docker, and cuts off a lost phone at once: if you already have one, run `install` once more.
- **[Updating without loss and by hand](docs/program/old-versions.md).** Servers, keys, settings and protections carry over from 4.3, 4.5, 4.6 and 4.7. A new AppImage and portable ZIP pick up data beside them, start at login moves to the new folder, and an open tab reloads itself. If a new version fails to start, the old one restores its database too. The 4.7.0 self-update bug is fixed, “Lock keys with the system” works on Mac without removing live servers, and database backups are found after moving the folder.
- **[A new version and servers from a USB stick](docs/start/without-internet.md#one-file-for-four-systems) and [backup places](docs/development/spare-places.md).** Drop a `.pwpack` or travel kit on **Internet** or open it on Android: offline you see whether the file is real, how fresh its servers are and which systems it fits. Backup update places use a dedicated signing key separate from the server-list key, with stronger protection against tampering and stale notes; publishing turns on separately after 4.8.0.
- **[Windows](docs/start/free-vpn-windows.md):** a build of its own for ARM processors (x64 copies move to it with an update), Setup in your language and [Microsoft Defender](docs/program/download-warnings.md) scanning of every release file. The power went out with the VPN on? Your previous settings come back [at the next sign-in](docs/start/fix-internet.md#after-a-power-cut). Wi-Fi sharing also works in whole-computer mode.
- **[Linux](docs/start/free-vpn-linux.md):** `.deb` and `.rpm` files (x86_64 and arm64) and an Arch build recipe. **Connect** now leads the browser through the VPN on KDE, Mint, Kali and other desktops, not only GNOME. Previous settings come back [after a power cut](docs/start/free-vpn-linux.md#power-cut) too. Starting from source names [the one command](docs/start/linux-distributions.md) your system needs.
- **[Android: share a site, keep countries out and history](docs/start/phone-android.md#share-a-site).** A site does not open? Tap “Share” in the browser and choose Workbench VPN: the app finds the reason or a server. You can keep countries out, restore the previous server for two minutes, see event history without addresses and 60-day daily usage with your own limit. **Share the VPN** adds `/proxy.pac`, notifications respect discreet mode, and [cable install](docs/start/phone-android.md#by-cable) is fixed for Android 10 and newer.
- **[Android on a TV and an old phone](docs/start/android-tv.md#from-a-phone).** A phone fetches, checks and shares over Wi-Fi the file that fits a TV, a TV box or a Chromebook. Three-question help works offline and with a remote inside the app. A refusing server is noticed in 15 seconds while the screen is on, adding a server can be undone after reopening, and on Android 17 the app shows where to allow Wi-Fi access.
- **[Found proxies ready for your program](docs/proxies/export-formats.md):** 14 formats — 3proxy, Squid, nginx, Glider, Xray, ProxyChains, Surge, Quantumult X, Playwright, Prometheus, ZeroOmega, curl, Telegram and Markdown. Window, CLI and API produce the same file, 3proxy no longer chains through every proxy, and an empty list never lets traffic out directly. The app notices abandoned lists and warns about networks where every address “opens”. WhatsApp and LinkedIn checks are added, and Java, C#, PHP and Puppeteer examples work with a password.
- **Rotating proxy, Docker and the [API](docs/automation/api-access.md).** Long downloads no longer stop after five minutes, and a typing error sends no working proxy to rest. “Open in Telegram” passes the password too, checks pause cleanly when the network drops and know both IPv4 and IPv6 addresses. A key limited to its own lists cannot change others; `top` and `random` filter by country and protocol, and the VPN container names the real refusal reason and lets no name lookup past the VPN.
- **[Guides without internet](docs/start/without-internet.md#read-the-guides-without-internet).** 40 essential guides in 24 languages plus two program guides in English and Russian now live inside the app (**How it works → Guides without internet**) with search over titles and headings, large type and printing.
- **[“Is it working now?” status page](https://proxyworkbench.com/status.html)** shows live free-server health, a seven-day chart, which services open, the newest version and troubleshooting steps, even when the device clock is off.
- **[What the program contacted](docs/program/what-it-asks.md).** **Internet → All ways and settings** now has a live list of host names the app itself contacted since start, with reason, count, time and **direct** or **via VPN**. Stored in memory only and cleared on exit.
- **[Guide search](https://proxyworkbench.com/guides.html) on the website** stays on your device without sending text to a server, forgives one typing error and word endings, and links straight to the matching section.
- **[“What is new” inside the app](docs/program/about-page.md).** After an update you see the main changes with a **Show** button that opens each place without turning anything on.
- **[Help for every day](docs/program/everyday-help.md) and older computers.** A closed app leaves a clear tab and comes back on restart, **What you have changed** brings the usual settings back, and messages in the window, terminal and Android name the cause and next step. Simple view removes heavy effects and offers eco mode, and simple **Check** adds a count selector (20, 50, 100).
- **[Screen readers](docs/program/accessibility.md), [a full day](docs/development/day-check.md) and [bug hunting](SECURITY.md#check).** NVDA and VoiceOver walk from start to disconnect every night without extra repeats. A full day on Linux and Windows shows no slowdown or memory growth. Foreign links and files face millions of damaged inputs every night and get a clear refusal.
- **Words and pictures in 24 languages.** The app, Android, guides, website and extension were read again in all 24 languages, with [pictures in each page’s language](docs/development/pictures.md). Fixed right-to-left numbers, country names, dropdown arrows, narrow phone layouts and spacing. For iPhone, `sing-box` moves first in the picker.
- **[The browser extension](docs/start/extension.md)** connects to the app’s gateway with its password, no longer replaces a wrong proxy with another one, preserves domains in any language, and says when another extension holds the proxy.
- **[The Telegram bot](docs/start/iphone-telegram.md) and website.** The bot gains `/status`, language choice, plain-text replies with up to three matching guides, step and latency cues in the mini-app, a refresh button for old lists and faster “Tell a friend”. On the website a spare list source kicks in automatically.

## [4.7.0] — 2026-12-30

**Домашний интернет в поездке, набор в дорогу, помощь за три вопроса и приложение для Android 8. Новые функции выключены или ждут, пока вы сами их выберете.**

**Главное**

- **[Домашний интернет в поездке](docs/start/home-exit.ru.md).** Телефон или ноутбук выходит в сеть через ваш домашний компьютер, и сайты видят домашний адрес. Программа проверит, можно ли подключиться к дому снаружи, назовёт помеху простыми словами, откроет порт на роутере и даст QR-код каждому устройству. Потерянный телефон отключается одной кнопкой. Домашний компьютер должен оставаться включённым.
- **[Набор перед поездкой](docs/start/before-a-trip.ru.md).** Выберите страну, и программа соберёт в папку или архив свежие серверы, установщики, файлы для iPhone и памятку на вашем языке. Размер виден до скачивания, подписи и суммы проверяются. С ним программу можно поставить с флешки, даже если страница загрузки не открывается.
- **Телевизоры, ТВ-приставки и старые телефоны.** Приложение теперь ставится и на [Android 8 и 9](docs/phone/old-android.ru.md), об этом [попросили на GitHub](https://github.com/DavidVoitenko/proxy-workbench/issues/242). Там система не говорит приложению, закрыт ли интернет без VPN. Приложение предупредит и откроет настройки Android, чтобы вы проверили сами. На [телевизоре](docs/start/android-tv.ru.md#разрешить-установку-и-подключиться-с-пульта) ссылку на свой сервер можно вставить с телефона по коду на экране. Стрелки пульта достают и до маленьких кнопок в строке.
- **[Помощь за три вопроса](docs/start/it-does-not-work.ru.md#tree).** VPN не подключается? Выберите устройство, надпись на экране и сеть, и программа подскажет один следующий шаг. Это есть в разделе «Как это работает» и на сайте, на 24 языках. Там же [любое сообщение программы](docs/start/messages.ru.md) находится по его словам.
- **Windows и Mac: интернет возвращается сам.** Раньше после выключения компьютера с включённым VPN сайты могли не открываться, пока вы снова не запустите программу. Теперь при выключении, перезагрузке и выходе из учётной записи прежние настройки возвращаются и в [Windows](docs/start/free-vpn-windows.ru.md#если-не-получилось), и на [Mac](docs/start/mac.ru.md). На Mac нажатие на программу в Dock снова открывает закрытую страницу, а **Завершить** закрывает программу.

**Дом и близкие**

- **[Близкие](docs/start/family.ru.md).** Адрес общего сервера сменился? Отправьте всем одно подписанное сообщение. Тем, у кого Proxy Workbench или наше приложение для Android, новые приглашения не понадобятся. Гостей и их лимиты можно открыть на телефоне или планшете, а последнее изменение вернуть.
- **[Находки на двух устройствах](docs/start/family.ru.md#поделиться-находками-по-домашнему-wi-fi).** Компьютер и телефон с Android передают друг другу общедоступные серверы, которые сегодня работали. Нужны одна домашняя сеть и одноразовый код.
- **[Домашний компьютер из другого города](docs/start/home-pc-remote.ru.md).** Выберите в окне рабочий стол, файлы, игры или один свой порт, и программа подготовит профили WireGuard для обоих компьютеров. Добавьте их в WireGuard, а остальные порты закройте в сетевом экране. Домашний адрес должен быть доступен снаружи. Закончили? Выключите доступ в окне и туннель в WireGuard.
- **[Minecraft с другом](docs/start/minecraft-with-friend.ru.md).** В разделе «Все способы и настройки → Игры» выберите Java или Bedrock, и программа сделает для друга ссылку и QR-код. Вы оба подключаетесь через WireGuard. Ваш адрес должен быть доступен снаружи, и друг его увидит. Остальные порты закройте в сетевом экране, а после игры выключите туннель.

**Подключение и обновления**

- **[Файл WireGuard](docs/start/wireguard-linux-window.ru.md).** На вкладке **Интернет** появилась кнопка **Есть файл .conf**. Выберите или перетащите файл WireGuard или AmneziaWG, проверьте страну и адрес сервера и подключитесь. Ключи на экране не показываются.
- **[Лучший путь для каждого нового сайта](docs/vpn/network-modes.ru.md#лучший-путь-для-каждого-нового-сайта).** Если включить сравнение, программа откроет главную страницу нового сайта напрямую и через VPN и на 6 часов запомнит лучший путь. Ваши формы, файлы и пароли повторно не отправляются. Сайты из ваших списков и сервисы ИИ не сравниваются, а часто блокируемые сайты сравниваются только с вашего разрешения.
- **[Запасное место для списков серверов](docs/start/without-internet.ru.md#запасные-места-на-компьютере-и-android).** GitHub не отвечает? На компьютере и Android можно включить запасные места или указать свой адрес, и программа поищет свежие списки там. Чужой или изменённый файл она не примет. Новые версии программы пока лежат только на GitHub.
- **[Обновление без обрыва связи](docs/program/auto-update.ru.md#без-обрыва-связи).** На Mac и Linux в разделе «Обновления» есть переключатель. С ним загрузки и открытые страницы продолжают работать, пока запускается новая версия. Он действует со следующего подключения. Режим «Весь компьютер» и Tor подключаются заново, как раньше.

**Каждый день**

- **[Окно открывается сразу](docs/program/start-and-background.ru.md#быстро-запускать-программу-на-слабом-компьютере).** Сначала появляется страница с вашими настройками, а подключение и всё остальное загружаются следом. Заметнее всего это на слабых компьютерах.
- **Первые шаги.** На первом экране сказано, где сменить стартовую страницу. Если список пуст или что-то не получилось, рядом есть кнопка со следующим шагом.
- **Запуск при входе** снова включается в самой программе, даже если вы выключили его в диспетчере задач Windows или перенесли программу на Mac. Если открыть программу для Windows прямо в архиве ZIP, окно объяснит, что делать.
- **Программа, открытая целыми днями,** больше не копит в памяти старые адреса и измерения. [Как мы это проверяем](docs/development/day-check.ru.md).

**Прокси**

- **[Прокси нужной страны в одно нажатие](docs/start/find-free-proxies.ru.md#из-таблицы-стран).** Нажмите на значок прокси в таблице стран, и откроется раздел **Прокси** с этой страной. Поиск начнётся, только когда вы нажмёте кнопку. На [сайте](https://proxyworkbench.com/proxies-country.ru.html) одна кнопка копирует готовые адреса страны.
- **[Списки прокси пересмотрены](docs/proxies/proxy-sources.ru.md#почему-часть-списков-выключена).** 25 давно заброшенных списков выключены, а пять новых обновляются несколько раз в день. Если вы выбирали списки сами, ваш выбор остаётся прежним.

**Языки, сайт и расширение**

- **Понятные слова на 22 языках.** Исправлено около 7900 текстов программы. Инструкции называют кнопки так же, как они подписаны на экране.
- **[Сайт](https://proxyworkbench.com/index.ru.html) стал легче.** При открытии на телефоне главная страница загружает 125 КБ вместо 451 КБ. Остальные картинки появляются, когда вы прокручиваете страницу.
- **[Расширение для браузера](docs/start/extension.ru.md)** просит меньше прав: в Chrome и Edge ему нужен один адрес вместо четырёх.

**Для автоматизации и разработчиков**

- **[Home Assistant](docs/automation/home-assistant.ru.md).** Настройки обоих наших приложений переведены на 24 языка, а установка описана в три шага.
- **[n8n](docs/automation/n8n-proxy-workflow.ru.md).** В готовой схеме адрес страницы и порт собраны в одном узле **Settings**. Если рабочих прокси нет, схема останавливается с понятной ошибкой, а узлы подсказывают следующий шаг.
- **[Сборка, которую может повторить каждый](docs/development/repeat-build.ru.md).** Архив исходников, пакет Python, расширение и AppImage из одного кода получаются одинаковыми. Соберите файл сами или в своей копии проекта на GitHub и сравните с опубликованным. Для Mac и Windows инструкция объясняет, почему файлы не совпадут.
- **[Рецепт для F-Droid](packaging/stores/fdroid/steps.ru.md)** готов к заявке: Workbench VPN собирается целиком из исходного кода.
- **Команды в инструкциях** теперь сверяются с программой при каждой проверке. Исправлены порт в [примере для Selenium](docs/automation/browsers-and-scrapers.ru.md), запуск [отдельной проверки комплектов](docs/proxies/offline-kit.md) и [пример кеша](docs/proxies/http-asset-cache.md).

**Your home internet while travelling, a kit for the road, help in three questions and an app for Android 8. New functions stay off or wait until you choose them.**

**The main things**

- **[Your home internet while travelling](docs/start/home-exit.md).** A phone or laptop goes online through your computer at home, and sites see your home address. The app checks whether your home can be reached from outside, names the obstacle in plain words, opens a port on the router and gives each device a QR code. A lost phone is cut off with one button. The computer at home has to stay on.
- **[A kit before a trip](docs/start/before-a-trip.md).** Choose a country, and the app puts fresh servers, installers, files for an iPhone and a short note in your language into a folder or an archive. You see the size before the download, signatures and checksums are checked. With it you can install the app from a USB stick even where the download page does not open.
- **Televisions, TV boxes and old phones.** The app now also installs on [Android 8 and 9](docs/phone/old-android.md), as [somebody asked on GitHub](https://github.com/DavidVoitenko/proxy-workbench/issues/242). There the system does not tell an app whether the internet is closed without the VPN. The app says so and opens the Android settings for you to check. On a [television](docs/start/android-tv.md#allow-installation-and-connect-with-the-remote) you can paste the link of your own server on a phone, with a code from the screen. The arrows of the remote also reach the small buttons in a row.
- **[Help in three questions](docs/start/it-does-not-work.md#tree).** The VPN does not connect? Choose the device, the words on the screen and the network, and the app names one next step. You find this under “How it works” and on the website, in 24 languages. [Every message of the app](docs/start/messages.md) can be found there by its words.
- **Windows and Mac: the internet comes back by itself.** Before, sites could stay closed after you had turned the computer off with the VPN on, until you opened the app again. Now the previous settings come back when you shut down, restart or sign out, on [Windows](docs/start/free-vpn-windows.md#if-it-did-not-work) and on a [Mac](docs/start/mac.md). On a Mac a click on the app in the Dock opens a closed page again, and **Quit** ends the app.

**Home, family and friends**

- **[Family and friends](docs/start/family.md).** The address of your shared server has changed? Send everybody one signed message. People with Proxy Workbench or our Android app need no new invitation. Guests and their limits can be opened on a phone or tablet, and the last change can be taken back.
- **[Finds on two devices](docs/start/family.md#share-finds-on-home-wi-fi).** A computer and an Android phone pass each other public servers that worked today. You need one home network and a one-time code.
- **[Your home computer from another town](docs/start/home-pc-remote.md).** Choose the desktop, files, games or one port of your own in the window, and the app prepares WireGuard profiles for both computers. Add them to WireGuard and close the other ports in the firewall. Your home address has to be reachable from outside. Finished? Turn off the access in the window and the tunnel in WireGuard.
- **[Minecraft with a friend](docs/start/minecraft-with-friend.md).** Choose Java or Bedrock under All ways and settings → Games, and the app makes a link and a QR code for your friend. You both connect through WireGuard. Your address has to be reachable from outside, and your friend will see it. Close the other ports in the firewall, and turn the tunnel off after the game.

**Connection and updates**

- **[A WireGuard file](docs/start/wireguard-linux-window.md).** The **Internet** tab has a new button, **I have a .conf file**. Choose or drop a WireGuard or AmneziaWG file, check the country and the address of the server, and connect. The keys are not shown on the screen.
- **[The better way for each new site](docs/vpn/network-modes.md#the-better-way-for-each-new-site).** Switched on, the app asks for the front page of a new site directly and through the VPN, and remembers the better way for 6 hours. Your forms, files and passwords are not sent a second time. Sites from your lists and AI services are not compared, and sites that are often blocked only if you allow it.
- **[A spare place for the lists of servers](docs/start/without-internet.md#backup-places-on-desktop-and-android).** GitHub does not answer? On a computer and on Android you can switch on spare places or name an address of your own, and the app looks for fresh lists there. It does not accept a foreign or changed file. New versions of the app are only on GitHub for now.
- **[An update that does not cut the connection](docs/program/auto-update.md#without-a-break).** On Mac and Linux there is a switch under Updates. With it, downloads and open pages go on while the new version starts. It counts from the next connection. The mode for the whole computer and Tor connect again, as before.

**Every day**

- **[The window opens at once](docs/program/start-and-background.md#start-quickly-on-a-weak-computer).** The page with your settings comes first, and the connection and everything else load behind it. You notice it most on a weak computer.
- **First steps.** The first screen says where to change the start page. When a list is empty or something did not work, a button with the next step stands beside it.
- **Start at login** can be turned on again in the app itself, even after you switched it off in the Task Manager of Windows or moved the app on a Mac. If you open the Windows app inside its ZIP archive, a window explains what to do.
- **An app that stays open for days** no longer collects old addresses and measurements in memory. [How we check this](docs/development/day-check.md).

**Proxies**

- **[Proxies of a country with one press](docs/start/find-free-proxies.md#from-the-country-table).** Press the proxy sign in the table of countries, and **Proxies** opens with that country. A search begins only when you press the button. On the [website](https://proxyworkbench.com/proxies-country.html) one button copies the ready addresses of a country.
- **[The proxy lists were gone through again](docs/proxies/proxy-sources.md#why-some-lists-are-off).** 25 lists that had been abandoned long ago are off, and five new ones are renewed several times a day. If you chose the lists yourself, your choice stays.

**Languages, website and extension**

- **Clear words in 22 languages.** About 7,900 texts of the app were corrected. The guides name the buttons as they are written on the screen.
- **[The website](https://proxyworkbench.com) is lighter.** When you open it on a phone, the first page loads 125 KB instead of 451 KB. Other pictures come as you scroll.
- **[The browser extension](docs/start/extension.md)** asks for less: in Chrome and Edge it needs one address instead of four.

**For automation and developers**

- **[Home Assistant](docs/automation/home-assistant.md).** The options of both our apps are translated into 24 languages, and the guides install them in three steps.
- **[n8n](docs/automation/n8n-proxy-workflow.md).** The example workflow keeps the page address and the port in one **Settings** node. Without working proxies it stops with a clear error, and the nodes name the next step.
- **[A build that anybody can repeat](docs/development/repeat-build.md).** The source archive, the Python package, the extension and the AppImage come out the same from the same code. Build a file yourself or in your own copy of the project on GitHub and compare it with the published one. For Mac and Windows the guide explains why the files will not match.
- **[The recipe for F-Droid](packaging/fdroid/README.md)** is ready for a request: Workbench VPN is built entirely from source.
- **Commands in the guides** are now compared with the app in every check. The port in the [Selenium example](docs/automation/browsers-and-scrapers.md), the start of the [separate kit verifiers](docs/proxies/offline-kit.md) and the [cache example](docs/proxies/http-asset-cache.md) are repaired.

## [4.6.1] — 2026-12-30

**Исправления для Docker, роутера, Android и Windows.**

**Главное**

- **[VPN в Docker](docs/automation/docker.ru.md) снова подключается на компьютерах с процессором Intel и AMD.** В 4.6.0 компонент VPN стал больше, и его копия не помещалась во временную папку контейнера. Скачайте новый образ и запустите контейнер снова: `docker compose -f compose.vpn.yml pull`, затем `docker compose -f compose.vpn.yml up -d`. Старый файл compose менять не нужно: с ним копия хранится в томе контейнера.
- **[Роутер с OpenWrt](docs/start/openwrt-vpn.ru.md).** VPN на роутере теперь действительно подключается: через него идут все устройства дома, а страница роутера и домашняя сеть работают как раньше. После перезагрузки он сам находит сервер, при обрыве трафик не уходит напрямую. «Подключено» страница пишет только после проверки через туннель. Вернулся русский перевод, а списки стран, где серверов мало, снова проходят проверку подписи.
- **[Android](docs/start/phone-android.ru.md).** При выключенном экране подключение больше не обрывается, если серверы из длинного списка долго молчат. Когда вы выходите из приложения, серверы выбранной страны и замеры скорости сохраняются. Пока телефон раздаёт VPN телевизору, связь восстанавливается без долгих пауз и при тёмном экране.
- **[Маршруты программ в Windows](docs/gateway/app-routes-windows.ru.md).** Первое соединение больше не обрывается: программа ждёт, пока ядро VPN начнёт передавать данные. Если Windows отказала в шаге проверки, ответ называет этот шаг.
- **Программа на компьютере.** Если она перестала отвечать, на странице «Интернет» остаётся одна кнопка «Проверить ещё раз». Советы сменить сеть в этот момент не показываются.
- **[Проверка файлов выпуска](docs/program/download-warnings.ru.md).** Команда `verify-release` снова принимает выпуск 4.6.0. Ей мешал пакет для роутера, который добавили в выпуск отдельно.
- Если при удалении одной командой настройки не вернулись, ссылка из сообщения открывает нужную страницу.

**Бот, ссылки и языки**

- **[Бот в Telegram](https://t.me/ProxyWorkbenchBot)** отвечает на любое сообщение, понимает опечатки в названиях стран и объясняет, что делать без сети.
- **Все наши страницы рядом.** На сайте, в программе и в приложении для Android есть ссылки на бота, [канал с новостями](https://t.me/ProxyWorkbench) и видео. В приложении они собраны в разделе «Наши страницы», там же есть страница для iPhone.
- **Почта проекта:** [contact@proxyworkbench.com](mailto:contact@proxyworkbench.com). Адрес есть на сайте, в программе и в приложении для Android.
- **24 языка целиком.** Первые шаги, быстрый старт, экономный режим, динамика качества, отчёты о проверке и правила CI говорят на языке программы. Раньше часть текстов оставалась на английском. На арабском, персидском и урду стрелка списка больше не закрывает первую букву.
- Названия и описания параметров приложения для Home Assistant переведены на традиционный китайский.
- **Инструкции.** На английском доступны ещё пять руководств. Русские версии открываются по ссылкам [Доступ к шлюзу с телефона](docs/gateway/gateway-lan.ru.md), [Гостевой доступ к коллекциям и пулам](docs/gateway/team-access.ru.md), [Маршруты приложений в Windows](docs/gateway/app-routes-windows.ru.md), [Корпоративный CA для одной задачи](docs/gateway/corporate-setup.ru.md) и [Проверка доказательств VPN по ОС](docs/development/vpn-platform-evidence.ru.md).
- **[Дистрибутивы Linux](docs/start/linux-distributions.ru.md).** Новая страница: что поставить на Debian до первого запуска из исходников и что делать, если `./run.sh` остановился на создании `.venv`.
- В китайском интерфейсе уточнены названия пунктов меню и колонок, подписи списков адресов и сообщение о том, что локальной базы ещё нет.
- **[VPN на iPhone](https://proxyworkbench.com/iphone.ru.html).** Страница и инструкции называют каждую кнопку sing-box: «Импорт», «Создать», «Установить сетевое расширение», ▶︎. Автозапуск теперь включается в самом sing-box: переключатель в настройках iPhone приложение сбрасывало при каждом запуске.
- QR-код из бота в Telegram добавляет профиль и через камеру iPhone, и через сканер sing-box. Раньше открывался текст файла.

**Для разработчиков**

- **[Сводка выгрузки по HTTPS](docs/automation/export-events.md#enable-webhook-delivery-explicitly).** Команда `export-events --send --allow-remote` отправляет четыре счётчика после проверки сертификата и имени сервера. Программа не следует перенаправлениям и не использует настройки прокси. С одним ключом `--send` по-прежнему доступна только локальная отправка.
- **[Своя программа после каждой выгрузки](docs/automation/export-events.md#run-a-local-command-on-each-export).** `export-events --on-export ID` запускает программу, которую вы сами записали в `export-commands.json`, не больше одного раза на выгрузку. Она получает время и четыре счётчика, а через 10 секунд завершается вместе со всем, что запустила. Без этого ключа ничего не меняется.
- Появились инструкции, как собрать и запустить в Docker Compose наши примеры для этих программ: [changedetection.io](integrations/changedetection/README.md), [Crawl4AI](integrations/crawl4ai/README.md) и [Firecrawl](integrations/firecrawl/README.md).
- [ZeroOmega](examples/converters/zeroomega.py) сохраняет логин и пароль HTTP-прокси в резервной копии и пропускает SOCKS с логином.
- [Пример для 3proxy](examples/converters/threeproxy.py) выбирает один прокси для каждого нового соединения. Повторы и адреса с логином пропускаются.
- **Выпуски.** Перед публикацией версии запускаются готовый контейнер, пакет для Android и ядро VPN для компьютера. В 4.6.0 такой проверки не было.
- [Пример на Lua](docs/automation/clients-other-languages.md#lua) подключается к шлюзу, не печатает пароль и проверяет, что сертификат выдан нужному сайту.

**Repairs for Docker, routers, Android and Windows.**

**The main things**

- **[The VPN in Docker](docs/automation/docker.md) connects again on computers with an Intel or AMD processor.** In 4.6.0 the VPN component grew, and its copy no longer fitted into the temporary folder of the container. Get the new image and start the container again: `docker compose -f compose.vpn.yml pull`, then `docker compose -f compose.vpn.yml up -d`. An older compose file needs no change: the copy then stays in the volume of the container.
- **[A router with OpenWrt](docs/start/openwrt-vpn.md).** The VPN on the router now really connects: all devices at home use it, while the router page and the home network work as before. After a reboot it finds a server by itself, and nothing goes out directly if the tunnel drops. The page says "Connected" only after a check through the tunnel. The Russian translation is back, and the lists of countries with few servers pass the signature check again.
- **[Android](docs/start/phone-android.md).** With the screen off, the connection no longer ends when the servers of a long list stay silent. When you leave the app, it keeps the servers of the chosen country and the measured speeds. While the phone shares its VPN with a television, it restores a lost connection without long pauses even when its screen is dark.
- **[Application routes on Windows](docs/gateway/app-routes-windows.md).** The first connection is no longer cut: the app waits until the VPN core passes data. If Windows refuses a step of the check, the answer names that step.
- **The app on a computer.** When it stops answering, the Internet page keeps one button, “Check again”. It no longer suggests changing the network at that moment.
- **[Checking the files of a release](docs/program/download-warnings.md).** `verify-release` accepts release 4.6.0 again. The router package, which was added to the release separately, had stood in its way.
- When a removal with one command could not give the settings back, the link in the message opens the right page.

**The bot, links and languages**

- **[The Telegram bot](https://t.me/ProxyWorkbenchBot)** answers every message, understands typing mistakes in names of countries and says what to do without a network.
- **All our pages in one place.** The website, the app and the Android app link to the bot, [the channel with the news](https://t.me/ProxyWorkbench) and the videos. The Android app has them under “Our pages”, together with the page for an iPhone.
- **The mail address of the project:** [contact@proxyworkbench.com](mailto:contact@proxyworkbench.com). You find it on the website, in the app and in the Android app.
- **All 24 languages in full.** First steps, quick start, eco mode, check quality over time, check reports and CI rules now speak the language of the program. Some of these texts used to stay in English. In Arabic, Persian and Urdu the arrow of a list no longer covers the first letter.
- The names and descriptions of the Home Assistant app options are now available in Traditional Chinese.
- **Guides.** Five more guides are now available in English. See [Gateway access from a phone](docs/gateway/gateway-lan.md), [Guest access to collections and pools](docs/gateway/team-access.md), [App routes on Windows](docs/gateway/app-routes-windows.md), [A corporate CA for one task](docs/gateway/corporate-setup.md) and [Checking VPN evidence by OS](docs/development/vpn-platform-evidence.md).
- **[Linux distributions](docs/start/linux-distributions.md).** A new page: what to install on Debian before the first run from source, and what to do when `./run.sh` stops while creating `.venv`.
- The Chinese interface has clearer names for menu items and columns, labels for address lists and the message that the local database does not exist yet.
- **[VPN on iPhone](https://proxyworkbench.com/iphone.html).** The page and the guides name every button of sing-box: Import, Create, Install Network Extension, ▶︎. Automatic start is now turned on inside sing-box, because the app dropped the switch in the iPhone settings at every start.
- The QR code from the Telegram bot now adds the profile through both the iPhone camera and the scanner in sing-box. Before, it opened the text of the file.

**For developers**

- **[Export counts over HTTPS](docs/automation/export-events.md#enable-webhook-delivery-explicitly).** `export-events --send --allow-remote` sends four counts after verifying the server certificate and hostname. The sender ignores proxy settings and never follows redirects. With `--send` alone, delivery stays local.
- **[Your own program after each export](docs/automation/export-events.md#run-a-local-command-on-each-export).** `export-events --on-export ID` starts a program that you listed in `export-commands.json`, at most once for each export. It receives the time and four counts and is ended after 10 seconds together with everything it started. Nothing changes without this option.
- Instructions explain how to build and run our examples for these programs with Docker Compose: [changedetection.io](integrations/changedetection/README.md), [Crawl4AI](integrations/crawl4ai/README.md) and [Firecrawl](integrations/firecrawl/README.md).
- The [ZeroOmega example](examples/converters/zeroomega.py) saves HTTP logins and passwords in a backup and skips SOCKS proxies with a login.
- The [3proxy example](examples/converters/threeproxy.py) selects one proxy per new connection. It skips duplicates and proxies with a login.
- **Releases.** Before a version is published, the finished container, the Android package and the VPN core for computers are started. 4.6.0 had no such check.
- The [Lua example](docs/automation/clients-other-languages.md#lua) connects to the gateway, never prints the password and checks that the certificate is issued for the right site.

## [4.6.0] — 2026-12-27

**VPN на iPhone без компьютера.**

- **[Откройте страницу на iPhone](https://proxyworkbench.com/iphone.ru.html).** У Proxy Workbench нет своего приложения в App Store. Установите бесплатный sing-box, добавьте наш профиль для всех стран или одной на выбор и включите VPN в приложении. Если сервер перестанет отвечать, sing-box сможет выбрать другой из профиля.
- **[Через настройки iPhone](https://proxyworkbench.com/iphone.ru.html#builtin).** Можно обойтись без приложения. В Safari скачайте неподписанный профиль VPN Gate. Сервер выбираете и список обновляете вручную. При обрыве связь может пойти мимо VPN. В обоих случаях серверы чужие. Мы за них не отвечаем.
- **[Выбор страны для разных сайтов](docs/start/iphone-auto-switch.ru.md).** Если выбрать «Все страны» и «Профиль с переключателями», в sing-box 1.14 или Clash Mi можно задать разные страны для видео, игр и других групп сайтов. Можно также включить соединение через два сервера.
- **[Настройка через Telegram](docs/start/iphone-telegram.ru.md).** Откройте [@ProxyWorkbenchBot](https://t.me/ProxyWorkbenchBot) и отправьте `/start`. Выберите страну и получите ссылку на профиль или QR-код для другого телефона. VPN включаете вы в sing-box.
- **[Ярлык на экране «Домой»](https://proxyworkbench.com/my.ru.html).** Проверьте, какую страну видят сайты. При повторной проверке страница покажет, изменился ли IP-адрес. По желанию можно сохранить страну и время проверки на устройстве.
- **[Прокси для Telegram](https://proxyworkbench.com/telegram-proxy.ru.html).** Выберите адрес на странице и подтвердите его в Telegram. Если он перестанет отвечать, на странице можно взять следующий. Настройки других приложений останутся прежними.

**Что ещё изменилось**

- **[Для игр](docs/vpn/game-mode.ru.md)** можно подобрать сервер, измерить задержку и потери пакетов. Прямой замер без VPN требует вашего согласия. В режиме «Игра» при обрыве вы решаете, ждать или сменить сервер.
- **[Для звонков и видео](docs/vpn/site-fit.ru.md)** можно проверить, отвечает ли сервис через выбранный сервер. Проверка проходит без звонка и не гарантирует, что видео воспроизведётся. За важным сайтом можно закрепить один сервер.
- **[В расширении браузера](docs/start/extension.ru.md)** можно выбирать страну для отдельных сайтов при подключении через бесплатные прокси. В Firefox можно выбрать страну и для одной вкладки.
- **[Проверка сайта из разных стран](docs/proxies/page-from-countries.ru.md)** показывает время ответа с поправкой на задержку прокси. Можно сравнить результаты поиска и увидеть, где сайт просит подтвердить, что вы человек.
- **[Зашифрованный DNS](docs/vpn/protected-dns.ru.md)** можно выбрать отдельно для VPN. Перед сохранением программа с вашего согласия проверит службу напрямую, вне VPN.
- **[Для близких](docs/start/family.ru.md)** можно создать приглашение со сроком действия. На компьютере можно посмотреть, что добавит ссылка, и отменить добавление.
- **[Для телевизора](docs/start/android-tv.ru.md)** компьютер с вашего разрешения ищет Android TV, Google TV или Fire TV в домашней сети. Поиск и передача файла идут мимо VPN. Установку приложения вы подтверждаете отдельно.
- **[На Android](docs/start/phone-android.ru.md)** программа реже повторяет неудачные попытки подключения, пока экран выключен. Приложение понимает серверы с ShadowTLS, как и компьютер.
- **[На роутере с OpenWrt](docs/start/openwrt-vpn.ru.md)** отдельный пакет для LuCI позволяет выбрать страну и включить защиту при обрыве.
- **[Для небольшой команды](docs/start/small-team.ru.md)** на своём сервере Linux можно выдать доступ каждому сотруднику и одной командой отозвать его на всех устройствах этого сотрудника.
- **[Свой сервер для устройств Apple](docs/start/iphone-own-server.ru.md).** Из командной строки можно подготовить сервер IKEv2 и выдать отдельный профиль каждому устройству. Доступ можно отозвать.
- **[Установка без интернета](docs/start/without-internet.ru.md).** Установщики и список серверов можно перенести одним файлом `.pwpack` и проверить его подпись без сети.
- **Окно программы на компьютере теперь на 24 языках.** На арабском, персидском и урду текст читается справа налево.
- **Исправлено.** На Linux после отключения VPN не остаются наши правила DNS, из-за которых мог пропасть интернет. На Windows раздача по дому снова открывается под прежним номером, а подписка на устройство, обновление и замена сервера работают без сбоев.

**VPN on iPhone without a computer.**

- **[Open the iPhone page](https://proxyworkbench.com/iphone.html).** Proxy Workbench has no app of its own in the App Store. Install the free sing-box app, add our profile for all countries or just one, then turn on the VPN in the app. If a server stops responding, sing-box can switch to another one in the profile.
- **[Use the built-in VPN](https://proxyworkbench.com/iphone.html#builtin).** You can also download an unsigned VPN Gate profile in Safari and use it without installing an app. Choose a server and update the list manually. If the connection drops, traffic may go outside the VPN. With either option, other people run the servers. We’re not responsible for them.
- **[Choose countries by site](docs/start/iphone-auto-switch.md).** Select “All countries” and “Profile with controls” to choose separate countries for video, games and other groups of sites in sing-box 1.14 or Clash Mi. You can also route a connection through two servers.
- **[Set up via Telegram](docs/start/iphone-telegram.md).** Open [@ProxyWorkbenchBot](https://t.me/ProxyWorkbenchBot) and send `/start`. Pick a country and get a profile link or a QR code for another phone. Turn on the VPN yourself in sing-box.
- **[Add a Home Screen shortcut](https://proxyworkbench.com/my.html).** Check which country websites see. Check again to see if your IP address changed. You can save the country and time of the last check on your device.
- **[A proxy for Telegram](https://proxyworkbench.com/telegram-proxy.html).** Pick an address on the page and confirm it in Telegram. If it stops responding, return to the page for the next one. Other apps keep their settings.

**Other changes**

- **[Games](docs/vpn/game-mode.md).** Find a server and measure latency and packet loss. Comparing with a direct connection outside the VPN requires your consent. If the connection drops in Game mode, you choose whether to wait or switch servers.
- **[Calls and video](docs/vpn/site-fit.md).** Check whether a service responds through a server. The check doesn’t place a call or test full video playback. You can also pin a site to one server.
- **[Browser extension](docs/start/extension.md).** When using free proxies, choose a country for individual sites. In Firefox you can also choose a country for just one tab.
- **[Compare a site across countries](docs/proxies/page-from-countries.md).** See response times adjusted for proxy delay. Compare search results and see where a site asks you to prove you’re human.
- **[Encrypted DNS](docs/vpn/protected-dns.md).** Choose a DNS service just for the VPN. With your permission, the app checks it directly outside the VPN before saving your choice.
- **[Family](docs/start/family.md).** Set an expiry date for a guest invitation. On a computer, you can preview what a link will add and undo the import.
- **[TV](docs/start/android-tv.md).** With your permission, your computer can look for Android TV, Google TV or Fire TV devices on your home network. Discovery and file transfer run outside the VPN. Installing the app requires separate confirmation.
- **[Android](docs/start/phone-android.md).** The app retries failed connections less often while the screen is off. The app reads servers with ShadowTLS, as the computer does.
- **[OpenWrt routers](docs/start/openwrt-vpn.md).** A separate LuCI package lets you choose a country and block traffic if the VPN drops.
- **[Small teams](docs/start/small-team.md).** On your own Linux server, give each team member separate access and revoke it across that person’s devices with one command.
- **[Your own server for Apple devices](docs/start/iphone-own-server.md).** Use the command line to set up an IKEv2 server and issue a separate profile for each device. You can revoke access later.
- **[Offline installation](docs/start/without-internet.md).** Carry the installers and a server list in a single `.pwpack` file and verify its signature offline.
- **The desktop app now supports 24 languages.** Arabic, Persian and Urdu read from right to left.
- **Fixed.** On Linux our DNS rules no longer stay behind after the VPN is turned off, which could cut off the internet. On Windows home sharing opens under the same number again, and device subscriptions, updates and switching servers work without failures.

## [4.5.0] — 2026-12-26

**Каждый сайт из своей страны, и понятно, что сейчас мешает.**

**Главное**

- **Сайт из выбранной страны.** Один сайт открывается из Германии, другой из Польши, остальные идут как шли. Нет рабочего сервера этой страны, и сайт подождёт, а мимо VPN не пойдёт. [Подробнее](docs/vpn/site-country.ru.md)
- **VPN на iPhone с одной страницы.** Выберите страну, поставьте бесплатное приложение и добавьте серверы одним нажатием. [Открыть страницу](https://proxyworkbench.com/iphone.ru.html)
- **Проверки одной кнопкой.** Идёт ли видео через этот сервер, скрывает ли адрес любой VPN, который у вас включён, и какой другой VPN мешает подключиться. [Как это работает](docs/vpn/trust-and-checks.ru.md)
- **Плохой интернет.** Режимы «Слабая связь» и «Строгая сеть» для дороги, самолёта, офиса и гостиницы. Программа один раз предложит нужный, включаете вы. [Подробнее](docs/vpn/network-modes.ru.md)
- **Android.** Телефон помнит, какой сервер работал в этой сети, в дороге пускает карты и музыку напрямую, экономит мобильный трафик. Связь возвращается быстрее после смены сети. Всё новое включаете вы.
- **Все инструкции на 24 языках, и 43 новых:** Steam Deck, Chromebook, WhatsApp, Discord, Spotify, поездки, учёба, небольшая команда и другие. [Все инструкции](https://proxyworkbench.com/guides.ru.html)

**Остальное**

- **Готовые правила для сайтов:** работа, игры, видео, соцсети. До включения видно весь список и то, какие сайты увидят ваш адрес.
- **Большая кнопка для близких.** Простой вид включается и выключается в одно касание, все функции остаются на месте.
- **Сервер с картинки QR** открывается и на компьютере. В списке видно, откуда известна страна сервера и когда её проверили.
- **«Проверить глубже»** на странице [«Включён ли VPN?»](https://proxyworkbench.com/vpn-check.ru.html): кто отвечает за адреса сайтов и не выдаёт ли вас браузер.
- **Что работает у разных операторов.** Люди сами делятся результатом без адресов и имён, а [таблица](https://proxyworkbench.com/networks.ru.html) видна всем.
- **Обновления осторожнее.** Новую версию сначала получает небольшая часть людей, неудачную можно остановить для всех.
- **С клавиатуры и с программой чтения экрана** удобнее и программа, и сайт.
- **Безопасность.** Программа строже проверяет чужие данные и защищает своё окно от других сайтов. Обновитесь, даже если всё работает.

**Every site from its own country, and a clear answer to what is in the way.**

**The main things**

- **A site from the country you choose.** One site opens from Germany, another from Poland, the others go as before. When no server of that country works, the site waits and never goes past the VPN. [More](docs/vpn/site-country.md)
- **VPN on an iPhone from one page.** Choose a country, install a free app and add the servers with one tap. [Open the page](https://proxyworkbench.com/iphone.html)
- **Checks with one button.** Does a video really play through this server, does any VPN that you have on hide your address, and which other VPN is in the way. [How it works](docs/vpn/trust-and-checks.md)
- **Bad internet.** The modes “Weak connection” and “Strict network” for the road, a plane, an office or a hotel. The app offers the right one once, you turn it on. [More](docs/vpn/network-modes.md)
- **Android.** The phone remembers which server worked in this network, lets maps and music go directly on the road, and saves mobile data. The connection comes back faster after a change of network. You turn on everything new.
- **Every guide in 24 languages, and 43 new ones:** Steam Deck, Chromebook, WhatsApp, Discord, Spotify, trips, studies, a small team and others. [All guides](https://proxyworkbench.com/guides.html)

**The rest**

- **Ready rules for sites:** work, games, video, social networks. Before you turn one on, you see the whole list and which sites will see your address.
- **One big button for your family.** The simple view goes on and off with one tap, and every function stays.
- **A server from a QR picture** opens on a computer too. The list tells how the country of a server is known and when it was checked.
- **“Check deeper”** on the page [“Is the VPN on?”](https://proxyworkbench.com/vpn-check.html): who answers for the addresses of sites and whether the browser gives you away.
- **What works with each operator.** People share a result themselves, without addresses and names, and everybody can see the [table](https://proxyworkbench.com/networks.html).
- **More careful updates.** A small part of people gets a new version first, and a bad one can be stopped for everybody.
- **With a keyboard and a screen reader** both the app and the site are easier to use.
- **Security.** The app checks foreign data more strictly and guards its window from other sites. Update even if everything works.

## [4.4.0] — 2026-12-26

**Интернет, который чинится сам, и подключение, которое не прыгает.**

**Главное**

- **Вернуть интернет после любого VPN.** Программа находит, что осталось от другого VPN или прокси, показывает список и по вашему согласию возвращает как было. Есть и ответы на коды ошибок VPN в Windows. [По шагам](docs/start/fix-internet.ru.md)
- **Подключение быстрее примерно на четверть и спокойнее.** Так вышло в проверке 4.3.1 и 4.4.0 одновременно, по 15 подключений. Если сайт не пускает сервер, программа берёт другой, а не обрывает связь. Она больше не прыгает между бесплатными серверами туда и обратно, а кнопкой можно узнать, что тормозит: сервер, ваша сеть или сам сайт. [Подробнее](docs/vpn/site-fit.ru.md)
- **Android держит защиту.** Адрес не выглядывает при переходе с Wi-Fi на мобильный интернет, а после сна связь возвращается сама. Робот меняет сеть, обрывает связь и ищет запросы мимо VPN на Android 10 и 16. Приложение готово к Android 17.
- **«Включён ли VPN?»** [Страница](https://proxyworkbench.com/vpn-check.ru.html) одной кнопкой показывает, какую страну и адрес видят сайты. До нажатия она никого не спрашивает и ничего не хранит.
- **Расширение для браузера умеет только один сайт или вкладку.** Правила из SwitchyOmega и ZeroOmega переносятся одной кнопкой, видно, что о вас узнают сайты. [Как поставить](docs/start/extension.ru.md)
- **Файл для вашего роутера.** Для OpenWrt, Keenetic, MikroTik, ASUS, GL.iNet и FRITZ!Box программа готовит настройку со своим сервером и команды, чтобы вернуть как было. [По шагам](docs/start/home-router.ru.md)

**Остальное**

- **Четырнадцать новых инструкций.** Для [планшета](docs/start/tablet.ru.md), [старого iPhone](docs/start/iphone-old.ru.md), [Apple TV](docs/start/apple-tv.ru.md), [раздачи VPN с Android](docs/start/android-hotspot-vpn.ru.md), [сервера в нужной стране](docs/start/free-vpn-by-country.ru.md), [прокси для Telegram](docs/start/free-telegram-proxy.ru.md), [VPN в компании](docs/start/use-at-work.ru.md) и другие.
- **Одна страница из разных стран.** Стран стало больше, и один сломанный прокси больше не обрывает сравнение.
- **Свой список прокси.** Одна команда находит живые, их страну, скорость и подмену сайтов. [Инструкция](docs/proxies/proxy-checker.ru.md)
- **Платный прокси только там, где бесплатный не справился.** С дневным пределом и счётчиком сбережённого. Сначала выключено. [Подробнее](docs/gateway/gateway-rotation.ru.md)
- **Телевизор через домашний VPN** показывает знак «VPN работает», когда всё получилось. Есть и [дополнение для Home Assistant](docs/start/home-assistant-vpn.ru.md).
- **Программистам.** Docker и Playwright через VPN, прокси для PowerShell и Excel, список узлов, куда ходит программа. [Инструкция](docs/automation/developer-tools.ru.md)
- **Робот проверяет ещё Instagram, Reddit и поиск Google** и считает, сколько раз за день скачали список серверов.

**The internet that repairs itself, and a connection that does not jump.**

**The main things**

- **Get the internet back after any VPN.** The app finds what another VPN or proxy has left behind, shows the list and, when you agree, puts everything back. It also explains the error codes of VPNs in Windows. [Step by step](docs/start/fix-internet.md)
- **Connecting takes about a quarter less time and is calmer.** That came out when 4.3.1 and 4.4.0 were checked at the same moment, 15 connections each. When a site refuses one server, the app takes another one and does not drop the connection. It no longer jumps to and fro between free servers, and a button tells what is slow: the server, your network or the site itself. [More](docs/vpn/site-fit.md)
- **Android keeps its protection.** Your address does not show while the phone changes from Wi-Fi to mobile data, and after sleep the connection comes back by itself. A robot changes networks, cuts the connection and looks for requests beside the VPN on Android 10 and 16. The app is ready for Android 17.
- **“Is the VPN on?”** One button on a [page](https://proxyworkbench.com/vpn-check.html) shows which country and address websites see. It asks nobody before you press it and keeps nothing.
- **The browser extension can take one site or one tab only.** Rules from SwitchyOmega and ZeroOmega move with one button, and you see what sites learn about you. [How to install](docs/start/extension.md)
- **A file for your router.** For OpenWrt, Keenetic, MikroTik, ASUS, GL.iNet and FRITZ!Box the app prepares the settings with your own server, and the commands that put things back. [Step by step](docs/start/home-router.md)

**The rest**

- **Fourteen new guides.** For [a tablet](docs/start/tablet.md), [an old iPhone](docs/start/iphone-old.md), [Apple TV](docs/start/apple-tv.md), [sharing the VPN from Android](docs/start/android-hotspot-vpn.md), [a server in one country](docs/start/free-vpn-by-country.md), [a proxy for Telegram](docs/start/free-telegram-proxy.md), [a VPN at work](docs/start/use-at-work.md) and others.
- **One page from many countries.** There are more countries now, and one broken proxy no longer ends the comparison.
- **Your own list of proxies.** One command finds the live ones, their country, speed and forged sites. [Guide](docs/proxies/proxy-checker.md)
- **A paid proxy only where a free one has failed.** With a daily limit and a counter of what you saved. Off at first. [More](docs/gateway/gateway-rotation.md)
- **A TV behind the VPN of the home** shows the sign “VPN is working” once it does. There is an [app for Home Assistant](docs/start/home-assistant-vpn.md) too.
- **For developers.** Docker and Playwright through the VPN, a proxy for PowerShell and Excel, a list of the hosts that a program talks to. [Guide](docs/automation/developer-tools.md)
- **The robot checks Instagram, Reddit and Google search as well** and counts how often the list of servers is downloaded in a day.

## [4.3.1] — 2026-12-26

- **Подключение стало быстрее примерно на пятую часть.** Так вышло в проверке обеих версий одновременно, по 15 подключений. Программа больше не ждёт серверов, которые молчат, один мёртвый адрес не задерживает остальные, а ядро VPN проверяется один раз за подключение.
- **На карте видны и сделанные идеи.** Их можно найти по названию и по номеру. [Открыть карту](https://proxyworkbench.com/roadmap.html)
- **Телевизоры.** Новые страницы: [какой способ подойдёт вашему телевизору](docs/start/tv-brands.ru.md), [Samsung и LG](docs/start/tv-samsung-lg.ru.md), [Fire TV](docs/start/fire-tv.ru.md).
- **Connecting takes about a fifth less time.** That came out when both versions were checked at the same moment, 15 connections each. The app no longer waits for servers that stay silent, one dead address does not hold up the others, and the core of the VPN is checked once for each connection.
- **The map shows finished ideas too.** Look for them by name or by number. [Open the map](https://proxyworkbench.com/roadmap.html)
- **Televisions.** New pages: [which way fits your TV](docs/start/tv-brands.md), [Samsung and LG](docs/start/tv-samsung-lg.md), [Fire TV](docs/start/fire-tv.md).

## [4.3.0] — 2026-12-25

**Дом, машина и банк без сбоев. Связь, которая не рвётся.**

**Главное**

- **Сервер умер, а вы почти не заметили.** Запасной сервер уже проверен и ждёт. Программа переходит на него примерно за три секунды. [Подробнее](docs/vpn/internet-connection.ru.md)
- **Android: машина, сообщения и звонки работают вместе с VPN.** Android Auto, чаты RCS и звонки по Wi-Fi можно пустить мимо VPN одним ответом. Банки, платежи и кабинеты продавцов не идут через чужой сервер. В списке исключений теперь видны все приложения. [Подробнее](docs/start/phone-android.ru.md)
- **Кнопка «Раздать VPN телевизору» на главном экране телефона.** Раньше её приходилось искать.
- **VPN на весь дом: своё правило для каждого устройства.** При обрыве телевизор может идти напрямую, а остальные остаются закрытыми. Есть детский режим и меньше рекламы на телевизоре. Видно, какое устройство правда идёт через VPN. [По шагам](docs/start/home-gateway.ru.md)
- **VPN сам включается в чужих сетях.** Для ноутбука в кафе, гостинице или аэропорту. Сначала выключено. [Как включить](docs/vpn/internet-connection.ru.md)
- **Установка одной командой** в Windows, macOS и Linux. Скрипт сам выбирает файл и сверяет его контрольную сумму. [По шагам](docs/start/connect.ru.md#one-command)
- **Одна страница из разных стран.** Узнайте, где открывается страница и какая там цена. Программа может проверять её каждый час и сообщить об изменении. [Как это работает](docs/proxies/page-from-countries.ru.md)

**Остальное**

- **Нужные сайты находятся быстрее.** Программа помнит серверы, через которые они недавно открывались, и начинает с них. Список хранится только на вашем компьютере.
- **Прокси для инструментов разработчика одной командой.** `proxy-workbench tools on` настраивает git, npm, pip, Docker, VS Code и другие программы, `tools off` возвращает как было. [Инструкция](docs/automation/developer-tools.ru.md)
- **Открытый отчёт.** Сколько живут бесплатные серверы и как часто прокси подменяют сайты, видно [на сайте](https://proxyworkbench.com/report.ru.html).
- **Свой сервер снова становится главным.** Если на время помог чужой сервер, программа вернётся на ваш, как только он ответит.
- **Обновление на Windows.** Программа узнаёт свой подписанный установщик, даже если система дополнила его название пробелами.
- **Замена ключа WARP** снова работает, когда старый ключ удаляется через прокси.
- **Нельзя ставить программы?** На странице загрузки рядом с обычным файлом стоят версия, которую просто открывают, и [расширение для браузера](docs/start/extension.ru.md).
- **Ответы на частые вопросы.** Как [выключить или удалить любой VPN](docs/start/turn-off-vpn.ru.md), как [отменить подписку](docs/start/cancel-vpn-subscription.ru.md), что делать, если [подключено, а ничего не открывается](docs/start/connected-but-nothing-opens.ru.md).
- **Карта всех функций и планов.** На [одной странице](https://proxyworkbench.com/roadmap.html) видно, что уже есть и что будет дальше, версия за версией.

**The home, the car and the bank without trouble. A connection that does not break.**

**The main things**

- **A server dies, and you hardly notice.** A spare server has been checked already and waits. The app changes to it in about three seconds. [More](docs/vpn/internet-connection.md)
- **Android: the car, messages and calls work together with the VPN.** One answer lets Android Auto, RCS chats and Wi-Fi calls go past the VPN. Banks, payments and seller accounts do not go through a stranger’s server. The list of exceptions now shows all apps. [More](docs/start/phone-android.md)
- **The button “Give the VPN to a TV” on the main screen of the phone.** Before, one had to look for it.
- **VPN for the whole home: a rule for each device.** When the VPN drops, the TV may go directly while the others stay closed. There is a kids mode, and there are fewer ads on the TV. You see which device really goes through the VPN. [Step by step](docs/start/home-gateway.md)
- **The VPN turns itself on in unfamiliar networks.** For a laptop in a café, a hotel or an airport. Off at first. [How to turn it on](docs/vpn/internet-connection.md)
- **Install with one command** on Windows, macOS and Linux. The script picks the file and checks its checksum. [Step by step](docs/start/connect.md#one-command)
- **One page from many countries.** See where a page opens and what it costs there. The app can check it every hour and tell you about a change. [How it works](docs/proxies/page-from-countries.md)

**The rest**

- **The sites you need are found sooner.** The app remembers the servers that have opened them lately and begins with these. The list stays on your computer.
- **A proxy for developer tools with one command.** `proxy-workbench tools on` sets up git, npm, pip, Docker, VS Code and others, `tools off` gives back what was there. [Guide](docs/automation/developer-tools.md)
- **An open report.** How long free servers live and how often proxies forge websites stands [on the website](https://proxyworkbench.com/report.html).
- **Your own server comes first again.** When a stranger’s server has helped out, the app returns to yours as soon as it answers.
- **Updates on Windows.** The app recognises its own signed installer also when its name is padded with spaces.
- **A new WARP key** can be made again when the old one is removed through a proxy.
- **You may not install programs?** The download page offers a version that you just open and the [browser extension](docs/start/extension.md) beside the usual file.
- **Answers to frequent questions.** How to [turn off or remove any VPN](docs/start/turn-off-vpn.md), how to [cancel a subscription](docs/start/cancel-vpn-subscription.md), what to do when [it is connected but nothing opens](docs/start/connected-but-nothing-opens.md).
- **A map of all functions and plans.** [One page](https://proxyworkbench.com/roadmap.html) shows what is there and what comes next, version by version.

## [4.2.0] — 2026-12-25

**Больше устройств, больше ясности и починка того, что тихо не работало.**

**Главное**

- **Телефон правильно проверяет Gemini.** Приложение для Android всегда отвечало, что Gemini не открывается, даже когда он открывался.
- **Прокси, которые подменяют сайты, больше не попадают в список.** Некоторые бесплатные прокси показывали поддельную Википедию или Steam. Теперь их отбрасывают и наш список, и телефон, и программа на компьютере. Свой прокси можно проверить отдельной галочкой.
- **«Только эти программы через VPN» (Windows и Linux).** Отметьте браузер, и через VPN пойдёт только он. Если связь оборвётся, остановятся только отмеченные программы. [Подробнее](docs/start/whole-computer.ru.md)
- **Видно, где открываются ChatGPT, Claude, Gemini и Copilot.** Робот проверяет это каждые три часа. На [странице серверов](https://proxyworkbench.com/servers.ru.html) видны страны, а программа сразу начинает с подходящих.
- **Приложение на Android ставится по кабелю.** Кнопка в программе для компьютера ведёт по четырём шагам и сама выбирает нужный файл. [По шагам](docs/start/phone-android.ru.md#by-cable)
- **«Не получилось? Напишите нам».** Кнопка есть в программе и на телефоне, аккаунт GitHub не нужен. Вы видите весь текст до отправки, адресов и ключей в нём нет.
- **Ваш iPhone: один подходящий способ.** [Страница](docs/start/iphone.ru.md) задаёт не больше трёх вопросов и показывает шаги.
- **VPN на весь дом: приставка, телевизор, iPhone.** Маленький компьютер с Linux раздаёт VPN тем, у кого своего нет: на устройстве меняются только адрес шлюза и DNS. Если сервер пропал, трафик этих устройств останавливается, а не идёт мимо. IPv6 в роутере нужно выключить: он проходит мимо шлюза. [По шагам](docs/start/home-gateway.ru.md)

**Остальное**

- **Связь не теряется при смене серверов.** Если проверка попадала ровно в тот миг, когда программа меняла список, она могла на секунду забыть текущий сервер или зря написать, что рабочих серверов нет.
- **«Весь компьютер» остаётся закрытым, когда нет ни одного сервера.** Раньше программа не могла собрать это состояние и пробовала снова каждую секунду.
- **VPN для Docker (`compose.vpn.yml`) запускается.** Docker запрещал ядру VPN стартовать из временной папки контейнера.
- **Android: понятно, почему файл не ставится.** Старому телефону страница загрузки сразу говорит, что нужен Android 10. В инструкции есть ответ на частые сообщения телефона при установке.
- **Раздача VPN с телефона отказывает самому телефону на любом его адресе.** Другое приложение на том же телефоне не войдёт через неё в VPN. За каждым таким входом теперь следит тест.
- **«Кто что видит».** Живая схема в инструкции [«Насколько это безопасно?»](docs/start/is-it-safe.ru.md) показывает, что видят провайдер, владелец сервера и сайт.
- **iPhone без компьютера одним нажатием.** Ссылка **Hiddify** на странице серверов сама добавляет список страны, а Hiddify обновляет его каждые шесть часов. [По шагам](docs/start/iphone-without-computer.ru.md)
- **Каждую ночь программу проверяют на настоящих серверах.** Так мы раньше узнаём, если что-то перестало работать.
- **Сайт понятнее и полнее.** Каждая страница переработана для телефона, планшета и компьютера.
- **Готовые прокси для Squid и таблица Markdown.** Примеры [squid.py](examples/converters/squid.py) и [markdown.py](examples/converters/markdown.py) сделали помощники проекта. Описание для Grafana и расширения для браузера тоже дополнили они.
- **Мелочи в программе.** Кнопка «Скопировать» на странице «Шлюз» видна в светлой теме, включённый переключатель снова зелёный, подсказки «Для ИИ-сервисов» переведены на все языки, длинные подписи не заходят на поля.

**More devices, more clarity, and repairs of what quietly did not work.**

**The main things**

- **The phone checks Gemini correctly.** The Android app always said that Gemini does not open, even when it did.
- **Proxies that forge websites no longer get into the list.** Some free proxies showed a forged Wikipedia or Steam. Our list, the phone and the desktop app drop them now. A tick of its own checks your own proxy.
- **“Only these programs through the VPN” (Windows and Linux).** Mark the browser, and only the browser goes through the VPN. When the connection drops, only the marked programs stop. [More](docs/start/whole-computer.md)
- **You see where ChatGPT, Claude, Gemini and Copilot open.** A robot checks it every three hours. The [servers page](https://proxyworkbench.com/servers.html) names the countries, and the app begins with the right ones.
- **The Android app installs by cable.** A button in the desktop app leads through four steps and picks the right file by itself. [Step by step](docs/start/phone-android.md#by-cable)
- **“It did not work? Write to us”.** The button is in the desktop app and on the phone, no GitHub account is needed. You see the whole text before anything is sent, and there are no addresses or keys in it.
- **Your iPhone: one way that fits.** The [page](docs/start/iphone.md) asks at most three questions and shows the steps.
- **VPN for the whole home: console, TV, iPhone.** A small Linux computer gives the VPN to devices that have none: only the gateway address and DNS change on the device. When no server answers, the traffic of these devices stops and does not go past the VPN. Turn IPv6 off in the router: it goes past the gateway. [Step by step](docs/start/home-gateway.md)

**The rest**

- **The connection is not lost when the servers change.** When a check came in the very moment in which the app replaced the list, it could forget the present server for a second, or say without a reason that no server works.
- **The whole computer stays closed when there is no server at all.** The app could not build that state before and tried again every second.
- **The VPN for Docker (`compose.vpn.yml`) starts.** Docker did not let the core of the VPN start from the temporary folder of the container.
- **Android: it is clear why the file does not install.** The download page tells an old phone at once that Android 10 is needed. The guide has an answer to the usual messages of the phone during the installation.
- **Sharing the VPN from the phone refuses the phone itself on each of its addresses.** Another app on the same phone does not get into the VPN through it. A test watches every such door now.
- **“Who sees what”.** A living picture in the guide [How safe is it?](docs/start/is-it-safe.md) shows what the provider, the owner of the server and the site see.
- **An iPhone without a computer, with one tap.** The link **Hiddify** on the servers page adds the list of a country by itself, and Hiddify renews it every six hours. [Step by step](docs/start/iphone-without-computer.md)
- **The app is tried with real servers every night.** So we learn sooner when something has stopped working.
- **The website is clearer and more complete.** Every page was reworked for phones, tablets and computers.
- **Proxies for Squid and a Markdown table.** Helpers of the project made the examples [squid.py](examples/converters/squid.py) and [markdown.py](examples/converters/markdown.py). They also added to the notes about Grafana and the browser extension.
- **Small things in the app.** The Copy button on the Gateway page is visible in the light theme, a switch that is on is green again, the notes under “For AI services” speak every language of the app, long captions no longer lie over their fields.

## [4.1.1] — 2026-12-25

**Исправления и новый сайт.**

**Главное**

- **Новый сайт и главная страница на GitHub.** Сайт сделан заново и открывается по адресу [proxyworkbench.com](https://proxyworkbench.com/index.ru.html), прежние ссылки сами ведут туда. Главная страница на GitHub тоже обновлена.
- **«Скрывать мой адрес» не ошибается сервером.** Если соединение менялось ровно в тот миг, когда программа проверяла новый сервер, ответ другого сервера мог достаться новому. Теперь такой ответ отбрасывается, и сервер спрашивают ещё раз.
- **Windows: занятый файл не мешает.** Антивирус или другая программа на долю секунды занимает файл. Раньше из-за этого могло не сохраниться изменение или не завершиться обновление. Теперь программа пробует ещё раз.
- **Разрешение больше не теряется.** Если разрешить публичные серверы в ту секунду, когда поиск уже заканчивался ни с чем, программа для компьютера сразу ищет снова. Раньше приходилось нажимать кнопку ещё раз.
- **Больше банков под защитой.** Адрес программы для ваших скриптов и браузеров, `127.0.0.1:8899`, не пускает через чужие бесплатные прокси ещё 55 адресов банков Германии, Испании, Италии, Польши, Франции и Японии. [Список](docs/vpn/finance-domain-sources.md)
- **Условия использования.** Новая страница [простыми словами](docs/terms.ru.md) говорит, чьи это серверы, кто за что отвечает и куда писать. Ссылка есть в программе, в приложении и внизу сайта.

**Остальное**

- **Страница «Купить свой VPN»** открывается на языке программы, а не только на русском и английском.
- **Окошко расширения для групп прокси** говорит по-английски, а в русском браузере по-русски.
- **Проверка файлов для устройств не ошибается на старте.** Программа, которая ещё запускалась, изредка получала отметку «нет ответа». Теперь её сразу спрашивают ещё раз.
- **Инструкции понятнее.** Двенадцать главных страниц сразу говорят, для чего они, и не пропускают шагов. Переводы на 22 языка сверены с английским текстом, неверные названия кнопок и одно неверное предупреждение исправлены.
- **Можно убрать свой сервер из нашего списка.** Если хозяин сервера попросит, адрес больше не попадёт в список, который публикует проект.
- **Прокси для Telegram.** Пример [telegram.py](examples/converters/telegram.py) превращает список SOCKS5 в ссылки, которые Telegram открывает сам. Настройки для Home Assistant переведены на хинди.
- **Прокси для Xray.** Пример [xray.py](examples/converters/xray.py) превращает список прокси HTTP и SOCKS5 в настройки для Xray.
- **Загрузка файлов через местный шлюз.** Новое [руководство](docs/gateway/download-tools.md) показывает, как пустить `wget`, `curl`, `aria2` и `yt-dlp` через адрес программы и не оставлять пароль в строке запуска.
- **Больше примеров.** [Ruby и Selenium](docs/automation/clients-other-languages.md) через местный шлюз, [предупреждения для Prometheus](integrations/grafana/README.md#alerts) и [список всех примеров](examples/README.md). Для перевода на китайский есть [словарик](docs/development/glossary/zh.md).

**Repairs and a new website.**

**The main things**

- **A new website and front page on GitHub.** The website is new and stands on [proxyworkbench.com](https://proxyworkbench.com/) (old links lead there by themselves). The front page on GitHub is new as well.
- **“Hide my address” does not mix servers up.** When the connection changed in the very moment in which the app checked a new server, the new one could get the answer of another. Such an answer is thrown away now and the server is asked again.
- **Windows: a file that is held is no obstacle.** An antivirus or another program holds a file for a fraction of a second. Before, a change could stay unsaved or an update unfinished because of it. The program tries again now.
- **A permission is no longer lost.** If you allow public servers in the very second when a search is ending with nothing, the computer program looks again at once. Before, you had to press the button once more.
- **More banks are protected.** The address of the program for your scripts and browsers, `127.0.0.1:8899`, keeps 55 more bank addresses in France, Germany, Italy, Japan, Poland and Spain away from the free proxies of strangers. [The list](docs/vpn/finance-domain-sources.md)
- **Terms of use.** A new page says [in plain words](docs/terms.md) whose servers these are, who answers for what and where to write. The app, the phone app and the site link to it.

**The rest**

- **The page “Buy your own VPN”** opens in the language of the program, not only in Russian and English.
- **The popup of the extension for groups of proxies** speaks English, and Russian in a Russian browser.
- **The check of files for devices is not wrong at the start.** A program that was still starting sometimes got the mark “no answer”. It is asked again at once now.
- **Clearer guides.** The twelve most important pages say at once what they are for and skip no step. The translations into 22 languages were compared with the English text, wrong names of buttons and one wrong warning are corrected.
- **Your server can leave our list.** When the owner of a server asks for it, the address no longer enters the list that the project publishes.
- **Proxies for Telegram.** The example [telegram.py](examples/converters/telegram.py) turns a list of SOCKS5 proxies into links that Telegram opens by itself. The options for Home Assistant are translated into Hindi.
- **Proxies for Xray.** The example [xray.py](examples/converters/xray.py) turns a list of HTTP and SOCKS5 proxies into a config for Xray.
- **Download helpers through the local gateway.** A new [guide](docs/gateway/download-tools.md) shows how to send `wget`, `curl`, `aria2` and `yt-dlp` through the address of the program without leaving the password in the command line.
- **More examples.** [Ruby and Selenium](docs/automation/clients-other-languages.md) through the local gateway, [alerts for Prometheus](integrations/grafana/README.md#alerts) and [a list of all examples](examples/README.md). Translators of Chinese have [a glossary](docs/development/glossary/zh.md).

## [4.1.0] — 2026-12-24

**Понятно, что происходит: какие есть страны и серверы, что проверяется сейчас и что открывается.**

**На телефоне**

- **Страны без загадок.** Видно, сколько серверов работает и сколько их в списках, когда списки обновлены и почему стран становится больше. Четыре порядка: быстрые, по алфавиту, больше серверов, по частям света.
- **Все серверы страны.** До 20 найденных серверов с откликом и временем проверки. Можно перейти на любой, поставить звёздочку, отключить или найти ещё, не прерывая подключение.
- **Что открывается.** Приложение проверит YouTube, Telegram, Instagram, ChatGPT и другие через текущий сервер, а для закрытого поищет подходящий.
- **Закрытые сети.** Видно, открывает ли сеть только разрешённые сайты и готов ли запас серверов. Запас собирается одной кнопкой.
- **Раздать VPN одним кодом.** Второй телефон или планшет сканирует QR-код с экрана и видит шаги для себя на своём языке. На телевизоре, приставке или компьютере впишите адрес и порт. На втором телефоне с приложением работают и звонки с играми. Только те устройства, которые вы разрешили, и только через сервер. [Как подключить](docs/start/tv-console-router.ru.md)
- **Игры и звонки.** Видно, как быстро отвечает сервер и сколько пакетов теряется. Одна кнопка сравнивает несколько серверов и берёт самый быстрый. Через VPN можно пустить только игру.
- **Выбор по задаче.** Видео, звонки, игры или нейросети: приложение проверит несколько серверов и возьмёт подходящий, не обрывая подключение.
- **Пауза** на 5, 15 или 60 минут для банка или магазина: VPN включится сам. Ещё можно отключить его через час.
- **Под рукой:** кнопка на главный экран телефона, «Другой сервер» и «Пауза» в уведомлении, последние страны на главной.
- **Все страницы выстроены одинаково** и помещаются на маленьком экране.
- **Ход подключения** показан четырьмя шагами. После неудачи остаётся одна кнопка, которая поможет, остальное рядом под «Другие способы».
- **Новый адрес по времени.** Приложение само меняет сервер каждые 10, 30 или 60 минут и переключается, только когда новый уже отвечает.
- **VPN сам включается в чужом Wi-Fi.** Дома, если хотите, выключается. Названия сетей и место приложение не узнаёт. [Как настроить](docs/start/phone-android.ru.md)
- **Незаметное приложение.** Другой значок и имя на главном экране, вход по отпечатку или коду телефона, кнопка «Стереть всё».
- **Перенести на другой телефон.** Свои серверы, звёздочки и настройки переезжают одним кодом, файлом или по Wi-Fi, под одноразовой фразой.
- **Всё ли в порядке.** Одна кнопка проверяет телефон, сеть и приложение и говорит, что исправить первым.
- **Серверы готовы заранее.** После первого запуска приложение само читает списки, а по мобильной сети берёт только один короткий.
- **Обрывы почти не заметны.** Если сервер замолчал, приложение примерно через три секунды уже работает через другой, и открытые страницы догружаются сами. Раньше на это уходило около одиннадцати секунд. Оно замечает и сеть, которая обрывает соединения после первых килобайт.
- **Легче.** Списки открываются быстрее, память больше не растёт, подключение не теряется при смене сети.

**На компьютере**

- **Страны** устроены так же, как на телефоне: порядок, страница страны, до 50 серверов, «Найти ещё» рядом с подключением.
- **Замолчавший сервер больше не заметен.** Программа переходит на другой примерно за четыре секунды. Раньше уходило до полуминуты.
- Под большой кнопкой написано, что программа делает сейчас. В покое картинка больше не нагружает процессор.
- **«Всегда скрывать мой адрес»** строже: без подключения программа не скачивает списки сама, а сначала спрашивает.

**Для всех**

- **Проверенный список.** GitHub каждые три часа проверяет открытые списки и выкладывает серверы и бесплатные прокси, которые ответили, с их настоящей страной. Приложение и программа читают его первым и всё равно проверяют каждый сервер у вас.
- **«Закрытая» защита.** Новый уровень на телефоне и на компьютере: бесплатный сервер, а за ним сеть Cloudflare. Владелец сервера не видит, какие сайты вы открываете, а Cloudflare не видит ваш адрес. [Как она устроена](docs/vpn/double-protection.ru.md)
- **Жёсткие сети.** Больше запасных путей к спискам и к именам сайтов, подложные адреса отбрасываются, сеть без UDP не тратит время на лишние проверки, а после часового отключения связи приложение пробует снова само.
- **Списки с подписью.** Если GitHub закрыт и список пришёл с зеркала, приложение и программа берут его только с нашей подписью. Первыми идут серверы, которые дольше живут и быстрее отвечают.
- **Проверка сервера.** Видно, проверена ли подлинность сервера. Проверенные серверы выбираются чаще, можно брать только их.
- **Много людей сразу.** У каждого телефона и компьютера свой порядок серверов, поэтому люди не толпятся на одном.
- **Новый вид.** Светлая тема сделана заново: утреннее озеро, белая бумага, глубокий изумруд. Тёмная стала глубже и спокойнее. На компьютере, на телефоне, на сайте и в расширении.
- **Безопасность.** Приложение, программа, расширение и сборка проверены заново, найденные слабые места закрыты. Регистрация WARP, сделанная через сервер, и удаляется только через сервер.
- **24 языка** в приложении для Android, на сайте, на главной странице GitHub и в расширении (в программе для компьютера их 12). Новые: фарси, арабский, хинди, индонезийский, вьетнамский, корейский, урду, бенгальский, узбекский, казахский, азербайджанский и бирманский.
- **[Живая страница](https://proxyworkbench.com/servers.ru.html)** с картой мира: какие серверы и прокси работают сейчас, в каких странах и как меняется список.
- **[Расширение для браузера](docs/start/extension.ru.md)** для компьютера, где нельзя ставить программы. Готовый архив лежит на сайте, в магазинах браузеров расширения пока нет.
- **Лицензия.** Программа для компьютера теперь под AGPL-3.0, приложение для Android остаётся под GPL-3.0. Для обычных людей ничего не меняется. Свою версию можно и продавать, если её код открыт под той же лицензией: [COPYRIGHT.md](COPYRIGHT.md#ru).
- **Пример для истории проверок.** [Блокнот Jupyter](examples/notebooks/history.ipynb) на выдуманных данных рисует долю успешных проверок, время ответа и проверки без ясного результата.


**You see what is going on: which countries and servers there are, what is being checked and what opens.**

**On the phone**

- **Countries without riddles.** You see how many servers work, how many are in the lists, when the lists were renewed and why more countries appear. Four orders: fastest first, by name, most servers, by region.
- **All servers of a country.** Up to 20 servers with their speed and the time of the check. Change to any of them, give it a star, switch it off, or find more without interrupting the connection.
- **What opens.** The app checks YouTube, Telegram, Instagram, ChatGPT and others through the present server and looks for another one when something does not open.
- **Closed networks.** You see whether the network opens only approved sites and whether the reserve of servers is ready. One button collects it.
- **Share the VPN with one code.** Another phone or a tablet scans the QR code from the screen and sees the steps for itself in its own language. On a TV, a console or a computer, type the address and the port. A second phone with the app gets calls and games as well. Only devices that you allow, and only through the server. [How to connect](docs/start/tv-console-router.md)
- **Games and calls.** You see how fast the server answers and how many packets are lost. One button compares several servers and takes the fastest. You can send only the game through the VPN.
- **What for.** Video, calls, games or AI: the app checks several servers and takes the one that fits, without interrupting the connection.
- **A pause** of 5, 15 or 60 minutes for a bank or a shop: the VPN comes back by itself. It can also turn off in an hour.
- **Close at hand:** a button for the home screen of the phone, “Another server” and “Pause” in the notification, the countries used last on the main page.
- **All pages are built the same way** and fit a small screen.
- **Connecting** is shown in four steps. After a failure there is one button that helps, the rest is under “Other ways”.
- **A new address by the clock.** The app changes the server every 10, 30 or 60 minutes by itself, and only when the next one answers already.
- **The VPN turns on by itself in a strange Wi-Fi.** At home it turns off, if you wish. The app does not learn the names of networks or your location. [How to set it up](docs/start/phone-android.md)
- **An app that does not stand out.** Another sign and name on the home screen, a lock with the fingerprint or code of the phone, and “Erase everything”.
- **Move to another phone.** Your own servers, stars and settings move with one code, a file or over Wi-Fi, under a one-time phrase.
- **Is everything all right.** One button checks the phone, the network and the app and says what to repair first.
- **Servers are ready in advance.** After the first start the app reads its lists by itself. On mobile data it takes only one short list.
- **A lost server hardly shows.** When a server falls silent, the app works through another one after about three seconds, and open pages go on loading by themselves. It took about eleven seconds before. The app also notices a network that cuts connections after their first kilobytes.
- **Lighter.** Lists open faster, memory no longer grows, and a change of the network does not lose the connection.

**On the computer**

- **Countries** work as on the phone: orders, a page for each country, up to 50 servers, “Find more” beside the connection.
- **A silent server hardly shows.** The program changes to another one after about four seconds. It took up to half a minute before.
- A line below the big button says what the app is doing. At rest the picture no longer keeps the processor busy.
- **“Always hide my address”** is stricter: without a connection the program no longer downloads lists by itself and asks first.

**For everybody**

- **A checked list.** Every three hours GitHub checks the open lists and publishes the servers and free proxies that answered, with their real country. The phone and the computer read it first and still check each server on your side.
- **“Sealed” protection.** A new level on the phone and on the computer: a free server and the network of Cloudflare behind it. The owner of the server does not see which sites you open, and Cloudflare does not see your address. [How it works](docs/vpn/double-protection.md)
- **Hard networks.** More spare ways to the lists and to the names of sites, forged addresses are refused, a network without UDP costs no time on useless checks, and after an hour without any connection the app tries again by itself.
- **Signed lists.** When GitHub is closed and a list comes from a mirror, the phone and the computer take it only with our signature. Servers that live longer and answer faster come first.
- **The identity of a server.** You see whether it was checked. Checked servers are chosen more often, and you can use only them.
- **Many people at once.** Each phone and computer has its own order of servers, so people do not crowd on one.
- **A new look.** The light theme is made anew: a lake in the morning, white paper, deep emerald. The dark one is deeper and calmer. On the computer, on the phone, on the website and in the extension.
- **Security.** The app, the program, the extension and the build were reviewed again, and the weak places that were found are closed. A WARP registration that was made through a server is also deleted only through a server.
- **24 languages** in the Android app, on the site, on the front page of GitHub and in the extension (the computer program has 12). New: Persian, Arabic, Hindi, Indonesian, Vietnamese, Korean, Urdu, Bengali, Uzbek, Kazakh, Azerbaijani and Burmese.
- **[The live page](https://proxyworkbench.com/servers.html)** with a map of the world: which servers and proxies work now, in which countries, and how the list changes.
- **[The browser extension](docs/start/extension.md)** for a computer on which programs cannot be installed. A ready archive is on the website, the browser stores do not have it yet.
- **Licence.** The computer program is now under AGPL-3.0, the Android app stays under GPL-3.0. Nothing changes for ordinary people. You may also sell your own version, as long as its source is open under the same license: [COPYRIGHT.md](COPYRIGHT.md).
- **An example for the history of checks.** [A Jupyter notebook](examples/notebooks/history.ipynb) with invented data draws pass rates, response times and checks without a clear result.

## [4.0.0] — 2026-12-23

**Бесплатный VPN и бесплатные прокси в одной программе. Одна кнопка, без регистрации.**

Откройте программу и нажмите **Подключить**. Она сама ищет бесплатный сервер. На компьютере она сначала проверяет, что через него открываются заблокированные сайты, на телефоне, что через него есть интернет, и только потом подключает вас. Есть свой прокси? Вставьте строку от продавца, и он всегда будет первым. [С чего начать](https://github.com/DavidVoitenko/proxy-workbench/blob/v4.0.0/docs/start/choose.ru.md).

**VPN**

- **Одна кнопка на компьютере и на Android.** Если сервер перестал отвечать, программа сама перейдёт на следующий. Серверы других людей включаются только с вашего согласия.
- **Страны.** Выберите страну или оставьте «Самая быстрая». Программа показывает страну и то, как быстро отвечает сервер, и предупреждает, когда сайты видят ваш настоящий адрес.
- **Весь компьютер или только нужное.** Все программы, выбранные сайты или всё, кроме банка. [Как выбрать](https://github.com/DavidVoitenko/proxy-workbench/blob/v4.0.0/docs/start/whole-computer.ru.md).
- **iPhone без нашего приложения.** Три способа, всё готовит компьютер, а телефон сканирует один код. [Подключить iPhone](https://github.com/DavidVoitenko/proxy-workbench/blob/v4.0.0/docs/start/phone-iphone.ru.md).
- **Двойная защита.** Соединение идёт через два сервера в разных странах: первый не видит, какие сайты вы открываете, второй не знает вашего адреса. Есть и уровень через Tor. Это медленнее обычного.
- **Ваш адрес под контролем.** Отметьте **Всегда скрывать мой адрес**, и сайты не откроются, пока программа не убедится, что они видят адрес сервера, а не ваш. Страница **Скорость и чистота** проверит скорость, утечки и чёрные списки.
- **Реклама и слежка** блокируются, пока вы подключены. Это включается одним переключателем.
- **Нейросети.** Программа проверяет, пускают ли ваш адрес ChatGPT, Claude, Gemini, Copilot, Grok, Perplexity, DeepSeek, Midjourney и Mistral, и находит сервер, с которым пускают. [Подробнее](https://github.com/DavidVoitenko/proxy-workbench/blob/v4.0.0/docs/start/ai-services.ru.md).
- **Сети, где открываются только некоторые сайты.** Там уже ничего не скачать, поэтому программа заранее хранит запас живых серверов и пробует его в любой сети с ограничениями. Разрешённые сайты она знает пока для трёх стран, в остальных ответ может быть неясным. [Как подготовиться](https://github.com/DavidVoitenko/proxy-workbench/blob/v4.0.0/docs/start/allowed-sites-only.ru.md).
- **Когда обычный VPN заблокирован:** обход без сервера, маскировка соединения, Tor, Cloudflare WARP, туннели через DNS и TURN.

**Прокси**

- **Кнопка «Найти» начинает с лучшего.** 20 рабочих прокси нашлись за 4–5 секунд, в версии 3.3.3 на это уходило 10–31 (наш замер на домашнем интернете). Сначала читаются 13 лучших списков и проверяются адреса, которые назвали сразу несколько из них. Всего включено 112 живых списков, повторы программа убирает сама. Если интернет не успевает, проверка замедляется.
- **VPN через прокси.** Назовите сайты. Программа найдёт бесплатные прокси или возьмёт ваши, проверит эти сайты и только тогда подключится. Прокси, пойманный на подмене сертификата, отбрасывается. [Как это работает](https://github.com/DavidVoitenko/proxy-workbench/blob/v4.0.0/docs/start/free-proxies-vpn.ru.md).
- **Прокси в любом виде.** Вставьте то, что прислал продавец: строку, таблицу, карточку или ссылку Telegram. Если прокси не работает, программа назовёт причину. [Подключить свой прокси](https://github.com/DavidVoitenko/proxy-workbench/blob/v4.0.0/docs/start/own-proxy.ru.md).
- **Один адрес для программ и скриптов.** Адрес, логин и пароль вводятся один раз. Он может сам менять прокси при ошибках или по времени, а по вашей просьбе сразу. Есть выгрузка для антидетект-браузеров и прокси с множеством адресов IPv6 своего сервера. [Один адрес](https://github.com/DavidVoitenko/proxy-workbench/blob/v4.0.0/docs/start/one-address.ru.md).

**Для опытных**

- **Свой сервер** одной командой. Им пользуетесь только вы, это безопаснее бесплатного. [Настроить](https://github.com/DavidVoitenko/proxy-workbench/blob/v4.0.0/docs/start/own-server.ru.md).
- **Помочь близкому:** поделиться своим интернетом или передать программу без интернета. [Как это сделать](https://github.com/DavidVoitenko/proxy-workbench/blob/v4.0.0/docs/start/help-relatives.ru.md).

**И ещё**

- **О рисках прямо.** Страница **Насколько это безопасно?** говорит, что видит чужой сервер и чего через него не делать. [Подробнее](https://github.com/DavidVoitenko/proxy-workbench/blob/v4.0.0/docs/start/is-it-safe.ru.md). Нужен VPN, которым пользуетесь только вы? [Что и где купить](https://github.com/DavidVoitenko/proxy-workbench/blob/v4.0.0/docs/start/buy-own-vpn.ru.md).
- **Обновляется сама** на компьютере и телефоне: скачивает новую версию с GitHub, сверяет её и ставит. Это можно выключить.
- Новый вид: чёрная тема, новая иконка, 12 языков на компьютере и в описании, 18 на телефоне.
- После перезагрузки подключение может вернуться само: отметьте **Подключаться при включении компьютера**. На Mac состояние видно в меню у часов, в Windows такой значок сначала нужно включить.
- Сетевой компонент Mihomo уже внутри загрузок для Windows, Mac и Linux: первое подключение ничего не скачивает и работает там, где GitHub закрыт.
- Программа в покое почти не нагружает компьютер и открывается даже с повреждённой базой или заполненным диском.
- **Проверка списков в GitHub Actions.** Действие проверяет список прокси или ваш прокси-сервер прямо в репозитории и делает значок с настоящими числами. [Как это сделать](https://github.com/DavidVoitenko/proxy-workbench/blob/v4.0.0/docs/automation/github-action.ru.md).

**Честно.** Бесплатные серверы и прокси принадлежат незнакомым людям: не вводите через них пароли и не открывайте банк. С бесплатным прокси или без сервера ваш интернет-провайдер по-прежнему видит, какие сайты вы открываете. Не получилось? Спросите ИИ или [напишите в поддержку проекта](https://github.com/DavidVoitenko/proxy-workbench/discussions).

**A free VPN and free proxies in one app. One button, no account.**

Open the app and press **Connect**. It looks for a free server by itself. On the computer it first checks that blocked sites open through it, on the phone that the internet works through it, and only then connects you. Have your own proxy? Paste the line from the seller, and it always goes first. [Start here](https://github.com/DavidVoitenko/proxy-workbench/blob/v4.0.0/docs/start/choose.md).

**VPN**

- **One button on a computer and on Android.** When a server stops answering, the app moves to the next one. Servers of other people are used only if you agree.
- **Countries.** Pick a country or keep “Fastest”. The app shows the country and how fast the server answers, and warns you when sites see your real address.
- **The whole computer or only what you need.** All programs, chosen sites, or everything except your bank. [How to choose](https://github.com/DavidVoitenko/proxy-workbench/blob/v4.0.0/docs/start/whole-computer.md).
- **iPhone without an app of ours.** Three ways; the computer prepares everything and the phone scans one code. [Connect an iPhone](https://github.com/DavidVoitenko/proxy-workbench/blob/v4.0.0/docs/start/phone-iphone.md).
- **Double protection.** The connection goes through two servers in different countries: the first does not see which sites you open, the second does not know your address. There is a level through Tor too. It is slower than usual.
- **Your address under control.** Tick **Always hide my address**, and no site opens until the app has made sure that sites see the address of the server and not yours. The page **Speed and cleanliness** checks the speed, leaks and blacklists.
- **Ads and trackers** are blocked while you are connected. One switch turns this on.
- **AI services.** The app checks whether ChatGPT, Claude, Gemini, Copilot, Grok, Perplexity, DeepSeek, Midjourney and Mistral let your address in, and finds a server with which they do. [Details](https://github.com/DavidVoitenko/proxy-workbench/blob/v4.0.0/docs/start/ai-services.md).
- **Networks where only some sites open.** Nothing can be downloaded there any more, so the app keeps a reserve of live servers in advance and tries it in every network with limits. It knows the approved sites of three countries so far, elsewhere its answer may be unclear. [How to prepare](https://github.com/DavidVoitenko/proxy-workbench/blob/v4.0.0/docs/start/allowed-sites-only.md).
- **When ordinary VPNs are blocked:** a bypass without a server, disguised connections, Tor, Cloudflare WARP, tunnels through DNS and TURN.

**Proxies**

- **The button “Find” starts with the best.** 20 working proxies were found in 4 to 5 seconds, version 3.3.3 took 10 to 31 (our measurement on a home connection). It reads the 13 best lists first and checks the addresses that several of them name. 112 living lists are on in all; the app removes the repeats by itself. When your internet cannot keep up, the check slows down.
- **A VPN through proxies.** Name the sites. The app finds free proxies or takes yours, checks these sites, and only then connects. A proxy that is caught swapping a certificate is dropped. [How it works](https://github.com/DavidVoitenko/proxy-workbench/blob/v4.0.0/docs/start/free-proxies-vpn.md).
- **Proxies in any spelling.** Paste what the seller sent: a line, a table, a card or a Telegram link. If a proxy does not work, the app names the reason. [Connect your own proxy](https://github.com/DavidVoitenko/proxy-workbench/blob/v4.0.0/docs/start/own-proxy.md).
- **One address for programs and scripts.** You enter the address, the login and the password once. It can change the proxy by itself on errors or by time, and at once when you ask. There is an export for antidetect browsers and a proxy with many IPv6 addresses of your own server. [One address](https://github.com/DavidVoitenko/proxy-workbench/blob/v4.0.0/docs/start/one-address.md).

**For experienced people**

- **Your own server** with one command. Nobody else uses it, which is safer than a free one. [Set it up](https://github.com/DavidVoitenko/proxy-workbench/blob/v4.0.0/docs/start/own-server.md).
- **Help someone close:** share your internet or hand over the app without internet. [How to do it](https://github.com/DavidVoitenko/proxy-workbench/blob/v4.0.0/docs/start/help-relatives.md).

**Also**

- **Plain words about the risks.** The page **How safe is it?** says what a stranger’s server sees and what not to do through it. [Details](https://github.com/DavidVoitenko/proxy-workbench/blob/v4.0.0/docs/start/is-it-safe.md). Do you want a VPN that only you use? [What to buy and where](https://github.com/DavidVoitenko/proxy-workbench/blob/v4.0.0/docs/start/buy-own-vpn.md).
- **It updates itself** on the computer and the phone: it downloads the new version from GitHub, checks it and installs it. You can turn this off.
- A new look: a black theme, a new icon, 12 languages on the computer and in the documentation, 18 on the phone.
- After a restart the connection can come back by itself: tick **Connect when the computer starts**. On a Mac its state is in the menu next to the clock, on Windows you turn this icon on first.
- The network component Mihomo is already inside the Windows, Mac and Linux downloads: the first connection downloads nothing and works where GitHub is closed.
- An idle app hardly uses the processor, and it opens even with a damaged database or a full disk.
- **Checks of lists in GitHub Actions.** An action tests a list of proxies, or your own proxy server, right in a repository and makes a badge with real numbers. [How to do it](https://github.com/DavidVoitenko/proxy-workbench/blob/v4.0.0/docs/automation/github-action.md).

**Honestly.** Free servers and proxies belong to strangers: do not enter passwords through them and do not open your bank. With a free proxy or without a server, your internet provider still sees which sites you open. Something does not work? Ask an AI or [write to the project](https://github.com/DavidVoitenko/proxy-workbench/discussions).

<!-- end release notes -->

### Details / Подробности

- **Телефон: владелец чужого сервера не получает ничего незащищённого.** Страницы `http://`, почта и файлы без шифрования останавливаются в самом телефоне, а браузер по возможности сам переходит на защищённую страницу. Сервер, который подменил сертификаты двух известных сайтов, закрывается навсегда, и сразу ищется другой. Серверы без шифрования из списков больше не берутся. Если перестал отвечать ваш собственный сервер, приложение сначала спросит, а не подключит чужой. Страница **Ещё → Защита от плохих серверов** показывает, что проверено в этом подключении и когда.
- **Лицензии видны прямо в программе.** «Как это работает → Лицензии» на компьютере и «Ещё → Помощь → Лицензии» на Android показывают, чьи части внутри и на каких условиях. Код программы под MIT, приложение для Android под GPL-3.0. [Что вам можно](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/program/licences.ru.md). Licenses are now shown in both apps: whose parts are inside and on which terms.
- **Приложение для Android находит путь и там, где обычные места закрыты.** Кнопка та же. Часть серверов приходит вместе с приложением, списки берутся с нескольких адресов сразу, серверы разных видов проверяются по очереди, а сервер, через который страницы не грузятся, уступает место другому. Приложение узнаёт сети, где открываются только разрешённые сайты, в любой стране, говорит о странице входа в гостинице и само начинает поиск в новой сети.
- **Ещё два способа на Android: Tor и WARP.** Tor медленный, но часто проходит там, где закрыто почти всё: приложение само находит мосты, показывает ход в процентах и возвращается к быстрому способу, когда он появится. WARP, бесплатный сервис Cloudflare, подключается с маскировкой. Каждый работает только после вашего согласия, условия Cloudflare принимаете вы сами. Приложение помнит, что прошло в каждой сети, и начинает с этого.
- **Программа обновляется сама.** Раз в сутки она узнаёт на GitHub о новой версии, скачивает её, сверяет с контрольной суммой и ставит, когда вы выходите из программы или нажимаете **Обновить сейчас**. Подключение после этого возвращается. Если новая версия не запустилась, возвращается старая. На Mac последний шаг за вами, для pip, pipx и Docker показывается команда. Выключается за шестерёнкой. [Как это работает](docs/program/auto-update.ru.md).
- **Тёмная тема основная.** Новая установка тёмная при любых настройках системы, без белой вспышки при открытии. Тёмные и страницы для телефона, и приложение для Android. Если вы выбирали светлую тему, она останется.
- **Новый простой вид.** Один вопрос при первом запуске, одна главная кнопка на каждой странице, крупный шрифт и картинки в тёмной и светлой теме. Найденные прокси стоят строками: флаг, скорость, кнопка копирования. Остальное на шаг дальше в **Ещё настройки**, расширенный режим показывает всё сразу. [Первая проверка](docs/program/manual.ru.md#check).
- **Приложение для Android подходит и для телевизоров, ТВ-приставок, старых телефонов и Chromebook.** Для них есть два новых файла, какой нужен вам, сказано в [описании](docs/development/vpn-preview.ru.md#какой-файл-скачать). С пульта можно дойти до любой кнопки.
- **Инструменты под «Ещё настройки» и расширенный режим выглядят как простые страницы:** те же карточки, крупный шрифт и переключатели, группы с понятными названиями. На телефоне страницы не прокручиваются вбок. Флаги стран нарисованы и видны и в Windows.
- **Исправлено на страницах:** поиск без совпадений больше не убирает поле поиска, язык меняется и в узком окне, шлюз без рабочих прокси не называет себя готовым и считает только текущие соединения, выключатель всех публичных списков сохраняется.
- **Исправлено:** если папка данных лежит внутри папки-ссылки, приложение теперь видит прямую проверку сервиса, сделанную в терминале.
- **Каталог источников объясняет на языке страницы, почему он не читает некоторые сервисы.** Их показывает отдельный фильтр. Раньше причина была только на русском и часто слишком общей.
- **Исправлено:** группы в Источниках считали только первые пятьдесят списков, а три сообщения подряд могли подвесить страницу.
- **Нейросети.** Программа проверяет, действительно ли ChatGPT, Claude, Gemini, Copilot, Grok, Perplexity, DeepSeek, Midjourney и Mistral пускают ваш адрес и страну, и находит способ, с которым пускают. Страница «недоступно в вашей стране» больше не считается открытой. В терминале: `unblock check`, `unblock up --auto --for chatgpt`, `run --service ai`. [Как это сделать](docs/start/ai-services.ru.md).
- **Меню приложения в системе говорит на языке страницы.** Раньше оно знало только русский и английский. Раздел в нём называется «Интернет», как на странице.
- **Прерванная первая загрузка продолжается с того же места:** после отмены, обрыва связи и перезапуска программы.
- **Исправленная строка прокси заменяет неудачную.** Раньше рядом с рабочим прокси оставался нерабочий с пометкой «(2)». Прокси, который когда-либо работал, не удаляется.
- **Исправлено:** `gemini.google.com` в списке нужных сайтов никогда не считался открытым из-за длинных заголовков ответа.
- **Бесплатные прокси находятся быстрее.** Быстрый поиск читает 13 списков, где чаще всего есть рабочие прокси, и начинает с адресов, которые назвали сразу несколько списков.
- **Поиск прокси подбирает темп под вашу сеть.** Раньше долгая проверка могла забить роутер: живые прокси считались мёртвыми, а сайты на компьютере открывались через раз. Теперь она не гонит соединения, а при перегрузке останавливается, ждёт и заново пробует потерянное.
- **Списки прокси проверены заново.** Включены все 112, которые программа умеет читать: 12 новых добавлены, 6 мёртвых закрыты. 32 списка без собственных находок читаются последними и не задерживают первые результаты. Ваш выбор не меняется, если вы его правили.
- **`run --want N` сразу проверяет первые списки** и не ждёт загрузки всех. Длинные списки больше не останавливают проверку, пока записываются.
- **Шлюз реже отвечает ошибкой, когда бесплатные прокси умирают:** на один запрос он пробует до 8 прокси, а ошибившийся минуту ждёт за остальными.
- **Мобильный интернет то открыт, то пускает только на разрешённые сайты.** Программа на компьютере замечает это сама и переходит на ваш вход из двух серверов или на запас. Обычно около минуты страницы при этом не открываются. Когда ограничение снимают, она за несколько минут возвращается к обычному способу. На это время интернет не пропадает, но загрузка в сам момент перехода может оборваться. Пропустит ли сеть ваш вход или запас, зависит от оператора.
- **Первое подключение удаётся в большем числе сетей.** Компонент скачивается и из копии на SourceForge, а на случай, когда ни один список не скачать, вместе с программой приходят открытые серверы: они включаются только с вашего согласия, а полная загрузка свежих списков занимает их место. Списки, которые обрываются или идут медленно, используются в той части, что дошла. После безуспешного поиска программа сама ищет снова в следующей сети и говорит, если сеть сначала просит войти.
- **The Android app finds a way also where the usual places are closed.** The button is the same. Some servers come with the app, lists arrive from several addresses at once, servers of every kind are tested in turn, and one through which no page loads gives way to another. The app recognises networks where only approved sites open in any country, tells about the sign-in page of a hotel, and starts again by itself in another network.
- **Two more ways on Android: Tor and WARP.** Tor is slow, but it often passes where nearly everything is closed: the app finds bridges by itself, shows its progress in per cent and goes back to a quicker way when there is one. WARP, a free service of Cloudflare, connects in disguise. Each of them works only after you have agreed, and the terms of Cloudflare are accepted by you. The app remembers what passed in each network and begins with it.
- **Phone: the owner of a stranger's server gets nothing without encryption.** `http://` pages, mail and files without encryption end inside the phone, and where possible the browser goes to the encrypted page by itself. A server that has shown false certificates for two known sites is closed for good, and the search for another one begins at once. Servers of the lists that do not encrypt are no longer taken. When your own server stops answering, the app asks first and does not connect a stranger's one by itself. **More → Protection from bad servers** shows what was checked in this connection, and when.
- **The Android app is also for televisions, TV boxes, older phones and Chromebooks.** They have two new files, and the [guide](docs/phone/personal-vpn-android.md#which-file-to-take) says which one is yours. A remote control reaches every button.
- **The app updates itself.** Once a day it asks GitHub for a new version, downloads it, compares its checksum and installs it when you quit the app or press **Update now**. Your connection comes back afterwards. If the new version does not start, the old one returns. On a Mac the last step is yours, for pip, pipx and Docker you see the command. Turn it off behind the gear. [How it works](docs/program/auto-update.md).
- **The dark theme is the main one.** A new installation is dark whatever the system prefers, without a white flash at the start. The pages for phones and the Android app are dark too. If you had chosen the light theme, it stays.
- **A new, simple face.** One question at the first start, one main button on every page, large type and pictures in a dark and a light theme. Found proxies stand in rows with flag, speed and a copy button. Everything else is one step away under **More settings**; the advanced mode shows all of it at once. [First check](docs/program/manual.en.md#check).
- **The tools under “More settings” and the advanced mode look like the simple pages:** the same cards, large type and switches, groups with plain names. On a phone no page scrolls sideways. The flags of countries are drawn, so Windows shows them too.
- **Fixed on the pages:** a search without a match no longer removes the search field, the language changes in a narrow window too, a gateway without a working proxy does not call itself ready and counts only the connections of this moment, and the switch of all public lists is saved.
- **Fixed:** when the data folder lies inside a linked folder, the app now sees a direct service check made in the terminal.
- **The catalogue of sources says in the language of the page why it does not read some services.** A filter of its own shows them. The reason used to be in Russian only and often too general.
- **Fixed:** the groups in Sources counted only the first fifty lists, and three messages in a row could freeze the page.
- **AI services.** The app checks whether ChatGPT, Claude, Gemini, Copilot, Grok, Perplexity, DeepSeek, Midjourney and Mistral really let your address and country in, and finds a way through which they do. A page “not available in your country” no longer counts as open. In a terminal: `unblock check`, `unblock up --auto --for chatgpt`, `run --service ai`. [How to do it](docs/start/ai-services.md).
- **The menu of the application in the system speaks the language of the page.** It used to know only Russian and English. Its connection is called “Internet”, as on the page.
- **An interrupted first download goes on from the same place:** after a cancel, a lost connection and a restart of the application.
- **A corrected proxy line replaces the failed one.** The dead one used to stay beside the good one, named “(2)”. A proxy that has ever worked is not removed.
- **Fixed:** `gemini.google.com` among the sites that must open never counted as open because of its long response headers.
- **Free proxies are found faster.** The quick search reads the 13 lists that most often have working proxies and starts with the addresses that several lists name.
- **The proxy search fits its pace to your network.** A long check could jam the router: live proxies counted as dead, and sites opened only now and then. Now it does not rush connections, and in a jam it stops, waits and tries again what was lost.
- **The lists of proxies were checked again.** All 112 that the app can read are on: 12 are new, 6 dead ones are closed. 32 lists without finds of their own are read last and do not delay the first results. Your own selection stays as it is.
- **`run --want N` checks the first lists at once** and does not wait for all of them. Long lists no longer stop the checks while they are being written.
- **The gateway fails less often while free proxies die:** it tries up to 8 proxies for one request, and one that has just failed waits a minute behind the others.
- **Mobile internet that opens only approved sites now and then.** The application on a computer notices it and moves to your own entry of two servers or to the reserve. For about a minute pages usually do not open. When the limits end, it returns to the ordinary way within a few minutes. The internet stays on meanwhile, but a download may be cut at the very moment of the change. Whether the network lets your entry or the reserve through depends on the operator.
- **The first connection works in more networks.** The component also comes from a copy at SourceForge, and public servers come with the app for the day when no list can be downloaded: they are used only after your consent, and a complete download of the lists takes their place. Lists that are cut off or come slowly are used as far as they came. After a search in vain the app searches again by itself in the next network, and it says when a network wants a sign-in first.
- The rotating gateway can change the exit when a site refuses, on connection errors or on a schedule, with your own and paid proxies and a daily limit. Off by default. Ротирующий шлюз может сам менять выход при отказе сайта, ошибке соединения или по времени, в том числе через свои и платные прокси с дневным лимитом. По умолчанию выключено.
- Proxies for antidetect browsers as a file or through their API, from the results, own proxies and group ports. Прокси для антидетект-браузеров файлом или через их API: из результатов, своих прокси и портов групп.
- Commands `antidetect`, `ipv6-prefix` and `appsec-tools`, with their sections in the app. Команды `antidetect`, `ipv6-prefix` и `appsec-tools` и их разделы в приложении.
- The phone check page also opens on a spare port when the main one is blocked. Страница проверки телефона открывается и на запасном порту, если основной недоступен.
- Results show addresses that failed the check, with the reason. Before, only the exported ones were listed. В результатах видны адреса, не прошедшие проверку, и причина. Раньше показывались только адреса из экспорта.
- The gateway page shows the login and password next to the address. The password stays the same after a restart, so a program needs it once, and **New password** replaces it. An own list is checked without sources, and the getting-started hints speak all 12 languages. На странице шлюза рядом с адресом показаны логин и пароль. После перезапуска пароль остаётся прежним, поэтому указать его в программе нужно один раз, а кнопка **Новый пароль** его заменяет. Свой список проверяется без источников, а подсказки для начала работы есть на всех 12 языках.
- A damaged database, settings file or list of keys no longer keeps the application closed: the file is put aside, everything readable stays. A full disk is named at the start, and disconnecting works on it too. Повреждённая база, настройки или список ключей больше не мешают открыть приложение: файл откладывается, всё читаемое остаётся. О заполненном диске сказано сразу, и отключиться на нём тоже можно.
- A subscription, a public list or a pasted text that was made to hold the application up is now read in seconds. Подписка, публичный список или вставленный текст, составленные так, чтобы программа зависла, теперь читаются за секунды.
- A long list of keys opens and connects many times faster, a component taken away by an antivirus is offered again, and opening the application right after closing it works. Длинный список ключей открывается и подключается во много раз быстрее, компонент, который удалил антивирус, предлагается снова, а приложение можно открыть сразу после закрытия.
- The interface opens on the same local port at the next start when it is free, so the browser keeps the language, the theme and the start page. Интерфейс при следующем запуске открывается на том же порту, если он свободен, и браузер помнит язык, тему и стартовую страницу.
- A site can be given as an address copied from the browser. An own list reports how many lines were skipped. Keys for a relative can be handed over while Tor is on. Сайт можно указать адресом, скопированным из браузера. Для своего списка показано, сколько строк пропущено. Ключи близкому можно передать и при включённом Tor.
- A home router that is briefly out of room for connections is no longer reported as a missing internet connection. Перегруженный на секунду домашний роутер больше не считается отсутствием интернета.
- The rotating gateway tries its own port again for two seconds after a network change instead of staying off. После смены сети ротирующий шлюз две секунды повторяет попытку занять свой порт, а не остаётся выключенным.
- An export with a protocol filter is no longer shown as empty, and a finished check shows its real total. Экспорт с фильтром по протоколу больше не показан как пустой, а завершённая проверка показывает настоящее число адресов.
- Added English translations to run.sh error messages while preserving the existing Russian messages.
- The Docker gateway applies sensitive-destination restrictions to its public pool without changing authentication or redacted statistics. Шлюз Docker ограничивает доступ к чувствительным сервисам через публичные прокси, сохраняя прежнюю авторизацию и скрытие адресов.
- Merged "Keep private access current" links into a single row on docs/README.md.
- Merged "Verify local data" links into a single row on docs/README.md.
- A contributing section with Discussions and contributors in both READMEs, and a default pull request template. Раздел для участников в обоих README и шаблон pull request.
- A short Simplified Chinese README (`README.zh-CN.md`), linked from the language lines of the English and Russian READMEs.
- Issue forms for bugs, feature requests and questions, a Russian contributing guide and first-pull-request steps. Формы для ошибок, предложений и вопросов, руководство для участников на русском.
- English Home Assistant notification example, with the Russian version kept as  `automation.ru.yaml`.

## [3.3.3] — 2026-12-20

## Workbench VPN для Android

- Подключайте телефон к своим серверам Trojan/TLS. Workbench VPN поддерживает Android 10 и новее на ARM64. Серверы в комплект не входят.
- Desktop по умолчанию шифрует файл со списком серверов. Перед подключением можно проверить DNS и выбрать сервер с ответом.
- В Windows при смене сети локальный шлюз сохраняет порт. Приложениям не нужно заново задавать адрес прокси.

[Как подключиться](https://proxyworkbench.com/vpn-preview.ru.html#личный-пул-для-android) · [Android setup](https://proxyworkbench.com/personal-vpn-android.html)


## Downloads · Скачать

| Система · System     | Файл · File                                                                                                                                                                                                                                                                                |
| -------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| Windows x64          | [Установщик · Installer](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-3.3.3-windows-x64-setup.exe) · [Portable ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-3.3.3-windows-x64-portable.zip) |
| Mac · Apple Silicon  | [DMG](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-3.3.3-macos-arm64.dmg) · [ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-3.3.3-macos-arm64.zip)                                            |
| Mac · Intel          | [DMG](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-3.3.3-macos-x86_64.dmg) · [ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-3.3.3-macos-x86_64.zip)                                          |
| Linux · Python 3.11+ | [Python wheel](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy_workbench-3.3.3-py3-none-any.whl)                                                                                                                                                           |
| Android ARM64 10+    | [workbench-vpn-3.3.3-android-arm64.apk](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/workbench-vpn-3.3.3-android-arm64.apk)                                                                                                                                   |

[Исходный код · Source](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-v3.3.3.tar.gz) · [SHA256SUMS](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/SHA256SUMS)

APK подписан. Для Windows и Mac сверяйте контрольную сумму перед запуском. [Проверка SHA-256](https://proxyworkbench.com/download-warnings.html)

The Android APK is signed. The Mac and Windows builds have no publisher signature. Check SHA-256 before opening a file.

## Workbench VPN for Android

- Connect to your own Trojan/TLS servers on Android 10+ ARM64. No servers are included.
- Desktop encrypts the server list by default. Check DNS before connecting to pick a responding server.
- On Windows, switching networks keeps the local gateway port, so apps keep their proxy settings.


<!-- end release notes -->

## [3.3.2] — 2026-12-20

## Карта возможностей и обновление Windows

[Открыть карту 196 пунктов](https://proxyworkbench.com/roadmap.html) · [VPN](https://proxyworkbench.com/roadmap.html?list=tunnel) · [Планы](https://proxyworkbench.com/next.html#ru)

Выберите тему или статус, чтобы увидеть готовые функции, начатые работы и то, что ещё нужно проверить. У каждого пункта есть прямая ссылка. Для VPN есть отдельный раздел из 31 пункта с результатами проверок на разных устройствах.

В переносимой версии Windows исправлена проверка файлов при обновлении папки. Программа останавливает замену, если файл изменился после проверки.

## Скачать · Downloads

На Windows ARM64 значок в трее может не появиться при входе. Используйте обычный запуск приложения.

Перед обновлением сделайте резервную копию. Сборки для Windows и Mac без подписи издателя. [Сверьте SHA-256 перед запуском](https://github.com/DavidVoitenko/proxy-workbench/blob/v3.3.2/docs/download-warnings.md).

On Windows ARM64 the tray icon may be missing at login. Launch the app directly. Back up your workspace before updating. The desktop builds have no publisher signature. [Check SHA-256 before opening a download](https://github.com/DavidVoitenko/proxy-workbench/blob/v3.3.2/docs/download-warnings.md#if-your-system-warns-about-a-download).

| Система · System     | Файл · File                                                                                                                                                                                                                                                                                |
| -------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| Windows x64          | [Установщик · Installer](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.2/proxy-workbench-3.3.2-windows-x64-setup.exe) · [Portable ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.2/proxy-workbench-3.3.2-windows-x64-portable.zip) |
| Mac · Apple Silicon  | [DMG](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.2/proxy-workbench-3.3.2-macos-arm64.dmg) · [ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.2/proxy-workbench-3.3.2-macos-arm64.zip)                                            |
| Mac · Intel          | [DMG](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.2/proxy-workbench-3.3.2-macos-x86_64.dmg) · [ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.2/proxy-workbench-3.3.2-macos-x86_64.zip)                                          |
| Linux · Python 3.11+ | [Python wheel](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.2/proxy_workbench-3.3.2-py3-none-any.whl)                                                                                                                                                           |

[Исходный код · Source](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.2/proxy-workbench-v3.3.2.tar.gz) · [SHA256SUMS](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.2/SHA256SUMS)

## Feature map and Windows portable updates

The [interactive map in Russian](https://proxyworkbench.com/roadmap.html) covers all 196 requests. Filter by topic and status or open the [31 VPN features](https://proxyworkbench.com/roadmap.html?list=tunnel). Updates to a Windows portable folder now compare the original files again before replacement.

[User guide](https://proxyworkbench.com/manual.en.html) · [Руководство](https://proxyworkbench.com/manual.ru.html) · [Roadmap](https://proxyworkbench.com/next.html#en)

<!-- end release notes -->

## [3.3.1] — 2026-12-20

## Один список прокси для нескольких сайтов

В 3.3.1 добавлен общий список контрольных сумм для всех загрузок. Если вы установили 3.3.0, ваши настройки и списки можно сохранить.

Теперь можно выбрать до восьми сохранённых проверок и сразу выгрузить адреса, которые подошли для всех выбранных сайтов. Это удобно, если приложение обращается сразу к нескольким сервисам.

- **Сравнение провайдеров.** Проверьте одну выборку на разных сайтах. В отчёте видна расчётная цена успешного запроса по каждому сервису. Отчёт можно сохранить без адресов прокси.
- **Продолжение после обрыва.** Возобновите импорт большого TXT. Программа проверит уже сохранённые данные небольшими блоками и продолжит работу.
- **Понятные причины ошибок.** В личных проверках HTTPS видно, где остановилось соединение и удалось ли проверить сертификат.

[Руководство](https://github.com/DavidVoitenko/proxy-workbench/blob/v3.3.1/docs/manual.ru.md) · [Планы](https://github.com/DavidVoitenko/proxy-workbench/blob/v3.3.1/docs/next.md#ru)

## Скачать · Downloads

На Windows ARM64 значок в трее может не появиться при входе. Используйте обычный запуск приложения.

Перед обновлением сделайте резервную копию. Сборки для Windows и Mac без подписи издателя. [Сверьте SHA-256 перед запуском](https://github.com/DavidVoitenko/proxy-workbench/blob/v3.3.1/docs/download-warnings.md).

On Windows ARM64 the tray icon may be missing at login. Launch the app directly. Back up your workspace before updating. The desktop builds have no publisher signature. [Check SHA-256 before opening a download](https://github.com/DavidVoitenko/proxy-workbench/blob/v3.3.1/docs/download-warnings.md#if-your-system-warns-about-a-download).

| Система · System     | Файл · File                                                                                                                                                                                                                                                                                |
| -------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| Windows x64          | [Установщик · Installer](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.1/proxy-workbench-3.3.1-windows-x64-setup.exe) · [Portable ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.1/proxy-workbench-3.3.1-windows-x64-portable.zip) |
| Mac · Apple Silicon  | [DMG](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.1/proxy-workbench-3.3.1-macos-arm64.dmg) · [ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.1/proxy-workbench-3.3.1-macos-arm64.zip)                                            |
| Mac · Intel          | [DMG](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.1/proxy-workbench-3.3.1-macos-x86_64.dmg) · [ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.1/proxy-workbench-3.3.1-macos-x86_64.zip)                                          |
| Linux · Python 3.11+ | [Python wheel](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.1/proxy_workbench-3.3.1-py3-none-any.whl)                                                                                                                                                           |

[Исходный код · Source](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.1/proxy-workbench-v3.3.1.tar.gz) · [SHA256SUMS](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.1/SHA256SUMS)

## One proxy list for several sites

Version 3.3.1 adds a shared checksum file for all downloads.

Select up to eight saved checks and export the addresses that worked on every site. You can also compare providers using the same sample, estimate the cost per successful request and share a report without proxy addresses.

Large TXT imports resume using less memory. When a private HTTPS request fails, you can see which step failed and whether the certificate check succeeded.

[User guide](https://github.com/DavidVoitenko/proxy-workbench/blob/v3.3.1/docs/manual.en.md) · [Roadmap](https://github.com/DavidVoitenko/proxy-workbench/blob/v3.3.1/docs/next.md#en)

<!-- end release notes -->

## [3.3.0] — 2026-12-20

## Один список прокси для нескольких сайтов

Для этого выпуска доступны отдельные суммы рядом с файлами. Общий список доступен начиная с [3.3.1](https://github.com/DavidVoitenko/proxy-workbench/releases/tag/v3.3.1).

Теперь можно выбрать до восьми сохранённых проверок и сразу выгрузить адреса, которые подошли для всех выбранных сайтов. Это удобно, если приложение обращается сразу к нескольким сервисам.

- **Сравнение провайдеров.** Проверьте одну выборку на разных сайтах. В отчёте видна расчётная цена успешного запроса по каждому сервису. Отчёт можно сохранить без адресов прокси.
- **Продолжение после обрыва.** Возобновите импорт большого TXT. Программа проверит уже сохранённые данные небольшими блоками и продолжит работу.
- **Понятные причины ошибок.** В личных проверках HTTPS видно, где остановилось соединение и удалось ли проверить сертификат.

[Руководство](https://github.com/DavidVoitenko/proxy-workbench/blob/v3.3.0/docs/manual.ru.md) · [Планы](https://github.com/DavidVoitenko/proxy-workbench/blob/v3.3.0/docs/next.md#ru)

## Скачать · Downloads

На Windows ARM64 значок в трее может не появиться при входе. Используйте обычный запуск приложения.

Перед обновлением сделайте резервную копию. Сборки для Windows и Mac без подписи издателя. [Сверьте SHA-256 перед запуском](https://github.com/DavidVoitenko/proxy-workbench/blob/v3.3.0/docs/download-warnings.md).

On Windows ARM64 the tray icon may be missing at login. Launch the app directly. Back up your workspace before updating. The desktop builds have no publisher signature. [Check SHA-256 before opening a download](https://github.com/DavidVoitenko/proxy-workbench/blob/v3.3.0/docs/download-warnings.md#if-your-system-warns-about-a-download).

| Система · System     | Файл · File                                                                                                                                                                                                                                                                                |
| -------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| Windows x64          | [Установщик · Installer](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.0/proxy-workbench-3.3.0-windows-x64-setup.exe) · [Portable ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.0/proxy-workbench-3.3.0-windows-x64-portable.zip) |
| Mac · Apple Silicon  | [DMG](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.0/proxy-workbench-3.3.0-macos-arm64.dmg) · [ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.0/proxy-workbench-3.3.0-macos-arm64.zip)                                            |
| Mac · Intel          | [DMG](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.0/proxy-workbench-3.3.0-macos-x86_64.dmg) · [ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.0/proxy-workbench-3.3.0-macos-x86_64.zip)                                          |
| Linux · Python 3.11+ | [Python wheel](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.0/proxy_workbench-3.3.0-py3-none-any.whl)                                                                                                                                                           |

[Исходный код · Source](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.0/proxy-workbench-v3.3.0.tar.gz)

## One proxy list for several sites

Select up to eight saved checks and export the addresses that worked on every site. You can also compare providers using the same sample, estimate the cost per successful request and share a report without proxy addresses.

Large TXT imports resume using less memory. When a private HTTPS request fails, you can see which step failed and whether the certificate check succeeded.

[User guide](https://github.com/DavidVoitenko/proxy-workbench/blob/v3.3.0/docs/manual.en.md) · [Roadmap](https://github.com/DavidVoitenko/proxy-workbench/blob/v3.3.0/docs/next.md#en)

<!-- end release notes -->

<details>
<summary>Подробный список изменений · Detailed changes</summary>

### Personal checks, subscriptions and release files

- [Read the last HTTPS stage](docs/proxies/personal-nodes.md#read-the-check-stage) after an interruption. Import private Xray and V2Ray Shadowsocks JSON lists.
- [Check an approved subscription](docs/gateway/ssh-port.md#verify-the-subscription-before-sending-it-to-the-server) locally before SSH. With `--require-all-nodes` the session closes without a handoff if either service check fails.
- Read [shared results](docs/development/api-results-performance.md#polling-for-addresses-shared-by-private-jobs) faster on repeated API requests. Compare provider costs by service, save a printable anonymized report and inspect subsequent checks of a replacement separately from its receipt.
- [Fetch installers for multiple computers](docs/program/update-mirrors.md#fetch-for-several-computers-in-one-pass) together. Compare published asset IDs and SHA-256 digests with `verify-release inventory`.

### Личные проверки, подписки и файлы выпуска

- После прерывания доступен [этап проверки HTTPS](docs/proxies/personal-nodes.md#read-the-check-stage). Поддержан импорт личных списков Shadowsocks из JSON Xray и V2Ray.
- Перед SSH можно [проверить согласованную подписку](docs/gateway/ssh-port.md#verify-the-subscription-before-sending-it-to-the-server) локально. С `--require-all-nodes` сбой любого из двух путей прерывает сеанс до выдачи профиля.
- Ускорены повторные запросы [общих результатов API](docs/development/api-results-performance.md#polling-for-addresses-shared-by-private-jobs). Доступны расчёт стоимости по сервисам, печатный отчёт без адресов и результаты проверок после замены отдельно от исходной квитанции.
- [Установщики для нескольких машин](docs/program/update-mirrors.md#fetch-for-several-computers-in-one-pass) можно скачать за один запуск. Команда `verify-release inventory` сверяет ID опубликованных файлов и SHA-256.

### Shared search results, provider trials and portable recovery

- Find addresses that passed every selected service across 2–8 private jobs in Desktop, the API, `watch-jobs` or Python. Read overlapping country and protocol selections together.
- Compare one fixed sample of 2–5 providers on 2–4 owner-operated services. Each stage needs confirmation. Export anonymized results even after stopping.
- Continue a manual check while a previous system DNS lookup finishes. Avoid a SQLite conflict between API auditing and the first result of a batch.
- Compare saved direct responses across failures, distinguish an IPv6 site failure from an exit change and check which local quota would run out first.
- Import private SIP008 v1 lists, check Mac application rules locally and compare a client's downloaded VPN profile with the last complete transfer.
- Use a separate trusted Windows x64 CLI to recover a signed portable kit before opening a profile. The kit and recovery tool must share a verified publisher.
- Back up, upgrade, restore and verify a Linux AppImage and its profile from a trusted copy without installing Python.

### Общие результаты поиска, сравнение провайдеров и переносимые копии

- В Desktop, API, `watch-jobs` и Python можно получить адреса, прошедшие каждую из 2–8 выбранных личных проверок. Пакетный поиск учитывает пересечение фильтров стран и протоколов.
- Серия по 2–4 своим сервисам сравнивает одни и те же записи 2–5 провайдеров. Каждый этап требует подтверждения. Обезличенную выгрузку можно сохранить и при досрочной остановке.
- Ручная проверка отдаёт незавершённые позиции, пока старый запрос DNS ещё выполняется. Исправлен конфликт SQLite при одновременной записи первого результата и журнала API.
- По сохранённым данным можно сравнить прямые ответы при повторных отказах, отличить сбой сайта от изменения выхода IPv6 и оценить, какой лимит трафика закончится первым.
- Для личных узлов доступен импорт SIP008 v1. На Mac можно проверить правила приложений. Файл подписки с устройства можно сверить с последним полностью отправленным профилем.
- В Windows x64 подписанный переносимый комплект можно восстановить до открытия профиля через отдельный доверенный CLI того же издателя.
- В Linux команды резервирования, обновления, восстановления и сверки AppImage с профилем работают из самой программы без установки Python.

### Signed searches, recovery and older computers

- Use `signed-find` for a local private API search. Review one service retry with the remaining budget or follow recurring failures in `watch-jobs`.
- Choose a protocol or a rare country in large and sparse collections. Read long histories faster with `--stable-only`. Plan for a rolled-back TXT batch with `stage-inputs --retry-parts`.
- Compare a failed private HTTPS service directly from Desktop only after approval. Reopen a recorded result without repeating the request. Verify a selected database restore after an interrupted confirmation.
- Check an approved HTTPS POST locally in ProxyBroker. For one encrypted account, `post-check` requires its own separate approval before sending an empty POST to your test service.
- Choose an optional x86-64-v1 Mihomo core with `vpn --cpu compatible`, including offline delivery and separate service approvals. Limit client verification memory with `--client-cache-mib`.
- Narrow exit protocols with signed regional rules and review completed profile writes. Read a USB modem group's usage and interruptions offline.

### Подписанный поиск, восстановление и старые компьютеры

- Команда `signed-find` работает с личным поиском через локальный API. По сбоям сервисов можно согласовать повтор в пределах остатка бюджета или проследить повторные ошибки в `watch-jobs`.
- Ускорен отбор по протоколу и редкой стране в больших и небольших коллекциях, а также чтение длинной истории через `--stable-only`. Для отката партии TXT можно заранее рассчитать запас через `stage-inputs --retry-parts`.
- В Desktop по явному подтверждению доступна прямая проверка одного своего HTTPS-сервиса. Потерянный результат можно прочитать без повторного запроса. Для уже восстановленной базы доступна сверка с выбранной копией.
- ProxyBroker читает подтверждение ранее выполненного HTTPS POST. Для отдельной записи файлового хранилища команда `post-check` отправляет пустой POST на свой тестовый сервис только после отдельного согласия.
- Команда `vpn --cpu compatible` устанавливает вариант Mihomo для x86-64-v1. Поддержаны офлайн-доставка и отдельное одобрение для служб. Память проверки клиентских файлов ограничивается через `--client-cache-mib`.
- В региональных правилах можно сузить список протоколов выходов и проверить отправки профилей. Журнал группы USB-модемов позволяет разобрать расход и обрывы офлайн.

### Search recovery and private checks

- Preview and resume one private API search with signed limits. Review the original queue, charges and remaining budget after a lost connection.
- Reduce work on overlapping TXT imports, varied API results, long encrypted histories and offline client checks.
- Track recurring private HTTPS failures in Desktop. In the CLI, compare one failed service with a separately approved direct GET. A timeout on one service preserves the other services’ successful observations.
- Import private Xray and V2Ray TCP/TLS JSON lists. Require a verified service response before opening a personal ProxyBroker port. Compare IPv6 echo and site checks across saved runs.
- Restore a chosen database backup by its digest and check schedule changes after an interrupted update.
- Reopen local HAR manifests in Desktop, refresh your own Telegram HTML and approve a temporary Android USB check for a single HTTPS service.

### Восстановление поиска и личные проверки

- В API можно продолжить личный поиск с подписанными лимитами и перед подтверждением проверить остаток очереди, затраты и доступный бюджет.
- Сокращены повторные операции при сборе из пересекающихся TXT, обновлении рейтинга, чтении длинной истории из зашифрованного файла и проверке клиентских комплектов.
- В Desktop видны повторные отказы сервисов. В CLI доступно отдельное сравнение с прямым GET по согласию владельца. При тайм-ауте одного сервиса сохраняются успешные наблюдения остальных.
- Добавлены импорт личных списков Xray и V2Ray в JSON для TCP с TLS, условие проверки сертификата для порта ProxyBroker и сравнение двух сохранённых проверок IPv6.
- Можно выбрать резервную копию по контрольной сумме и увидеть, как изменились расписания после прерванного обновления.
- Desktop открывает наборы собственных HAR по манифесту, обновляет личную страницу Telegram и поддерживает одноразовое подтверждение USB-проверки через Android.

### Search, private queues and desktop clients

- Inspect a saved search with `quick-find --inspect-plan` without restarting it. Compare the same service and queue position across retries in Desktop, `service-evidence`, the jobs API and `watch-jobs`.
- Share lookups and sort work across overlapping local filters. Reuse unchanged job measurements. Decode repeated fields once when loading a new ranking. Keep all access, expiry and file checks.
- Restore a matching private check profile after a restart. Review the current page of marked IP2Proxy results together before pausing eligible exits for an hour. Apply a shared traffic limit to a group of approved Linux USB modem ports.
- Keep signed TCP destination limits when transferring full profiles between Clash and sing-box. Identify official archives for both cores locally. Select ARM64 under Rosetta and move a verified older Intel selection with `vpn --move-from-intel`.
- Keep device name and lifetime drafts during activation checks. Handle concurrent schedule monitoring and edits. Refresh a private Telegram page, compare two consecutive IPv6 checks and preserve the order of local HAR records.
- Save SSH receipts before starting a temporary session and verify its closure after losing the response. Pin the entry file and arguments for trusted ProxyBroker scripts. Optionally require offline build provenance before staging an update from a mirror.

### Поиск, личные очереди и клиентские приложения

- Команда `quick-find --inspect-plan` показывает состояние поиска без перезапуска. В Desktop, `service-evidence`, API заданий и `watch-jobs` видны результаты для каждого сервиса и исходной позиции после паузы.
- При совпадении условий несколько фильтров используют уже отобранные и отсортированные записи. API повторно использует неизменившиеся результаты заданий и быстрее читает рейтинг с повторяющимися полями. Проверки доступа, сроков и файлов сохранены.
- После перезапуска можно загрузить подходящий профиль личной проверки. Все подходящие выходы на странице IP2Proxy можно приостановить на час после сверки. Группа согласованных портов USB-модемов в Linux может использовать общий лимит трафика.
- Перенос полных профилей между Clash и sing-box сохраняет ограничения TCP-портов. Добавлено локальное распознавание официальных архивов обоих ядер. Под Rosetta выбирается ARM64. Для перехода с проверенной версии Intel есть `vpn --move-from-intel`.
- При проверке активации сохраняются черновики имени и срока. Исправлен конфликт фонового опроса с изменением расписания. Доступны обновление личной страницы Telegram, сравнение двух последовательных проверок IPv6 и сохранение порядка записей HAR.
- Журнал SSH позволяет проверить завершение временного сеанса после потери ответа. Для своего скрипта ProxyBroker можно закрепить основной файл и аргументы. Перед подготовкой обновления с зеркала можно потребовать офлайн-проверку происхождения сборки.

### Private checks, faster result reads and VPN profiles

- Compare recent HTTPS checks in Desktop, `watch-jobs --snapshot-digest` or one API request for up to 20 private jobs. Reuse unchanged sections of a verified ranking. Retry repaired companion files without republishing.
- Resume an interrupted site and IPv6 echo check, a search with signed regional limits, or review of previous Webshare requests. Preview a stopped database with `doctor --migration-plan` and try the migration on a private copy. Concurrent application starts wait for one migration.
- Enable IPv6 TCP for an approved personal HTTPS exit after both address families are confirmed as IPv6 in the same check. Keep UDP blocked except for intercepted DNS. Review the matching platform profile with `--confirm-ipv6`. Live routing was tested in isolated Linux.
- Check download hashes offline, compare active client files, pin a profile with sing-box and review previously exported personal profiles. Inspect a manual Android USB forward, active Linux modems and saved HTTPS receipts. Replay a complete private HAR test series offline.
- Show installed tunnel controls for one Desktop session through a native confirmation. Opening the panel does not start a service. Updated command completions and the standalone gallery module list.

### Личные проверки, чтение результатов и профили VPN

- В Desktop, `watch-jobs --snapshot-digest` и API можно сравнить историю отказов HTTPS. В одном запросе API доступны до 20 личных заданий. Чтение повторно использует неизменившиеся части проверенной публикации и замечает восстановление повреждённых файлов.
- После перерыва можно продолжить проверку сайта и IPv6-эха, поиск с подписанными лимитами и просмотр заявок Webshare. Команда `doctor --migration-plan` показывает изменения схемы и позволяет проверить обновление на копии. При одновременном запуске процессов база обновляется один раз.
- Для личного HTTPS-прокси можно явно включить TCP по IPv6 после подтверждения IPv6 у цели и выхода за одну проверку. При подготовке профиля укажите `--confirm-ipv6`. За исключением перехваченных запросов DNS, UDP остаётся заблокированным. Маршрутизация проверена в изолированной Linux.
- Добавлены офлайн-сверка сумм выпусков, проверка клиентских файлов и закрепление версии sing-box. Можно перепроверить выданный профиль, подключение Android по USB и отчёты телефона, наблюдать за USB-модемами Linux и повторить серию собственных HAR без сети.
- Установленный туннель можно открыть из настроек VPN на время сеанса Desktop с подтверждением в системном окне. Открытие не запускает службу. Исправлены подсказки для новых команд и состав автономной галереи.

### Recovery, monitoring and client setup

- Inspect a TXT upload offline with `stage-inputs --status`. Watch several forecasts with `watch-jobs --eta`. Inspect service interruptions with `GET /v1/jobs/{id}?recovery=true`.
- Choose stable saved addresses and export encrypted Android pools in Desktop. Check SOCKS5 to a running approved server in an isolated Linux guest. Track group failures and forecast shared traffic from readings.
- `geo status --json` now reports the chosen directory and returns country and provider objects. Update consumers that parsed the old text values.

### Восстановление, наблюдение и настройка клиентов

- Для загрузки TXT доступна локальная сверка `stage-inputs --status`. Несколько прогнозов собирает `watch-jobs --eta`. Состояние сервисов после перерыва показывает `GET /v1/jobs/{id}?recovery=true`.
- В Desktop доступны стабильные адреса и защищённый экспорт пула Android. В изолированной Linux можно проверить SOCKS5 через свой работающий сервер. История групп показывает отказы и восстановления, а показания провайдера позволяют оценить срок исчерпания общего трафика.
- В `geo status --json` исправлена папка данных. Страна и провайдер теперь представлены объектами. Строковый разбор прежних значений потребуется обновить.

### Stable matches, device timers and private files

- Require a stable history in private HTTP and CLI searches. Load verified API snapshots faster when publications change.
- Connect one static Webshare Dedicated plan separately, compare consecutive provider readings and compare saved HTTPS reports offline.
- Create a temporary ten-minute recheck timer for a device link. Transfer an encrypted Android pool file by CLI. Verify an encrypted workspace transfer after restoration.

### Стабильные результаты, таймеры устройств и личные файлы

- Для поиска по личным коллекциям в API и CLI доступен фильтр стабильности. При смене публикации снимок API загружается быстрее.
- Можно отдельно подключить статический тариф Webshare Dedicated, сверить последовательные показания провайдера и сравнить сохранённые отчёты HTTPS.
- Для действующей ссылки доступен временный таймер повторных проверок с интервалом десять минут. В CLI можно подготовить зашифрованный пул для Android и отдельно проверить восстановление рабочей папки.

### Moving a workspace and resuming interrupted work

- Copy saved views and staged TXT parts with the database. Desktop now shows the verified backup path and checksum. A normal import audit record no longer blocks backups.
- Estimate reading time and the remaining byte allowance separately from check progress. Follow individual services across pauses and restarts.
- Check device expiry against confirmed schedules, verify the closure of a temporary SSH session and resume partial signed catalog downloads on the same mirror.

### Перенос рабочих данных и продолжение после сбоя

- С базой переносятся сохранённые представления и подготовленные TXT. В Desktop видны путь и контрольная сумма проверенной резервной копии. Запись об отказе принимать пароли при импорте больше не мешает создавать копии.
- Для чтения TXT есть отдельный прогноз и расчёт нехватки байтов. В истории задания видно восстановление каждой цели после перерыва.
- Время плановых проверок можно сравнить со сроками устройства. После обрыва SSH можно проверить остановку временного сервера. Незавершённые файлы подписанного каталога можно дозагрузить с прежнего зеркала.

### Personal clients and saved job access

- Export split routes for one approved node from pinned subscriptions or mixed inputs. Recheck all selected destinations before saving its credential.
- Apply collection and pool permissions consistently to job pages, events, results and actions. Reuse a saved Workbench or ProxyBroker JSON page to narrow an offline selection.
- Compare counts of original private records after an interrupted update. Verify an uncertain branch update in the private GitHub workflow without repeating the write.

### Личные клиенты и доступ к заданиям

- Для одного узла из закреплённой подписки или смешанного списка можно сохранить раздельные маршруты после проверки всех выбранных адресатов.
- В списке заданий, событиях, результатах и командах действуют одинаковые права на коллекции и пулы. Сохранённая страница JSON из Workbench или ProxyBroker позволяет сузить выборку без новых запросов.
- После прерванного обновления можно сверить количество сохранившихся личных записей. При потере ответа GitHub результат обновления закрытой ветки сверяется без повторной записи.

### Private TXT uploads and saved work

- `stage-inputs` splits one or more private TXT lists, validates every part offline and resumes uploads to the local API. A lost reply can recover the original import ID.
- After an interrupted check the first new result is saved promptly. Pausing and resuming skip redundant writes. Repeated job reads reuse selected event positions. Short queues in a saved search share a database read.
- Restore one schedule from an encrypted file, recover a partial Oxylabs download, review how a signed update affects active subscriptions, or check a Windows application rule with one child process.

### Загрузка личных TXT и продолжение работы

- `stage-inputs` делит один или несколько TXT на части, проверяет их локально и продолжает загрузку через локальный API. После потери ответа можно получить прежний ID импорта.
- После перерыва первый новый результат сохраняется сразу. Пауза и продолжение пропускают лишние записи в базу. Повторное чтение использует сохранённые позиции событий. Поиск по коротким очередям читает данные группами.
- Можно восстановить отдельное расписание из зашифрованного файла, дозагрузить список Oxylabs, посмотреть последствия обновления для подписок и проверить правило Windows на одном дочернем процессе.

### Job progress and device recovery

- Read saved bytes and remaining rows for staged lists through the API and `watch-jobs`. Identical concurrent batch searches can share a snapshot after access checks.
- Resume cancelled installer and core downloads after reviewing the mirror order again. Test each protocol before reissuing multiple client profiles. Approve regional subscription updates for selected links.
- Reconnect an Android USB session with a fresh password, pair a signed macOS helper with Desktop, or retry a stopped Windows service while keeping its guard active. Restore tray commands after a successful system proxy rollback.

### Ход проверки и восстановление на устройствах

- В API и `watch-jobs` видны сохранённые байты и остаток строк в подготовленных списках. После проверки доступа одинаковые параллельные запросы по группам могут читать общий снимок.
- Загрузку установщика и ядра можно продолжить после повторного согласования зеркал. Перед перевыпуском профилей доступна проверка каждого протокола. Подписанные обновления региональных правил включаются для выбранных ссылок.
- После перерыва на Android можно открыть новый USB-сеанс с новым паролем. В macOS доступна привязка подписанного помощника к Desktop, в Windows — повторный запуск остановившейся службы с действующей защитой. После успешного восстановления системного прокси команды трея снова доступны.

### Private collection searches and connectivity

- Compare up to eight sets of filters in Desktop, `quick-find --cached-batch` or `POST /v1/collections/{id}/matches/batch`. Each request uses a single read of saved results. Local file imports can resume at the next committed line after a crash.
- Save a personal selection, preview a recheck of stale entries, pause a private queue on a service interruption and continue with the remaining budget.
- Prepare Webshare replacement proposals on a local schedule. Review each replacement before submission.
- Import the new device invitation in sing-box for Android. The owner can see when the client last updated its profile. On Linux, restore a protected gateway after a network change and pause it at home.

### Поиск по коллекциям и восстановление связи

- Сравните до восьми наборов фильтров в Desktop, `quick-find --cached-batch` или `POST /v1/collections/{id}/matches/batch`. Каждая группа использует один и тот же снимок результатов. После аварийного выхода разбор локального файла продолжается со следующей строки.
- Сохраните выборку из личного списка, проверьте устаревшие записи и продолжите прерванное задание с прежним остатком бюджета.
- Настройте расписание локального отбора предложений Webshare. Каждая замена требует подтверждения.
- Передайте приглашение в sing-box для Android и проверьте время последнего обновления у владельца. В Linux шлюз может восстановиться после смены сети и приостановиться дома.

### Search, providers and recovery

- Resume staged text files at the last committed line after interruption. Preserve the byte budget and check the complete file identity. Concurrent private collection requests can share a scan when filters and access match.
- In Desktop, compare two Workbench HAR files, diagnose a period, filter IPv6 history, merge a ZeroOmega backup and look up interrupted Webshare operations. Confirm an estimate separately from the replacement.
- Filter repeated result pages by latency or stability without rebuilding the same selection. Compare saved service failures by path, view separate IPv6 site and exit results, and locate the slowest phases in two HAR files.
- Recover a completed named node check without repeating its probes. Python consumers can acknowledge a result after processing it. The provider calendar can retry failed scheduled reads.
- Compare interrupted updates with an encrypted backup. Keep a portable Windows profile closed during an incomplete installation. Retain the recovery journal if another application changes the system proxy.
- Review multiple exact domain pairs before exporting direct routes, and compare VPN trust decisions over time. In the Android client, a lost mobile connection ends a USB session.

### Поиск, провайдеры и восстановление

- После обрыва разбор подготовленного TXT продолжается с последней записанной границы строки. Бюджет сохраняется, приложение сверяет содержимое всего файла. Параллельные запросы к личной коллекции могут использовать общий проход при одинаковых фильтрах и доступе.
- В Desktop можно сравнить два HAR из Workbench, провести диагностику за период, отобрать адреса по истории IPv6, дополнить копию ZeroOmega и найти прерванные операции Webshare. Подтверждение расчёта и замены разделено.
- Ускорена повторная выдача страниц с фильтрами задержки и стабильности. История различает отказы на разных маршрутах. Можно раздельно проверить IPv6 сайта и выхода и сравнить время отдельных этапов запроса в двух файлах HAR.
- Завершённую проверку личных узлов можно снова открыть без повторных проб. Клиент Python умеет подтверждать обработку результата. В календаре провайдеров можно повторить неудачные плановые запросы.
- После обрыва обновления можно сверить данные с зашифрованной копией. Переносимая сборка Windows откажется открывать неполную установку. Если изменились системные настройки прокси, журнал восстановления сохраняется.
- В правила DIRECT можно добавить несколько доменов с вариантами `www`. В отчёте VPN видны изменения допуска. На Android потеря мобильной сети завершает сеанс по USB.

</details>

## [3.2.0] — 2026-12-18

### Proxy Workbench 3.2.0

[Выпуск 3.2.0](https://github.com/DavidVoitenko/proxy-workbench/releases/tag/v3.2.0) содержит тот же код, что и [предварительный выпуск](https://github.com/DavidVoitenko/proxy-workbench/releases/tag/preview-3.2.0). Перед установкой сохраните резервную копию данных. Часть проверок Windows и Linux завершилась с ошибками. Сборка для Mac с Intel не запустилась и в выпуск не вошла.

- **Mac с чипом M (Apple Silicon)** · [DMG](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.2.0/proxy-workbench-3.2.0-macos-arm64.dmg) · [ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.2.0/proxy-workbench-3.2.0-macos-arm64.zip)
- **Windows x64** · [Установщик](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.2.0/proxy-workbench-3.2.0-windows-x64-setup.exe) · [Переносимый ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.2.0/proxy-workbench-3.2.0-windows-x64-portable.zip)
- [Python wheel](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.2.0/proxy_workbench-3.2.0-py3-none-any.whl) · [Полный архив исходников](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.2.0/proxy-workbench-3.2.0-source.tar.gz) · [SHA256SUMS](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.2.0/SHA256SUMS)
- Результаты поступают во время сбора. После паузы можно продолжить проверку личного списка, а API отбирает стабильные адреса по сохранённой истории.
- Добавлены импорт и обновление личных списков провайдеров, группы, бюджеты и диагностика отказов с сопоставлением DNS и HTTPS.
- В [реестре выпуска](https://github.com/DavidVoitenko/proxy-workbench/blob/v3.2.0/docs/confirmed-3.2.0.ru.md) перечислены все 122 подтверждённых требования. Для каждого указаны условия проверки. Отдельный VPN-клиент Android собирается из `native/android-vpn` в архиве исходников.
- Установщики для Windows и macOS без подписи издателя. Сверьте SHA-256 перед запуском. [Руководство](https://github.com/DavidVoitenko/proxy-workbench/blob/v3.2.0/docs/manual.ru.md) · [Проверка загрузки](https://github.com/DavidVoitenko/proxy-workbench/blob/v3.2.0/docs/download-warnings.md).

### Release highlights

[Release 3.2.0](https://github.com/DavidVoitenko/proxy-workbench/releases/tag/v3.2.0) uses the same code as the [prerelease](https://github.com/DavidVoitenko/proxy-workbench/releases/tag/preview-3.2.0). Back up your workspace before installing. Some Windows and Linux checks failed. The Intel Mac app failed to start and is omitted. The [release inventory](https://github.com/DavidVoitenko/proxy-workbench/blob/v3.2.0/docs/confirmed-3.2.0.ru.md) lists all 122 accepted items across the three project roadmaps. Native VPN applications require separate builds from the source archive. Windows and macOS installers have no publisher signature. Check SHA-256 before opening a file. [User guide](https://github.com/DavidVoitenko/proxy-workbench/blob/v3.2.0/docs/manual.en.md) · [Download warnings](https://github.com/DavidVoitenko/proxy-workbench/blob/v3.2.0/docs/download-warnings.md#if-your-system-warns-about-a-download).

- **Mac with an M-series chip (Apple Silicon)** · [DMG](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.2.0/proxy-workbench-3.2.0-macos-arm64.dmg) · [ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.2.0/proxy-workbench-3.2.0-macos-arm64.zip)
- **Windows x64** · [Installer](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.2.0/proxy-workbench-3.2.0-windows-x64-setup.exe) · [Portable ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.2.0/proxy-workbench-3.2.0-windows-x64-portable.zip)
- [Python wheel](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.2.0/proxy_workbench-3.2.0-py3-none-any.whl) · [Full source archive](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.2.0/proxy-workbench-3.2.0-source.tar.gz) · [SHA256SUMS](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.2.0/SHA256SUMS)
- Read IPRoyal Residential sub-users by API token, including pagination, traffic eligibility and separate approval for changed access. Datacenter file import remains available.
- Resume a private node check at the next unconfirmed service. Compare saved DNS and HTTPS evidence and export IPv6 results confirmed across two runs.
- Reduce work for latency-filtered collection reads and group queries with a shortfall. Support filtering by a previously measured HTTP judge level.
- Compare regional mirror plans and prepare signed components together in Desktop. Choose applications for one Android VPN session.
- Resume a streaming check without fetching fully saved feeds again after an interrupted close. Preview check schedules without creating jobs and read combined search results directly in Python.
- Check up to eight owned services with a mix of personal node files and subscriptions. Open one approved SSH profile from a finished group.
- Compare stored DNS and HTTPS results in Desktop and replay an approved HAR response offline in the CLI.
- Recheck signed instructions before printing an invitation. Repeat the IPv4 check on one phone link and save the results locally.
- Fix Android VPN startup when the default network callback reports Workbench's own tunnel. The service follows the physical network selected for the excluded app and keeps traffic paused without an eligible link.
- Reuse checked collection entries during streaming intake. Speed up rare-country searches and repeated pages of historical results.
- Save progress across CLI restarts for private node checks. Watch combined matches asynchronously and read annotated ProxyBroker reports.
- Reuse verified assets after interrupted downloads. Check different client upgrades for individual recipients.
- Download an approved HAR response from Desktop and filter private proxies using two completed IPv4 and IPv6 checks of the same site.
- Show the first results earlier during streamed intake and reduce repeated cursor reads. Speed up overlapping search quotas and rare-country lookups with local GeoIP.
- Recover a dropped IPRoyal Residential page when the server proves the earlier pages match. Retry selected SSH connection timeouts before GET.
- Check all original services before exporting a private Android pool. Compare interrupted transfers with stored DNS evidence and replay one approved entry in an offline HAR series.
- Review a signed region, local DNS binding and mirrors together before changing a mirror list.
- Filter published results by confirmed history with `stable_only=true`. Reduce unnecessary decoding in collection searches and speed up the first read after a long gap in a running job.
- Read due provider lists in parallel. Compare two cumulative traffic readings for each personal login. Reuse the latest ProxyBroker results by address.
- Resume named node checks in Desktop. Review the original exits of a device subscription and see when their oldest check expires.
- Read a CSV header from a local client. Preserve Mac architecture coverage across cask upgrades. Allow a reviewed Linux modem port to pause briefly and resume only on the original connection.
- Parse large line-oriented HTTP feeds in linear time and roll back failed database writes. Stream stable selections through the top and random endpoints. Share verified work across overlapping searches.
- Import an owner-selected Oxylabs Enterprise list and recover your own Telegram exports locally. Check which service and proxy pairs still lack results after an outage.
- Review recovery before restoring system proxy settings and restart an interrupted Windows service without disabling the network guard.
- Add an Android handoff for Hiddify and verify manual updates in Hiddify and FlClash.
- Stage credential-free lists for a streamed local API run on POSIX. Resume a typed union watch after restarting the Python client. Reduce first-page cost for stable results.
- Save unfinished private checks after losing the connection. Export two matching IPv4 and IPv6 runs from an encrypted file. Recheck a saved batch trust decision.
- Distinguish activation from browser verification and subsequent client requests. Clean up Android USB forwards after a client crash. Check local macOS app routing before using it.
- Recheck a complete installer left by an interrupted mirror download and validate current settings before copying.

## [3.2.0b7] Preview

Install the preview in a separate Python 3.11+ environment with a new data directory. This preview includes a wheel and a portable source ZIP. Native VPN clients are separate source projects.

- Filter large saved result sets more quickly when many measurements share the same latency. Resume interrupted Proxy-Cheap and Proxy-Seller responses when the provider supports validated ranges.
- Import personal sing-box outbound lists, compare approved HAR exchanges in Desktop and combine checked MTProto and SOCKS5 entries in a private Telegram page.
- Reissue device bundles with each client's selection intact. Switch servers in the Android VPN source client while retaining the existing TUN.
- Review signed regional mirror recommendations. Build private wheels with independent public keys for Desktop updates and asset catalogs.

### Integrated changes since 3.2.0b2

- Check an authorized HTTP proxy through a private HTTPS proxy for a single service, with an optional authenticated local port and no direct fallback.
- Speed up latency ranking with late ties, reuse saved ProxyBroker JSON reports as filters, verify all local backups and check a subset of downloaded packages offline.
- Add individual client selections, mixed Android exports from Desktop, editing the saved Android pool and named IKEv2 connections on Mac.
- Review a signed country update and follow several recorded Webshare requests in Desktop.
- Speed up private job ranking, merging distinct matches and restoring a partially filled check queue. Show missing checks by service in Desktop and in the batch report.
- Export a checked mix of private files and pinned subscriptions to Android and check each imported server before starting the VPN.
- Select a verified backup strictly before a UTC time, preview regional settings by country and optionally download Desktop and signed assets in parallel.
- Compare approved reference hashes and read quarantine details in Desktop.
- Request compact group results in `watch-jobs`, review one approved HTTP exchange offline and report the quarantine deadline for a changed certificate or body.
- Restore a database from a read-only workspace and validate saved installer bytes before resuming.
- Add signed invitation guides, compare consecutive port checks and review unsupported URI rows individually.
- Pause Android VPN traffic on non-cellular networks by request and wait for stable readings after repeated Wi-Fi changes on Linux.
- Prepare the installer, Mihomo core and signed data in one approved download. Restore the last verified database backup into a new folder when a newer copy is unusable.
- Return distinct matches with per-job minima in the local API. Show service pauses separately from unfinished checks and review several recorded Webshare replacements together.
- Check combined private files and subscriptions in Desktop, compare active device versions, export Telegram QR codes and repeat one approved GET through a second group.
- Start several reviewed USB modem ports together on Linux and require a signed release to cover all selected countries.
- Import two authorized Scrapoxy lists in one review and assign both login-based and password-free upstreams to authenticated clients on the same local port.
- Require a minimum number of distinct results per job, cap memory for latency ranking and repeat selected IPv6 measurements in Desktop.
- Combine personal node files and HTTPS subscriptions, host from a saved SSH profile and check one Android USB connection with a temporary forward.
- Compare active subscription requirements with `vpn-compat`, export both Telegram link types together and verify downloads using a separate checksum list.
- Validate saved Mihomo download prefixes and keep mirror-specific validators separate.
- Wait for distinct matches across jobs, rank the fastest eligible copies and append large resumed queues directly in SQLite.
- Resume interrupted Decodo reads from an encrypted checkpoint when the provider supports byte ranges. Compare approved JSON recordings and confirm service recovery from Desktop.
- Reissue several private device bundles together, check USB modem bindings and handle network changes in the Android and Mac VPN clients.
- Compare follow-up vendor reports across the release files offline.
- Confirm recovery after a shared service failure with one separately approved direct status check on the latest matching job.
- Reserve each client port until startup. Let Linux load verified TLS files through procfs on minimal systems and deliver an HTTP refusal for a rejected small JSON request.
- Diagnose failures for each service and retry selected IPv6 measurements. Read saved wait limits offline, filter by earlier ProxyBroker reports and decode fewer results for small private searches.
- Check which HTTPS ports received requests and which DNS subscriptions still need a refresh. Verify device files offline and retry interrupted TCP setup for approved SSH profiles.
- Reuse verified components across signed data releases. Create a new backup of current data if the previous recovery file disappeared during an update.
- Host one approved HTTPS service over temporary Hysteria 2 and Shadowsocks 2022 inputs on a personal Linux server through SSH. Review the host key and release archive, then open the private subscription or scan the QR locally.
- Resume a group wait with its original budget and select approved addresses sooner in large queues. Keep the local port reserved through core validation.
- Check multiple private subscriptions in Desktop, verify several bundles with a running local core and recover DNS receipts and interrupted phone reports.
- Review trust and saved owner HAR journals in Desktop. Retry provider verification without repeating an update. Recover an interrupted database handoff and verify the full saved release proof before applying new package catalogs.
- Wait for enough current results in every selected job at once. Concurrent initial group reads can share the same scan. Deadline filtering can skip unnecessary lookups.
- Check up to four private HTTPS subscriptions with individual pins, export selected IPv6 matches from Desktop, recheck MTProto responses before export and accept redirected lists in the ProxyBroker adapter.
- Test one approved service from your own Android phone over USB. The Android client requires a foreground session, mobile data and a temporary password. Verify the forwarded port and run a single HTTPS check from the CLI.
- Apply or restore signed data sets in Desktop, assign measured DNS to multiple local clients and verify large private collections after an update.
- Compare explicitly approved test JSON journals and prepare a private antivirus vendor report for manual review.
- On Linux, bind a temporary authenticated port to each selected active USB modem for checking an approved HTTPS service. A lost binding stops that port.
- Read a single scoped snapshot across private search jobs through the API or CLI. Reuse an unchanged group tag and limit results per job. Speed up dense collections of saved measurements.
- Choose the service for a direct HTTPS comparison. Preview monthly SSH costs in Desktop and keep an optional diagnostic HAR journal for authorized requests.
- Restore saved client assignments after importing replacement passwords. Verify the original account and entries when retrying encrypted provider lists.
- Export selected nodes from several files and track delivery of an approved DNS revision. Update a signed domain filter alongside sources, check profiles and GeoIP. Verify original profile contents and collection membership after installation.
- Follow several authorized searches in one CLI process with shared budgets and per-job snapshots. Skip unambiguous failures and over-limit timings earlier when selecting saved matches.
- Check several local node files from Desktop. Compare HTTPS outcomes separately for each service and inspect credential changes before a provider update.
- Review saved SSH progress offline, check several device bundles together, compare saved HAR series and filter completed IPv6 checks by site or exit.
- Reuse unchanged credential encodings during encrypted manual checks while preserving each synchronized save.
- Filter active private search results by remaining validity before applying the result count. Concurrent identical reads can share one scan. Each caller's key and access are checked again.
- Compare HTTPS failures against a saved control in Desktop and the CLI. Load only the needed personal account histories when resuming manual checks.
- Merge several local node files with duplicate detection. Monitor profile sends for selected devices in one operation. Resume delivery of a phone check report from its original tab.
- Restore a Decodo refresh from the encrypted file and review Proxy-Seller credential changes before replacing access.
- Review monthly VPS estimates before SSH checks, select a signed domain blocklist and recover interrupted package catalog updates.
- Resume a combined search without reopening pending lists when saved measurements still meet its goal. Skip decoding clearly slow results when a private job has a latency limit.
- Recheck saved Scrapoxy clients before reopening their port. Resume Webshare downloads after a rejected ETag. Check up to four IPv6 rows concurrently under one rate limit.
- Import approved Clash YAML lists and match private Telegram SOCKS5 links to saved checks. Require all selected clients to accept an offline bundle and watch delivery of a changed subscription.
- Review the proxy and the service-reported IP for one approved session. Pause the observed proxy for that service without sending another GET.
- Check complete sets of signed release files by platform. Reuse a verified GeoIP generation for unchanged Desktop lookups on POSIX.
- Rank short lists from active private searches with fewer record reads. Concurrent clients can share one ranking. Resume a wait for fresh matches without resetting its deadline.
- Reopen one reviewed node, resume SSH batches with completed failures intact and export completed IPv6 pairs offline. Import private Telegram links from a file.
- Allow a separate approved group for a signed read of your own page after a local connection failure before CONNECT. Require disjoint selections and respect service pauses.
- Wait for a new Linux tunnel recovery and firewall snapshot, restore a signed portable Windows kit to a new directory and block GeoIP reads during an incomplete signed restore.
- Export a reviewed Trojan/TLS pool for the separate Android client. Recheck every selected node and request explicit approval to transfer credentials for device-wide use. An optional test APK uses an isolated package ID and a disposable signer.
- Require verified service certificates when reading private ProxyBroker results. Report nested TLS certificate errors separately from connection failures.
- Check an IPv6 site and a separate echo in Desktop, reconcile an individual Webshare replacement from its saved history and test Mac application routes with system curl or nc.
- Restore Linux TUN after an address change even when a route omits its preferred source. Ignore temporary IPv6 churn.
- Check up to eight owned HTTPS names through one personal node. Review each route, require a pass for all services before opening the client port, and export multiple /32 routes with the same checks.
- Bound saved searches for rare countries with a SQLite index. Separate IPv6 reachability of an approved site from an independent exit measurement and flag repeated interruptions at the same transfer size.
- Recheck individual accounts on the shared migration port. Recover a single Webshare replacement after a lost reply. Verify the current USB modem path in Linux before trusting a metered port.
- Publish private snapshots with a same-host Gitea Actions runner, approve a measured DNS revision for a group of local subscriptions and verify the profiles Hiddify actually imports.
- Count wire bytes in signed HARs. Allow a release download from an approved HTTPS mirror into a separate cache for another computer.
- Moderate community profile pull requests on Gitea and import approved Git revisions from Desktop. Recheck the commit and the destination before saving an update.
- Support private Shadowsocks AEAD, Hysteria 2 and TUIC v5 nodes for a reviewed HTTPS service. Import a verified subscription in Clash on Linux without including its secret in the display name. Deliver measured regional DNS to sing-box.
- Index published results incrementally for detail and observation requests. Retain the earliest match for each identifier and check collection access per request.
- Detect DHCP source changes with the same gateway and retry failed provider verification reads within the original polling budget.
- Use owner-approved HTTPS mirrors for signed assets, select measured types from saved ProxyBroker results and compare signed text fixtures in Chrome DevTools.
- Use one pinned PAC and mutual Kerberos for an authenticated HTTPS CONNECT gateway. Linux CLI supports MIT GSSAPI. Direct exceptions still require exact confirmation.
- Keep an approved metered port on its mobile connection. Check the active access point before and after a Wi-Fi reading and recover on roaming within the same SSID. Resume Linux TUN after sleep even if both system clocks advanced together and keep the guard active when a route read fails.
- Apply private ProxyBroker response limits and status codes. Allow bounded TCP retries on a missing route before any application bytes. Keep the port closed to new requests after a quality stop.
- Read a pinned local IP2Proxy PX10 file for measured exits. Reuse its compact range index only after rechecking the file digest.
- Support private AppImage storage and shutdown on FAT32 in Linux. Bind Mac client exports to approved child processes. Reject conflicting mirror response lengths and unexpected Homebrew application targets.
- Run the pinned self-hosted Firecrawl and Crawl4AI HTTP APIs from change-monitor. Retrieve each approved page through a single personal gateway and update history only after successful cleanup.
- Export authenticated local client ports for Mihomo and sing-box. Preserve ProxyBroker 0.3.2 output on request. Refresh tray actions when the interface becomes available and ignore expired or overridden IP risk signals.
- Keep operator environment variables out of Proxmox container operations. Stop the Home Assistant panel cleanly during a Supervisor upgrade and preserve its settings.
- Build a separate universal macOS IKEv2 client using Apple Personal VPN. Inspect its bundle with `host-vpn personal`. Connecting requires Apple provisioning and user confirmation.
- Let a private search wait for changed matches over HTTP and in watch-jobs. Compare service failures and recovery with timed controls. Choose an IPv6 destination from a reviewed domain lookup.
- Bind separate personal accounts to clients on a shared protected port, export local HTTP ports as CSV and record a bounded diagnostic HAR for an approved test page.
- Continue checks of a pinned subscription, verify an exchange through a running Linux core and apply a measured regional DNS revision to a local subscription.
- Add an optional two-stage SignPath workflow for Windows release builds.
- Start checks while approved sources are still loading in the full Desktop form. Repeat the same run to recover completed work. Print changing private matches with `watch-jobs --matches` and resume a personal TLS node check with a short-lived receipt.
- Save a Scrapoxy group in the encrypted file, recover interrupted Decodo refreshes, check multiple SSH profiles and show signed UDP responses or explicit relay refusals in Desktop.
- Install a signed catalog’s pinned Mihomo core from Desktop, request mutual Windows Kerberos authentication and recover one interrupted invitation download.
- When VirusTotal review is enabled, verify every release package and its attestation before attaching any of the reviewed files. No publication is triggered by this change.
- Support conditional private job reads while rechecking access and expiration. Read small selections from large endpoint-keyed queues without sorting the entire queue when the initial range suffices.
- Connect live signed release notices to download, native verification and the backup dialog. Offer a reversible Mac application exchange and a confirmed restart on supported builds.
- Check multiple saved SSH services, show IPv4 and IPv6 path failures in Desktop, verify Webshare replacements after a lost reply and filter previous protocol evidence in existing ProxyBroker scripts.
- Support mutual Kerberos verification, diagnostic headers for approved signed requests, checked Linux server versions, resumable signed core mirrors and a regional sing-box profile refresh.
- Prepare a time-limited GitHub Actions workflow for approved, checked personal HTTP and SOCKS5 addresses in a dedicated private repository. Delivery requires a separate installation. The local generator never uploads files.
- Recover a Webshare queue after a lost response and retry interrupted verification reads. Preserve service cooldowns after storage faults and make repeated Proxmox recovery requests identifiable.
- Pause Linux VPN recovery at a captive portal, recover a lost subscription response once and stop waiting for stalled device activation.
- Restore a portable AppImage and profile into a separate directory, recover signed asset history and keep local profile edits during gallery synchronization.
- Stop pending personal DNS and TCP setup on a service pause, preserve completed replies and defer country lookups on broad match requests. Select accounts by exit history and compare the two proxy IP families in saved checks.
- Offer an HTTPS check on SSH connect. Wait for stable network readings before resuming a trusted Wi-Fi exit. Identify local clients on macOS, diagnose Windows application rules and include previous measurements in an offline VPN review.
- Keep shared local ProxyBroker arguments and transfer a private group snapshot as a standalone Git bundle.
- Reduce the cost of short match queries on sparsely published collections. Try the other IP family once when a personal proxy has no route before TCP connects.
- Keep a reviewed Scrapoxy account on a fixed password-protected port. Let a page monitor retain its port and remaining budget across two approved networks.
- Download a personal split TUN file in Desktop and export Telegram SOCKS5 links and QR codes from the encrypted file with separate consent for plaintext credentials.
- Check local Mihomo and sing-box clients on Linux. Recheck Windows service routes after sleep, verify signed Windows setup before an optional restart and move portable settings between signed Windows ZIPs.
- Resume a signed source, check and GeoIP update using approved mirrors.
- Add opt-in checks for the current network IP and measured public exits. Temporarily exclude a measured exit in the local gateway and group ports when the provider flags both proxy activity and possible compromise.
- Reuse the last broad throughput selection across API pages while all filter boundaries and permissions still match. Identify the affected service in a saved multi-target check even without a direct comparison for that service.
- Check authenticated HTTPS proxy compatibility with local Mihomo and sing-box. Export personal entries with both exit and destination IPv6 evidence. Change or restore corporate PAC settings and configure stable home IP observations in Desktop.
- Update a Linux AppImage in a new directory, resume a private Git archive, compare verified HAR fields and record a bounded series of changedetection.io snapshots on Linux.
- Admit filtered checks in bounded batches under one transaction and reduce first-page work for broad API queries. Distinguish a saved DNS failure from a connection outage in Desktop and the CLI.
- Recover a dedicated Linux home gateway on the same verified uplink. Verify the entire activated subscription before enabling copy, download or app handoff. Test both HTTP and SOCKS5 for each selected local client.
- Import and archive multiple signed profiles in Desktop. Review a saved Webshare queue and approve one replacement at a time. Recover an interrupted regional DNS update on Windows.
- Export a ZeroOmega backup from the running personal gateway. Save private Git snapshots of approved local ports and set TCP queue options for ProxyBroker.
- Carry the remaining device budget across approved network changes for Playwright MCP and Browser Use. Add Windows launch support for these two checks. Native Windows behavior remains unverified.
- Add an experimental demand-start Windows TUN service for one administrator-installed personal profile, a CLI digest review and Desktop controls. Windows routing and driver operation remain unverified. The private kit now requires separate consent for persistent WFP rules. Local recovery can be necessary even after a reboot. Enforcement on Windows remains unverified.
- Keep completed checks when the personal TLS core stops. Reconnect saved SSH accounts after confirmed cleanup. Review route changes, failures and recorded pauses from private session receipts offline.
- Retry a failed Windows core with a rolling limit. Compare a profile against Windows IP Helper data and prepare an optional PF anchor for an installed Mac helper. The Mac filter requires separate activation and does not clear active PF states.
- Speed up filtered API pages and saved private matches. Extend ProxyBroker queue reports and attach a trusted legacy script to an existing personal port inside Desktop.
- Retry an interrupted device activation once in the original tab. Measure a signed DNS revision before applying it to Desktop and Mihomo. Distinguish a DNS failure from connection loss in saved history.
- Pause missing Scrapoxy accounts, queue Webshare replacements for individual approval and wait for stable home IP observations. Restore a corporate PAC and resume an interrupted Mac backup restore.
- Install a selection of signed check profiles together, transfer reviewed package catalogs offline and exercise an isolated pipx installation in Chrome.
- Speed up private API matches after collection changes. Stream approved records to multiple queue consumers and show the latest delivery in a private owner session.
- Check Browser Use on an approved page and run a temporary dual-stack peer-family endpoint. Verify the installed Mihomo core before pinning an activated device profile.
- Download signed mirror updates from Desktop, transfer approved regional DNS settings and preserve the previous LXC digest across interrupted rollbacks. Recover the Windows tray icon after exhausted timers.
- Recover a running Linux TUN after an uplink change with separate administrator approval. Show private TLS checks in Results and continue the uncompleted rows of a cancelled batch after review.
- Compare direct-check intervals in Desktop and review saved DNS answers against owner references. Repeat Scrapoxy checks for all matching records and rank Webshare replacement proposals. Reconcile interrupted IP additions.
- Open a Windows Kerberos PAC port from Desktop. Test a Playwright MCP export through the installed client and recheck a pinned client release for a fixed subscription. Resume interrupted installer downloads from approved mirrors.
- Check up to eight personal TLS nodes from a private file or a SHA-256-pinned HTTPS subscription. Use a checked VLESS, VMess or Trojan node for one service over HTTP CONNECT or SOCKS5. Export a separate single-IP TUN profile from the CLI.
- Save SSH profiles in My proxies. Add a gateway to a supported ZeroOmega backup. Transfer reviewed portable settings between Windows and Linux.
- Pair a direct control with a running check, review saved trust evidence and record an agreed diagnostic JSON response in a private HAR.
- Add a Windows Kerberos PAC port, administrator commands for the installed macOS helper, local Home Assistant packages and repeatable offline verification of release attestations.
- Speed up cached private searches and broad API pages sorted by speed or quality. Compare saved connection failures and recovery times across jobs. Filter paired HTTPS results by the observed exit and destination IP families.
- Control sharing separately from the Linux host tunnel. Recheck NetworkManager connectivity after wake and Wi-Fi sign-in.
- Preview a batch of replacement proposals, select several local ProxyBroker lists and try a Playwright export against one approved page. Resume signed bundle downloads and recover interrupted LXC deployments.
- Diagnose a saved check across all time windows and open the affected path's recovery history. Apply mixed Scrapoxy imports together, compare two owner-approved HAR measurements and prepare paused changedetection.io watches.
- Add a self-updating Mihomo profile and a local client/server check on macOS. Reset the invitation page when a second QR link opens in the same tab. Recover interrupted system proxy writes and preserve the signed Windows executable before setup.
- Sync a moderated gallery revision from a local clone and hand off aggregate reports through a separate local Git repository.
- Compare IPv4 and IPv6 in Desktop, allow bounded private searches over MCP and require a finite device grant for agent browser settings. Improve legacy ProxyBroker script support.
- Offer an authenticated VPN port replacement, independent WebRTC samples during VPN checks and a dedicated Linux home gateway with a separate forwarding service. Check the home service with `vpn-policy linux-status --home`.
- Add Windows SSH port controls, explicit direct PAC approvals and safer network resume. Refresh router profiles from new measurements and hide consumed invitation links.
- Speed up first searches in large personal collections and filtered API pages. Compare the same HTTPS site over pinned IPv4 and IPv6 addresses. Follow a private IPRoyal export and compare saved Decodo readings.
- Provide local Crawlee packages with a session-bound proxy configuration and a checked limit for paid routes. Run the Crawl4AI or Firecrawl converter in offline Docker Compose workers.
- Add an optional Linux startup guard, restrict removal while other services depend on it and resume a previously approved Windows port after fresh network checks. Verify OS signatures before saving a Desktop download and prepare private alert review packets.
- Serve an approved OpenClash, HomeProxy, Passwall2 or Podkop selection to one router over temporary private HTTPS. Recheck measurements and consent before each response. Add Windows support for owner-only TLS files.
- Reuse verified search queues and in-flight history reads, keep recovery state through source report replacement, distinguish local socket pressure and compare failures across independently measured paths.
- Add read-only Decodo Residential sync, reported traffic and batch password replacement from a reviewed Scrapoxy list. Repeat an approved GET from an earlier HAR or compare up to five pages on one host.
- Update signed source and check bundles together. Reissue compatible device profiles, rank OpenClash exits using personal checks and confirm explicit direct PAC routes per host. Extend the local ProxyBroker adapter.
- Windows Desktop can apply tray and sign-in choices together, recover the tray after Explorer restarts, recheck Wi-Fi on a roam and resume a signed restore. The x64 desktop checks host compatibility separately from the native VPN core.
- Export Windows default-route and split TUN profiles, check syntax locally and inspect the adapter and selected routes without sending probes. Windows CLI support covers one authorized TCP service per WireGuard or OpenSSH session and local snapshots of running group ports. Native Windows acceptance is pending.
- Keep a pending UDP echo read alive during group health polling. The listener still stops on group revocation and expiry.
- Restore schema 20 collections from encrypted workspace transfers. Verify the schema before a managed workspace upgrade. Refresh the OpenAPI continuation fields and handle sub-millisecond timestamps in n8n.
- Schema 21 records exit geography, the basis for hosting estimates and pool quota units. Keep the pre-upgrade backup. Preserve both generations of history archives and restrict observation reads by job scope.
- Reuse one GeoIP lookup across private search queues. Pin a checked HTTPS hostname to an IPv6 destination, recover scheduled Webshare pages, import native Scrapoxy lists and enforce independent MCP rules per origin.
- Install signed country data, start a PAC-controlled personal port and save Podkop settings in Desktop. Verify DNS exports with sing-box. Add opt-in DNS over TLS for selected guest TUN routes.
- Validate a pinned Scoop package on the Windows runner. Include pool policy support in the offline gallery and allow up to 1,024 entries in the portable ZIP with existing byte limits.
- Continue a short private search through Desktop or the API while retaining the original allowance. Refuse an inconsistent cost record before probing.
- Check interrupted downloads by byte range, correlate optional receipt tags and run a private CONNECT port subject to an employer-approved PAC file.
- Pause the personal gateway on selected home networks. Add Windows RAS controls to Desktop, a single local UDP input for measured devices, opt-in DIRECT names for local subscriptions and invitation delivery status.
- Export a Podkop outbound. Install and recover a signed GeoIP database. Stage a verified mirror package on Desktop shutdown. Windows desktop builds now use Python 3.13.
- Continue a bounded private search after a shortfall. Balance manual checks across providers and share overlapping progress reads under the same access conditions.
- Compare a whole saved job, reconcile a replacement and verify interrupted Webshare moves from Desktop. Require protocol evidence in the ProxyBroker adapter.
- Export a reviewed two-proxy HTTPS route for one service, explain VPN trust decisions and prepare both local DNS clients from a signed regional choice.
- Pause the personal gateway promptly on sleep, control a saved Windows VPN from the CLI and resume staging a verified mirror download for Desktop.
- Limit a measured UDP profile to one application port. Recheck approved device bundles after upgrades and verify an operator-provided profile in the local helper. Add a Windows-only command for local port ownership.
- Bind a legacy ProxyBroker script to a live private listener, keep Crawlee checks in a single session and identify repeated incomplete responses from the same listener.
- Reconcile local provider replacements, check a private OCI manifest from a runner, diagnose Home Assistant setup and keep dated snapshots of approved local ports.
- Resume Webshare downloads at the saved page, reconcile uncertain removals with read-only requests and check just the newly imported Scrapoxy rows.
- Skip empty and archived collections in job result streams. Compare failures across a saved job and apply ProxyBroker input filters to approved records.
- Choose one encrypted DNS server for Desktop and Mihomo, import the three trust files in Gateway, review a private SSH port and restore group rules after a local PAC import.
- Export Passwall2 files from VPN setup, account for partial WebRTC overlaps and bind a macOS curl call to the authorized route.
- Record and compare an approved private HAR, retain the last successful page fingerprint, enforce local MCP wildcard rules and recover update backups into a separate folder.
- Use one authorized TCP service through a pinned SSH host from a temporary local SOCKS5 port. Allow a single automatic restart of the verified guest tunnel or start a personal gateway with an approved DNS selection in Desktop.
- Compare saved address families, recall provider submissions after a removal and check the running app against an approved update. Reduce repeated work on the first two scoped result pages.
- Export Passwall2 links, select ProxyBroker results by measured latency and read one approved Desktop gateway from Crawlee. Process a verified owner page with the isolated Firecrawl converter.
- Route HTTPS clients through one local CONNECT port without PAC. Add one-shot direct checks from the recovery report, UDP renewal, creation of a Webshare home plan and a revision-bound private source for ProxyBroker scripts.
- Reuse recent filter masks in the results API, export approved DNS settings for sing-box and hold device refresh on Windows when connectivity is limited.
- Support an optional GNOME AppImage with an offline runtime probe and a separate manual Windows embedded ZIP workflow.
- Let an authorized local script pause the signed GET service with a short-lived receipt after an incomplete or refused response. The optional report cannot trigger another request or change the exit.
- Spend less time on the first private check plan and the second filtered results page. Compare saved results with an explicit direct control and keep diagnostic presets consistent across HAR comparisons.
- Open a measured UDP port in Desktop, manage an approved Webshare home plan, diagnose the latest subscription request and export reviewed client routes from the group editor.
- Hold delivery during Wi-Fi login, recover a lost guest TUN with one approval, verify an employer-supplied PAC and migrate a trusted ProxyBroker queue script. Include per-platform validation status in package catalog reviews.
- Reuse an unchanged collection when confirming a search plan. Index repeated filtered result pages by access scope. See later successes and recurring failures in the local results dialog.
- Resume unfinished scheduled checks from an encrypted file after confirming the plan again. Retain origin-level Retry-After deadlines across API restarts.
- Schedule private WireGuard profiles in Desktop. Offer a limited, opt-in SOCKS5 UDP port for one owned service and guarded recovery of GNOME proxy settings.
- Compare recent IPv6 evidence, review Webshare estimates and import one signed check profile from Desktop. Open a verified Mac disk image after a backup and verify Windows publisher identity through packaging.
- Open a dedicated WireGuard port from Desktop, keep one personal gateway port when changing trusted networks and require a compatible core for individual device subscriptions.
- Resume large budget-limited queues and search saved measurements faster. Keep pending personal checks after repeated service errors. Limit Webshare IP changes to an approved home set and preview an eligible replacement without submitting it.
- Save HomeProxy measurements with a reviewed link file, refresh local router profiles, export a private list of local ports and resolve regional DNS choices against approved local fingerprints.
- Install one signed check profile, compare a page with a local Crawl4AI worker and monitor a Rust helper through an inherited owner socket.
- Check signed GitHub catalogs daily after opt-in. Add separate release report checks, a manual catalog attachment workflow, offline Windows packaging with embedded Python and PR checks of portable and installed Windows builds.
- Schedule personal WireGuard profiles on a single port from the CLI, including standalone Mac and Linux builds. Export reviewed per-client routes to PAC.
- Resume interrupted Webshare transfers, honor provider maintenance delays, review replacement requests in Desktop and follow up on them locally. Open the corresponding private account from a Scrapoxy import conflict.
- Read filtered API results faster, trace repeated interruptions in saved history, record one redacted HAR on request and cancel an explicitly authorized MCP job.
- Choose a Telegram link from a local batch, handle native Windows power and network events, restore the tray after Explorer restarts and confirm a verified Windows installer after an encrypted backup.
- Recover a guest service after an interrupted Proxmox upgrade, summarize profile gallery contributions and stage package manager catalogs in Actions.
- Use an approved private WireGuard profile on a dedicated local port from the Python CLI on Linux or macOS. Review explicit DIRECT exceptions and bind UDP exports to checked IPv4 addresses.
- Pause manual checks on correlated loss of connectivity, retain uncertain entries for recovery and review provider replacements offline. Linux Desktop can consume native system sleep and network events.
- Revalidate unchanged saved matches using an ETag. Optionally retry a failed TCP connection to the same local listener before a signed request.
- Compare device profiles with an installed core, fetch releases from approved mirrors and verify a Windows installer against the running signed application.
- Reuse an idle SQLite reader for paginated job events and results. Compare provider inventories in batches and show IPv6 target evidence separately from exit addresses.
- Choose one encrypted DNS server for Mihomo and a personal gateway, approve several trusted networks per port and review up to three owner-operated HTTPS ports from a phone.
- Run the pinned WhatsApp chat proxy on a private Linux host and generate an offline setup guide after Docker reports the container healthy.
- Review signed data releases in Desktop, prepare a local history of summary reports, handle approved public registry challenges and stage a verified WinGet tree offline.
- Resume pending checks without reloading completed inputs. Avoid recounting unchanged API progress and skip lower-priority measurements in long private result lists.
- Start a metered personal port with `proxybroker serve`, schedule a confirmed Webshare IP move and serve approved OCI images to identified clients over mutual TLS.
- Export selected DoT or DoH endpoints, validate server and client version requirements, refresh local OpenClash subscriptions and detect route loss with Desktop in the background. The Unix helper supervises the worker process group separately.
- Update signed check settings from approved mirrors and preview signed source and check bundles offline.
- Speed up private search previews, job list pagination and progress polling. Preserve removal approvals across provider outages and compare failures across targets in saved history.
- Manage temporary Linux WireGuard profiles from Desktop, discard stale approvals on wake, keep paired observations when NetworkManager only updates activation metadata and pause a trusted Ethernet port after a gateway IP change.
- Deliver optional guide screenshots on invitation activation, expose the remaining MCP budget and isolate trusted Linux CI jobs with optional public destination checks and per-connection limits.
- Resume interrupted recovery, verify the publisher of a Mac disk image, transfer reviewed OCI image sets, restore group rules after PAC import, export saved traces to HAR and bind gallery signing to reviewed content.
- Fix startup from the source launcher and select GTK on Linux desktops without Ayatana AppIndicator. Verify Firefox route changes and LAN revocation from an isolated second client.
- Run the corporate certificate example with the build cache disabled so a changed or missing certificate cannot reuse a previous result.
- Fix export after stopping the Compose workspace API, preserve the order of containers when applying Kyverno policies and refuse portable startup when SQLite sidecars cannot be written.
- Include translations and UI resources in the self-contained Linux AppImage. Check that the required Linux build tools are present before packaging.
- Clear expired connection evidence and late extension IP replies. Account for protected destination names even when a group receives a numeric request target.
- Compare a complete local download folder with the published 3.1.0 digest snapshot. The list supplies no build attestation.
- Read fresh matches using `quick-find --cached-only` or `GET /v1/collections/{id}/matches`. Both respect failed verdicts even when earlier transport measurements were successful.
- Allow a signed-in device to choose an approved subscription country, validate exported profiles with pinned clients and compare both saved reference files during scheduled checks.
- Add an optional MCP batch monitor, a verified client IP from the owner's HTTPS response, a signed data catalog, offline OpenWrt packaging and reversible CI destination rules.
- Read Windows Wi-Fi information with explicit consent and manage temporary WireGuard registrations with NetworkManager on Linux.
- Fix open sockets after failed SOCKS setup, listener shutdown during regional checks, archive recovery after an interrupted trial, and Zsh profile selection with a custom startup directory.
- Keep error codes across language changes. Show a separate local hint when Apple’s language model is unavailable. Distinguish incomplete handshakes from confirmed TLS and service errors in saved reports.
- Use the existing access index during private search previews and result refreshes. Older databases keep their previous read-only lookup.
- Close blocked WebSockets without hanging a browser check, keep a personal selection stable when a reference hint appears and preserve a provider's retry deadline.
- Combine all seven CI tasks in **PR ready** and include a disabled repository rule template for owner review.
- Compare text and JavaScript in one private check with `integrity-pair`. Read saved CONNECT and SOCKS5 results in the interface language. Copy an individual error report without raw server text.
- Apply decisions from a local DNS comparison to a new Mihomo profile, export app rules and AdGuard Home filters, and update selected exits and refresh intervals for activated HTTPS devices. Keep protected destinations off shared exits.
- Check an approved corporate PAC route or prepare client settings for a verified root. Activate APT and Docker CLI configuration in a chosen POSIX shell and restore the previous file.
- Set an active database byte limit when partitioning a stopped copy. Verify restoration before saving it. Pin OCI tags to approved digests and monitor a local directory for signed regional settings.
- Prepare an independent community gallery, check signed desktop release catalogs with `update-preflight`, and prepare package manager manifests for owner review after a stable release.
- Fix private result retrieval in Desktop and n8n, keep device usage readable during vault changes, restore interrupted Webshare updates and preserve the original destination port when forwarding HTTP requests.
- Choose a local adapter before enabling password-protected sharing. Compare an authorized exit observation with the current browser and review content comparisons for a private list.
- Schedule regional redirect reports and select desktop, narrow or touch-enabled mobile layouts. Configure delay, shared bandwidth and interruption effects for a local group.
- Carry portable application data on Windows and Linux. Create a family kit with an encrypted profile and a printable PDF. Select a personal Tailscale exit from Linux Desktop.
- Configure persistent Docker services, apply a Kyverno policy to selected namespaces and connect a Proxmox installation to Home Assistant. The OpenWrt SDK recipe includes an optional local service.
- Find downloads and the first check in the compact English and Russian READMEs. The bilingual manual covers the local API, exports and questions raised in the issue tracker.
- Use Quick start with a private collection, preview an API search before running it, filter personal accounts and receive expiry reminders three days before payment is due. Encrypted check plans commit pending results in batches.
- Open a reviewed source suggestion in GitHub or enable an existing catalog entry. Run a reversible archive pass without creating a schedule.
- Manage system tray and login preferences on Windows and Linux. Measure the browser address through an explicitly configured origin. Request a local explanation or save an attempt walkthrough in the interface language.
- Import signed profile releases and regional presets from the desktop app. Rebind transferred account settings, review quota warnings and set up a shared profile for developer tools.
- Use current private results in n8n and MCP. Manage macOS VPN services, compare two VPN observations, select local domain filters, review HomeProxy exports and replace a device with its remaining budget.
- Request live matches for an approved private collection, limit a quick-find queue and resume a watched result stream. Persist a manual check plan by explicit choice.
- Recover a Webshare update interrupted during pagination. Transfer individual budget and refresh settings as inactive templates. Pin a corporate root for one service and batch local reference updates.
- Manage a saved macOS VPN from the command line, register a disconnected WireGuard profile in NetworkManager memory and select a personal Tailscale exit in Linux. Compare two measurements from an owner-controlled service.
- Choose device hours in Desktop, allow one phone to pause its personal port and import supported node links into HomeProxy. Read the current Linux network through NetworkManager on request.
- Bind ProxyBroker to an existing personal port and retrieve approved missing OCI images within a fixed budget.
- Restore a recent private search, resume a CLI plan after interruption, or continue an unfinished manual check. Review service errors separately before queuing a limited retry.
- Control selected jobs from Desktop or n8n. Fetch progress for up to 50 jobs at once and optionally wait for the next change. Give Home Assistant and MCP access to scoped summaries.
- Import an owner-supplied Scrapoxy list, set per-account traffic budgets, compare a CSV invoice, estimate tariffs, track renewals and prepare a local claim.
- Restore a YAML or JSON workspace in a separate directory. Manage weekly archive transfers and undo from Desktop. Install a signed gallery locally or update pipx from removable storage.
- Manage an existing NetworkManager VPN profile from Linux Desktop or the CLI. Export a private WireGuard keyfile for manual registration.
- Limit scheduled personal port time, manage device subscriptions, authorize phone self-service over HTTPS and install an approved Android package over USB.
- Transfer extension settings with an import preview and undo. When only designated sites are selected, other destinations use a direct connection.
- Find matches in a private collection, control a batch of API jobs and follow the selected run's goal and queue forecasts in the desktop app.
- Apply signed regional settings, manage exact URL references, import profile bundles and record selected sample results in a draft.
- Set an independent provider refresh interval and estimate usage at reset from saved measurements.
- Export developer settings, OpenClash profiles and compatible device bundles. Shorten or revoke multiple device grants. Print localized handover instructions and transfer encrypted profiles offline.
- Manage network trust, observe group destination names with consent and choose exact rules. Distinguish an owner-reported UDP result from a measured reply.
- Export workspace plans, schedule reversible archive passes and expire browser proxy sessions.
- Stage a signed pipx update, run a guest service on Proxmox, prepare Kustomize overlays and retrieve pinned OCI layers through a personal listener.

These changes are local and have not been built or tested.

### 3.2.0b6 local build

- Load history on demand for short searches of saved members. Resume a completed streaming check after a failed queue seal without spending its request budget again.
- Confirm access to the owner's HTTPS listener with a one-time phone link and QR code. Check saved file fingerprints on matching private and CLI targets.
- Watch a Webshare plan for IP changes without updating permissions. Stage a local OCI cache and prepare offline deployments for Debian LXC.
- Verify a second client through a guest TUN, block delivery on tunnel loss and supervise a child worker after its owner's exit. Host VPN installation remains unfinished.

### 3.2.0b5 local build

- Operate a real guest TUN from the Gateway tab after preparing an isolated Linux VM on Apple Silicon. The host network stays unchanged.
- Reuse the filtered order on repeated API requests for a collection and profile revision. Prepare a bounded sample of a local list, queue checks of existing private members, and add aggregate counts to an issue draft.
- Export a ZeroOmega backup or a Telegram SOCKS5 QR code. Open a validated invitation in a compatible mobile client after a user action.
- Review a Webshare IP authorization change with explicit confirmation. Add a packaged n8n workflow and an isolated read-only status tool.
- Measure working and total storage separately across 52 weeks of archive migrations.

### 3.2.0b4 local build

- Add a loopback proxy_pool API for an explicitly selected private collection and scheduled Redis snapshots over a Unix socket. Read saved Fresh JSON through a ProxyBroker-compatible Python queue.
- Add private result retrieval to the n8n node, a changedetection.io configuration exporter and Crawlee examples for an owned service.
- Reduce repeated SQLite work on progress and ETA reads. Retry just the failed provider accounts after review.
- Migrate an archived history partition after verifying a second copy, prepare an offline Android client folder and stage an OpenWrt package.
- Supervise a dedicated helper child process. Exercise failed and unconfirmed profile changes in the isolated Linux VPN lab. System-wide VPN installation remains unfinished.

### 3.2.0b3 local build

- Check an existing collection with a shorter SQLite queue preparation path. Refresh only the provider accounts selected in the calendar.
- Apply operator-signed regional check settings after reviewing their exact revision. Export an approved MCP run to an operator-selected private file.
- Prepare a size-limited OpenClash profile and copy a history partition after verifying recovery on the destination.
- Verify detached signatures for offline delivery folders. Fix offline delivery of preview versions including 3.2.0b2. The public 3.2.0b2 package predates this fix.
- Add optional pinned core mirrors and a shared download deadline. Stop the Rust helper session if its owner disconnects. Verify recovery after a client crash in an isolated Linux guest.

## [3.2.0b2] Preview

- Run checks against an existing collection without loading feeds. The API, opt-in MCP tool and n8n node share the same stored-only mode.
- Track CLI estimates across resumed batches and refresh overdue provider accounts in one cancellable operation.
- Add an experimental desktop system proxy with explicit approval, tray disconnect and recovery. Windows and macOS settings were simulated. GNOME desktop writes remain disabled.
- Compare WebRTC host observations in the VPN preview. A separate Linux guest exercised tunnel startup, a profile change and shutdown. This build does not install a system VPN.

## [3.2.0b1] Preview

### Device invitations, search forecasts and operator tools

- Invite a device with a short-lived QR code and transfer an approved profile over an explicitly configured private HTTPS listener. Revoke a link, inspect missed deliveries and use the encrypted per-grant rendering cache.
- Export a Clash profile restricted by application names. Verified process-name selection inside an isolated Linux guest. Workbench does not install a system VPN.
- Add a provider refresh calendar, run estimates in the API and CLI, and comparisons across up to six previous source reports.
- Add a read-only Home Assistant panel and validate an optional workspace runtime token reference without copying its value into the plan.
- This pre-release ships Python code. The stable native installers and Docker release are unchanged.

### Supervised personal pools and fixed country routes

- Rank manually selected personal exits that share a recent check profile. Notify the supervisor directly after a committed private check and keep a timer for eligibility changes. Verify provider bytes and loaded members before activation. Stop on ambiguous failures.
- Map exact sites to corroborated exit countries. Check the same assignment on export, subscription refresh, renewal and recovery. Reject missing or changed country evidence and refuse unlisted destinations.
- Reduce work before the first result and on age-filtered API pages with restricted visibility. Add intermittent TCP delays to the local group lab and compare individual outcomes across direct checks.
- Prepare project-local Gradle and apt settings. Build and verify a local, hash-locked Python wheel kit for the target interpreter.

### Per-device destinations and bounded search batches

- Set exact allowed hosts separately for each device. Verify restricted Clash and sing-box files, require the same rules for recovery and enforce them on a bound personal port. Revoke a new link if the recovery journal cannot record it.
- Stop copying page items for successful conditional reads. Check each grant and its policy in a single transaction and avoid materializing addresses beyond the remaining run budget.
- Keep source membership and refresh state in the same transaction. Recover a server pause after an interrupted state write when its observation was recorded.
- Preserve individual attempts in direct JSON check reports and archive eligible completed rechecks with their related rows.
- Verify migrated workspace schedules, create separate Docker client profiles, export an independently confirmed TLS root and prepare a Linux AppDir.

### Result polling, private checks and recovery

- Request `include_age=false` on a results page to keep its ETag stable while its contents remain unchanged. Validate access, freshness and page selection on every read.
- Apply the requested item limit before materializing the initial queue and skip journaled members when resuming a filtered run. Share in-flight DNS lookups for logins on the same personal endpoint.
- Validate batched imports before staging credentials and honor the longest valid retry deadline across source and provider responses.
- Show paid expiry and measured traffic in local subscriptions. Warn when device exports block UDP. Compare a tab’s time zone locally after confirmation.
- Compare saved redirect chains, verify a corporate TLS path with a supplied CA, explain individual tunnel refusals and monitor publication changes in n8n.
- Check storage budgets against verified recovery points, verify a portable ZIP inside an offline delivery and save removable tool profiles for individual projects on POSIX.
- Exercise recovery after TUN link loss in an isolated Linux guest. The experiment is separate from the desktop runtime.

### Search recovery, private lists and signed requests

- Skip already queued members before sorting on resume. Reduce repeated work in job parsing, result filtering and response redaction.
- Stop new private checks on target overload or cancellation during lookup. Distinguish a refused CONNECT from an unavailable service. Report integrity outcomes for control files in the terminal.
- Import private JSON arrays and wrapped lists. Show provider retry deadlines, measured exit quality and warnings when an export drops the SOCKS5h scheme.
- Add a [signed local fetch route](docs/proxies/owner-fetch.md) for one configured HTTPS page and one active group. Include signed Scrapy and Playwright helpers.
- Add protected retention for archived observations, country thresholds over MCP, matched DNS comparison rounds, delivery queue diagnostics and printable check comparisons.
- Check authenticated SOCKS5h in the isolated Linux guest. Verify wheel resources and portable source archives and support the relocated data path.

### Signed clients, verified exits and recovery

- Add opt-in Ed25519 Web Bot Auth for bodyless HTTPS GET and HEAD in Requests, HTTPX and a dedicated CLI. Check signatures against a pinned public directory with a per-process replay window.
- Show the last measured exit network and local denylist classification in the personal and VPN choosers. Report DNS destination counts separately for authenticated group ports.
- Preserve source costs across shared commit failures and keep provider preview deadlines across changes of storage. Record export delivery attempts before the receiver can apply them.
- Filter mixed publication scopes in one pass. Add an opt-in MCP event timeline, compressed cold archives and printable offline check reports.
- Build a portable source folder and verify its contents before launching. Exercise HTTPS certificate rejection and recovery through the guest TUN.

### Provider reports and recovery

- Classify observed exits using local network and IP lists. Save an anonymous HTML file for a confirmed trial or for several profiles from saved checks.
- Combine age and scope filters in indexed API reads when all fresh rows share the requested values and the caller can see the full publication.
- Restore outstanding work after a service stops the last permitted request. Distinguish manual pauses from recovery in API progress and the optional MCP summary.
- Revoke LAN access on a network change even if VPN preview shutdown fails. Check pinned DNS answers again during destination review.
- Exercise pool changes in the diskless Linux guest. Verify 52 weeks of archive accounting and compare full restores on synthetic data.

### Verification and provider comparisons

- Create a static test kit for your own site with `integrity site-files` or in My proxies. Check the two standard paths during the original GET and distinguish inconclusive responses from changed files.
- Compare distinct exits and repeated observations across private provider trials with exit lookup enabled. Keep the counts in cost previews and both JSON exports without retaining exit addresses.
- Stop source readers when a streaming check reaches its goal or records a service stop. Skip redundant filtering of homogeneous publications only after checking caller scope.
- Add an optional MCP job summary and an extended review for older public checks with current replacements. Only a separate, confirmed copy is changed.
- Require profile-bound evidence for sensitive destinations and reject overlapping VPN pool refreshes. The system VPN stays disabled.
- Move the full activity log and HAR comparison to advanced mode and keep them reachable from tool search.

### Search, recovery and local tools

- Load only the requested rows when paging through age-filtered results. Reduce repeated work in job event and queue progress reads. Bound memory when validating companion files in an export.
- Keep the original Find N counters after resume and preserve collection limits across repeated pauses with incomplete checkpoints.
- Respect longer provider retry delays and protect manual change reviews from scheduled refreshes.
- Compare exit countries with a second local file. Optionally add check times and outcomes to purchase reports and track the refund deadline while a report is open.
- Start a browser with a temporary profile through a local gateway. Show destination types for completed requests without logging the addresses.
- Compare several loopback DNS servers under a shared query budget and verify a saved certificate chain against the Python TLS context.
- Recheck VPN subscription grants before delivery and disallow reusing observations as a new platform check.
- Add weekly archive reviews for stopped copies and a portable launcher for Linux source installations.

### Renewal notices and regional diagnostics

- Measure exit repetition, countries and sticky-session duration through a single local port and an owned HTTPS echo. Export a timeline without IP addresses.
- Show expiring private accesses and repeated access failures in Sources without contacting providers.
- Record optional main-document redirects for a confirmed HTTPS site and display them in the regional report. Test a phone-sized viewport and repeat a bounded foreground schedule.
- Verify DNS delivery through TUN, an unavailable resolver, a wrong answer and recovery inside the diskless test guest.

### Filtering, private exports and configuration

- Speed up first pages of age-filtered API results by combining preparation of numeric filters and using stable column sorts.
- Reuse up to 1 MiB of timestamps when paging through fresh results with an age limit.
- Add a browser-only `{change_url}` field to private templates. Link values never enter the saved pattern.
- List compact group metrics and badge URLs with `dashboard-widgets --format endpoints` on a local metrics server.
- Use `workspace-plan check --yaml`, `plan --yaml` and `apply --yaml` for restricted block YAML. Old JSON plans keep their original interpretation.

### Private inventory, device access and regional QA

- Check your own HTTPS site with `region-run` and inspect the saved country report in Results. Preview the traffic plan offline before confirming the domain.
- Show shared subnets, ASNs and week-long subnet success in My proxies. Limit the visible selection per IPv4 /24 or IPv6 /64.
- Reject browser background requests to other destinations before they reach a selected local group during HTTPS checks.
- Bind a private port to one active device grant from the desktop. Revocation interrupts active transfers even with the panel closed.

### Gateway diagnostics and offline replay

- Replay a private listener’s eligible public HTTP assets from RAM. An idle gateway can switch to replay once. A miss or expired file cannot start a new upstream request.
- Show a local application name on request in the active connections panel on macOS and Linux. Private upstream addresses remain hidden.
- Verify that the isolated Linux guest rejects a revoked test exit and delivers a second marker after access returns without restarting the TUN interface.

### Provider comparisons and service failures

- Limit provider previews to the chosen store and providers, check allowances in a single pass, and verify the selection again at launch.
- Read the history of the selected accounts for small private checks. Keep cooldowns, traffic reservations and quarantine in effect.
- Separate a CONNECT refusal from the target’s reply and treat contradictory saved evidence as inconclusive across reports and issue pages.

### Comparing lists and paging through results

- Compare two to five local lists with `source-assessment --compare-input FILE`. See overlaps and the passing endpoints unique to each list, using saved measurements.
- Keep an explicit `--sources FILE` separate from the catalog selection when moving an interrupted run between installations.
- Reuse numeric filters on bandwidth-only result pages. For descending throughput, find the page range by binary search when hosting is included.

### Resume, checks and browser clients

- Verify completed local files on resume without parsing or charging the same rows again.
- Reuse two bounded numeric columns for combined latency, throughput and hosting filters on repeated API pages.
- Compare a personal profile against a trusted text or JavaScript file during the original GET. Keep incomplete evidence separate.
- Export selected group ports to an optional browser extension. Run controlled TCP interruptions and delays on an extra group listener.
- Inspect a supported subset of corporate PAC offline. Generate opt-in workload configuration for Compose and Kyverno.
- Verify repeated TUN starts, marker delivery, DNS and route restoration, and resource cleanup in an offline Linux guest.

### Shared lists, limits and recovery

- Issue scoped, read-only guest keys. Refuse guest operations when the approved selection changes.
- Limit total bytes across concurrent clients of one device-bound personal listener. Keep previous usage and reject duplicate sessions.
- Compare provider bills using an optional trial export with UTC timestamps.
- Offer an on-device explanation of a failed check on supported Macs. No prompts or addresses are accepted from the browser.
- Upgrade a stopped, managed workspace into a new directory with a reviewed plan. Restore complete archived jobs and their measurements from a versioned offline partition.
- Avoid parsing repeated canonical addresses after a local input cache eviction. Per-row policy checks and accounting still run.

### Saved checks and data retention

- Assess a purchase from recent evidence and review a numbered recheck list before refund deadlines. Missing country readings and service failures are reported separately.
- Compare linked browser and geography results for 2–20 countries. Invalid slot order and inconsistent success records cannot produce a positive verdict.
- Verify a supplied certificate chain against explicitly chosen corporate CA files offline.
- Reject ambiguous saved imports and measurements when selecting archive candidates. A gap longer than 30 days breaks a failure sequence.

### Workspace setup and recovery

- Start the combined run deadline before the first source. Keep completed checks and request costs when a resumed job has no time left.
- Reuse the latest multi-country API selection and batch admission for large country selections.
- Set up a stopped workspace from one file. Transfer settings, views, collection membership and sealed personal storage in an encrypted archive.
- Review interrupted device subscriptions and explicitly issue new local links after checking the original permissions.
- Check an owned page through selected local group ports using optional Chrome and Playwright. Explain the evidence behind individual saved attempts.
- Verify intact, truncated and corrupted 256 KiB transfers and recovery in a disposable Linux guest.

### Result speed, portable checks and recovery

- Reduce repeated API filtering and speed up the first results page. Keep published scope, expiry and detail tokens consistent.
- Show a reference time zone and language for a known exit country in the desktop and downloads.
- Use source and check JSON bundles directly in a combined run without installing executable extensions.
- Enable in-memory caching for explicitly public HTTP assets on selected sites using one private connection.
- Simulate HTTP failures locally and test UDP transport in the isolated Linux guest.
- Export dashboard examples and package a locally verified application alongside the separate core kit.

### Country filtering, diagnostics and archive recovery

- Reuse small country selections from the open results table. Reload changed data and recompute admission on every page.
- Calculate response-body cost per successful provider check. Export just the completed or interrupted trial with anonymous supplier aliases.
- Compare saved entry IPs with local IP and CIDR rules during purchase review.
- Build a multi-target integrity config from up to eight local references. Apply the requested target index to both the config and saved checks.
- Add an optional MCP queue monitor and report saved service cooldowns.
- Partition old, unreferenced observations on a stopped copy and restore the original snapshot to a new file.
- Review gallery submissions offline. Verify protected tunnel recovery in a disposable Linux guest.

### Provider trials, regional reports and recovery

- Report waiting, running and paused jobs separately and keep paused jobs in the queue limit. Reject queue requests if the existing database cannot be read.
- Restore scrolling for wide and tall result tables on desktop.
- Preview the request and byte limits before comparing two to five private providers on the same saved HTTPS profile. Stop a running trial by ID and keep its final counts.
- Inspect seven days of confirmed successes and failures by subnet and ASN. Review saved regional HAR files in Results and download a report without raw URLs or headers.
- Return the remaining service cooldown on an early API retry. Keep the original job and let callers reuse their idempotency key after the wait.
- Create stopped groups with separately approved policies. Check and install a local gallery bundle in one transaction.
- Compact an offline database into a new file without changing observation IDs or losing archive undo.
- Compare local DNS transports against a saved baseline. Reject malformed reports before probing. Measure payload and protocol overhead per synthetic exit in the isolated Linux guest.

### Service recovery, provider comparisons and private transfers

- Honor retry delays on HTTP 502 and 504 in collection and checking. Stop a suspected outage only on consistent evidence. Preserve pending items when a pause coincides with a rejected response or a cleanup error.
- Import quoted credentials from structured text. Compare providers using equally sized samples from their common measurement period.
- Preview a selection of encrypted saved views. Recheck the selection and local state before merging.
- Require separate confirmation of ordered destination policies in group plans. Read anonymized group metrics through an optional MCP tool.
- Export a private row for every saved observation. Reproduce a fixed offline measurement series and verify the resulting files.
- Prepare per-process CA settings after fingerprint confirmation. Test UDP and TCP isolation for both IP families after a core crash in a disposable guest.

### Request timing, private gateway and live group metrics

- Check for cancellations, service cooldowns and available budget after HTTP client preparation. Requests still in setup no longer spend the check allowance. Responses can overlap.
- Review a local domain list and pin the approved snapshot when opening a private gateway. Block matches before a connection is leased or billed.
- Serve a live, anonymized group dashboard and per-group badges over loopback. Expired readings and changed input files invalidate cached counts.
- Test the firewall after an abrupt core stop for both IPv4 and IPv6 inside a disposable Linux guest.

### Response comparisons and purchase review

- Filter results by confirmed reference matches or differences. Keep the same scope in the saved view, copy action and export. Flag incomplete checks separately.
- Compare network types in a purchase report against two local datasets. Distinguish conflicting classifications, identical copies and missing evidence.

### Gateway limits and recovery after interruption

- Share a daily or monthly byte limit across one provider’s logins in the same store. Show the remaining allowance and stop at the byte limit.
- Block selected media hosts on a private gateway. Plain HTTP can also skip common media file types. HTTPS stays encrypted.
- Keep the complete list of finished sources in one backward-compatible checkpoint while reducing writes during long collections.
- Review, archive and restore eligible public entries on a stopped copy with `proxy-workbench orphans`.
- Preview destination rules for a running group, compare four local DNS transports and reproduce UDP loss on loopback.
- Verify the firewall after a core crash for one synthetic IPv4 destination in an isolated Linux guest.

### Source recovery, purchase checks and group ports

- Restrict a group to fresh addresses verified for a saved HTTP target. Retain the restriction across plan updates and verify it before publishing local counts.
- Compare purchased addresses with an expected network type and the local public collection. Share a report containing numbered rows.
- Separate source reuse, scheduled skips before submission and later holds in the API and read-only MCP monitor.
- Add a direct HTTPS check to the installation doctor by explicit request. Preserve offline diagnostics when optional dependencies are missing.
- Inspect route conflicts with a confirmed local check. Verify the controller listener, accepted socket and credentials at four checkpoints in the isolated Linux lab.

### Stability and recovery

- Filter public results by confirmed weekly history. Keep that selection when copying, exporting, saving views or rechecking.
- Pause a public address in the gateway and scheduled checks after three confirmed failures. Show the number held back and the earliest retry time.
- Restore a local gateway on its original port after a wake or worker failure. A manual stop takes priority over delayed restarts.
- Preserve punctuation in multiline provider messages and keep incomplete records separate.
- Reuse the requested protocol order and numeric latency column while paging through filtered API results. Ignore malformed collection IDs for restricted keys.
- Model recurring connection outages and jitter on a loopback lab port. Check RX and TX byte counters at each stage of the isolated Linux TUN test.

### Search results and diagnostics

- Filter by the network type of the stored proxy address. The optional column, saved views and downloads use the same local dataset. Residential addresses require an explicit classification.
- Review one saved attempt in the failure report. Seven stages show where a check stopped, with timings where available.
- Use `research-report --measurements` to export private measurement rows. Keep this CSV separate from the public aggregate report.
- Scrape OpenMetrics from each group port. The Grafana dashboard now includes observed setup times, active requests and recent success rates.
- Reuse the parsed publication pointer between unchanged API reads and invalidate it on replacement.
- Check keyboard navigation and both themes in Chrome CI. Test successful and rejected SOCKS5 authentication in the isolated Linux lab.
- Show first confirmed check, consecutive failures and measured daily and weekly latency in the history card. Distinguish evidence about response length from a verified digest.
- Recompute and verify an existing research dataset with `research-report --verify`. Compute group working counts from verified local snapshots with `group-metrics --working-from-publication`.

### Gateway and check diagnostics

- Inspect active connections on a local gateway or group port. Close a single relay and see which running groups have no usable addresses.
- Compare a provider bill with the gateway meter. Separate failed transfers, flag incomplete periods and save an anonymous report.
- Review failures by job, including observations absent from published results. Distinguish an interrupted 429 response from a saved failure.
- Index the job list and worker queue when writing the next job. Existing read-only databases remain usable.

### Added

- Queue a result row while a desktop scan is running. Cancel pending rows separately and copy compatible client settings from a fresh result.
- Save PAC and Clash profiles for the active local gateway. The files omit the gateway password and cannot be requested for an old port.
- Show a count and explanation when the gateway removes sign-in headers from plain HTTP. Include built-in connection destinations and optional links in both privacy guides.
- Exercise TCP and UDP DNS refusal, a UDP/443 datagram and an explicitly routed IPv6 denial in a disposable Linux guest.
- Share the personal provider limit across checks and private gateway clients. Show queued connections, timeouts and skipped checks without marking waiting proxies as failed.
- Review expiring accesses against the last 24 hours of saved checks. Reject mismatched renewal periods before display or download.
- Save the active pool as a self-contained HTML report with `pool-report`. Verify the publication before calculating aggregate charts.
- Test TUN traffic on a diskless Linux ARM64 guest before and after a provider change and controller reload. This fixture leaves host routing unchanged.
- Install a bundled profile from Sources with a verified preview. Compare saved provider samples with confidence intervals and coverage warnings.
- Name, renew and revoke local subscriptions. Check device formats and compare paired observations. Stop deliveries on sleep, network and vault transitions.
- Inspect and repair the selected external core from a pinned local archive. Test expiry of one or all previously approved entries in the isolated lab.
- Recheck quarantined private entries less often, preserve access and quota boundaries, and recover recently missed publication events.
- Add local diagnostics for recovery, template transfer, grouped integrity checks, network faults, dashboard badges and portable archives.
- Link a Proxy-Seller account for read-only active-list previews and confirmed refreshes. Inspect seven days of private check gaps and failure series.
- Reuse possible country matches across result pages, recheck database changes and stream ranked CSV and JSON together. Count a single job queue with fewer SQLite operations.
- Preserve collection and check spending across overlapping CLI commits. Retain the service retry deadline if closing its response was interrupted.
- Show gateway failure counts over rolling windows, export delivery outcomes and activity per device grant. Review service and platform evidence from local files.
- Rebuild restored SQLite files without discarded pages and verify their logical contents. Respect a manual stop when a gateway worker exits concurrently.
- Request `GET /v1/jobs?compact=true` to skip loading the original filter document and digest on status pages. Read each job scope only once when polling its progress.
- Stop starting new CLI feed downloads after a local batch has already met the goal or used the budget. Filter unrelated providers before decoding saved histories.
- Inspect transferred archives with `offline-kit verify --details`. Compare saved file assessments with `--baseline` and check reports with `--compare`. Review usage trends with `group-metrics --history`.
- Import additional Russian, Ukrainian, German and Spanish column labels. Refuse ambiguous headers. Separate CONNECT and target errors. Bound DNS retries and discard incomplete TCP timing samples.
- Inspect the same SQLite snapshot before restoring a backup. Reject recognized subscription tokens, credential-bearing device lists and private WireGuard keys.
- Save per-provider check limits inside an unlocked encrypted file. The lower of two limits applies if a session limit is also set.
- Review route and leak observations from the desktop and export redacted results. Inspect a WireGuard profile or trusted network snapshot offline.
- Filter a group plan export by name or tag. Supply public group and tag names to Bash, Zsh, Fish or PowerShell completion.
- Review a purchase by entry, compare two saved audits and preview optional desktop pool notifications.
- Generate per-group traffic metrics for Prometheus, import the Grafana dashboard definition and check local settings for curl, Git, pip and npm.
- Review a gallery entry before installing the confirmed bytes. Reconcile invoice CSVs and export an aggregate SQLite dataset with latency histograms.
- Open VPN setup with `PROXY_WORKBENCH_VPN_PREVIEW=1`. Validate a personal selection with a separately installed pinned core. Export sing-box, Clash, URI and Base64 profiles and revoke a subscription on the same machine. The preview does not install a system tunnel or firewall rules.
- Measure DNS behavior on an isolated local fixture, review saved observations and diagnose conflicts from a route export. Check the readiness of each component separately.
- Limit concurrent personal checks by provider, audit a saved purchase or exit history, and compare the estimated cost of plans. Explain a saved attempt in English or Russian.
- Review local group plans, verify a profile gallery, compile saved blocklists and generate shell completions. Validate an offline transfer kit, export privacy-filtered research reports and write home monitoring metrics.
- Report active run timings including collection once in either mode. Compare client-visible results using `packaging/benchmark_run_overlap.py`.
- Keep client idempotency keys out of both event streams. Preserve the measured rate when a paused job ends at a saved service stop.
- Look up installed profiles by name or ID. Keep purchase labels distinct and flag incomplete traffic history after a credential change.
- Show coverage gaps in the saved exit history. Define optional byte and percentage thresholds for billing differences.
- Preserve saved service cooldowns and budgets when pauses, worker termination and database rollbacks overlap.
- Opt in to checking committed batches during collection through `POST /v1/checks/run` with `check_as_collected`. Batches share an ID and a deadline. Resuming preserves the completed checks and separate transfer budgets.
- Review endpoint stability in the result history. Inspect a saved list against a closed database. Explain error codes and diagnose conflicting local port assignments with `doctor`.
- Connect a Proxy-Cheap account alongside Webshare. Import saved Proxy-Seller and Proxy-Cheap JSON, Markdown tables and labelled provider records. Keep reusable export templates in the data folder.
- Compare the latest saved checks across providers and profiles with sample counts, median and p95 latency, failure categories and estimated costs. Compare saved HAR files from multiple regions offline.
- Read local counters with the n8n node, receive opt-in pool alerts and run a repeatable read API load test. Show startup advice in windowed builds for supported errors. Prepare signed update metadata offline.
- Give each group its own loopback port and destination rules. Preview a decision offline. Configure a daily, monthly or cumulative traffic budget and review usage after restart.
- Import private tables, define export templates and see history per login. Compare providers on a common check profile, including costs, subnet overlap and local network facts. Schedule explicitly selected accounts for the current session.
- Check an installation with `doctor`. Enable optional Windows and Linux tray support, recover a local gateway and use eco mode to reduce parallel checks and defer scheduled work on battery.
- Run regional QA with pytest and Playwright Test. Review saved HAR redirects and integrity reports offline. Inspect health with the optional read-only MCP server. Send aggregate export events to an explicitly selected local webhook.
- Validate declarative source lists, move encrypted settings between devices, check local package downloads and prepare package-manager manifests.
- Preview and sync Webshare direct lists manually or hourly. An invalid provider update preserves the previous list. A local country lookup can use the same HTTPS echo response without issuing a second request.
- Connect through Python clients for HTTPX, Requests, Playwright and Scrapy. Review gateway traffic by hour or day and expose aggregate Prometheus metrics on the authenticated listener.
- Recheck individual rows or confirmed groups of up to 50 public addresses without replacing the public export. Filter by HTTP outcomes and transport failures. Estimate transfer budgets and distinguish partial downloads.
- Follow live progress over an authenticated event stream. Enable optional pool alerts, version checks and LAN sharing. Prepare a local issue report and copy it manually.
- Import up to 1,000 private proxy lines at a time in **Sources**. Keep separate accounts per address, check selected entries, rotate passwords, monitor expiration and export TXT, Clash or sing-box files. Choose the OS password store, an encrypted local file or a temporary session.
- Start an optional loopback gateway for one checked account. Chrome, Playwright and PAC examples contain only its local address.
- Use a first-run wizard with a bounded search and a simple or advanced workspace. Open the English or Russian privacy guide offline.
- Read HTTP response counts, distinct transport, authentication and service outcomes, and explicit SHA-256 comparison results in measurement reports.

### Changed

- Read indexed queue counts and the event position together for API polling.
- Enforce eco limits for new background checks and preserve stricter owner limits. Retain the last charged traffic window through a restart and clock rollback.
- Speed up backup checks on sparse databases by skipping empty cells and classifying numeric fields once per table. Text and binary data are still inspected regardless of the declared column type.
- Preserve charges across traffic limit edits. Reserve a new calendar window only when it is used. Protect replacement listeners from delayed wake events, and keep private schedule pauses during clock changes.
- Tighten account export, backup and package verification checks. Discard ambiguous network facts and avoid returning raw service exception text.
- Resume the CLI collection from committed sources, including interleaved checks. Keep incomplete HTTP responses out of the complete-list cache. Recover SQLite checkpoint failures and prevent the background API worker from taking CLI budgets.
- Preserve gateway usage during provider credential changes. Require confirmation for shrinking lists. Treat ambiguous network or target failures as inconclusive when assessing private proxy stability.
- Keep a reader pinned to its chosen export while other versions are published. Reduce redundant work for country filtering and searches.
- Speed up publication summaries and country filtering on large result sets. Configure an independent transfer-test deadline. Reuse an opted-in exit lookup for IPv4 or IPv6 evidence.
- Preserve traffic reservations on interrupted shutdown. Protect manual checks from cancellation by a previous schedule. Restore keyboard focus after editing a group.
- Move the long manuals into the documentation directory, audit 12 locale dictionaries in CI and improve keyboard navigation on the main screens.
- Build and verify AMD64 and ARM64 container images. Add build provenance and a disabled-by-default PyPI publishing job. Local builds carry no GitHub attestation.
- Keep the GUI control token out of public pages. Use a separate browser session and a stricter content security policy. Limit repeated failed remote API and gateway logins. Filter sensitive headers from plain HTTP through unauthenticated upstreams.
- Require verified backups before existing database upgrades. Refuse recognized plaintext credentials in backups. Serialize concurrent migrations of a single database within a process.
- Skip unnecessary attempt decoding for known endpoint country mismatches. Reuse a bounded publication index through 200,000 rows, subject to size and expiry limits.
- Require verifiable macOS credentials when signing is requested. Add wheel and Windows manifest checksums. Run the Python suite with an offline socket guard.

### Fixed

- Display the actual managing provider separately from the editable account label. Show file verification steps before download links in both languages.
- Resume overlapping collection and checks without marking a completed feed as over budget. Distinguish an exact final request from a cancelled reader with an empty check queue.
- Reuse state stream slots after disconnection. Keep updates received while preparing a snapshot and release blocked writers on shutdown.
- Tell HTTP clients when a gateway error closes a connection. Apply the idle timeout to stalled relay writes and bound client shutdown.
- Report a verified length change separately from a missing digest. For saved results, `integrity report` now exits with 1 on confirmed length differences. An incomplete response without that evidence still gives no conclusion.
- Address collection shows its progress, completion count and errors beside the collection button. Unfinished target URL or header edits no longer prevent address-only collection. Checks still validate those fields.

## [3.1.0] — 2026-12-15

### Added

- A one-command installation guide, a [contribution guide](https://github.com/DavidVoitenko/proxy-workbench/blob/main/CONTRIBUTING.md), and [API examples](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/automation/api.md) for running checks and reading results as they arrive.
- Start checks while configured lists are loading with `run --check-as-collected`. Use `--want` and `--cancel-on-goal` to stop after the requested matches. Direct checks support `--passed-only`.
- Confirm passing HTTP results with `--confirm-passed`, adjust per-target response timeouts with `--adaptive-timeout`, and prefer lists with fresh exclusive matches using `--prioritize-sources`.
- Collect and check under one job ID with `POST /v1/checks/run`. Follow committed measurements with `GET /v1/jobs/{id}/results`, resume from a cursor and request optional historical recheck hints.
- Track time to first success, time to goal, remaining budgets and queue progress. Use `source compare --survival` to inspect observed survival at 5, 15 and 60 minutes.
- Explore synthetic results in an offline demo and follow the first-run guide through common tasks.
- Compare two to five saved measurements side by side. Inspect the last 20 comparable checks per address and see success rates, latency percentiles and failure categories over 24 hours, 7 days or 30 days.
- Preview a report containing aggregate metrics only. Save as offline HTML or print to PDF, including deltas when a comparable earlier export is available.
- Opt into local completion, failure and threshold alerts. Browser notifications have a separate permission control.
- Transfer saved Results views between computers from **How it works**. Preview imported filters and columns by name, keep both versions when names collide and skip identical copies on repeat imports.
- Review settings from a JSON file in **How it works** before importing them. Cancel to keep the current draft, or refresh the preview after another tab saves changes. Partial files can update individual settings.
- Compare two saved export reports in **Results**. See the original counts and, for matching settings, how many addresses appeared in both exports or only in one.
- Use **Find a tool** or Ctrl+K (⌘K on macOS) to search across all eight workspace sections in the active language. Selecting a match opens its section and focuses the tool.
- Create verified SQLite backups from **How it works**. Choose a local backup by date and size, preview the restore and recover the database into an empty folder. Changing either path requires a fresh preview.
- Browser Back and Forward now move between workspace sections, and screen readers announce the current section in the sidebar.

### Changed

- Size response reservations from available memory on Linux and macOS. Short macOS batches share a memory sample within the same second.
- Use httpx 0.29.0 and tzdata 2026.6. CI uses upload-artifact v7.

### Fixed

- Resume paused collection without spending the remaining budget on already completed lists. Preserve costs and previous verdicts after interrupted checks.
- Defer checks when the operating system reports a disconnected network or the same service repeatedly returns unexpected HTTP 503 across different hosts. Keep earlier data while the cause is uncertain.
- Improve local API polling during bursts and charge decoded bytes received before a response breaks.
- Database cleanup previews include source history and explain blocked deletions. Editing the options requires a fresh preview. SQLite rolls back all deletions together on error, and compaction follows the checkbox.
- Saved result views restore the collection, quick filter, countries and hosting preference and open on the first page.
- Apple Silicon builds in CI and release workflows use the macOS 15 runner.
- Importing an unknown collection ID keeps it visible for the next save. Settings exports include manual source edits, and migration preserves paused custom sources from older files.
- Saving a result view under its existing name immediately selects the updated view. The picker clears the selection after deletion and disables Delete until another view is selected.
- The Results column picker now lists all 15 columns, restores saved choices and fits narrow screens.
- The desktop UI and local APIs bind directly to the numeric loopback address, avoiding startup delays when reverse DNS is unavailable.
- Missing history no longer looks like a successful check or ranks ahead of measured results. Telegram links preserve the address and port for IPv6 results.
- Published check totals remain available when the current snapshot loses eligible rows.

## [3.0.4] — 2026-09-28

### Fixed

- Scans with optional speed or anonymity checks now save failed target checks immediately. On networks that accept TCP connections but do not answer requests, progress, results, observations, and job items no longer stay at zero or pending.

## [3.0.3] — 2026-09-27

### Fixed

- Scan target URLs remain visible beside their HTTP/HTTPS selector on desktop and tablet screens.
- The Results page keeps proxy rows unobstructed; bulk scope actions sit below the table until a row is selected.
- Example proxy and denylist placeholders use reserved documentation IP ranges.
- Export publication retries brief Windows file locks while preserving the previous published files if a lock persists.

### Documentation

- Rebuilt screenshots, the interface tour and social preview from the current app with synthetic data; refreshed English and Russian guides and the project website to describe all eight tabs, installation choices and limits accurately.

## [3.0.2] — 2026-09-27

### Fixed

- Source retries now publish candidates only from a completed response. Byte and line limits keep valid following addresses, and the scan enforces each target's request cap even when one probe makes several requests.
- The API rejects invalid numbers and cursors cleanly, executes concurrent retries with the same idempotency key once, pages scoped jobs and events correctly, and releases SSE slots when clients leave.
- API key forms submit the selected permissions. The import wizard offers every CSV/JSON column, accepts the first or duplicate column, and discards previews after the input changes. Switched tabs remain visible when a browser pauses animations.
- Docker includes the service preset catalog. Its Compose gateway can start on the configured network bind, and the CLI shows a generated password or usable authenticated examples without printing a supplied secret.

## [3.0.1] — 2026-09-27

### Fixed

- **Checks run up to 16× faster on large lists.** Every scan was held at 64 checks in flight whatever the worker setting said (the memory reserved for response bodies had a fixed 64 MiB budget); the budget now grows with the workers up to 1 GiB. Ports of one IP no longer queue up together either: the first port of every host is checked first and further ports follow host by host. A full check of 663,000 collected addresses went from 25 to about 390 addresses per second with 512 workers.
- **macOS app: collecting and HTTPS checks work again.** The 3.0.0 macOS builds looked for trusted certificates in a folder of the build machine, so every HTTPS source failed with a connection error and no proxies could be collected. Every HTTPS connection (sources, HTTPS checks, the gateway's HTTPS upstreams) now also trusts the certificate bundle shipped inside the app, while the system store is still used.
- **The rotating proxy is far more reliable with flaky free proxies.** A proxy that does not answer within 2 seconds no longer blocks the request: the next proxy is tried alongside it and the first working tunnel wins (up to 4 proxies; a failed request now gives up after about 14 s instead of 24 s). When every proxy in a small pool was resting after failures, the gateway answered 502 instantly for five minutes; it now falls back to the proxy that is due back first. On 11 real public proxies right after a restart: 18 of 20 requests succeeded instead of 6 of 10.
- Simultaneous gateway connect outcomes now record failed proxies before serving the winner. Proxies still connecting after another wins are marked slow, so they stop delaying each request. A failover session is pinned to the tunnel that actually won, and strict sessions keep their single-proxy rule.
- The results view looks up source provenance only for its selected profile, avoiding a scan of every collected candidate on each request.
- **“This data folder is already used by another run” when starting a check.** The desktop app's background job runner and scheduler hold the data lock for a moment every second, and a check started from the interface gave up on the first try. A run now waits up to 10 seconds for such a short hold; a folder that stays busy is still refused.
- The interface server reads or closes the body of a request it refuses, so a refused request no longer shows up as a reset connection on Windows or as a garbled next request.

## [3.0.0] — 2026-09-27

The biggest release so far: a new interface, a source catalog of 150 lists, a desktop app that lives in the menu bar, persistent proxy pools with schedules, API keys, diagnostics that explain an empty result, and backups you can preview before restoring. Existing data folders are upgraded in place, with an automatic copy taken first.

### Highlights

- **Redesigned interface.** A new dark-first design layer with a reworked light theme, consistent typography, micro-animations and a live feed of the running check. The layout adapts to phones and tablets (a side rail on tablets, a compact layout on phones), and heavy tables stay smooth on large result sets.
- **12 interface languages.** English and Russian are joined by German, Spanish, French, Italian, Japanese, Polish, Portuguese, Turkish, Ukrainian and Chinese, every one of them complete.
- **Source catalog: 150 sources, 117 of them fully free and public; 106 feeds are collected out of the box.** Every entry says who publishes it, what it serves (proxy list, subscription config, API), whether an account is needed, which protocols it carries and how it was verified. Ready-made sets (quick, all supported, extended, by protocol), one-click enable/disable, per-source reports and a comparison that spots lists which republish each other. Only sources marked safe to collect are fetched; commercial, trial and rejected entries are shown for reference.
- **Desktop app.** Starting `proxy-workbench` without arguments now launches the desktop app: a macOS menu-bar icon, a single running instance, optional start at login, and correct recovery after sleep/wake. `proxy-workbench gui` (or `--no-desktop`) opens only the web interface, as before.
- **Proper installers.** A macOS `.app`/`.dmg` (Apple Silicon and Intel) and Windows GUI and CLI executables with a per-user installer; Linux installs with `pipx` or Docker. Data lives in per-user folders, with a portable mode and automatic migration of an old `data/` folder.

### Added

- **Pools.** A named pool keeps N working proxies for a profile, with a reserve, quotas and resource budgets; it refills and re-checks itself, and tells you why it is short.
- **Schedules.** Re-check collections or pools on an interval, in your time zone, with quiet hours, request/byte budgets and notifications when a proxy's state changes.
- **Named profiles with revisions and presets.** Target rules, success criteria and settings are saved as profiles; every change is a revision, and profiles can be shared without secrets.
- **Collections and import.** Bring your own lists from TXT, URI, CSV, JSON, Clash or sing-box files with a preview, column mapping and a report of every rejected line; imports are transactional and merge or replace.
- **Service catalog.** Ready-made checks for popular services, grouped into sets, with an explicit rule for which fields a preset overwrites.
- **Geography and exit country.** Filter by the proxy's own country, the country traffic actually exits from, or either; exclude countries; choose how unknown locations are treated.
- **Rotating gateway, upgraded.** Bind the gateway to a pool from the GUI, serve it on your LAN (`--lan`, `--gateway-interface`), and use upstream proxies that need a login (HTTP Basic, SOCKS5 username/password). The gateway has its own password (`--gateway-token`), separate from the API token.
- **API keys.** Create named keys with permissions, collection/pool scope, rate and concurrency limits, expiry, rotation with a grace window, revocation and an audit log — in the GUI (Keys page) and the CLI (`api-key`). A secret is shown exactly once.
- **Secret store and access identities.** Proxy credentials are stored separately and referenced, never copied into exports or diagnostics.
- **Diagnostics.** A funnel shows where candidates were lost; "why 0 results" explains an empty run in plain words; a health check; and a redacted diagnostic bundle you can review before saving (`diagnose funnel|zero|control|health|bundle`).
- **Backup, restore and retention with preview.** `backup create|list|verify|preview|restore|rollback|retention|cleanup|rebind`; every change is previewed first and runs only with `--apply` (or the confirm button in the GUI).
- **Run budgets and "find N".** `--want N` with `--count-what endpoint|ip|exit`, `--deadline`, `--max-requests`, `--run-max-bytes`; a run that falls short says which unit it could not reach.
- **Export targets.** `--client-target` / `--client-binary` validate sing-box output for a specific client version.
- **Versioned control API `/v1`** for scripts and integrations: collections, sources, profiles, jobs, results, pools, gateway, schedules, exports, imports and keys. A machine-readable description ships as `proxy_workbench/openapi.json`.

### Changed

- **Breaking:** running `proxy-workbench` / `python -m proxy_workbench` with no arguments opens the desktop app instead of only the web interface. Use `proxy-workbench gui` for the old behaviour. All CLI commands are unchanged.
- **Breaking:** the database schema moves to version 20. Older data folders (1.x and 2.x) are migrated on first start; a backup is taken before any non-additive step and can be restored with `backup rollback`. Do not open an upgraded folder with 2.x.
- **Breaking:** the rotating gateway no longer accepts the API token as its password; set `--gateway-token` / `PROXY_WORKBENCH_GATEWAY_TOKEN`. The bundled `compose.yml` already does.
- Each proxy address is now one row per profile and access identity, so an address no longer appears twice in `proxies.txt`, `ranked.*`, `proxy.pac`, `clash.yaml`, `singbox.json` or `/proxies`.
- Python 3.11 or newer; CI tests 3.11, 3.12 and 3.14 on Linux, macOS and Windows.

### Fixed

- **Checks are much faster on real-world lists.** A scan no longer waits on its own database lock for every job item, and dead proxies no longer push the number of parallel checks down to one: 3,000 mostly dead candidates now take seconds instead of hours. Running out of file descriptors is no longer recorded as a dead proxy.
- **The database no longer grows without limit under `--watch`.** Each source keeps its last three downloaded lists; older ones are pruned right after a collection, and `backup retention` cleans up history left by earlier versions. A list the server reports as unchanged is re-applied to collections that lost it, and a retry after a broken download no longer counts the first attempt against the size limit.
- **Collecting is faster and reads more lists.** Addresses are written in batches (a full collection of the 106 default feeds went from 133 s to 79 s); four sources that returned nothing (hideip.me, spys.me and others with `ip:port` lines and comments) now return addresses; a list that exceeds the size limit is reported as a partial read instead of a failing provider and is no longer put into backoff; a list without country data no longer erases a country learned elsewhere; cached lists are re-read after a failed or refused download.
- **Control API checked operation by operation.** The audit log is written; a key limited to one collection or pool can no longer act on others through body or query fields; event streams deliver events; result paging moves past the first page and every declared filter and sort works; unknown jobs, pools and sources answer 404; refreshing a source returns a job; PUT and wrong methods get JSON errors; `localhost` reaches `/v1`.
- The web interface no longer puts the administrator key in a URL.
- Collections can be renamed, archived and restored through the API with revision checks; merge and replace work; members are validated; pools and schedules refuse unknown profiles and collections; gateway settings and bindings set through the API are stored and listed; an active key must be revoked before it is deleted; with `serve --host 0.0.0.0` the API accepts the machine's own addresses and hostname.
- **Stopping and resuming works.** A stopped or crashed check no longer leaves its job running, which made every later check fail with “Busy”; running the same command again continues where it stopped without re-measuring finished addresses.
- **`--watch` really re-checks.** Every round now measures the passing proxies again; before, rounds after the first measured nothing and republished old results.
- **A busy host no longer holds up other hosts**, and `--want` stops as soon as the target is reached even when workers waited for a host (30 ports on one IP with `--want 5`: 8 measured instead of 30).
- `hostport.txt` lists an address once even when it passed as several protocols; a speed test sample below 1 MiB is refused because it can never give a result.
- The chosen interface language is kept after a restart; before, ten of the twelve languages fell back to English on the next start.
- Results table cells stay under their own headers when some columns are hidden.
- Results table text is readable in the light theme.
- A fresh failure now withdraws an older success, so a published list no longer serves an address the latest check rejected.
- Retention cleanup runs instead of being rolled back by SQLite.
- Keys limited to one collection can no longer read other collections' jobs, profiles, sources, schedules or artifacts.
- `--max-requests` and `--run-max-bytes` actually limit a run.
- Pool refill, start, pause and member listing through the API work.
- Collecting treats HTTP 304 as a cached answer, not an empty list; oversized sources are capped without losing already parsed data.
- Windows: time zones, HTTP handling and coarse-clock timing issues.
- Windows installer: the “Command line” shortcuts open a console with the CLI instead of doing nothing, and a new PATH entry works in new consoles without signing out.
- Windows: the app can be quit from the Start menu (“Quit Proxy Workbench”, or `proxy-workbench --quit`), and uninstalling quits a running app first.

### Known limitations

- Checking your own proxies that require a login is not supported yet: the checker refuses credentials in proxy URLs (the gateway can use them).
- The menu-bar icon exists on macOS only; sleep/wake is not detected natively on Windows.
- Builds are not code-signed or notarized: macOS will ask you to confirm the first launch, Windows SmartScreen may warn.
- There is no automatic updater; the app can tell you an update exists.
- Gateway settings saved through the API are stored and listed but not yet applied when the gateway starts; the command line and interface options are used.
- The Windows uninstaller leaves the optional PATH entry in place.

## [2.2.1] — 2026-09-25

### Fixed

- **Collecting from public sources returned nothing.** The transport that pins a source to its checked IP sent two `Host` headers, so every hostname-based list failed with `LocalProtocolError`. Tests only used IP-literal sources, which skip that path; new tests cover hostname sources.
- **A proxy with a malformed SOCKS5 reply stopped the whole scan.** socksio's parse error escaped as an `ExceptionGroup`. Any error of a single proxy is now recorded as that proxy's failure.
- Speed tests use a high-resolution timer; on Windows very fast downloads could lose their Mbit/s value.

### Changed

- Default per-source limits are 32 MiB and 500,000 candidates, so the largest public lists are no longer cut off.

## [2.2.0] — 2026-09-24

### Added

- **Recommended sort** (now the default) combines four signals:
  - quality;
  - survival across re-checks;
  - how rare a proxy is across lists: an address offered by one niche list is less crowded than one in twenty lists;
  - the track record of the list it came from.

  Exports gain `listed_in` and `recommended`.

- **`proxy-workbench get`** prints working proxies from the latest export for shell scripts (`--protocol`, `--country`, `--top`, `--random`, `--format txt|hostport|json`, `--no-hosting`).
- **`proxy-workbench test PROXY…`** checks your own proxies against the usual targets without storing anything.
- **sing-box config:** `singbox.json` in every export and `/singbox` in the API.
- **Use in Telegram** button for the rotating proxy (opens `tg://socks` with its address).
- The results table follows a running check every few seconds.
- Settings can be saved to a file and loaded back (Help tab).

## [2.1.0] — 2026-09-24

### Added

- **Rotating proxy for scrapers.**
  - The user name picks what you need: `country-de_nl`, `protocol-socks5`, `latency-800`, `anonymity-elite`.
  - `session-<id>` keeps one proxy for a whole session while it works.
  - `--max-per-proxy` caps simultaneous connections per proxy.
  - `GET /status` on the gateway shows the pool, sessions and per-proxy counts.
- **Real download speed:** an optional speed test file (`--speedtest-url`, GUI field) is downloaded through each working proxy.
  - The Mbit/s column, the bandwidth sort, `mbps` in exports and the API, and an API `min_mbps` filter show the result.
- **Provider of every proxy:** `update-geoip` also fetches DB-IP ASN Lite. Each proxy gets its AS number, organisation and a hosting flag.
  - `--no-hosting` and the GUI option skip cloud and data-centre ranges before checking.
  - The results table gets a Provider column and a filter; exports and the API get `asn`, `provider`, `hosting` and `hosting=0/1`.

## [2.0.0] — 2026-09-24

### Added

- **Windows executable:** every release ships `proxy-workbench-…-windows-x64.exe` built with PyInstaller. It opens the GUI on double-click, runs the CLI with arguments, and keeps its data in a `data` folder next to itself; no Python needed.
- **`pipx install`** (#3): `pipx install git+https://github.com/DavidVoitenko/proxy-workbench` gives a `proxy-workbench` command. Without arguments it opens the GUI; with arguments it runs the CLI (`python -m proxy_workbench` works too). Releases also attach the wheel.
- **Docker Compose:** `compose.yml` runs a checker that keeps 100 proxies fresh, the API and the rotating proxy from one shared volume.
- **Quick pre-check** (`--prefilter`, on by default with 512 connections; GUI: Performance → Quick pre-check). A plain TCP connect runs before the full check, so addresses that do not even accept a connection (most of any public list) are dropped at a fraction of the cost. They are stored as `UNREACHABLE`, so a stopped scan resumes where it left off.
- **End-to-end package check:** `packaging/smoke.py` installs nothing and touches no public network. It starts the built app, runs a check through a local mock proxy and reads the result back through the API and the gateway. CI runs it for the wheel on Linux and Windows and for the Windows executable; releases run it before publishing.

### Fixed

- On Windows, background checks started from an environment without `PYTHONUTF8` (the new `.exe` and pipx installs) failed on the first Cyrillic log line. Terminal output is now always UTF-8.

### Changed

- The code now lives in the `proxy_workbench` package. `proxytool.py`, `gui.py`, `Start.bat`, `Start.command` and `run.sh` keep working from a source folder, and an existing `data/` folder there is used as before.
- The data folder is chosen as follows: `PROXY_WORKBENCH_DATA`, then `data/` in a source checkout or next to the `.exe`, then the user profile for pipx installs.
- The Docker image sets `PROXY_WORKBENCH_DATA=/app/data`.
- The GUI starts its checks as `python -m proxy_workbench …`, or through the executable itself when frozen.

## [1.9.0] — 2026-09-24

### Added

- **Rotating proxy gateway** on `127.0.0.1:8899`. It starts with the GUI (`--gateway-port`, `--no-gateway`) and runs on servers as the `gateway` command (`--rotate`, filters, `--api-token` password for network binds).
  - One address accepts HTTP, CONNECT and SOCKS5 clients.
  - Each new connection goes through the next working proxy, with retries through other proxies and a rest period for failing ones.
- **Browser and client configs:** `proxy.pac` (10 best proxies, no direct fallback) and `clash.yaml` (Clash / Mihomo with an automatic url-test group). Both are in every export and live at `/pac` and `/clash` in the API with its filters.
- **Ready-made checks** for Google, YouTube, Telegram, Discord, Instagram, the OpenAI API, GitHub, Wikipedia and Cloudflare in the GUI.
- **Exit IP and exit country** from the anonymity judge: `exit_ip` / `exit_country` in CSV, JSON and the API; the Country column shows `DE → NL` when they differ.
- **Keep fresh** in the GUI: re-check working proxies every N minutes while the app stays open; the results table, API and gateway follow each new export.
- **Protocol and country summary** of matching proxies above the download buttons and in `status.json` (`breakdown`).

## [1.8.0] — 2026-09-24

### Added

- **SOCKS4 proxies:** collected from five new built-in lists and Geonode, checked through a built-in SOCKS4 connector (httpx has none), exported to `socks4.txt` and `proxychains.txt`, and available in every protocol filter and the API.
- **Protocol detection:** `auto URL` sources and the **Try HTTP, SOCKS4 and SOCKS5** option for your own list (`--detect-protocols`) check addresses without a protocol as all three; whichever works is kept.
- **Any web page as a source:** `text URL` pulls every `ip:port` out of HTML tables, CSV and free text, including rows split across lines. free-proxy-list.net, sslproxies.org and us-proxy.org are built in (55 sources in total).
- **Source upkeep in one click:** **Remove dead sources** drops lists that gave at least 20 checked addresses and none working; **Get new sources** adds lists published on GitHub after your version without bringing back the ones you removed.
- **English terminal messages and `--help`** with examples; the language follows the system and `PROXY_WORKBENCH_LANG` overrides it (#2).

## [1.7.0] — 2026-09-24

### Added

- **Local API for your own programs:** `GET /random`, `/proxies` and `/status` return the latest working proxies with filters for protocol, country, maximum latency, anonymity, limit and format (`json`, `txt`, `hostport`). It starts together with the GUI on `127.0.0.1:8765` (`--api-port`, `--no-api`) and as the `serve` command for servers and Docker. It re-reads each new export automatically, so it can run next to `run --watch` without locking the data folder.
- The Results tab shows the API address with a **Copy** button.
- Network-facing API requires a token (`--api-token` or `PROXY_WORKBENCH_API_TOKEN`); the loopback API checks the `Host` header against DNS rebinding.

## [1.6.0] — 2026-09-24

### Added

- **Re-check only matching proxies** (`--recheck-passing`, GUI button): refreshes the current list in minutes instead of re-scanning the whole database; everything else in the profile stays untouched.
- **Keep the list fresh automatically** (`--watch MINUTES`): after a scan, publish the export, wait, re-check only matching proxies, repeat until stopped.
- **Uptime history:** every re-check (full or passing-only) keeps `checks`, `passes`, first check and last success per proxy; new `uptime` sort, Uptime column in the GUI and `checks`/`passes` in CSV/JSON.
- **Source ratings:** each candidate remembers the list that first delivered it; `status.json` reports checked and matching counts per source (keyed by a hash, no URLs), and the Sources tab shows a “Working” column so dead lists are easy to drop.
- **More export formats:** `hostport.txt` (all protocols, `host:port`) and `proxychains.txt` (ready for the `[ProxyList]` section).

### Changed

- The candidate metadata table gains a `source` column; existing databases are migrated automatically on open.

## [1.5.1] — 2026-09-24

### Fixed

- Full sweeps are fast again: 1.5.0 shuffled every pending address, and random inserts into the large results index slowed SQLite commits (the 190,000-candidate test went from ~1.5 to ~12 minutes on Windows). Shuffling now happens only in find-N mode (`--want`); full sweeps check previously working addresses first and then go in key order.

## [1.5.0] — 2026-09-24

### Added

- **Find N and stop** (`--want N`, GUI “Stop after finding”): the scan ends as soon as enough proxies match; the rest of the list stays pending and a later run continues it.
- **Smarter order:** addresses that already worked in another profile are checked first, the rest in shuffled order, so the first matches arrive quickly and are not all from one subnet or source.
- **Countries:** `--country DE,NL` checks only addresses from those countries (others are skipped before any request), plus a Country column, filter and CSV/JSON field. Countries come from Geonode source data and from the free offline DB-IP Country Lite database (`update-geoip` command or the GUI button; CC BY 4.0).
- **Presets** in the GUI: Quick (1 attempt, short timeouts, 256 workers), Balanced and Thorough (5 attempts).
- **Fail-fast** (on by default, `--no-fail-fast` to disable): a proxy stops being tested as soon as one target can no longer reach the success threshold; rows are marked `aborted`. Aborted rows can never pass the threshold they were checked against.
- **Connect timeout** (`--connect-timeout`, default 4 s, GUI field): dead addresses fail sooner while the whole request keeps the main timeout. With the defaults a worst-case sweep of 190,000 dead candidates drops from about 10 to about 3.5 hours.
- **Selection:** `--protocol all|http|https|socks5`, `--max-latency MS` and `--sort stability` for scans and exports; the same filters, a search box and a “copy this page” button in the results table.

### Changed

- Scan settings now include the connect timeout and fail-fast policy, so results measured with them form a separate profile.

## [1.4.0] — 2026-09-24

### Added

- Docker image for the headless CLI (`Dockerfile`, non-root user, `/app/data` volume), built and smoke-tested in CI and published to the GitHub Container Registry on every release.
- Animated 15-second demo at the top of both READMEs.
- Project website in `docs/index.html` for GitHub Pages (Settings → Pages → Deploy from branch `main`, folder `/docs`).

### Fixed

- Windows: writing progress/status files no longer fails with `PermissionError` when the GUI reads the same file at that moment; the atomic replace is retried briefly.

### Changed

- The release workflow can also be started from the Actions tab with a version tag; it checks the tag against `branding.PRODUCT_VERSION`, creates the tag and uses the matching CHANGELOG section as release notes.

## [1.3.0] — 2026-09-24

### Added

- **Anonymity levels.** Optional judge URL (`--judge-url`, GUI field, config key `anonymity`) rates every working proxy as `transparent`, `anonymous` or `elite`. The machine's own public IP is learned with one direct judge request and kept in memory only.
- `--min-anonymity any|anonymous|elite` filter for scans, exports and the results table; anonymity column, details and level counts in `status.json`.
- Per-protocol `host:port` exports: `http.txt`, `https.txt`, `socks5.txt` (also downloadable from the GUI).
- English interface with an EN/RU toggle next to the theme switch; defaults to the browser language, remembered in `localStorage`, localized number formatting. Server messages and the run log are translated in English mode.
- English `README.md` with screenshots, feature overview, quick start, FAQ and roadmap; full Russian documentation in `README.ru.md`.
- Screenshots and social preview image in `docs/assets/` (synthetic data from documentation IP ranges).
- Pull request template, question issue template, Dependabot configuration, `.editorconfig` and `.gitattributes` (CRLF for `Start.bat`, LF for shell launchers).

### Changed

- CI caches pip downloads and cancels superseded runs.
- Profiles without a judge URL keep their previous identity, so existing results stay valid after the upgrade.

## [1.2.0] — 2026-09-24

### Added

- MIT license с нейтральным copyright holder.
- Public security, privacy, contribution и code of conduct policies.
- Source-only project metadata с Python 3.11+ и pinned `httpx[socks]` dependency.
- Cross-platform CI matrix для локальных mock-based unit tests.
- Structured bug report и feature request issue templates.
- Bounded source downloads, redirect validation with pinned validated IPs, safe-header policy, crash-safe export generations with bounded retention, on-demand result details, and explicit local-data cleanup.

### Changed

- Versioned product identity and reproducible launcher dependency checks.
- Local result details are loaded only when requested; legacy root export names remain compatible with the atomic generation pointer.

## [1.1.0] — Baseline

### Added

- Автономный сборщик и resumable validator публичных HTTP, HTTPS/CONNECT и SOCKS5 proxy candidates.
- Локальный GUI, CLI, SQLite history и exports в TXT, CSV и JSON.
- Несколько service targets, request profiles, expected status/body/hash checks и configurable timeouts/attempts.
- Local denylist, optional DNSBL reputation signals и повторная проверка по выбранному профилю.
- Unit tests с временными базами и локальными HTTP/DNS mocks.

### Security and privacy

- Credential-like request headers отклоняются.
- Custom headers и service configuration остаются локальными.
- Отчёты о URL не сохраняют query, fragment и path.
- Пользовательские настройки и runtime results находятся в игнорируемой папке `data/`.
