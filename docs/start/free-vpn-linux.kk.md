---
layout: guide
lang: kk
title: "Linux-қа тіркелусіз тегін VPN"
description: "Proxy Workbench бағдарламасын Linux-та AppImage, бір командамен орнату не CLI арқылы қолданыңыз: жеке бағдарламалар және экрансыз серверлер."
entrance: open
order: 64
---

# Linux-қа тіркелусіз тегін VPN

[English](free-vpn-linux.md)

Proxy Workbench Linux үстелдері мен серверлеріне арналған тіркелгісіз және жарнамасыз тегін, ашық кодты VPN (AGPL-3.0-only). Браузерді, бір бағдарламаны немесе бүкіл компьютерді бағыттау үшін AppImage, бір командамен орнату не терминал CLI қолданыңыз.

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.kk.html">Proxy Workbench жүктеп алу</a></p>

## Linux-қа орнатып, қосылу жолы

1. [Жүктеп алу бетінен](https://proxyworkbench.com/download.kk.html) Linux AppImage файлын жүктеп алып, `sha256sum 'FILE'` арқылы тексеріңіз. Немесе бір командамен орнатыңыз: `curl -fsSL https://proxyworkbench.com/install.sh | sh` ([толығырақ](connect.kk.md#one-command)).
2. AppImage файлын тікелей қолдансаңыз, `chmod u+x 'FILE'` орындап, іске қосыңыз. Бағдарлама браузеріңізде ашылады.
3. Сол жақтан **Internet** (Интернет) таңдап, **Connect** (Қосылу) түймесін басыңыз.
4. Тегін серверлер туралы алғашқы ескертпені оқып, **Got it, connect** (Түсіндім, қосылу) немесе оларды өткізіп жіберу үшін **Only without other people’s servers** (Тек бөтен серверлерсіз) түймесін басыңыз.
5. Терминал құралдары мен жүйелік проксиді елемейтін қолданбалар үшін [**Entire computer** (Бүкіл компьютер)](whole-computer.kk.md) қосқышын қосып, `polkit`/`pkexec` сұрауын растаңыз.

Тегін серверлерді бейтаныс адамдар басқарады: оларда құпиясөз, банк және жұмыс кілттерін қолданбаңыз ([Бұл қаншалықты қауіпсіз?](is-it-safe.kk.md)). WireGuard графикалық терезесін қаласаңыз, [Linux-та терезесі бар WireGuard](wireguard-linux-window.kk.md) бетін қараңыз.

## Экрансыз Linux серверінде жұмыс істей ме?

Иә. 5.12 не жаңарақ ядромен `sudo proxy-workbench unblock up --device --own --kill-switch --try-minutes 5` командасы бүкіл серверді мекенжайыңыз арқылы өткізіп, SSH портын қолжетімді күйде қалдырады. Толық қадамдар мен `systemd` баптауы: [Бүкіл Linux жүйесін бір мекенжай арқылы жіберу](linux-whole-system.kk.md).

## Тек бір Linux бағдарламасын VPN арқылы жіберуге бола ма?

Иә. Компьютерлік бағдарламада **Choose which sites go through the connection → Programs** (Қосылым арқылы қай сайттар өтетінін таңдау → Бағдарламалар) бөлімінен **Only these programs through the VPN** (Тек мына бағдарламалар VPN арқылы) таңдап, **Entire computer** (Бүкіл компьютер) қосқышын қосыңыз. Терминалда `--device --only-app /path/to/program` қосыңыз ([толығырақ](whole-computer.kk.md#тек-кейбір-бағдарламалар)).

## Proxy Workbench бағдарламасын қалай таза жою керек?

Бағдарлама жүйелік прокси баптауларын қайтарған соң, деректеріңізді сақтап жою үшін `curl -fsSL https://proxyworkbench.com/install.sh | sh -s -- --uninstall` командасын орындаңыз. Қолмен тазалау керек болса, [Бағдарламаны жою](remove-the-app.kk.md) бетін қараңыз.

## Істемесе

- **Entire computer (Бүкіл компьютер) қосқышы көрінбейді.** `polkit` пакетін (кей дистрибутивтерде `pkexec`) орнатып, бағдарламаны қайта іске қосыңыз.
- **Басқа VPN (WireGuard, Tailscale) қосулы тұр.** `--device` оны үстінен жазудан бас тартады; алдымен соны ажыратыңыз немесе тек браузер режимін қолданыңыз.
- **AppImage ашылмайды.** `chmod u+x 'FILE'` командасын және жүйеңіз FUSE қолдайтынын тексеріңіз немесе терминал CLI қолданыңыз.
- **Тегін серверлер жиі үзіледі.** Күнделікті серверлер не жұмыс компьютерлері үшін [өз серверіңіз](own-server.kk.md) тұрақтырақ.

Бірдеңе істемей тұр ма? Жасанды интеллекттен сұраңыз немесе жобаға [Telegram](https://t.me/david1799) не [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) арқылы жазыңыз.
