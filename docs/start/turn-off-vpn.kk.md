---
layout: guide
lang: kk
title: "Кез келген VPN-ді қалай өшіруге не жоюға болады"
description: "iPhone, Android, Windows не Mac жүйесінде VPN-ді өшіріп не жойып, интернет жоғалса қайтарыңыз."
entrance: both
order: 6
---

# Кез келген VPN-ді қалай өшіруге не жоюға болады

[English](turn-off-vpn.md)

VPN-ді өшіргенде ол құрылғыда қала береді, ал жойғанда өшіріледі. Ақылы жазылым екі жағдайда да жалғаса береді: [оны қалай тоқтату керегін](cancel-vpn-subscription.kk.md) қараңыз. Құрылғы жұмыстан не оқу орнынан берілген бе? Алдымен оған жауапты адамдардан сұраңыз.

## iPhone және iPad

1. **Settings → General → VPN & Device Management** бөлімін ашыңыз.
2. VPN-ді өшіру үшін сол жерден ажыратыңыз.
3. Жою үшін жанындағы «i» белгішесін, содан кейін **Delete VPN** түймесін түртіп, растаңыз ([Apple](https://support.apple.com/en-gb/guide/platform-support/sup7e57396ba/web)).
4. VPN қолданбасын да жойыңыз: белгішесін басып тұрып, **Remove App** таңдап, жойыңыз ([Apple](https://support.apple.com/en-us/101550)).

## iPhone-да VPN өздігінен қосылады

- **Connect On Demand.** VPN жанындағы «i» белгішесін түртіңіз. **Connect On Demand** көрінсе, оны өшіріңіз.
- **Қолданба.** VPN қолданбасы VPN-ді қайта қосуы мүмкін. Оның ішінен автоматты қосылуды өшіріңіз немесе қолданбаны жойыңыз.
- **Профиль.** **Settings → General → VPN & Device Management** бөлімінде керек емес профильді түртіп, **Delete Profile** түймесін басып, iPhone-ды қайта қосыңыз. Профильмен келген баптаулар мен қолданбалар да жойылады ([Apple](https://support.apple.com/guide/personal-safety/review-and-delete-configuration-profiles-ips327569a75/web)).

## Android

1. **Settings → Network & internet → VPN** бөлімін ашыңыз. Телефондарға қарай атаулары әртүрлі болады: таппасаңыз, баптаулардан «VPN» деп іздеңіз.
2. VPN жанындағы тістегерік белгішесін түртіңіз. VPN-ді өшіріңіз. **Always-on VPN** қосулы ма? Оны да өшіріңіз.
3. Жою үшін **Forget** түймесін түртіңіз ([Google](https://support.google.com/android/answer/9089766)).
4. Ол қолданбамен бірге келді ме? **Google Play** ішінде профиль суретіңізді, **Manage apps & devices**, **Manage** бөлімін түртіп, қолданбаны таңдап, **Uninstall** түймесін басыңыз ([Google](https://support.google.com/googleplay/answer/13627402)).

## Windows

1. Өшіру үшін тапсырмалар тақтасындағы желі белгішесін таңдап, VPN-ді өшіріңіз. Сол VPN-дер **Settings → Network & internet → VPN** бөлімінде де бар ([Microsoft](https://support.microsoft.com/en-us/windows/experience/connectivity-networking/connect-to-a-vpn-in-windows)).
2. Өз бағдарламасы бар VPN: **Settings → Apps → Installed apps** бөлімін ашып, оны тауып, үш нүкте мен **Uninstall** түймесін басыңыз ([Microsoft](https://support.microsoft.com/en-us/windows/uninstall-or-remove-apps-and-programs-in-windows-4b55f974-2cc6-2d2b-d092-5905080eaf98)).
3. Windows жүйесіне қолмен қосылған қосылымды PowerShell арқылы жоюға болады: `Get-VpnConnection` атауларын көрсетеді, ал `Remove-VpnConnection -Name "атауы"` біреуін жояды ([Microsoft](https://learn.microsoft.com/en-us/powershell/module/vpnclient/remove-vpnconnection)).

## Mac

1. **System Settings** бөлімін ашып, сол жақтан **VPN** басыңыз. Қосқышты өшіріңіз.
2. Жою үшін жанындағы «i» белгішесін, содан кейін **Remove Configuration** түймесін басыңыз ([Apple](https://support.apple.com/guide/mac-help/change-vpn-settings-on-mac-mchlp1579/mac)). **Connect on demand** сол бетте тұрады: VPN қайта қосыла берсе, оны өшіріңіз.
3. Профиль: **System Settings → General → Device Management**, оны таңдап, жойыңыз ([Apple](https://support.apple.com/guide/personal-safety/review-and-delete-configuration-profiles-ips327569a75/web)).
4. Қолданба: өшіргіші болса соны іске қосыңыз, болмаса **Applications** қалтасынан Trash-қа сүйреп тастаңыз ([Apple](https://support.apple.com/en-us/102610)).

## VPN-нен кейін интернет жоқ

VPN артынан прокси не DNS баптауын қалдыруы мүмкін. Алдымен компьютерді қайта қосып, содан кейін осы жерден қараңыз. Жұмыс компьютерінде бұл баптаулар әдейі тұруы мүмкін.

- **Windows, прокси.** **Settings → Network & internet → Proxy**: **Use a proxy server** жанындағы **Set up** түймесін басып, өшіріп, **Save** басыңыз. **Use setup script** үшін де солай істеңіз ([Microsoft](https://support.microsoft.com/en-us/windows/experience/connectivity-networking/use-a-proxy-server-in-windows)).
- **Windows, DNS.** **Settings → Network & internet → Wi-Fi** немесе **Ethernet**, желіңізді ашып, **IP assignment** жанындағы **Edit** түймесін басып, **Automatic (DHCP)** таңдап, **Save** басыңыз ([Microsoft](https://support.microsoft.com/en-us/windows/experience/connectivity-networking/essential-network-settings-and-tasks-in-windows)). Алдымен ескі мәндерін жазып алыңыз.
- **Mac, прокси.** **System Settings → Network**, қосылымыңыз, **Details → Proxies**: өзіңіз орнатпаған проксилерді өшіріп, **OK** басыңыз.
- **Mac, DNS.** Сол **Details**, содан кейін **DNS**: өзіңіз қоспаған серверді таңдап, минус түймесін басыңыз ([Apple](https://support.apple.com/guide/mac-help/mh14127/mac)).

## Егер VPN Proxy Workbench болса

- **Disconnect** (Ажырату) түймесі қолданба өзгерткен интернет баптауларын қайтарады.
- Ақаудан кейін бағдарламаны қайта іске қосыңыз. Баптаулар қайтарылмады десе, **Details** (Мәліметтер), содан кейін **Restore the settings** (Баптауларды қалпына келтіру) түймесін басыңыз.
- Бүкіл компьютерге шифрланған DNS қостыңыз ба? **Put the previous settings back** (Алдыңғы баптауларды қайтару) түймесін басыңыз.
- Бәрін алып тастау үшін [Қолданбаны жою](remove-the-app.kk.md) нұсқаулығын орындаңыз.

Қолданба тек өзінің өзгерістерін қайтарады. Басқа VPN қалдырғанын жоғарыдағыдай қолмен алып тастайсыз.

Бірдеңе істемей тұр ма? Жасанды интеллекттен сұраңыз немесе жобаға [Telegram](https://t.me/david1799) не [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) арқылы жазыңыз.
