# Changelog / История изменени
й

The format follows Keep a Changelog and s
emantic versioning.

## [Unreleased]

- **ZeroOmega и логин прокси.** Пример [zeroomega.py](examples/converters/zeroomega.py) превращает строки `proxies.txt` в файл, который ZeroOmega восстанавливает. Логин HTTP-прокси сохраняется в профиле, а строку SOCKS с логином пример пропускает: в Chrome у SOCKS нет поля для логина. Строки с портом 0 тоже пропускаются.
- **ZeroOmega proxies with a login.** The example [zeroomega.py](examples/converters/zeroomega.py) turns `proxies.txt` lines into a file ZeroOmega restores. An HTTP proxy login is kept in the profile, while a SOCKS line with a login is skipped, since Chrome has no login field for SOCKS. Lines with port 0 are skipped too.

## [4.4
.0] — 2026-12-26

**Интернет, ко�
�орый чинится сам, и подк�
�ючение, которое не прыга
ет.**

**Главное**

- **Вернут
ь интернет после любого V
PN.** Программа находит, чт
о осталось от другого VPN �
�ли прокси, показывает сп
исок и по вашему согласи�
� возвращает как было. Ес�
�ь и ответы на коды ошибо�
� VPN в Windows. [По шагам](docs/star
t/fix-internet.ru.md)
- **Подключен�
�е быстрее примерно на че
тверть и спокойнее.** Так 
вышло в проверке 4.3.1 и 4.4.0
 одновременно, по 15 подкл
ючений. Если сайт не пуск
ает сервер, программа бе�
�ёт другой, а не обрывает 
связь. Она больше не прыг
ает между бесплатными се
рверами туда и обратно, а
 кнопкой можно узнать, чт
о тормозит: сервер, ваша �
�еть или сам сайт. [Подроб
нее](docs/vpn/site-fit.ru.md)
- **Android 
держит защиту.** Адрес не 
выглядывает при переход�
� с Wi-Fi на мобильный интер
нет, а после сна связь во�
�вращается сама. Робот ме
няет сеть, обрывает связ�
� и ищет запросы мимо VPN н�
� Android 10 и 16. Приложение го
тово к Android 17.
- **«Включён 
ли VPN?»** [Страница](https://prox
yworkbench.com/vpn-check.ru.html) одной 
кнопкой показывает, каку
ю страну и адрес видят са
йты. До нажатия она никог
о не спрашивает и ничего 
не хранит.
- **Расширение �
�ля браузера умеет тольк�
� один сайт или вкладку.** 
Правила из SwitchyOmega и ZeroOmega
 переносятся одной кнопк
ой, видно, что о вас узнаю
т сайты. [Как поставить](do
cs/start/extension.ru.md)
- **Файл для
 вашего роутера.** Для OpenWr
t, Keenetic, MikroTik, ASUS, GL.iNet и FRITZ
!Box программа готовит нас
тройку со своим сервером
 и команды, чтобы вернуть
 как было. [По шагам](docs/star
t/home-router.ru.md)

**Остальное**


- **Четырнадцать новых ин
струкций.** Для [планшета]
(docs/start/tablet.ru.md), [старого iP
hone](docs/start/iphone-old.ru.md), [Apple TV
](docs/start/apple-tv.ru.md), [раздачи
 VPN с Android](docs/start/android-hotspot-v
pn.ru.md), [сервера в нужной с
тране](docs/start/free-vpn-by-country.ru
.md), [прокси для Telegram](docs/sta
rt/free-telegram-proxy.ru.md), [VPN в ком
пании](docs/start/use-at-work.ru.md) и 
другие.
- **Одна страница �
�з разных стран.** Стран с�
�ало больше, и один слома�
�ный прокси больше не обр
ывает сравнение.
- **Свой �
�писок прокси.** Одна кома
нда находит живые, их стр
ану, скорость и подмену с
айтов. [Инструкция](docs/proxi
es/proxy-checker.ru.md)
- **Платный п
рокси только там, где бес
платный не справился.** С 
дневным пределом и счётч
иком сбережённого. Снача
ла выключено. [Подробнее]
(docs/gateway/gateway-rotation.ru.md)
- **Т�
�левизор через домашний V
PN** показывает знак «VPN ра
ботает», когда всё получ�
�лось. Есть и [дополнение 
для Home Assistant](docs/start/home-assist
ant-vpn.ru.md).
- **Программиста�
�.** Docker и Playwright через VPN, п�
�окси для PowerShell и Excel, спи�
�ок узлов, куда ходит про�
�рамма. [Инструкция](docs/auto
mation/developer-tools.ru.md)
- **Робот 
проверяет ещё Instagram, Reddit �
� поиск Google** и считает, ск
олько раз за день скачал�
� список серверов.

**The inter
net that repairs itself, and a connection tha
t does not jump.**

**The main things**

- **
Get the internet back after any VPN.** The ap
p finds what another VPN or proxy has left be
hind, shows the list and, when you agree, put
s everything back. It also explains the error
 codes of VPNs in Windows. [Step by step](doc
s/start/fix-internet.md)
- **Connecting takes
 about a quarter less time and is calmer.** T
hat came out when 4.3.1 and 4.4.0 were checke
d at the same moment, 15 connections each. Wh
en a site refuses one server, the app takes a
nother one and does not drop the connection. 
It no longer jumps to and fro between free se
rvers, and a button tells what is slow: the s
erver, your network or the site itself. [More
](docs/vpn/site-fit.md)
- **Android keeps its
 protection.** Your address does not show whi
le the phone changes from Wi-Fi to mobile dat
a, and after sleep the connection comes back 
by itself. A robot changes networks, cuts the
 connection and looks for requests beside the
 VPN on Android 10 and 16. The app is ready f
or Android 17.
- **“Is the VPN on?”** One
 button on a [page](https://proxyworkbench.co
m/vpn-check.html) shows which country and add
ress websites see. It asks nobody before you 
press it and keeps nothing.
- **The browser e
xtension can take one site or one tab only.**
 Rules from SwitchyOmega and ZeroOmega move w
ith one button, and you see what sites learn 
about you. [How to install](docs/start/extens
ion.md)
- **A file for your router.** For Ope
nWrt, Keenetic, MikroTik, ASUS, GL.iNet and F
RITZ!Box the app prepares the settings with y
our own server, and the commands that put thi
ngs back. [Step by step](docs/start/home-rout
er.md)

**The rest**

- **Fourteen new guides
.** For [a tablet](docs/start/tablet.md), [an
 old iPhone](docs/start/iphone-old.md), [Appl
e TV](docs/start/apple-tv.md), [sharing the V
PN from Android](docs/start/android-hotspot-v
pn.md), [a server in one country](docs/start/
free-vpn-by-country.md), [a proxy for Telegra
m](docs/start/free-telegram-proxy.md), [a VPN
 at work](docs/start/use-at-work.md) and othe
rs.
- **One page from many countries.** There
 are more countries now, and one broken proxy
 no longer ends the comparison.
- **Your own 
list of proxies.** One command finds the live
 ones, their country, speed and forged sites.
 [Guide](docs/proxies/proxy-checker.md)
- **A
 paid proxy only where a free one has failed.
** With a daily limit and a counter of what y
ou saved. Off at first. [More](docs/gateway/g
ateway-rotation.md)
- **A TV behind the VPN o
f the home** shows the sign “VPN is working
” once it does. There is an [app for Home A
ssistant](docs/start/home-assistant-vpn.md) t
oo.
- **For developers.** Docker and Playwrig
ht through the VPN, a proxy for PowerShell an
d Excel, a list of the hosts that a program t
alks to. [Guide](docs/automation/developer-to
ols.md)
- **The robot checks Instagram, Reddi
t and Google search as well** and counts how 
often the list of servers is downloaded in a 
day.

## [4.3.1] — 2026-12-26

- **Подк
лючение стало быстрее пр
имерно на пятую часть.** Т
ак вышло в проверке обеи�
� версий одновременно, по
 15 подключений. Программ�
� больше не ждёт серверов
, которые молчат, один мё�
�твый адрес не задержива�
�т остальные, а ядро VPN пр�
�веряется один раз за под
ключение.
- **На карте вид�
�ы и сделанные идеи.** Их м
ожно найти по названию и 
по номеру. [Открыть карту
](https://proxyworkbench.com/roadmap.html)
- 
**Телевизоры.** Новые стра
ницы: [какой способ подой
дёт вашему телевизору](doc
s/start/tv-brands.ru.md), [Samsung и LG](doc
s/start/tv-samsung-lg.ru.md), [Fire TV](docs/
start/fire-tv.ru.md).

- **Connecting takes a
bout a fifth less time.** That came out when 
both versions were checked at the same moment
, 15 connections each. The app no longer wait
s for servers that stay silent, one dead addr
ess does not hold up the others, and the core
 of the VPN is checked once for each connecti
on.
- **The map shows finished ideas too.** L
ook for them by name or by number. [Open the 
map](https://proxyworkbench.com/roadmap.html)

- **Televisions.** New pages: [which way fit
s your TV](docs/start/tv-brands.md), [Samsung
 and LG](docs/start/tv-samsung-lg.md), [Fire 
TV](docs/start/fire-tv.md).

## [4.3.0] — 2
026-12-25

**Дом, машина и банк
 без сбоев. Связь, котора�
� не рвётся.**

**Главное**

-
 **Сервер умер, а вы почти 
не заметили.** Запасной с�
�рвер уже проверен и ждёт
. Программа переходит на 
него примерно за три сек�
�нды. [Подробнее](docs/vpn/intern
et-connection.ru.md)
- **Android: машин�
�, сообщения и звонки раб�
�тают вместе с VPN.** Android Auto
, чаты RCS и звонки по Wi-Fi м�
�жно пустить мимо VPN одни�
� ответом. Банки, платежи 
и кабинеты продавцов не �
�дут через чужой сервер. �
� списке исключений тепе�
�ь видны все приложения. [
Подробнее](docs/start/phone-android.
ru.md)
- **Кнопка «Раздать VPN 
телевизору» на главном э
кране телефона.** Раньше �
�ё приходилось искать.
- **
VPN на весь дом: своё прави
ло для каждого устройств
а.** При обрыве телевизор 
может идти напрямую, а ос
тальные остаются закрыт�
�ми. Есть детский режим и 
меньше рекламы на телеви
зоре. Видно, какое устрой
ство правда идёт через VPN
. [По шагам](docs/start/home-gateway.r
u.md)
- **VPN сам включается в 
чужих сетях.** Для ноутбу�
�а в кафе, гостинице или а
эропорту. Сначала выключ
ено. [Как включить](docs/vpn/in
ternet-connection.ru.md)
- **Установк
а одной командой** в Windows, 
macOS и Linux. Скрипт сам выби�
�ает файл и сверяет его к�
�нтрольную сумму. [По шаг�
�м](docs/start/connect.ru.md#one-command)
- 
**Одна страница из разных
 стран.** Узнайте, где отк�
�ывается страница и кака�
� там цена. Программа мож�
�т проверять её каждый ча
с и сообщить об изменени�
�. [Как это работает](docs/prox
ies/page-from-countries.ru.md)

**Остал�
�ное**

- **Нужные сайты нах
одятся быстрее.** Програм
ма помнит серверы, через 
которые они недавно откр
ывались, и начинает с них
. Список хранится только 
на вашем компьютере.
- **П�
�окси для инструментов р�
�зработчика одной команд
ой.** `proxy-workbench tools on` настр
аивает git, npm, pip, Docker, VS Code �
� другие программы, `tools off
` возвращает как было. [Ин
струкция](docs/automation/developer-t
ools.ru.md)
- **Открытый отчёт.*
* Сколько живут бесплатн�
�е серверы и как часто пр�
�кси подменяют сайты, вид
но [на сайте](https://proxyworkbench
.com/report.ru.html).
- **Свой серве
р снова становится главн
ым.** Если на время помог �
�ужой сервер, программа в
ернётся на ваш, как тольк
о он ответит.
- **Обновлен�
�е на Windows.** Программа узн
аёт свой подписанный уст
ановщик, даже если систе�
�а дополнила его названи�
� пробелами.
- **Замена клю
ча WARP** снова работает, ко
гда старый ключ удаляетс
я через прокси.
- **Нельзя 
ставить программы?** На с�
�ранице загрузки рядом с 
обычным файлом стоят вер
сия, которую просто откр�
�вают, и [расширение для б
раузера](docs/start/extension.ru.md).

- **Ответы на частые вопро
сы.** Как [выключить или у�
�алить любой VPN](docs/start/turn-o
ff-vpn.ru.md), как [отменить по�
�писку](docs/start/cancel-vpn-subscripti
on.ru.md), что делать, если [п�
�дключено, а ничего не от�
�рывается](docs/start/connected-but-n
othing-opens.ru.md).
- **Карта всех 
функций и планов.** На [од�
�ой странице](https://proxyworkbenc
h.com/roadmap.html) видно, что уже
 есть и что будет дальше, 
версия за версией.

**The home
, the car and the bank without trouble. A con
nection that does not break.**

**The main th
ings**

- **A server dies, and you hardly not
ice.** A spare server has been checked alread
y and waits. The app changes to it in about t
hree seconds. [More](docs/vpn/internet-connec
tion.md)
- **Android: the car, messages and c
alls work together with the VPN.** One answer
 lets Android Auto, RCS chats and Wi-Fi calls
 go past the VPN. Banks, payments and seller 
accounts do not go through a stranger’s ser
ver. The list of exceptions now shows all app
s. [More](docs/start/phone-android.md)
- **Th
e button “Give the VPN to a TV” on the ma
in screen of the phone.** Before, one had to 
look for it.
- **VPN for the whole home: a ru
le for each device.** When the VPN drops, the
 TV may go directly while the others stay clo
sed. There is a kids mode, and there are fewe
r ads on the TV. You see which device really 
goes through the VPN. [Step by step](docs/sta
rt/home-gateway.md)
- **The VPN turns itself 
on in unfamiliar networks.** For a laptop in 
a café, a hotel or an airport. Off at first.
 [How to turn it on](docs/vpn/internet-connec
tion.md)
- **Install with one command** on Wi
ndows, macOS and Linux. The script picks the 
file and checks its checksum. [Step by step](
docs/start/connect.md#one-command)
- **One pa
ge from many countries.** See where a page op
ens and what it costs there. The app can chec
k it every hour and tell you about a change. 
[How it works](docs/proxies/page-from-countri
es.md)

**The rest**

- **The sites you need 
are found sooner.** The app remembers the ser
vers that have opened them lately and begins 
with these. The list stays on your computer.

- **A proxy for developer tools with one comm
and.** `proxy-workbench tools on` sets up git
, npm, pip, Docker, VS Code and others, `tool
s off` gives back what was there. [Guide](doc
s/automation/developer-tools.md)
- **An open 
report.** How long free servers live and how 
often proxies forge websites stands [on the w
ebsite](https://proxyworkbench.com/report.htm
l).
- **Your own server comes first again.** 
When a stranger’s server has helped out, th
e app returns to yours as soon as it answers.

- **Updates on Windows.** The app recognises
 its own signed installer also when its name 
is padded with spaces.
- **A new WARP key** c
an be made again when the old one is removed 
through a proxy.
- **You may not install prog
rams?** The download page offers a version th
at you just open and the [browser extension](
docs/start/extension.md) beside the usual fil
e.
- **Answers to frequent questions.** How t
o [turn off or remove any VPN](docs/start/tur
n-off-vpn.md), how to [cancel a subscription]
(docs/start/cancel-vpn-subscription.md), what
 to do when [it is connected but nothing open
s](docs/start/connected-but-nothing-opens.md)
.
- **A map of all functions and plans.** [On
e page](https://proxyworkbench.com/roadmap.ht
ml) shows what is there and what comes next, 
version by version.

## [4.2.0] — 2026-12-2
5

**Больше устройств, бол�
�ше ясности и починка тог
о, что тихо не работало.**


**Главное**

- **Телефон пр�
�вильно проверяет Gemini.** П
риложение для Android всегд�
� отвечало, что Gemini не отк
рывается, даже когда он о
ткрывался.
- **Прокси, кот�
�рые подменяют сайты, бол
ьше не попадают в список.
** Некоторые бесплатные п
рокси показывали поддел�
�ную Википедию или Steam. Те
перь их отбрасывают и на�
� список, и телефон, и про�
�рамма на компьютере. Сво
й прокси можно проверить
 отдельной галочкой.
- **«�
�олько эти программы чер�
�з VPN» (Windows и Linux).** Отметь�
�е браузер, и через VPN пой�
�ёт только он. Если связь 
оборвётся, остановятся т
олько отмеченные програ�
�мы. [Подробнее](docs/start/whole-
computer.ru.md)
- **Видно, где отк
рываются ChatGPT, Claude, Gemini и C
opilot.** Робот проверяет эт�
� каждые три часа. На [стр�
�нице серверов](https://proxywork
bench.com/servers.ru.html) видны стр�
�ны, а программа сразу на�
�инает с подходящих.
- **Пр
иложение на Android ставитс�
� по кабелю.** Кнопка в про
грамме для компьютера ве
дёт по четырём шагам и са
ма выбирает нужный файл. 
[По шагам](docs/start/phone-android.ru
.md#by-cable)
- **«Не получилось
? Напишите нам».** Кнопка �
�сть в программе и на тел�
�фоне, аккаунт GitHub не нуж�
�н. Вы видите весь текст д
о отправки, адресов и клю
чей в нём нет.
- **Ваш iPhone: �
�дин подходящий способ.** 
[Страница](docs/start/iphone.ru.md) �
�адаёт не больше трёх воп
росов и показывает шаги.

- **VPN на весь дом: пристав�
�а, телевизор, iPhone.** Мален
ький компьютер с Linux разд
аёт VPN тем, у кого своего �
�ет: на устройстве меняют
ся только адрес шлюза и DN
S. Если сервер пропал, тра
фик этих устройств остан
авливается, а не идёт мим
о. IPv6 в роутере нужно вык�
�ючить: он проходит мимо �
�люза. [По шагам](docs/start/home-
gateway.ru.md)

**Остальное**

- **�
�вязь не теряется при сме
не серверов.** Если прове�
�ка попадала ровно в тот �
�иг, когда программа меня
ла список, она могла на с�
�кунду забыть текущий се�
�вер или зря написать, чт�
� рабочих серверов нет.
- *
*«Весь компьютер» остаёт
ся закрытым, когда нет ни
 одного сервера.** Раньше 
программа не могла собра
ть это состояние и пробо�
�ала снова каждую секунд�
�.
- **VPN для Docker (`compose.vpn.yml`) 
запускается.** Docker запрещ
ал ядру VPN стартовать из �
�ременной папки контейне
ра.
- **Android: понятно, почем
у файл не ставится.** Стар
ому телефону страница за
грузки сразу говорит, чт�
� нужен Android 10. В инструкц�
�и есть ответ на частые с�
�общения телефона при ус�
�ановке.
- **Раздача VPN с те
лефона отказывает самом�
� телефону на любом его а�
�ресе.** Другое приложени�
� на том же телефоне не во
йдёт через неё в VPN. За ка�
�дым таким входом теперь 
следит тест.
- **«Кто что в
идит».** Живая схема в инс
трукции [«Насколько это �
�езопасно?»](docs/start/is-it-safe.r
u.md) показывает, что видят
 провайдер, владелец сер�
�ера и сайт.
- **iPhone без ком
пьютера одним нажатием.**
 Ссылка **Hiddify** на страниц
е серверов сама добавляе
т список страны, а Hiddify об
новляет его каждые шесть
 часов. [По шагам](docs/start/iph
one-without-computer.ru.md)
- **Каждую 
ночь программу проверяю�
� на настоящих серверах.**
 Так мы раньше узнаём, ес�
�и что-то перестало работ
ать.
- **Сайт понятнее и по
лнее.** Каждая страница п�
�реработана для телефона
, планшета и компьютера.
-
 **Готовые прокси для Squid �
� таблица Markdown.** Примеры [
squid.py](examples/converters/squid.py) и [m
arkdown.py](examples/converters/markdown.py) 
сделали помощники проек�
�а. Описание для Grafana и ра�
�ширения для браузера то�
�е дополнили они.
- **Мелоч
и в программе.** Кнопка «С
копировать» на странице 
«Шлюз» видна в светлой т�
�ме, включённый переключ�
�тель снова зелёный, подс
казки «Для ИИ-сервисов» �
�ереведены на все языки, �
�линные подписи не заход�
�т на поля.

**More devices, more clar
ity, and repairs of what quietly did not work
.**

**The main things**

- **The phone check
s Gemini correctly.** The Android app always 
said that Gemini does not open, even when it 
did.
- **Proxies that forge websites no longe
r get into the list.** Some free proxies show
ed a forged Wikipedia or Steam. Our list, the
 phone and the desktop app drop them now. A t
ick of its own checks your own proxy.
- **“
Only these programs through the VPN” (Windo
ws and Linux).** Mark the browser, and only t
he browser goes through the VPN. When the con
nection drops, only the marked programs stop.
 [More](docs/start/whole-computer.md)
- **You
 see where ChatGPT, Claude, Gemini and Copilo
t open.** A robot checks it every three hours
. The [servers page](https://proxyworkbench.c
om/servers.html) names the countries, and the
 app begins with the right ones.
- **The Andr
oid app installs by cable.** A button in the 
desktop app leads through four steps and pick
s the right file by itself. [Step by step](do
cs/start/phone-android.md#by-cable)
- **“It
 did not work? Write to us”.** The button i
s in the desktop app and on the phone, no Git
Hub account is needed. You see the whole text
 before anything is sent, and there are no ad
dresses or keys in it.
- **Your iPhone: one w
ay that fits.** The [page](docs/start/iphone.
md) asks at most three questions and shows th
e steps.
- **VPN for the whole home: console,
 TV, iPhone.** A small Linux computer gives t
he VPN to devices that have none: only the ga
teway address and DNS change on the device. W
hen no server answers, the traffic of these d
evices stops and does not go past the VPN. Tu
rn IPv6 off in the router: it goes past the g
ateway. [Step by step](docs/start/home-gatewa
y.md)

**The rest**

- **The connection is no
t lost when the servers change.** When a chec
k came in the very moment in which the app re
placed the list, it could forget the present 
server for a second, or say without a reason 
that no server works.
- **The whole computer 
stays closed when there is no server at all.*
* The app could not build that state before a
nd tried again every second.
- **The VPN for 
Docker (`compose.vpn.yml`) starts.** Docker d
id not let the core of the VPN start from the
 temporary folder of the container.
- **Andro
id: it is clear why the file does not install
.** The download page tells an old phone at o
nce that Android 10 is needed. The guide has 
an answer to the usual messages of the phone 
during the installation.
- **Sharing the VPN 
from the phone refuses the phone itself on ea
ch of its addresses.** Another app on the sam
e phone does not get into the VPN through it.
 A test watches every such door now.
- **“W
ho sees what”.** A living picture in the gu
ide [How safe is it?](docs/start/is-it-safe.m
d) shows what the provider, the owner of the 
server and the site see.
- **An iPhone withou
t a computer, with one tap.** The link **Hidd
ify** on the servers page adds the list of a 
country by itself, and Hiddify renews it ever
y six hours. [Step by step](docs/start/iphone
-without-computer.md)
- **The app is tried wi
th real servers every night.** So we learn so
oner when something has stopped working.
- **
The website is clearer and more complete.** E
very page was reworked for phones, tablets an
d computers.
- **Proxies for Squid and a Mark
down table.** Helpers of the project made the
 examples [squid.py](examples/converters/squi
d.py) and [markdown.py](examples/converters/m
arkdown.py). They also added to the notes abo
ut Grafana and the browser extension.
- **Sma
ll things in the app.** The Copy button on th
e Gateway page is visible in the light theme,
 a switch that is on is green again, the note
s under “For AI services” speak every lan
guage of the app, long captions no longer lie
 over their fields.

## [4.1.1] — 2026-12-2
5

**Исправления и новый с�
�йт.**

**Главное**

- **Новый 
сайт и главная страница �
�а GitHub.** Сайт сделан зано�
�о и открывается по адрес
у [proxyworkbench.com](https://proxyworkbenc
h.com/index.ru.html), прежние ссыл
ки сами ведут туда. Главн
ая страница на GitHub тоже о
бновлена.
- **«Скрывать мо
й адрес» не ошибается се�
�вером.** Если соединение 
менялось ровно в тот миг,
 когда программа проверя
ла новый сервер, ответ др
угого сервера мог достат
ься новому. Теперь такой 
ответ отбрасывается, и с�
�рвер спрашивают ещё раз.

- **Windows: занятый файл не м
ешает.** Антивирус или др�
�гая программа на долю се
кунды занимает файл. Ран�
�ше из-за этого могло не с
охраниться изменение ил�
� не завершиться обновле�
�ие. Теперь программа про
бует ещё раз.
- **Разрешен�
�е больше не теряется.** Е�
�ли разрешить публичные �
�ерверы в ту секунду, ког�
�а поиск уже заканчивалс�
� ни с чем, программа для �
�омпьютера сразу ищет сн�
�ва. Раньше приходилось н
ажимать кнопку ещё раз.
- 
**Больше банков под защит
ой.** Адрес программы для 
ваших скриптов и браузер
ов, `127.0.0.1:8899`, не пускает �
�ерез чужие бесплатные п�
�окси ещё 55 адресов банко
в Германии, Испании, Итал
ии, Польши, Франции и Япо�
�ии. [Список](docs/vpn/finance-domain
-sources.md)
- **Условия исполь�
�ования.** Новая страница 
[простыми словами](docs/terms.
ru.md) говорит, чьи это серв
еры, кто за что отвечает �
� куда писать. Ссылка ест�
� в программе, в приложен�
�и и внизу сайта.

**Осталь
ное**

- **Страница «Купить
 свой VPN»** открывается на
 языке программы, а не то�
�ько на русском и английс
ком.
- **Окошко расширения
 для групп прокси** говор�
�т по-английски, а в русск
ом браузере по-русски.
- **
Проверка файлов для устр
ойств не ошибается на ст�
�рте.** Программа, которая
 ещё запускалась, изредк�
� получала отметку «нет о
твета». Теперь её сразу с
прашивают ещё раз.
- **Инс�
�рукции понятнее.** Двена�
�цать главных страниц ср�
�зу говорят, для чего они,
 и не пропускают шагов. П�
�реводы на 22 языка сверен
ы с английским текстом, н
еверные названия кнопок 
и одно неверное предупре
ждение исправлены.
- **Мож
но убрать свой сервер из 
нашего списка.** Если хоз�
�ин сервера попросит, адр
ес больше не попадёт в сп
исок, который публикует �
�роект.
- **Прокси для Telegram
.** Пример [telegram.py](examples/conve
rters/telegram.py) превращает сп�
�сок SOCKS5 в ссылки, которы�
� Telegram открывает сам. Нас�
�ройки для Home Assistant перев�
�дены на хинди.
- **Прокси �
�ля Xray.** Пример [xray.py](examples
/converters/xray.py) превращает с�
�исок прокси HTTP и SOCKS5 в на
стройки для Xray.
- **Загруз�
�а файлов через местный ш
люз.** Новое [руководство]
(docs/gateway/download-tools.md) показы
вает, как пустить `wget`, `curl
`, `aria2` и `yt-dlp` через адрес 
программы и не оставлять
 пароль в строке запуска.

- **Больше примеров.** [Ruby �
� Selenium](docs/automation/clients-other-lan
guages.md) через местный шлюз
, [предупреждения для Promet
heus](integrations/grafana/README.md#alerts) 
и [список всех примеров](e
xamples/README.md). Для перевода �
�а китайский есть [словар
ик](docs/development/glossary/zh.md).

**Re
pairs and a new website.**

**The main things
**

- **A new website and front page on GitHu
b.** The website is new and stands on [proxyw
orkbench.com](https://proxyworkbench.com/) (o
ld links lead there by themselves). The front
 page on GitHub is new as well.
- **“Hide m
y address” does not mix servers up.** When 
the connection changed in the very moment in 
which the app checked a new server, the new o
ne could get the answer of another. Such an a
nswer is thrown away now and the server is as
ked again.
- **Windows: a file that is held i
s no obstacle.** An antivirus or another prog
ram holds a file for a fraction of a second. 
Before, a change could stay unsaved or an upd
ate unfinished because of it. The program tri
es again now.
- **A permission is no longer l
ost.** If you allow public servers in the ver
y second when a search is ending with nothing
, the computer program looks again at once. B
efore, you had to press the button once more.

- **More banks are protected.** The address 
of the program for your scripts and browsers,
 `127.0.0.1:8899`, keeps 55 more bank address
es in France, Germany, Italy, Japan, Poland a
nd Spain away from the free proxies of strang
ers. [The list](docs/vpn/finance-domain-sourc
es.md)
- **Terms of use.** A new page says [i
n plain words](docs/terms.md) whose servers t
hese are, who answers for what and where to w
rite. The app, the phone app and the site lin
k to it.

**The rest**

- **The page “Buy y
our own VPN”** opens in the language of the
 program, not only in Russian and English.
- 
**The popup of the extension for groups of pr
oxies** speaks English, and Russian in a Russ
ian browser.
- **The check of files for devic
es is not wrong at the start.** A program tha
t was still starting sometimes got the mark �
��no answer”. It is asked again at once now
.
- **Clearer guides.** The twelve most impor
tant pages say at once what they are for and 
skip no step. The translations into 22 langua
ges were compared with the English text, wron
g names of buttons and one wrong warning are 
corrected.
- **Your server can leave our list
.** When the owner of a server asks for it, t
he address no longer enters the list that the
 project publishes.
- **Proxies for Telegram.
** The example [telegram.py](examples/convert
ers/telegram.py) turns a list of SOCKS5 proxi
es into links that Telegram opens by itself. 
The options for Home Assistant are translated
 into Hindi.
- **Proxies for Xray.** The exam
ple [xray.py](examples/converters/xray.py) tu
rns a list of HTTP and SOCKS5 proxies into a 
config for Xray.
- **Download helpers through
 the local gateway.** A new [guide](docs/gate
way/download-tools.md) shows how to send `wge
t`, `curl`, `aria2` and `yt-dlp` through the 
address of the program without leaving the pa
ssword in the command line.
- **More examples
.** [Ruby and Selenium](docs/automation/clien
ts-other-languages.md) through the local gate
way, [alerts for Prometheus](integrations/gra
fana/README.md#alerts) and [a list of all exa
mples](examples/README.md). Translators of Ch
inese have [a glossary](docs/development/glos
sary/zh.md).

## [4.1.0] — 2026-12-24

**П
онятно, что происходит: к
акие есть страны и серве�
�ы, что проверяется сейча
с и что открывается.**

**Н�
� телефоне**

- **Страны без
 загадок.** Видно, сколько
 серверов работает и ско�
�ько их в списках, когда с
писки обновлены и почему
 стран становится больше
. Четыре порядка: быстрые
, по алфавиту, больше сер�
�еров, по частям света.
- **
Все серверы страны.** До 20
 найденных серверов с от�
�ликом и временем провер�
�и. Можно перейти на любо�
�, поставить звёздочку, о�
�ключить или найти ещё, н�
� прерывая подключение.
- 
**Что открывается.** Прило
жение проверит YouTube, Telegram
, Instagram, ChatGPT и другие чере
з текущий сервер, а для з�
�крытого поищет подходящ
ий.
- **Закрытые сети.** Вид
но, открывает ли сеть тол
ько разрешённые сайты и �
�отов ли запас серверов. �
�апас собирается одной к�
�опкой.
- **Раздать VPN одни�
� кодом.** Второй телефон �
�ли планшет сканирует QR-к
од с экрана и видит шаги �
�ля себя на своём языке. Н
а телевизоре, приставке �
�ли компьютере впишите а�
�рес и порт. На втором тел
ефоне с приложением рабо
тают и звонки с играми. Т�
�лько те устройства, кото
рые вы разрешили, и тольк
о через сервер. [Как подк�
�ючить](docs/start/tv-console-router.ru.
md)
- **Игры и звонки.** Видн�
�, как быстро отвечает се�
�вер и сколько пакетов те
ряется. Одна кнопка срав�
�ивает несколько серверо
в и берёт самый быстрый. �
�ерез VPN можно пустить то�
�ько игру.
- **Выбор по зад�
�че.** Видео, звонки, игры �
�ли нейросети: приложени�
� проверит несколько сер�
�еров и возьмёт подходящ�
�й, не обрывая подключени
е.
- **Пауза** на 5, 15 или 60 м�
�нут для банка или магази
на: VPN включится сам. Ещё �
�ожно отключить его чере�
� час.
- **Под рукой:** кнопк
а на главный экран телеф�
�на, «Другой сервер» и «П�
�уза» в уведомлении, посл
едние страны на главной.

- **Все страницы выстроен�
� одинаково** и помещаютс�
� на маленьком экране.
- **�
�од подключения** показан
 четырьмя шагами. После н
еудачи остаётся одна кно
пка, которая поможет, ост
альное рядом под «Другие
 способы».
- **Новый адрес 
по времени.** Приложение �
�амо меняет сервер кажды�
� 10, 30 или 60 минут и перекл
ючается, только когда но�
�ый уже отвечает.
- **VPN сам
 включается в чужом Wi-Fi.** 
Дома, если хотите, выключ
ается. Названия сетей и м
есто приложение не узнаё
т. [Как настроить](docs/start/ph
one-android.ru.md)
- **Незаметное �
�риложение.** Другой знач�
�к и имя на главном экран�
�, вход по отпечатку или к
оду телефона, кнопка «Ст�
�реть всё».
- **Перенести н
а другой телефон.** Свои с
ерверы, звёздочки и наст�
�ойки переезжают одним к�
�дом, файлом или по Wi-Fi, по
д одноразовой фразой.
- **�
�сё ли в порядке.** Одна кн
опка проверяет телефон, �
�еть и приложение и говор
ит, что исправить первым.

- **Серверы готовы заране
е.** После первого запуск�
� приложение само читает 
списки, а по мобильной се
ти берёт только один кор�
�ткий.
- **Обрывы почти не �
�аметны.** Если сервер зам
олчал, приложение пример
но через три секунды уже 
работает через другой, и 
открытые страницы догру�
�аются сами. Раньше на эт�
� уходило около одиннадц�
�ти секунд. Оно замечает �
� сеть, которая обрывает �
�оединения после первых �
�илобайт.
- **Легче.** Списк
и открываются быстрее, п�
�мять больше не растёт, п�
�дключение не теряется п�
�и смене сети.

**На компью
тере**

- **Страны** устроен
ы так же, как на телефоне:
 порядок, страница стран�
�, до 50 серверов, «Найти е�
�ё» рядом с подключением.

- **Замолчавший сервер бо
льше не заметен.** Програ�
�ма переходит на другой п
римерно за четыре секунд
ы. Раньше уходило до полу
минуты.
- Под большой кно�
�кой написано, что програ
мма делает сейчас. В поко
е картинка больше не наг�
�ужает процессор.
- **«Все�
�да скрывать мой адрес»** 
строже: без подключения �
�рограмма не скачивает с�
�иски сама, а сначала спр�
�шивает.

**Для всех**

- **Пр
оверенный список.** GitHub к�
�ждые три часа проверяет 
открытые списки и выклад
ывает серверы и бесплатн
ые прокси, которые ответ�
�ли, с их настоящей стран�
�й. Приложение и программ
а читают его первым и всё
 равно проверяют каждый �
�ервер у вас.
- **«Закрытая
» защита.** Новый уровень 
на телефоне и на компьют�
�ре: бесплатный сервер, а 
за ним сеть Cloudflare. Владел
ец сервера не видит, каки
е сайты вы открываете, а C
loudflare не видит ваш адрес. 
[Как она устроена](docs/vpn/dou
ble-protection.ru.md)
- **Жёсткие се
ти.** Больше запасных пут�
�й к спискам и к именам са
йтов, подложные адреса о�
�брасываются, сеть без UDP 
не тратит время на лишни�
� проверки, а после часов�
�го отключения связи при�
�ожение пробует снова са�
�о.
- **Списки с подписью.** 
Если GitHub закрыт и список 
пришёл с зеркала, прилож�
�ние и программа берут ег
о только с нашей подпись�
�. Первыми идут серверы, к
оторые дольше живут и бы�
�трее отвечают.
- **Провер�
�а сервера.** Видно, прове�
�ена ли подлинность серв�
�ра. Проверенные серверы 
выбираются чаще, можно б�
�ать только их.
- **Много л�
�дей сразу.** У каждого те�
�ефона и компьютера свой 
порядок серверов, поэтом
у люди не толпятся на одн
ом.
- **Новый вид.** Светлая
 тема сделана заново: утр
еннее озеро, белая бумаг�
�, глубокий изумруд. Тёмн�
�я стала глубже и спокойн
ее. На компьютере, на тел�
�фоне, на сайте и в расшир
ении.
- **Безопасность.** П�
�иложение, программа, рас
ширение и сборка провере
ны заново, найденные сла�
�ые места закрыты. Регист
рация WARP, сделанная чере�
� сервер, и удаляется тол�
�ко через сервер.
- **24 язы�
�а** в приложении для Android,
 на сайте, на главной стр�
�нице GitHub и в расширении (
в программе для компьюте
ра их 12). Новые: фарси, ара
бский, хинди, индонезийс�
�ий, вьетнамский, корейск
ий, урду, бенгальский, уз�
�екский, казахский, азерб
айджанский и бирманский.

- **[Живая страница](https://pr
oxyworkbench.com/servers.ru.html)** с кар
той мира: какие серверы и
 прокси работают сейчас, 
в каких странах и как мен
яется список.
- **[Расшире�
�ие для браузера](docs/start/ext
ension.ru.md)** для компьютера, 
где нельзя ставить прогр
аммы. Готовый архив лежи�
� на сайте, в магазинах бр
аузеров расширения пока 
нет.
- **Лицензия.** Програ�
�ма для компьютера тепер�
� под AGPL-3.0, приложение дл�
� Android остаётся под GPL-3.0. Д
ля обычных людей ничего �
�е меняется. Свою версию �
�ожно и продавать, если е�
� код открыт под той же ли
цензией: [COPYRIGHT.md](COPYRIGHT.md#r
u).
- **Пример для истории п
роверок.** [Блокнот Jupyter](ex
amples/notebooks/history.ipynb) на выду
манных данных рисует дол
ю успешных проверок, вре�
�я ответа и проверки без �
�сного результата.


**You see
 what is going on: which countries and server
s there are, what is being checked and what o
pens.**

**On the phone**

- **Countries with
out riddles.** You see how many servers work,
 how many are in the lists, when the lists we
re renewed and why more countries appear. Fou
r orders: fastest first, by name, most server
s, by region.
- **All servers of a country.**
 Up to 20 servers with their speed and the ti
me of the check. Change to any of them, give 
it a star, switch it off, or find more withou
t interrupting the connection.
- **What opens
.** The app checks YouTube, Telegram, Instagr
am, ChatGPT and others through the present se
rver and looks for another one when something
 does not open.
- **Closed networks.** You se
e whether the network opens only approved sit
es and whether the reserve of servers is read
y. One button collects it.
- **Share the VPN 
with one code.** Another phone or a tablet sc
ans the QR code from the screen and sees the 
steps for itself in its own language. On a TV
, a console or a computer, type the address a
nd the port. A second phone with the app gets
 calls and games as well. Only devices that y
ou allow, and only through the server. [How t
o connect](docs/start/tv-console-router.md)
-
 **Games and calls.** You see how fast the se
rver answers and how many packets are lost. O
ne button compares several servers and takes 
the fastest. You can send only the game throu
gh the VPN.
- **What for.** Video, calls, gam
es or AI: the app checks several servers and 
takes the one that fits, without interrupting
 the connection.
- **A pause** of 5, 15 or 60
 minutes for a bank or a shop: the VPN comes 
back by itself. It can also turn off in an ho
ur.
- **Close at hand:** a button for the hom
e screen of the phone, “Another server” a
nd “Pause” in the notification, the count
ries used last on the main page.
- **All page
s are built the same way** and fit a small sc
reen.
- **Connecting** is shown in four steps
. After a failure there is one button that he
lps, the rest is under “Other ways”.
- **
A new address by the clock.** The app changes
 the server every 10, 30 or 60 minutes by its
elf, and only when the next one answers alrea
dy.
- **The VPN turns on by itself in a stran
ge Wi-Fi.** At home it turns off, if you wish
. The app does not learn the names of network
s or your location. [How to set it up](docs/s
tart/phone-android.md)
- **An app that does n
ot stand out.** Another sign and name on the 
home screen, a lock with the fingerprint or c
ode of the phone, and “Erase everything”.

- **Move to another phone.** Your own server
s, stars and settings move with one code, a f
ile or over Wi-Fi, under a one-time phrase.
-
 **Is everything all right.** One button chec
ks the phone, the network and the app and say
s what to repair first.
- **Servers are ready
 in advance.** After the first start the app 
reads its lists by itself. On mobile data it 
takes only one short list.
- **A lost server 
hardly shows.** When a server falls silent, t
he app works through another one after about 
three seconds, and open pages go on loading b
y themselves. It took about eleven seconds be
fore. The app also notices a network that cut
s connections after their first kilobytes.
- 
**Lighter.** Lists open faster, memory no lon
ger grows, and a change of the network does n
ot lose the connection.

**On the computer**


- **Countries** work as on the phone: orders
, a page for each country, up to 50 servers, 
“Find more” beside the connection.
- **A 
silent server hardly shows.** The program cha
nges to another one after about four seconds.
 It took up to half a minute before.
- A line
 below the big button says what the app is do
ing. At rest the picture no longer keeps the 
processor busy.
- **“Always hide my address
”** is stricter: without a connection the p
rogram no longer downloads lists by itself an
d asks first.

**For everybody**

- **A check
ed list.** Every three hours GitHub checks th
e open lists and publishes the servers and fr
ee proxies that answered, with their real cou
ntry. The phone and the computer read it firs
t and still check each server on your side.
-
 **“Sealed” protection.** A new level on 
the phone and on the computer: a free server 
and the network of Cloudflare behind it. The 
owner of the server does not see which sites 
you open, and Cloudflare does not see your ad
dress. [How it works](docs/vpn/double-protect
ion.md)
- **Hard networks.** More spare ways 
to the lists and to the names of sites, forge
d addresses are refused, a network without UD
P costs no time on useless checks, and after 
an hour without any connection the app tries 
again by itself.
- **Signed lists.** When Git
Hub is closed and a list comes from a mirror,
 the phone and the computer take it only with
 our signature. Servers that live longer and 
answer faster come first.
- **The identity of
 a server.** You see whether it was checked. 
Checked servers are chosen more often, and yo
u can use only them.
- **Many people at once.
** Each phone and computer has its own order 
of servers, so people do not crowd on one.
- 
**A new look.** The light theme is made anew:
 a lake in the morning, white paper, deep eme
rald. The dark one is deeper and calmer. On t
he computer, on the phone, on the website and
 in the extension.
- **Security.** The app, t
he program, the extension and the build were 
reviewed again, and the weak places that were
 found are closed. A WARP registration that w
as made through a server is also deleted only
 through a server.
- **24 languages** in the 
Android app, on the site, on the front page o
f GitHub and in the extension (the computer p
rogram has 12). New: Persian, Arabic, Hindi, 
Indonesian, Vietnamese, Korean, Urdu, Bengali
, Uzbek, Kazakh, Azerbaijani and Burmese.
- *
*[The live page](https://proxyworkbench.com/s
ervers.html)** with a map of the world: which
 servers and proxies work now, in which count
ries, and how the list changes.
- **[The brow
ser extension](docs/start/extension.md)** for
 a computer on which programs cannot be insta
lled. A ready archive is on the website, the 
browser stores do not have it yet.
- **Licenc
e.** The computer program is now under AGPL-3
.0, the Android app stays under GPL-3.0. Noth
ing changes for ordinary people. You may also
 sell your own version, as long as its source
 is open under the same license: [COPYRIGHT.m
d](COPYRIGHT.md).
- **An example for the hist
ory of checks.** [A Jupyter notebook](example
s/notebooks/history.ipynb) with invented data
 draws pass rates, response times and checks 
without a clear result.

## [4.0.0] — 2026-
12-23

**Бесплатный VPN и бесп
латные прокси в одной пр�
�грамме. Одна кнопка, без 
регистрации.**

Откройте �
�рограмму и нажмите **Под�
�лючить**. Она сама ищет б�
�сплатный сервер. На комп
ьютере она сначала прове
ряет, что через него откр
ываются заблокированные
 сайты, на телефоне, что ч
ерез него есть интернет, 
и только потом подключае
т вас. Есть свой прокси? В
ставьте строку от продав
ца, и он всегда будет пер�
�ым. [С чего начать](https://git
hub.com/DavidVoitenko/proxy-workbench/blob/v4
.0.0/docs/start/choose.ru.md).

**VPN**

- **
Одна кнопка на компьютер
е и на Android.** Если сервер �
�ерестал отвечать, прогр�
�мма сама перейдёт на сле
дующий. Серверы других л�
�дей включаются только с 
вашего согласия.
- **Стран
ы.** Выберите страну или о
ставьте «Самая быстрая».
 Программа показывает ст
рану и то, как быстро отв�
�чает сервер, и предупреж
дает, когда сайты видят в
аш настоящий адрес.
- **Ве�
�ь компьютер или только н
ужное.** Все программы, вы
бранные сайты или всё, кр
оме банка. [Как выбрать](ht
tps://github.com/DavidVoitenko/proxy-workbenc
h/blob/v4.0.0/docs/start/whole-computer.ru.md
).
- **iPhone без нашего прило�
�ения.** Три способа, всё г
отовит компьютер, а теле�
�он сканирует один код. [П
одключить iPhone](https://github.com
/DavidVoitenko/proxy-workbench/blob/v4.0.0/do
cs/start/phone-iphone.ru.md).
- **Двойн�
�я защита.** Соединение ид
ёт через два сервера в ра
зных странах: первый не в
идит, какие сайты вы откр
ываете, второй не знает в
ашего адреса. Есть и уров
ень через Tor. Это медленн�
�е обычного.
- **Ваш адрес �
�од контролем.** Отметьте 
**Всегда скрывать мой адр
ес**, и сайты не откроются
, пока программа не убеди
тся, что они видят адрес �
�ервера, а не ваш. Страниц
а **Скорость и чистота** п�
�оверит скорость, утечки 
и чёрные списки.
- **Рекла�
�а и слежка** блокируются,
 пока вы подключены. Это �
�ключается одним переклю
чателем.
- **Нейросети.** П�
�ограмма проверяет, пуск�
�ют ли ваш адрес ChatGPT, Claude,
 Gemini, Copilot, Grok, Perplexity, DeepSeek,
 Midjourney и Mistral, и находит с�
�рвер, с которым пускают. 
[Подробнее](https://github.com/David
Voitenko/proxy-workbench/blob/v4.0.0/docs/sta
rt/ai-services.ru.md).
- **Сети, где �
�ткрываются только некот
орые сайты.** Там уже ниче
го не скачать, поэтому пр
ограмма заранее хранит з
апас живых серверов и пр�
�бует его в любой сети с о
граничениями. Разрешённ�
�е сайты она знает пока д�
�я трёх стран, в остальны�
� ответ может быть неясны
м. [Как подготовиться](https
://github.com/DavidVoitenko/proxy-workbench/b
lob/v4.0.0/docs/start/allowed-sites-only.ru.m
d).
- **Когда обычный VPN заб�
�окирован:** обход без сер
вера, маскировка соедине
ния, Tor, Cloudflare WARP, туннели 
через DNS и TURN.

**Прокси**

- 
**Кнопка «Найти» начинае�
� с лучшего.** 20 рабочих пр
окси нашлись за 4–5 секун
д, в версии 3.3.3 на это ухо�
�ило 10–31 (наш замер на до�
�ашнем интернете). Сначал
а читаются 13 лучших спис�
�ов и проверяются адреса,
 которые назвали сразу н�
�сколько из них. Всего вк�
�ючено 112 живых списков, п
овторы программа убирае�
� сама. Если интернет не у
спевает, проверка замедл
яется.
- **VPN через прокси.*
* Назовите сайты. Програм
ма найдёт бесплатные про
кси или возьмёт ваши, про
верит эти сайты и только 
тогда подключится. Прокс
и, пойманный на подмене с
ертификата, отбрасывает�
�я. [Как это работает](https:/
/github.com/DavidVoitenko/proxy-workbench/blo
b/v4.0.0/docs/start/free-proxies-vpn.ru.md).

- **Прокси в любом виде.** В
ставьте то, что прислал п
родавец: строку, таблицу,
 карточку или ссылку Telegra
m. Если прокси не работае�
�, программа назовёт прич
ину. [Подключить свой про
кси](https://github.com/DavidVoitenko/prox
y-workbench/blob/v4.0.0/docs/start/own-proxy.
ru.md).
- **Один адрес для про
грамм и скриптов.** Адрес,
 логин и пароль вводятся 
один раз. Он может сам ме�
�ять прокси при ошибках и
ли по времени, а по вашей 
просьбе сразу. Есть выгр�
�зка для антидетект-брау�
�еров и прокси с множеств
ом адресов IPv6 своего сер�
�ера. [Один адрес](https://github
.com/DavidVoitenko/proxy-workbench/blob/v4.0.
0/docs/start/one-address.ru.md).

**Для о
пытных**

- **Свой сервер** �
�дной командой. Им пользу
етесь только вы, это безо
паснее бесплатного. [Нас�
�роить](https://github.com/DavidVoitenko
/proxy-workbench/blob/v4.0.0/docs/start/own-s
erver.ru.md).
- **Помочь близком
у:** поделиться своим инт�
�рнетом или передать про�
�рамму без интернета. [Ка�
� это сделать](https://github.com/D
avidVoitenko/proxy-workbench/blob/v4.0.0/docs
/start/help-relatives.ru.md).

**И ещё**


- **О рисках прямо.** Стран
ица **Насколько это безоп
асно?** говорит, что видит
 чужой сервер и чего чере
з него не делать. [Подроб�
�ее](https://github.com/DavidVoitenko/proxy
-workbench/blob/v4.0.0/docs/start/is-it-safe.
ru.md). Нужен VPN, которым пол
ьзуетесь только вы? [Что �
� где купить](https://github.com/Dav
idVoitenko/proxy-workbench/blob/v4.0.0/docs/s
tart/buy-own-vpn.ru.md).
- **Обновляе
тся сама** на компьютере �
� телефоне: скачивает нов
ую версию с GitHub, сверяет �
�ё и ставит. Это можно вык
лючить.
- Новый вид: чёрна
я тема, новая иконка, 12 яз
ыков на компьютере и в оп
исании, 18 на телефоне.
- П�
�сле перезагрузки подклю
чение может вернуться са
мо: отметьте **Подключать
ся при включении компьют
ера**. На Mac состояние вид�
�о в меню у часов, в Windows т�
�кой значок сначала нужн�
� включить.
- Сетевой комп
онент Mihomo уже внутри заг�
�узок для Windows, Mac и Linux: пе�
�вое подключение ничего �
�е скачивает и работает т
ам, где GitHub закрыт.
- Прог�
�амма в покое почти не на�
�ружает компьютер и откр�
�вается даже с повреждён�
�ой базой или заполненны�
� диском.
- **Проверка спис
ков в GitHub Actions.** Действие 
проверяет список прокси 
или ваш прокси-сервер пр�
�мо в репозитории и делае
т значок с настоящими чи�
�лами. [Как это сделать](htt
ps://github.com/DavidVoitenko/proxy-workbench
/blob/v4.0.0/docs/automation/github-action.ru
.md).

**Честно.** Бесплатные
 серверы и прокси принад�
�ежат незнакомым людям: н
е вводите через них паро�
�и и не открывайте банк. С
 бесплатным прокси или б�
�з сервера ваш интернет-п
ровайдер по-прежнему вид
ит, какие сайты вы открыв
аете. Не получилось? Спро
сите ИИ или [напишите в п�
�ддержку проекта](https://githu
b.com/DavidVoitenko/proxy-workbench/discussio
ns).

**A free VPN and free proxies in one ap
p. One button, no account.**

Open the app an
d press **Connect**. It looks for a free serv
er by itself. On the computer it first checks
 that blocked sites open through it, on the p
hone that the internet works through it, and 
only then connects you. Have your own proxy? 
Paste the line from the seller, and it always
 goes first. [Start here](https://github.com/
DavidVoitenko/proxy-workbench/blob/v4.0.0/doc
s/start/choose.md).

**VPN**

- **One button 
on a computer and on Android.** When a server
 stops answering, the app moves to the next o
ne. Servers of other people are used only if 
you agree.
- **Countries.** Pick a country or
 keep “Fastest”. The app shows the countr
y and how fast the server answers, and warns 
you when sites see your real address.
- **The
 whole computer or only what you need.** All 
programs, chosen sites, or everything except 
your bank. [How to choose](https://github.com
/DavidVoitenko/proxy-workbench/blob/v4.0.0/do
cs/start/whole-computer.md).
- **iPhone witho
ut an app of ours.** Three ways; the computer
 prepares everything and the phone scans one 
code. [Connect an iPhone](https://github.com/
DavidVoitenko/proxy-workbench/blob/v4.0.0/doc
s/start/phone-iphone.md).
- **Double protecti
on.** The connection goes through two servers
 in different countries: the first does not s
ee which sites you open, the second does not 
know your address. There is a level through T
or too. It is slower than usual.
- **Your add
ress under control.** Tick **Always hide my a
ddress**, and no site opens until the app has
 made sure that sites see the address of the 
server and not yours. The page **Speed and cl
eanliness** checks the speed, leaks and black
lists.
- **Ads and trackers** are blocked whi
le you are connected. One switch turns this o
n.
- **AI services.** The app checks whether 
ChatGPT, Claude, Gemini, Copilot, Grok, Perpl
exity, DeepSeek, Midjourney and Mistral let y
our address in, and finds a server with which
 they do. [Details](https://github.com/DavidV
oitenko/proxy-workbench/blob/v4.0.0/docs/star
t/ai-services.md).
- **Networks where only so
me sites open.** Nothing can be downloaded th
ere any more, so the app keeps a reserve of l
ive servers in advance and tries it in every 
network with limits. It knows the approved si
tes of three countries so far, elsewhere its 
answer may be unclear. [How to prepare](https
://github.com/DavidVoitenko/proxy-workbench/b
lob/v4.0.0/docs/start/allowed-sites-only.md).

- **When ordinary VPNs are blocked:** a bypa
ss without a server, disguised connections, T
or, Cloudflare WARP, tunnels through DNS and 
TURN.

**Proxies**

- **The button “Find”
 starts with the best.** 20 working proxies w
ere found in 4 to 5 seconds, version 3.3.3 to
ok 10 to 31 (our measurement on a home connec
tion). It reads the 13 best lists first and c
hecks the addresses that several of them name
. 112 living lists are on in all; the app rem
oves the repeats by itself. When your interne
t cannot keep up, the check slows down.
- **A
 VPN through proxies.** Name the sites. The a
pp finds free proxies or takes yours, checks 
these sites, and only then connects. A proxy 
that is caught swapping a certificate is drop
ped. [How it works](https://github.com/DavidV
oitenko/proxy-workbench/blob/v4.0.0/docs/star
t/free-proxies-vpn.md).
- **Proxies in any sp
elling.** Paste what the seller sent: a line,
 a table, a card or a Telegram link. If a pro
xy does not work, the app names the reason. [
Connect your own proxy](https://github.com/Da
vidVoitenko/proxy-workbench/blob/v4.0.0/docs/
start/own-proxy.md).
- **One address for prog
rams and scripts.** You enter the address, th
e login and the password once. It can change 
the proxy by itself on errors or by time, and
 at once when you ask. There is an export for
 antidetect browsers and a proxy with many IP
v6 addresses of your own server. [One address
](https://github.com/DavidVoitenko/proxy-work
bench/blob/v4.0.0/docs/start/one-address.md).


**For experienced people**

- **Your own se
rver** with one command. Nobody else uses it,
 which is safer than a free one. [Set it up](
https://github.com/DavidVoitenko/proxy-workbe
nch/blob/v4.0.0/docs/start/own-server.md).
- 
**Help someone close:** share your internet o
r hand over the app without internet. [How to
 do it](https://github.com/DavidVoitenko/prox
y-workbench/blob/v4.0.0/docs/start/help-relat
ives.md).

**Also**

- **Plain words about th
e risks.** The page **How safe is it?** says 
what a stranger’s server sees and what not 
to do through it. [Details](https://github.co
m/DavidVoitenko/proxy-workbench/blob/v4.0.0/d
ocs/start/is-it-safe.md). Do you want a VPN t
hat only you use? [What to buy and where](htt
ps://github.com/DavidVoitenko/proxy-workbench
/blob/v4.0.0/docs/start/buy-own-vpn.md).
- **
It updates itself** on the computer and the p
hone: it downloads the new version from GitHu
b, checks it and installs it. You can turn th
is off.
- A new look: a black theme, a new ic
on, 12 languages on the computer and in the d
ocumentation, 18 on the phone.
- After a rest
art the connection can come back by itself: t
ick **Connect when the computer starts**. On 
a Mac its state is in the menu next to the cl
ock, on Windows you turn this icon on first.

- The network component Mihomo is already ins
ide the Windows, Mac and Linux downloads: the
 first connection downloads nothing and works
 where GitHub is closed.
- An idle app hardly
 uses the processor, and it opens even with a
 damaged database or a full disk.
- **Checks 
of lists in GitHub Actions.** An action tests
 a list of proxies, or your own proxy server,
 right in a repository and makes a badge with
 real numbers. [How to do it](https://github.
com/DavidVoitenko/proxy-workbench/blob/v4.0.0
/docs/automation/github-action.md).

**Honest
ly.** Free servers and proxies belong to stra
ngers: do not enter passwords through them an
d do not open your bank. With a free proxy or
 without a server, your internet provider sti
ll sees which sites you open. Something does 
not work? Ask an AI or [write to the project]
(https://github.com/DavidVoitenko/proxy-workb
ench/discussions).

<!-- end release notes --
>

### Details / Подробности

- **
Телефон: владелец чужого
 сервера не получает нич�
�го незащищённого.** Стра�
�ицы `http://`, почта и файлы �
�ез шифрования останавли
ваются в самом телефоне, 
а браузер по возможности
 сам переходит на защищё�
�ную страницу. Сервер, ко�
�орый подменил сертифика
ты двух известных сайтов
, закрывается навсегда, и
 сразу ищется другой. Сер
веры без шифрования из с�
�исков больше не берутся.
 Если перестал отвечать �
�аш собственный сервер, п
риложение сначала спрос�
�т, а не подключит чужой. �
�траница **Ещё → Защита о�
� плохих серверов** показ�
�вает, что проверено в эт�
�м подключении и когда.
- *
*Лицензии видны прямо в п
рограмме.** «Как это рабо�
�ает → Лицензии» на комп�
�ютере и «Ещё → Помощь → 
Лицензии» на Android показы�
�ают, чьи части внутри и н
а каких условиях. Код про
граммы под MIT, приложение
 для Android под GPL-3.0. [Что ва�
� можно](https://github.com/DavidVoitenk
o/proxy-workbench/blob/main/docs/program/lice
nces.ru.md). Licenses are now shown in both a
pps: whose parts are inside and on which term
s.
- **Приложение для Android н
аходит путь и там, где об�
�чные места закрыты.** Кно
пка та же. Часть серверов
 приходит вместе с прило�
�ением, списки берутся с �
�ескольких адресов сразу
, серверы разных видов пр
оверяются по очереди, а с
ервер, через который стр�
�ницы не грузятся, уступа
ет место другому. Прилож�
�ние узнаёт сети, где отк�
�ываются только разрешён
ные сайты, в любой стране
, говорит о странице вход
а в гостинице и само начи
нает поиск в новой сети.
-
 **Ещё два способа на Android:
 Tor и WARP.** Tor медленный, но 
часто проходит там, где з
акрыто почти всё: прилож�
�ние само находит мосты, �
�оказывает ход в процент�
�х и возвращается к быстр
ому способу, когда он поя
вится. WARP, бесплатный сер
вис Cloudflare, подключается �
� маскировкой. Каждый раб
отает только после вашег
о согласия, условия Cloudflar
e принимаете вы сами. При�
�ожение помнит, что прошл
о в каждой сети, и начина�
�т с этого.
- **Программа о�
�новляется сама.** Раз в с�
�тки она узнаёт на GitHub о н
овой версии, скачивает е�
�, сверяет с контрольной �
�уммой и ставит, когда вы 
выходите из программы ил
и нажимаете **Обновить се
йчас**. Подключение после
 этого возвращается. Есл�
� новая версия не запусти
лась, возвращается стара
я. На Mac последний шаг за �
�ами, для pip, pipx и Docker пока�
�ывается команда. Выключ�
�ется за шестерёнкой. [Ка�
� это работает](docs/program/auto-
update.ru.md).
- **Тёмная тема ос
новная.** Новая установка
 тёмная при любых настро�
�ках системы, без белой в�
�пышки при открытии. Тёмн
ые и страницы для телефо�
�а, и приложение для Android. 
Если вы выбирали светлую
 тему, она останется.
- **Н�
�вый простой вид.** Один в�
�прос при первом запуске,
 одна главная кнопка на к
аждой странице, крупный �
�рифт и картинки в тёмной
 и светлой теме. Найденны
е прокси стоят строками: 
флаг, скорость, кнопка ко
пирования. Остальное на �
�аг дальше в **Ещё настрой
ки**, расширенный режим п�
�казывает всё сразу. [Пер�
�ая проверка](docs/program/manual.r
u.md#check).
- **Приложение для 
Android подходит и для телев
изоров, ТВ-приставок, ста
рых телефонов и Chromebook.** Д
ля них есть два новых фай
ла, какой нужен вам, сказ�
�но в [описании](docs/development/
vpn-preview.ru.md#какой-файл-ска�
�ать). С пульта можно дойт
и до любой кнопки.
- **Инст
рументы под «Ещё настрой
ки» и расширенный режим �
�ыглядят как простые стр�
�ницы:** те же карточки, кр
упный шрифт и переключат
ели, группы с понятными н
азваниями. На телефоне с�
�раницы не прокручиваютс
я вбок. Флаги стран нарис
ованы и видны и в Windows.
- **�
�справлено на страницах:*
* поиск без совпадений бо
льше не убирает поле пои�
�ка, язык меняется и в узк
ом окне, шлюз без рабочих
 прокси не называет себя 
готовым и считает только
 текущие соединения, вык�
�ючатель всех публичных �
�писков сохраняется.
- **И�
�правлено:** если папка да
нных лежит внутри папки-�
�сылки, приложение тепер�
� видит прямую проверку с
ервиса, сделанную в терм�
�нале.
- **Каталог источни�
�ов объясняет на языке ст
раницы, почему он не чита
ет некоторые сервисы.** И�
� показывает отдельный ф�
�льтр. Раньше причина был
а только на русском и час
то слишком общей.
- **Испр�
�влено:** группы в Источни
ках считали только первы
е пятьдесят списков, а тр
и сообщения подряд могли
 подвесить страницу.
- **Н�
�йросети.** Программа про�
�еряет, действительно ли 
ChatGPT, Claude, Gemini, Copilot, Grok, Perpl
exity, DeepSeek, Midjourney и Mistral пус
кают ваш адрес и страну, �
� находит способ, с котор�
�м пускают. Страница «нед
оступно в вашей стране» �
�ольше не считается откр�
�той. В терминале: `unblock chec
k`, `unblock up --auto --for chatgpt`, `run -
-service ai`. [Как это сделать](
docs/start/ai-services.ru.md).
- **Меню �
�риложения в системе гов�
�рит на языке страницы.** �
�аньше оно знало только р
усский и английский. Раз�
�ел в нём называется «Инт
ернет», как на странице.
-
 **Прерванная первая загр
узка продолжается с того
 же места:** после отмены, 
обрыва связи и перезапус
ка программы.
- **Исправле
нная строка прокси замен
яет неудачную.** Раньше р�
�дом с рабочим прокси ост
авался нерабочий с помет
кой «(2)». Прокси, который 
когда-либо работал, не уд
аляется.
- **Исправлено:** `
gemini.google.com` в списке нужны
х сайтов никогда не счит�
�лся открытым из-за длинн
ых заголовков ответа.
- **�
�есплатные прокси находя
тся быстрее.** Быстрый по�
�ск читает 13 списков, где 
чаще всего есть рабочие �
�рокси, и начинает с адре�
�ов, которые назвали сраз
у несколько списков.
- **П�
�иск прокси подбирает те�
�п под вашу сеть.** Раньше 
долгая проверка могла за
бить роутер: живые прокс�
� считались мёртвыми, а с�
�йты на компьютере откры�
�ались через раз. Теперь �
�на не гонит соединения, �
� при перегрузке останав�
�ивается, ждёт и заново п�
�обует потерянное.
- **Спи�
�ки прокси проверены зан�
�во.** Включены все 112, кот�
�рые программа умеет чит�
�ть: 12 новых добавлены, 6 м
ёртвых закрыты. 32 списка 
без собственных находок 
читаются последними и не
 задерживают первые резу
льтаты. Ваш выбор не меня
ется, если вы его правили
.
- **`run --want N` сразу провер�
�ет первые списки** и не ж�
�ёт загрузки всех. Длинны
е списки больше не остан�
�вливают проверку, пока з
аписываются.
- **Шлюз реже
 отвечает ошибкой, когда 
бесплатные прокси умира�
�т:** на один запрос он про
бует до 8 прокси, а ошибив
шийся минуту ждёт за ост�
�льными.
- **Мобильный инт�
�рнет то открыт, то пуска�
�т только на разрешённые 
сайты.** Программа на ком�
�ьютере замечает это сам�
� и переходит на ваш вход 
из двух серверов или на з
апас. Обычно около минут�
� страницы при этом не от�
�рываются. Когда огранич�
�ние снимают, она за неск�
�лько минут возвращается
 к обычному способу. На э�
�о время интернет не проп
адает, но загрузка в сам �
�омент перехода может об�
�рваться. Пропустит ли се
ть ваш вход или запас, за�
�исит от оператора.
- **Пер
вое подключение удаётся 
в большем числе сетей.** К
омпонент скачивается и и
з копии на SourceForge, а на сл�
�чай, когда ни один списо�
� не скачать, вместе с про
граммой приходят открыт�
�е серверы: они включаютс
я только с вашего соглас�
�я, а полная загрузка све�
�их списков занимает их м
есто. Списки, которые обр
ываются или идут медленн
о, используются в той час
ти, что дошла. После безу�
�пешного поиска программ
а сама ищет снова в следу
ющей сети и говорит, если
 сеть сначала просит вой�
�и.

- **The Android app finds a way also wh
ere the usual places are closed.** The button
 is the same. Some servers come with the app,
 lists arrive from several addresses at once,
 servers of every kind are tested in turn, an
d one through which no page loads gives way t
o another. The app recognises networks where 
only approved sites open in any country, tell
s about the sign-in page of a hotel, and star
ts again by itself in another network.
- **Tw
o more ways on Android: Tor and WARP.** Tor i
s slow, but it often passes where nearly ever
ything is closed: the app finds bridges by it
self, shows its progress in per cent and goes
 back to a quicker way when there is one. WAR
P, a free service of Cloudflare, connects in 
disguise. Each of them works only after you h
ave agreed, and the terms of Cloudflare are a
ccepted by you. The app remembers what passed
 in each network and begins with it.
- **Phon
e: the owner of a stranger's server gets noth
ing without encryption.** `http://` pages, ma
il and files without encryption end inside th
e phone, and where possible the browser goes 
to the encrypted page by itself. A server tha
t has shown false certificates for two known 
sites is closed for good, and the search for 
another one begins at once. Servers of the li
sts that do not encrypt are no longer taken. 
When your own server stops answering, the app
 asks first and does not connect a stranger's
 one by itself. **More → Protection from ba
d servers** shows what was checked in this co
nnection, and when.
- **The Android app is al
so for televisions, TV boxes, older phones an
d Chromebooks.** They have two new files, and
 the [guide](docs/phone/personal-vpn-android.
md#which-file-to-take) says which one is your
s. A remote control reaches every button.
- *
*The app updates itself.** Once a day it asks
 GitHub for a new version, downloads it, comp
ares its checksum and installs it when you qu
it the app or press **Update now**. Your conn
ection comes back afterwards. If the new vers
ion does not start, the old one returns. On a
 Mac the last step is yours, for pip, pipx an
d Docker you see the command. Turn it off beh
ind the gear. [How it works](docs/program/aut
o-update.md).
- **The dark theme is the main 
one.** A new installation is dark whatever th
e system prefers, without a white flash at th
e start. The pages for phones and the Android
 app are dark too. If you had chosen the ligh
t theme, it stays.
- **A new, simple face.** 
One question at the first start, one main but
ton on every page, large type and pictures in
 a dark and a light theme. Found proxies stan
d in rows with flag, speed and a copy button.
 Everything else is one step away under **Mor
e settings**; the advanced mode shows all of 
it at once. [First check](docs/program/manual
.en.md#check).
- **The tools under “More se
ttings” and the advanced mode look like the
 simple pages:** the same cards, large type a
nd switches, groups with plain names. On a ph
one no page scrolls sideways. The flags of co
untries are drawn, so Windows shows them too.

- **Fixed on the pages:** a search without a
 match no longer removes the search field, th
e language changes in a narrow window too, a 
gateway without a working proxy does not call
 itself ready and counts only the connections
 of this moment, and the switch of all public
 lists is saved.
- **Fixed:** when the data f
older lies inside a linked folder, the app no
w sees a direct service check made in the ter
minal.
- **The catalogue of sources says in t
he language of the page why it does not read 
some services.** A filter of its own shows th
em. The reason used to be in Russian only and
 often too general.
- **Fixed:** the groups i
n Sources counted only the first fifty lists,
 and three messages in a row could freeze the
 page.
- **AI services.** The app checks whet
her ChatGPT, Claude, Gemini, Copilot, Grok, P
erplexity, DeepSeek, Midjourney and Mistral r
eally let your address and country in, and fi
nds a way through which they do. A page “no
t available in your country” no longer coun
ts as open. In a terminal: `unblock check`, `
unblock up --auto --for chatgpt`, `run --serv
ice ai`. [How to do it](docs/start/ai-service
s.md).
- **The menu of the application in the
 system speaks the language of the page.** It
 used to know only Russian and English. Its c
onnection is called “Internet”, as on the
 page.
- **An interrupted first download goes
 on from the same place:** after a cancel, a 
lost connection and a restart of the applicat
ion.
- **A corrected proxy line replaces the 
failed one.** The dead one used to stay besid
e the good one, named “(2)”. A proxy that
 has ever worked is not removed.
- **Fixed:**
 `gemini.google.com` among the sites that mus
t open never counted as open because of its l
ong response headers.
- **Free proxies are fo
und faster.** The quick search reads the 13 l
ists that most often have working proxies and
 starts with the addresses that several lists
 name.
- **The proxy search fits its pace to 
your network.** A long check could jam the ro
uter: live proxies counted as dead, and sites
 opened only now and then. Now it does not ru
sh connections, and in a jam it stops, waits 
and tries again what was lost.
- **The lists 
of proxies were checked again.** All 112 that
 the app can read are on: 12 are new, 6 dead 
ones are closed. 32 lists without finds of th
eir own are read last and do not delay the fi
rst results. Your own selection stays as it i
s.
- **`run --want N` checks the first lists 
at once** and does not wait for all of them. 
Long lists no longer stop the checks while th
ey are being written.
- **The gateway fails l
ess often while free proxies die:** it tries 
up to 8 proxies for one request, and one that
 has just failed waits a minute behind the ot
hers.
- **Mobile internet that opens only app
roved sites now and then.** The application o
n a computer notices it and moves to your own
 entry of two servers or to the reserve. For 
about a minute pages usually do not open. Whe
n the limits end, it returns to the ordinary 
way within a few minutes. The internet stays 
on meanwhile, but a download may be cut at th
e very moment of the change. Whether the netw
ork lets your entry or the reserve through de
pends on the operator.
- **The first connecti
on works in more networks.** The component al
so comes from a copy at SourceForge, and publ
ic servers come with the app for the day when
 no list can be downloaded: they are used onl
y after your consent, and a complete download
 of the lists takes their place. Lists that a
re cut off or come slowly are used as far as 
they came. After a search in vain the app sea
rches again by itself in the next network, an
d it says when a network wants a sign-in firs
t.

- The rotating gateway can change the exi
t when a site refuses, on connection errors o
r on a schedule, with your own and paid proxi
es and a daily limit. Off by default. Рот�
�рующий шлюз может сам ме
нять выход при отказе са�
�та, ошибке соединения ил
и по времени, в том числе 
через свои и платные про�
�си с дневным лимитом. По 
умолчанию выключено.
- Prox
ies for antidetect browsers as a file or thro
ugh their API, from the results, own proxies 
and group ports. Прокси для анти
детект-браузеров файлом 
или через их API: из резуль
татов, своих прокси и пор
тов групп.
- Commands `antidetect`, `
ipv6-prefix` and `appsec-tools`, with their s
ections in the app. Команды `antidetec
t`, `ipv6-prefix` и `appsec-tools` и их �
�азделы в приложении.
- The 
phone check page also opens on a spare port w
hen the main one is blocked. Страница
 проверки телефона откры
вается и на запасном пор�
�у, если основной недосту
пен.

- Results show addresses that failed
 the check, with the reason. Before, only the
 exported ones were listed. В результ
атах видны адреса, не про
шедшие проверку, и причи�
�а. Раньше показывались т
олько адреса из экспорта
.
- The gateway page shows the login and pass
word next to the address. The password stays 
the same after a restart, so a program needs 
it once, and **New password** replaces it. An
 own list is checked without sources, and the
 getting-started hints speak all 12 languages
. На странице шлюза рядом
 с адресом показаны логи�
� и пароль. После перезап�
�ска пароль остаётся пре�
�ним, поэтому указать его
 в программе нужно один р
аз, а кнопка **Новый парол
ь** его заменяет. Свой спи
сок проверяется без исто
чников, а подсказки для н
ачала работы есть на все�
� 12 языках.
- A damaged database, sett
ings file or list of keys no longer keeps the
 application closed: the file is put aside, e
verything readable stays. A full disk is name
d at the start, and disconnecting works on it
 too. Повреждённая база, на
стройки или список ключе
й больше не мешают откры�
�ь приложение: файл откла
дывается, всё читаемое о�
�таётся. О заполненном ди
ске сказано сразу, и откл
ючиться на нём тоже можн�
�.
- A subscription, a public list or a paste
d text that was made to hold the application 
up is now read in seconds. Подписка, 
публичный список или вст
авленный текст, составле
нные так, чтобы программ�
� зависла, теперь читаютс
я за секунды.
- A long list of keys
 opens and connects many times faster, a comp
onent taken away by an antivirus is offered a
gain, and opening the application right after
 closing it works. Длинный списо�
� ключей открывается и по
дключается во много раз �
�ыстрее, компонент, котор
ый удалил антивирус, пре�
�лагается снова, а прилож
ение можно открыть сразу
 после закрытия.
- The interface
 opens on the same local port at the next sta
rt when it is free, so the browser keeps the 
language, the theme and the start page. Ин�
�ерфейс при следующем за�
�уске открывается на том 
же порту, если он свободе
н, и браузер помнит язык, 
тему и стартовую страниц
у.
- A site can be given as an address copie
d from the browser. An own list reports how m
any lines were skipped. Keys for a relative c
an be handed over while Tor is on. Сайт �
�ожно указать адресом, ск
опированным из браузера.
 Для своего списка показ�
�но, сколько строк пропущ
ено. Ключи близкому можн�
� передать и при включённ
ом Tor.
- A home router that is briefly out
 of room for connections is no longer reporte
d as a missing internet connection. Пере�
�руженный на секунду дом�
�шний роутер больше не сч
итается отсутствием инт�
�рнета.
- The rotating gateway tries its
 own port again for two seconds after a netwo
rk change instead of staying off. После 
смены сети ротирующий шл
юз две секунды повторяет
 попытку занять свой пор�
�, а не остаётся выключен�
�ым.
- An export with a protocol filter is 
no longer shown as empty, and a finished chec
k shows its real total. Экспорт с ф�
�льтром по протоколу бол�
�ше не показан как пустой
, а завершённая проверка 
показывает настоящее чи�
�ло адресов.

- Added English transl
ations to run.sh error messages while preserv
ing the existing Russian messages.
- The Dock
er gateway applies sensitive-destination rest
rictions to its public pool without changing 
authentication or redacted statistics. Шлю
з Docker ограничивает досту
п к чувствительным серви
сам через публичные прок
си, сохраняя прежнюю авт�
�ризацию и скрытие адрес�
�в.
- Merged "Keep private access current" l
inks into a single row on docs/README.md.
- M
erged "Verify local data" links into a single
 row on docs/README.md.
- A contributing sect
ion with Discussions and contributors in both
 READMEs, and a default pull request template
. Раздел для участников в
 обоих README и шаблон pull reque
st.
- A short Simplified Chinese README (`REA
DME.zh-CN.md`), linked from the language line
s of the English and Russian READMEs.
- Issue
 forms for bugs, feature requests and questio
ns, a Russian contributing guide and first-pu
ll-request steps. Формы для ошиб�
�к, предложений и вопросо
в, руководство для участ�
�иков на русском.
- English Home
 Assistant notification example, with the Rus
sian version kept as  `automation.ru.yaml`.


## [3.3.3] — 2026-12-20

## Workbench VPN �
�ля Android

- Подключайте те�
�ефон к своим серверам Troj
an/TLS. Workbench VPN поддерживае�
� Android 10 и новее на ARM64. Сер
веры в комплект не входя�
�.
- Desktop по умолчанию шифр
ует файл со списком серв�
�ров. Перед подключением 
можно проверить DNS и выбр
ать сервер с ответом.
- В W
indows при смене сети локал�
�ный шлюз сохраняет порт.
 Приложениям не нужно за�
�ово задавать адрес прок�
�и.

[Как подключиться](https
://proxyworkbench.com/vpn-preview.ru.html#л�
�чный-пул-для-android) · [Android 
setup](https://proxyworkbench.com/personal-vp
n-android.html)


## Downloads · Скача�
�ь

| Система · System     | Фай�
� · File                                    
                                             
                                             
                                             
                                             
                                             
           |
| -------------------- | -------
---------------------------------------------
---------------------------------------------
---------------------------------------------
---------------------------------------------
---------------------------------------------
---------------------------------------------
----- |
| Windows x64          | [Устан�
�вщик · Installer](https://github.com/Da
vidVoitenko/proxy-workbench/releases/download
/v3.3.3/proxy-workbench-3.3.3-windows-x64-set
up.exe) · [Portable ZIP](https://github.com/
DavidVoitenko/proxy-workbench/releases/downlo
ad/v3.3.3/proxy-workbench-3.3.3-windows-x64-p
ortable.zip) |
| Mac · Apple Silicon  | [DMG
](https://github.com/DavidVoitenko/proxy-work
bench/releases/download/v3.3.3/proxy-workbenc
h-3.3.3-macos-arm64.dmg) · [ZIP](https://git
hub.com/DavidVoitenko/proxy-workbench/release
s/download/v3.3.3/proxy-workbench-3.3.3-macos
-arm64.zip)                                  
          |
| Mac · Intel          | [DMG](h
ttps://github.com/DavidVoitenko/proxy-workben
ch/releases/download/v3.3.3/proxy-workbench-3
.3.3-macos-x86_64.dmg) · [ZIP](https://githu
b.com/DavidVoitenko/proxy-workbench/releases/
download/v3.3.3/proxy-workbench-3.3.3-macos-x
86_64.zip)                                   
       |
| Linux · Python 3.11+ | [Python wh
eel](https://github.com/DavidVoitenko/proxy-w
orkbench/releases/download/v3.3.3/proxy_workb
ench-3.3.3-py3-none-any.whl)                 
                                             
                                             
                                             
   |
| Android ARM64 10+    | [workbench-vpn-
3.3.3-android-arm64.apk](https://github.com/D
avidVoitenko/proxy-workbench/releases/downloa
d/v3.3.3/workbench-vpn-3.3.3-android-arm64.ap
k)                                           
                                             
                                           |


[Исходный код · Source](https://
github.com/DavidVoitenko/proxy-workbench/rele
ases/download/v3.3.3/proxy-workbench-v3.3.3.t
ar.gz) · [SHA256SUMS](https://github.com/Dav
idVoitenko/proxy-workbench/releases/download/
v3.3.3/SHA256SUMS)

APK подписан. Д�
�я Windows и Mac сверяйте конт�
�ольную сумму перед запу�
�ком. [Проверка SHA-256](https://p
roxyworkbench.com/download-warnings.html)

Th
e Android APK is signed. The Mac and Windows 
builds have no publisher signature. Check SHA
-256 before opening a file.

## Workbench VPN
 for Android

- Connect to your own Trojan/TL
S servers on Android 10+ ARM64. No servers ar
e included.
- Desktop encrypts the server lis
t by default. Check DNS before connecting to 
pick a responding server.
- On Windows, switc
hing networks keeps the local gateway port, s
o apps keep their proxy settings.


<!-- end 
release notes -->

## [3.3.2] — 2026-12-20


## Карта возможностей и о
бновление Windows

[Открыть �
�арту 196 пунктов](https://proxywo
rkbench.com/roadmap.html) · [VPN](https://pr
oxyworkbench.com/roadmap.html?list=tunnel) ·
 [Планы](https://proxyworkbench.com/next
.html#ru)

Выберите тему или �
�татус, чтобы увидеть гот
овые функции, начатые ра�
�оты и то, что ещё нужно п�
�оверить. У каждого пункт
а есть прямая ссылка. Для
 VPN есть отдельный раздел
 из 31 пункта с результата
ми проверок на разных ус�
�ройствах.

В переносимой
 версии Windows исправлена п
роверка файлов при обнов
лении папки. Программа о�
�танавливает замену, есл�
� файл изменился после пр
оверки.

## Скачать · Downloads


На Windows ARM64 значок в трее
 может не появиться при в
ходе. Используйте обычны
й запуск приложения.

Пер
ед обновлением сделайте 
резервную копию. Сборки �
�ля Windows и Mac без подписи и
здателя. [Сверьте SHA-256 пе�
�ед запуском](https://github.com/Da
vidVoitenko/proxy-workbench/blob/v3.3.2/docs/
download-warnings.md).

On Windows ARM64 the 
tray icon may be missing at login. Launch the
 app directly. Back up your workspace before 
updating. The desktop builds have no publishe
r signature. [Check SHA-256 before opening a 
download](https://github.com/DavidVoitenko/pr
oxy-workbench/blob/v3.3.2/docs/download-warni
ngs.md#if-your-system-warns-about-a-download)
.

| Система · System     | Файл 
· File                                      
                                             
                                             
                                             
                                             
                                             
         |
| -------------------- | ---------
---------------------------------------------
---------------------------------------------
---------------------------------------------
---------------------------------------------
---------------------------------------------
---------------------------------------------
--- |
| Windows x64          | [Устано�
�щик · Installer](https://github.com/Davi
dVoitenko/proxy-workbench/releases/download/v
3.3.2/proxy-workbench-3.3.2-windows-x64-setup
.exe) · [Portable ZIP](https://github.com/Da
vidVoitenko/proxy-workbench/releases/download
/v3.3.2/proxy-workbench-3.3.2-windows-x64-por
table.zip) |
| Mac · Apple Silicon  | [DMG](
https://github.com/DavidVoitenko/proxy-workbe
nch/releases/download/v3.3.2/proxy-workbench-
3.3.2-macos-arm64.dmg) · [ZIP](https://githu
b.com/DavidVoitenko/proxy-workbench/releases/
download/v3.3.2/proxy-workbench-3.3.2-macos-a
rm64.zip)                                    
        |
| Mac · Intel          | [DMG](htt
ps://github.com/DavidVoitenko/proxy-workbench
/releases/download/v3.3.2/proxy-workbench-3.3
.2-macos-x86_64.dmg) · [ZIP](https://github.
com/DavidVoitenko/proxy-workbench/releases/do
wnload/v3.3.2/proxy-workbench-3.3.2-macos-x86
_64.zip)                                     
     |
| Linux · Python 3.11+ | [Python whee
l](https://github.com/DavidVoitenko/proxy-wor
kbench/releases/download/v3.3.2/proxy_workben
ch-3.3.2-py3-none-any.whl)                   
                                             
                                             
                                             
 |

[Исходный код · Source](https
://github.com/DavidVoitenko/proxy-workbench/r
eleases/download/v3.3.2/proxy-workbench-v3.3.
2.tar.gz) · [SHA256SUMS](https://github.com/
DavidVoitenko/proxy-workbench/releases/downlo
ad/v3.3.2/SHA256SUMS)

## Feature map and Win
dows portable updates

The [interactive map i
n Russian](https://proxyworkbench.com/roadmap
.html) covers all 196 requests. Filter by top
ic and status or open the [31 VPN features](h
ttps://proxyworkbench.com/roadmap.html?list=t
unnel). Updates to a Windows portable folder 
now compare the original files again before r
eplacement.

[User guide](https://proxyworkbe
nch.com/manual.en.html) · [Руководс�
�во](https://proxyworkbench.com/manual.ru.h
tml) · [Roadmap](https://proxyworkbench.com/
next.html#en)

<!-- end release notes -->

##
 [3.3.1] — 2026-12-20

## Один спис
ок прокси для нескольких
 сайтов

В 3.3.1 добавлен об
щий список контрольных с
умм для всех загрузок. Ес
ли вы установили 3.3.0, ваш�
� настройки и списки можн
о сохранить.

Теперь можн
о выбрать до восьми сохр�
�нённых проверок и сразу 
выгрузить адреса, которы
е подошли для всех выбра�
�ных сайтов. Это удобно, е
сли приложение обращает�
�я сразу к нескольким сер
висам.

- **Сравнение пров�
�йдеров.** Проверьте одну 
выборку на разных сайтах
. В отчёте видна расчётна
я цена успешного запроса
 по каждому сервису. Отчё
т можно сохранить без ад�
�есов прокси.
- **Продолже�
�ие после обрыва.** Возобн
овите импорт большого TXT.
 Программа проверит уже �
�охранённые данные небол
ьшими блоками и продолжи
т работу.
- **Понятные при�
�ины ошибок.** В личных пр�
�верках HTTPS видно, где ост
ановилось соединение и у
далось ли проверить серт
ификат.

[Руководство](https
://github.com/DavidVoitenko/proxy-workbench/b
lob/v3.3.1/docs/manual.ru.md) · [Планы]
(https://github.com/DavidVoitenko/proxy-workb
ench/blob/v3.3.1/docs/next.md#ru)

## Ска�
�ать · Downloads

На Windows ARM64 зн
ачок в трее может не появ
иться при входе. Использ�
�йте обычный запуск прил�
�жения.

Перед обновление
м сделайте резервную коп
ию. Сборки для Windows и Mac бе
з подписи издателя. [Свер
ьте SHA-256 перед запуском](h
ttps://github.com/DavidVoitenko/proxy-workben
ch/blob/v3.3.1/docs/download-warnings.md).

O
n Windows ARM64 the tray icon may be missing 
at login. Launch the app directly. Back up yo
ur workspace before updating. The desktop bui
lds have no publisher signature. [Check SHA-2
56 before opening a download](https://github.
com/DavidVoitenko/proxy-workbench/blob/v3.3.1
/docs/download-warnings.md#if-your-system-war
ns-about-a-download).

| Система · Sy
stem     | Файл · File                  
                                             
                                             
                                             
                                             
                                             
                             |
| ------------
-------- | ----------------------------------
---------------------------------------------
---------------------------------------------
---------------------------------------------
---------------------------------------------
---------------------------------------------
----------------------- |
| Windows x64      
    | [Установщик · Installer](htt
ps://github.com/DavidVoitenko/proxy-workbench
/releases/download/v3.3.1/proxy-workbench-3.3
.1-windows-x64-setup.exe) · [Portable ZIP](h
ttps://github.com/DavidVoitenko/proxy-workben
ch/releases/download/v3.3.1/proxy-workbench-3
.3.1-windows-x64-portable.zip) |
| Mac · App
le Silicon  | [DMG](https://github.com/DavidV
oitenko/proxy-workbench/releases/download/v3.
3.1/proxy-workbench-3.3.1-macos-arm64.dmg) ·
 [ZIP](https://github.com/DavidVoitenko/proxy
-workbench/releases/download/v3.3.1/proxy-wor
kbench-3.3.1-macos-arm64.zip)                
                            |
| Mac · Intel 
         | [DMG](https://github.com/DavidVoit
enko/proxy-workbench/releases/download/v3.3.1
/proxy-workbench-3.3.1-macos-x86_64.dmg) · [
ZIP](https://github.com/DavidVoitenko/proxy-w
orkbench/releases/download/v3.3.1/proxy-workb
ench-3.3.1-macos-x86_64.zip)                 
                         |
| Linux · Python 
3.11+ | [Python wheel](https://github.com/Dav
idVoitenko/proxy-workbench/releases/download/
v3.3.1/proxy_workbench-3.3.1-py3-none-any.whl
)                                            
                                             
                                             
                     |

[Исходный к�
�д · Source](https://github.com/DavidVoiten
ko/proxy-workbench/releases/download/v3.3.1/p
roxy-workbench-v3.3.1.tar.gz) · [SHA256SUMS]
(https://github.com/DavidVoitenko/proxy-workb
ench/releases/download/v3.3.1/SHA256SUMS)

##
 One proxy list for several sites

Version 3.
3.1 adds a shared checksum file for all downl
oads.

Select up to eight saved checks and ex
port the addresses that worked on every site.
 You can also compare providers using the sam
e sample, estimate the cost per successful re
quest and share a report without proxy addres
ses.

Large TXT imports resume using less mem
ory. When a private HTTPS request fails, you 
can see which step failed and whether the cer
tificate check succeeded.

[User guide](https
://github.com/DavidVoitenko/proxy-workbench/b
lob/v3.3.1/docs/manual.en.md) · [Roadmap](ht
tps://github.com/DavidVoitenko/proxy-workbenc
h/blob/v3.3.1/docs/next.md#en)

<!-- end rele
ase notes -->

## [3.3.0] — 2026-12-20

## 
Один список прокси для н�
�скольких сайтов

Для это
го выпуска доступны отде
льные суммы рядом с файл�
�ми. Общий список доступе
н начиная с [3.3.1](https://github.c
om/DavidVoitenko/proxy-workbench/releases/tag
/v3.3.1).

Теперь можно выбра
ть до восьми сохранённых
 проверок и сразу выгруз�
�ть адреса, которые подош
ли для всех выбранных са�
�тов. Это удобно, если при
ложение обращается сраз�
� к нескольким сервисам.


- **Сравнение провайдеров
.** Проверьте одну выборк�
� на разных сайтах. В отчё
те видна расчётная цена �
�спешного запроса по каж�
�ому сервису. Отчёт можно
 сохранить без адресов п�
�окси.
- **Продолжение пос�
�е обрыва.** Возобновите и
мпорт большого TXT. Програ
мма проверит уже сохранё
нные данные небольшими б
локами и продолжит работ
у.
- **Понятные причины ош�
�бок.** В личных проверках
 HTTPS видно, где остановил�
�сь соединение и удалось 
ли проверить сертификат.


[Руководство](https://github.com
/DavidVoitenko/proxy-workbench/blob/v3.3.0/do
cs/manual.ru.md) · [Планы](https://gith
ub.com/DavidVoitenko/proxy-workbench/blob/v3.
3.0/docs/next.md#ru)

## Скачать · Do
wnloads

На Windows ARM64 значок в �
�рее может не появиться п
ри входе. Используйте об�
�чный запуск приложения.


Перед обновлением сдела
йте резервную копию. Сбо�
�ки для Windows и Mac без подпи
си издателя. [Сверьте SHA-25
6 перед запуском](https://github
.com/DavidVoitenko/proxy-workbench/blob/v3.3.
0/docs/download-warnings.md).

On Windows ARM
64 the tray icon may be missing at login. Lau
nch the app directly. Back up your workspace 
before updating. The desktop builds have no p
ublisher signature. [Check SHA-256 before ope
ning a download](https://github.com/DavidVoit
enko/proxy-workbench/blob/v3.3.0/docs/downloa
d-warnings.md#if-your-system-warns-about-a-do
wnload).

| Система · System     | Ф
айл · File                               
                                             
                                             
                                             
                                             
                                             
                |
| -------------------- | --
---------------------------------------------
---------------------------------------------
---------------------------------------------
---------------------------------------------
---------------------------------------------
---------------------------------------------
---------- |
| Windows x64          | [Уст
ановщик · Installer](https://github.c
om/DavidVoitenko/proxy-workbench/releases/dow
nload/v3.3.0/proxy-workbench-3.3.0-windows-x6
4-setup.exe) · [Portable ZIP](https://github
.com/DavidVoitenko/proxy-workbench/releases/d
ownload/v3.3.0/proxy-workbench-3.3.0-windows-
x64-portable.zip) |
| Mac · Apple Silicon  |
 [DMG](https://github.com/DavidVoitenko/proxy
-workbench/releases/download/v3.3.0/proxy-wor
kbench-3.3.0-macos-arm64.dmg) · [ZIP](https:
//github.com/DavidVoitenko/proxy-workbench/re
leases/download/v3.3.0/proxy-workbench-3.3.0-
macos-arm64.zip)                             
               |
| Mac · Intel          | [D
MG](https://github.com/DavidVoitenko/proxy-wo
rkbench/releases/download/v3.3.0/proxy-workbe
nch-3.3.0-macos-x86_64.dmg) · [ZIP](https://
github.com/DavidVoitenko/proxy-workbench/rele
ases/download/v3.3.0/proxy-workbench-3.3.0-ma
cos-x86_64.zip)                              
            |
| Linux · Python 3.11+ | [Pyth
on wheel](https://github.com/DavidVoitenko/pr
oxy-workbench/releases/download/v3.3.0/proxy_
workbench-3.3.0-py3-none-any.whl)            
                                             
                                             
                                             
        |

[Исходный код · Source
](https://github.com/DavidVoitenko/proxy-work
bench/releases/download/v3.3.0/proxy-workbenc
h-v3.3.0.tar.gz)

## One proxy list for sever
al sites

Select up to eight saved checks and
 export the addresses that worked on every si
te. You can also compare providers using the 
same sample, estimate the cost per successful
 request and share a report without proxy add
resses.

Large TXT imports resume using less 
memory. When a private HTTPS request fails, y
ou can see which step failed and whether the 
certificate check succeeded.

[User guide](ht
tps://github.com/DavidVoitenko/proxy-workbenc
h/blob/v3.3.0/docs/manual.en.md) · [Roadmap]
(https://github.com/DavidVoitenko/proxy-workb
ench/blob/v3.3.0/docs/next.md#en)

<!-- end r
elease notes -->

<details>
<summary>Подр
обный список изменений ·
 Detailed changes</summary>

### Personal che
cks, subscriptions and release files

- [Read
 the last HTTPS stage](docs/proxies/personal-
nodes.md#read-the-check-stage) after an inter
ruption. Import private Xray and V2Ray Shadow
socks JSON lists.
- [Check an approved subscr
iption](docs/gateway/ssh-port.md#verify-the-s
ubscription-before-sending-it-to-the-server) 
locally before SSH. With `--require-all-nodes
` the session closes without a handoff if eit
her service check fails.
- Read [shared resul
ts](docs/development/api-results-performance.
md#polling-for-addresses-shared-by-private-jo
bs) faster on repeated API requests. Compare 
provider costs by service, save a printable a
nonymized report and inspect subsequent check
s of a replacement separately from its receip
t.
- [Fetch installers for multiple computers
](docs/program/update-mirrors.md#fetch-for-se
veral-computers-in-one-pass) together. Compar
e published asset IDs and SHA-256 digests wit
h `verify-release inventory`.

### Личны
е проверки, подписки и фа
йлы выпуска

- После прер�
�вания доступен [этап про
верки HTTPS](docs/proxies/personal-nodes
.md#read-the-check-stage). Поддержан
 импорт личных списков Sha
dowsocks из JSON Xray и V2Ray.
- Пере�
� SSH можно [проверить согл
асованную подписку](docs/gat
eway/ssh-port.md#verify-the-subscription-befo
re-sending-it-to-the-server) локально
. С `--require-all-nodes` сбой любо�
�о из двух путей прерывае
т сеанс до выдачи профил�
�.
- Ускорены повторные за
просы [общих результатов
 API](docs/development/api-results-performanc
e.md#polling-for-addresses-shared-by-private-
jobs). Доступны расчёт стои
мости по сервисам, печат�
�ый отчёт без адресов и р�
�зультаты проверок после
 замены отдельно от исхо�
�ной квитанции.
- [Установ
щики для нескольких маши
н](docs/program/update-mirrors.md#fetch-for-
several-computers-in-one-pass) можно с�
�ачать за один запуск. Ко�
�анда `verify-release inventory` свер
яет ID опубликованных фай
лов и SHA-256.

### Shared search results
, provider trials and portable recovery

- Fi
nd addresses that passed every selected servi
ce across 2–8 private jobs in Desktop, the 
API, `watch-jobs` or Python. Read overlapping
 country and protocol selections together.
- 
Compare one fixed sample of 2–5 providers o
n 2–4 owner-operated services. Each stage n
eeds confirmation. Export anonymized results 
even after stopping.
- Continue a manual chec
k while a previous system DNS lookup finishes
. Avoid a SQLite conflict between API auditin
g and the first result of a batch.
- Compare 
saved direct responses across failures, disti
nguish an IPv6 site failure from an exit chan
ge and check which local quota would run out 
first.
- Import private SIP008 v1 lists, chec
k Mac application rules locally and compare a
 client's downloaded VPN profile with the las
t complete transfer.
- Use a separate trusted
 Windows x64 CLI to recover a signed portable
 kit before opening a profile. The kit and re
covery tool must share a verified publisher.

- Back up, upgrade, restore and verify a Linu
x AppImage and its profile from a trusted cop
y without installing Python.

### Общие 
результаты поиска, сравн
ение провайдеров и перен
осимые копии

- В Desktop, API, `
watch-jobs` и Python можно получи
ть адреса, прошедшие каж�
�ую из 2–8 выбранных личн�
�х проверок. Пакетный пои
ск учитывает пересечени�
� фильтров стран и проток
олов.
- Серия по 2–4 своим 
сервисам сравнивает одн�
� и те же записи 2–5 прова�
�деров. Каждый этап требу
ет подтверждения. Обезли
ченную выгрузку можно со
хранить и при досрочной �
�становке.
- Ручная прове�
�ка отдаёт незавершённые
 позиции, пока старый зап
рос DNS ещё выполняется. И�
�правлен конфликт SQLite пр�
� одновременной записи п�
�рвого результата и журн�
�ла API.
- По сохранённым да
нным можно сравнить прям
ые ответы при повторных �
�тказах, отличить сбой са
йта от изменения выхода I
Pv6 и оценить, какой лимит 
трафика закончится перв�
�м.
- Для личных узлов дос�
�упен импорт SIP008 v1. На Mac м
ожно проверить правила п
риложений. Файл подписки
 с устройства можно свер�
�ть с последним полность�
� отправленным профилем.

- В Windows x64 подписанный пе�
�еносимый комплект можно
 восстановить до открыти
я профиля через отдельны
й доверенный CLI того же и�
�дателя.
- В Linux команды ре
зервирования, обновлени�
�, восстановления и сверк
и AppImage с профилем работа�
�т из самой программы без
 установки Python.

### Signed searc
hes, recovery and older computers

- Use `sig
ned-find` for a local private API search. Rev
iew one service retry with the remaining budg
et or follow recurring failures in `watch-job
s`.
- Choose a protocol or a rare country in 
large and sparse collections. Read long histo
ries faster with `--stable-only`. Plan for a 
rolled-back TXT batch with `stage-inputs --re
try-parts`.
- Compare a failed private HTTPS 
service directly from Desktop only after appr
oval. Reopen a recorded result without repeat
ing the request. Verify a selected database r
estore after an interrupted confirmation.
- C
heck an approved HTTPS POST locally in ProxyB
roker. For one encrypted account, `post-check
` requires its own separate approval before s
ending an empty POST to your test service.
- 
Choose an optional x86-64-v1 Mihomo core with
 `vpn --cpu compatible`, including offline de
livery and separate service approvals. Limit 
client verification memory with `--client-cac
he-mib`.
- Narrow exit protocols with signed 
regional rules and review completed profile w
rites. Read a USB modem group's usage and int
erruptions offline.

### Подписанны
й поиск, восстановление �
� старые компьютеры

- Ком
анда `signed-find` работает с л
ичным поиском через лока
льный API. По сбоям сервис�
�в можно согласовать пов�
�ор в пределах остатка бю
джета или проследить пов
торные ошибки в `watch-jobs`.
- 
Ускорен отбор по протоко
лу и редкой стране в боль
ших и небольших коллекци
ях, а также чтение длинно
й истории через `--stable-only`.
 Для отката партии TXT мож�
�о заранее рассчитать за�
�ас через `stage-inputs --retry-parts`
.
- В Desktop по явному подтве
рждению доступна прямая 
проверка одного своего HT
TPS-сервиса. Потерянный ре
зультат можно прочитать 
без повторного запроса. �
�ля уже восстановленной �
�азы доступна сверка с вы
бранной копией.
- ProxyBroker ч
итает подтверждение ран�
�е выполненного HTTPS POST. Дл
я отдельной записи файло
вого хранилища команда `p
ost-check` отправляет пустой 
POST на свой тестовый серв�
�с только после отдельно�
�о согласия.
- Команда `vpn -
-cpu compatible` устанавливает �
�ариант Mihomo для x86-64-v1. Под
держаны офлайн-доставка 
и отдельное одобрение дл
я служб. Память проверки 
клиентских файлов огран�
�чивается через `--client-cache-
mib`.
- В региональных прав�
�лах можно сузить список 
протоколов выходов и про
верить отправки профиле�
�. Журнал группы USB-модемо
в позволяет разобрать ра
сход и обрывы офлайн.

### S
earch recovery and private checks

- Preview 
and resume one private API search with signed
 limits. Review the original queue, charges a
nd remaining budget after a lost connection.

- Reduce work on overlapping TXT imports, var
ied API results, long encrypted histories and
 offline client checks.
- Track recurring pri
vate HTTPS failures in Desktop. In the CLI, c
ompare one failed service with a separately a
pproved direct GET. A timeout on one service 
preserves the other services’ successful ob
servations.
- Import private Xray and V2Ray T
CP/TLS JSON lists. Require a verified service
 response before opening a personal ProxyBrok
er port. Compare IPv6 echo and site checks ac
ross saved runs.
- Restore a chosen database 
backup by its digest and check schedule chang
es after an interrupted update.
- Reopen loca
l HAR manifests in Desktop, refresh your own 
Telegram HTML and approve a temporary Android
 USB check for a single HTTPS service.

### �
�осстановление поиска и �
�ичные проверки

- В API мож
но продолжить личный пои
ск с подписанными лимита
ми и перед подтверждение
м проверить остаток очер
еди, затраты и доступный 
бюджет.
- Сокращены повто
рные операции при сборе �
�з пересекающихся TXT, обн�
�влении рейтинга, чтении 
длинной истории из зашиф
рованного файла и провер
ке клиентских комплекто�
�.
- В Desktop видны повторные
 отказы сервисов. В CLI дос
тупно отдельное сравнен�
�е с прямым GET по согласию
 владельца. При тайм-ауте
 одного сервиса сохраняю
тся успешные наблюдения 
остальных.
- Добавлены им
порт личных списков Xray и 
V2Ray в JSON для TCP с TLS, услови
е проверки сертификата д
ля порта ProxyBroker и сравнен
ие двух сохранённых пров
ерок IPv6.
- Можно выбрать р
езервную копию по контро
льной сумме и увидеть, ка
к изменились расписания 
после прерванного обнов�
�ения.
- Desktop открывает на�
�оры собственных HAR по ма�
�ифесту, обновляет личну�
� страницу Telegram и поддерж
ивает одноразовое подтв�
�рждение USB-проверки чере
з Android.

### Search, private queues and d
esktop clients

- Inspect a saved search with
 `quick-find --inspect-plan` without restarti
ng it. Compare the same service and queue pos
ition across retries in Desktop, `service-evi
dence`, the jobs API and `watch-jobs`.
- Shar
e lookups and sort work across overlapping lo
cal filters. Reuse unchanged job measurements
. Decode repeated fields once when loading a 
new ranking. Keep all access, expiry and file
 checks.
- Restore a matching private check p
rofile after a restart. Review the current pa
ge of marked IP2Proxy results together before
 pausing eligible exits for an hour. Apply a 
shared traffic limit to a group of approved L
inux USB modem ports.
- Keep signed TCP desti
nation limits when transferring full profiles
 between Clash and sing-box. Identify officia
l archives for both cores locally. Select ARM
64 under Rosetta and move a verified older In
tel selection with `vpn --move-from-intel`.
-
 Keep device name and lifetime drafts during 
activation checks. Handle concurrent schedule
 monitoring and edits. Refresh a private Tele
gram page, compare two consecutive IPv6 check
s and preserve the order of local HAR records
.
- Save SSH receipts before starting a tempo
rary session and verify its closure after los
ing the response. Pin the entry file and argu
ments for trusted ProxyBroker scripts. Option
ally require offline build provenance before 
staging an update from a mirror.

### Пои�
�к, личные очереди и клие�
�тские приложения

- Кома�
�да `quick-find --inspect-plan` показ�
�вает состояние поиска б�
�з перезапуска. В Desktop, `serv
ice-evidence`, API заданий и `watch-j
obs` видны результаты для �
�аждого сервиса и исходн�
�й позиции после паузы.
- �
�ри совпадении условий н�
�сколько фильтров исполь
зуют уже отобранные и от�
�ортированные записи. API �
�овторно использует неиз
менившиеся результаты з�
�даний и быстрее читает р
ейтинг с повторяющимися 
полями. Проверки доступа
, сроков и файлов сохране
ны.
- После перезапуска м�
�жно загрузить подходящи
й профиль личной проверк
и. Все подходящие выходы 
на странице IP2Proxy можно п�
�иостановить на час посл�
� сверки. Группа согласов
анных портов USB-модемов в
 Linux может использовать о
бщий лимит трафика.
- Пер�
�нос полных профилей меж�
�у Clash и sing-box сохраняет ог
раничения TCP-портов. Доба
влено локальное распозн�
�вание официальных архив
ов обоих ядер. Под Rosetta вы
бирается ARM64. Для переход
а с проверенной версии Int
el есть `vpn --move-from-intel`.
- При
 проверке активации сохр
аняются черновики имени 
и срока. Исправлен конфл�
�кт фонового опроса с изм
енением расписания. Дост
упны обновление личной с
траницы Telegram, сравнение �
�вух последовательных пр
оверок IPv6 и сохранение п�
�рядка записей HAR.
- Журна�
� SSH позволяет проверить �
�авершение временного се
анса после потери ответа
. Для своего скрипта ProxyBro
ker можно закрепить основ�
�ой файл и аргументы. Пер�
�д подготовкой обновлени
я с зеркала можно потреб�
�вать офлайн-проверку пр�
�исхождения сборки.

### Priv
ate checks, faster result reads and VPN profi
les

- Compare recent HTTPS checks in Desktop
, `watch-jobs --snapshot-digest` or one API r
equest for up to 20 private jobs. Reuse uncha
nged sections of a verified ranking. Retry re
paired companion files without republishing.

- Resume an interrupted site and IPv6 echo ch
eck, a search with signed regional limits, or
 review of previous Webshare requests. Previe
w a stopped database with `doctor --migration
-plan` and try the migration on a private cop
y. Concurrent application starts wait for one
 migration.
- Enable IPv6 TCP for an approved
 personal HTTPS exit after both address famil
ies are confirmed as IPv6 in the same check. 
Keep UDP blocked except for intercepted DNS. 
Review the matching platform profile with `--
confirm-ipv6`. Live routing was tested in iso
lated Linux.
- Check download hashes offline,
 compare active client files, pin a profile w
ith sing-box and review previously exported p
ersonal profiles. Inspect a manual Android US
B forward, active Linux modems and saved HTTP
S receipts. Replay a complete private HAR tes
t series offline.
- Show installed tunnel con
trols for one Desktop session through a nativ
e confirmation. Opening the panel does not st
art a service. Updated command completions an
d the standalone gallery module list.

### Л
ичные проверки, чтение р�
�зультатов и профили VPN

- 
В Desktop, `watch-jobs --snapshot-digest` и
 API можно сравнить истори
ю отказов HTTPS. В одном зап
росе API доступны до 20 лич�
�ых заданий. Чтение повто
рно использует неизмени�
�шиеся части проверенной
 публикации и замечает в�
�сстановление повреждён�
�ых файлов.
- После переры
ва можно продолжить пров
ерку сайта и IPv6-эха, поис�
� с подписанными лимитам�
� и просмотр заявок Webshare. 
Команда `doctor --migration-plan` по
казывает изменения схем�
� и позволяет проверить о
бновление на копии. При о
дновременном запуске пр�
�цессов база обновляется
 один раз.
- Для личного HTT
PS-прокси можно явно вклю�
�ить TCP по IPv6 после подтве
рждения IPv6 у цели и выход
а за одну проверку. При п�
�дготовке профиля укажит
е `--confirm-ipv6`. За исключени�
�м перехваченных запросо
в DNS, UDP остаётся заблокир
ованным. Маршрутизация п
роверена в изолированно�
� Linux.
- Добавлены офлайн-с
верка сумм выпусков, про�
�ерка клиентских файлов �
� закрепление версии sing-bo
x. Можно перепроверить вы
данный профиль, подключе
ние Android по USB и отчёты те�
�ефона, наблюдать за USB-мо
демами Linux и повторить се
рию собственных HAR без се
ти.
- Установленный тунне
ль можно открыть из наст�
�оек VPN на время сеанса Desk
top с подтверждением в сис
темном окне. Открытие не 
запускает службу. Исправ
лены подсказки для новых
 команд и состав автоном�
�ой галереи.

### Recovery, monitori
ng and client setup

- Inspect a TXT upload o
ffline with `stage-inputs --status`. Watch se
veral forecasts with `watch-jobs --eta`. Insp
ect service interruptions with `GET /v1/jobs/
{id}?recovery=true`.
- Choose stable saved ad
dresses and export encrypted Android pools in
 Desktop. Check SOCKS5 to a running approved 
server in an isolated Linux guest. Track grou
p failures and forecast shared traffic from r
eadings.
- `geo status --json` now reports th
e chosen directory and returns country and pr
ovider objects. Update consumers that parsed 
the old text values.

### Восстанов�
�ение, наблюдение и настр
ойка клиентов

- Для загр�
�зки TXT доступна локальна
я сверка `stage-inputs --status`. Не
сколько прогнозов собир�
�ет `watch-jobs --eta`. Состояние 
сервисов после перерыва 
показывает `GET /v1/jobs/{id}?recov
ery=true`.
- В Desktop доступны ст
абильные адреса и защищё
нный экспорт пула Android. В 
изолированной Linux можно �
�роверить SOCKS5 через свой 
работающий сервер. Истор
ия групп показывает отка
зы и восстановления, а по
казания провайдера позв�
�ляют оценить срок исчер�
�ания общего трафика.
- В `
geo status --json` исправлена па�
�ка данных. Страна и пров�
�йдер теперь представлен
ы объектами. Строковый р�
�збор прежних значений п�
�требуется обновить.

### St
able matches, device timers and private files


- Require a stable history in private HTTP 
and CLI searches. Load verified API snapshots
 faster when publications change.
- Connect o
ne static Webshare Dedicated plan separately,
 compare consecutive provider readings and co
mpare saved HTTPS reports offline.
- Create a
 temporary ten-minute recheck timer for a dev
ice link. Transfer an encrypted Android pool 
file by CLI. Verify an encrypted workspace tr
ansfer after restoration.

### Стабиль
ные результаты, таймеры �
�стройств и личные файлы


- Для поиска по личным ко
ллекциям в API и CLI доступе
н фильтр стабильности. П�
�и смене публикации сним�
�к API загружается быстрее
.
- Можно отдельно подклю�
�ить статический тариф Web
share Dedicated, сверить послед�
�вательные показания про
вайдера и сравнить сохра
нённые отчёты HTTPS.
- Для д�
�йствующей ссылки доступ
ен временный таймер повт
орных проверок с интерва
лом десять минут. В CLI мож
но подготовить зашифров�
�нный пул для Android и отдел
ьно проверить восстанов�
�ение рабочей папки.

### Mov
ing a workspace and resuming interrupted work


- Copy saved views and staged TXT parts wit
h the database. Desktop now shows the verifie
d backup path and checksum. A normal import a
udit record no longer blocks backups.
- Estim
ate reading time and the remaining byte allow
ance separately from check progress. Follow i
ndividual services across pauses and restarts
.
- Check device expiry against confirmed sch
edules, verify the closure of a temporary SSH
 session and resume partial signed catalog do
wnloads on the same mirror.

### Перено
с рабочих данных и продо�
�жение после сбоя

- С баз�
�й переносятся сохранённ
ые представления и подго
товленные TXT. В Desktop видны
 путь и контрольная сумм�
� проверенной резервной �
�опии. Запись об отказе п�
�инимать пароли при импо�
�те больше не мешает созд
авать копии.
- Для чтения 
TXT есть отдельный прогно�
� и расчёт нехватки байто
в. В истории задания видн
о восстановление каждой 
цели после перерыва.
- Вр�
�мя плановых проверок мо�
�но сравнить со сроками у
стройства. После обрыва S
SH можно проверить остано
вку временного сервера. �
�езавершённые файлы подп
исанного каталога можно 
дозагрузить с прежнего з
еркала.

### Personal clients and saved
 job access

- Export split routes for one ap
proved node from pinned subscriptions or mixe
d inputs. Recheck all selected destinations b
efore saving its credential.
- Apply collecti
on and pool permissions consistently to job p
ages, events, results and actions. Reuse a sa
ved Workbench or ProxyBroker JSON page to nar
row an offline selection.
- Compare counts of
 original private records after an interrupte
d update. Verify an uncertain branch update i
n the private GitHub workflow without repeati
ng the write.

### Личные клиент�
� и доступ к заданиям

- Дл
я одного узла из закрепл�
�нной подписки или смеша�
�ного списка можно сохра�
�ить раздельные маршруты
 после проверки всех выб�
�анных адресатов.
- В спис
ке заданий, событиях, рез
ультатах и командах дейс
твуют одинаковые права н
а коллекции и пулы. Сохра
нённая страница JSON из Workb
ench или ProxyBroker позволяет с
узить выборку без новых �
�апросов.
- После прерван�
�ого обновления можно св�
�рить количество сохрани
вшихся личных записей. П�
�и потере ответа GitHub резу
льтат обновления закрыт�
�й ветки сверяется без по
вторной записи.

### Private TXT
 uploads and saved work

- `stage-inputs` spl
its one or more private TXT lists, validates 
every part offline and resumes uploads to the
 local API. A lost reply can recover the orig
inal import ID.
- After an interrupted check 
the first new result is saved promptly. Pausi
ng and resuming skip redundant writes. Repeat
ed job reads reuse selected event positions. 
Short queues in a saved search share a databa
se read.
- Restore one schedule from an encry
pted file, recover a partial Oxylabs download
, review how a signed update affects active s
ubscriptions, or check a Windows application 
rule with one child process.

### Загру�
�ка личных TXT и продолжен�
�е работы

- `stage-inputs` делит
 один или несколько TXT на 
части, проверяет их лока�
�ьно и продолжает загруз�
�у через локальный API. Пос
ле потери ответа можно п�
�лучить прежний ID импорт�
�.
- После перерыва первый
 новый результат сохраня
ется сразу. Пауза и продо
лжение пропускают лишни�
� записи в базу. Повторно�
� чтение использует сохр�
�нённые позиции событий. 
Поиск по коротким очеред
ям читает данные группам
и.
- Можно восстановить о�
�дельное расписание из з�
�шифрованного файла, доз�
�грузить список Oxylabs, пос�
�отреть последствия обно
вления для подписок и пр�
�верить правило Windows на о�
�ном дочернем процессе.

#
## Job progress and device recovery

- Read s
aved bytes and remaining rows for staged list
s through the API and `watch-jobs`. Identical
 concurrent batch searches can share a snapsh
ot after access checks.
- Resume cancelled in
staller and core downloads after reviewing th
e mirror order again. Test each protocol befo
re reissuing multiple client profiles. Approv
e regional subscription updates for selected 
links.
- Reconnect an Android USB session wit
h a fresh password, pair a signed macOS helpe
r with Desktop, or retry a stopped Windows se
rvice while keeping its guard active. Restore
 tray commands after a successful system prox
y rollback.

### Ход проверки и �
�осстановление на устрой
ствах

- В API и `watch-jobs` видн
ы сохранённые байты и ос�
�аток строк в подготовле�
�ных списках. После прове
рки доступа одинаковые п
араллельные запросы по г
руппам могут читать общи
й снимок.
- Загрузку уста�
�овщика и ядра можно прод
олжить после повторного 
согласования зеркал. Пер
ед перевыпуском профиле�
� доступна проверка кажд�
�го протокола. Подписанн�
�е обновления региональн
ых правил включаются для
 выбранных ссылок.
- Посл�
� перерыва на Android можно о
ткрыть новый USB-сеанс с н�
�вым паролем. В macOS доступ
на привязка подписанног�
� помощника к Desktop, в Windows �
�� повторный запуск остан
овившейся службы с дейст
вующей защитой. После ус�
�ешного восстановления с
истемного прокси команд�
� трея снова доступны.

### 
Private collection searches and connectivity


- Compare up to eight sets of filters in Des
ktop, `quick-find --cached-batch` or `POST /v
1/collections/{id}/matches/batch`. Each reque
st uses a single read of saved results. Local
 file imports can resume at the next committe
d line after a crash.
- Save a personal selec
tion, preview a recheck of stale entries, pau
se a private queue on a service interruption 
and continue with the remaining budget.
- Pre
pare Webshare replacement proposals on a loca
l schedule. Review each replacement before su
bmission.
- Import the new device invitation 
in sing-box for Android. The owner can see wh
en the client last updated its profile. On Li
nux, restore a protected gateway after a netw
ork change and pause it at home.

### Пои�
�к по коллекциям и восста
новление связи

- Сравнит
е до восьми наборов филь�
�ров в Desktop, `quick-find --cached-batc
h` или `POST /v1/collections/{id}/matches/
batch`. Каждая группа испол�
�зует один и тот же снимо�
� результатов. После авар
ийного выхода разбор лок
ального файла продолжае�
�ся со следующей строки.
-
 Сохраните выборку из ли�
�ного списка, проверьте у
старевшие записи и продо
лжите прерванное задани�
� с прежним остатком бюдж
ета.
- Настройте расписан
ие локального отбора пре
дложений Webshare. Каждая за�
�ена требует подтвержден
ия.
- Передайте приглашен
ие в sing-box для Android и прове
рьте время последнего об
новления у владельца. В Li
nux шлюз может восстанови�
�ься после смены сети и п�
�иостановиться дома.

### Se
arch, providers and recovery

- Resume staged
 text files at the last committed line after 
interruption. Preserve the byte budget and ch
eck the complete file identity. Concurrent pr
ivate collection requests can share a scan wh
en filters and access match.
- In Desktop, co
mpare two Workbench HAR files, diagnose a per
iod, filter IPv6 history, merge a ZeroOmega b
ackup and look up interrupted Webshare operat
ions. Confirm an estimate separately from the
 replacement.

- Filter repeated result pages
 by latency or stability without rebuilding t
he same selection. Compare saved service fail
ures by path, view separate IPv6 site and exi
t results, and locate the slowest phases in t
wo HAR files.
- Recover a completed named nod
e check without repeating its probes. Python 
consumers can acknowledge a result after proc
essing it. The provider calendar can retry fa
iled scheduled reads.
- Compare interrupted u
pdates with an encrypted backup. Keep a porta
ble Windows profile closed during an incomple
te installation. Retain the recovery journal 
if another application changes the system pro
xy.
- Review multiple exact domain pairs befo
re exporting direct routes, and compare VPN t
rust decisions over time. In the Android clie
nt, a lost mobile connection ends a USB sessi
on.

### Поиск, провайдеры и 
восстановление

- После о
брыва разбор подготовле�
�ного TXT продолжается с п�
�следней записанной гран
ицы строки. Бюджет сохра�
�яется, приложение сверя�
�т содержимое всего файл�
�. Параллельные запросы к
 личной коллекции могут �
�спользовать общий прохо
д при одинаковых фильтра
х и доступе.
- В Desktop можно
 сравнить два HAR из Workbench, 
провести диагностику за 
период, отобрать адреса �
�о истории IPv6, дополнить �
�опию ZeroOmega и найти прерв�
�нные операции Webshare. Подт
верждение расчёта и заме
ны разделено.

- Ускорена 
повторная выдача страни�
� с фильтрами задержки и �
�табильности. История ра�
�личает отказы на разных 
маршрутах. Можно раздель
но проверить IPv6 сайта и в
ыхода и сравнить время о�
�дельных этапов запроса �
� двух файлах HAR.
- Завершё
нную проверку личных узл
ов можно снова открыть б�
�з повторных проб. Клиент
 Python умеет подтверждать �
�бработку результата. В к
алендаре провайдеров мо�
�но повторить неудачные �
�лановые запросы.
- После 
обрыва обновления можно 
сверить данные с зашифро
ванной копией. Переносим
ая сборка Windows откажется 
открывать неполную уста�
�овку. Если изменились си
стемные настройки прокс�
�, журнал восстановления 
сохраняется.
- В правила D
IRECT можно добавить неско�
�ько доменов с вариантам�
� `www`. В отчёте VPN видны из�
�енения допуска. На Android п
отеря мобильной сети зав
ершает сеанс по USB.

</details>


## [3.2.0] — 2026-12-18

### Proxy Workbe
nch 3.2.0

[Выпуск 3.2.0](https://githu
b.com/DavidVoitenko/proxy-workbench/releases/
tag/v3.2.0) содержит тот же ко
д, что и [предварительный
 выпуск](https://github.com/DavidVoiten
ko/proxy-workbench/releases/tag/preview-3.2.0
). Перед установкой сохра
ните резервную копию дан
ных. Часть проверок Windows �
� Linux завершилась с ошибк�
�ми. Сборка для Mac с Intel не 
запустилась и в выпуск н�
� вошла.

- **Mac с чипом M (Apple
 Silicon)** · [DMG](https://github.com/David
Voitenko/proxy-workbench/releases/download/v3
.2.0/proxy-workbench-3.2.0-macos-arm64.dmg) �
� [ZIP](https://github.com/DavidVoitenko/prox
y-workbench/releases/download/v3.2.0/proxy-wo
rkbench-3.2.0-macos-arm64.zip)
- **Windows x6
4** · [Установщик](https://github.
com/DavidVoitenko/proxy-workbench/releases/do
wnload/v3.2.0/proxy-workbench-3.2.0-windows-x
64-setup.exe) · [Переносимый ZIP]
(https://github.com/DavidVoitenko/proxy-workb
ench/releases/download/v3.2.0/proxy-workbench
-3.2.0-windows-x64-portable.zip)
- [Python wh
eel](https://github.com/DavidVoitenko/proxy-w
orkbench/releases/download/v3.2.0/proxy_workb
ench-3.2.0-py3-none-any.whl) · [Полный
 архив исходников](https://git
hub.com/DavidVoitenko/proxy-workbench/release
s/download/v3.2.0/proxy-workbench-3.2.0-sourc
e.tar.gz) · [SHA256SUMS](https://github.com/
DavidVoitenko/proxy-workbench/releases/downlo
ad/v3.2.0/SHA256SUMS)

- Результаты
 поступают во время сбор�
�. После паузы можно прод�
�лжить проверку личного �
�писка, а API отбирает стаб
ильные адреса по сохранё
нной истории.
- Добавлены
 импорт и обновление лич�
�ых списков провайдеров, 
группы, бюджеты и диагно�
�тика отказов с сопостав�
�ением DNS и HTTPS.
- В [реестр�
� выпуска](https://github.com/DavidVoi
tenko/proxy-workbench/blob/v3.2.0/docs/confir
med-3.2.0.ru.md) перечислены вс�
� 122 подтверждённых требо
вания. Для каждого указа�
�ы условия проверки. Отде
льный VPN-клиент Android соби�
�ается из `native/android-vpn` в ар
хиве исходников.
- Устано
вщики для Windows и macOS без п�
�дписи издателя. Сверьте 
SHA-256 перед запуском. [Рук�
�водство](https://github.com/DavidVoit
enko/proxy-workbench/blob/v3.2.0/docs/manual.
ru.md) · [Проверка загрузки]
(https://github.com/DavidVoitenko/proxy-workb
ench/blob/v3.2.0/docs/download-warnings.md).


### Release highlights

[Release 3.2.0](http
s://github.com/DavidVoitenko/proxy-workbench/
releases/tag/v3.2.0) uses the same code as th
e [prerelease](https://github.com/DavidVoiten
ko/proxy-workbench/releases/tag/preview-3.2.0
). Back up your workspace before installing. 
Some Windows and Linux checks failed. The Int
el Mac app failed to start and is omitted. Th
e [release inventory](https://github.com/Davi
dVoitenko/proxy-workbench/blob/v3.2.0/docs/co
nfirmed-3.2.0.ru.md) lists all 122 accepted i
tems across the three project roadmaps. Nativ
e VPN applications require separate builds fr
om the source archive. Windows and macOS inst
allers have no publisher signature. Check SHA
-256 before opening a file. [User guide](http
s://github.com/DavidVoitenko/proxy-workbench/
blob/v3.2.0/docs/manual.en.md) · [Download w
arnings](https://github.com/DavidVoitenko/pro
xy-workbench/blob/v3.2.0/docs/download-warnin
gs.md#if-your-system-warns-about-a-download).


- **Mac with an M-series chip (Apple Silico
n)** · [DMG](https://github.com/DavidVoitenk
o/proxy-workbench/releases/download/v3.2.0/pr
oxy-workbench-3.2.0-macos-arm64.dmg) · [ZIP]
(https://github.com/DavidVoitenko/proxy-workb
ench/releases/download/v3.2.0/proxy-workbench
-3.2.0-macos-arm64.zip)
- **Windows x64** · 
[Installer](https://github.com/DavidVoitenko/
proxy-workbench/releases/download/v3.2.0/prox
y-workbench-3.2.0-windows-x64-setup.exe) · [
Portable ZIP](https://github.com/DavidVoitenk
o/proxy-workbench/releases/download/v3.2.0/pr
oxy-workbench-3.2.0-windows-x64-portable.zip)

- [Python wheel](https://github.com/DavidVoi
tenko/proxy-workbench/releases/download/v3.2.
0/proxy_workbench-3.2.0-py3-none-any.whl) · 
[Full source archive](https://github.com/Davi
dVoitenko/proxy-workbench/releases/download/v
3.2.0/proxy-workbench-3.2.0-source.tar.gz) ·
 [SHA256SUMS](https://github.com/DavidVoitenk
o/proxy-workbench/releases/download/v3.2.0/SH
A256SUMS)

- Read IPRoyal Residential sub-use
rs by API token, including pagination, traffi
c eligibility and separate approval for chang
ed access. Datacenter file import remains ava
ilable.
- Resume a private node check at the 
next unconfirmed service. Compare saved DNS a
nd HTTPS evidence and export IPv6 results con
firmed across two runs.
- Reduce work for lat
ency-filtered collection reads and group quer
ies with a shortfall. Support filtering by a 
previously measured HTTP judge level.
- Compa
re regional mirror plans and prepare signed c
omponents together in Desktop. Choose applica
tions for one Android VPN session.
- Resume a
 streaming check without fetching fully saved
 feeds again after an interrupted close. Prev
iew check schedules without creating jobs and
 read combined search results directly in Pyt
hon.
- Check up to eight owned services with 
a mix of personal node files and subscription
s. Open one approved SSH profile from a finis
hed group.
- Compare stored DNS and HTTPS res
ults in Desktop and replay an approved HAR re
sponse offline in the CLI.
- Recheck signed i
nstructions before printing an invitation. Re
peat the IPv4 check on one phone link and sav
e the results locally.
- Fix Android VPN star
tup when the default network callback reports
 Workbench's own tunnel. The service follows 
the physical network selected for the exclude
d app and keeps traffic paused without an eli
gible link.
- Reuse checked collection entrie
s during streaming intake. Speed up rare-coun
try searches and repeated pages of historical
 results.
- Save progress across CLI restarts
 for private node checks. Watch combined matc
hes asynchronously and read annotated ProxyBr
oker reports.
- Reuse verified assets after i
nterrupted downloads. Check different client 
upgrades for individual recipients.
- Downloa
d an approved HAR response from Desktop and f
ilter private proxies using two completed IPv
4 and IPv6 checks of the same site.
- Show th
e first results earlier during streamed intak
e and reduce repeated cursor reads. Speed up 
overlapping search quotas and rare-country lo
okups with local GeoIP.
- Recover a dropped I
PRoyal Residential page when the server prove
s the earlier pages match. Retry selected SSH
 connection timeouts before GET.
- Check all 
original services before exporting a private 
Android pool. Compare interrupted transfers w
ith stored DNS evidence and replay one approv
ed entry in an offline HAR series.
- Review a
 signed region, local DNS binding and mirrors
 together before changing a mirror list.
- Fi
lter published results by confirmed history w
ith `stable_only=true`. Reduce unnecessary de
coding in collection searches and speed up th
e first read after a long gap in a running jo
b.
- Read due provider lists in parallel. Com
pare two cumulative traffic readings for each
 personal login. Reuse the latest ProxyBroker
 results by address.
- Resume named node chec
ks in Desktop. Review the original exits of a
 device subscription and see when their oldes
t check expires.
- Read a CSV header from a l
ocal client. Preserve Mac architecture covera
ge across cask upgrades. Allow a reviewed Lin
ux modem port to pause briefly and resume onl
y on the original connection.
- Parse large l
ine-oriented HTTP feeds in linear time and ro
ll back failed database writes. Stream stable
 selections through the top and random endpoi
nts. Share verified work across overlapping s
earches.
- Import an owner-selected Oxylabs E
nterprise list and recover your own Telegram 
exports locally. Check which service and prox
y pairs still lack results after an outage.
-
 Review recovery before restoring system prox
y settings and restart an interrupted Windows
 service without disabling the network guard.

- Add an Android handoff for Hiddify and ver
ify manual updates in Hiddify and FlClash.
- 
Stage credential-free lists for a streamed lo
cal API run on POSIX. Resume a typed union wa
tch after restarting the Python client. Reduc
e first-page cost for stable results.
- Save 
unfinished private checks after losing the co
nnection. Export two matching IPv4 and IPv6 r
uns from an encrypted file. Recheck a saved b
atch trust decision.
- Distinguish activation
 from browser verification and subsequent cli
ent requests. Clean up Android USB forwards a
fter a client crash. Check local macOS app ro
uting before using it.
- Recheck a complete i
nstaller left by an interrupted mirror downlo
ad and validate current settings before copyi
ng.

## [3.2.0b7] Preview

Install the previe
w in a separate Python 3.11+ environment with
 a new data directory. This preview includes 
a wheel and a portable source ZIP. Native VPN
 clients are separate source projects.

- Fil
ter large saved result sets more quickly when
 many measurements share the same latency. Re
sume interrupted Proxy-Cheap and Proxy-Seller
 responses when the provider supports validat
ed ranges.
- Import personal sing-box outboun
d lists, compare approved HAR exchanges in De
sktop and combine checked MTProto and SOCKS5 
entries in a private Telegram page.
- Reissue
 device bundles with each client's selection 
intact. Switch servers in the Android VPN sou
rce client while retaining the existing TUN.

- Review signed regional mirror recommendatio
ns. Build private wheels with independent pub
lic keys for Desktop updates and asset catalo
gs.

### Integrated changes since 3.2.0b2

- 
Check an authorized HTTP proxy through a priv
ate HTTPS proxy for a single service, with an
 optional authenticated local port and no dir
ect fallback.
- Speed up latency ranking with
 late ties, reuse saved ProxyBroker JSON repo
rts as filters, verify all local backups and 
check a subset of downloaded packages offline
.
- Add individual client selections, mixed A
ndroid exports from Desktop, editing the save
d Android pool and named IKEv2 connections on
 Mac.
- Review a signed country update and fo
llow several recorded Webshare requests in De
sktop.
- Speed up private job ranking, mergin
g distinct matches and restoring a partially 
filled check queue. Show missing checks by se
rvice in Desktop and in the batch report.
- E
xport a checked mix of private files and pinn
ed subscriptions to Android and check each im
ported server before starting the VPN.
- Sele
ct a verified backup strictly before a UTC ti
me, preview regional settings by country and 
optionally download Desktop and signed assets
 in parallel.
- Compare approved reference ha
shes and read quarantine details in Desktop.

- Request compact group results in `watch-job
s`, review one approved HTTP exchange offline
 and report the quarantine deadline for a cha
nged certificate or body.
- Restore a databas
e from a read-only workspace and validate sav
ed installer bytes before resuming.
- Add sig
ned invitation guides, compare consecutive po
rt checks and review unsupported URI rows ind
ividually.
- Pause Android VPN traffic on non
-cellular networks by request and wait for st
able readings after repeated Wi-Fi changes on
 Linux.
- Prepare the installer, Mihomo core 
and signed data in one approved download. Res
tore the last verified database backup into a
 new folder when a newer copy is unusable.
- 
Return distinct matches with per-job minima i
n the local API. Show service pauses separate
ly from unfinished checks and review several 
recorded Webshare replacements together.
- Ch
eck combined private files and subscriptions 
in Desktop, compare active device versions, e
xport Telegram QR codes and repeat one approv
ed GET through a second group.
- Start severa
l reviewed USB modem ports together on Linux 
and require a signed release to cover all sel
ected countries.
- Import two authorized Scra
poxy lists in one review and assign both logi
n-based and password-free upstreams to authen
ticated clients on the same local port.
- Req
uire a minimum number of distinct results per
 job, cap memory for latency ranking and repe
at selected IPv6 measurements in Desktop.
- C
ombine personal node files and HTTPS subscrip
tions, host from a saved SSH profile and chec
k one Android USB connection with a temporary
 forward.
- Compare active subscription requi
rements with `vpn-compat`, export both Telegr
am link types together and verify downloads u
sing a separate checksum list.
- Validate sav
ed Mihomo download prefixes and keep mirror-s
pecific validators separate.
- Wait for disti
nct matches across jobs, rank the fastest eli
gible copies and append large resumed queues 
directly in SQLite.
- Resume interrupted Deco
do reads from an encrypted checkpoint when th
e provider supports byte ranges. Compare appr
oved JSON recordings and confirm service reco
very from Desktop.
- Reissue several private 
device bundles together, check USB modem bind
ings and handle network changes in the Androi
d and Mac VPN clients.
- Compare follow-up ve
ndor reports across the release files offline
.
- Confirm recovery after a shared service f
ailure with one separately approved direct st
atus check on the latest matching job.
- Rese
rve each client port until startup. Let Linux
 load verified TLS files through procfs on mi
nimal systems and deliver an HTTP refusal for
 a rejected small JSON request.
- Diagnose fa
ilures for each service and retry selected IP
v6 measurements. Read saved wait limits offli
ne, filter by earlier ProxyBroker reports and
 decode fewer results for small private searc
hes.
- Check which HTTPS ports received reque
sts and which DNS subscriptions still need a 
refresh. Verify device files offline and retr
y interrupted TCP setup for approved SSH prof
iles.
- Reuse verified components across sign
ed data releases. Create a new backup of curr
ent data if the previous recovery file disapp
eared during an update.
- Host one approved H
TTPS service over temporary Hysteria 2 and Sh
adowsocks 2022 inputs on a personal Linux ser
ver through SSH. Review the host key and rele
ase archive, then open the private subscripti
on or scan the QR locally.
- Resume a group w
ait with its original budget and select appro
ved addresses sooner in large queues. Keep th
e local port reserved through core validation
.
- Check multiple private subscriptions in D
esktop, verify several bundles with a running
 local core and recover DNS receipts and inte
rrupted phone reports.
- Review trust and sav
ed owner HAR journals in Desktop. Retry provi
der verification without repeating an update.
 Recover an interrupted database handoff and 
verify the full saved release proof before ap
plying new package catalogs.
- Wait for enoug
h current results in every selected job at on
ce. Concurrent initial group reads can share 
the same scan. Deadline filtering can skip un
necessary lookups.
- Check up to four private
 HTTPS subscriptions with individual pins, ex
port selected IPv6 matches from Desktop, rech
eck MTProto responses before export and accep
t redirected lists in the ProxyBroker adapter
.
- Test one approved service from your own A
ndroid phone over USB. The Android client req
uires a foreground session, mobile data and a
 temporary password. Verify the forwarded por
t and run a single HTTPS check from the CLI.

- Apply or restore signed data sets in Deskto
p, assign measured DNS to multiple local clie
nts and verify large private collections afte
r an update.
- Compare explicitly approved te
st JSON journals and prepare a private antivi
rus vendor report for manual review.
- On Lin
ux, bind a temporary authenticated port to ea
ch selected active USB modem for checking an 
approved HTTPS service. A lost binding stops 
that port.
- Read a single scoped snapshot ac
ross private search jobs through the API or C
LI. Reuse an unchanged group tag and limit re
sults per job. Speed up dense collections of 
saved measurements.
- Choose the service for 
a direct HTTPS comparison. Preview monthly SS
H costs in Desktop and keep an optional diagn
ostic HAR journal for authorized requests.
- 
Restore saved client assignments after import
ing replacement passwords. Verify the origina
l account and entries when retrying encrypted
 provider lists.
- Export selected nodes from
 several files and track delivery of an appro
ved DNS revision. Update a signed domain filt
er alongside sources, check profiles and GeoI
P. Verify original profile contents and colle
ction membership after installation.
- Follow
 several authorized searches in one CLI proce
ss with shared budgets and per-job snapshots.
 Skip unambiguous failures and over-limit tim
ings earlier when selecting saved matches.
- 
Check several local node files from Desktop. 
Compare HTTPS outcomes separately for each se
rvice and inspect credential changes before a
 provider update.
- Review saved SSH progress
 offline, check several device bundles togeth
er, compare saved HAR series and filter compl
eted IPv6 checks by site or exit.
- Reuse unc
hanged credential encodings during encrypted 
manual checks while preserving each synchroni
zed save.
- Filter active private search resu
lts by remaining validity before applying the
 result count. Concurrent identical reads can
 share one scan. Each caller's key and access
 are checked again.
- Compare HTTPS failures 
against a saved control in Desktop and the CL
I. Load only the needed personal account hist
ories when resuming manual checks.
- Merge se
veral local node files with duplicate detecti
on. Monitor profile sends for selected device
s in one operation. Resume delivery of a phon
e check report from its original tab.
- Resto
re a Decodo refresh from the encrypted file a
nd review Proxy-Seller credential changes bef
ore replacing access.
- Review monthly VPS es
timates before SSH checks, select a signed do
main blocklist and recover interrupted packag
e catalog updates.
- Resume a combined search
 without reopening pending lists when saved m
easurements still meet its goal. Skip decodin
g clearly slow results when a private job has
 a latency limit.
- Recheck saved Scrapoxy cl
ients before reopening their port. Resume Web
share downloads after a rejected ETag. Check 
up to four IPv6 rows concurrently under one r
ate limit.
- Import approved Clash YAML lists
 and match private Telegram SOCKS5 links to s
aved checks. Require all selected clients to 
accept an offline bundle and watch delivery o
f a changed subscription.
- Review the proxy 
and the service-reported IP for one approved 
session. Pause the observed proxy for that se
rvice without sending another GET.
- Check co
mplete sets of signed release files by platfo
rm. Reuse a verified GeoIP generation for unc
hanged Desktop lookups on POSIX.
- Rank short
 lists from active private searches with fewe
r record reads. Concurrent clients can share 
one ranking. Resume a wait for fresh matches 
without resetting its deadline.
- Reopen one 
reviewed node, resume SSH batches with comple
ted failures intact and export completed IPv6
 pairs offline. Import private Telegram links
 from a file.
- Allow a separate approved gro
up for a signed read of your own page after a
 local connection failure before CONNECT. Req
uire disjoint selections and respect service 
pauses.
- Wait for a new Linux tunnel recover
y and firewall snapshot, restore a signed por
table Windows kit to a new directory and bloc
k GeoIP reads during an incomplete signed res
tore.
- Export a reviewed Trojan/TLS pool for
 the separate Android client. Recheck every s
elected node and request explicit approval to
 transfer credentials for device-wide use. An
 optional test APK uses an isolated package I
D and a disposable signer.
- Require verified
 service certificates when reading private Pr
oxyBroker results. Report nested TLS certific
ate errors separately from connection failure
s.
- Check an IPv6 site and a separate echo i
n Desktop, reconcile an individual Webshare r
eplacement from its saved history and test Ma
c application routes with system curl or nc.

- Restore Linux TUN after an address change e
ven when a route omits its preferred source. 
Ignore temporary IPv6 churn.
- Check up to ei
ght owned HTTPS names through one personal no
de. Review each route, require a pass for all
 services before opening the client port, and
 export multiple /32 routes with the same che
cks.
- Bound saved searches for rare countrie
s with a SQLite index. Separate IPv6 reachabi
lity of an approved site from an independent 
exit measurement and flag repeated interrupti
ons at the same transfer size.
- Recheck indi
vidual accounts on the shared migration port.
 Recover a single Webshare replacement after 
a lost reply. Verify the current USB modem pa
th in Linux before trusting a metered port.
-
 Publish private snapshots with a same-host G
itea Actions runner, approve a measured DNS r
evision for a group of local subscriptions an
d verify the profiles Hiddify actually import
s.
- Count wire bytes in signed HARs. Allow a
 release download from an approved HTTPS mirr
or into a separate cache for another computer
.
- Moderate community profile pull requests 
on Gitea and import approved Git revisions fr
om Desktop. Recheck the commit and the destin
ation before saving an update.
- Support priv
ate Shadowsocks AEAD, Hysteria 2 and TUIC v5 
nodes for a reviewed HTTPS service. Import a 
verified subscription in Clash on Linux witho
ut including its secret in the display name. 
Deliver measured regional DNS to sing-box.
- 
Index published results incrementally for det
ail and observation requests. Retain the earl
iest match for each identifier and check coll
ection access per request.
- Detect DHCP sour
ce changes with the same gateway and retry fa
iled provider verification reads within the o
riginal polling budget.
- Use owner-approved 
HTTPS mirrors for signed assets, select measu
red types from saved ProxyBroker results and 
compare signed text fixtures in Chrome DevToo
ls.
- Use one pinned PAC and mutual Kerberos 
for an authenticated HTTPS CONNECT gateway. L
inux CLI supports MIT GSSAPI. Direct exceptio
ns still require exact confirmation.
- Keep a
n approved metered port on its mobile connect
ion. Check the active access point before and
 after a Wi-Fi reading and recover on roaming
 within the same SSID. Resume Linux TUN after
 sleep even if both system clocks advanced to
gether and keep the guard active when a route
 read fails.
- Apply private ProxyBroker resp
onse limits and status codes. Allow bounded T
CP retries on a missing route before any appl
ication bytes. Keep the port closed to new re
quests after a quality stop.
- Read a pinned 
local IP2Proxy PX10 file for measured exits. 
Reuse its compact range index only after rech
ecking the file digest.
- Support private App
Image storage and shutdown on FAT32 in Linux.
 Bind Mac client exports to approved child pr
ocesses. Reject conflicting mirror response l
engths and unexpected Homebrew application ta
rgets.
- Run the pinned self-hosted Firecrawl
 and Crawl4AI HTTP APIs from change-monitor. 
Retrieve each approved page through a single 
personal gateway and update history only afte
r successful cleanup.
- Export authenticated 
local client ports for Mihomo and sing-box. P
reserve ProxyBroker 0.3.2 output on request. 
Refresh tray actions when the interface becom
es available and ignore expired or overridden
 IP risk signals.
- Keep operator environment
 variables out of Proxmox container operation
s. Stop the Home Assistant panel cleanly duri
ng a Supervisor upgrade and preserve its sett
ings.
- Build a separate universal macOS IKEv
2 client using Apple Personal VPN. Inspect it
s bundle with `host-vpn personal`. Connecting
 requires Apple provisioning and user confirm
ation.
- Let a private search wait for change
d matches over HTTP and in watch-jobs. Compar
e service failures and recovery with timed co
ntrols. Choose an IPv6 destination from a rev
iewed domain lookup.
- Bind separate personal
 accounts to clients on a shared protected po
rt, export local HTTP ports as CSV and record
 a bounded diagnostic HAR for an approved tes
t page.
- Continue checks of a pinned subscri
ption, verify an exchange through a running L
inux core and apply a measured regional DNS r
evision to a local subscription.
- Add an opt
ional two-stage SignPath workflow for Windows
 release builds.
- Start checks while approve
d sources are still loading in the full Deskt
op form. Repeat the same run to recover compl
eted work. Print changing private matches wit
h `watch-jobs --matches` and resume a persona
l TLS node check with a short-lived receipt.

- Save a Scrapoxy group in the encrypted file
, recover interrupted Decodo refreshes, check
 multiple SSH profiles and show signed UDP re
sponses or explicit relay refusals in Desktop
.
- Install a signed catalog’s pinned Mihom
o core from Desktop, request mutual Windows K
erberos authentication and recover one interr
upted invitation download.
- When VirusTotal 
review is enabled, verify every release packa
ge and its attestation before attaching any o
f the reviewed files. No publication is trigg
ered by this change.
- Support conditional pr
ivate job reads while rechecking access and e
xpiration. Read small selections from large e
ndpoint-keyed queues without sorting the enti
re queue when the initial range suffices.
- C
onnect live signed release notices to downloa
d, native verification and the backup dialog.
 Offer a reversible Mac application exchange 
and a confirmed restart on supported builds.

- Check multiple saved SSH services, show IPv
4 and IPv6 path failures in Desktop, verify W
ebshare replacements after a lost reply and f
ilter previous protocol evidence in existing 
ProxyBroker scripts.
- Support mutual Kerbero
s verification, diagnostic headers for approv
ed signed requests, checked Linux server vers
ions, resumable signed core mirrors and a reg
ional sing-box profile refresh.
- Prepare a t
ime-limited GitHub Actions workflow for appro
ved, checked personal HTTP and SOCKS5 address
es in a dedicated private repository. Deliver
y requires a separate installation. The local
 generator never uploads files.
- Recover a W
ebshare queue after a lost response and retry
 interrupted verification reads. Preserve ser
vice cooldowns after storage faults and make 
repeated Proxmox recovery requests identifiab
le.
- Pause Linux VPN recovery at a captive p
ortal, recover a lost subscription response o
nce and stop waiting for stalled device activ
ation.
- Restore a portable AppImage and prof
ile into a separate directory, recover signed
 asset history and keep local profile edits d
uring gallery synchronization.
- Stop pending
 personal DNS and TCP setup on a service paus
e, preserve completed replies and defer count
ry lookups on broad match requests. Select ac
counts by exit history and compare the two pr
oxy IP families in saved checks.
- Offer an H
TTPS check on SSH connect. Wait for stable ne
twork readings before resuming a trusted Wi-F
i exit. Identify local clients on macOS, diag
nose Windows application rules and include pr
evious measurements in an offline VPN review.

- Keep shared local ProxyBroker arguments an
d transfer a private group snapshot as a stan
dalone Git bundle.
- Reduce the cost of short
 match queries on sparsely published collecti
ons. Try the other IP family once when a pers
onal proxy has no route before TCP connects.

- Keep a reviewed Scrapoxy account on a fixed
 password-protected port. Let a page monitor 
retain its port and remaining budget across t
wo approved networks.
- Download a personal s
plit TUN file in Desktop and export Telegram 
SOCKS5 links and QR codes from the encrypted 
file with separate consent for plaintext cred
entials.
- Check local Mihomo and sing-box cl
ients on Linux. Recheck Windows service route
s after sleep, verify signed Windows setup be
fore an optional restart and move portable se
ttings between signed Windows ZIPs.
- Resume 
a signed source, check and GeoIP update using
 approved mirrors.
- Add opt-in checks for th
e current network IP and measured public exit
s. Temporarily exclude a measured exit in the
 local gateway and group ports when the provi
der flags both proxy activity and possible co
mpromise.
- Reuse the last broad throughput s
election across API pages while all filter bo
undaries and permissions still match. Identif
y the affected service in a saved multi-targe
t check even without a direct comparison for 
that service.
- Check authenticated HTTPS pro
xy compatibility with local Mihomo and sing-b
ox. Export personal entries with both exit an
d destination IPv6 evidence. Change or restor
e corporate PAC settings and configure stable
 home IP observations in Desktop.
- Update a 
Linux AppImage in a new directory, resume a p
rivate Git archive, compare verified HAR fiel
ds and record a bounded series of changedetec
tion.io snapshots on Linux.

- Admit filtered
 checks in bounded batches under one transact
ion and reduce first-page work for broad API 
queries. Distinguish a saved DNS failure from
 a connection outage in Desktop and the CLI.

- Recover a dedicated Linux home gateway on t
he same verified uplink. Verify the entire ac
tivated subscription before enabling copy, do
wnload or app handoff. Test both HTTP and SOC
KS5 for each selected local client.
- Import 
and archive multiple signed profiles in Deskt
op. Review a saved Webshare queue and approve
 one replacement at a time. Recover an interr
upted regional DNS update on Windows.
- Expor
t a ZeroOmega backup from the running persona
l gateway. Save private Git snapshots of appr
oved local ports and set TCP queue options fo
r ProxyBroker.
- Carry the remaining device b
udget across approved network changes for Pla
ywright MCP and Browser Use. Add Windows laun
ch support for these two checks. Native Windo
ws behavior remains unverified.

- Add an exp
erimental demand-start Windows TUN service fo
r one administrator-installed personal profil
e, a CLI digest review and Desktop controls. 
Windows routing and driver operation remain u
nverified. The private kit now requires separ
ate consent for persistent WFP rules. Local r
ecovery can be necessary even after a reboot.
 Enforcement on Windows remains unverified.
-
 Keep completed checks when the personal TLS 
core stops. Reconnect saved SSH accounts afte
r confirmed cleanup. Review route changes, fa
ilures and recorded pauses from private sessi
on receipts offline.
- Retry a failed Windows
 core with a rolling limit. Compare a profile
 against Windows IP Helper data and prepare a
n optional PF anchor for an installed Mac hel
per. The Mac filter requires separate activat
ion and does not clear active PF states.
- Sp
eed up filtered API pages and saved private m
atches. Extend ProxyBroker queue reports and 
attach a trusted legacy script to an existing
 personal port inside Desktop.
- Retry an int
errupted device activation once in the origin
al tab. Measure a signed DNS revision before 
applying it to Desktop and Mihomo. Distinguis
h a DNS failure from connection loss in saved
 history.
- Pause missing Scrapoxy accounts, 
queue Webshare replacements for individual ap
proval and wait for stable home IP observatio
ns. Restore a corporate PAC and resume an int
errupted Mac backup restore.
- Install a sele
ction of signed check profiles together, tran
sfer reviewed package catalogs offline and ex
ercise an isolated pipx installation in Chrom
e.
- Speed up private API matches after colle
ction changes. Stream approved records to mul
tiple queue consumers and show the latest del
ivery in a private owner session.
- Check Bro
wser Use on an approved page and run a tempor
ary dual-stack peer-family endpoint. Verify t
he installed Mihomo core before pinning an ac
tivated device profile.
- Download signed mir
ror updates from Desktop, transfer approved r
egional DNS settings and preserve the previou
s LXC digest across interrupted rollbacks. Re
cover the Windows tray icon after exhausted t
imers.

- Recover a running Linux TUN after a
n uplink change with separate administrator a
pproval. Show private TLS checks in Results a
nd continue the uncompleted rows of a cancell
ed batch after review.
- Compare direct-check
 intervals in Desktop and review saved DNS an
swers against owner references. Repeat Scrapo
xy checks for all matching records and rank W
ebshare replacement proposals. Reconcile inte
rrupted IP additions.
- Open a Windows Kerber
os PAC port from Desktop. Test a Playwright M
CP export through the installed client and re
check a pinned client release for a fixed sub
scription. Resume interrupted installer downl
oads from approved mirrors.

- Check up to ei
ght personal TLS nodes from a private file or
 a SHA-256-pinned HTTPS subscription. Use a c
hecked VLESS, VMess or Trojan node for one se
rvice over HTTP CONNECT or SOCKS5. Export a s
eparate single-IP TUN profile from the CLI.
-
 Save SSH profiles in My proxies. Add a gatew
ay to a supported ZeroOmega backup. Transfer 
reviewed portable settings between Windows an
d Linux.
- Pair a direct control with a runni
ng check, review saved trust evidence and rec
ord an agreed diagnostic JSON response in a p
rivate HAR.
- Add a Windows Kerberos PAC port
, administrator commands for the installed ma
cOS helper, local Home Assistant packages and
 repeatable offline verification of release a
ttestations.

- Speed up cached private searc
hes and broad API pages sorted by speed or qu
ality. Compare saved connection failures and 
recovery times across jobs. Filter paired HTT
PS results by the observed exit and destinati
on IP families.
- Control sharing separately 
from the Linux host tunnel. Recheck NetworkMa
nager connectivity after wake and Wi-Fi sign-
in.
- Preview a batch of replacement proposal
s, select several local ProxyBroker lists and
 try a Playwright export against one approved
 page. Resume signed bundle downloads and rec
over interrupted LXC deployments.

- Diagnose
 a saved check across all time windows and op
en the affected path's recovery history. Appl
y mixed Scrapoxy imports together, compare tw
o owner-approved HAR measurements and prepare
 paused changedetection.io watches.
- Add a s
elf-updating Mihomo profile and a local clien
t/server check on macOS. Reset the invitation
 page when a second QR link opens in the same
 tab. Recover interrupted system proxy writes
 and preserve the signed Windows executable b
efore setup.
- Sync a moderated gallery revis
ion from a local clone and hand off aggregate
 reports through a separate local Git reposit
ory.

- Compare IPv4 and IPv6 in Desktop, all
ow bounded private searches over MCP and requ
ire a finite device grant for agent browser s
ettings. Improve legacy ProxyBroker script su
pport.
- Offer an authenticated VPN port repl
acement, independent WebRTC samples during VP
N checks and a dedicated Linux home gateway w
ith a separate forwarding service. Check the 
home service with `vpn-policy linux-status --
home`.
- Add Windows SSH port controls, expli
cit direct PAC approvals and safer network re
sume. Refresh router profiles from new measur
ements and hide consumed invitation links.

-
 Speed up first searches in large personal co
llections and filtered API pages. Compare the
 same HTTPS site over pinned IPv4 and IPv6 ad
dresses. Follow a private IPRoyal export and 
compare saved Decodo readings.
- Provide loca
l Crawlee packages with a session-bound proxy
 configuration and a checked limit for paid r
outes. Run the Crawl4AI or Firecrawl converte
r in offline Docker Compose workers.
- Add an
 optional Linux startup guard, restrict remov
al while other services depend on it and resu
me a previously approved Windows port after f
resh network checks. Verify OS signatures bef
ore saving a Desktop download and prepare pri
vate alert review packets.

- Serve an approv
ed OpenClash, HomeProxy, Passwall2 or Podkop 
selection to one router over temporary privat
e HTTPS. Recheck measurements and consent bef
ore each response. Add Windows support for ow
ner-only TLS files.

- Reuse verified search 
queues and in-flight history reads, keep reco
very state through source report replacement,
 distinguish local socket pressure and compar
e failures across independently measured path
s.
- Add read-only Decodo Residential sync, r
eported traffic and batch password replacemen
t from a reviewed Scrapoxy list. Repeat an ap
proved GET from an earlier HAR or compare up 
to five pages on one host.
- Update signed so
urce and check bundles together. Reissue comp
atible device profiles, rank OpenClash exits 
using personal checks and confirm explicit di
rect PAC routes per host. Extend the local Pr
oxyBroker adapter.

- Windows Desktop can app
ly tray and sign-in choices together, recover
 the tray after Explorer restarts, recheck Wi
-Fi on a roam and resume a signed restore. Th
e x64 desktop checks host compatibility separ
ately from the native VPN core.
- Export Wind
ows default-route and split TUN profiles, che
ck syntax locally and inspect the adapter and
 selected routes without sending probes. Wind
ows CLI support covers one authorized TCP ser
vice per WireGuard or OpenSSH session and loc
al snapshots of running group ports. Native W
indows acceptance is pending.

- Keep a pendi
ng UDP echo read alive during group health po
lling. The listener still stops on group revo
cation and expiry.

- Restore schema 20 colle
ctions from encrypted workspace transfers. Ve
rify the schema before a managed workspace up
grade. Refresh the OpenAPI continuation field
s and handle sub-millisecond timestamps in n8
n.

- Schema 21 records exit geography, the b
asis for hosting estimates and pool quota uni
ts. Keep the pre-upgrade backup. Preserve bot
h generations of history archives and restric
t observation reads by job scope.
- Reuse one
 GeoIP lookup across private search queues. P
in a checked HTTPS hostname to an IPv6 destin
ation, recover scheduled Webshare pages, impo
rt native Scrapoxy lists and enforce independ
ent MCP rules per origin.
- Install signed co
untry data, start a PAC-controlled personal p
ort and save Podkop settings in Desktop. Veri
fy DNS exports with sing-box. Add opt-in DNS 
over TLS for selected guest TUN routes.
- Val
idate a pinned Scoop package on the Windows r
unner. Include pool policy support in the off
line gallery and allow up to 1,024 entries in
 the portable ZIP with existing byte limits.


- Continue a short private search through De
sktop or the API while retaining the original
 allowance. Refuse an inconsistent cost recor
d before probing.
- Check interrupted downloa
ds by byte range, correlate optional receipt 
tags and run a private CONNECT port subject t
o an employer-approved PAC file.
- Pause the 
personal gateway on selected home networks. A
dd Windows RAS controls to Desktop, a single 
local UDP input for measured devices, opt-in 
DIRECT names for local subscriptions and invi
tation delivery status.
- Export a Podkop out
bound. Install and recover a signed GeoIP dat
abase. Stage a verified mirror package on Des
ktop shutdown. Windows desktop builds now use
 Python 3.13.

- Continue a bounded private s
earch after a shortfall. Balance manual check
s across providers and share overlapping prog
ress reads under the same access conditions.

- Compare a whole saved job, reconcile a repl
acement and verify interrupted Webshare moves
 from Desktop. Require protocol evidence in t
he ProxyBroker adapter.
- Export a reviewed t
wo-proxy HTTPS route for one service, explain
 VPN trust decisions and prepare both local D
NS clients from a signed regional choice.
- P
ause the personal gateway promptly on sleep, 
control a saved Windows VPN from the CLI and 
resume staging a verified mirror download for
 Desktop.

- Limit a measured UDP profile to 
one application port. Recheck approved device
 bundles after upgrades and verify an operato
r-provided profile in the local helper. Add a
 Windows-only command for local port ownershi
p.
- Bind a legacy ProxyBroker script to a li
ve private listener, keep Crawlee checks in a
 single session and identify repeated incompl
ete responses from the same listener.
- Recon
cile local provider replacements, check a pri
vate OCI manifest from a runner, diagnose Hom
e Assistant setup and keep dated snapshots of
 approved local ports.

- Resume Webshare dow
nloads at the saved page, reconcile uncertain
 removals with read-only requests and check j
ust the newly imported Scrapoxy rows.
- Skip 
empty and archived collections in job result 
streams. Compare failures across a saved job 
and apply ProxyBroker input filters to approv
ed records.
- Choose one encrypted DNS server
 for Desktop and Mihomo, import the three tru
st files in Gateway, review a private SSH por
t and restore group rules after a local PAC i
mport.
- Export Passwall2 files from VPN setu
p, account for partial WebRTC overlaps and bi
nd a macOS curl call to the authorized route.

- Record and compare an approved private HAR
, retain the last successful page fingerprint
, enforce local MCP wildcard rules and recove
r update backups into a separate folder.

- U
se one authorized TCP service through a pinne
d SSH host from a temporary local SOCKS5 port
. Allow a single automatic restart of the ver
ified guest tunnel or start a personal gatewa
y with an approved DNS selection in Desktop.

- Compare saved address families, recall prov
ider submissions after a removal and check th
e running app against an approved update. Red
uce repeated work on the first two scoped res
ult pages.
- Export Passwall2 links, select P
roxyBroker results by measured latency and re
ad one approved Desktop gateway from Crawlee.
 Process a verified owner page with the isola
ted Firecrawl converter.

- Route HTTPS clien
ts through one local CONNECT port without PAC
. Add one-shot direct checks from the recover
y report, UDP renewal, creation of a Webshare
 home plan and a revision-bound private sourc
e for ProxyBroker scripts.
- Reuse recent fil
ter masks in the results API, export approved
 DNS settings for sing-box and hold device re
fresh on Windows when connectivity is limited
.
- Support an optional GNOME AppImage with a
n offline runtime probe and a separate manual
 Windows embedded ZIP workflow.

- Let an aut
horized local script pause the signed GET ser
vice with a short-lived receipt after an inco
mplete or refused response. The optional repo
rt cannot trigger another request or change t
he exit.

- Spend less time on the first priv
ate check plan and the second filtered result
s page. Compare saved results with an explici
t direct control and keep diagnostic presets 
consistent across HAR comparisons.
- Open a m
easured UDP port in Desktop, manage an approv
ed Webshare home plan, diagnose the latest su
bscription request and export reviewed client
 routes from the group editor.
- Hold deliver
y during Wi-Fi login, recover a lost guest TU
N with one approval, verify an employer-suppl
ied PAC and migrate a trusted ProxyBroker que
ue script. Include per-platform validation st
atus in package catalog reviews.

- Reuse an 
unchanged collection when confirming a search
 plan. Index repeated filtered result pages b
y access scope. See later successes and recur
ring failures in the local results dialog.
- 
Resume unfinished scheduled checks from an en
crypted file after confirming the plan again.
 Retain origin-level Retry-After deadlines ac
ross API restarts.
- Schedule private WireGua
rd profiles in Desktop. Offer a limited, opt-
in SOCKS5 UDP port for one owned service and 
guarded recovery of GNOME proxy settings.
- C
ompare recent IPv6 evidence, review Webshare 
estimates and import one signed check profile
 from Desktop. Open a verified Mac disk image
 after a backup and verify Windows publisher 
identity through packaging.

- Open a dedicat
ed WireGuard port from Desktop, keep one pers
onal gateway port when changing trusted netwo
rks and require a compatible core for individ
ual device subscriptions.
- Resume large budg
et-limited queues and search saved measuremen
ts faster. Keep pending personal checks after
 repeated service errors. Limit Webshare IP c
hanges to an approved home set and preview an
 eligible replacement without submitting it.

- Save HomeProxy measurements with a reviewed
 link file, refresh local router profiles, ex
port a private list of local ports and resolv
e regional DNS choices against approved local
 fingerprints.
- Install one signed check pro
file, compare a page with a local Crawl4AI wo
rker and monitor a Rust helper through an inh
erited owner socket.
- Check signed GitHub ca
talogs daily after opt-in. Add separate relea
se report checks, a manual catalog attachment
 workflow, offline Windows packaging with emb
edded Python and PR checks of portable and in
stalled Windows builds.

- Schedule personal 
WireGuard profiles on a single port from the 
CLI, including standalone Mac and Linux build
s. Export reviewed per-client routes to PAC.

- Resume interrupted Webshare transfers, hono
r provider maintenance delays, review replace
ment requests in Desktop and follow up on the
m locally. Open the corresponding private acc
ount from a Scrapoxy import conflict.
- Read 
filtered API results faster, trace repeated i
nterruptions in saved history, record one red
acted HAR on request and cancel an explicitly
 authorized MCP job.
- Choose a Telegram link
 from a local batch, handle native Windows po
wer and network events, restore the tray afte
r Explorer restarts and confirm a verified Wi
ndows installer after an encrypted backup.
- 
Recover a guest service after an interrupted 
Proxmox upgrade, summarize profile gallery co
ntributions and stage package manager catalog
s in Actions.

- Use an approved private Wire
Guard profile on a dedicated local port from 
the Python CLI on Linux or macOS. Review expl
icit DIRECT exceptions and bind UDP exports t
o checked IPv4 addresses.
- Pause manual chec
ks on correlated loss of connectivity, retain
 uncertain entries for recovery and review pr
ovider replacements offline. Linux Desktop ca
n consume native system sleep and network eve
nts.
- Revalidate unchanged saved matches usi
ng an ETag. Optionally retry a failed TCP con
nection to the same local listener before a s
igned request.
- Compare device profiles with
 an installed core, fetch releases from appro
ved mirrors and verify a Windows installer ag
ainst the running signed application.

- Reus
e an idle SQLite reader for paginated job eve
nts and results. Compare provider inventories
 in batches and show IPv6 target evidence sep
arately from exit addresses.
- Choose one enc
rypted DNS server for Mihomo and a personal g
ateway, approve several trusted networks per 
port and review up to three owner-operated HT
TPS ports from a phone.
- Run the pinned What
sApp chat proxy on a private Linux host and g
enerate an offline setup guide after Docker r
eports the container healthy.
- Review signed
 data releases in Desktop, prepare a local hi
story of summary reports, handle approved pub
lic registry challenges and stage a verified 
WinGet tree offline.

- Resume pending checks
 without reloading completed inputs. Avoid re
counting unchanged API progress and skip lowe
r-priority measurements in long private resul
t lists.
- Start a metered personal port with
 `proxybroker serve`, schedule a confirmed We
bshare IP move and serve approved OCI images 
to identified clients over mutual TLS.
- Expo
rt selected DoT or DoH endpoints, validate se
rver and client version requirements, refresh
 local OpenClash subscriptions and detect rou
te loss with Desktop in the background. The U
nix helper supervises the worker process grou
p separately.
- Update signed check settings 
from approved mirrors and preview signed sour
ce and check bundles offline.

- Speed up pri
vate search previews, job list pagination and
 progress polling. Preserve removal approvals
 across provider outages and compare failures
 across targets in saved history.
- Manage te
mporary Linux WireGuard profiles from Desktop
, discard stale approvals on wake, keep paire
d observations when NetworkManager only updat
es activation metadata and pause a trusted Et
hernet port after a gateway IP change.
- Deli
ver optional guide screenshots on invitation 
activation, expose the remaining MCP budget a
nd isolate trusted Linux CI jobs with optiona
l public destination checks and per-connectio
n limits.
- Resume interrupted recovery, veri
fy the publisher of a Mac disk image, transfe
r reviewed OCI image sets, restore group rule
s after PAC import, export saved traces to HA
R and bind gallery signing to reviewed conten
t.

- Fix startup from the source launcher an
d select GTK on Linux desktops without Ayatan
a AppIndicator. Verify Firefox route changes 
and LAN revocation from an isolated second cl
ient.
- Run the corporate certificate example
 with the build cache disabled so a changed o
r missing certificate cannot reuse a previous
 result.

- Fix export after stopping the Com
pose workspace API, preserve the order of con
tainers when applying Kyverno policies and re
fuse portable startup when SQLite sidecars ca
nnot be written.
- Include translations and U
I resources in the self-contained Linux AppIm
age. Check that the required Linux build tool
s are present before packaging.
- Clear expir
ed connection evidence and late extension IP 
replies. Account for protected destination na
mes even when a group receives a numeric requ
est target.
- Compare a complete local downlo
ad folder with the published 3.1.0 digest sna
pshot. The list supplies no build attestation
.

- Read fresh matches using `quick-find --c
ached-only` or `GET /v1/collections/{id}/matc
hes`. Both respect failed verdicts even when 
earlier transport measurements were successfu
l.
- Allow a signed-in device to choose an ap
proved subscription country, validate exporte
d profiles with pinned clients and compare bo
th saved reference files during scheduled che
cks.
- Add an optional MCP batch monitor, a v
erified client IP from the owner's HTTPS resp
onse, a signed data catalog, offline OpenWrt 
packaging and reversible CI destination rules
.
- Read Windows Wi-Fi information with expli
cit consent and manage temporary WireGuard re
gistrations with NetworkManager on Linux.
- F
ix open sockets after failed SOCKS setup, lis
tener shutdown during regional checks, archiv
e recovery after an interrupted trial, and Zs
h profile selection with a custom startup dir
ectory.
- Keep error codes across language ch
anges. Show a separate local hint when Apple�
��s language model is unavailable. Distinguis
h incomplete handshakes from confirmed TLS an
d service errors in saved reports.

- Use the
 existing access index during private search 
previews and result refreshes. Older database
s keep their previous read-only lookup.
- Clo
se blocked WebSockets without hanging a brows
er check, keep a personal selection stable wh
en a reference hint appears and preserve a pr
ovider's retry deadline.
- Combine all seven 
CI tasks in **PR ready** and include a disabl
ed repository rule template for owner review.


- Compare text and JavaScript in one privat
e check with `integrity-pair`. Read saved CON
NECT and SOCKS5 results in the interface lang
uage. Copy an individual error report without
 raw server text.
- Apply decisions from a lo
cal DNS comparison to a new Mihomo profile, e
xport app rules and AdGuard Home filters, and
 update selected exits and refresh intervals 
for activated HTTPS devices. Keep protected d
estinations off shared exits.
- Check an appr
oved corporate PAC route or prepare client se
ttings for a verified root. Activate APT and 
Docker CLI configuration in a chosen POSIX sh
ell and restore the previous file.
- Set an a
ctive database byte limit when partitioning a
 stopped copy. Verify restoration before savi
ng it. Pin OCI tags to approved digests and m
onitor a local directory for signed regional 
settings.
- Prepare an independent community 
gallery, check signed desktop release catalog
s with `update-preflight`, and prepare packag
e manager manifests for owner review after a 
stable release.
- Fix private result retrieva
l in Desktop and n8n, keep device usage reada
ble during vault changes, restore interrupted
 Webshare updates and preserve the original d
estination port when forwarding HTTP requests
.

- Choose a local adapter before enabling p
assword-protected sharing. Compare an authori
zed exit observation with the current browser
 and review content comparisons for a private
 list.
- Schedule regional redirect reports a
nd select desktop, narrow or touch-enabled mo
bile layouts. Configure delay, shared bandwid
th and interruption effects for a local group
.
- Carry portable application data on Window
s and Linux. Create a family kit with an encr
ypted profile and a printable PDF. Select a p
ersonal Tailscale exit from Linux Desktop.
- 
Configure persistent Docker services, apply a
 Kyverno policy to selected namespaces and co
nnect a Proxmox installation to Home Assistan
t. The OpenWrt SDK recipe includes an optiona
l local service.
- Find downloads and the fir
st check in the compact English and Russian R
EADMEs. The bilingual manual covers the local
 API, exports and questions raised in the iss
ue tracker.

- Use Quick start with a private
 collection, preview an API search before run
ning it, filter personal accounts and receive
 expiry reminders three days before payment i
s due. Encrypted check plans commit pending r
esults in batches.
- Open a reviewed source s
uggestion in GitHub or enable an existing cat
alog entry. Run a reversible archive pass wit
hout creating a schedule.
- Manage system tra
y and login preferences on Windows and Linux.
 Measure the browser address through an expli
citly configured origin. Request a local expl
anation or save an attempt walkthrough in the
 interface language.
- Import signed profile 
releases and regional presets from the deskto
p app. Rebind transferred account settings, r
eview quota warnings and set up a shared prof
ile for developer tools.
- Use current privat
e results in n8n and MCP. Manage macOS VPN se
rvices, compare two VPN observations, select 
local domain filters, review HomeProxy export
s and replace a device with its remaining bud
get.

- Request live matches for an approved 
private collection, limit a quick-find queue 
and resume a watched result stream. Persist a
 manual check plan by explicit choice.
- Reco
ver a Webshare update interrupted during pagi
nation. Transfer individual budget and refres
h settings as inactive templates. Pin a corpo
rate root for one service and batch local ref
erence updates.
- Manage a saved macOS VPN fr
om the command line, register a disconnected 
WireGuard profile in NetworkManager memory an
d select a personal Tailscale exit in Linux. 
Compare two measurements from an owner-contro
lled service.
- Choose device hours in Deskto
p, allow one phone to pause its personal port
 and import supported node links into HomePro
xy. Read the current Linux network through Ne
tworkManager on request.
- Bind ProxyBroker t
o an existing personal port and retrieve appr
oved missing OCI images within a fixed budget
.

- Restore a recent private search, resume 
a CLI plan after interruption, or continue an
 unfinished manual check. Review service erro
rs separately before queuing a limited retry.

- Control selected jobs from Desktop or n8n.
 Fetch progress for up to 50 jobs at once and
 optionally wait for the next change. Give Ho
me Assistant and MCP access to scoped summari
es.
- Import an owner-supplied Scrapoxy list,
 set per-account traffic budgets, compare a C
SV invoice, estimate tariffs, track renewals 
and prepare a local claim.
- Restore a YAML o
r JSON workspace in a separate directory. Man
age weekly archive transfers and undo from De
sktop. Install a signed gallery locally or up
date pipx from removable storage.
- Manage an
 existing NetworkManager VPN profile from Lin
ux Desktop or the CLI. Export a private WireG
uard keyfile for manual registration.
- Limit
 scheduled personal port time, manage device 
subscriptions, authorize phone self-service o
ver HTTPS and install an approved Android pac
kage over USB.
- Transfer extension settings 
with an import preview and undo. When only de
signated sites are selected, other destinatio
ns use a direct connection.

- Find matches i
n a private collection, control a batch of AP
I jobs and follow the selected run's goal and
 queue forecasts in the desktop app.
- Apply 
signed regional settings, manage exact URL re
ferences, import profile bundles and record s
elected sample results in a draft.
- Set an i
ndependent provider refresh interval and esti
mate usage at reset from saved measurements.

- Export developer settings, OpenClash profil
es and compatible device bundles. Shorten or 
revoke multiple device grants. Print localize
d handover instructions and transfer encrypte
d profiles offline.
- Manage network trust, o
bserve group destination names with consent a
nd choose exact rules. Distinguish an owner-r
eported UDP result from a measured reply.
- E
xport workspace plans, schedule reversible ar
chive passes and expire browser proxy session
s.
- Stage a signed pipx update, run a guest 
service on Proxmox, prepare Kustomize overlay
s and retrieve pinned OCI layers through a pe
rsonal listener.

These changes are local and
 have not been built or tested.

### 3.2.0b6 
local build

- Load history on demand for sho
rt searches of saved members. Resume a comple
ted streaming check after a failed queue seal
 without spending its request budget again.
-
 Confirm access to the owner's HTTPS listener
 with a one-time phone link and QR code. Chec
k saved file fingerprints on matching private
 and CLI targets.
- Watch a Webshare plan for
 IP changes without updating permissions. Sta
ge a local OCI cache and prepare offline depl
oyments for Debian LXC.
- Verify a second cli
ent through a guest TUN, block delivery on tu
nnel loss and supervise a child worker after 
its owner's exit. Host VPN installation remai
ns unfinished.

### 3.2.0b5 local build

- Op
erate a real guest TUN from the Gateway tab a
fter preparing an isolated Linux VM on Apple 
Silicon. The host network stays unchanged.
- 
Reuse the filtered order on repeated API requ
ests for a collection and profile revision. P
repare a bounded sample of a local list, queu
e checks of existing private members, and add
 aggregate counts to an issue draft.
- Export
 a ZeroOmega backup or a Telegram SOCKS5 QR c
ode. Open a validated invitation in a compati
ble mobile client after a user action.
- Revi
ew a Webshare IP authorization change with ex
plicit confirmation. Add a packaged n8n workf
low and an isolated read-only status tool.
- 
Measure working and total storage separately 
across 52 weeks of archive migrations.

### 3
.2.0b4 local build

- Add a loopback proxy_po
ol API for an explicitly selected private col
lection and scheduled Redis snapshots over a 
Unix socket. Read saved Fresh JSON through a 
ProxyBroker-compatible Python queue.
- Add pr
ivate result retrieval to the n8n node, a cha
ngedetection.io configuration exporter and Cr
awlee examples for an owned service.
- Reduce
 repeated SQLite work on progress and ETA rea
ds. Retry just the failed provider accounts a
fter review.
- Migrate an archived history pa
rtition after verifying a second copy, prepar
e an offline Android client folder and stage 
an OpenWrt package.
- Supervise a dedicated h
elper child process. Exercise failed and unco
nfirmed profile changes in the isolated Linux
 VPN lab. System-wide VPN installation remain
s unfinished.

### 3.2.0b3 local build

- Che
ck an existing collection with a shorter SQLi
te queue preparation path. Refresh only the p
rovider accounts selected in the calendar.
- 
Apply operator-signed regional check settings
 after reviewing their exact revision. Export
 an approved MCP run to an operator-selected 
private file.
- Prepare a size-limited OpenCl
ash profile and copy a history partition afte
r verifying recovery on the destination.
- Ve
rify detached signatures for offline delivery
 folders. Fix offline delivery of preview ver
sions including 3.2.0b2. The public 3.2.0b2 p
ackage predates this fix.
- Add optional pinn
ed core mirrors and a shared download deadlin
e. Stop the Rust helper session if its owner 
disconnects. Verify recovery after a client c
rash in an isolated Linux guest.

## [3.2.0b2
] Preview

- Run checks against an existing c
ollection without loading feeds. The API, opt
-in MCP tool and n8n node share the same stor
ed-only mode.
- Track CLI estimates across re
sumed batches and refresh overdue provider ac
counts in one cancellable operation.
- Add an
 experimental desktop system proxy with expli
cit approval, tray disconnect and recovery. W
indows and macOS settings were simulated. GNO
ME desktop writes remain disabled.
- Compare 
WebRTC host observations in the VPN preview. 
A separate Linux guest exercised tunnel start
up, a profile change and shutdown. This build
 does not install a system VPN.

## [3.2.0b1]
 Preview

### Device invitations, search fore
casts and operator tools

- Invite a device w
ith a short-lived QR code and transfer an app
roved profile over an explicitly configured p
rivate HTTPS listener. Revoke a link, inspect
 missed deliveries and use the encrypted per-
grant rendering cache.
- Export a Clash profi
le restricted by application names. Verified 
process-name selection inside an isolated Lin
ux guest. Workbench does not install a system
 VPN.
- Add a provider refresh calendar, run 
estimates in the API and CLI, and comparisons
 across up to six previous source reports.
- 
Add a read-only Home Assistant panel and vali
date an optional workspace runtime token refe
rence without copying its value into the plan
.
- This pre-release ships Python code. The s
table native installers and Docker release ar
e unchanged.

### Supervised personal pools a
nd fixed country routes

- Rank manually sele
cted personal exits that share a recent check
 profile. Notify the supervisor directly afte
r a committed private check and keep a timer 
for eligibility changes. Verify provider byte
s and loaded members before activation. Stop 
on ambiguous failures.
- Map exact sites to c
orroborated exit countries. Check the same as
signment on export, subscription refresh, ren
ewal and recovery. Reject missing or changed 
country evidence and refuse unlisted destinat
ions.
- Reduce work before the first result a
nd on age-filtered API pages with restricted 
visibility. Add intermittent TCP delays to th
e local group lab and compare individual outc
omes across direct checks.
- Prepare project-
local Gradle and apt settings. Build and veri
fy a local, hash-locked Python wheel kit for 
the target interpreter.

### Per-device desti
nations and bounded search batches

- Set exa
ct allowed hosts separately for each device. 
Verify restricted Clash and sing-box files, r
equire the same rules for recovery and enforc
e them on a bound personal port. Revoke a new
 link if the recovery journal cannot record i
t.
- Stop copying page items for successful c
onditional reads. Check each grant and its po
licy in a single transaction and avoid materi
alizing addresses beyond the remaining run bu
dget.
- Keep source membership and refresh st
ate in the same transaction. Recover a server
 pause after an interrupted state write when 
its observation was recorded.
- Preserve indi
vidual attempts in direct JSON check reports 
and archive eligible completed rechecks with 
their related rows.
- Verify migrated workspa
ce schedules, create separate Docker client p
rofiles, export an independently confirmed TL
S root and prepare a Linux AppDir.

### Resul
t polling, private checks and recovery

- Req
uest `include_age=false` on a results page to
 keep its ETag stable while its contents rema
in unchanged. Validate access, freshness and 
page selection on every read.
- Apply the req
uested item limit before materializing the in
itial queue and skip journaled members when r
esuming a filtered run. Share in-flight DNS l
ookups for logins on the same personal endpoi
nt.
- Validate batched imports before staging
 credentials and honor the longest valid retr
y deadline across source and provider respons
es.
- Show paid expiry and measured traffic i
n local subscriptions. Warn when device expor
ts block UDP. Compare a tab’s time zone loc
ally after confirmation.
- Compare saved redi
rect chains, verify a corporate TLS path with
 a supplied CA, explain individual tunnel ref
usals and monitor publication changes in n8n.

- Check storage budgets against verified rec
overy points, verify a portable ZIP inside an
 offline delivery and save removable tool pro
files for individual projects on POSIX.
- Exe
rcise recovery after TUN link loss in an isol
ated Linux guest. The experiment is separate 
from the desktop runtime.

### Search recover
y, private lists and signed requests

- Skip 
already queued members before sorting on resu
me. Reduce repeated work in job parsing, resu
lt filtering and response redaction.
- Stop n
ew private checks on target overload or cance
llation during lookup. Distinguish a refused 
CONNECT from an unavailable service. Report i
ntegrity outcomes for control files in the te
rminal.
- Import private JSON arrays and wrap
ped lists. Show provider retry deadlines, mea
sured exit quality and warnings when an expor
t drops the SOCKS5h scheme.
- Add a [signed l
ocal fetch route](docs/proxies/owner-fetch.md
) for one configured HTTPS page and one activ
e group. Include signed Scrapy and Playwright
 helpers.
- Add protected retention for archi
ved observations, country thresholds over MCP
, matched DNS comparison rounds, delivery que
ue diagnostics and printable check comparison
s.
- Check authenticated SOCKS5h in the isola
ted Linux guest. Verify wheel resources and p
ortable source archives and support the reloc
ated data path.

### Signed clients, verified
 exits and recovery

- Add opt-in Ed25519 Web
 Bot Auth for bodyless HTTPS GET and HEAD in 
Requests, HTTPX and a dedicated CLI. Check si
gnatures against a pinned public directory wi
th a per-process replay window.
- Show the la
st measured exit network and local denylist c
lassification in the personal and VPN chooser
s. Report DNS destination counts separately f
or authenticated group ports.
- Preserve sour
ce costs across shared commit failures and ke
ep provider preview deadlines across changes 
of storage. Record export delivery attempts b
efore the receiver can apply them.
- Filter m
ixed publication scopes in one pass. Add an o
pt-in MCP event timeline, compressed cold arc
hives and printable offline check reports.
- 
Build a portable source folder and verify its
 contents before launching. Exercise HTTPS ce
rtificate rejection and recovery through the 
guest TUN.

### Provider reports and recovery


- Classify observed exits using local netwo
rk and IP lists. Save an anonymous HTML file 
for a confirmed trial or for several profiles
 from saved checks.
- Combine age and scope f
ilters in indexed API reads when all fresh ro
ws share the requested values and the caller 
can see the full publication.
- Restore outst
anding work after a service stops the last pe
rmitted request. Distinguish manual pauses fr
om recovery in API progress and the optional 
MCP summary.
- Revoke LAN access on a network
 change even if VPN preview shutdown fails. C
heck pinned DNS answers again during destinat
ion review.
- Exercise pool changes in the di
skless Linux guest. Verify 52 weeks of archiv
e accounting and compare full restores on syn
thetic data.

### Verification and provider c
omparisons

- Create a static test kit for yo
ur own site with `integrity site-files` or in
 My proxies. Check the two standard paths dur
ing the original GET and distinguish inconclu
sive responses from changed files.
- Compare 
distinct exits and repeated observations acro
ss private provider trials with exit lookup e
nabled. Keep the counts in cost previews and 
both JSON exports without retaining exit addr
esses.
- Stop source readers when a streaming
 check reaches its goal or records a service 
stop. Skip redundant filtering of homogeneous
 publications only after checking caller scop
e.
- Add an optional MCP job summary and an e
xtended review for older public checks with c
urrent replacements. Only a separate, confirm
ed copy is changed.
- Require profile-bound e
vidence for sensitive destinations and reject
 overlapping VPN pool refreshes. The system V
PN stays disabled.
- Move the full activity l
og and HAR comparison to advanced mode and ke
ep them reachable from tool search.

### Sear
ch, recovery and local tools

- Load only the
 requested rows when paging through age-filte
red results. Reduce repeated work in job even
t and queue progress reads. Bound memory when
 validating companion files in an export.
- K
eep the original Find N counters after resume
 and preserve collection limits across repeat
ed pauses with incomplete checkpoints.
- Resp
ect longer provider retry delays and protect 
manual change reviews from scheduled refreshe
s.
- Compare exit countries with a second loc
al file. Optionally add check times and outco
mes to purchase reports and track the refund 
deadline while a report is open.
- Start a br
owser with a temporary profile through a loca
l gateway. Show destination types for complet
ed requests without logging the addresses.
- 
Compare several loopback DNS servers under a 
shared query budget and verify a saved certif
icate chain against the Python TLS context.
-
 Recheck VPN subscription grants before deliv
ery and disallow reusing observations as a ne
w platform check.
- Add weekly archive review
s for stopped copies and a portable launcher 
for Linux source installations.

### Renewal 
notices and regional diagnostics

- Measure e
xit repetition, countries and sticky-session 
duration through a single local port and an o
wned HTTPS echo. Export a timeline without IP
 addresses.
- Show expiring private accesses 
and repeated access failures in Sources witho
ut contacting providers.
- Record optional ma
in-document redirects for a confirmed HTTPS s
ite and display them in the regional report. 
Test a phone-sized viewport and repeat a boun
ded foreground schedule.
- Verify DNS deliver
y through TUN, an unavailable resolver, a wro
ng answer and recovery inside the diskless te
st guest.

### Filtering, private exports and
 configuration

- Speed up first pages of age
-filtered API results by combining preparatio
n of numeric filters and using stable column 
sorts.

- Reuse up to 1 MiB of timestamps whe
n paging through fresh results with an age li
mit.
- Add a browser-only `{change_url}` fiel
d to private templates. Link values never ent
er the saved pattern.
- List compact group me
trics and badge URLs with `dashboard-widgets 
--format endpoints` on a local metrics server
.
- Use `workspace-plan check --yaml`, `plan 
--yaml` and `apply --yaml` for restricted blo
ck YAML. Old JSON plans keep their original i
nterpretation.

### Private inventory, device
 access and regional QA

- Check your own HTT
PS site with `region-run` and inspect the sav
ed country report in Results. Preview the tra
ffic plan offline before confirming the domai
n.
- Show shared subnets, ASNs and week-long 
subnet success in My proxies. Limit the visib
le selection per IPv4 /24 or IPv6 /64.
- Reje
ct browser background requests to other desti
nations before they reach a selected local gr
oup during HTTPS checks.
- Bind a private por
t to one active device grant from the desktop
. Revocation interrupts active transfers even
 with the panel closed.

### Gateway diagnost
ics and offline replay

- Replay a private li
stener’s eligible public HTTP assets from R
AM. An idle gateway can switch to replay once
. A miss or expired file cannot start a new u
pstream request.
- Show a local application n
ame on request in the active connections pane
l on macOS and Linux. Private upstream addres
ses remain hidden.
- Verify that the isolated
 Linux guest rejects a revoked test exit and 
delivers a second marker after access returns
 without restarting the TUN interface.

### P
rovider comparisons and service failures

- L
imit provider previews to the chosen store an
d providers, check allowances in a single pas
s, and verify the selection again at launch.

- Read the history of the selected accounts f
or small private checks. Keep cooldowns, traf
fic reservations and quarantine in effect.
- 
Separate a CONNECT refusal from the target’
s reply and treat contradictory saved evidenc
e as inconclusive across reports and issue pa
ges.

### Comparing lists and paging through 
results

- Compare two to five local lists wi
th `source-assessment --compare-input FILE`. 
See overlaps and the passing endpoints unique
 to each list, using saved measurements.
- Ke
ep an explicit `--sources FILE` separate from
 the catalog selection when moving an interru
pted run between installations.
- Reuse numer
ic filters on bandwidth-only result pages. Fo
r descending throughput, find the page range 
by binary search when hosting is included.

#
## Resume, checks and browser clients

- Veri
fy completed local files on resume without pa
rsing or charging the same rows again.
- Reus
e two bounded numeric columns for combined la
tency, throughput and hosting filters on repe
ated API pages.
- Compare a personal profile 
against a trusted text or JavaScript file dur
ing the original GET. Keep incomplete evidenc
e separate.
- Export selected group ports to 
an optional browser extension. Run controlled
 TCP interruptions and delays on an extra gro
up listener.
- Inspect a supported subset of 
corporate PAC offline. Generate opt-in worklo
ad configuration for Compose and Kyverno.
- V
erify repeated TUN starts, marker delivery, D
NS and route restoration, and resource cleanu
p in an offline Linux guest.

### Shared list
s, limits and recovery

- Issue scoped, read-
only guest keys. Refuse guest operations when
 the approved selection changes.
- Limit tota
l bytes across concurrent clients of one devi
ce-bound personal listener. Keep previous usa
ge and reject duplicate sessions.
- Compare p
rovider bills using an optional trial export 
with UTC timestamps.
- Offer an on-device exp
lanation of a failed check on supported Macs.
 No prompts or addresses are accepted from th
e browser.
- Upgrade a stopped, managed works
pace into a new directory with a reviewed pla
n. Restore complete archived jobs and their m
easurements from a versioned offline partitio
n.
- Avoid parsing repeated canonical address
es after a local input cache eviction. Per-ro
w policy checks and accounting still run.

##
# Saved checks and data retention

- Assess a
 purchase from recent evidence and review a n
umbered recheck list before refund deadlines.
 Missing country readings and service failure
s are reported separately.
- Compare linked b
rowser and geography results for 2–20 count
ries. Invalid slot order and inconsistent suc
cess records cannot produce a positive verdic
t.
- Verify a supplied certificate chain agai
nst explicitly chosen corporate CA files offl
ine.
- Reject ambiguous saved imports and mea
surements when selecting archive candidates. 
A gap longer than 30 days breaks a failure se
quence.

### Workspace setup and recovery

- 
Start the combined run deadline before the fi
rst source. Keep completed checks and request
 costs when a resumed job has no time left.
-
 Reuse the latest multi-country API selection
 and batch admission for large country select
ions.
- Set up a stopped workspace from one f
ile. Transfer settings, views, collection mem
bership and sealed personal storage in an enc
rypted archive.
- Review interrupted device s
ubscriptions and explicitly issue new local l
inks after checking the original permissions.

- Check an owned page through selected local
 group ports using optional Chrome and Playwr
ight. Explain the evidence behind individual 
saved attempts.
- Verify intact, truncated an
d corrupted 256 KiB transfers and recovery in
 a disposable Linux guest.

### Result speed,
 portable checks and recovery

- Reduce repea
ted API filtering and speed up the first resu
lts page. Keep published scope, expiry and de
tail tokens consistent.
- Show a reference ti
me zone and language for a known exit country
 in the desktop and downloads.
- Use source a
nd check JSON bundles directly in a combined 
run without installing executable extensions.

- Enable in-memory caching for explicitly pu
blic HTTP assets on selected sites using one 
private connection.
- Simulate HTTP failures 
locally and test UDP transport in the isolate
d Linux guest.
- Export dashboard examples an
d package a locally verified application alon
gside the separate core kit.

### Country fil
tering, diagnostics and archive recovery

- R
euse small country selections from the open r
esults table. Reload changed data and recompu
te admission on every page.
- Calculate respo
nse-body cost per successful provider check. 
Export just the completed or interrupted tria
l with anonymous supplier aliases.
- Compare 
saved entry IPs with local IP and CIDR rules 
during purchase review.
- Build a multi-targe
t integrity config from up to eight local ref
erences. Apply the requested target index to 
both the config and saved checks.
- Add an op
tional MCP queue monitor and report saved ser
vice cooldowns.
- Partition old, unreferenced
 observations on a stopped copy and restore t
he original snapshot to a new file.
- Review 
gallery submissions offline. Verify protected
 tunnel recovery in a disposable Linux guest.


### Provider trials, regional reports and r
ecovery

- Report waiting, running and paused
 jobs separately and keep paused jobs in the 
queue limit. Reject queue requests if the exi
sting database cannot be read.
- Restore scro
lling for wide and tall result tables on desk
top.
- Preview the request and byte limits be
fore comparing two to five private providers 
on the same saved HTTPS profile. Stop a runni
ng trial by ID and keep its final counts.
- I
nspect seven days of confirmed successes and 
failures by subnet and ASN. Review saved regi
onal HAR files in Results and download a repo
rt without raw URLs or headers.
- Return the 
remaining service cooldown on an early API re
try. Keep the original job and let callers re
use their idempotency key after the wait.
- C
reate stopped groups with separately approved
 policies. Check and install a local gallery 
bundle in one transaction.
- Compact an offli
ne database into a new file without changing 
observation IDs or losing archive undo.
- Com
pare local DNS transports against a saved bas
eline. Reject malformed reports before probin
g. Measure payload and protocol overhead per 
synthetic exit in the isolated Linux guest.


### Service recovery, provider comparisons an
d private transfers

- Honor retry delays on 
HTTP 502 and 504 in collection and checking. 
Stop a suspected outage only on consistent ev
idence. Preserve pending items when a pause c
oincides with a rejected response or a cleanu
p error.
- Import quoted credentials from str
uctured text. Compare providers using equally
 sized samples from their common measurement 
period.
- Preview a selection of encrypted sa
ved views. Recheck the selection and local st
ate before merging.
- Require separate confir
mation of ordered destination policies in gro
up plans. Read anonymized group metrics throu
gh an optional MCP tool.
- Export a private r
ow for every saved observation. Reproduce a f
ixed offline measurement series and verify th
e resulting files.
- Prepare per-process CA s
ettings after fingerprint confirmation. Test 
UDP and TCP isolation for both IP families af
ter a core crash in a disposable guest.

### 
Request timing, private gateway and live grou
p metrics

- Check for cancellations, service
 cooldowns and available budget after HTTP cl
ient preparation. Requests still in setup no 
longer spend the check allowance. Responses c
an overlap.
- Review a local domain list and 
pin the approved snapshot when opening a priv
ate gateway. Block matches before a connectio
n is leased or billed.
- Serve a live, anonym
ized group dashboard and per-group badges ove
r loopback. Expired readings and changed inpu
t files invalidate cached counts.
- Test the 
firewall after an abrupt core stop for both I
Pv4 and IPv6 inside a disposable Linux guest.


### Response comparisons and purchase revie
w

- Filter results by confirmed reference ma
tches or differences. Keep the same scope in 
the saved view, copy action and export. Flag 
incomplete checks separately.
- Compare netwo
rk types in a purchase report against two loc
al datasets. Distinguish conflicting classifi
cations, identical copies and missing evidenc
e.

### Gateway limits and recovery after int
erruption

- Share a daily or monthly byte li
mit across one provider’s logins in the sam
e store. Show the remaining allowance and sto
p at the byte limit.
- Block selected media h
osts on a private gateway. Plain HTTP can als
o skip common media file types. HTTPS stays e
ncrypted.
- Keep the complete list of finishe
d sources in one backward-compatible checkpoi
nt while reducing writes during long collecti
ons.
- Review, archive and restore eligible p
ublic entries on a stopped copy with `proxy-w
orkbench orphans`.
- Preview destination rule
s for a running group, compare four local DNS
 transports and reproduce UDP loss on loopbac
k.
- Verify the firewall after a core crash f
or one synthetic IPv4 destination in an isola
ted Linux guest.

### Source recovery, purcha
se checks and group ports

- Restrict a group
 to fresh addresses verified for a saved HTTP
 target. Retain the restriction across plan u
pdates and verify it before publishing local 
counts.
- Compare purchased addresses with an
 expected network type and the local public c
ollection. Share a report containing numbered
 rows.
- Separate source reuse, scheduled ski
ps before submission and later holds in the A
PI and read-only MCP monitor.
- Add a direct 
HTTPS check to the installation doctor by exp
licit request. Preserve offline diagnostics w
hen optional dependencies are missing.
- Insp
ect route conflicts with a confirmed local ch
eck. Verify the controller listener, accepted
 socket and credentials at four checkpoints i
n the isolated Linux lab.

### Stability and 
recovery

- Filter public results by confirme
d weekly history. Keep that selection when co
pying, exporting, saving views or rechecking.

- Pause a public address in the gateway and 
scheduled checks after three confirmed failur
es. Show the number held back and the earlies
t retry time.
- Restore a local gateway on it
s original port after a wake or worker failur
e. A manual stop takes priority over delayed 
restarts.
- Preserve punctuation in multiline
 provider messages and keep incomplete record
s separate.
- Reuse the requested protocol or
der and numeric latency column while paging t
hrough filtered API results. Ignore malformed
 collection IDs for restricted keys.
- Model 
recurring connection outages and jitter on a 
loopback lab port. Check RX and TX byte count
ers at each stage of the isolated Linux TUN t
est.

### Search results and diagnostics

- F
ilter by the network type of the stored proxy
 address. The optional column, saved views an
d downloads use the same local dataset. Resid
ential addresses require an explicit classifi
cation.
- Review one saved attempt in the fai
lure report. Seven stages show where a check 
stopped, with timings where available.
- Use 
`research-report --measurements` to export pr
ivate measurement rows. Keep this CSV separat
e from the public aggregate report.
- Scrape 
OpenMetrics from each group port. The Grafana
 dashboard now includes observed setup times,
 active requests and recent success rates.
- 
Reuse the parsed publication pointer between 
unchanged API reads and invalidate it on repl
acement.
- Check keyboard navigation and both
 themes in Chrome CI. Test successful and rej
ected SOCKS5 authentication in the isolated L
inux lab.

- Show first confirmed check, cons
ecutive failures and measured daily and weekl
y latency in the history card. Distinguish ev
idence about response length from a verified 
digest.
- Recompute and verify an existing re
search dataset with `research-report --verify
`. Compute group working counts from verified
 local snapshots with `group-metrics --workin
g-from-publication`.

### Gateway and check d
iagnostics

- Inspect active connections on a
 local gateway or group port. Close a single 
relay and see which running groups have no us
able addresses.
- Compare a provider bill wit
h the gateway meter. Separate failed transfer
s, flag incomplete periods and save an anonym
ous report.
- Review failures by job, includi
ng observations absent from published results
. Distinguish an interrupted 429 response fro
m a saved failure.
- Index the job list and w
orker queue when writing the next job. Existi
ng read-only databases remain usable.

### Ad
ded

- Queue a result row while a desktop sca
n is running. Cancel pending rows separately 
and copy compatible client settings from a fr
esh result.
- Save PAC and Clash profiles for
 the active local gateway. The files omit the
 gateway password and cannot be requested for
 an old port.
- Show a count and explanation 
when the gateway removes sign-in headers from
 plain HTTP. Include built-in connection dest
inations and optional links in both privacy g
uides.
- Exercise TCP and UDP DNS refusal, a 
UDP/443 datagram and an explicitly routed IPv
6 denial in a disposable Linux guest.

- Shar
e the personal provider limit across checks a
nd private gateway clients. Show queued conne
ctions, timeouts and skipped checks without m
arking waiting proxies as failed.
- Review ex
piring accesses against the last 24 hours of 
saved checks. Reject mismatched renewal perio
ds before display or download.
- Save the act
ive pool as a self-contained HTML report with
 `pool-report`. Verify the publication before
 calculating aggregate charts.
- Test TUN tra
ffic on a diskless Linux ARM64 guest before a
nd after a provider change and controller rel
oad. This fixture leaves host routing unchang
ed.

- Install a bundled profile from Sources
 with a verified preview. Compare saved provi
der samples with confidence intervals and cov
erage warnings.
- Name, renew and revoke loca
l subscriptions. Check device formats and com
pare paired observations. Stop deliveries on 
sleep, network and vault transitions.
- Inspe
ct and repair the selected external core from
 a pinned local archive. Test expiry of one o
r all previously approved entries in the isol
ated lab.
- Recheck quarantined private entri
es less often, preserve access and quota boun
daries, and recover recently missed publicati
on events.
- Add local diagnostics for recove
ry, template transfer, grouped integrity chec
ks, network faults, dashboard badges and port
able archives.
- Link a Proxy-Seller account 
for read-only active-list previews and confir
med refreshes. Inspect seven days of private 
check gaps and failure series.
- Reuse possib
le country matches across result pages, reche
ck database changes and stream ranked CSV and
 JSON together. Count a single job queue with
 fewer SQLite operations.
- Preserve collecti
on and check spending across overlapping CLI 
commits. Retain the service retry deadline if
 closing its response was interrupted.
- Show
 gateway failure counts over rolling windows,
 export delivery outcomes and activity per de
vice grant. Review service and platform evide
nce from local files.
- Rebuild restored SQLi
te files without discarded pages and verify t
heir logical contents. Respect a manual stop 
when a gateway worker exits concurrently.
- R
equest `GET /v1/jobs?compact=true` to skip lo
ading the original filter document and digest
 on status pages. Read each job scope only on
ce when polling its progress.
- Stop starting
 new CLI feed downloads after a local batch h
as already met the goal or used the budget. F
ilter unrelated providers before decoding sav
ed histories.
- Inspect transferred archives 
with `offline-kit verify --details`. Compare 
saved file assessments with `--baseline` and 
check reports with `--compare`. Review usage 
trends with `group-metrics --history`.
- Impo
rt additional Russian, Ukrainian, German and 
Spanish column labels. Refuse ambiguous heade
rs. Separate CONNECT and target errors. Bound
 DNS retries and discard incomplete TCP timin
g samples.
- Inspect the same SQLite snapshot
 before restoring a backup. Reject recognized
 subscription tokens, credential-bearing devi
ce lists and private WireGuard keys.
- Save p
er-provider check limits inside an unlocked e
ncrypted file. The lower of two limits applie
s if a session limit is also set.
- Review ro
ute and leak observations from the desktop an
d export redacted results. Inspect a WireGuar
d profile or trusted network snapshot offline
.
- Filter a group plan export by name or tag
. Supply public group and tag names to Bash, 
Zsh, Fish or PowerShell completion.
- Review 
a purchase by entry, compare two saved audits
 and preview optional desktop pool notificati
ons.
- Generate per-group traffic metrics for
 Prometheus, import the Grafana dashboard def
inition and check local settings for curl, Gi
t, pip and npm.
- Review a gallery entry befo
re installing the confirmed bytes. Reconcile 
invoice CSVs and export an aggregate SQLite d
ataset with latency histograms.
- Open VPN se
tup with `PROXY_WORKBENCH_VPN_PREVIEW=1`. Val
idate a personal selection with a separately 
installed pinned core. Export sing-box, Clash
, URI and Base64 profiles and revoke a subscr
iption on the same machine. The preview does 
not install a system tunnel or firewall rules
.
- Measure DNS behavior on an isolated local
 fixture, review saved observations and diagn
ose conflicts from a route export. Check the 
readiness of each component separately.
- Lim
it concurrent personal checks by provider, au
dit a saved purchase or exit history, and com
pare the estimated cost of plans. Explain a s
aved attempt in English or Russian.
- Review 
local group plans, verify a profile gallery, 
compile saved blocklists and generate shell c
ompletions. Validate an offline transfer kit,
 export privacy-filtered research reports and
 write home monitoring metrics.
- Report acti
ve run timings including collection once in e
ither mode. Compare client-visible results us
ing `packaging/benchmark_run_overlap.py`.

- 
Keep client idempotency keys out of both even
t streams. Preserve the measured rate when a 
paused job ends at a saved service stop.
- Lo
ok up installed profiles by name or ID. Keep 
purchase labels distinct and flag incomplete 
traffic history after a credential change.
- 
Show coverage gaps in the saved exit history.
 Define optional byte and percentage threshol
ds for billing differences.
- Preserve saved 
service cooldowns and budgets when pauses, wo
rker termination and database rollbacks overl
ap.
- Opt in to checking committed batches du
ring collection through `POST /v1/checks/run`
 with `check_as_collected`. Batches share an 
ID and a deadline. Resuming preserves the com
pleted checks and separate transfer budgets.

- Review endpoint stability in the result his
tory. Inspect a saved list against a closed d
atabase. Explain error codes and diagnose con
flicting local port assignments with `doctor`
.

- Connect a Proxy-Cheap account alongside 
Webshare. Import saved Proxy-Seller and Proxy
-Cheap JSON, Markdown tables and labelled pro
vider records. Keep reusable export templates
 in the data folder.
- Compare the latest sav
ed checks across providers and profiles with 
sample counts, median and p95 latency, failur
e categories and estimated costs. Compare sav
ed HAR files from multiple regions offline.
-
 Read local counters with the n8n node, recei
ve opt-in pool alerts and run a repeatable re
ad API load test. Show startup advice in wind
owed builds for supported errors. Prepare sig
ned update metadata offline.

- Give each gro
up its own loopback port and destination rule
s. Preview a decision offline. Configure a da
ily, monthly or cumulative traffic budget and
 review usage after restart.
- Import private
 tables, define export templates and see hist
ory per login. Compare providers on a common 
check profile, including costs, subnet overla
p and local network facts. Schedule explicitl
y selected accounts for the current session.

- Check an installation with `doctor`. Enable
 optional Windows and Linux tray support, rec
over a local gateway and use eco mode to redu
ce parallel checks and defer scheduled work o
n battery.
- Run regional QA with pytest and 
Playwright Test. Review saved HAR redirects a
nd integrity reports offline. Inspect health 
with the optional read-only MCP server. Send 
aggregate export events to an explicitly sele
cted local webhook.
- Validate declarative so
urce lists, move encrypted settings between d
evices, check local package downloads and pre
pare package-manager manifests.
- Preview and
 sync Webshare direct lists manually or hourl
y. An invalid provider update preserves the p
revious list. A local country lookup can use 
the same HTTPS echo response without issuing 
a second request.
- Connect through Python cl
ients for HTTPX, Requests, Playwright and Scr
apy. Review gateway traffic by hour or day an
d expose aggregate Prometheus metrics on the 
authenticated listener.
- Recheck individual 
rows or confirmed groups of up to 50 public a
ddresses without replacing the public export.
 Filter by HTTP outcomes and transport failur
es. Estimate transfer budgets and distinguish
 partial downloads.
- Follow live progress ov
er an authenticated event stream. Enable opti
onal pool alerts, version checks and LAN shar
ing. Prepare a local issue report and copy it
 manually.
- Import up to 1,000 private proxy
 lines at a time in **Sources**. Keep separat
e accounts per address, check selected entrie
s, rotate passwords, monitor expiration and e
xport TXT, Clash or sing-box files. Choose th
e OS password store, an encrypted local file 
or a temporary session.
- Start an optional l
oopback gateway for one checked account. Chro
me, Playwright and PAC examples contain only 
its local address.
- Use a first-run wizard w
ith a bounded search and a simple or advanced
 workspace. Open the English or Russian priva
cy guide offline.
- Read HTTP response counts
, distinct transport, authentication and serv
ice outcomes, and explicit SHA-256 comparison
 results in measurement reports.

### Changed


- Read indexed queue counts and the event p
osition together for API polling.
- Enforce e
co limits for new background checks and prese
rve stricter owner limits. Retain the last ch
arged traffic window through a restart and cl
ock rollback.

- Speed up backup checks on sp
arse databases by skipping empty cells and cl
assifying numeric fields once per table. Text
 and binary data are still inspected regardle
ss of the declared column type.

- Preserve c
harges across traffic limit edits. Reserve a 
new calendar window only when it is used. Pro
tect replacement listeners from delayed wake 
events, and keep private schedule pauses duri
ng clock changes.
- Tighten account export, b
ackup and package verification checks. Discar
d ambiguous network facts and avoid returning
 raw service exception text.

- Resume the CL
I collection from committed sources, includin
g interleaved checks. Keep incomplete HTTP re
sponses out of the complete-list cache. Recov
er SQLite checkpoint failures and prevent the
 background API worker from taking CLI budget
s.
- Preserve gateway usage during provider c
redential changes. Require confirmation for s
hrinking lists. Treat ambiguous network or ta
rget failures as inconclusive when assessing 
private proxy stability.
- Keep a reader pinn
ed to its chosen export while other versions 
are published. Reduce redundant work for coun
try filtering and searches.

- Speed up publi
cation summaries and country filtering on lar
ge result sets. Configure an independent tran
sfer-test deadline. Reuse an opted-in exit lo
okup for IPv4 or IPv6 evidence.
- Preserve tr
affic reservations on interrupted shutdown. P
rotect manual checks from cancellation by a p
revious schedule. Restore keyboard focus afte
r editing a group.
- Move the long manuals in
to the documentation directory, audit 12 loca
le dictionaries in CI and improve keyboard na
vigation on the main screens.
- Build and ver
ify AMD64 and ARM64 container images. Add bui
ld provenance and a disabled-by-default PyPI 
publishing job. Local builds carry no GitHub 
attestation.
- Keep the GUI control token out
 of public pages. Use a separate browser sess
ion and a stricter content security policy. L
imit repeated failed remote API and gateway l
ogins. Filter sensitive headers from plain HT
TP through unauthenticated upstreams.
- Requi
re verified backups before existing database 
upgrades. Refuse recognized plaintext credent
ials in backups. Serialize concurrent migrati
ons of a single database within a process.
- 
Skip unnecessary attempt decoding for known e
ndpoint country mismatches. Reuse a bounded p
ublication index through 200,000 rows, subjec
t to size and expiry limits.
- Require verifi
able macOS credentials when signing is reques
ted. Add wheel and Windows manifest checksums
. Run the Python suite with an offline socket
 guard.

### Fixed

- Display the actual mana
ging provider separately from the editable ac
count label. Show file verification steps bef
ore download links in both languages.

- Resu
me overlapping collection and checks without 
marking a completed feed as over budget. Dist
inguish an exact final request from a cancell
ed reader with an empty check queue.

- Reuse
 state stream slots after disconnection. Keep
 updates received while preparing a snapshot 
and release blocked writers on shutdown.
- Te
ll HTTP clients when a gateway error closes a
 connection. Apply the idle timeout to stalle
d relay writes and bound client shutdown.
- R
eport a verified length change separately fro
m a missing digest. For saved results, `integ
rity report` now exits with 1 on confirmed le
ngth differences. An incomplete response with
out that evidence still gives no conclusion.


- Address collection shows its progress, com
pletion count and errors beside the collectio
n button. Unfinished target URL or header edi
ts no longer prevent address-only collection.
 Checks still validate those fields.

## [3.1
.0] — 2026-12-15

### Added

- A one-comman
d installation guide, a [contribution guide](
https://github.com/DavidVoitenko/proxy-workbe
nch/blob/main/CONTRIBUTING.md), and [API exam
ples](https://github.com/DavidVoitenko/proxy-
workbench/blob/main/docs/automation/api.md) f
or running checks and reading results as they
 arrive.

- Start checks while configured lis
ts are loading with `run --check-as-collected
`. Use `--want` and `--cancel-on-goal` to sto
p after the requested matches. Direct checks 
support `--passed-only`.
- Confirm passing HT
TP results with `--confirm-passed`, adjust pe
r-target response timeouts with `--adaptive-t
imeout`, and prefer lists with fresh exclusiv
e matches using `--prioritize-sources`.
- Col
lect and check under one job ID with `POST /v
1/checks/run`. Follow committed measurements 
with `GET /v1/jobs/{id}/results`, resume from
 a cursor and request optional historical rec
heck hints.
- Track time to first success, ti
me to goal, remaining budgets and queue progr
ess. Use `source compare --survival` to inspe
ct observed survival at 5, 15 and 60 minutes.


- Explore synthetic results in an offline d
emo and follow the first-run guide through co
mmon tasks.
- Compare two to five saved measu
rements side by side. Inspect the last 20 com
parable checks per address and see success ra
tes, latency percentiles and failure categori
es over 24 hours, 7 days or 30 days.
- Previe
w a report containing aggregate metrics only.
 Save as offline HTML or print to PDF, includ
ing deltas when a comparable earlier export i
s available.
- Opt into local completion, fai
lure and threshold alerts. Browser notificati
ons have a separate permission control.
- Tra
nsfer saved Results views between computers f
rom **How it works**. Preview imported filter
s and columns by name, keep both versions whe
n names collide and skip identical copies on 
repeat imports.
- Review settings from a JSON
 file in **How it works** before importing th
em. Cancel to keep the current draft, or refr
esh the preview after another tab saves chang
es. Partial files can update individual setti
ngs.
- Compare two saved export reports in **
Results**. See the original counts and, for m
atching settings, how many addresses appeared
 in both exports or only in one.
- Use **Find
 a tool** or Ctrl+K (⌘K on macOS) to search
 across all eight workspace sections in the a
ctive language. Selecting a match opens its s
ection and focuses the tool.
- Create verifie
d SQLite backups from **How it works**. Choos
e a local backup by date and size, preview th
e restore and recover the database into an em
pty folder. Changing either path requires a f
resh preview.
- Browser Back and Forward now 
move between workspace sections, and screen r
eaders announce the current section in the si
debar.

### Changed

- Size response reservat
ions from available memory on Linux and macOS
. Short macOS batches share a memory sample w
ithin the same second.
- Use httpx 0.29.0 and
 tzdata 2026.6. CI uses upload-artifact v7.


### Fixed

- Resume paused collection without
 spending the remaining budget on already com
pleted lists. Preserve costs and previous ver
dicts after interrupted checks.
- Defer check
s when the operating system reports a disconn
ected network or the same service repeatedly 
returns unexpected HTTP 503 across different 
hosts. Keep earlier data while the cause is u
ncertain.
- Improve local API polling during 
bursts and charge decoded bytes received befo
re a response breaks.

- Database cleanup pre
views include source history and explain bloc
ked deletions. Editing the options requires a
 fresh preview. SQLite rolls back all deletio
ns together on error, and compaction follows 
the checkbox.
- Saved result views restore th
e collection, quick filter, countries and hos
ting preference and open on the first page.
-
 Apple Silicon builds in CI and release workf
lows use the macOS 15 runner.
- Importing an 
unknown collection ID keeps it visible for th
e next save. Settings exports include manual 
source edits, and migration preserves paused 
custom sources from older files.
- Saving a r
esult view under its existing name immediatel
y selects the updated view. The picker clears
 the selection after deletion and disables De
lete until another view is selected.
- The Re
sults column picker now lists all 15 columns,
 restores saved choices and fits narrow scree
ns.
- The desktop UI and local APIs bind dire
ctly to the numeric loopback address, avoidin
g startup delays when reverse DNS is unavaila
ble.
- Missing history no longer looks like a
 successful check or ranks ahead of measured 
results. Telegram links preserve the address 
and port for IPv6 results.
- Published check 
totals remain available when the current snap
shot loses eligible rows.

## [3.0.4] — 202
6-09-28

### Fixed

- Scans with optional spe
ed or anonymity checks now save failed target
 checks immediately. On networks that accept 
TCP connections but do not answer requests, p
rogress, results, observations, and job items
 no longer stay at zero or pending.

## [3.0.
3] — 2026-09-27

### Fixed

- Scan target U
RLs remain visible beside their HTTP/HTTPS se
lector on desktop and tablet screens.
- The R
esults page keeps proxy rows unobstructed; bu
lk scope actions sit below the table until a 
row is selected.
- Example proxy and denylist
 placeholders use reserved documentation IP r
anges.
- Export publication retries brief Win
dows file locks while preserving the previous
 published files if a lock persists.

### Doc
umentation

- Rebuilt screenshots, the interf
ace tour and social preview from the current 
app with synthetic data; refreshed English an
d Russian guides and the project website to d
escribe all eight tabs, installation choices 
and limits accurately.

## [3.0.2] — 2026-0
9-27

### Fixed

- Source retries now publish
 candidates only from a completed response. B
yte and line limits keep valid following addr
esses, and the scan enforces each target's re
quest cap even when one probe makes several r
equests.
- The API rejects invalid numbers an
d cursors cleanly, executes concurrent retrie
s with the same idempotency key once, pages s
coped jobs and events correctly, and releases
 SSE slots when clients leave.
- API key form
s submit the selected permissions. The import
 wizard offers every CSV/JSON column, accepts
 the first or duplicate column, and discards 
previews after the input changes. Switched ta
bs remain visible when a browser pauses anima
tions.
- Docker includes the service preset c
atalog. Its Compose gateway can start on the 
configured network bind, and the CLI shows a 
generated password or usable authenticated ex
amples without printing a supplied secret.

#
# [3.0.1] — 2026-09-27

### Fixed

- **Chec
ks run up to 16× faster on large lists.** Ev
ery scan was held at 64 checks in flight what
ever the worker setting said (the memory rese
rved for response bodies had a fixed 64 MiB b
udget); the budget now grows with the workers
 up to 1 GiB. Ports of one IP no longer queue
 up together either: the first port of every 
host is checked first and further ports follo
w host by host. A full check of 663,000 colle
cted addresses went from 25 to about 390 addr
esses per second with 512 workers.
- **macOS 
app: collecting and HTTPS checks work again.*
* The 3.0.0 macOS builds looked for trusted c
ertificates in a folder of the build machine,
 so every HTTPS source failed with a connecti
on error and no proxies could be collected. E
very HTTPS connection (sources, HTTPS checks,
 the gateway's HTTPS upstreams) now also trus
ts the certificate bundle shipped inside the 
app, while the system store is still used.
- 
**The rotating proxy is far more reliable wit
h flaky free proxies.** A proxy that does not
 answer within 2 seconds no longer blocks the
 request: the next proxy is tried alongside i
t and the first working tunnel wins (up to 4 
proxies; a failed request now gives up after 
about 14 s instead of 24 s). When every proxy
 in a small pool was resting after failures, 
the gateway answered 502 instantly for five m
inutes; it now falls back to the proxy that i
s due back first. On 11 real public proxies r
ight after a restart: 18 of 20 requests succe
eded instead of 6 of 10.
- Simultaneous gatew
ay connect outcomes now record failed proxies
 before serving the winner. Proxies still con
necting after another wins are marked slow, s
o they stop delaying each request. A failover
 session is pinned to the tunnel that actuall
y won, and strict sessions keep their single-
proxy rule.
- The results view looks up sourc
e provenance only for its selected profile, a
voiding a scan of every collected candidate o
n each request.
- **“This data folder is al
ready used by another run” when starting a 
check.** The desktop app's background job run
ner and scheduler hold the data lock for a mo
ment every second, and a check started from t
he interface gave up on the first try. A run 
now waits up to 10 seconds for such a short h
old; a folder that stays busy is still refuse
d.
- The interface server reads or closes the
 body of a request it refuses, so a refused r
equest no longer shows up as a reset connecti
on on Windows or as a garbled next request.


## [3.0.0] — 2026-09-27

The biggest releas
e so far: a new interface, a source catalog o
f 150 lists, a desktop app that lives in the 
menu bar, persistent proxy pools with schedul
es, API keys, diagnostics that explain an emp
ty result, and backups you can preview before
 restoring. Existing data folders are upgrade
d in place, with an automatic copy taken firs
t.

### Highlights

- **Redesigned interface.
** A new dark-first design layer with a rewor
ked light theme, consistent typography, micro
-animations and a live feed of the running ch
eck. The layout adapts to phones and tablets 
(a side rail on tablets, a compact layout on 
phones), and heavy tables stay smooth on larg
e result sets.
- **12 interface languages.** 
English and Russian are joined by German, Spa
nish, French, Italian, Japanese, Polish, Port
uguese, Turkish, Ukrainian and Chinese, every
 one of them complete.
- **Source catalog: 15
0 sources, 117 of them fully free and public;
 106 feeds are collected out of the box.** Ev
ery entry says who publishes it, what it serv
es (proxy list, subscription config, API), wh
ether an account is needed, which protocols i
t carries and how it was verified. Ready-made
 sets (quick, all supported, extended, by pro
tocol), one-click enable/disable, per-source 
reports and a comparison that spots lists whi
ch republish each other. Only sources marked 
safe to collect are fetched; commercial, tria
l and rejected entries are shown for referenc
e.
- **Desktop app.** Starting `proxy-workben
ch` without arguments now launches the deskto
p app: a macOS menu-bar icon, a single runnin
g instance, optional start at login, and corr
ect recovery after sleep/wake. `proxy-workben
ch gui` (or `--no-desktop`) opens only the we
b interface, as before.
- **Proper installers
.** A macOS `.app`/`.dmg` (Apple Silicon and 
Intel) and Windows GUI and CLI executables wi
th a per-user installer; Linux installs with 
`pipx` or Docker. Data lives in per-user fold
ers, with a portable mode and automatic migra
tion of an old `data/` folder.

### Added

- 
**Pools.** A named pool keeps N working proxi
es for a profile, with a reserve, quotas and 
resource budgets; it refills and re-checks it
self, and tells you why it is short.
- **Sche
dules.** Re-check collections or pools on an 
interval, in your time zone, with quiet hours
, request/byte budgets and notifications when
 a proxy's state changes.
- **Named profiles 
with revisions and presets.** Target rules, s
uccess criteria and settings are saved as pro
files; every change is a revision, and profil
es can be shared without secrets.
- **Collect
ions and import.** Bring your own lists from 
TXT, URI, CSV, JSON, Clash or sing-box files 
with a preview, column mapping and a report o
f every rejected line; imports are transactio
nal and merge or replace.
- **Service catalog
.** Ready-made checks for popular services, g
rouped into sets, with an explicit rule for w
hich fields a preset overwrites.
- **Geograph
y and exit country.** Filter by the proxy's o
wn country, the country traffic actually exit
s from, or either; exclude countries; choose 
how unknown locations are treated.
- **Rotati
ng gateway, upgraded.** Bind the gateway to a
 pool from the GUI, serve it on your LAN (`--
lan`, `--gateway-interface`), and use upstrea
m proxies that need a login (HTTP Basic, SOCK
S5 username/password). The gateway has its ow
n password (`--gateway-token`), separate from
 the API token.
- **API keys.** Create named 
keys with permissions, collection/pool scope,
 rate and concurrency limits, expiry, rotatio
n with a grace window, revocation and an audi
t log — in the GUI (Keys page) and the CLI 
(`api-key`). A secret is shown exactly once.

- **Secret store and access identities.** Pro
xy credentials are stored separately and refe
renced, never copied into exports or diagnost
ics.
- **Diagnostics.** A funnel shows where 
candidates were lost; "why 0 results" explain
s an empty run in plain words; a health check
; and a redacted diagnostic bundle you can re
view before saving (`diagnose funnel|zero|con
trol|health|bundle`).
- **Backup, restore and
 retention with preview.** `backup create|lis
t|verify|preview|restore|rollback|retention|c
leanup|rebind`; every change is previewed fir
st and runs only with `--apply` (or the confi
rm button in the GUI).
- **Run budgets and "f
ind N".** `--want N` with `--count-what endpo
int|ip|exit`, `--deadline`, `--max-requests`,
 `--run-max-bytes`; a run that falls short sa
ys which unit it could not reach.
- **Export 
targets.** `--client-target` / `--client-bina
ry` validate sing-box output for a specific c
lient version.
- **Versioned control API `/v1
`** for scripts and integrations: collections
, sources, profiles, jobs, results, pools, ga
teway, schedules, exports, imports and keys. 
A machine-readable description ships as `prox
y_workbench/openapi.json`.

### Changed

- **
Breaking:** running `proxy-workbench` / `pyth
on -m proxy_workbench` with no arguments open
s the desktop app instead of only the web int
erface. Use `proxy-workbench gui` for the old
 behaviour. All CLI commands are unchanged.
-
 **Breaking:** the database schema moves to v
ersion 20. Older data folders (1.x and 2.x) a
re migrated on first start; a backup is taken
 before any non-additive step and can be rest
ored with `backup rollback`. Do not open an u
pgraded folder with 2.x.
- **Breaking:** the 
rotating gateway no longer accepts the API to
ken as its password; set `--gateway-token` / 
`PROXY_WORKBENCH_GATEWAY_TOKEN`. The bundled 
`compose.yml` already does.
- Each proxy addr
ess is now one row per profile and access ide
ntity, so an address no longer appears twice 
in `proxies.txt`, `ranked.*`, `proxy.pac`, `c
lash.yaml`, `singbox.json` or `/proxies`.
- P
ython 3.11 or newer; CI tests 3.11, 3.12 and 
3.14 on Linux, macOS and Windows.

### Fixed


- **Checks are much faster on real-world lis
ts.** A scan no longer waits on its own datab
ase lock for every job item, and dead proxies
 no longer push the number of parallel checks
 down to one: 3,000 mostly dead candidates no
w take seconds instead of hours. Running out 
of file descriptors is no longer recorded as 
a dead proxy.
- **The database no longer grow
s without limit under `--watch`.** Each sourc
e keeps its last three downloaded lists; olde
r ones are pruned right after a collection, a
nd `backup retention` cleans up history left 
by earlier versions. A list the server report
s as unchanged is re-applied to collections t
hat lost it, and a retry after a broken downl
oad no longer counts the first attempt agains
t the size limit.
- **Collecting is faster an
d reads more lists.** Addresses are written i
n batches (a full collection of the 106 defau
lt feeds went from 133 s to 79 s); four sourc
es that returned nothing (hideip.me, spys.me 
and others with `ip:port` lines and comments)
 now return addresses; a list that exceeds th
e size limit is reported as a partial read in
stead of a failing provider and is no longer 
put into backoff; a list without country data
 no longer erases a country learned elsewhere
; cached lists are re-read after a failed or 
refused download.
- **Control API checked ope
ration by operation.** The audit log is writt
en; a key limited to one collection or pool c
an no longer act on others through body or qu
ery fields; event streams deliver events; res
ult paging moves past the first page and ever
y declared filter and sort works; unknown job
s, pools and sources answer 404; refreshing a
 source returns a job; PUT and wrong methods 
get JSON errors; `localhost` reaches `/v1`.
-
 The web interface no longer puts the adminis
trator key in a URL.
- Collections can be ren
amed, archived and restored through the API w
ith revision checks; merge and replace work; 
members are validated; pools and schedules re
fuse unknown profiles and collections; gatewa
y settings and bindings set through the API a
re stored and listed; an active key must be r
evoked before it is deleted; with `serve --ho
st 0.0.0.0` the API accepts the machine's own
 addresses and hostname.
- **Stopping and res
uming works.** A stopped or crashed check no 
longer leaves its job running, which made eve
ry later check fail with “Busy”; running 
the same command again continues where it sto
pped without re-measuring finished addresses.

- **`--watch` really re-checks.** Every roun
d now measures the passing proxies again; bef
ore, rounds after the first measured nothing 
and republished old results.
- **A busy host 
no longer holds up other hosts**, and `--want
` stops as soon as the target is reached even
 when workers waited for a host (30 ports on 
one IP with `--want 5`: 8 measured instead of
 30).
- `hostport.txt` lists an address once 
even when it passed as several protocols; a s
peed test sample below 1 MiB is refused becau
se it can never give a result.
- The chosen i
nterface language is kept after a restart; be
fore, ten of the twelve languages fell back t
o English on the next start.
- Results table 
cells stay under their own headers when some 
columns are hidden.
- Results table text is r
eadable in the light theme.
- A fresh failure
 now withdraws an older success, so a publish
ed list no longer serves an address the lates
t check rejected.
- Retention cleanup runs in
stead of being rolled back by SQLite.
- Keys 
limited to one collection can no longer read 
other collections' jobs, profiles, sources, s
chedules or artifacts.
- `--max-requests` and
 `--run-max-bytes` actually limit a run.
- Po
ol refill, start, pause and member listing th
rough the API work.
- Collecting treats HTTP 
304 as a cached answer, not an empty list; ov
ersized sources are capped without losing alr
eady parsed data.
- Windows: time zones, HTTP
 handling and coarse-clock timing issues.
- W
indows installer: the “Command line” shor
tcuts open a console with the CLI instead of 
doing nothing, and a new PATH entry works in 
new consoles without signing out.
- Windows: 
the app can be quit from the Start menu (“Q
uit Proxy Workbench”, or `proxy-workbench -
-quit`), and uninstalling quits a running app
 first.

### Known limitations

- Checking yo
ur own proxies that require a login is not su
pported yet: the checker refuses credentials 
in proxy URLs (the gateway can use them).
- T
he menu-bar icon exists on macOS only; sleep/
wake is not detected natively on Windows.
- B
uilds are not code-signed or notarized: macOS
 will ask you to confirm the first launch, Wi
ndows SmartScreen may warn.
- There is no aut
omatic updater; the app can tell you an updat
e exists.
- Gateway settings saved through th
e API are stored and listed but not yet appli
ed when the gateway starts; the command line 
and interface options are used.
- The Windows
 uninstaller leaves the optional PATH entry i
n place.

## [2.2.1] — 2026-09-25

### Fixe
d

- **Collecting from public sources returne
d nothing.** The transport that pins a source
 to its checked IP sent two `Host` headers, s
o every hostname-based list failed with `Loca
lProtocolError`. Tests only used IP-literal s
ources, which skip that path; new tests cover
 hostname sources.
- **A proxy with a malform
ed SOCKS5 reply stopped the whole scan.** soc
ksio's parse error escaped as an `ExceptionGr
oup`. Any error of a single proxy is now reco
rded as that proxy's failure.
- Speed tests u
se a high-resolution timer; on Windows very f
ast downloads could lose their Mbit/s value.


### Changed

- Default per-source limits are
 32 MiB and 500,000 candidates, so the larges
t public lists are no longer cut off.

## [2.
2.0] — 2026-09-24

### Added

- **Recommend
ed sort** (now the default) combines four sig
nals:
  - quality;
  - survival across re-che
cks;
  - how rare a proxy is across lists: an
 address offered by one niche list is less cr
owded than one in twenty lists;
  - the track
 record of the list it came from.

  Exports 
gain `listed_in` and `recommended`.

- **`pro
xy-workbench get`** prints working proxies fr
om the latest export for shell scripts (`--pr
otocol`, `--country`, `--top`, `--random`, `-
-format txt|hostport|json`, `--no-hosting`).

- **`proxy-workbench test PROXY…`** checks 
your own proxies against the usual targets wi
thout storing anything.
- **sing-box config:*
* `singbox.json` in every export and `/singbo
x` in the API.
- **Use in Telegram** button f
or the rotating proxy (opens `tg://socks` wit
h its address).
- The results table follows a
 running check every few seconds.
- Settings 
can be saved to a file and loaded back (Help 
tab).

## [2.1.0] — 2026-09-24

### Added


- **Rotating proxy for scrapers.**
  - The us
er name picks what you need: `country-de_nl`,
 `protocol-socks5`, `latency-800`, `anonymity
-elite`.
  - `session-<id>` keeps one proxy f
or a whole session while it works.
  - `--max
-per-proxy` caps simultaneous connections per
 proxy.
  - `GET /status` on the gateway show
s the pool, sessions and per-proxy counts.
- 
**Real download speed:** an optional speed te
st file (`--speedtest-url`, GUI field) is dow
nloaded through each working proxy.
  - The M
bit/s column, the bandwidth sort, `mbps` in e
xports and the API, and an API `min_mbps` fil
ter show the result.
- **Provider of every pr
oxy:** `update-geoip` also fetches DB-IP ASN 
Lite. Each proxy gets its AS number, organisa
tion and a hosting flag.
  - `--no-hosting` a
nd the GUI option skip cloud and data-centre 
ranges before checking.
  - The results table
 gets a Provider column and a filter; exports
 and the API get `asn`, `provider`, `hosting`
 and `hosting=0/1`.

## [2.0.0] — 2026-09-2
4

### Added

- **Windows executable:** every
 release ships `proxy-workbench-…-windows-x
64.exe` built with PyInstaller. It opens the 
GUI on double-click, runs the CLI with argume
nts, and keeps its data in a `data` folder ne
xt to itself; no Python needed.
- **`pipx ins
tall`** (#3): `pipx install git+https://githu
b.com/DavidVoitenko/proxy-workbench` gives a 
`proxy-workbench` command. Without arguments 
it opens the GUI; with arguments it runs the 
CLI (`python -m proxy_workbench` works too). 
Releases also attach the wheel.
- **Docker Co
mpose:** `compose.yml` runs a checker that ke
eps 100 proxies fresh, the API and the rotati
ng proxy from one shared volume.
- **Quick pr
e-check** (`--prefilter`, on by default with 
512 connections; GUI: Performance → Quick p
re-check). A plain TCP connect runs before th
e full check, so addresses that do not even a
ccept a connection (most of any public list) 
are dropped at a fraction of the cost. They a
re stored as `UNREACHABLE`, so a stopped scan
 resumes where it left off.
- **End-to-end pa
ckage check:** `packaging/smoke.py` installs 
nothing and touches no public network. It sta
rts the built app, runs a check through a loc
al mock proxy and reads the result back throu
gh the API and the gateway. CI runs it for th
e wheel on Linux and Windows and for the Wind
ows executable; releases run it before publis
hing.

### Fixed

- On Windows, background ch
ecks started from an environment without `PYT
HONUTF8` (the new `.exe` and pipx installs) f
ailed on the first Cyrillic log line. Termina
l output is now always UTF-8.

### Changed

-
 The code now lives in the `proxy_workbench` 
package. `proxytool.py`, `gui.py`, `Start.bat
`, `Start.command` and `run.sh` keep working 
from a source folder, and an existing `data/`
 folder there is used as before.
- The data f
older is chosen as follows: `PROXY_WORKBENCH_
DATA`, then `data/` in a source checkout or n
ext to the `.exe`, then the user profile for 
pipx installs.
- The Docker image sets `PROXY
_WORKBENCH_DATA=/app/data`.
- The GUI starts 
its checks as `python -m proxy_workbench …`
, or through the executable itself when froze
n.

## [1.9.0] — 2026-09-24

### Added

- *
*Rotating proxy gateway** on `127.0.0.1:8899`
. It starts with the GUI (`--gateway-port`, `
--no-gateway`) and runs on servers as the `ga
teway` command (`--rotate`, filters, `--api-t
oken` password for network binds).
  - One ad
dress accepts HTTP, CONNECT and SOCKS5 client
s.
  - Each new connection goes through the n
ext working proxy, with retries through other
 proxies and a rest period for failing ones.

- **Browser and client configs:** `proxy.pac`
 (10 best proxies, no direct fallback) and `c
lash.yaml` (Clash / Mihomo with an automatic 
url-test group). Both are in every export and
 live at `/pac` and `/clash` in the API with 
its filters.
- **Ready-made checks** for Goog
le, YouTube, Telegram, Discord, Instagram, th
e OpenAI API, GitHub, Wikipedia and Cloudflar
e in the GUI.
- **Exit IP and exit country** 
from the anonymity judge: `exit_ip` / `exit_c
ountry` in CSV, JSON and the API; the Country
 column shows `DE → NL` when they differ.
-
 **Keep fresh** in the GUI: re-check working 
proxies every N minutes while the app stays o
pen; the results table, API and gateway follo
w each new export.
- **Protocol and country s
ummary** of matching proxies above the downlo
ad buttons and in `status.json` (`breakdown`)
.

## [1.8.0] — 2026-09-24

### Added

- **
SOCKS4 proxies:** collected from five new bui
lt-in lists and Geonode, checked through a bu
ilt-in SOCKS4 connector (httpx has none), exp
orted to `socks4.txt` and `proxychains.txt`, 
and available in every protocol filter and th
e API.
- **Protocol detection:** `auto URL` s
ources and the **Try HTTP, SOCKS4 and SOCKS5*
* option for your own list (`--detect-protoco
ls`) check addresses without a protocol as al
l three; whichever works is kept.
- **Any web
 page as a source:** `text URL` pulls every `
ip:port` out of HTML tables, CSV and free tex
t, including rows split across lines. free-pr
oxy-list.net, sslproxies.org and us-proxy.org
 are built in (55 sources in total).
- **Sour
ce upkeep in one click:** **Remove dead sourc
es** drops lists that gave at least 20 checke
d addresses and none working; **Get new sourc
es** adds lists published on GitHub after you
r version without bringing back the ones you 
removed.
- **English terminal messages and `-
-help`** with examples; the language follows 
the system and `PROXY_WORKBENCH_LANG` overrid
es it (#2).

## [1.7.0] — 2026-09-24

### A
dded

- **Local API for your own programs:** 
`GET /random`, `/proxies` and `/status` retur
n the latest working proxies with filters for
 protocol, country, maximum latency, anonymit
y, limit and format (`json`, `txt`, `hostport
`). It starts together with the GUI on `127.0
.0.1:8765` (`--api-port`, `--no-api`) and as 
the `serve` command for servers and Docker. I
t re-reads each new export automatically, so 
it can run next to `run --watch` without lock
ing the data folder.
- The Results tab shows 
the API address with a **Copy** button.
- Net
work-facing API requires a token (`--api-toke
n` or `PROXY_WORKBENCH_API_TOKEN`); the loopb
ack API checks the `Host` header against DNS 
rebinding.

## [1.6.0] — 2026-09-24

### Ad
ded

- **Re-check only matching proxies** (`-
-recheck-passing`, GUI button): refreshes the
 current list in minutes instead of re-scanni
ng the whole database; everything else in the
 profile stays untouched.
- **Keep the list f
resh automatically** (`--watch MINUTES`): aft
er a scan, publish the export, wait, re-check
 only matching proxies, repeat until stopped.

- **Uptime history:** every re-check (full o
r passing-only) keeps `checks`, `passes`, fir
st check and last success per proxy; new `upt
ime` sort, Uptime column in the GUI and `chec
ks`/`passes` in CSV/JSON.
- **Source ratings:
** each candidate remembers the list that fir
st delivered it; `status.json` reports checke
d and matching counts per source (keyed by a 
hash, no URLs), and the Sources tab shows a �
��Working” column so dead lists are easy to
 drop.
- **More export formats:** `hostport.t
xt` (all protocols, `host:port`) and `proxych
ains.txt` (ready for the `[ProxyList]` sectio
n).

### Changed

- The candidate metadata ta
ble gains a `source` column; existing databas
es are migrated automatically on open.

## [1
.5.1] — 2026-09-24

### Fixed

- Full sweep
s are fast again: 1.5.0 shuffled every pendin
g address, and random inserts into the large 
results index slowed SQLite commits (the 190,
000-candidate test went from ~1.5 to ~12 minu
tes on Windows). Shuffling now happens only i
n find-N mode (`--want`); full sweeps check p
reviously working addresses first and then go
 in key order.

## [1.5.0] — 2026-09-24

##
# Added

- **Find N and stop** (`--want N`, G
UI “Stop after finding”): the scan ends a
s soon as enough proxies match; the rest of t
he list stays pending and a later run continu
es it.
- **Smarter order:** addresses that al
ready worked in another profile are checked f
irst, the rest in shuffled order, so the firs
t matches arrive quickly and are not all from
 one subnet or source.
- **Countries:** `--co
untry DE,NL` checks only addresses from those
 countries (others are skipped before any req
uest), plus a Country column, filter and CSV/
JSON field. Countries come from Geonode sourc
e data and from the free offline DB-IP Countr
y Lite database (`update-geoip` command or th
e GUI button; CC BY 4.0).
- **Presets** in th
e GUI: Quick (1 attempt, short timeouts, 256 
workers), Balanced and Thorough (5 attempts).


- **Fail-fast** (on by default, `--no-fail-
fast` to disable): a proxy stops being tested
 as soon as one target can no longer reach th
e success threshold; rows are marked `aborted
`. Aborted rows can never pass the threshold 
they were checked against.
- **Connect timeou
t** (`--connect-timeout`, default 4 s, GUI fi
eld): dead addresses fail sooner while the wh
ole request keeps the main timeout. With the 
defaults a worst-case sweep of 190,000 dead c
andidates drops from about 10 to about 3.5 ho
urs.
- **Selection:** `--protocol all|http|ht
tps|socks5`, `--max-latency MS` and `--sort s
tability` for scans and exports; the same fil
ters, a search box and a “copy this page”
 button in the results table.

### Changed

-
 Scan settings now include the connect timeou
t and fail-fast policy, so results measured w
ith them form a separate profile.

## [1.4.0]
 — 2026-09-24

### Added

- Docker image fo
r the headless CLI (`Dockerfile`, non-root us
er, `/app/data` volume), built and smoke-test
ed in CI and published to the GitHub Containe
r Registry on every release.
- Animated 15-se
cond demo at the top of both READMEs.
- Proje
ct website in `docs/index.html` for GitHub Pa
ges (Settings → Pages → Deploy from branc
h `main`, folder `/docs`).

### Fixed

- Wind
ows: writing progress/status files no longer 
fails with `PermissionError` when the GUI rea
ds the same file at that moment; the atomic r
eplace is retried briefly.

### Changed

- Th
e release workflow can also be started from t
he Actions tab with a version tag; it checks 
the tag against `branding.PRODUCT_VERSION`, c
reates the tag and uses the matching CHANGELO
G section as release notes.

## [1.3.0] — 2
026-09-24

### Added

- **Anonymity levels.**
 Optional judge URL (`--judge-url`, GUI field
, config key `anonymity`) rates every working
 proxy as `transparent`, `anonymous` or `elit
e`. The machine's own public IP is learned wi
th one direct judge request and kept in memor
y only.
- `--min-anonymity any|anonymous|elit
e` filter for scans, exports and the results 
table; anonymity column, details and level co
unts in `status.json`.
- Per-protocol `host:p
ort` exports: `http.txt`, `https.txt`, `socks
5.txt` (also downloadable from the GUI).
- En
glish interface with an EN/RU toggle next to 
the theme switch; defaults to the browser lan
guage, remembered in `localStorage`, localize
d number formatting. Server messages and the 
run log are translated in English mode.
- Eng
lish `README.md` with screenshots, feature ov
erview, quick start, FAQ and roadmap; full Ru
ssian documentation in `README.ru.md`.
- Scre
enshots and social preview image in `docs/ass
ets/` (synthetic data from documentation IP r
anges).
- Pull request template, question iss
ue template, Dependabot configuration, `.edit
orconfig` and `.gitattributes` (CRLF for `Sta
rt.bat`, LF for shell launchers).

### Change
d

- CI caches pip downloads and cancels supe
rseded runs.
- Profiles without a judge URL k
eep their previous identity, so existing resu
lts stay valid after the upgrade.

## [1.2.0]
 — 2026-09-24

### Added

- MIT license с 
нейтральным copyright holder.
- Pu
blic security, privacy, contribution и code 
of conduct policies.
- Source-only project me
tadata с Python 3.11+ и pinned `httpx[socks
]` dependency.
- Cross-platform CI matrix д�
�я локальных mock-based unit tests.

- Structured bug report и feature request i
ssue templates.
- Bounded source downloads, r
edirect validation with pinned validated IPs,
 safe-header policy, crash-safe export genera
tions with bounded retention, on-demand resul
t details, and explicit local-data cleanup.


### Changed

- Versioned product identity and
 reproducible launcher dependency checks.
- L
ocal result details are loaded only when requ
ested; legacy root export names remain compat
ible with the atomic generation pointer.

## 
[1.1.0] — Baseline

### Added

- Автон
омный сборщик и resumable valida
tor публичных HTTP, HTTPS/CONNECT и
 SOCKS5 proxy candidates.
- Локальны�
� GUI, CLI, SQLite history и exports в TXT,
 CSV и JSON.
- Несколько service ta
rgets, request profiles, expected status/body
/hash checks и configurable timeouts/attempt
s.
- Local denylist, optional DNSBL reputatio
n signals и повторная провер�
�а по выбранному профилю.

- Unit tests с временными баз�
�ми и локальными HTTP/DNS mocks.


### Security and privacy

- Credential-like
 request headers отклоняются.
- Cu
stom headers и service configuration ост�
�ются локальными.
- Отчёт�
� о URL не сохраняют query, fragm
ent и path.
- Пользовательски
е настройки и runtime results на
ходятся в игнорируемой п
апке `data/`.


