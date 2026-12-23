# Будущие обновления · Roadmap

[English](next.md#en) · [Русский](next.md#ru) · [Українська](next.uk.md) · [Deutsch](next.de.md) · [Español](next.es.md) · [Français](next.fr.md) · [Italiano](next.it.md) · [Polski](next.pl.md) · [Português](next.pt.md) · [Türkçe](next.tr.md) · [日本語](next.ja.md) · [简体中文](next.zh-CN.md)

<a id="ru"></a>

[English](#en) · [Что уже доступно](../program/manual.ru.md) · [Скачать](https://github.com/DavidVoitenko/proxy-workbench/blob/main/docs/readme/README.ru.md#download)

## Куда развиваемся дальше

Главная цель: **одна кнопка, которая открывает интернет на любом устройстве в доме.** Компьютер и телефон Android уже есть. Дальше по очереди:

| Что | Зачем | С чего начнём |
| --- | --- | --- |
| **Телефон догоняет компьютер** | Чтобы хватало одного телефона | Поиск бесплатных прокси, сайты, которые должны открываться, Telegram без сервера, телефоны с 32-битным процессором. |
| **Телевизор** | Открывать видео и приложения, которых нет в вашей стране | Версия Workbench VPN для Android TV и Google TV с управлением с пульта. Для других телевизоров: через роутер или компьютер. |
| **PlayStation, Xbox, Nintendo Switch** | На приставку нельзя поставить VPN | Компьютер или телефон раздаёт приставке уже защищённую сеть. Отдельно проверим игры: задержку, голосовой чат, тип NAT. |
| **Роутер** | Один раз настроил, и работает всё в доме | Пакет для OpenWrt с той же кнопкой, затем другие роутеры. |
| **Своё приложение для iPhone и Apple TV** | Чтобы не искать чужие приложения | Нужна платная учётная запись разработчика Apple. |
| **Расширение для браузера** | Когда программу поставить нельзя, например на рабочем компьютере | Chrome, Firefox и Edge, одна кнопка и список сайтов. |
| **Режим для игр** | Меньше задержка, рабочий голос | Выбор сервера по задержке и потерям, поддержка UDP, проверка до запуска игры. |
| **Проверенный список каждый час** | Первый рабочий прокси за секунды | Сервер проекта проверяет открытые списки и отдаёт программе подписанный результат. Чужой трафик через него не идёт. |
| **Карта: что и где работает** | Знать заранее, какой способ сработает у вашего оператора | Добровольные отчёты без адресов и имён, сводка по странам. |
| **Семейный сервер** | Один сервер на всех близких, без настройки у них | Приглашение ссылкой, лимиты, смена адреса, если старый закрыли. |
| **Магазины приложений** | Установка в один шаг | F-Droid, Google Play, Microsoft Store, Homebrew. |
| **Независимая проверка безопасности** | Чтобы доверять не на слово | Внешний аудит VPN и приложения Android, открытый отчёт. |

Это планы, а не обещания: дат нет, порядок может измениться. [Предложить своё или взять задачу](https://github.com/DavidVoitenko/proxy-workbench/issues).

## Что доделываем сейчас

[Карта всех 196 пунктов](https://davidvoitenko.github.io/proxy-workbench/roadmap.html) · [Требуют проверки](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=review) · [Начаты](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=partial) · [Отложены](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=deferred) · [VPN](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=tunnel)

| Направление | Что ещё предстоит сделать |
| --- | --- |
| Открытый интернет | Проверить обход и мастер белых списков в сетях с настоящими блокировками, собрать отчёты по операторам. |
| Телефоны и модемы | Проверить приложение Android, передачу ключей на iPhone и смену адреса модема на физических устройствах. |
| Windows, Mac и Linux | Проверить системный прокси, защищённый DNS и системный туннель на разных компьютерах, в том числе после сна и смены сети. |
| Установка и обновление | Подписать приложения для Windows и Mac, опубликовать пакеты в WinGet и PyPI. |
| Личные прокси и облака | Проверить смену адреса и расчёт стоимости на настоящих аккаунтах провайдеров. |
| Код | Разложить модули по папкам без изменения поведения. |

Сроки пока не назначены. Часть функций уже можно попробовать на отдельных системах. Условия и результаты проверок указаны в [таблице требований](implementation.ru.md). В ней отдельно отмечены отложенные задачи и ограничения продукта. Для них выпуск пока не запланирован.

<details markdown="1">
<summary>Все предложения и результаты проверок</summary>

- [Основные возможности и установка](roadmap.ru.md)
- [Интеграции, импорт и работа с провайдерами](roadmap-2.ru.md)
- [Сети, VPN и мобильные устройства](vpn-roadmap.ru.md)

</details>

<a id="en"></a>

## Where we go next

The goal: **one button that opens the internet on every device at home.** Computers and Android phones are here already. Next in line:

| What | Why | First step |
| --- | --- | --- |
| **The phone catches up with the computer** | A phone is enough, without a computer | Finding free proxies, sites that must open, Telegram without a server, phones with a 32-bit processor. |
| **TV** | Open video and apps that are missing in your country | Workbench VPN for Android TV and Google TV, made for the remote. Other TVs through a router or a computer. |
| **PlayStation, Xbox, Nintendo Switch** | A console cannot install a VPN | A computer or phone shares a network that is already protected. Games get their own tests: delay, voice chat, NAT type. |
| **Router** | Set up once, and the whole home works | A package for OpenWrt with the same button, then other routers. |
| **Our own app for iPhone and Apple TV** | No need to look for other apps | This needs a paid Apple developer account. |
| **Browser extension** | For computers where nothing can be installed | Chrome, Firefox and Edge, one button and a list of sites. |
| **Game mode** | Less delay, working voice | Choice of a server by delay and loss, UDP, a check before the game starts. |
| **A checked list every hour** | The first working proxy within seconds | A server of the project checks the open lists and hands the app a signed result. Nobody's traffic goes through it. |
| **A map of what works where** | Know beforehand which way works with your operator | Voluntary reports without addresses or names, a summary by country. |
| **Family server** | One server for everybody close to you, nothing to set up for them | An invitation by link, limits, a new address when the old one is closed. |
| **App stores** | One step to install | F-Droid, Google Play, Microsoft Store, Homebrew. |
| **Independent security review** | Trust that does not rest on our word | An outside audit of the VPN and the Android app with a public report. |

These are plans, not promises: there are no dates, and the order may change. [Suggest your own or take a task](https://github.com/DavidVoitenko/proxy-workbench/issues).

## What we’re finishing now

[Interactive tracker in Russian](https://davidvoitenko.github.io/proxy-workbench/roadmap.html) · [Needs verification](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=review) · [In progress](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=partial) · [VPN](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=tunnel)

[Русский](#ru) · [Current features](../program/manual.en.md) · [Download](https://github.com/DavidVoitenko/proxy-workbench#download)

| Area | Next steps |
| --- | --- |
| Open internet | Try the ways around blocking and the helper for allowed-sites networks where blocking is real, collect operator reports. |
| Phones and modems | Test the Android app, handing keys to an iPhone and modem address changes on physical devices. |
| Windows, Mac and Linux | Test the system proxy, encrypted DNS and system tunnel on more computers, also after sleep and network changes. |
| Installation and updates | Sign the Windows and Mac apps, publish the WinGet and PyPI packages. |
| Private proxies and clouds | Check address changes and cost estimates with real provider accounts. |
| Code | Sort the modules into folders without changing behaviour. |

Some features already work on selected systems. No release dates have been set. The [detailed tracker in Russian](implementation.ru.md) also lists deferred requests and product limits separately.
