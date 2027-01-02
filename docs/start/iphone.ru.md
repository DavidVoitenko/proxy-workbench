---
layout: guide
lang: ru
title: "Ваш iPhone: один подходящий способ"
description: "Ответьте максимум на три коротких вопроса и получите один понятный способ открыть заблокированные сайты на iPhone или iPad с готовыми шагами."
entrance: open
order: 2.5
styles:
  - iphone.css
scripts:
  - iphone.js
---

# Ваш iPhone: один подходящий способ

[English](iphone.md)

Своего приложения в App Store у нас нет. Установите бесплатное приложение sing-box и добавьте наш профиль или используйте встроенный VPN. За чужие серверы мы не отвечаем.

[sing-box · Профиль с переключателями](iphone-auto-switch.ru.md) · [Без приложений и App Store](iphone-built-in-vpn.ru.md) · [Поставить Proxy Workbench на экран «Домой»](iphone-home-screen.ru.md)

sing-box обновляется из App Store сам, и новая версия может прочитать профиль по-другому. Поэтому робот каждый день даёт наши профили самой новой версии ядра sing-box и следующей пробной и открывает через них страницу. Так мы узнаём о неполадке раньше, чем обновится ваше приложение.

В окне программы откройте **Телефон и другие устройства → iPhone и Apple TV**. Оттуда можно [перенести профиль по QR-коду](phone-iphone.ru.md), [настроить Apple TV](apple-tv.ru.md) и [включать VPN через «Команды»](iphone-auto-vpn.ru.md).

<div class="caution iphone-intro-caution" role="note"><p><strong>О бесплатных серверах:</strong> их держат незнакомые люди, и им видно, какие сайты вы открываете. Не вводите через них пароли и не открывайте банк.</p></div>

<div class="iphone-stage" data-cable-home data-progress-tpl="Вопрос {done} из {total}" data-done-label="Ваш способ готов" data-next-tpl="Попробовать: {way}" data-announce-tpl="Показан способ: {way}" data-reset-announce="Ответы сброшены. Начните с первого вопроса." markdown="1">
<section class="iphone-picker plate" aria-label="Выберите способ для iPhone" hidden markdown="0">
    <div class="iphone-bar">
      <div class="iphone-progress">
        <span class="iphone-dots" aria-hidden="true">
          <i class="lamp"></i>
          <i class="lamp"></i>
          <i class="lamp"></i>
        </span>
        <span class="iphone-progress-text">Вопрос 1 из 2</span>
      </div>
      <button type="button" class="station iphone-reset" hidden>Начать заново</button>
    </div>

    <fieldset class="iphone-q" data-question="pc">
      <legend><i class="lamp" aria-hidden="true"></i><span>Рядом есть компьютер?</span></legend>
      <div class="iphone-keys well">
        <button type="button" class="station" data-value="yes" aria-pressed="false">Да</button>
        <button type="button" class="station" data-value="no" aria-pressed="false">Нет</button>
      </div>
    </fieldset>

    <fieldset class="iphone-q" data-question="key" hidden>
      <legend><i class="lamp" aria-hidden="true"></i><span>У вас есть свой ключ или сервер?</span></legend>
      <div class="iphone-keys well">
        <button type="button" class="station" data-value="yes" aria-pressed="false">Да</button>
        <button type="button" class="station" data-value="no" aria-pressed="false">Нет</button>
        <button type="button" class="station" data-value="idk" aria-pressed="false">Не знаю, что это</button>
      </div>
    </fieldset>

    <fieldset class="iphone-q" data-question="open" hidden>
      <legend><i class="lamp" aria-hidden="true"></i><span>Что нужно открывать?</span></legend>
      <div class="iphone-keys well">
        <button type="button" class="station" data-value="browser" aria-pressed="false">Сайты в браузере</button>
        <button type="button" class="station" data-value="apps" aria-pressed="false">Все приложения</button>
      </div>
    </fieldset>

    <p class="iphone-prompt">Нажмите на ответ выше, чтобы увидеть следующий шаг.</p>
    <i class="iphone-cable-out" data-cable="down 34" aria-hidden="true"></i>
</section>

<span class="site-hidden iphone-live" role="status" aria-live="polite"></span>

<div class="iphone-ways" markdown="1">
<section class="iphone-way" id="sing-box" data-short="sing-box с нашим профилем" markdown="1">
<i class="iphone-cable-in" data-cable="down 34" aria-hidden="true"></i>
<p class="iphone-way-badge"><i class="lamp is-on" aria-hidden="true"></i><span>Подходит вам лучше всего</span></p>

## sing-box с нашим профилем в одно нажатие

Работает для всех приложений на iPhone и iPad, компьютер не нужен. Список обновляется сам и сам уходит от неработающего сервера.

1. Установите **sing-box** из [App Store](https://apps.apple.com/app/id6785326793). Приложение бесплатное, с открытым кодом.
2. На iPhone нажмите кнопку ниже, чтобы сразу добавить наш профиль. Разрешите открыть sing-box.

   <p class="actions"><a class="button" href="sing-box://import-remote-profile?url=https%3A%2F%2Fraw.githubusercontent.com%2FDavidVoitenko%2Fproxy-workbench%2Fservers%2Fiphone.json#Workbench">Добавить наш профиль в sing-box</a></p>

3. В sing-box нажмите **Импорт** (Import), затем **Создать** (Create).
4. В первый раз нажмите **Install Network Extension**, затем **Разрешить** и введите код-пароль iPhone. Это нужно сделать один раз.
5. Выберите новый профиль и нажмите кнопку запуска (**▶︎**).

Если кнопка не сработала, откройте [страницу бесплатного VPN на iPhone](https://proxyworkbench.com/iphone.ru.html), раскройте **Кнопка не сработала?**, скопируйте адрес профиля и добавьте его в sing-box как удалённый профиль.

<div class="caution" role="note"><p>Эти бесплатные серверы держат незнакомые люди, и им видно, какие сайты вы открываете. Не вводите через них пароли и не открывайте банк.</p></div>

Подробности: [sing-box · Профиль с переключателями](iphone-auto-switch.ru.md).

<div class="iphone-fallback" hidden>
  <p class="iphone-fallback-label">Не сработало?</p>
  <div class="iphone-fallback-actions">
    <button type="button" class="station iphone-next">Попробовать следующий способ</button>
    <button type="button" class="station iphone-prev" hidden>Предыдущий способ</button>
    <a class="iphone-alt-link" href="it-does-not-work.ru.html" hidden>Открыть помощь</a>
  </div>
</div>
</section>

<section class="iphone-way" id="hiddify" data-short="Hiddify с нашим списком" markdown="1">
<i class="iphone-cable-in" data-cable="down 34" aria-hidden="true"></i>
<p class="iphone-way-badge"><i class="lamp is-on" aria-hidden="true"></i><span>Подходит вам лучше всего</span></p>

## Hiddify с нашим списком в одно нажатие

Работает для всех приложений на iPhone и iPad, компьютер не нужен. Вы ставите одно бесплатное приложение из App Store и добавляете наш открытый список серверов (он проверяется каждые 3 часа).

1. Установите **Hiddify Proxy & VPN** из [App Store](https://apps.apple.com/app/id6596777532), разработчик Holistic Resilience. Приложение бесплатное, нужна iOS или iPadOS 15.5 или новее.
2. Откройте Hiddify. При первом запуске выберите в строке **Регион** (Region) страну, где вы сейчас находитесь, или **Другой** (Other), если её там нет, и нажмите **Начать** (Start).
3. На iPhone нажмите кнопку ниже, чтобы сразу добавить наш общий список серверов (или откройте [страницу серверов](https://proxyworkbench.com/servers.ru.html) и нажмите **Hiddify** в строке любой страны, кроме своей). Разрешите открыть приложение.

   <p class="actions"><a class="button" href="hiddify://import/https://raw.githubusercontent.com/DavidVoitenko/proxy-workbench/servers/fresh.txt">Добавить наш список в Hiddify</a></p>

4. Hiddify спросит **Добавить профиль?** (Add profile?). Нажмите **OK** и подождите, пока список добавится.
5. Нажмите большую круглую кнопку **Нажмите для подключения** (Tap to connect). Hiddify сам выберет самый быстрый сервер.
6. iPhone спросит о конфигурации VPN: нажмите **Разрешить**, затем введите код-пароль iPhone. Это нужно сделать один раз.
7. Дождитесь статуса **Подключено** (Connected) и откройте нужный сайт или приложение.

Если сайт всё равно не открывается, Hiddify мог выбрать сервер в вашей стране: нажмите карточку сервера под большой кнопкой и выберите сервер в другой стране.

Если ссылка ничего не открывает, зайдите на [страницу серверов](https://proxyworkbench.com/servers.ru.html), нажмите **Копировать** (или удерживайте палец на ссылке **зеркало** рядом и скопируйте её), затем в Hiddify нажмите **+** справа вверху и **Буфер обмена** (Clipboard). Чтобы обновить список позже, нажмите кнопку с двумя стрелками на карточке профиля. Приложение делают другие люди, и проект за него не отвечает.

<div class="caution" role="note"><p>Эти бесплатные серверы держат незнакомые люди, и им видно, какие сайты вы открываете. Не вводите через них пароли и не открывайте банк.</p></div>

Подробности: [Бесплатный VPN на iPhone без компьютера](iphone-without-computer.ru.md).

<div class="iphone-fallback" hidden>
  <p class="iphone-fallback-label">Не сработало?</p>
  <div class="iphone-fallback-actions">
    <button type="button" class="station iphone-next">Попробовать следующий способ</button>
    <button type="button" class="station iphone-prev" hidden>Предыдущий способ</button>
    <a class="iphone-alt-link" href="it-does-not-work.ru.html" hidden>Открыть помощь</a>
  </div>
</div>
</section>

<section class="iphone-way" id="karing" data-short="Karing" markdown="1">
<i class="iphone-cable-in" data-cable="down 34" aria-hidden="true"></i>
<p class="iphone-way-badge"><i class="lamp is-on" aria-hidden="true"></i><span>Подходит вам лучше всего</span></p>

## Karing (второе приложение, если Hiddify не сработал)

Поставьте **Karing**, если Hiddify нет в вашем App Store, он не подключается или вы хотите автоматический запуск через «Команды» ниже. Karing бесплатное (разработчик Supernova Nebula LLC, iOS или iPadOS 15.0 или новее).

1. Установите [Karing](https://apps.apple.com/app/id6472431552) из App Store.
2. Откройте на iPhone [страницу серверов](https://proxyworkbench.com/servers.ru.html) и нажмите **Копировать** в строке нужной страны (лучше не своей). Если GitHub не открывается, удерживайте палец на ссылке **зеркало** рядом и скопируйте её.
3. Откройте Karing и нажмите **Принять и продолжить** (Accept & Continue). Выберите язык и нажмите **Дальше** (Next) справа вверху. В списке **Страна или регион** (Country Or Region) укажите, где вы сейчас. Нажимайте **Дальше**, а на последнем экране **Готово** (Done), больше ничего не меняя. Меню добавления откроется само.
4. Нажмите **Импорт из буфера обмена** (Import From Clipboard) и разрешите вставку, если iPhone спросит.
5. На экране **Добавление подписки** (Add Profile Link) адрес уже вставлен. Если поле **Примечание** (Remark) пустое, впишите туда любое имя. Нажмите галочку справа вверху, дождитесь надписи **Добавлено успешно** (Added successfully) и нажмите **Ок** (Ok).
6. Стрелкой слева вверху вернитесь на главный экран и нажмите внизу круглую кнопку с красным щитом. Когда iPhone спросит о конфигурации VPN, нажмите **Разрешить** и введите код-пароль.
7. Когда щит станет зелёным, откройте нужный сайт или приложение.

Чтобы выключить VPN, нажмите тот же щит. Karing сам обновляет список каждые 12 часов. Обновить вручную можно в разделе **Профили** (My Profiles) кнопкой с облаком и стрелкой. Проверьте имя разработчика в App Store (Supernova Nebula LLC), чтобы не поставить платный двойник.

<div class="caution" role="note"><p>Эти бесплатные серверы держат незнакомые люди, и им видно, какие сайты вы открываете. Не вводите через них пароли и не открывайте банк.</p></div>

Подробности: [Бесплатный VPN на iPhone без компьютера](iphone-without-computer.ru.md#если-hiddify-нет-в-вашем-app-store).

<div class="iphone-fallback" hidden>
  <p class="iphone-fallback-label">Не сработало?</p>
  <div class="iphone-fallback-actions">
    <button type="button" class="station iphone-next">Попробовать следующий способ</button>
    <button type="button" class="station iphone-prev" hidden>Предыдущий способ</button>
    <a class="iphone-alt-link" href="it-does-not-work.ru.html" hidden>Открыть помощь</a>
  </div>
</div>
</section>

<section class="iphone-way" id="own-key" data-short="свой ключ" markdown="1">
<i class="iphone-cable-in" data-cable="down 34" aria-hidden="true"></i>
<p class="iphone-way-badge"><i class="lamp is-on" aria-hidden="true"></i><span>Подходит вам лучше всего</span></p>

## Свой ключ или сервер

Если у вас уже есть ссылка сервера (`vless://`, `vmess://`, `ss://`, `trojan://`, `hysteria2://`, `tuic://`, `anytls://`, `wireguard://`) или подписка `https://`, добавьте её прямо на iPhone. Это работает без компьютера и вне дома.

1. Скопируйте строку целиком, от первой буквы до последней.
2. Установите **Hiddify Proxy & VPN** из [App Store](https://apps.apple.com/app/id6596777532) (разработчик Holistic Resilience). Если его нет в вашем App Store, поставьте [Karing](https://apps.apple.com/app/id6472431552) (разработчик Supernova Nebula LLC).
3. В Hiddify нажмите **+** справа вверху и **Буфер обмена** (Clipboard), разрешите вставку. В Karing откройте **Профили** (My Profiles) или меню добавления, нажмите **Импорт из буфера обмена** (Import From Clipboard), впишите имя в **Примечание** (Remark), если поле пустое, и нажмите галочку справа вверху.
4. Нажмите большую кнопку подключения (в Karing круглый щит). Когда iPhone спросит о конфигурации VPN, нажмите **Разрешить** и введите код-пароль.
5. Откройте нужный сайт или приложение.

**У вас купленный прокси с логином и паролем или удобнее передать через QR-код?** Откройте Proxy Workbench на компьютере, выберите **Интернет**, нажмите **У меня есть свой прокси**, вставьте строку и нажмите **Проверить и подключить**. Затем нажмите **Все способы и настройки**, **Подключить телефон, телевизор, приставку или роутер**, **iPhone и Apple TV** и **Через мой сервер**. Наведите камеру iPhone на код и следуйте подсказкам на экране.

Никому не показывайте свою ссылку: она открывает доступ к вашему серверу. Хостинг или продавец прокси видит, куда идёт трафик. Инструкции: [Подключить свой сервер](i-have-a-key.ru.md) · [Свой прокси](own-proxy.ru.md) · [Настроить свой сервер](own-server.ru.md).

<div class="iphone-fallback" hidden>
  <p class="iphone-fallback-label">Не сработало?</p>
  <div class="iphone-fallback-actions">
    <button type="button" class="station iphone-next">Попробовать следующий способ</button>
    <button type="button" class="station iphone-prev" hidden>Предыдущий способ</button>
    <a class="iphone-alt-link" href="it-does-not-work.ru.html" hidden>Открыть помощь</a>
  </div>
</div>
</section>

<section class="iphone-way" id="wifi" data-short="компьютер в том же Wi-Fi" markdown="1">
<i class="iphone-cable-in" data-cable="down 34" aria-hidden="true"></i>
<p class="iphone-way-badge"><i class="lamp is-on" aria-hidden="true"></i><span>Подходит вам лучше всего</span></p>

## Через компьютер в том же Wi-Fi (один QR-код)

Ставить на iPhone ничего не нужно. Компьютер остаётся включённым и раздаёт подключение для Safari и большинства приложений по домашнему Wi-Fi. Программы ещё нет? [Скачайте её для компьютера](https://proxyworkbench.com/download.ru.html).

Для настройки одним файлом откройте **iPhone и Apple TV → Домашний Wi-Fi** и [установите профиль Wi-Fi](phone-iphone.ru.md#2-без-приложений-через-этот-wi-fi). Если компьютер выключен, сайты в Safari по умолчанию ждут или показывают ошибку.

Ниже приведена ручная настройка с прямым выходом при сбое.

1. На компьютере откройте Proxy Workbench, выберите **Интернет**, нажмите **Подключить** и дождитесь надписи **Вы подключены**.
2. Нажмите **Все способы и настройки**, затем **Подключить телефон, телевизор, приставку или роутер**, **iPhone и Apple TV** и **Без приложений, через этот Wi-Fi**. Появится QR-код.
3. Наведите камеру iPhone на код и откройте страницу. На ней нажмите **Скопировать адрес**.
4. На iPhone откройте **Настройки → Wi-Fi** и нажмите «i» рядом со своей сетью.
5. В самом низу откройте **Настройка прокси**, выберите **Авто**, вставьте адрес в поле **URL** и нажмите **Сохранить**.
6. Вернитесь на страницу телефона и нажмите **Проверить**.

**Что важно знать:** звонки, игры, почта и часть мессенджеров идут мимо компьютера (для Telegram на той же странице есть своя кнопка). Одновременно работают до 8 устройств. Если компьютер выключен или полторы минуты без связи, iPhone без предупреждения вернётся к обычному интернету. **Когда закончите, переключите настройку прокси обратно в положение «Выкл.»**, иначе при выключенном компьютере сайты перестанут открываться.

<div class="caution" role="note"><p>Если компьютер подключён к бесплатным серверам, их держат незнакомые люди и им видно, какие сайты вы открываете. Не вводите через них пароли и не открывайте банк.</p></div>

Подробности: [Подключить iPhone: три способа](phone-iphone.ru.md#2-без-приложений-через-этот-wi-fi).

<div class="iphone-fallback" hidden>
  <p class="iphone-fallback-label">Не сработало?</p>
  <div class="iphone-fallback-actions">
    <button type="button" class="station iphone-next">Попробовать следующий способ</button>
    <button type="button" class="station iphone-prev" hidden>Предыдущий способ</button>
    <a class="iphone-alt-link" href="it-does-not-work.ru.html" hidden>Открыть помощь</a>
  </div>
</div>
</section>

<section class="iphone-way" id="home-gateway" data-short="домашний шлюз" markdown="1">
<i class="iphone-cable-in" data-cable="down 34" aria-hidden="true"></i>
<p class="iphone-way-badge"><i class="lamp is-on" aria-hidden="true"></i><span>Подходит вам лучше всего</span></p>

## Домашний шлюз (все приложения дома, без программ на iPhone)

Способ для компьютера с Linux, который работает дома постоянно и подключён к роутеру кабелем Ethernet (NAS, Raspberry Pi или мини-ПК с Docker; подробнее см. [требования](home-gateway.ru.md#подойдёт-ли-мне-этот-способ)). Wi-Fi на компьютере с Linux не подходит, а Docker на Windows и Mac не умеет выдавать контейнеру свой адрес в домашней сети. На iPhone ничего не ставится, а через шлюз идёт IPv4-трафик всех приложений, пока вы в домашнем Wi-Fi (отключите IPv6 в роутере, чтобы трафик не шёл мимо).

1. Скачайте [compose.gateway.yml](../../compose.gateway.yml) в папку на вашем компьютере с Linux.
2. Создайте рядом файл `.env` со значениями из вывода `ip route` (берите значения в одинарные кавычки):

   ```sh
   PW_NET_CARD='eth0'
   PW_NET_SUBNET='192.168.1.0/24'
   PW_NET_ROUTER='192.168.1.1'
   PW_NET_ADDRESS='192.168.1.250'
   PW_VPN_STRANGERS='yes'
   PROXY_WORKBENCH_LANG='ru'
   ```

   Строка `PROXY_WORKBENCH_LANG='ru'` включает русский язык для подсказок с шагами. Есть свой ключ или подписка? Впишите её в `PW_VPN_KEY='...'` и уберите `PW_VPN_STRANGERS`.
3. Запустите контейнер: `docker compose -f compose.gateway.yml up -d`.
4. Дождитесь, пока `docker compose -f compose.gateway.yml ps` покажет `healthy`.
5. Выведите точные адреса для iPhone:

   ```sh
   docker compose -f compose.gateway.yml exec vpn python -m proxy_workbench.vpn.container steps
   ```

   Если ваш роутер раздаёт IPv6, сначала отключите IPv6 в настройках роутера, иначе часть трафика пойдёт мимо VPN.

6. На iPhone откройте **Настройки → Wi-Fi** и нажмите «i» рядом с домашней сетью. Откройте **Настройка IP**, выберите **Вручную**, впишите **IP-адрес**, **Маску подсети** и **Маршрутизатор** (шлюз) из вывода команды выше и нажмите **Сохранить**. Затем откройте **Настройка DNS**, выберите **Вручную**, удалите старые записи, добавьте адрес **DNS** из вывода и нажмите **Сохранить**.

Когда уйдёте из дома или захотите вернуть обычный интернет, переключите **Настройка IP** и **Настройка DNS** обратно в **Автоматически**. Если ни один сервер VPN не отвечает, трафик по IPv4 останавливается и не идёт напрямую (при выключенном IPv6 в роутере напрямую не уходит ничего).

<div class="caution" role="note"><p>При <code>PW_VPN_STRANGERS='yes'</code> серверы принадлежат незнакомым людям, и им видно, какие сайты вы открываете (банки, платёжные сервисы, кабинеты продавцов и госсервисы из нашего списка идут напрямую, если не включено скрытие адреса). Не вводите через бесплатные серверы пароли и не открывайте банк.</p></div>

Подробности: [VPN на весь дом: приставка, телевизор, iPhone](home-gateway.ru.md).

<div class="iphone-fallback" hidden>
  <p class="iphone-fallback-label">Не сработало?</p>
  <div class="iphone-fallback-actions">
    <button type="button" class="station iphone-next">Попробовать следующий способ</button>
    <button type="button" class="station iphone-prev" hidden>Предыдущий способ</button>
    <a class="iphone-alt-link" href="it-does-not-work.ru.html" hidden>Открыть помощь</a>
  </div>
</div>
</section>
</div>
</div>

<section class="iphone-auto" id="turn-on-by-itself" markdown="1">

## Включать сам

Чтобы включать VPN одним нажатием, один раз подключитесь в sing-box или через свой IKEv2. Откройте **Команды**, нажмите **+**, найдите VPN и выберите подключение к сохранённому VPN. Добавьте команду на экран «Домой».

Для автозапуска откройте **Автоматизация → + → Приложение**, выберите программы, **Открывается** и **Немедленный запуск**. Укажите созданную команду. Если нужен VPN и в чужих сетях, [добавьте условие для Wi-Fi](iphone-auto-vpn.ru.md). Подключение может занять несколько секунд.

Если нужно отменить автозапуск, выключите правило в «Командах». Если VPN всё равно подключается сам, проверьте **Подключение по запросу** в настройках VPN.

</section>

Другие вопросы об iPhone: [все пять бесплатных приложений](iphone-apps.ru.md) · [старый iPhone (iOS 12–14)](iphone-old.ru.md) · [автозапуск в Wi-Fi и по приложению](iphone-auto-vpn.ru.md) · [исключить одну программу](iphone-exclude-app.ru.md) · [сломался после обновления iOS](iphone-after-update.ru.md) · [защищённый DNS и прокси в Wi-Fi](iphone-dns-proxy.ru.md).

Не получилось? Спросите ИИ или напишите проекту в [Telegram](https://t.me/david1799) или на [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
