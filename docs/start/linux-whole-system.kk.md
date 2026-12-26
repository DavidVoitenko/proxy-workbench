---
layout: guide
lang: kk
title: "Бүкіл Linux жүйесін бір мекенжай арқылы жіберу"
description: "Бүкіл Linux жүйесін сынақ пен тексеру арқылы бір прокси не сервер мекенжайынан өткізіңіз."
entrance: expert
order: 36
---

# Бүкіл Linux жүйесін бір мекенжай арқылы жіберу

[English](linux-whole-system.md)

Браузердің прокси баптаулары терминал құралдарын, фондық қызметтерді және көптеген Linux қолданбаларын тікелей қалдырады. Дайын команда мен тексеру арқылы бүкіл Linux машинасын бір мекенжайдан өткізуге болады.

Толық қорғаныс (`--device --kill-switch`) root атынан істейді және Linux ядросының 5.12 не одан жаңа нұсқасын қажет етеді (автоматты іске қосу үшін `systemd` керек). Әр пайдаланушы кілттерін бөлек сақтайды, сондықтан әр қадамда `sudo` қалдырыңыз.

1. Root үшін Mihomo компонентін орнатыңыз: `sudo proxy-workbench unblock install`.
2. Мекенжайыңызды сақтаңыз (`socks5://user:pass@host:port`, `http://...` сияқты прокси немесе `vless://...`, `wireguard://...` сияқты сервер сілтемесі): `sudo proxy-workbench unblock add`, жолды қойып, Ctrl+D басыңыз. Схемасы жоқ қарапайым `host:port` проксиі үшін `--kind socks5` не `--kind http` қосыңыз.
3. Қолжетімділіктен айырылсаңыз бәрі өзі қайтып келуі үшін алдымен бес минуттық сынақтан бастаңыз:

   ```sh
   sudo proxy-workbench unblock up --device --own --kill-switch --try-minutes 5
   ```

   SSH арқылы кіргенде қолданба SSH портын тауып, қолжетімді күйде қалдырады. Портты анықтай алмаса, `--open-port 22` қосыңыз. Тексергеннен кейін `--try-minutes 5` бөлігін алып тастаңыз (немесе ашық серверлер үшін `--own` орнына `--auto --agree` қойыңыз).
4. Екінші терминалда күйін және көрінетін шығу мекенжайын тексеріңіз:

   ```sh
   sudo proxy-workbench unblock status
   curl -s https://www.cloudflare.com/cdn-cgi/trace | grep -E '^(ip|loc)='
   ```

5. `Ctrl+C` немесе `sudo proxy-workbench unblock down` арқылы ажыратыңыз. Linux-пен бірге автоматты іске қосу үшін:

   ```sh
   sudo proxy-workbench unblock service --device --own --kill-switch | sudo tee /etc/systemd/system/proxy-workbench-vpn.service
   sudo systemctl daemon-reload
   sudo systemctl enable --now proxy-workbench-vpn.service
   ```

Терезесі бар Linux жұмыс үстелінде оның орнына **Internet → All ways and settings → Entire computer** (Интернет → Барлық тәсілдер мен баптаулар → Бүкіл компьютер) қосқышын қосыңыз (`polkit`/`pkexec` керек; [VPN арқылы не өтетінін таңдау](whole-computer.kk.md) бетін қараңыз).

## Істемесе

- **Басқа VPN (WireGuard, Tailscale) белсенді.** Сол туннель бұзылмауы үшін `--device` бас тартады; алдымен оны өшіріңіз не тікелей SSH арқылы кіріңіз.
- **Root кілт жоқ дейді.** `add` командасын `sudo`-сыз іске қосу кілттерді қалыпты пайдаланушыға сақтады; `sudo proxy-workbench unblock add` іске қосыңыз.
- **Кіріс қызмет порты ашық қалуы керек.** `--open-port PORT` қосыңыз (тек хосттың өзіндегі TCP; Docker контейнерлері kill switch арқылы бұғатталған күйде қалады).
- **Толығырақ.** [Экраны жоқ Linux сервері](../vpn/linux-server.md) бетін қараңыз.

Бірдеңе істемей тұр ма? Жасанды интеллекттен сұраңыз немесе жобаға [Telegram](https://t.me/david1799) не [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions) арқылы жазыңыз.
