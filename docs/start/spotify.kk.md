---
layout: guide
lang: kk
title: "Proxy Workbench арқылы Spotify"
description: "Компьютердегі Spotify-ға жергілікті прокси мекенжайын енгізіңіз немесе Android-та Spotify-ды қосыңыз."
entrance: open
order: 25
---

# Proxy Workbench арқылы Spotify

[English](spotify.md)

Желіңізде Spotify ашылмайды немесе Proxy Workbench арқылы тек компьютердегі Spotify бағдарламасын өткізгіңіз келеді.

## Компьютерде

1. Proxy Workbench бағдарламасын ашып, сол жақтан **Internet** (Интернет) бөлімін таңдаңыз. Қолданба әлі жоқ па? [Жүктеп алыңыз](https://proxyworkbench.com/download.kk.html) да, [қауіпсіз ашыңыз](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. **All ways and settings** (Барлық тәсілдер мен баптаулар), содан кейін **Choose which sites go through the connection** (Қосылым арқылы қай сайттар өтетінін таңдау) түймесін басыңыз.
3. **Only programs that I set up myself** (Тек өзім баптаған бағдарламалар) нұсқасын таңдап, **Save** (Сақтау) түймесін басыңыз (басқа қолданбаларға да VPN керек болса, қалыпты VPN режимін қалдырыңыз; [Бір бағдарламаны VPN арқылы өткізу](one-program.kk.md) бөлімін қараңыз).
4. Керек болса, **Country** (Ел) бөлімінен ел таңдаңыз. **Connect** (Қосылу) түймесін басыңыз. Басқа қолданбалар әдеттегі қосылымды қолданады және мекенжайыңызды көрсетуі мүмкін.
5. **Details** (Мәліметтер) бөлімін ашып, **Local address** (Жергілікті мекенжай: `127.0.0.1` және порт нөмірі) мәнін көшіріңіз.
6. Компьютердегі Spotify бағдарламасында профиль мәзірі → Settings бөлімін ашып, Proxy settings жеріне дейін сырғытыңыз, HTTP не SOCKS5 таңдаңыз, `127.0.0.1` мен сол портты жазып, Spotify-ды қайта іске қосыңыз.

## Android телефонында

Android-тағы Spotify-да прокси өрісі жоқ. [Workbench VPN](phone-android.kk.md) қолданбасын ашып, **Елдер** бөлімінен қолжетімді елді таңдап, **Қосылу** түймесін түртіңіз.

## Spotify ережелері не дейді

[Spotify Abuse Detection](https://support.spotify.com/us/article/abuse-detection/) бетінде VPN не прокси қорғаныс қатесін шығаруы мүмкін екені және оларды өшіру сұралатыны жазылған. Аккаунт елі тіркелген жеріңіз бен төлем тәсіліңізге байланған ([Spotify Country or region settings](https://support.spotify.com/us/article/country-region-settings/)). Тегін ашық серверлер арқылы Spotify құпиясөзін не төлем картасын енгізбеңіз ([Бұл қаншалықты қауіпсіз?](is-it-safe.kk.md)).

## Істемесе

- Spotify сұрауды өңдей алмайтынын жазады. Ортақ мекенжай белгіленген болса, **Another server** (Басқа сервер) түймесін басыңыз немесе [өз проксиіңізді](own-proxy.kk.md) байқап көріңіз.
- Proxy бөлімі жоқ немесе істемейді. Spotify проксиін No Proxy не Auto-detect күйіне қайтарып, Proxy Workbench бағдарламасында **Everything** (Барлығы) режиміне ауысыңыз да, **Entire computer** (Бүкіл компьютер) қосқышын қосыңыз ([VPN арқылы не өтетінін таңдау](whole-computer.kk.md)).
- Proxy Workbench жабылған соң Spotify істемей қалды. Қолданба қосулы емес кезде Spotify прокси баптауларын Auto-detect не No Proxy күйіне қайтарыңыз.

Бірдеңе істемей тұр ма? Жасанды интеллекттен сұраңыз немесе жобаға [Telegram](https://t.me/david1799) не [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) арқылы жазыңыз.
