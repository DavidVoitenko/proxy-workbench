---
layout: guide
lang: kk
title: "Ескі iPhone: сіздің iOS нұсқаңызға қай тегін қолданба орнатылады"
description: "iOS нұсқалары бойынша App Store-дағы тегін қолданбалар кестесі және iOS 12, 13 не 14 орнатылған iPhone-да не істеу керегі."
entrance: open
order: 14.2
---

# Ескі iPhone: сіздің iOS нұсқаңызға қай тегін қолданба орнатылады

[English](iphone-old.md)

iOS нұсқасын **Settings → General → About** бөлімінен тексеріңіз ([Apple](https://support.apple.com/109065)). iOS 15 және одан жаңа нұсқаларда бес негізгі тегін App Store қолданбасының бәрі тікелей орнатылады. iOS 12–14 нұсқаларында [Fair VPN](https://apps.apple.com/app/id1533873488), [OneClick](https://apps.apple.com/app/id1545555197) қолданыңыз немесе iPhone-ға қолданба орнатпай, үй Wi-Fi-ындағы компьютер арқылы қосылыңыз.

| iOS нұсқасы | Тегін қолданба (әзірлеуші) | Білген жөн |
| --- | --- | --- |
| iOS 15.5 және одан жаңа | [Hiddify Proxy & VPN](https://apps.apple.com/app/id6596777532) (Holistic Resilience) және iOS 15.0 барлық қолданбалары | [Серверлер бетінде](https://proxyworkbench.com/servers.kk.html) бір түртумен қосатын **Hiddify** түймесі бар |
| iOS 15.0 және одан жаңа | [Karing](https://apps.apple.com/app/id6472431552) (SUPERNOVA NEBULA LLC), [Happ - Proxy Utility](https://apps.apple.com/app/id6504287215) (Flyfrog LLC), [Streisand](https://apps.apple.com/app/id6450534064) (ARCADIA ODYSSEY INC.), [V2Box - V2ray Client](https://apps.apple.com/app/id6446814690) (techlaim) | [Серверлер бетінен](https://proxyworkbench.com/servers.kk.html) жазылым сілтемесін қойыңыз; [бес қолданба кестесін](iphone-apps.kk.md) қараңыз |
| iOS 14.0–14.8 | [OneClick](https://apps.apple.com/app/id1545555197) (WE MUM PTY LTD), [Fair VPN](https://apps.apple.com/app/id1533873488) (UltraReach Internet Corp.) | OneClick Shadowsocks, Trojan және VMess қолдайды; [шифрланған DNS профиліміз](iphone-dns-proxy.kk.md) де істейді ([Apple](https://support.apple.com/102400)) |
| iOS 13.0–13.7 | [Fair VPN](https://apps.apple.com/app/id1533873488) (UltraReach Internet Corp.), [1.1.1.1](https://apps.apple.com/app/id1423538627) (Cloudflare Inc.) | 1.1.1.1 шифрланған DNS пен WARP ұсынады, бірақ қатаң желілерде бұғатталуы мүмкін |
| iOS 12.0–12.5 | [Fair VPN](https://apps.apple.com/app/id1533873488) (UltraReach Internet Corp.) | VLESS, VMess, Trojan және Shadowsocks қолдайды |

Ең төменгі iOS нұсқалары мен тегін бағалары App Store (`itunes.apple.com/lookup`) арқылы тексерілген.

## iOS 12–14 нұсқаларында не істеу керек

1. [Fair VPN](https://apps.apple.com/app/id1533873488) (iOS 12+) немесе [OneClick](https://apps.apple.com/app/id1545555197) (iOS 14+) орнатыңыз. Қолданбалардың қолжетімділігі Apple аккаунтыңыздың еліне байланысты.
2. [Серверлер бетін](https://proxyworkbench.com/servers.kk.html) ашып, өз еліңізден басқа кез келген елдің сілтемесін көшіріңіз немесе өз сервер кілтіңізді қойыңыз. Ескі қолданбалар жаңа протоколдарды (мысалы, REALITY не Hysteria2) өткізіп жіберуі мүмкін, сондықтан кәдімгі VLESS, VMess, Trojan, Shadowsocks жазбаларын немесе өз серверіңізді таңдаған дұрыс.
3. iPhone-ға ешбір қолданба орнатылмаса, компьютерден **Without apps, over this Wi-Fi** (Қолданбасыз, осы Wi-Fi арқылы) тәсілін ([нұсқаулық](phone-iphone.kk.md#2-осы-wi-fi-арқылы-қолданбасыз)) немесе Linux-тағы [үй шлюзін](home-gateway.kk.md) қолданыңыз. Екеуі де Wi-Fi бар кез келген iOS нұсқасында жұмыс істейді.

Бұл қолданбаларды басқа адамдар жасайды, бұл жоба оларды бақыламайды. Ақылы жалған қолданбаны орнатып алмау үшін App Store-дағы әзірлеуші атын тексеріңіз.

Тегін серверлерді бейтаныс адамдар ұстайды және қай сайттарды ашқаныңызды көреді. Олар арқылы құпиясөз енгізбеңіз және банкті ашпаңыз.

Бірдеңе істемей тұр ма? ЖИ-ден сұраңыз немесе жобаға [Telegram](https://t.me/david1799) не [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) арқылы жазыңыз.
