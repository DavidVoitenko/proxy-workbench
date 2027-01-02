---
layout: guide
lang: kk
title: "iPhone-да VPN-ді автоқосу: бейтаныс Wi-Fi және таңдалған қолданбалар"
description: "iPhone-да VPN-ді Shortcuts, Connect On Demand арқылы автоматты түрде қосу жолы және конфигурация профилі генераторы нені қолдайтыны."
entrance: open
order: 14.1
---

# iPhone-да VPN-ді автоқосу: бейтаныс Wi-Fi және таңдалған қолданбалар

[English](iphone-auto-vpn.md)

Компьютерсіз iPhone Apple-дың **Shortcuts** қолданбасы ([Apple](https://support.apple.com/guide/shortcuts/apdfbdbd7123/ios)) мен [Karing](https://apps.apple.com/app/id6472431552) арқылы таңдалған қолданбаны ашқанда немесе үй Wi-Fi-ынан шыққанда VPN-ді өзі қоса алады. VPN-ді үнемі қосулы ұстау үшін iOS-тағы **Connect On Demand** функциясын қолданыңыз ([Apple](https://support.apple.com/guide/platform-support/sup7e57396ba/web)).

## Таңдалған қолданбамен

Hiddify-да туннельді қолданба сыртынан іске қосатын Shortcuts әрекеті жоқ, сондықтан **Karing** қолданыңыз. iOS VPN конфигурациясын сақтауы үшін алдымен Karing ішінде бір рет қолмен қосылыңыз.

1. **Shortcuts** қолданбасын ашып, **Automation** қойындысына өтіңіз.
2. **+** белгісін түртіп, **App** таңдаңыз.
3. Керек қолданбаны таңдап, **Is Opened** күйін қалдырыңыз, **Run Immediately** таңдап, **Next** түймесін түртіңіз.
4. **New Blank Automation** түймесін түртіп, **Karing** деп іздеңіз, оның VPN қосқыш әрекетін қосып, **ON** күйін қосулы етіп қойыңыз.
5. **Done** түймесін түртіңіз. Қолданбаны жапқанда VPN өшуі үшін **Is Closed** күйімен және қосқыш өшірулі етіп екінші автоматтандыру жасаңыз.

Кейбір iOS нұсқаларында Karing-тің Shortcuts қосқышы күйді жаңартпауы мүмкін: онда Karing ішіндегі қалқанды тікелей түртіңіз.

## Бейтаныс Wi-Fi-да

Shortcuts кез келген белгісіз Wi-Fi желісіне емес, атауы белгілі желілерге ғана әрекет етеді, сондықтан үй желіңізді көрсетіңіз:

1. **Shortcuts** ішінде **Automation → + → Wi-Fi** бөлімін ашыңыз ([Apple](https://support.apple.com/guide/shortcuts/apdfbdbd7123/ios)).
2. Үй желіңізді таңдап, одан ажырауды белгілеңіз, **Run Immediately** таңдап, VPN-ді қосу үшін **Karing** әрекетін қосыңыз.
3. Үй желіңізге қосылғанда **Karing**-ті өшіретін екінші автоматтандыру жасаңыз.

VPN-ді үнемі қосулы ұстау үшін **Settings → VPN** бөлімін ашып, **Karing** жанындағы «i» белгісін түртіңіз де, **Connect On Demand** (немесе Karing ішінде **Always keep connected**) опциясын қосыңыз.

VPN өзінен-өзі қосыла берсе және оны тоқтатқыңыз келсе, [Кез келген VPN-ді өшіру немесе жою](turn-off-vpn.kk.md) нұсқаулығын қараңыз.

Бірдеңе істемей тұр ма? ЖИ-ден сұраңыз немесе жобаға [Telegram](https://t.me/david1799) не [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) арқылы жазыңыз.
