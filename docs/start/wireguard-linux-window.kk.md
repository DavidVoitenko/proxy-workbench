---
layout: guide
lang: kk
title: "Linux жүйесінде терезелі WireGuard"
description: "Linux жүйесінде WireGuard немесе AmneziaWG .conf файлын Proxy Workbench терезесінде қосыңыз."
entrance: expert
order: 37
---

# Linux жүйесінде терезелі WireGuard

[English](wireguard-linux-window.md)

Linux компьютерінде WireGuard `.conf` файлыңыз бар, оны `wg-quick` арқылы қолмен іске қосудың орнына Proxy Workbench терезесінен қосқыңыз келеді.

Proxy Workbench Linux жүйесінде `.conf` файлын қолданудың екі жолын қолдайды: оны **Internet** (Интернет) терезесіне қою (WireGuard пен AmneziaWG екеуін де қолдайды) немесе NetworkManager ішінде уақытша профиль тіркеу.

1. Linux компьютерінде Proxy Workbench бағдарламасын ашып, сол жақтан **Internet** (Интернет) бөлімін таңдаңыз. Бағдарлама әлі жоқ па? [Жүктеп алыңыз](https://proxyworkbench.com/download.kk.html) да, [қауіпсіз ашыңыз](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. `.conf` файлын мәтіндік редакторда ашып, ішіндегісін түгел көшіріңіз (`[Interface]` және `[Peer]` екеуін де). Файлды терминалдан бір рет оқуды қаласаңыз, `proxy-workbench unblock add --file tunnel.conf` командасын орындап, 3-қадамды өткізіп жіберіңіз.
3. **I have my own proxy** (Менің өз проксиім бар) түймесін басып, мазмұнын өріске қойыңыз да, **Check and connect** (Тексеру және қосылу) түймесін басыңыз.
4. **You are connected** (Қосылдыңыз) жазуын күтіңіз. Браузерден тыс бағдарламаларды да WireGuard арқылы жіберу үшін **All ways and settings** (Барлық тәсілдер мен баптаулар) бөлімін ашып, **Entire computer** (Бүкіл компьютер) қосқышын қосыңыз ([VPN арқылы не өтетінін таңдау](whole-computer.kk.md) бетін қараңыз).
5. Қалыпты интернетті қайтарғыңыз келгенде **Disconnect** (Ажырату) түймесін басыңыз.

## Тікелей NetworkManager режимі (кілттерді қоймай)

Кілттерді мәтін өрісіне қоймай, туннельді Linux NetworkManager басқарғанын қаласаңыз, Desktop нұсқасын `PROXY_WORKBENCH_HOST_VPN=1` параметрімен іске қосыңыз (NetworkManager, `nmcli`, JSON қолдайтын `busctl` және PyGObject керек). Шлюзге LAN қатынасын өшіріп, **Gateway → Temporary WireGuard** (Шлюз → Уақытша WireGuard) бөлімін ашыңыз, `.conf` файлының толық жолын енгізіңіз (рұқсаттары `0400` не `0600`), содан кейін **Review registration → Register profile** (Тіркеуді тексеру → Профильді тіркеу) және **Preview connect → Connect VPN** (Қосылуды алдын ала көру → VPN қосу) басыңыз. Толық талаптар: [WireGuard профилінің нұсқаулығы](../vpn/wireguard-profile.md) (орыс тілінде).

## Істемесе

- **Мәтін танылмайды.** `[Interface]` (`PrivateKey`, `Address`) және `[Peer]` (`PublicKey`, `Endpoint`) бөлімдерінің екеуін де толық көшіргеніңізге көз жеткізіңіз.
- **Linux жүйесінде Entire computer (Бүкіл компьютер) көрінбейді.** `polkit` (`pkexec`) орнатып, Proxy Workbench бағдарламасын қайта іске қосыңыз.
- **Temporary WireGuard (Уақытша WireGuard) файлды қабылдамайды.** `chmod 600 file.conf` орындап, LAN шлюз қатынасын өшіріңіз де, `PreUp`/`PostUp` командаларын немесе AmneziaWG өрістерін алып тастаңыз. AmneziaWG үшін жоғарыдағы **Internet** (Интернет) қойындысының қадамдарын қолданыңыз.
- **Кілттерді құпия сақтау керек.** `.conf` файлын не оның кілттерін чатқа немесе ашық есептерге ешқашан жібермеңіз.

Бірдеңе істемей тұр ма? Жасанды интеллекттен сұраңыз немесе жобаға [Telegram](https://t.me/david1799) не [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) арқылы жазыңыз.
