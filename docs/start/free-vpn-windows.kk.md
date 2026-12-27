---
layout: guide
lang: kk
title: "Windows-қа тіркелусіз тегін VPN"
description: "Proxy Workbench бағдарламасын Windows 10 не 11 жүйесіне тіркелгісіз және жарнамасыз орнатыңыз, файлды тексеріп, бір түймемен қосылыңыз."
entrance: open
order: 61
---

# Windows-қа тіркелусіз тегін VPN

[English](free-vpn-windows.md)

Proxy Workbench Windows 10 және 11 (64-бит) жүйелеріне арналған тіркелгісіз, жарнамасыз және құжатсыз тегін, ашық кодты VPN. **Connect** (Қосылу) түймесін басыңыз: бағдарлама браузер баптауларын қайтаруға ыңғайлы күйде сақтай отырып, жұмыс істейтін сервер не прокси іздейді.

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.kk.html">Proxy Workbench жүктеп алу</a></p>

## Windows-қа қосылу жолы

1. [Жүктеп алу бетінен](https://proxyworkbench.com/download.kk.html) Windows орнатқышын (немесе портативті архивін) жүктеп алып, ашпас бұрын SHA-256 бақылау сомасын салыстырыңыз. PowerShell арқылы да орнатуға болады: `irm https://proxyworkbench.com/install.ps1 | iex` ([бір командамен орнату](connect.kk.md#one-command)).
2. Файлды іске қосыңыз. Windows «Windows protected your PC» хабарламасын көрсетсе, **More info** басып, **Run anyway** түймесін басыңыз ([неге ескертеді](../program/download-warnings.md#if-your-system-warns-about-a-download)).
3. Proxy Workbench қолданбасын ашып, сол жақтан **Internet** (Интернет) таңдап, **Connect** (Қосылу) түймесін басыңыз.
4. Тегін серверлер туралы алғашқы ескертпені оқыңыз: оларды бейтаныс адамдар басқарады және қандай сайт ашқаныңызды көреді. **Got it, connect** (Түсіндім, қосылу) немесе оларды өткізіп жіберу үшін **Only without other people’s servers** (Тек бөтен серверлерсіз) түймесін басыңыз.
5. **You are connected** (Қосылдыңыз) немесе **On, without a server** (Қосулы, серверсіз) жазуын күтіңіз. Браузерден тыс қолданбалар үшін [**Entire computer** (Бүкіл компьютер)](whole-computer.kk.md) қосқышын қосыңыз. Аяқтағанда **Disconnect** (Ажырату) түймесін басыңыз.

Тегін серверлер бейтаныс адамдарға тиесілі: ашық беттер мен бейнеге жарайды, бірақ құпиясөздерге, банкке не жұмыс құжаттарына жарамайды ([Бұл қаншалықты қауіпсіз?](is-it-safe.kk.md)). Бастапқы коды AGPL-3.0-only лицензиясымен ашық.

## Windows SmartScreen орнатқыш туралы неге ескертеді?

Windows құрастырылымында әзірге ақылы баспагер қолтаңбасы жоқ, сондықтан SmartScreen шынайы файлға да «Unknown publisher» деп көрсетеді. Алдымен жүктеп алу бетіндегі SHA-256 бақылау сомасын тексеріңіз және Smart App Control не антивирус ескертулерін ешқашан өшірмеңіз.

## Ол Windows 7 жүйесінде не Smart App Control-мен жұмыс істей ме?

Proxy Workbench Windows 7 жүйесінде істемейді; ескі ПК оның орнына бір үй желісіндегі жаңарақ компьютердің қосылымын қолдана алады ([Windows 7 нұсқаулығы](windows-7.kk.md)). Smart App Control қол қойылмаған қолданбаларды бұғаттайды, сондықтан оны қосулы қалдырып, басқа компьютерді немесе [Android телефонын](phone-android.kk.md) қолданыңыз.

## Windows-та VPN арқылы тек бір бағдарламаны өткізуге бола ма?

Иә. **All ways and settings → Choose which sites go through the connection → Programs** (Барлық тәсілдер мен баптаулар → Қосылым арқылы қай сайттар өтетінін таңдау → Бағдарламалар) бөлімінде **Only these programs through the VPN** (Тек мына бағдарламалар VPN арқылы) таңдап, бағдарламаны қосыңыз да, **Whole computer, every program (VPN)** (Бүкіл компьютер, барлық бағдарлама (VPN)) қосқышын қосыңыз ([толығырақ](one-program.kk.md)).

## Істемесе

- **Антивирус `mihomo-` файлын өшіреді.** Бұл бағдарламамен бірге келетін ашық кодты желі көмекшісі. Антивирусты өшірмей, [нақты қадамдарды](../program/download-warnings.md#the-antivirus-removes-only-the-network-component) орындаңыз.
- **Тек браузер ғана VPN қолданады.** [**Entire computer** (Бүкіл компьютер)](whole-computer.kk.md) қосқышын қосып, Windows рұқсат терезесін растаңыз.
- **Ақаудан кейін интернет жоқ.** Прокси баптауларын қалпына келтіру үшін Proxy Workbench қолданбасын қайта ашыңыз немесе [VPN-нен кейін интернетті жөндеу](fix-internet.kk.md) бетін оқыңыз.

Бірдеңе істемей тұр ма? Жасанды интеллекттен сұраңыз немесе жобаға [Telegram](https://t.me/david1799) не [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) арқылы жазыңыз.
