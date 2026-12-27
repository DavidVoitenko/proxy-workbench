---
layout: guide
lang: kk
title: "iPhone: өзіңізге сай бір жол"
description: "Ең көбі үш қысқа сұраққа жауап беріп, iPhone не iPad-та бұғатталған сайттарды ашудың нақты қадамдары бар бір жолын алыңыз."
entrance: open
order: 2.5
styles:
  - iphone.css
scripts:
  - iphone.js
---

# iPhone: өзіңізге сай бір жол

[English](iphone.md)

App Store дүкенінде өз қолданбамыз жоқ. Тегін sing-box қолданбасына біздің профильді қосыңыз немесе құрылғының кіріктірілген VPN қызметін пайдаланыңыз. Өзге адамдардың серверлеріне біз жауап бермейміз.

[sing-box · Баптаулары бар профиль](iphone-auto-switch.kk.md) · [Қолданбасыз және App Store дүкенінсіз](iphone-built-in-vpn.kk.md) · [Proxy Workbench белгішесін басты экранға қосу](iphone-home-screen.kk.md)

<div class="caution iphone-intro-caution" role="note"><p><strong>Тегін серверлер туралы:</strong> оларды бейтаныс адамдар ұстайды және қай сайттарды ашқаныңызды көреді. Тегін серверлер арқылы банкті ашпаңыз, құпиясөз де енгізбеңіз.</p></div>

<div class="iphone-stage" data-cable-home data-progress-tpl="{total} сұрақтың {done}-і" data-done-label="Сіздің жолыңыз дайын" data-next-tpl="Байқап көру: {way}" data-announce-tpl="Ұсынылған жол: {way}" data-reset-announce="Жауаптар тазартылды. Бірінші сұрақтан бастаңыз." markdown="1">
<section class="iphone-picker plate" aria-label="iPhone үшін жолды таңдаңыз" hidden markdown="0">
    <div class="iphone-bar">
      <div class="iphone-progress">
        <span class="iphone-dots" aria-hidden="true">
          <i class="lamp"></i>
          <i class="lamp"></i>
          <i class="lamp"></i>
        </span>
        <span class="iphone-progress-text">2 сұрақтың 1-і</span>
      </div>
      <button type="button" class="station iphone-reset" hidden>Қайта бастау</button>
    </div>

    <fieldset class="iphone-q" data-question="pc">
      <legend><i class="lamp" aria-hidden="true"></i><span>Қасыңызда компьютер бар ма?</span></legend>
      <div class="iphone-keys well">
        <button type="button" class="station" data-value="yes" aria-pressed="false">Иә</button>
        <button type="button" class="station" data-value="no" aria-pressed="false">Жоқ</button>
      </div>
    </fieldset>

    <fieldset class="iphone-q" data-question="key" hidden>
      <legend><i class="lamp" aria-hidden="true"></i><span>Өзіңіздің кілтіңіз немесе серверіңіз бар ма?</span></legend>
      <div class="iphone-keys well">
        <button type="button" class="station" data-value="yes" aria-pressed="false">Иә</button>
        <button type="button" class="station" data-value="no" aria-pressed="false">Жоқ</button>
        <button type="button" class="station" data-value="idk" aria-pressed="false">Оның не екенін білмеймін</button>
      </div>
    </fieldset>

    <fieldset class="iphone-q" data-question="open" hidden>
      <legend><i class="lamp" aria-hidden="true"></i><span>Нені ашқыңыз келеді?</span></legend>
      <div class="iphone-keys well">
        <button type="button" class="station" data-value="browser" aria-pressed="false">Шолғыштағы сайттар</button>
        <button type="button" class="station" data-value="apps" aria-pressed="false">Барлық қолданбалар</button>
      </div>
    </fieldset>

    <p class="iphone-prompt">Келесі қадамды көру үшін жоғарыдағы жауапты түртіңіз.</p>
    <i class="iphone-cable-out" data-cable="down 34" aria-hidden="true"></i>
</section>

<span class="site-hidden iphone-live" role="status" aria-live="polite"></span>

<div class="iphone-ways" markdown="1">
<section class="iphone-way" id="hiddify" data-short="Біздің тізімі бар Hiddify" markdown="1">
<i class="iphone-cable-in" data-cable="down 34" aria-hidden="true"></i>
<p class="iphone-way-badge"><i class="lamp is-on" aria-hidden="true"></i><span>Сізге ең қолайлысы</span></p>

## Біздің тізіммен бір түртуде Hiddify

Бұл iPhone не iPad-тағы барлық қолданбалар үшін жұмыс істейді, компьютер керек емес. App Store-дан бір тегін қолданба орнатып, ашық серверлер тізімімізді қосасыз (ол әр 3 сағат сайын тексеріледі).

1. [App Store](https://apps.apple.com/app/id6596777532) дүкенінен **Hiddify Proxy & VPN** қолданбасын орнатыңыз, әзірлеушісі Holistic Resilience. Ол тегін және оған iOS не iPadOS 15.5 немесе одан жаңа нұсқасы керек.
2. Hiddify қолданбасын ашыңыз. Бірінші рет қосқанда **Аймақ** (Region) бөлімінен қазір тұрған еліңізді, ол жоқ болса **Басқа** (Other) нұсқасын таңдап, **Бастау** (Start) түймесін түртіңіз.
3. iPhone-да біздің толық серверлер тізімін қосу үшін төмендегі түймені түртіңіз (немесе [серверлер бетін](https://proxyworkbench.com/servers.kk.html) ашып, өз еліңізден басқа кез келген елдің жолындағы **Hiddify** түймесін түртіңіз). Hiddify-ды ашуға рұқсат етіңіз.

   <p class="actions"><a class="button" href="hiddify://import/https://raw.githubusercontent.com/DavidVoitenko/proxy-workbench/servers/fresh.txt">Біздің тізімді Hiddify-ға қосу</a></p>

4. Hiddify **Профиль қосылсын ба?** (Add profile?) деп сұрайды. **Жарайды** (OK) түймесін түртіп, тізім қосылғанша күтіңіз.
5. Үлкен дөңгелек **Қосылу үшін түртіңіз** (Tap to connect) түймесін түртіңіз. Hiddify ең жылдам серверді өзі таңдайды.
6. iPhone VPN конфигурациясы туралы сұрайды: **Allow** (Рұқсат ету) түймесін түртіп, iPhone құпиякодын енгізіңіз. Мұны бір рет қана істейсіз.
7. **Қосылды** (Connected) жазуын күтіп, керек сайтты не қолданбаны ашыңыз.

Сайт бәрібір ашылмаса, Hiddify өз еліңіздегі серверді таңдап қойған болуы мүмкін: үлкен түйменің астындағы сервер карточкасын түртіп, басқа елдегі серверді таңдаңыз.

Бір түрту сілтемесі ештеңе істемесе, [серверлер бетін](https://proxyworkbench.com/servers.kk.html) ашып, **Сілтемені көшіру** түймесін түртіңіз (немесе жанындағы **айна** сілтемесін басып тұрып көшіріңіз), содан кейін Hiddify-да оң жақ жоғарыдағы **+** белгісін және **Алмасу буфері** (Clipboard) түймесін түртіңіз. Тізімді кейін жаңарту үшін профиль карточкасындағы екі көрсеткісі бар түймені түртіңіз. Hiddify-ды басқа адамдар жасайды, бұл жоба оны бақыламайды.

<div class="caution" role="note"><p>Бұл тегін серверлерді бейтаныс адамдар ұстайды және қай сайттарды ашқаныңызды көреді. Олар арқылы құпиясөз енгізбеңіз және банкті ашпаңыз.</p></div>

Толығырақ: [Компьютерсіз iPhone-дағы тегін VPN](iphone-without-computer.kk.md).

<div class="iphone-fallback" hidden>
  <p class="iphone-fallback-label">Істемеді ме?</p>
  <div class="iphone-fallback-actions">
    <button type="button" class="station iphone-next">Келесі жолды байқап көру</button>
    <button type="button" class="station iphone-prev" hidden>Алдыңғы жол</button>
    <a class="iphone-alt-link" href="it-does-not-work.kk.html" hidden>Көмек нұсқаулығын ашу</a>
  </div>
</div>
</section>

<section class="iphone-way" id="karing" data-short="Karing" markdown="1">
<i class="iphone-cable-in" data-cable="down 34" aria-hidden="true"></i>
<p class="iphone-way-badge"><i class="lamp is-on" aria-hidden="true"></i><span>Сізге ең қолайлысы</span></p>

## Karing (Hiddify істемесе, екінші қолданба)

App Store дүкеніңізде Hiddify жоқ болса, қосылмаса немесе төмендегі iPhone Shortcuts автоматты іске қосуы керек болса, **Karing** қолданбасын қолданыңыз. Karing тегін (әзірлеушісі Supernova Nebula LLC, iOS не iPadOS 15.0 немесе одан жаңа нұсқасы).

1. App Store дүкенінен [Karing](https://apps.apple.com/app/id6472431552) қолданбасын орнатыңыз.
2. iPhone-да [серверлер бетін](https://proxyworkbench.com/servers.kk.html) ашып, керек елдің жолындағы **Сілтемені көшіру** түймесін түртіңіз (өз еліңізді алмаңыз). GitHub ашылмаса, жанындағы **айна** сілтемесін саусағыңызбен басып тұрып көшіріңіз.
3. Karing қолданбасын ашып, **Accept & Continue** түймесін түртіңіз. Тіліңізді таңдап, оң жақ жоғарыдағы **Next** түймесін түртіңіз. **Country Or Region** тізімінен қазір тұрған жеріңізді таңдаңыз. Басқа ештеңені өзгертпей **Next**, соңғы экранда **Done** түймесін түртіңіз. Тізім қосу мәзірі өзі ашылады.
4. **Import From Clipboard** түймесін түртіп, iPhone сұраса, қоюға рұқсат етіңіз.
5. **Add Profile Link** экранында мекенжай жазылып тұрады. **Remark** өрісі бос болса, кез келген атау жазыңыз. Оң жақ жоғарыдағы құсбелгіні түртіп, **Added successfully** жазуын күтіңіз де, **Ok** түймесін түртіңіз.
6. Басты экранға оралу үшін сол жақ жоғарыдағы көрсеткіні түртіп, төмендегі қызыл қалқаны бар дөңгелек түймені басыңыз. iPhone VPN конфигурациясы туралы сұрағанда **Allow** (Рұқсат ету) түймесін түртіп, құпиякодыңызды енгізіңіз.
7. Қалқан жасыл болғанда, керек сайтты не қолданбаны ашыңыз.

VPN-ді өшіру үшін сол қалқанды қайта түртіңіз. Karing тізімді әр 12 сағат сайын өзі жаңартады. Қолмен жаңарту үшін **My Profiles** бөлімін ашып, көрсеткісі бар бұлтты түртіңіз. Ақылы жалған қолданбаны орнатып алмау үшін App Store-дағы әзірлеуші атын тексеріңіз (Supernova Nebula LLC).

<div class="caution" role="note"><p>Бұл тегін серверлерді бейтаныс адамдар ұстайды және қай сайттарды ашқаныңызды көреді. Олар арқылы құпиясөз енгізбеңіз және банкті ашпаңыз.</p></div>

Толығырақ: [Компьютерсіз iPhone-дағы тегін VPN](iphone-without-computer.kk.md#hiddify-сіздің-app-store-дүкеніңізде-болмаса).

<div class="iphone-fallback" hidden>
  <p class="iphone-fallback-label">Істемеді ме?</p>
  <div class="iphone-fallback-actions">
    <button type="button" class="station iphone-next">Келесі жолды байқап көру</button>
    <button type="button" class="station iphone-prev" hidden>Алдыңғы жол</button>
    <a class="iphone-alt-link" href="it-does-not-work.kk.html" hidden>Көмек нұсқаулығын ашу</a>
  </div>
</div>
</section>

<section class="iphone-way" id="own-key" data-short="өз кілтіңіз" markdown="1">
<i class="iphone-cable-in" data-cable="down 34" aria-hidden="true"></i>
<p class="iphone-way-badge"><i class="lamp is-on" aria-hidden="true"></i><span>Сізге ең қолайлысы</span></p>

## Өз кілтіңіз немесе серверіңіз

Сервер сілтемеңіз (`vless://`, `vmess://`, `ss://`, `trojan://`, `hysteria2://`, `tuic://`, `anytls://`, `wireguard://`) немесе `https://` жазылымыңыз болса, оны тікелей iPhone-ға қосыңыз. Бұл компьютерсіз жұмыс істейді және үйден шыққанда да істей береді.

1. Бүкіл жолды бірінші әрпінен соңғысына дейін көшіріңіз.
2. [App Store](https://apps.apple.com/app/id6596777532) дүкенінен **Hiddify Proxy & VPN** қолданбасын орнатыңыз (әзірлеушісі Holistic Resilience). Ол App Store дүкеніңізде болмаса, [Karing](https://apps.apple.com/app/id6472431552) қолданбасын орнатыңыз (әзірлеушісі Supernova Nebula LLC).
3. Hiddify-да оң жақ жоғарыдағы **+** белгісін және **Алмасу буфері** (Clipboard) түймесін түртіңіз (сұраса, қоюға рұқсат етіңіз). Karing-те **My Profiles** (немесе қосу мәзірін) ашып, **Import From Clipboard** түймесін түртіңіз, **Remark** бос болса атау жазыңыз да, оң жақ жоғарыдағы құсбелгіні түртіңіз.
4. Үлкен қосылу түймесін (Karing-те дөңгелек қалқанды) түртіңіз. iPhone VPN конфигурациясы туралы сұрағанда **Allow** (Рұқсат ету) түймесін түртіп, құпиякодыңызды енгізіңіз.
5. Керек сайтты не қолданбаны ашыңыз.

**Логині мен құпиясөзі бар ақылы проксиіңіз бар ма, әлде QR-кодты компьютер дайындағанын қалайсыз ба?** Компьютерде Proxy Workbench қолданбасын ашып, **Internet** (Интернет) бөлімін таңдаңыз, **I have my own proxy** (Менің өз проксиім бар) түймесін басып, жолды қойыңыз да, **Check and connect** (Тексеру және қосылу) түймесін басыңыз. Одан кейін **All ways and settings** (Барлық жолдар мен баптаулар), **Connect a phone, a TV, a console or a router** (Телефон, теледидар, приставка не роутер қосу), **iPhone және Apple TV** және **With my server** (Менің серверіммен) түймелерін басыңыз. iPhone камерасын кодқа бағыттап, беттегі нұсқауларды орындаңыз.

Сілтемеңізді ешкімге көрсетпеңіз: ол кімде болса, серверіңізді қолдана алады. Хостинг компаниясы немесе прокси сатушысы трафиктің қайда кететінін көреді. Нұсқаулықтар: [Өз серверіңізді қосу](i-have-a-key.kk.md) · [Өз проксиім арқылы қосылу](own-proxy.kk.md) · [Өз серверіңізді баптау](own-server.kk.md).

<div class="iphone-fallback" hidden>
  <p class="iphone-fallback-label">Істемеді ме?</p>
  <div class="iphone-fallback-actions">
    <button type="button" class="station iphone-next">Келесі жолды байқап көру</button>
    <button type="button" class="station iphone-prev" hidden>Алдыңғы жол</button>
    <a class="iphone-alt-link" href="it-does-not-work.kk.html" hidden>Көмек нұсқаулығын ашу</a>
  </div>
</div>
</section>

<section class="iphone-way" id="wifi" data-short="сол Wi-Fi-дағы компьютер" markdown="1">
<i class="iphone-cable-in" data-cable="down 34" aria-hidden="true"></i>
<p class="iphone-way-badge"><i class="lamp is-on" aria-hidden="true"></i><span>Сізге ең қолайлысы</span></p>

## Сол Wi-Fi-дағы компьютер арқылы (бір QR-код)

iPhone-ға ешқандай қолданба орнату керек емес. Компьютеріңіз қосулы тұрады да, үй Wi-Fi-ы арқылы VPN қосылымын Safari мен көптеген қолданбалармен бөліседі. Proxy Workbench әлі жоқ па? [Компьютерге жүктеп алыңыз](https://proxyworkbench.com/download.kk.html).

1. Компьютерде Proxy Workbench қолданбасын ашып, **Internet** (Интернет) бөлімін таңдаңыз, **Connect** (Қосылу) түймесін басып, **You are connected** (Қосылдыңыз) жазуын күтіңіз.
2. **All ways and settings** (Барлық жолдар мен баптаулар), содан кейін **Connect a phone, a TV, a console or a router** (Телефон, теледидар, приставка не роутер қосу), **iPhone және Apple TV** және **Without apps, over this Wi-Fi** (Қолданбасыз, осы Wi-Fi арқылы) түймелерін басыңыз. QR-код шығады.
3. iPhone камерасын кодқа бағыттап, бетті ашыңыз. Сол бетте **Copy the address** (Мекенжайды көшіру) түймесін түртіңіз.
4. iPhone-да **Settings → Wi-Fi** бөлімін ашып, желіңіздің жанындағы «i» белгісін түртіңіз.
5. Ең төменнен **Configure Proxy** бөлімін ашып, **Automatic** нұсқасын таңдаңыз, мекенжайды **URL** өрісіне қойыңыз да, **Save** түймесін түртіңіз.
6. Телефондағы бетке оралып, **Check** (Тексеру) түймесін түртіңіз.

**Білген жөн:** қоңыраулар, ойындар, пошта және кей мессенджерлер компьютерден тыс өтеді (Telegram үшін сол бетте өз түймесі бар). Бірден 8 құрылғыға дейін қосыла алады. Компьютер өшсе немесе шамамен бір жарым минут байланыссыз қалса, iPhone үнсіз кәдімгі интернетке ауысады. **Ісіңіз біткенде Configure Proxy күйін қайта Off етіп қойыңыз**, сонда компьютер өшіп тұрғанда сайттар қатып қалмайды.

<div class="caution" role="note"><p>Компьютер тегін серверлерді қолданса, оларды бейтаныс адамдар ұстайды және қай сайттарды ашқаныңызды көреді. Олар арқылы құпиясөз енгізбеңіз және банкті ашпаңыз.</p></div>

Толығырақ: [iPhone-ды қосу: үш жол](phone-iphone.kk.md#2-осы-wi-fi-арқылы-қолданбасыз).

<div class="iphone-fallback" hidden>
  <p class="iphone-fallback-label">Істемеді ме?</p>
  <div class="iphone-fallback-actions">
    <button type="button" class="station iphone-next">Келесі жолды байқап көру</button>
    <button type="button" class="station iphone-prev" hidden>Алдыңғы жол</button>
    <a class="iphone-alt-link" href="it-does-not-work.kk.html" hidden>Көмек нұсқаулығын ашу</a>
  </div>
</div>
</section>

<section class="iphone-way" id="home-gateway" data-short="үй шлюзі" markdown="1">
<i class="iphone-cable-in" data-cable="down 34" aria-hidden="true"></i>
<p class="iphone-way-badge"><i class="lamp is-on" aria-hidden="true"></i><span>Сізге ең қолайлысы</span></p>

## Үй шлюзі (барлық қолданба, iPhone-ға қолданбасыз)

Бұл үйде үнемі қосулы тұратын әрі роутерге Ethernet кабелімен қосылған Linux компьютеріне арналған (NAS, Raspberry Pi немесе Docker орнатылған мини-компьютер; [талаптарды](home-gateway.kk.md#маған-сәйкес-келе-ме) қараңыз). Linux компьютеріндегі Wi-Fi жарамайды, ал Windows пен Mac-тағы Docker контейнерге үй желісіндегі өз мекенжайын бере алмайды. iPhone-ға ештеңе орнатылмайды, үй Wi-Fi-ында отырғанда барлық қолданбаның IPv4 трафигі шлюз арқылы өтеді (трафик айналып кетпеуі үшін роутерде IPv6-ны өшіріп қойыңыз).

1. Linux компьютеріңіздегі бір қалтаға [compose.gateway.yml](../../compose.gateway.yml) файлын жүктеп алыңыз.
2. Жанына `ip route` нәтижесіндегі мәндермен `.env` файлын жасаңыз (мәндерді дара тырнақша ішіне жазыңыз):

   ```sh
   PW_NET_CARD='eth0'
   PW_NET_SUBNET='192.168.1.0/24'
   PW_NET_ROUTER='192.168.1.1'
   PW_NET_ADDRESS='192.168.1.250'
   PW_VPN_STRANGERS='yes'
   ```

   Өз кілтіңіз немесе жазылымыңыз бар ма? Оны `PW_VPN_KEY='...'` жолына жазып, `PW_VPN_STRANGERS` жолын алып тастаңыз.
3. Контейнерді іске қосыңыз: `docker compose -f compose.gateway.yml up -d`.
4. `docker compose -f compose.gateway.yml ps` командасы `healthy` дегенді көрсеткенше күтіңіз.
5. iPhone-ға керек нақты сандарды шығарып алыңыз:

   ```sh
   docker compose -f compose.gateway.yml exec vpn python -m proxy_workbench.vpn.container steps
   ```

   Роутеріңіз IPv6 беріп тұрса, алдымен роутер баптауларынан IPv6-ны өшіріңіз, әйтпесе трафиктің бір бөлігі VPN-нен тыс өтеді.

6. iPhone-да **Settings → Wi-Fi** бөлімін ашып, үй желіңіздің жанындағы «i» белгісін түртіңіз. **Configure IP** бөлімін ашып, **Manual** таңдаңыз, жоғарыдағы нәтижеден **IP Address**, **Subnet Mask** және **Router** мәндерін енгізіп, **Save** түймесін түртіңіз. Содан кейін **Configure DNS** бөлімін ашып, **Manual** таңдаңыз, ескі DNS жазбаларын өшіріп, нәтижедегі **DNS** мекенжайын қосыңыз да, **Save** түймесін түртіңіз.

Үйден шыққанда немесе кәдімгі интернетті қайтарғыңыз келгенде **Configure IP** мен **Configure DNS** баптауларын қайта **Automatic** етіп ауыстырыңыз. Бірде-бір VPN сервері жауап бермесе, IPv4 трафигі тікелей шығудың орнына тоқтайды (роутерде IPv6 өшірілсе, ештеңе де тікелей кетпейді).

<div class="caution" role="note"><p><code>PW_VPN_STRANGERS='yes'</code> болғанда серверлерді бейтаныс адамдар ұстайды және қай сайттарды ашқаныңызды көреді (мекенжайды жасыру қосулы болмаса, тізіміміздегі банктер, төлем сервистері, сатушы кабинеттері мен мемлекеттік қызметтер тікелей өтеді). Тегін серверлер арқылы құпиясөз енгізбеңіз және банкті ашпаңыз.</p></div>

Толығырақ: [Бүкіл үйге VPN: приставка, теледидар, iPhone](home-gateway.kk.md).

<div class="iphone-fallback" hidden>
  <p class="iphone-fallback-label">Істемеді ме?</p>
  <div class="iphone-fallback-actions">
    <button type="button" class="station iphone-next">Келесі жолды байқап көру</button>
    <button type="button" class="station iphone-prev" hidden>Алдыңғы жол</button>
    <a class="iphone-alt-link" href="it-does-not-work.kk.html" hidden>Көмек нұсқаулығын ашу</a>
  </div>
</div>
</section>
</div>
</div>

<section class="iphone-auto" id="turn-on-by-itself" markdown="1">

## Өздігінен қосылу

Apple-дың **Shortcuts** қолданбасы мен **Karing** арқылы таңдаған қолданбаны ашқанда iPhone VPN-ді өзі қоса алады. iOS VPN конфигурациясын сақтауы үшін алдымен Karing ішінде бір рет қолмен қосылыңыз.

1. iPhone-да **Shortcuts** қолданбасын ашып, төмендегі **Automation** қойындысына өтіңіз.
2. Жаңа автоматтандыру жасау үшін **+** белгісін түртіп, **App** таңдаңыз.
3. Керек қолданбаны белгілеп, **Is Opened** күйін қалдырыңыз, **Run Immediately** таңдап, **Next** түймесін түртіңіз.
4. **New Blank Automation** түймесін түртіп, **Karing** деп іздеңіз, оның VPN ауыстырып-қосқыш әрекетін қосып, **ON** қосқышын қосулы күйге қойыңыз.
5. **Done** түймесін түртіңіз. Енді сол қолданбаны ашқанда Karing қосылуды сұрайды. Қолданбадан шыққанда VPN өшуі үшін **Is Closed** күйімен және сол қосқыш өшірулі етіп екінші автоматтандыру жасаңыз.

**Үнемі қосулы ұстау (Connect On Demand):** Karing iOS-тағы **Connect On Demand** функциясын да қолдайды. **Settings → VPN** бөлімін ашып, **Karing** жанындағы «i» белгісін түртіп, **Connect On Demand** (немесе Karing ішінде **Always keep connected**) опциясын қосыңыз.

**Hiddify туралы:** Hiddify-да қолданба ашылғанда VPN-ді қосатын iOS Shortcuts әрекеті жоқ, себебі оның iOS туннелі қолданбаның ішінен ғана іске қосылады (баптауларында үзілгеннен кейін қайта қосатын **Always-on VPN** ғана бар). Белгілі бір қолданбаны ашқанда VPN өзі қосылғанын қаласаңыз, **Karing** қолданыңыз. Кейбір iOS нұсқаларында Karing-тің Shortcuts қосқышы күйді ауыстырмауы мүмкін: онда Karing ішіндегі қалқанды қолмен қосыңыз.

</section>

Басқа iPhone нұсқаулықтары: [барлық бес тегін қолданба](iphone-apps.kk.md) · [ескі iPhone (iOS 12–14)](iphone-old.kk.md) · [Wi-Fi не қолданба бойынша автоқосу](iphone-auto-vpn.kk.md) · [бір қолданбаны VPN-нен шығару](iphone-exclude-app.kk.md) · [iOS жаңарған соң істемей қалды](iphone-after-update.kk.md) · [шифрланған DNS және Wi-Fi проксиі](iphone-dns-proxy.kk.md).

Бірдеңе істемей тұр ма? ЖИ-ден сұраңыз немесе жобаға [Telegram](https://t.me/david1799) не [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) арқылы жазыңыз.
