---
layout: guide
lang: kk
title: "Mac-та Safari браузерін Proxy Workbench арқылы қолдану"
description: "Safari браузерін браузер кеңейтімінсіз, macOS жүйелік прокси баптаулары арқылы Proxy Workbench-ке бағыттаңыз."
entrance: open
order: 41
---

# Mac-та Safari браузерін Proxy Workbench арқылы қолдану

[English](safari-mac.md)

Mac компьютерінде Safari браузерін қолданып, оны Proxy Workbench арқылы өткізгіңіз келеді, өйткені біздің браузер кеңейтіміміз Safari-де емес, Chrome мен Firefox-та жұмыс істейді.

1. Mac компьютерінде Proxy Workbench бағдарламасын ашып, сол жақтан **Internet** (Интернет) бөлімін таңдаңыз да, **Connect** (Қосылу) түймесін басыңыз.
2. **You are connected** (Қосылдыңыз) немесе **On, without a server** (Қосулы, серверсіз) жазуын күтіңіз. Әдепкі **Browser and most programs** (Браузер мен көптеген бағдарламалар) режимінде Proxy Workbench белсенді желі қызметіне macOS HTTP және HTTPS проксиін қояды, ал Safari оны өзі қолдана бастайды ([Apple прокси баптаулары](https://support.apple.com/guide/mac-help/mchlp2591/mac)).
3. Желілік прокси баптауларын өзгерту үшін macOS әкімші құпиясөзін сұраса, оны жүйе терезесінде растаңыз.
4. Safari браузерін ашып, сайттар қай мекенжайды көретінін тексеріңіз ([Жылдамдық пен мекенжайды тексеру](check-connection.kk.md)). Бағдарлама **On, without a server** (Қосулы, серверсіз) деп көрсетсе, сайттар әлі де сіздің өз мекенжайыңызды көреді.
5. Аяқтаған соң бағдарламада немесе Mac мәзір жолағындағы сағат жанынан **Disconnect** (Ажырату) түймесін басыңыз. Proxy Workbench алдыңғы macOS прокси баптауларын қайтарады.

Бөтен адамдардың тегін серверлері арқылы құпиясөз енгізбеңіз және банкке кірмеңіз ([Бұл қаншалықты қауіпсіз?](is-it-safe.kk.md)).

## Істемесе

- **Safari проксиді елемейді не ескі еліңізді көрсетеді.** **System Settings → Apple Account → iCloud → Private Relay** бөлімінде [iCloud Private Relay](https://support.apple.com/en-us/102602) қызметін тексеріп, Proxy Workbench қолданғанда уақытша тоқтатыңыз немесе [**Entire computer** (Бүкіл компьютер)](whole-computer.kk.md) қосқышын қосыңыз.
- **macOS не қолданғанын тексергіңіз келеді.** Safari ішінде **Safari → Settings → Advanced → Proxies → Change Settings** бөлімін ашыңыз ([Apple](https://support.apple.com/guide/mac-help/mchlp2591/mac)).
- **Басқа VPN қосулы тұр.** Оны өшіріңіз немесе [Браузерде жұмыс істеп тұрғанда басқа VPN-ді қосулы қалдыру](../vpn/connection-control.md#keep-another-vpn-on-while-browsing) нұсқауын орындаңыз.
- **Ақаудан кейін интернет жоқ.** Баптауларды қалпына келтіру үшін Proxy Workbench бағдарламасын қайта ашыңыз немесе [VPN-нен кейін интернетті жөндеу](fix-internet.kk.md) бетін қараңыз.

Бірдеңе істемей тұр ма? Жасанды интеллекттен сұраңыз немесе жобаға [Telegram](https://t.me/david1799) не [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) арқылы жазыңыз.
