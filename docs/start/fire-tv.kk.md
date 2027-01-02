---
layout: guide
lang: kk
title: "Fire TV Stick: VPN қолданбамызды орнату"
description: "Workbench VPN қолданбасын Fire OS 7 немесе одан жаңа Fire TV құрылғысына орнатып, пультпен басқарыңыз және жойыңыз."
entrance: open
order: 20.6
---

# Fire TV Stick: VPN қолданбамызды орнату

[English](fire-tv.md)

**Керек түйме: Қосылу**

## Менің Fire TV құрылғыма келе ме

Settings → My Fire TV (немесе Device & Software) → About бөлімін ашып, жүйе нұсқасын табыңыз.

- **Fire OS 7 немесе одан жаңа:** қолданбаны орнатуға болады. [Amazon тізімі](https://developer.amazon.com/docs/device-specs/device-specifications-fire-tv-streaming-media-player.html) бойынша оларға Fire TV Stick 4K (2023), 4K Max (2023) және 4K Plus (2025) кіреді. Бұған 3-буын Stick, Stick Lite және алғашқы 4K Max кіреді.
- **Fire OS 6 немесе одан ескі:** орнатылмайды, өйткені қолданбамызға Android 8 керек, ал [Fire OS 6 нұсқасы Android 7.1 негізінде](https://developer.amazon.com/docs/fire-tv/fire-os-overview.html).
- **Vega OS:** Android файлымыз онда орнатылмайды. Мұндай құрылғыларға, мысалы, 4K Select пен 2026 жылғы стиктер жатады, [тізімді](https://developer.amazon.com/docs/device-specs/device-specifications-fire-tv-streaming-media-player.html) қараңыз.

Сәйкес келмесе, компьютерден HDMI кабелін не [өз серверіңіз бар роутерді](tv-console-router.kk.md#тәжірибелі-пайдаланушыларға-роутер) қолданыңыз.

## Android қолданбамызды орнату

1. Settings → My Fire TV → About бөлімін ашып, құрылғы атауын таңдап, ортаңғы түймені 7 рет басыңыз. Developer Options пайда болады.
2. Amazon Appstore дүкенінен мекенжай бойынша файл жүктейтін қолданбаны, мысалы Downloader, орнатыңыз.
3. Developer Options ішінде сол қолданба үшін [белгісіз дереккөздерден қолданба орнатуға рұқсат беріңіз](https://developer.amazon.com/docs/fire-tv/connecting-adb-to-device.html) (Apps from Unknown Sources не Install unknown apps).
4. Сол қолданбада [жүктеп алу бетін](https://proxyworkbench.com/download.kk.html) ашып, `android-armv7.apk` файлын алыңыз ([қай файл](../phone/personal-vpn-android.md#which-file-to-take)). Fire TV оны қабылдамаса, `android-arm64.apk` алыңыз.
5. Орнатып, **Workbench VPN** ашыңыз да, 3-қадамдағы рұқсатты қайта өшіріңіз.
6. **Қосылу** түймесін басып, **Түсіндім, қосылу** (бөтен серверлерді де қоса) не **Бөтен серверлерсіз** таңдаңыз да, VPN сұрауына келісіңіз.

Бөтен серверлер арқылы құпиясөз енгізбеңіз және банкке кірмеңіз.

## Android қолданбамыздағы пульт

- Көрсеткілер жарық жақтауды жылжытады, ортаңғы түйме басады, Back алдыңғы бетке қайтарады.
- **Басты бет**, **Елдер** және **Тағы** түймелеріне жету үшін соңғы жолдан төмен басыңыз.
- Теледидарда камера жоқ: онда өз серверіңіздің QR кодын сканерлеу мүмкін емес.
- Қолданба Android рұқсат терезесін көрсетпеді десе, VPN іске қосылмайды. Тұрақты етіп қойылған басқа VPN-ді өшіріңіз; көмектеспесе, кабель не роутер қолданыңыз.

## Қолданбаны жою

**Ажырату** түймесін басып, Fire TV ішінде Settings → Applications → Manage Installed Applications → Workbench VPN → [Uninstall](https://www.amazon.com/gp/help/customer/display.html?nodeId=G45H7PUWXUSTAY48) бөлімін ашыңыз.

Бірдеңе істемей тұр ма? Жасанды интеллекттен сұраңыз немесе жобаға [Telegram](https://t.me/david1799) не [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) арқылы жазыңыз.
