---
layout: guide
lang: pl
title: "Puść cały system Linux przez jeden adres"
description: "Skieruj cały ruch systemu Linux przez jedno proxy lub serwer z próbnym uruchomieniem i sprawdzeniem."
entrance: expert
order: 36
---

# Puść cały system Linux przez jeden adres

[English](linux-whole-system.md)

Ustawienia proxy w przeglądarce sprawiają, że narzędzia w terminalu, usługi w tle i wiele programów dla Linuksa nadal łączy się bezpośrednio. Możesz puścić cały komputer z Linuksem przez jeden adres za pomocą gotowego polecenia i testu.

Na komputerze z pulpitem uruchamiaj aplikację jako zwykły użytkownik. W sekcji **Internet → Wszystkie sposoby i ustawienia** wybierz [Cały komputer](whole-computer.pl.md). System poprosi o zgodę przez polkit tylko dla części konfigurującej sieć.

Polecenia poniżej dotyczą serwera z systemową instalacją `proxy-workbench`. Nie uruchamiaj pliku AppImage jako root. Pełna ochrona (`--device --kill-switch`) wymaga jądra Linux 5.12 lub nowszego, obsługi nftables (`nf_tables`) oraz polecenia `ip`. Nie musisz ręcznie zmieniać reguł iptables. Automatyczny start wymaga `systemd`. Każdy użytkownik ma osobne klucze, więc w każdym kroku korzystaj z tego samego konta.

1. Zainstaluj składnik Mihomo dla roota: `sudo proxy-workbench unblock install`.
2. Zapisz swój adres (proxy typu `socks5://user:pass@host:port`, `http://...` lub link serwera typu `vless://...`, `wireguard://...`): `sudo proxy-workbench unblock add`, wklej wiersz i naciśnij Ctrl+D. Dla zwykłego proxy `host:port` bez schematu dodaj `--kind socks5` lub `--kind http`.
3. Najpierw uruchom pięciominutową próbę, aby wszystko wróciło samo w razie utraty dostępu:

   ```sh
   sudo proxy-workbench unblock up --device --own --kill-switch --try-minutes 5
   ```

   Przez SSH aplikacja znajduje port SSH i utrzymuje go otwarty. Jeśli nie może wykryć portu, dodaj `--open-port 22`. Po sprawdzeniu usuń `--try-minutes 5` (albo zamień `--own` na `--auto --agree` dla publicznych serwerów).
4. W drugim terminalu sprawdź stan i widoczny adres wyjściowy:

   ```sh
   sudo proxy-workbench unblock status
   curl -s https://www.cloudflare.com/cdn-cgi/trace | grep -E '^(ip|loc)='
   ```

5. Rozłącz się przez `Ctrl+C` lub `sudo proxy-workbench unblock down`. Aby uruchamiać usługę automatycznie z systemem Linux:

   ```sh
   sudo proxy-workbench unblock service --device --own --kill-switch | sudo tee /etc/systemd/system/proxy-workbench-vpn.service
   sudo systemctl daemon-reload
   sudo systemctl enable --now proxy-workbench-vpn.service
   ```

## Jeśli się nie udało

- **Działa inny VPN (WireGuard, Tailscale).** `--device` odmawia uruchomienia, aby nie przerwać tamtego tunelu; wyłącz go najpierw albo zaloguj się przez bezpośrednie SSH.
- **Root informuje, że nie ma kluczy.** Uruchomienie `add` bez `sudo` zapisało klucze na zwykłym użytkowniku; uruchom `sudo proxy-workbench unblock add`.
- **Port przychodzącej usługi musi pozostać otwarty.** Dodaj `--open-port PORT` (TCP na samym hoście; kontenery Docker pozostają zablokowane przez kill switch).
- **Więcej szczegółów.** Zobacz [Serwer Linux bez ekranu](../vpn/linux-server.md).

Coś nie działa? Zapytaj AI albo napisz do projektu na [Telegramie](https://t.me/david1799) lub [GitHubie](https://github.com/DavidVoitenko/proxy-workbench/discussions).
