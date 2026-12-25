# Переезд с Scrapoxy / Moving from Scrapoxy

[English](#english) · [Примеры / Examples](#examples)

Переносите только свои выгруженные списки и доступы, которые вам разрешено использовать. Здесь описана версия Proxy Workbench из этой рабочей копии. Импорт настроек, сессий или базы Scrapoxy и совместимость его API не предполагаются.

## Русский

### Перенос локального списка в Desktop

1. Сохраните **только свои доступы** в локальном файле UTF-8 размером
   до 2 МиБ и до 1000 записей. Подойдут [Scrapoxy Proxy List](#scrapoxy-proxy-list), строки URI, CSV
   или TSV с заголовками, массив JSON либо объект JSON с единственным
   полем `proxies`, содержащим массив. Примеры ниже. Не переносите базу,
   проект, сеансы, служебные ключи или настройки коннекторов.
2. Откройте **Источники → Переезд со Scrapoxy → Перенести свой список**.
   Чтобы сохранить данные в зашифрованном файле, предварительно откройте
   его в разделе личных прокси. Выберите локальный файл и нажмите
   **Просмотреть записи**. Файл передаётся локальному приложению.
   Предпросмотр показывает формат, поля, число записей каждого протокола,
   число доступов с паролем, повторов и ошибок. Адреса и реквизиты в
   ответ не входят. Для ошибок выводятся номера первых 50 проблемных записей.
3. При ошибке исправьте файл и откройте его заново. Полные дубликаты
   объединяются. Два разных логина на одном адресе считаются разными
   доступами. Два разных пароля для одного адреса и логина блокируют
   весь перенос. Пустая пара ячеек логина и пароля означает доступ без
   авторизации. Одна пустая ячейка из пары считается ошибкой.
4. Выберите **Только на время сеанса**, открытый **Зашифрованный файл**
   или доступное **Системное хранилище паролей**. Подтвердите право
   использовать записи, нажмите **Перенести в «Мои прокси»** и подтвердите
   выбранное хранилище. Предпросмотр действует две минуты. Новый
   предпросмотр личного списка заменяет предыдущий, в том числе в другой вкладке.
5. Сверьте число добавленных и пропущенных записей. Существующий доступ
   с тем же адресом и логином в выбранном хранилище остаётся без изменений.
   Для одновременной замены паролей и добавления записей используйте
   [сверку](#сверка-и-повторный-перенос). Новые записи
   получают метку Scrapoxy и статус «Не проверено». Приложение не начинает
   проверку, не открывает шлюз и не добавляет записи в публичную коллекцию.

### Личный и бесплатный списки в одной группе

В окне выбора отметьте сразу две локальные выгрузки, например список своих
доступов и список от бесплатного провайдера, разрешившего вам подключение.
Пределы 2 МиБ и 1 000 записей действуют на оба файла вместе. Форматы могут
различаться. Desktop проверит их за один раз. Повторы между файлами
объединяются, а конфликт паролей или ошибка в одном файле блокирует весь
импорт. Для строк второго файла прибавьте к исходному номеру смещение из
предпросмотра. При следующей сверке сохраняйте порядок файлов.

Выберите **Зашифрованный файл**, перенесите записи, сверьте совпадения
и сохраните группу. Откройте её и [проверьте обе строки](#повторная-проверка-совпавших-записей)
с определением страны. Для [разных клиентов на одном порту](#разные-клиенты-на-одном-защищённом-порту)
выберите нужные строки. У записей **Без логина у провайдера** нужна
отдельная отметка о праве использования. После изменения выбора и при
восстановлении группы подтвердите их заново. Убедитесь, что в окне
подтверждения перечислены именно нужные номера.

Цена и способ входа независимы. Бесплатный тариф может требовать пароль,
а платный доступ по IP может работать без него. На локальном порту пароль
требуется в обоих случаях. Каждый клиент закреплён за своим выходом.
Автоматической подстановки общедоступных прокси нет. Прокси может видеть
незашифрованный трафик, поэтому используйте доверенные выходы и HTTPS.

### Scrapoxy Proxy List

Если у вас сохранился ответ `sourcesfreeproxies` из собственного
коннектора **Proxy List**, выберите файл JSON с телом ответа без HTTP-заголовков.
Проверьте, что `sources` пуст и все записи `freeproxies` принадлежат вам.
Если в коннекторе есть внешние источники, Desktop отклонит файл. Сохраните
отдельным массивом JSON только те элементы `freeproxies`, которые вы
добавляли сами. Не переносите публичные списки, URL подписок или ключи.
Подходит и массив записей, сохранённый при добавлении своих адресов.

Сверьте [пример](#examples). Desktop читает протокол `type`, адрес
`address.hostname`, порт `address.port` и пару `auth.username` и
`auth.password` либо `auth: null`. Указывайте пароль буквально.
Сохраните исходное поле `key`. В версиях 4.6.2 и 4.17.4 оно выглядит
по-разному. Для сверки доступов оно не используется. Идентификаторы,
таймауты, результаты проверок и выходной IP из `fingerprint` не переносятся.
При ошибке исправьте указанный элемент массива, нумерация начинается с 1.

Для исходного текстового списка используйте по одной записи на строку.
`host:port` и `host:port:username:password` означают HTTP, пароль во
втором варианте читается буквально. Указывайте IP или полное имя хоста.
`socks://` означает SOCKS5. Запись SOCKS4 блокирует перенос, её нужно
отложить отдельно. Приложение не подменяет протокол.

### Повторная проверка совпавших записей

1. После переноса или замены паролей нажмите **Сверить все совпавшие
   записи**. Если состав не изменился, достаточно открыть файл и выбрать
   хранилище. Добавлять записи заново не нужно. Если вы ещё хотите изменить
   пароли или добавить записи, завершите эти действия до запуска проверки.
2. Сверьте номера строк и хранилище. В партию входят добавленные,
   обновлённые и прежние записи с меткой Scrapoxy, у которых совпадают
   протокол, адрес, порт, логин и пароль. Для повторов показан первый номер.
   Пропускаются другие метки, отсутствующие в файле записи и пароли,
   которые вы не заменили при расхождении. При неоднозначном совпадении
   разберите повторы в **Моих прокси**.
3. Выберите **Сохранённый профиль проверки** или введите разрешённый
   HTTP(S)-адрес без секретов. Профили создаются в **Моих прокси**.
   Для страны выхода выберите профиль с HTTPS-сервисом определения IP
   и включённым локальным определением страны. Нужна локальная база стран.
   Нажмите **Проверить все совпавшие записи** и подтвердите цель и состав.
   Отмена оставляет импорт на месте. Запуск завершает предпросмотр.
4. Следите за результатами по номерам строк. Счётчик показывает число
   проверенных из всей партии. Истёкшие доступы, карантин и минимальный
   интервал могут сократить число проверок. Ограничения провайдера и
   локальные запреты сохраняются. **Остановить проверку** прерывает
   текущий запуск. У оставшихся строк прежний успех не показывается
   как новый. История измерений доступна в **Моих прокси**.
5. Для повтора подтвердите запуск ещё раз. Выборка действует две минуты
   с переноса или исходного предпросмотра. Начатая проверка может завершиться
   позже. Если срок истёк, профиль изменился или открыт другой список,
   заново откройте файл и выберите хранилище.

### Открытие группы после перезапуска Desktop

1. При переносе выберите **Зашифрованный файл**. Нажмите **Сверить все
   совпавшие записи** и проверьте номера строк. Выберите **Сохранить группу
   в зашифрованном файле** и подтвердите замену предыдущей выборки.
   В каждом файле хранится одна группа. Для неё записываются только номера
   строк, внутренние идентификаторы доступов и их ревизии. Копии выгрузки
   и паролей в выборке нет. Для сеанса и системного хранилища эта функция
   недоступна.
2. После перезапуска откройте тот же зашифрованный файл в **Моих прокси**.
   Перейдите в **Источники → Переезд со Scrapoxy → Перенести свой список**
   и нажмите **Открыть сохранённую группу Scrapoxy**. Выбирать выгрузку
   не нужно. Номера относятся к исходному списку. Новые доступы в группу
   автоматически не попадают. Если запись удалена, изменилась её ревизия
   или метка, сверка всей группы остановится. После замены паролей из файла
   можно [восстановить привязки](#восстановление-привязок-после-замены-паролей).
   Сохранение новой группы удаляет старые привязки.
3. Открытие даёт две минуты на запуск. Сетевых запросов при открытии нет.
   Подтвердите повторную проверку или выберите для шлюза одну или
   несколько строк со свежим подтверждением страны по правилам ниже. Когда срок сверки
   истечёт, откройте сохранённую группу ещё раз.
4. Чтобы убрать выборку, остановите личный шлюз, дождитесь конца проверки,
   откройте сохранённую группу и нажмите **Забыть сохранённую группу**.
   Подтвердите удаление. Доступы и история проверок останутся в файле.

### Личная группа на постоянном порту с паролем

1. Для запуска одного доступа нужны логин и пароль, а также успешная проверка
   выхода менее 15 минут назад. Включите определение страны в профиле
   HTTPS-проверки из раздела выше. Две [локальные базы стран](../proxies/purchase-history.md#cross-check-the-measured-exit-country)
   должны подтвердить один код. До запуска Desktop укажите абсолютный
   путь ко второй базе в `PROXY_WORKBENCH_EXIT_COUNTRY_CSV`.
2. Нажмите **Сверить все совпавшие записи** после переноса или при
   просмотре того же файла в том же хранилище. Если проверка ещё свежая,
   повторять её не нужно. После новой групповой проверки доступны только
   успешно проверенные в ней строки. Остановите другой личный шлюз.
3. В поле **Проверенный доступ и страна выхода** выберите одну строку.
   Введите свободный порт от 1024 до 65535 и нажмите **Запустить защищённый
   шлюз группы**. Сверьте номер строки, страну, хранилище и порт, затем
   подтвердите запуск. Если порт занят, приложение оставит его владельцу.
4. Укажите в клиенте HTTP или SOCKS5, адрес `127.0.0.1`, выбранный порт
   и логин `workbench`. Нажмите **Показать временный пароль**. Он появится
   один раз на 30 секунд. Пароль провайдера остаётся в приложении.
   До остановки все подключения идут через выбранный доступ. Ошибка
   соединения не переключает его на другую строку или публичный пул.
   Провайдер может менять внешний IP. Страна проверяется при запуске
   по последнему замеру.
5. Нажмите **Остановить личный шлюз** и подтвердите закрытие соединений.
   В пределах двух минут с переноса или предпросмотра можно снова запустить
   шлюз с той же строкой и портом. Обновите пароль в клиенте при каждом
   запуске. Если срок сверки истёк, снова откройте файл и выберите то же
   хранилище. При закрытии панели шлюз продолжает работать, остановить
   его можно в **Моих прокси**.

### Разные клиенты на одном защищённом порту

1. Сохраните группу в зашифрованном файле и нажмите **Открыть сохранённую
   группу Scrapoxy**. Нужны как минимум две разрешённые строки со свежими
   замерами страны по правилам выше. Если их меньше, повторите проверку.
2. Включите **Назначить клиентам разные доступы**, если есть выбор режима. Отметьте от 2 до 8
   строк, укажите порт и нажмите **Запустить защищённый шлюз группы**.
   Перед подтверждением сверьте номера строк, страны и порт. Если хотя бы
   одна выбранная строка устарела, запуск всей группы отменяется.
3. Для каждого своего клиента или сеанса HTTP или SOCKS5 задайте один
   адрес `127.0.0.1` и тот же порт. В блоке нужной строки нажмите
   **Показать временный пароль**. Используйте логин этой строки, например
   `workbench-3` для строки 3, и её пароль. Пароль виден один раз
   30 секунд. У другой строки свой пароль. При перезапуске все пароли меняются.
4. Каждая пара закрепляет подключения за одним доступом. При отказе
   приложение не перебирает остальные строки. Общий лимит провайдера
   и очередь действуют на весь порт, расход по доступам учитывается отдельно.
   Внешний IP может менять сам провайдер.
5. Для каждой строки показано, до какого времени подтверждена страна.
   Через 15 минут после замера новые подключения для этой строки блокируются.
   Открытые соединения продолжают работать в пределах лимитов.
6. Для повторной проверки без перезапуска порта выберите выше **Сохранённый
   профиль проверки** с HTTPS и определением страны. В блоке нужной строки
   нажмите **Перепроверить этот выход**. Сверьте номер, исходную страну
   и адрес проверки, затем подтвердите. Это можно сделать и после истечения
   двух минут на сверку. Для нового или изменённого профиля откройте группу
   заново после остановки шлюза.
7. Во время замера новые подключения этой строки приостановлены. Если выход
   недоступен, базы расходятся или страна изменилась, строка останется
   заблокированной. Новую подтверждённую страну вы увидите рядом с исходной.
   Повторный успешный замер исходной страны даёт ещё 15 минут с теми же
   реквизитами. Очередь провайдера, минимальный интервал, карантин и лимиты
   сохраняются. Проверки запускаются вручную. Между замерами смена страны
   может остаться незамеченной. Для смены страны или состава остановите шлюз,
   заново откройте группу и подтвердите новый выбор. После закрытия панели
   остановить весь порт можно в **Моих прокси**.

### Возобновление работы клиентов после перезапуска

1. При запуске группы из 2–8 строк включите **Сохранить порт и привязки
   клиентов**. Сверьте локальные логины, строки, страны и порт в окне
   подтверждения. После успешного запуска Desktop запишет в зашифрованный
   файл порт, номера выбранных строк и ожидаемые страны. Клиентские пароли
   в файл не попадают. Запуск без флажка оставляет прежние привязки.
2. После остановки шлюза или перезапуска Desktop откройте тот же
   зашифрованный файл и нажмите **Открыть сохранённую группу Scrapoxy**.
   Сверьте список логинов и адрес. Если хотя бы одна строка недоступна
   или её страна не подтверждена свежим замером, кнопка возобновления
   недоступна. Если все замеры свежие, можно сразу перейти к шагу 5.
3. Выберите **Сохранённый профиль проверки** с HTTPS и определением страны.
   Нажмите **Перепроверить сохранённых клиентов**. Сверьте адрес проверки,
   порт, логины, номера строк и страны, затем подтвердите запуск проверки.
   Desktop проверит только назначенные строки. Остальные доступы из
   выгрузки не используются. Шлюз остаётся выключенным.
4. Дождитесь итогов. Для каждой строки обе базы должны подтвердить прежнюю
   страну в этой проверке. После остановки, пропуска строки, ошибки или
   смены страны возобновление останется заблокированным даже при повторном
   открытии файла. Проверьте срок действия, карантин, интервал и лимиты в
   **Моих прокси**. Устраните причину и повторите шаг 3 для всего набора
   клиентов. Если время сверки истекло, откройте группу заново.
5. Нажмите **Возобновить работу клиентов** и подтвердите весь список.
   Автоматического запуска нет. Desktop повторно проверит допуски и
   лимиты. При отказе одной строки или занятом порте ни один клиент
   не запустится. После запуска откройте каждый новый пароль один раз
   и обновите его в соответствующем клиенте. Порт и логины прежние.
6. Для замены привязок остановите шлюз и запустите новый состав с тем же
   флажком. Замена или удаление сохранённой группы сбрасывает привязки.

### Восстановление привязок после замены паролей

1. Остановите шлюз. В том же зашифрованном файле [замените пароли из
   обновлённого списка](#сверка-и-повторный-перенос) по одному или вместе.
   Для каждого такого изменения Desktop запоминает в файле номер исходной
   строки группы и новую ревизию доступа. После перезапуска откройте
   обновлённый список ещё раз.
2. Нажмите **Сверить все совпавшие записи**. Список должен содержать
   ровно те же доступы, что и сохранённая группа, включая строки без
   клиентов. Порядок может отличаться. Изменение адреса, протокола,
   порта или логина, неоднозначное совпадение, ручная замена пароля
   либо несовпадение паролей с выгрузкой исключают восстановление.
3. Сверьте исходные строки с заменёнными паролями, локальный порт, логины
   клиентов, страны и номера строк в обновлённом файле. Нажмите
   **Восстановить привязки клиентов после замены паролей** и подтвердите.
   Отмена оставит пароли провайдера обновлёнными, а группу заблокированной.
   **Сохранить группу в зашифрованном файле** сбросит все привязки.
4. Группа откроется без сетевых запросов. Выполните шаги 3–5 из раздела
   [о возобновлении](#возобновление-работы-клиентов-после-перезапуска).
   Обязательно перепроверьте всех сохранённых клиентов за один запуск.
   Если страна изменилась, возобновить работу нельзя. После успешной
   проверки отдельно подтвердите запуск и обновите пароли в клиентах.
   Порт и локальные логины соответствуют исходному списку.

### Проверка новых записей

Если добавлены новые записи, нажмите **Выбрать новые записи для проверки**.
В разделе **Мои прокси** откроются только добавленные при этом переносе
записи из выбранного хранилища. Все они отмечены. Номера соответствуют
исходному файлу, у повторов используется первое вхождение. Прежние записи
с меткой Scrapoxy и пропущенные совпадения в выборку не входят.

Снимите лишние отметки, укажите разрешённый HTTP(S)-адрес без секретов
и нажмите **Проверить выбранные**. Сверьте число записей, хранилище
и адрес сайта. Сетевые запросы начнутся только после отдельного
подтверждения. Отмена оставляет импортированные записи на месте.

Запустить проверку по этой выборке можно один раз в течение двух минут
после импорта. Новый предпросмотр личного списка или блокировка открытого
файла сбрасывают выборку. Если запись удалена, уже проверена или её пароль
изменился, сверяйте текущие записи вручную в **Мои прокси**. Там же можно
остановить проверку и посмотреть подробности. Сводка в окне переноса
показывает результаты выбранных строк, включая ошибки и непроверенные записи.

### Сверка и повторный перенос

Откройте свежую выгрузку тем же способом и выберите то же хранилище.
Сверка начнётся автоматически, когда в файле не останется ошибок.
Приложение сравнивает протокол, адрес, порт и логин. Если логин или
адрес изменился, новый доступ попадёт в число новых, а старый останется
в хранилище.

- **Новых** показывает, сколько доступов добавится после подтверждения.
- Для записей с меткой **Scrapoxy** отдельно показаны совпадения без
  изменений, отличия в паролях и записи, которых нет в файле.
- Совпадения с записями под другими метками пропускаются. Их пароли
  не сравниваются.

Сверка охватывает все текущие записи с меткой Scrapoxy в выбранном
хранилище. Если вы переносили несколько списков, в число отсутствующих
могут попасть записи из других списков. Сверка показывает счётчики
и номера записей с отличающимися паролями, без адресов и реквизитов.
Она не сохраняет копию выгрузки.

Если пароль отличается, выберите номер записи в файле. Для CSV, TSV
и URI это номер строки с учётом заголовка и пустых строк, для JSON —
номер элемента с единицы. Для повторов указан первый экземпляр.
Если в хранилище одной записи соответствуют несколько доступов,
сверка остановится. Разберите повторы в **Моих прокси**.

1. Чтобы сверить доступ, нажмите **Выбрать в «Моих прокси»**. Откроется
   личный список с одним отмеченным доступом, даже когда на одном адресе
   несколько логинов. Этот переход ничего не меняет. В списке можно
   вручную ввести новый пароль через **Изменить пароль**.
2. Чтобы использовать пароль из выгрузки, **до переноса новых записей**
   нажмите **Заменить пароль из файла**. Сверьте номер и хранилище
   и подтвердите замену. Отмена сохраняет прежний пароль. Действие
   доступно и без новых записей. Оно меняет только выбранный пароль,
   сохраняет заметку и лимит, сбрасывает результат прежней проверки.
   Повторную проверку при необходимости запустите в **Моих прокси**.
3. Если отличаются несколько паролей, отметьте нужные номера строк
   под кнопкой одиночной замены. Можно выбрать **Все** и снять лишние
   отметки. Нажмите **Заменить выбранные пароли из файла**. Сверьте
   хранилище, количество и точные номера строк, затем подтвердите весь
   набор один раз. Отмена сохраняет прежние пароли. Если соответствие
   неоднозначно, доступ изменился за время подтверждения или истекли
   две минуты с предпросмотра, весь набор отклоняется. Откройте файл
   заново и повторите сверку. При успешной замене сверка обновится
   автоматически. Заметки и лимиты сохранятся, результаты проверок
   сбросятся только у выбранных записей.
4. Чтобы добавить все новые записи и одновременно заменить пароли,
   выберите номер в списке, если отличается один пароль. При нескольких
   отличиях отметьте нужные строки флажками. Подтвердите право использовать
   доступы и нажмите **Добавить новые записи и заменить выбранные пароли**.
   Сверьте хранилище и оба списка номеров, затем подтвердите один раз.
   Отмена, ошибка записи, неоднозначное совпадение или устаревшая сверка
   оставляют весь набор без изменений. После успеха предпросмотр закроется.
   В число пропущенных входят только неизменённые уникальные записи файла.
   Для проверки обеих групп вместе с прежними совпадениями нажмите
   **Сверить все совпавшие записи**.
5. **Перенести в «Мои прокси»** добавляет только новые записи и завершает
   предпросмотр. Если новых записей нет, кнопка недоступна. Отсутствующие
   в файле доступы и остальные пароли сохраняются.

### Приостановка отсутствующей записи и возврат срока

1. Откройте свежий список своих доступов и выберите хранилище. До импорта
   нажмите **Показать отсутствующие и приостановленные записи**. Только
   после этого появятся личные адреса, заметки и сроки. Логины и пароли
   остаются скрытыми. Сверка охватывает все списки с меткой Scrapoxy
   в выбранном хранилище. Проверьте, что запись действительно выбыла.
2. Если на одном адресе несколько доступов с одинаковыми заметками,
   присвойте им разные заметки без секретов в **Моих прокси**. До этого
   такие записи недоступны для выбора. Записи под управлением провайдера
   пропускаются. Дождитесь окончания проверок и остановите личный шлюз
   для выбранного доступа.
3. Нажмите **Приостановить отсутствующую запись** у одного нужного
   адреса. Сверьте хранилище, заметку и дату, затем подтвердите. Для
   действующей записи приложение заменит срок на вчерашнюю дату. Новые
   проверки и запуск личного шлюза для неё станут недоступны. Пароль,
   заметка и лимит сохранятся, результат последней проверки сбросится.
   Действие не отзывает доступ у провайдера. Остальные записи не изменятся.
4. Для возврата откройте тот же список заново и повторите первый шаг.
   Подойдёт и новая выгрузка, если запись всё ещё отсутствует или
   вернулась с тем же паролем. Нажмите **Вернуть прежний срок** и
   подтвердите дату. Прочерк означает отсутствие срока. Если прежний срок
   прошёл, запись останется неактивной. Перед использованием проверьте
   восстановленный доступ. Ручная смена срока или метки отменяет возврат.

Отмена подтверждения ничего не меняет. При изменении выбранной записи
или истечении двух минут повторите просмотр. Каждое успешное действие
завершает предпросмотр. Для импорта откройте файл заново. Повторный
импорт сам по себе не приостанавливает и не восстанавливает записи.

### Перенос через обычный импорт и дальнейшая настройка

1. **Подготовьте копию списка.** Оставьте протокол, адрес, порт и, если нужны, логин и пароль. Сохраните в UTF-8, до 1000 строк и 2 МиБ за один импорт. Выберите один из [примеров](#examples). Не загружайте пароли в публичные списки.
2. **Импортируйте через «Источники → Добавить свои прокси».** Проверьте числа и отклонённые строки. Выберите хранилище ОС, открытый зашифрованный файл или «Только на время сеанса» и подтвердите импорт. Два логина на одном адресе останутся отдельными записями. Добавьте к ним разные заметки без секретов. Для смены пароля используйте отдельное действие в [«Моих прокси»](../proxies/personal.ru.md).
3. **Проверьте доступы.** Укажите разрешённый URL без секретов и проверьте выбранные строки. Для страны выхода включите локальное определение и используйте HTTPS-сервис, возвращающий один публичный IP текстом или в поле JSON `ip` либо `origin`. Нужна локальная база стран. Пустое поле означает, что страна неизвестна.
4. **Переключите один клиент.** Выберите один прошедший проверку доступ с паролем и нажмите «Запустить личный шлюз». Укажите в клиенте выданный адрес `127.0.0.1` и временный порт. Пароль провайдера использует сам шлюз. Любая программа на компьютере может подключиться без пароля. Проверьте работу до переноса остальных клиентов. Остановите шлюз, когда закончите.

**Личные доступы и публичный пул разделены.** Личный шлюз не переключается на публичные прокси при ошибке. Для ротации свежих адресов из опубликованного экспорта есть основной шлюз и [порты групп](../gateway/group-ports.md). Фильтр группы учитывает страну адреса. Локальные порты групп доступны без пароля. На основном шлюзе можно задать отдельный пароль через `PROXY_WORKBENCH_GATEWAY_TOKEN`. Для закреплённых сессий параметр CLI `gateway --session-ttl 10` задаёт срок в минутах. Сам по себе он не создаёт сессию. При отказе адрес может смениться.

**Для интеграций.** В [шаблоне экспорта](../proxies/export-templates.md) используйте `{scheme}://{host}:{port}` для адресов без реквизитов. Логин и пароль требуют явного подтверждения, после которого файл читается открытым текстом. [API Workbench](api.md) проверяет существующую коллекцию через `POST /v1/checks/check`. Используйте ключ API с правами на эту коллекцию и новый `Idempotency-Key` для каждого нового задания. Состояние доступно через `GET /v1/jobs/{id}?progress=true`. Это задание не проверяет записи из «Моих прокси».

## Examples

Сохранённый ответ Proxy List с вымышленным адресом.
Saved Proxy List response with a fictional address.

```json
{
  "sources": [],
  "freeproxies": [
    {
      "type": "http",
      "key": "edge.invalid#8080",
      "address": {"hostname": "edge.invalid", "port": 8080},
      "auth": null,
      "id": "demo:edge.invalid#8080",
      "connectorId": "demo",
      "projectId": "example",
      "timeoutDisconnected": 5000,
      "timeoutUnreachable": null,
      "fingerprint": null,
      "fingerprintError": null,
      "disconnectedTs": null
    }
  ]
}
```

Форматы Scrapoxy / Scrapoxy formats · [4.17.4 response](https://raw.githubusercontent.com/scrapoxy/scrapoxy/090f24c7d6c87770d589e120aae53caee33f6f83/packages/common/src/freeproxies/source.interface.ts) ·
[4.17.4 fields](https://raw.githubusercontent.com/scrapoxy/scrapoxy/090f24c7d6c87770d589e120aae53caee33f6f83/packages/common/src/freeproxies/freeproxy.interface.ts) ·
[4.17.4 key](https://raw.githubusercontent.com/scrapoxy/scrapoxy/090f24c7d6c87770d589e120aae53caee33f6f83/packages/common/src/freeproxies/freeproxy.helpers.ts) ·
[4.6.2 key](https://raw.githubusercontent.com/scrapoxy/scrapoxy/a339ba48bd19cef32d570107bea07956ee01e5ab/packages/common/src/freeproxies/freeproxy.helpers.ts)

Пример локального JSON. Две записи используют разные формы полей.
Укажите протокол явно. Поддерживаются HTTP, HTTPS, SOCKS5 и SOCKS5h.

Example local JSON. The two records use different field layouts.
Specify HTTP, HTTPS, SOCKS5 or SOCKS5h explicitly.

```json
[
  {
    "type": "http",
    "address": {"hostname": "edge.invalid", "port": 8080},
    "auth": {"username": "demo-a", "password": "sample@one"}
  },
  {
    "protocol": "socks5h",
    "host": "second.invalid",
    "port": 1080
  }
]
```

Для CSV и плоского JSON / CSV and flat JSON fields:

| Поле / Field | Допустимые названия / Accepted names |
| --- | --- |
| Протокол / Protocol | `protocol`, `type`, `scheme` |
| Адрес / Host | `host`, `hostname`, `ip`, `address` |
| Порт / Port | `port` |
| Логин / Username | `username`, `user`, `login` |
| Пароль / Password | `password`, `pass` |

Задавайте каждое поле один раз. В JSON также допустимы `address` в виде
`host:port`, отдельные URI и объекты с единственным полем `proxy` со
значением URI. Неизвестные поля отклоняются. В таблицах используйте
запятую, точку с запятой или табуляцию. В URI экранируйте реквизиты,
в отдельных полях вводите их буквально.

Use each field once. JSON also accepts an `address` in `host:port` form,
URI strings and single-field objects with a `proxy` URI. Unknown fields
are rejected. Use commas, semicolons or tabs in tables. Percent-encode
credentials in URIs and keep them literal in separate fields.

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

### Import a local list in Desktop

1. Export only the private accounts you control. Choose a UTF-8 list of
   up to 1,000 records and 2 MiB. Use [Scrapoxy Proxy List](#import-a-scrapoxy-proxy-list), URI lines, a labeled CSV or TSV
   table, a JSON array, or a JSON object containing only a `proxies` array.
   Do not select a database, session, project or connector configuration.
2. Open **Sources → Move from Scrapoxy → Import my exported list**.
   Unlock an encrypted file first if you intend to use it. Select the file
   and choose **Review records**. The local app receives the file contents.
   The preview reports fields, protocol counts, authenticated entries,
   duplicates and up to 50 issues by record number. It omits endpoints
   and credentials.
3. Fix all rejected entries before importing. Exact duplicates collapse.
   Distinct logins on one endpoint remain separate. Different passwords for
   one endpoint and login block the whole import. Leave both credential
   cells empty for an unauthenticated entry.
4. Choose **This session only**, an unlocked **Encrypted file** or an
   available **System password store**. Confirm that you may use these
   accounts, choose **Import to My proxies** and confirm the destination.
   A preview expires after two minutes. Another private import preview
   replaces it, even in a different window.
5. Review the added and skipped counts. Existing logins on the same
   endpoint in that store keep their passwords. To replace passwords
   and add new accounts together, see [Compare and reimport](#compare-and-reimport-a-fresh-list).
   New records are labeled Scrapoxy and start unchecked.
   Import starts no connection tests or gateways and changes no public pool.

### Mix personal and free lists in one group

Select two local files together, for example your own accounts and a list
from a free service that has authorized your use. Both files together must
fit within 2 MiB and 1,000 records. Their formats can differ. Desktop removes
exact duplicates across the files. A password conflict or invalid record in
either file prevents the entire import. For a line in the second file, add
the offset shown in the preview to its original number. Keep the file order
when repeating the review.

Select **Encrypted file**, import, review matching accounts and save the
group. Reopen it and [check both records](#repeat-a-check-for-all-matching-accounts)
with exit lookup enabled. [Assign clients on one port](#assign-clients-to-different-accounts-on-one-protected-port).
Select the records and explicitly authorize any listed as **No upstream
login**. Changing the selection or resuming the group requires fresh
confirmation. Check the line numbers in the final dialog.

Price and authentication are independent. Free plans can require a login
and paid IP-based accounts can work without one. Every local client still
needs a password. Each stays on the selected account. Workbench never
substitutes a public proxy automatically. Choose trusted providers and
use HTTPS because the upstream can read unencrypted traffic.

### Import a Scrapoxy Proxy List

If you saved a `sourcesfreeproxies` response from your own **Proxy List**
connector, choose the JSON response body without HTTP headers. Check that
`sources` is empty and you own every entry in `freeproxies`. Desktop
rejects responses with external sources. In that case, save only the
entries you added yourself from `freeproxies` as a separate JSON array.
Keep public lists, subscription URLs and API keys out of the file.
An array saved when adding your own addresses also works.

Compare your file with the [example](#examples). Desktop reads `type`,
`address.hostname`, `address.port` and either `auth.username` and
`auth.password` or `auth: null`. Use literal passwords. Keep the original
`key`. Its format varies between 4.6.2 and 4.17.4. Desktop ignores it
when matching accounts. IDs, timeouts, test results and exit IPs from
`fingerprint` stay out of the private store. For rejected records,
count array items starting at 1.

For the original text list, use one entry per line. Both `host:port` and
`host:port:username:password` imply HTTP, with a literal password in
the second form. Use an IP address or fully qualified hostname.
`socks://` means SOCKS5. Set SOCKS4 entries aside before importing.
Desktop rejects these entries and blocks the import without changing
the protocol.

### Repeat a check for all matching accounts

1. After importing or replacing passwords, choose **Review all matching
   accounts**. For an unchanged list, just review the file and select the
   store. Complete any further additions and password changes before starting.
2. Verify the store and record numbers. The group includes new, updated
   and existing Scrapoxy accounts matching the protocol, host, port,
   login and password. Duplicates use the first occurrence. Other labels,
   missing entries and unresolved password differences are excluded.
   Resolve ambiguous matches in **My proxies** first.
3. Pick a **Saved check profile** or enter an authorized HTTP(S) URL
   without secrets. Create profiles in **My proxies**. To measure exit
   country, use a profile with HTTPS IP echo and local country lookup.
   A local country database is required. Choose **Check all matching
   accounts** and confirm the destination and group. Canceling keeps the
   import intact. Starting a check closes the preview.
4. Follow the results by record number. Progress counts checks completed
   out of the entire group. Expired accounts, quarantine and minimum
   intervals can reduce that number. Provider limits and local blocks
   still apply. **Stop check** cancels the current run. Unfinished records
   never display a previous pass as a new result. Measurements are saved
   in the usual **My proxies** history.
5. Confirm each repeat separately. The selection lasts two minutes from
   import or the original preview. A running check can finish later.
   After expiry, a profile change or opening another list, review the
   file again and select the store.

### Reopen a group after restarting Desktop

1. Import into the **Encrypted file**. Choose **Review all matching
   accounts** and verify the record numbers. Choose **Save group in
   encrypted file** and confirm replacing any previous selection.
   Each encrypted file can hold one group. The selection stores only
   record numbers, internal account IDs and revisions. It contains no copy
   of the export or credentials. Session and system stores are ineligible.
2. After restarting Desktop, unlock the same file in **My proxies**.
   Go to **Sources → Move from Scrapoxy → Import my exported list**
   and choose **Open saved Scrapoxy group**. No export is needed.
   Numbers refer to the original list. Later additions stay outside the
   group. A missing account, changed revision or different label blocks
   the whole group. After password replacements from a file you can
   [restore assignments](#restore-assignments-after-password-changes).
   Saving a new group clears existing assignments.
3. Opening the group starts a two-minute review without network requests.
   Confirm a fresh check or select one or more accounts with recent
   verified exit country evidence for the gateway as described below. If the review
   expires, open the saved group again.
4. To remove the selection, stop the private gateway, wait for any check
   to finish, open the saved group and choose **Forget saved group**.
   Confirm removal. The file keeps the accounts and their check history.

### Use a private group on a fixed port with a password

1. Use a password-protected account with a successful exit check less
   than 15 minutes old. Enable exit lookup in the HTTPS check profile
   described above. Both [local country databases](../proxies/purchase-history.md#cross-check-the-measured-exit-country)
   must agree. Set `PROXY_WORKBENCH_EXIT_COUNTRY_CSV` to the absolute path
   of the second database before opening Desktop.
2. Choose **Review all matching accounts** after import or when reviewing
   the same file in the same store. A recent check works without another
   network request. After a new group check only records successfully
   checked in that run qualify. Stop any other private gateway first.
3. Under **Verified account and exit country**, select one record.
   Enter a free port from 1024 to 65535 and choose **Start protected group
   gateway**. Confirm the record number, country, store and port. If the
   port is busy, the existing listener stays in place.
4. Configure your HTTP or SOCKS5 client with `127.0.0.1`, that port and
   username `workbench`. Choose **Show temporary password**. It appears
   once for 30 seconds. The provider password stays in the app. Every
   connection stays on that account until you stop the gateway, even after
   a failure. There is no public fallback. The provider can change the
   external IP. Desktop checks the latest measured country at startup.
5. Choose **Stop private gateway** and confirm closing connections.
   Within two minutes of import or preview, you can start again with
   the same record and port. Update the client password on every start.
   After the review expires, reopen the file and select the same store.
   Closing the panel leaves the gateway running. You can still stop it
   from **My proxies**.

### Assign clients to different accounts on one protected port

1. Save the group in the encrypted file and choose **Open saved Scrapoxy
   group**. At least two authorized accounts need recent country
   checks as described above. Repeat the check if fewer qualify.
2. Enable **Assign clients to different accounts** if shown. Select 2–8 records,
   enter the port and choose **Start protected group gateway**. Confirm
   the record numbers, countries and port. One stale selection prevents
   the entire group from starting.
3. Use `127.0.0.1` and the same port for each HTTP or SOCKS5 client or
   session you control. Choose **Show temporary password** under the
   desired record. Enter its username, such as `workbench-3` for line 3,
   and its password. Each password appears once for 30 seconds, belongs
   to one record and changes on every start.
4. Each pair pins connections to one account. A refusal never triggers
   another choice. All accounts share the provider limit and queue.
   Usage is metered separately per account. The provider can change the
   external IP.
5. Each record shows when its country check expires. After 15 minutes
   the account stops accepting new connections. Existing connections
   continue within their limits.
6. To refresh one record without restarting the port, select a **Saved
   check profile** with HTTPS and exit country lookup above the records.
   Choose **Recheck this exit** under the record and confirm the line,
   original country and check URL. This also works after the two-minute
   review expires. To use a new or edited profile, stop the gateway and
   reopen the group.
7. New connections for that account pause during the check. An unreachable
   exit, conflicting databases or a different country keeps them paused.
   A newly confirmed country appears alongside the original. Confirming
   the original country again grants another 15 minutes with the same
   credentials. The provider queue, minimum interval, quarantine and
   limits still apply. Checks are manual. A country change between checks
   can go undetected. To accept a different country or account, stop the
   gateway, reopen the group and confirm a new selection. If you close the
   panel, you can still stop the entire port in **My proxies**.

### Resume saved clients after a restart

1. When starting a group of 2–8 records, enable **Save port and client
   assignments**. Check the local usernames, lines, countries and port
   before confirming. After a successful start, Desktop stores the port,
   selected line numbers and expected countries in the encrypted file.
   Client passwords stay out of the file. Starting without this option
   leaves previous assignments intact.
2. After stopping the gateway or restarting Desktop, unlock the same file
   and choose **Open saved Scrapoxy group**. Review the usernames and
   address. If any record is unavailable or lacks a recent check confirming
   its saved country, the resume button is disabled. If all records are
   ready, you can skip to step 5.
3. Select a **Saved check profile** with HTTPS and exit country lookup.
   Choose **Recheck saved clients**. Verify the check URL, port, usernames,
   line numbers and countries before confirming the check. Desktop checks
   only the assigned records. Other accounts from the export receive no
   requests. The gateway stays off.
4. Wait for the final results. Both databases must confirm each saved
   country in this run. A stop, skipped record, error or country change
   keeps resume blocked even after reopening the file. Check expiry,
   quarantine, minimum interval and limits in **My proxies**. Resolve the
   cause and repeat step 3 for the complete set of clients. If the review
   expires, open the saved group again.
5. Choose **Resume saved clients** and confirm the entire list. The gateway
   never starts automatically. Desktop checks eligibility and limits again.
   One rejected account or an occupied port prevents the whole group from
   starting. Reveal each new password once and update the corresponding
   client. Keep the same port and usernames.
6. To replace assignments, stop the gateway and start a new selection
   with the same option enabled. Replacing or forgetting the saved group
   clears its assignments.

### Restore assignments after password changes

1. Stop the gateway. In the same encrypted file, [replace passwords from
   the updated list](#compare-and-reimport-a-fresh-list) individually or
   together. Desktop records the original group line and the new account
   revision in the file for each replacement. After a restart, review the
   updated list again.
2. Choose **Review all matching accounts**. Include exactly the saved
   group, including accounts with no client assigned. Order can change.
   A changed address, protocol, port or username, an ambiguous match,
   a manual password change or a password that still differs from the
   export prevents recovery.
3. Review the original lines with password changes, local port, client
   usernames, countries and corresponding lines in the updated list.
   Choose **Restore client assignments after password changes** and
   confirm. Canceling keeps the new provider passwords and leaves the
   group blocked. **Save group in encrypted file** clears all assignments.
4. Desktop opens the group without sending requests. Follow steps 3–5
   under [resuming clients](#resume-saved-clients-after-a-restart).
   All saved clients must pass together. A changed country blocks resume.
   Confirm startup separately and update each client's password. The port
   and local usernames stay as originally saved.

### Check the newly added accounts

If the import added accounts, choose **Review new accounts for checking**.
**My proxies** opens with only the accounts added by this import in the
chosen store. All are selected. Numbers refer to the original file, using
the first occurrence of duplicates. Earlier Scrapoxy entries and skipped
matches are excluded.

Clear any unwanted rows, enter an authorized HTTP(S) URL without secrets
and choose **Check selected**. Review the count, store and URL. Network
requests start only after this separate confirmation. Canceling leaves
the imported accounts in place.

Start a check from this selection once within two minutes of import.
A new private import preview or locking the open encrypted file clears
the selection. If an account has been removed, checked or had its password
changed, review the current accounts manually in **My proxies**. You can
also stop a check and inspect individual results there. The batch summary
covers the selected rows, including failures and unchecked accounts.

### Compare and reimport a fresh list

Review the new export and select the same private store. Once all file
errors are fixed, selecting the destination starts a comparison. The app
matches protocol, host, port and login. A different login or address
counts as a new account. The old account stays in the store.

- **New** counts accounts that will be added after confirmation.
- For accounts labeled **Scrapoxy**, separate counts show unchanged
  entries, different passwords and accounts missing from the file.
- Matches under other labels are skipped without comparing passwords.

The comparison covers all current Scrapoxy-labeled entries in the selected
store. If you imported several lists, the missing count can include entries
from those other lists. The comparison shows counts and record numbers
for password differences. It omits addresses and credentials and saves
no copy of the export.

For a password difference, choose a file record number. CSV, TSV and URI
numbers count lines including headers and blank lines. JSON items start at
1. Duplicates use the first occurrence. If several saved accounts match
one record, comparison stops. Review duplicates in **My proxies**.

1. To inspect the account, choose **Select in My proxies**. The private
   list opens with just the matching account selected, even when multiple
   logins share an address. This changes nothing. To enter a password
   manually, use **Change password** in that list.
2. To use the exported password, choose **Replace password from file**
   **before importing new accounts**. Verify the record number and store,
   then confirm. Cancel to keep the previous password. This works even
   when there are no new accounts. Only the selected password changes.
   The note and limit stay in place. The previous check result resets.
   Start a fresh check in **My proxies** if needed.
3. If several passwords differ, tick the record numbers below the
   single replacement button. You can choose **All** and clear unwanted
   rows. Choose **Replace selected passwords from file**. Review the
   store, count and exact record numbers, then confirm the whole set
   once. Cancel to keep all previous passwords. If a match is ambiguous,
   an account changes during confirmation or the two-minute preview expires,
   the entire set is rejected. Review the file again. After a successful
   replacement the comparison refreshes automatically. Notes and limits
   stay in place. Only the selected accounts lose their previous check results.
4. To add all new accounts and replace passwords together, select the
   record number in the dropdown for a single difference. For several
   differences, tick the rows you want. Confirm you may use these accounts
   and choose **Add new accounts and replace selected passwords**. Review
   the store and both lists of record numbers, then confirm once. Canceling,
   a write failure, an ambiguous match or a stale comparison leaves the whole
   set unchanged. Success closes the preview. The skipped count includes
   only unique file records left unchanged. Choose **Review all matching
   accounts** to check additions, replacements and existing matches together.
5. **Import to My proxies** only adds new accounts and ends the preview.
   With no new accounts the button stays disabled. Missing accounts and
   all other passwords are kept.

### Pause a missing account and restore its expiry

1. Review a fresh export of your own accounts and select the store.
   Before importing, choose **Show missing and paused accounts**. This
   reveals private addresses, notes and dates. Logins and passwords stay
   hidden. Check that the account really left your inventory. Other
   Scrapoxy lists in this store can also be absent from the file.
2. If accounts share an address and a note, give them distinct notes
   without secrets in **My proxies** first. Those accounts stay out of
   the selection until you can tell them apart. Provider-managed accounts
   are skipped. Wait for checks to finish and stop the private gateway
   for the account.
3. Choose **Pause missing account** beside one active account. Review
   the store, note and dates, then confirm. Its expiry changes to yesterday,
   preventing new checks and private gateway starts. The password, note
   and limit stay in place. The latest check result resets. This leaves
   the provider account and other saved entries unchanged.
4. To undo, review the same file and repeat step 1. A newer export works
   too if the account is still missing or has returned with the same
   password. Choose **Restore previous expiry** and confirm the date.
   A dash means no expiry. A date already in the past leaves the account
   inactive. Check the restored account before use. Manually changing the
   expiry or provider label cancels the saved restoration.

Canceling leaves the store unchanged. Review the file again if the selected
account changes or the two-minute preview expires. Each successful action
ends the preview. Reopen the file to import. Reimporting alone never
pauses or restores accounts.

### Generic import and next steps

Use a copy of your own exported list and accounts you are authorized to use. This guide describes the current source checkout. It assumes no compatibility with Scrapoxy configuration files, saved sessions, databases or API calls.

1. **Prepare the file.** Keep the protocol, host, port and any required username and password. Use UTF-8, up to 1,000 lines and 2 MiB per import. Choose either [example format](#examples). Keep credentials out of public feeds.
2. **Open Sources → Add my proxies.** Review counts and rejected lines. Select the OS vault, an unlocked encrypted file or **This session only** and confirm. Two logins on the same endpoint remain separate. Use distinct notes without secrets to tell them apart. Update an existing password with **Change password** in [My proxies](../proxies/personal.md).
3. **Check the selected accounts.** Use an authorized URL without secrets. For exit country, enable local lookup and use an HTTPS target that returns one public IP as text or in a JSON field named `ip` or `origin`. This requires a local country database. A blank country means unknown.
4. **Switch one client first.** Select one passing account with credentials and choose **Start private gateway**. Use the displayed `127.0.0.1` address and temporary port. The gateway handles provider authentication. Any application on your computer can use this listener without a password. Test the client before switching others. Stop the listener when finished.

**Private accounts and public pools stay separate.** A failed private connection never falls back to public proxies. For rotation across fresh published addresses, use the main gateway or [group ports](../gateway/group-ports.md). Group country filters use the endpoint country. Local group ports require no password. For one password-protected main gateway, set `PROXY_WORKBENCH_GATEWAY_TOKEN` before launch. For sticky sessions, the CLI option `gateway --session-ttl 10` sets the lifetime in minutes. It does not create a session by itself. Failover can change the address.

**For integrations.** Use `{scheme}://{host}:{port}` in an [export template](../proxies/export-templates.md) for addresses without credentials. Including login details requires explicit confirmation and produces a readable plaintext file. The [Workbench API](api.md) checks an existing collection with `POST /v1/checks/check`. Use an API key scoped to that collection and a fresh `Idempotency-Key` for each new job. Poll `GET /v1/jobs/{id}?progress=true` for progress. This job does not check entries from **My proxies**.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).

Не получилось? Спросите ИИ или напишите проекту в [Telegram](https://t.me/david1799) или на [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
