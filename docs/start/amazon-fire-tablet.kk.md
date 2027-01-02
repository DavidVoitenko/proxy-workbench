---
layout: guide
lang: kk
title: "Amazon Fire планшетіндегі VPN"
description: "Fire планшетінде Fire OS 7 не одан жаңа нұсқа екенін тексеріңіз, содан кейін Workbench VPN орнатыңыз не Wi-Fi проксиін қолданыңыз."
entrance: open
order: 3.7
---

# Amazon Fire планшетіндегі VPN

[English](amazon-fire-tablet.md)

Amazon Fire планшеттерінде Google Play жоқ, ал ескі Fire OS нұсқалары Workbench VPN (Android қолданбасы) үшін тым ескі.

## Fire OS нұсқасын тексеріңіз

Fire OS нұсқасын көру үшін **Settings → Device Options → System Updates** бөлімін ашыңыз ([Amazon планшет үлгілерінің тізімін](https://developer.amazon.com/docs/device-specs/ft-identify-tablet-devices) қараңыз):

- [Fire OS 8](https://developer.amazon.com/docs/fire-tablets/fire-os-8) (Android 11, API 30 негізінде) Android нұсқасының талабына сай. Мысалы: Fire 7 (12-буын, 2022), Fire HD 8 (12-буын, 2022 және 2024), Fire HD 10 (13-буын, 2023) және Fire Max 11 (13-буын, 2023).
- [Fire OS 7](https://developer.amazon.com/docs/fire-tablets/fire-os-7) (Android 9 негізінде) де жарайды.
- Fire OS 6 (Android 7.1 негізінде) не одан ескі: Workbench VPN үшін Android 8 немесе одан жаңа нұсқа керек, ол орнатылмайды. [Телефоннан](share-from-phone.kk.md) не [компьютерден](tv-console-router.kk.md#old-phone) Wi-Fi проксиін немесе [роутерді](home-router.kk.md) қолданыңыз.

## Fire OS 7-ге Android қолданбасын орнату

1. Планшетте Silk Browser ашып, [жүктеп алу бетіне](https://proxyworkbench.com/download.kk.html#android) өтіңіз де, `ARM64` `.apk` файлын жүктеп алыңыз. Орнатылмаса, `ARMv7` нұсқасын көріңіз.
2. **Settings → Security & Privacy → Apps from Unknown Sources** (немесе Install unknown apps) бөлімін ашыңыз.
3. Silk Browser-ге (немесе `.apk` файлын ашатын Files қолданбасына) қолданба орнатуға рұқсат беріңіз.
4. Жүктелген `.apk` файлын ашып, **Install** түймесін түртіңіз.
5. 2-қадамдағы баптауға қайта барып, сол рұқсатты өшіріңіз.
6. Workbench VPN қолданбасын ашып, **Бастау**, содан кейін **Қосылу** түймесін түртіп, VPN сұрауын растаңыз.

Тегін серверлер бөтен адамдарға тиесілі, олар қай сайттарға кіргеніңізді көре алады. Олар арқылы банкке кірмеңіз және құпиясөз енгізбеңіз ([Қаншалықты қауіпсіз?](is-it-safe.kk.md)).

## Істемесе

- **«Пакетті талдау кезінде ақау пайда болды».** Көбіне планшетте Fire OS 6 не одан ескі нұсқа (Android 7.1 не одан төмен) тұрады немесе файл толық жүктелмеген. Алдымен файлды өшіріп, Fire OS нұсқасын тексеріңіз.
- Архитектура сәйкес келмейтіні туралы қате. Сол жүктеп алу бетінен `ARMv7` `.apk` файлын көріңіз.
- Белгісіз әзірлеуші туралы ескерту. Amazon Appstore-дан тыс орнатқанда бұл қалыпты жағдай. Ескертуде зиянды бағдарлама не вирус аталса, тоқтаңыз, қауіпсіздік тексеруін өшірмеңіз.
- Басқа жол керек. VPN-ді Wi-Fi проксиі арқылы [компьютерден](tv-console-router.kk.md#old-phone) не [Android телефонынан](share-from-phone.kk.md) бөлісіңіз.

Бірдеңе істемей тұр ма? Жасанды интеллекттен сұраңыз немесе жобаға [Telegram](https://t.me/david1799) не [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) арқылы жазыңыз.
