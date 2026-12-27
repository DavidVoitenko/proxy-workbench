---
layout: guide
lang: kk
title: "Samsung және LG теледидарлары VPN арқылы"
description: "Біздің VPN қолданбамыз Tizen мен webOS жүйелеріне орнатылмайды. Үй шлюзін немесе теледидар жанындағы компьютер не телефонды қолданыңыз."
entrance: open
order: 20.3
---

# Samsung және LG теледидарлары VPN арқылы

[English](tv-samsung-lg.md)

Samsung теледидарларында Tizen, ал LG теледидарларында webOS жұмыс істейді. Біздің қолданбамызды оларға орнатуға болмайды. Желі баптауларында мекенжай, маска, шлюз және DNS енгізуге болады ([Samsung](https://www.samsung.com/us/support/troubleshoot/TSG10002209/), [LG](https://www.lg.com/us/support/help-library/lg-tv-how-to-manually-change-the-dns-server-settings--20150576570174)), бірақ онда HTTP прокси мәзірі жоқ, сондықтан бағдарламамыздағы мекенжай мен портты енгізетін жер жоқ.

## Үй шлюзі арқылы

**Не керек:** үнемі қосулы тұратын және роутерге кабельмен жалғанған Linux компьютері. Алдымен [шлюзді баптаңыз](home-gateway.kk.md): ол теледидарға арналған төрт санды көрсетеді.

1. Samsung: Settings → General (немесе Connection) → Network → Network Status → IP Settings бөлімін ашыңыз. IP setting және DNS setting параметрлерін Enter manually мәніне қойыңыз.
2. webOS 6 немесе жаңарақ LG: All Settings → General → Network бөлімін ашып, сымды не Wi-Fi қосылымын таңдаңыз, содан кейін Edit (Wi-Fi үшін: Advanced Wi-Fi Settings) түймесін басыңыз. Set Automatically параметрін өшіріңіз. Ескі модельдерде All Settings → Network немесе Connection бөлімінен бастаңыз.
3. Шлюз берген IP мекенжайын, ішкі желі маскасын, шлюзді және DNS-ті теріп, қосылыңыз.
4. Қайтып орнына келтіру үшін бәрін қайтадан автоматты режимге қойыңыз.

Сондай-ақ роутерде [IPv6 тексеріңіз](home-gateway.kk.md#ipv6-тексеру), әйтпесе трафиктің бір бөлігі VPN-ді айналып өтеді.

<a id="through-a-windows-computer"></a>

## Windows компьютері арқылы

Компьютердегі бағдарлама әзірге қазақ тілінде жоқ, сондықтан ағылшынша көрсетіледі. Сол себепті оның батырмаларының атаулары мұнда ағылшынша, мағынасы жақша ішінде берілген.

Теледидар компьютердің өз Wi-Fi желісіне қосылады.

1. Proxy Workbench ішінде **Internet** (Интернет) бөлімін таңдап, **Connect** (Қосылу) түймесін басыңыз, **All ways and settings** (Барлық тәсілдер мен баптаулар) бөлімін ашып, **Entire computer** (Бүкіл компьютер) қосқышын қосыңыз. Windows сұрағанда **Yes** (Иә) түймесін басыңыз.
2. Windows жүйесінде Settings → Network & internet → Mobile hotspot бөлімін ашып, оны қосыңыз.
3. Теледидарда сол Wi-Fi желісіне қосылыңыз.

Windows-тың кейбір нұсқалары әдеттегі қосылымды VPN-ді айналып таратады. Егер теледидар әлі де әдеттегі еліңізді көрсетсе, шлюзді немесе [компьютерден кабельді](xbox.kk.md#ethernet-cable-from-a-windows-computer) қолданыңыз.

## Компьютердің немесе телефонның экранын көрсету

Онда бейне құрылғыңызда, оның VPN-і арқылы ойнатылады, ал теледидар тек суретті көрсетеді.

- Компьютерден HDMI кабелімен жалғау ең қарапайым тәсіл.
- Кабельсіз: Windows жүйесінде [Win+K](https://support.microsoft.com/en-us/windows/hardware/display-graphics/screen-mirroring-and-projecting-to-your-pc-or-wireless-display) басыңыз, Mac компьютерінде [экран қайталауын](https://support.apple.com/guide/mac-help/stream-video-and-audio-with-airplay-mchld7e543a0/mac) қолданыңыз, телефоннан [Samsung экран қайталауын](https://www.samsung.com/us/support/answer/ANS10001896/) немесе [LG экран қайталауын](https://www.lg.com/us/support/help-library/mirror-your-smartphone-to-your-lg-tv-wirelessly--20155311499809) ашыңыз. Бұл мүмкіндіктердің бәрі әр модельде бола бермейді.
- Бүкіл экранды қайталаңыз. Бейне ішіндегі трансляция түймесі теледидарды бейнені VPN-сіз өзі жүктеуге мәжбүр етеді.
- Егер экран қайталауы кезінде VPN баптауы қатесі шықса, Samsung VPN-ді өшіруге кеңес береді. Ондай кезде кабельді қолданыңыз. Кейбір ақылы сервистер экран қайталауына тыйым салады.

Телефонның қатынасу нүктесі көмектеспейді: біздің телефон қолданбамыз VPN-ді мекенжай мен порт арқылы таратады, ал бұл теледидарларда оларды теретін жер жоқ.

Бірдеңе істемей тұр ма? Жасанды интеллекттен сұраңыз немесе жобаға [Telegram](https://t.me/david1799) не [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) арқылы жазыңыз.
