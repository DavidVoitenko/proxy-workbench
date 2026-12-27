---
layout: guide
lang: kk
title: "iPhone-дағы кіріктірілген VPN: ол не істей алады және не істей алмайды"
description: "iPhone баптаулары неге өз IKEv2 серверіңізді қолдайды, бірақ VLESS, WireGuard не ашық сервер тізімдерін қолдамайды."
entrance: open
order: 14.9
---

# iPhone-дағы кіріктірілген VPN: ол не істей алады және не істей алмайды

[English](iphone-built-in-vpn.md)

Сіз App Store-дан ешқандай қолданба орнатпай, iPhone-да VPN-ді тек Apple-дің кіріктірілген **Settings → VPN** бөлімі не `.mobileconfig` профилі арқылы қосқыңыз келеді.

- **Не істей алады:** қолмен не `.mobileconfig` профилі арқылы қосылған **өз IKEv2 серверіңізге** (мысалы, strongSwan) қосылады; заманауи шифрлауды (мысалы, AES-256-GCM мен SHA2-256), пайдаланушы аты мен құпиясөзді (EAP), сертификат не ортақ кілтті, MOBIKE және On-Demand ережелерін қолдайды. Сонымен қатар iPhone шифрланған DNS (`proxy-workbench unblock share --dns`) үшін `.mobileconfig` профилін қабылдайды, бірақ жалғыз DNS VPN емес.
- **Не істей алмайды:** Apple-дің кіріктірілген клиенті `VLESS`, `VMess`, `Trojan`, `Shadowsocks`, `Hysteria 2`, `TUIC` не `WireGuard` хаттамаларын қолдамайды. Ашық сервер тізімдері кіріктірілген VPN баптаулары арқылы қосыла алмайды. Proxy Workbench-тің өз серверін баптауы IKEv2 емес, Mihomo орнатады, сондықтан қолданба дайын `.mobileconfig` VPN профилін жасамайды. Сондай-ақ IKEv2-де трафикті бүркемелеу жоқ, сондықтан VPN хаттамаларын сүзетін желілерде ол оңай бұғатталады.

1. Өз IKEv2 серверіңіз бұрыннан бар болса, **Settings → General → VPN & Device Management → VPN → Add VPN Configuration** бөлімін ашып, **IKEv2** таңдаңыз, Server, Remote ID, Local ID мен логин не сертификатты енгізіп, қосыңыз.
2. IKEv2 серверіңіз `.mobileconfig` файлын берсе, оны **Safari** ішінде ашыңыз (басқа браузерлер файлды тек сақтайды), **Allow** түймесін түртіп, 8 минут ішінде **Settings → Profile Downloaded → Install** бөлімін ашыңыз ([Apple](https://support.apple.com/102400)).
3. iPhone-да компьютерсіз ашық сервер тізімімізді не VLESS, Trojan, Shadowsocks не WireGuard кілтін қолдану үшін оның орнына App Store-дан бір тегін қолданба орнатыңыз: [iPhone: өзіңізге сай бір жол](iphone.kk.md) және [iPhone-дағы тегін серверлер](iphone-apps.kk.md) беттерін қараңыз.
4. Қолданба орната алмасаңыз және сол Wi-Fi желісінде компьютер болса, бір жолды Wi-Fi проксиін не шифрланған DNS профилін қолданыңыз: [Бір файлдағы шифрланған DNS және бір жолды Wi-Fi проксиі](iphone-dns-proxy.kk.md) бетін қараңыз.

## Істемесе

- **Кіріктірілген IKEv2 Connecting күйінде қалады не үзіліп кетеді.** Желі IKEv2 (UDP 500/4500) бұғаттауы мүмкін немесе сервер жаңа iOS нұсқалары қолдамайтын ескі шифрларды пайдаланады. [Hiddify не Karing](iphone.kk.md) ішіндегі бүркемеленген хаттамаға ауысыңыз.
- **Жүктелген `.mobileconfig` жоғалып кетті.** Оны 8 минут ішінде **Settings → Profile Downloaded** бөлімінде орнатыңыз. Ескі профильдерді **Settings → General → VPN & Device Management** бөлімінен жойыңыз.
- **iPhone-ыңызға қай нұсқа сай келетінін білмейсіз.** [iPhone: өзіңізге сай бір жол](iphone.kk.md) бетіндегі үш қысқа сұраққа жауап беріңіз.

Бірдеңе істемей тұр ма? Жасанды интеллекттен сұраңыз немесе жобаға [Telegram](https://t.me/david1799) не [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) арқылы жазыңыз.
