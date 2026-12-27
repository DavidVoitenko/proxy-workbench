---
layout: guide
lang: kk
title: "Chromebook-тағы VPN: прокси не Android қолданбасы"
description: "Chromebook-ты телефон не компьютер проксиі арқылы қосыңыз немесе басқарылмайтын құрылғыда Linux пен ADB арқылы Workbench VPN орнатыңыз."
entrance: open
order: 3.6
---

# Chromebook-тағы VPN: прокси не Android қолданбасы

[English](chromebook.md)

Chromebook-қа VPN керек, бірақ ChromeOS `.apk` файлдарын Android телефоны сияқты жай басумен орнатпайды.

## Ең қарапайым жол: телефон не компьютер проксиі

Linux немесе әзірлеуші қосқыштары қажет емес ([ChromeOS Wi-Fi баптаулары](https://support.google.com/chromebook/answer/1047420)):

1. Сол Wi-Fi желісіндегі (қонақ желісі емес) [Android телефонынан](share-from-phone.kk.md) не [компьютерден](tv-console-router.kk.md) бөлісуді іске қосыңыз.
2. Chromebook-та оң жақ төмендегі уақытты басып, Settings → Network → Wi-Fi → желіңіздің атауын ашыңыз.
3. Proxy бөлімін ашып, Manual proxy configuration таңдаңыз да, Use the same proxy for all protocols параметрін қосыңыз (немесе ұсынылса `/proxy.pac` сілтемесін қойыңыз).
4. Android телефонында не компьютерде көрсетілген **Мекенжай** мен **Порт** мәндерін енгізіңіз, логин мен құпиясөзді бос қалдырыңыз.
5. Сайтты ашып, Android телефонында не компьютерде **Иә, рұқсат ету** түймесін түртіңіз.

Аяқтаған соң Proxy параметрін Direct internet connection күйіне қайтарыңыз, әйтпесе Chromebook-та интернет өшеді. Трафик тек прокси қолданатын қолданбалар арқылы өтеді.

## Linux және ADB арқылы Android қолданбасын орнату

[Android қолданбалары](https://support.google.com/chromebook/answer/7021273) мен [Linux](https://support.google.com/chromebook/answer/9145439) қолдайтын жеке (басқарылмайтын) Chromebook-та Workbench VPN қолданбасын [ADB debugging](https://chromeos.dev/en/android-environment/deploying-apps) арқылы орнатуға болады:

ADB қоспас бұрын жергілікті файлдарыңыздың көшірмесін сақтаңыз. Кейін оны өшіру үшін зауыттық қалпына келтіру (Powerwash) қажет болуы мүмкін.

1. Settings → Developers → Linux development environment бөлімін ашып, Turn on таңдаңыз.
2. Linux development environment ішінде Develop Android apps ашып, ADB debugging қосыңыз. Chromebook қайта іске қосылады.
3. [Жүктеп алу бетінен](https://proxyworkbench.com/download.kk.html#android) `.apk` файлын жүктеңіз: Intel/AMD Chromebook үшін `x86-64`, ал ARM Chromebook үшін `ARM64` таңдаңыз. Файлды Linux files қалтасына сақтаңыз.
4. Linux терминалында қажет болса `adb` пакетін орнатыңыз. `adb connect arc` орындап, сұрауды растаңыз да, `adb install filename.apk` орындаңыз.
5. Қолданбалар мәзірінен Workbench VPN ашып, **Бастау** және **Қосылу** түймелерін түртіңіз.

Мектеп не жұмыс Chromebook құрылғылары прокси өзгертуді де, ADB-ді де жиі бұғаттайды.

## Істемесе

- ADB параметрі жоқ не сұр түсті. Басқарылатын мектеп не жұмыс Chromebook құрылғылары жергілікті ADB-ді өшіреді; рұқсат етілсе прокси жолын не [өз серверіңіз бар роутерді](home-router.kk.md) қолданыңыз.
- Қолданба орнатылмайды. Файл процессорға сай екенін тексеріңіз (`x86-64` немесе `ARM64`).
- Құпиялық ескертуі. Бейтаныс адамдардың тегін серверлері арқылы құпиясөз енгізбеңіз және банкке кірмеңіз ([Бұл қауіпсіз бе?](is-it-safe.kk.md)).

Бірдеңе істемей тұр ма? Жасанды интеллекттен сұраңыз немесе жобаға [Telegram](https://t.me/david1799) не [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) арқылы жазыңыз.
