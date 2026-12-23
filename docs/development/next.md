# Roadmap · Что дальше

[English](next.md#en) · [Русский](next.md#ru) · [Українська](next.uk.md) · [Deutsch](next.de.md) · [Español](next.es.md) · [Français](next.fr.md) · [Italiano](next.it.md) · [Polski](next.pl.md) · [Português](next.pt.md) · [Türkçe](next.tr.md) · [日本語](next.ja.md) · [简体中文](next.zh-CN.md)

<a id="en"></a>

## Where we go next

The goal: **one button that opens the internet on every device at home.** Next in line:

| What | Why | What will be there |
| --- | --- | --- |
| **Browser extension in the stores** | For computers where nothing can be installed | Chrome, Firefox and Edge: one button and a list of sites, installed from the browser stores. |
| **Router** | Set up once, and the whole home works | A package for OpenWrt routers with the same button, then other routers. |
| **Our own app for iPhone and Apple TV** | No need to look for other apps | Needs a paid Apple developer account first. |
| **Signed apps for Windows and Mac** | Installation without warnings from the system | Signed installers for Windows and Mac, plus WinGet, Microsoft Store and Homebrew. |
| **Google Play and F-Droid** | Install and update the Android app in one step | Publish Workbench VPN in Google Play and F-Droid. |
| **Online play and voice on a console through a phone** | Online play and voice chat on a PlayStation or Switch without a router | A second phone with the app already gets UDP, calls and games through phone sharing; consoles only accept an HTTP proxy, so full UDP sharing for them is still ahead. |
| **Packet loss in the check for games** | Spot unstable servers before a match | Measure UDP packet loss alongside response time on Android and on the computer. |
| **Only these programs through the VPN** | The browser through the VPN, the bank and games directly | One switch on the computer, as on Android. |
| **A map of what works where** | Know beforehand which way works with your operator | Voluntary reports without addresses or names, a summary by country. |
| **Family server** | One server for everybody close to you, nothing for them to set up | An invitation by link, limits, a new address when the old one is closed. |
| **Independent security review** | Trust that does not rest on our word | An outside audit of the VPN and of the Android app with a public report. |
| **Guides for films and video sites** | To know which country a film opens in | Step by step for well-known video services, with a check before you press Play. |
| **A QR code in front of the computer’s camera** | To move a server from a phone to the computer without typing | The app reads the code with the camera or from a picture. |

These are plans, not promises: there are no dates, and the order may change. [Vote for what comes first](https://github.com/DavidVoitenko/proxy-workbench/discussions/categories/ideas) · [Suggest your own](https://github.com/DavidVoitenko/proxy-workbench/issues/new/choose) · [Take a small task](https://github.com/DavidVoitenko/proxy-workbench/labels/good%20first%20issue)

## In 4.1.0 already

One button for the VPN on computers and on Android (including Android TV with a remote), “sealed” and double protection, free proxies on the computer and on the phone, iPhone through the computer, a console, a TV or a router through the computer. The phone shares its VPN by a QR code, turns it on by itself in a strange Wi-Fi, can hide behind another sign and a lock, moves to a new phone with one code, and changes to another server in about three seconds when one falls silent. The server is chosen by the task: video, calls, games or AI. GitHub checks a list of servers and free proxies every three hours. [Everything the app can do](../../README.md#everything)

The complete list of functions and their state is in the [interactive map](https://davidvoitenko.github.io/proxy-workbench/roadmap.html), in Russian.

<a id="ru"></a>

## Куда идём дальше

Цель: **одна кнопка, которая открывает интернет на каждом устройстве в доме.** Дальше по очереди:

| Что | Зачем | Что появится |
| --- | --- | --- |
| **Расширение для браузера в магазинах** | Для компьютеров, на которые ничего нельзя поставить | Chrome, Firefox и Edge: одна кнопка и список сайтов, установка из магазинов браузеров. |
| **Роутер** | Настроил один раз, и работает весь дом | Пакет для роутеров OpenWrt с той же кнопкой, затем другие роутеры. |
| **Своё приложение для iPhone и Apple TV** | Чтобы не искать чужие приложения | Сначала нужна платная учётная запись разработчика Apple. |
| **Подписанные приложения для Windows и Mac** | Установка без предупреждений системы | Подписанные установщики для Windows и Mac, а также WinGet, Microsoft Store и Homebrew. |
| **Google Play и F-Droid** | Ставить и обновлять приложение для Android в один шаг | Публикация Workbench VPN в Google Play и F-Droid. |
| **Онлайн-игры и голос на приставке через телефон** | Онлайн-игры и голосовой чат на приставке без роутера | Второй телефон с приложением уже получает UDP, звонки и игры при раздаче с телефона; приставки поддерживают только HTTP-прокси, поэтому полная передача UDP для них ещё впереди. |
| **Потери пакетов в проверке для игр** | Видеть нестабильные серверы до начала игры | Замер потерь пакетов UDP рядом с задержкой на Android и на компьютере. |
| **Через VPN только эти программы** | Браузер через VPN, банк и игры напрямую | Один переключатель на компьютере, как на Android. |
| **Карта: что и где работает** | Заранее знать, какой способ сработает у вашего оператора | Добровольные отчёты без адресов и имён, сводка по странам. |
| **Семейный сервер** | Один сервер на всех близких, им ничего не нужно настраивать | Приглашение ссылкой, лимиты, новый адрес, если старый закрыли. |
| **Независимая проверка безопасности** | Чтобы доверять не на слово | Внешний аудит VPN и приложения для Android с открытым отчётом. |
| **Гайды для фильмов и видеосайтов** | Чтобы знать, из какой страны откроется фильм | По шагам для известных видеосервисов, с проверкой до нажатия «Смотреть». |
| **QR-код перед камерой компьютера** | Перенести сервер с телефона на компьютер, ничего не набирая | Программа читает код через камеру или с картинки. |

Это планы, а не обещания: дат нет, порядок может измениться. [Проголосовать, что делать первым](https://github.com/DavidVoitenko/proxy-workbench/discussions/categories/ideas) · [Предложить своё](https://github.com/DavidVoitenko/proxy-workbench/issues/new/choose) · [Взять небольшую задачу](https://github.com/DavidVoitenko/proxy-workbench/labels/good%20first%20issue)

## Уже есть в 4.1.0

VPN одной кнопкой на компьютере и на Android (включая Android TV с пультом), «Закрытая» и двойная защита, бесплатные прокси на компьютере и на телефоне, iPhone через компьютер, приставка, телевизор и роутер через компьютер. Телефон раздаёт свой VPN по QR-коду, сам включает его в чужом Wi-Fi, умеет прятаться за другим значком и блокировкой, переезжает на новый телефон одним кодом и примерно за три секунды переходит на другой сервер, если прежний замолчал. Сервер подбирается по задаче: видео, звонки, игры или ИИ. GitHub каждые три часа проверяет список серверов и бесплатных прокси. [Всё, что умеет программа](../readme/README.ru.md#everything)

Полный список функций и их состояние есть в [интерактивной карте](https://davidvoitenko.github.io/proxy-workbench/roadmap.html).
