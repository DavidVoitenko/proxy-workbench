---
layout: guide
lang: uk
title: "Ваш iPhone: один спосіб, який підійде"
description: "Дайте відповідь щонайбільше на три короткі запитання й отримайте один зрозумілий спосіб відкрити заблоковані сайти на iPhone або iPad з усіма кроками."
entrance: open
order: 2.5
styles:
  - iphone.css
scripts:
  - iphone.js
---

# Ваш iPhone: один спосіб, який підійде

[English](iphone.md)

Власного застосунку в App Store у нас немає. Додайте наш профіль у безплатний застосунок sing-box або скористайтеся вбудованим VPN. За чужі сервери ми не відповідаємо.

[sing-box · Профіль із перемикачами](iphone-auto-switch.uk.md) · [Без програм і App Store](iphone-built-in-vpn.uk.md) · [Додати Proxy Workbench на Початковий екран](iphone-home-screen.uk.md)

<div class="caution iphone-intro-caution" role="note"><p><strong>Про безкоштовні сервери:</strong> ними керують незнайомці, які бачать, які сайти ви відкриваєте. Не відкривайте банк і не вводьте паролі через безкоштовні сервери.</p></div>

<div class="iphone-stage" data-cable-home data-progress-tpl="Запитання {done} з {total}" data-done-label="Ваш спосіб готовий" data-next-tpl="Спробувати {way}" data-announce-tpl="Рекомендований спосіб: {way}" data-reset-announce="Відповіді скинуто. Почніть із першого запитання." markdown="1">
<section class="iphone-picker plate" aria-label="Виберіть спосіб для вашого iPhone" hidden markdown="0">
    <div class="iphone-bar">
      <div class="iphone-progress">
        <span class="iphone-dots" aria-hidden="true">
          <i class="lamp"></i>
          <i class="lamp"></i>
          <i class="lamp"></i>
        </span>
        <span class="iphone-progress-text">Запитання 1 з 2</span>
      </div>
      <button type="button" class="station iphone-reset" hidden>Почати спочатку</button>
    </div>

    <fieldset class="iphone-q" data-question="pc">
      <legend><i class="lamp" aria-hidden="true"></i><span>Чи є поруч комп’ютер?</span></legend>
      <div class="iphone-keys well">
        <button type="button" class="station" data-value="yes" aria-pressed="false">Так</button>
        <button type="button" class="station" data-value="no" aria-pressed="false">Ні</button>
      </div>
    </fieldset>

    <fieldset class="iphone-q" data-question="key" hidden>
      <legend><i class="lamp" aria-hidden="true"></i><span>Чи маєте ви власний ключ або сервер?</span></legend>
      <div class="iphone-keys well">
        <button type="button" class="station" data-value="yes" aria-pressed="false">Так</button>
        <button type="button" class="station" data-value="no" aria-pressed="false">Ні</button>
        <button type="button" class="station" data-value="idk" aria-pressed="false">Не знаю, що це</button>
      </div>
    </fieldset>

    <fieldset class="iphone-q" data-question="open" hidden>
      <legend><i class="lamp" aria-hidden="true"></i><span>Що ви хочете відкрити?</span></legend>
      <div class="iphone-keys well">
        <button type="button" class="station" data-value="browser" aria-pressed="false">Сайти в браузері</button>
        <button type="button" class="station" data-value="apps" aria-pressed="false">Усі застосунки</button>
      </div>
    </fieldset>

    <p class="iphone-prompt">Натисніть на відповідь вище, щоб побачити наступний крок.</p>
    <i class="iphone-cable-out" data-cable="down 34" aria-hidden="true"></i>
</section>

<span class="site-hidden iphone-live" role="status" aria-live="polite"></span>

<div class="iphone-ways" markdown="1">
<section class="iphone-way" id="hiddify" data-short="Hiddify із нашим списком" markdown="1">
<i class="iphone-cable-in" data-cable="down 34" aria-hidden="true"></i>
<p class="iphone-way-badge"><i class="lamp is-on" aria-hidden="true"></i><span>Найкращий варіант для вас</span></p>

## Hiddify із нашим списком в один дотик

Це працює для всіх застосунків на iPhone або iPad без комп’ютера. Ви встановлюєте один безкоштовний застосунок з App Store і додаєте наш відкритий список серверів (перевіряється кожні 3 години).

1. Установіть **Hiddify Proxy & VPN** з [App Store](https://apps.apple.com/app/id6596777532), розробник Holistic Resilience. Він безкоштовний і потребує iOS або iPadOS 15.5 чи новішої версії.
2. Відкрийте Hiddify. Під час першого запуску виберіть у пункті **Регіон** (Region) країну, у якій ви зараз перебуваєте, або **Інше** (Other), якщо її там немає, і натисніть **Почати** (Start).
3. На iPhone натисніть кнопку нижче, щоб додати наш повний список серверів в один дотик (або відкрийте [сторінку серверів](https://proxyworkbench.com/servers.uk.html) і натисніть **Hiddify** у рядку будь-якої країни, крім вашої). Дозвольте відкрити Hiddify.

   <p class="actions"><a class="button" href="hiddify://import/https://raw.githubusercontent.com/DavidVoitenko/proxy-workbench/servers/fresh.txt">Додати наш список у Hiddify</a></p>

4. Hiddify запитає **Додати профіль?** (Add profile?). Натисніть **OK** і зачекайте, доки список додасться.
5. Натисніть велику круглу кнопку **Торкніться, щоб підключитися** (Tap to connect). Hiddify сам вибере найшвидший сервер.
6. iPhone запитає про конфігурацію VPN: натисніть **Дозволити**, а потім введіть код-пароль iPhone. Це потрібно зробити лише один раз.
7. Дочекайтеся статусу **Підключено** (Connected) і відкрийте потрібний сайт або застосунок.

Якщо сайт усе одно не відкривається, Hiddify міг вибрати сервер у вашій країні: натисніть картку сервера під великою кнопкою й виберіть сервер в іншій країні.

Якщо посилання в один дотик нічого не робить, відкрийте [сторінку серверів](https://proxyworkbench.com/servers.uk.html), натисніть **Скопіювати посилання** (або утримуйте палець і скопіюйте посилання **дзеркало** поруч), потім у Hiddify натисніть **+** угорі праворуч і **Буфер обміну** (Clipboard). Щоб пізніше отримати свіжий список, натисніть кнопку з двома стрілками на картці профілю. Hiddify створюють інші люди, і цей проєкт не керує ним.

<div class="caution" role="note"><p>Цими безкоштовними серверами керують незнайомці, які бачать, які сайти ви відкриваєте. Не вводьте паролі й не відкривайте банк через них.</p></div>

Докладніше: [Безкоштовний VPN на iPhone без комп’ютера](iphone-without-computer.uk.md).

<div class="iphone-fallback" hidden>
  <p class="iphone-fallback-label">Не спрацювало?</p>
  <div class="iphone-fallback-actions">
    <button type="button" class="station iphone-next">Спробувати наступний спосіб</button>
    <button type="button" class="station iphone-prev" hidden>Попередній спосіб</button>
    <a class="iphone-alt-link" href="it-does-not-work.uk.html" hidden>Відкрити довідку</a>
  </div>
</div>
</section>

<section class="iphone-way" id="karing" data-short="Karing" markdown="1">
<i class="iphone-cable-in" data-cable="down 34" aria-hidden="true"></i>
<p class="iphone-way-badge"><i class="lamp is-on" aria-hidden="true"></i><span>Найкращий варіант для вас</span></p>

## Karing (другий застосунок, якщо Hiddify не працює)

Скористайтеся **Karing**, якщо Hiddify немає у вашому App Store, він не підключається або ви хочете налаштувати автоматизацію через «Швидкі команди» нижче. Karing безкоштовний (розробник Supernova Nebula LLC, iOS або iPadOS 15.0 чи новішої версії).

1. Установіть [Karing](https://apps.apple.com/app/id6472431552) з App Store.
2. Відкрийте [сторінку серверів](https://proxyworkbench.com/servers.uk.html) на iPhone і натисніть **Скопіювати посилання** у рядку потрібної країни (уникайте власної країни). Якщо GitHub не відкривається, утримуйте палець на посиланні **дзеркало** поруч і скопіюйте його.
3. Відкрийте Karing і натисніть **Прийняти та продовжити** (Accept & Continue). Виберіть мову й натисніть **Далі** (Next) угорі праворуч. У пункті **Країна або регіон** (Country Or Region) виберіть місце, де ви зараз перебуваєте. Натисніть **Далі**, а на останньому екрані **Готово** (Done), більше нічого не змінюючи. Меню додавання списку відкриється само.
4. Натисніть **Імпорт з буфера обміну** (Import From Clipboard) і дозвольте вставлення, якщо iPhone запитає.
5. На екрані **Додати посилання на профіль** (Add Profile Link) адреса вже вставлена. Якщо поле **Примітка** (Remark) порожнє, введіть туди будь-яку назву. Натисніть галочку угорі праворуч, дочекайтеся напису **Успішно додано** (Added successfully) і натисніть **Ок** (Ok).
6. Натисніть стрілку угорі ліворуч, щоб повернутися на головний екран, а потім круглу кнопку з червоним щитом унизу. Коли iPhone запитає про конфігурацію VPN, натисніть **Дозволити** і введіть код-пароль.
7. Коли щит стане зеленим, відкрийте потрібний сайт або застосунок.

Щоб вимкнути VPN, натисніть той самий щит. Karing сам оновлює список кожні 12 годин. Щоб оновити вручну, відкрийте **Мої профілі** (My Profiles) і натисніть хмарку зі стрілкою. Перевірте ім’я розробника в App Store (Supernova Nebula LLC), щоб не встановити платну підробку.

<div class="caution" role="note"><p>Цими безкоштовними серверами керують незнайомці, які бачать, які сайти ви відкриваєте. Не вводьте паролі й не відкривайте банк через них.</p></div>

Докладніше: [Безкоштовний VPN на iPhone без комп’ютера](iphone-without-computer.uk.md#якщо-hiddify-немає-у-вашому-app-store).

<div class="iphone-fallback" hidden>
  <p class="iphone-fallback-label">Не спрацювало?</p>
  <div class="iphone-fallback-actions">
    <button type="button" class="station iphone-next">Спробувати наступний спосіб</button>
    <button type="button" class="station iphone-prev" hidden>Попередній спосіб</button>
    <a class="iphone-alt-link" href="it-does-not-work.uk.html" hidden>Відкрити довідку</a>
  </div>
</div>
</section>

<section class="iphone-way" id="own-key" data-short="власний ключ" markdown="1">
<i class="iphone-cable-in" data-cable="down 34" aria-hidden="true"></i>
<p class="iphone-way-badge"><i class="lamp is-on" aria-hidden="true"></i><span>Найкращий варіант для вас</span></p>

## Власний ключ або сервер

Якщо у вас уже є посилання на сервер (`vless://`, `vmess://`, `ss://`, `trojan://`, `hysteria2://`, `tuic://`, `anytls://`, `wireguard://`) або підписка `https://`, додайте її прямо на iPhone. Це працює без комп’ютера й далі працює поза домом.

1. Скопіюйте весь рядок від першої літери до останньої.
2. Установіть **Hiddify Proxy & VPN** з [App Store](https://apps.apple.com/app/id6596777532) (розробник Holistic Resilience). Якщо його немає у вашому App Store, установіть [Karing](https://apps.apple.com/app/id6472431552) (розробник Supernova Nebula LLC).
3. У Hiddify натисніть **+** угорі праворуч і **Буфер обміну** (Clipboard) та дозвольте вставлення, якщо запитає. У Karing відкрийте **Мої профілі** (My Profiles) або меню додавання, натисніть **Імпорт з буфера обміну** (Import From Clipboard), введіть назву в **Примітка** (Remark), якщо поле порожнє, і натисніть галочку угорі праворуч.
4. Натисніть велику кнопку підключення (у Karing круглий щит). Коли iPhone запитає про конфігурацію VPN, натисніть **Дозволити** і введіть код-пароль.
5. Відкрийте потрібний сайт або застосунок.

**Маєте платний проксі з логіном і паролем або хочете, щоб комп’ютер підготував QR-код?** Відкрийте Proxy Workbench на комп’ютері, виберіть **Інтернет**, натисніть **Маю власний проксі**, вставте рядок і натисніть **Перевірити й підключити**. Потім натисніть **Усі способи й налаштування**, **Підключити телефон, телевізор, ігрову приставку чи маршрутизатор**, **iPhone і Apple TV** і **Через мій сервер**. Відскануйте код камерою iPhone і дотримуйтеся інструкцій на сторінці.

Тримайте посилання приватно: кожен, хто його має, може користуватися вашим сервером. Хостинг або продавець проксі бачить, куди йде трафік. Інструкції: [Підключити власний сервер](i-have-a-key.uk.md) · [Підключитися через власний проксі](own-proxy.uk.md) · [Налаштувати власний сервер](own-server.uk.md).

<div class="iphone-fallback" hidden>
  <p class="iphone-fallback-label">Не спрацювало?</p>
  <div class="iphone-fallback-actions">
    <button type="button" class="station iphone-next">Спробувати наступний спосіб</button>
    <button type="button" class="station iphone-prev" hidden>Попередній спосіб</button>
    <a class="iphone-alt-link" href="it-does-not-work.uk.html" hidden>Відкрити довідку</a>
  </div>
</div>
</section>

<section class="iphone-way" id="wifi" data-short="комп’ютер у тому самому Wi-Fi" markdown="1">
<i class="iphone-cable-in" data-cable="down 34" aria-hidden="true"></i>
<p class="iphone-way-badge"><i class="lamp is-on" aria-hidden="true"></i><span>Найкращий варіант для вас</span></p>

## Через комп’ютер у тому самому Wi-Fi (один QR-код)

Вам не потрібен жоден застосунок на iPhone. Комп’ютер залишається ввімкненим і ділиться своїм підключенням VPN із Safari та більшістю застосунків через домашній Wi-Fi. Ще немає Proxy Workbench? [Завантажте його для комп’ютера](https://proxyworkbench.com/download.uk.html).

1. На комп’ютері відкрийте Proxy Workbench, виберіть **Інтернет**, натисніть **Підключити** й дочекайтеся напису **Ви підключені**.
2. Натисніть **Усі способи й налаштування**, потім **Підключити телефон, телевізор, ігрову приставку чи маршрутизатор**, **iPhone і Apple TV** і **Без застосунків, через цей Wi-Fi**. З’явиться QR-код.
3. Наведіть камеру iPhone на код і відкрийте сторінку. На ній натисніть **Скопіювати адресу**.
4. На iPhone відкрийте **Параметри → Wi-Fi** і натисніть «i» біля своєї мережі.
5. У самому низу відкрийте **Налаштувати проксі**, виберіть **Автоматично**, вставте адресу в поле **URL** і натисніть **Зберегти**.
6. Поверніться на сторінку на телефоні й натисніть **Перевірити**.

**Корисно знати:** дзвінки, ігри, пошта й деякі месенджери йдуть повз комп’ютер (для Telegram на тій самій сторінці є окрема кнопка). Одночасно можуть підключитися до 8 пристроїв. Якщо комп’ютер вимкнеться або втратить з’єднання приблизно на півтори хвилини, iPhone непомітно повернеться до прямого інтернету. **Коли закінчите, перемкніть «Налаштувати проксі» назад на «Вимкнено»**, щоб сайти не зависали, поки комп’ютер вимкнений.

<div class="caution" role="note"><p>Якщо комп’ютер використовує безкоштовні сервери, ними керують незнайомці, які бачать, які сайти ви відкриваєте. Не вводьте паролі й не відкривайте банк через них.</p></div>

Докладніше: [Підключення iPhone: три способи](phone-iphone.uk.md#2-без-програм-через-цю-мережу-wi-fi).

<div class="iphone-fallback" hidden>
  <p class="iphone-fallback-label">Не спрацювало?</p>
  <div class="iphone-fallback-actions">
    <button type="button" class="station iphone-next">Спробувати наступний спосіб</button>
    <button type="button" class="station iphone-prev" hidden>Попередній спосіб</button>
    <a class="iphone-alt-link" href="it-does-not-work.uk.html" hidden>Відкрити довідку</a>
  </div>
</div>
</section>

<section class="iphone-way" id="home-gateway" data-short="домашній шлюз" markdown="1">
<i class="iphone-cable-in" data-cable="down 34" aria-hidden="true"></i>
<p class="iphone-way-badge"><i class="lamp is-on" aria-hidden="true"></i><span>Найкращий варіант для вас</span></p>

## Домашній шлюз (усі застосунки, без застосунку на iPhone)

Це варіант для комп’ютера з Linux, який постійно працює вдома й підключений до маршрутизатора кабелем Ethernet (NAS, Raspberry Pi або мінікомп’ютер із Docker; дивіться [вимоги](home-gateway.uk.md#чи-підійде-мені-цей-спосіб)). Wi-Fi на комп’ютері з Linux не підходить, а Docker на Windows і Mac не може надати контейнеру власну адресу в домашній мережі. На iPhone нічого не встановлюється, і весь трафік IPv4 кожного застосунку йде через шлюз, поки ви в домашньому Wi-Fi (вимкніть IPv6 у маршрутизаторі, щоб трафік не оминав шлюз).

1. Завантажте [compose.gateway.yml](../../compose.gateway.yml) у папку на вашому комп’ютері з Linux.
2. Створіть поруч файл `.env`, використавши значення з `ip route` (пишіть значення в одинарних лапках):

   ```sh
   PW_NET_CARD='eth0'
   PW_NET_SUBNET='192.168.1.0/24'
   PW_NET_ROUTER='192.168.1.1'
   PW_NET_ADDRESS='192.168.1.250'
   PW_VPN_STRANGERS='yes'
   ```

   Маєте власний ключ або підписку? Вкажіть їх у `PW_VPN_KEY='...'` і видаліть `PW_VPN_STRANGERS`.
3. Запустіть контейнер: `docker compose -f compose.gateway.yml up -d`.
4. Дочекайтеся, поки `docker compose -f compose.gateway.yml ps` покаже `healthy`.
5. Виведіть точні значення для вашого iPhone:

   ```sh
   docker compose -f compose.gateway.yml exec vpn python -m proxy_workbench.vpn.container steps
   ```

   Якщо ваш маршрутизатор роздає IPv6, спершу вимкніть IPv6 у налаштуваннях маршрутизатора, інакше частина трафіку піде повз VPN.

6. На iPhone відкрийте **Параметри → Wi-Fi** і натисніть «i» біля домашньої мережі. Відкрийте **Налаштувати IP**, виберіть **Вручну**, введіть **IP-адреса**, **Маска підмережі** і **Маршрутизатор** із виводу вище та натисніть **Зберегти**. Потім відкрийте **Налаштувати DNS**, виберіть **Вручну**, видаліть старі записи DNS, додайте адресу **DNS** із виводу й натисніть **Зберегти**.

Коли виходите з дому або хочете повернути звичайний інтернет, перемкніть **Налаштувати IP** і **Налаштувати DNS** назад на **Автоматично**. Якщо жоден сервер VPN не відповідає, трафік IPv4 зупиняється, а не йде напряму (із вимкненим IPv6 у маршрутизаторі напряму не виходить нічого).

<div class="caution" role="note"><p>Із <code>PW_VPN_STRANGERS='yes'</code> серверами керують незнайомці, які бачать, які сайти ви відкриваєте (банки, платіжні сервіси, кабінети продавців і держсервіси з нашого списку йдуть напряму, якщо не ввімкнено приховування адреси). Не вводьте паролі й не відкривайте банк через безкоштовні сервери.</p></div>

Докладніше: [VPN на весь дім: приставка, телевізор, iPhone](home-gateway.uk.md).

<div class="iphone-fallback" hidden>
  <p class="iphone-fallback-label">Не спрацювало?</p>
  <div class="iphone-fallback-actions">
    <button type="button" class="station iphone-next">Спробувати наступний спосіб</button>
    <button type="button" class="station iphone-prev" hidden>Попередній спосіб</button>
    <a class="iphone-alt-link" href="it-does-not-work.uk.html" hidden>Відкрити довідку</a>
  </div>
</div>
</section>
</div>
</div>

<section class="iphone-auto" id="turn-on-by-itself" markdown="1">

## Автоматичне ввімкнення

Можна налаштувати iPhone так, щоб VPN запускався під час відкриття вибраного застосунку за допомогою застосунку **Швидкі команди** від Apple і **Karing**. Спершу хоча б раз підключіться в Karing вручну, щоб iOS зберегла конфігурацію VPN.

1. Відкрийте застосунок **Швидкі команди** на iPhone і перейдіть на вкладку **Автоматизація** внизу.
2. Натисніть **+**, щоб створити нову автоматизацію, а потім виберіть **Програма**.
3. Виберіть потрібний застосунок, залиште позначку **Відкривається**, виберіть **Запускати негайно** й натисніть **Далі**.
4. Натисніть **Нова пуста автоматизація**, знайдіть **Karing**, додайте його дію перемикання VPN і ввімкніть перемикач **ON**.
5. Натисніть **Готово**. Тепер відкриття цього застосунку проситиме Karing підключитися. Щоб вимикати VPN при виході із застосунку, створіть другу автоматизацію з пунктом **Закривається** і тим самим перемикачем у вимкненому положенні.

**Тримати підключення постійно (Connect On Demand):** Karing також підтримує **Connect On Demand** в iOS. Відкрийте **Параметри → VPN**, натисніть «i» біля **Karing** і ввімкніть **Connect On Demand** (або **Always keep connected** усередині Karing).

**Про Hiddify:** Hiddify не має дії для «Швидких команд» в iOS, щоб запускати VPN при відкритті застосунку, оскільки його тунель iOS стартує лише зсередини застосунку (у налаштуваннях є лише **Always-on VPN** для повторного підключення після обриву). Якщо хочете, щоб VPN запускався під час відкриття певного застосунку, користуйтеся **Karing**. Зверніть увагу, що на деяких версіях iOS перемикач Karing у «Швидких командах» може не оновлювати стан: тоді ввімкніть щит усередині Karing.

</section>

Більше інструкцій для iPhone: [усі п’ять безкоштовних застосунків](iphone-apps.uk.md) · [старіший iPhone (iOS 12–14)](iphone-old.uk.md) · [автозапуск у Wi-Fi або для застосунку](iphone-auto-vpn.uk.md) · [обійти VPN для одного застосунку](iphone-exclude-app.uk.md) · [зламалося після оновлення iOS](iphone-after-update.uk.md) · [зашифрований DNS і проксі Wi-Fi](iphone-dns-proxy.uk.md).

Щось не працює? Запитайте ШІ або напишіть проєкту в [Telegram](https://t.me/david1799) чи на [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
