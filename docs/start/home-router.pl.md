---
layout: guide
lang: pl
title: "Przygotuj plik dla routera pod własny serwer VPN"
description: "Utwórz profil WireGuard dla sześciu rodzin routerów albo profil VLESS dla OpenClash. Sprawdź plik offline i zachowaj możliwość cofnięcia zmian."
entrance: open
order: 34.1
---

# Przygotuj plik dla routera pod własny serwer VPN

[English](home-router.md)

Potrzebujesz [własnego serwera](own-server.pl.md) i osobnego profilu klienta dla routera. Nie używaj jednocześnie tego samego klienta WireGuard na telefonie. Nie umieszczaj darmowych publicznych list na routerze. Polecenie przyjmuje jeden lokalny plik i nie może sprawdzić, kto jest właścicielem serwera.

## Przygotuj plik

1. **Najpierw zapisz kopię zapasową na komputerze.** Zanotuj obecne ustawienia DNS, trasy, reguły urządzeń i ustawienia VPN. Na czas testów korzystaj z przewodowego połączenia z routerem. Użyj nowej nazwy profilu.
2. Na Linuksie lub macOS z zainstalowanym Proxy Workbench zapisz swój osobisty profil jako `input.conf` w prywatnym folderze lokalnym. Limit to 16 KiB. Użyj zwykłego pliku i nie podawaj klucza w wierszu poleceń.
3. Wybierz nazwę z pierwszej kolumny poniżej. Na przykład dla Keenetic uruchom

   ```sh
   chmod 600 input.conf
   python -m proxy_workbench.vpn.home_router --own-server keenetic input.conf router-kit
   ```

4. Otwórz `router-kit/steps.txt` przed importem. Program sprawdza profil offline, zapisuje plik do importu z uprawnieniami `0600` i nie zmienia ustawień routera. Za każdym razem wybieraj nowy folder. Zachowaj folder i kopię zapasową wyłącznie dla siebie.

WireGuard wymaga standardowego pliku klienta z jednym interfejsem, jednym peerem, jednym adresem IPv4 oraz `AllowedIPs = 0.0.0.0/0`. Jeśli podasz adres IPv6, dodaj razem z nim `::/0`. Profil wyłącznie IPv4 może również zawierać `::/0`, aby ruch IPv6 nie omijał tunelu. Skrypty, domeny wyszukiwania, AmneziaWG i nakładające się trasy są odrzucane. Program zapisuje czysty plik `home.conf` i ponownie go analizuje. Przed importem sprawdź, czy Twój model obsługuje IPv6, DNS i dodatkowe pola.

VLESS dotyczy `openwrt` z [OpenClash](https://github.com/vernesong/OpenClash) i zgodnym jądrem Mihomo. Zapisz w pliku wejściowym pojedynczy link VLESS ze sprawdzaniem certyfikatu TLS lub Reality. Polecenie utworzy `home.yaml`. W OpenClash użyj **Config Manage → Upload**. Przed włączeniem sprawdź ustawienia routingu i DNS. To osobny pakiet dla OpenWrt. Żadna inna pozycja z tabeli nie obsługuje VLESS w tym poleceniu.

## Gdzie zaimportować WireGuard

Skorzystaj z poradnika producenta dla swojego modelu. Jeśli brakuje wskazanego klienta lub opcji importu, zatrzymaj się tutaj.

| Nazwa | Import i routing |
| --- | --- |
| `openwrt` | [OpenWrt](https://openwrt.org/docs/guide-user/services/vpn/wireguard/client) z [LuCI WireGuard](https://github.com/openwrt/luci/blob/master/protocols/luci-proto-wireguard/htdocs/luci-static/resources/protocol/wireguard.js). W Sieć → Interfejsy dodaj interfejs WireGuard VPN o nazwie `pwhome`. Użyj opcji Load configuration. Sprawdź strefę zapory, przekazywanie i Route Allowed IPs. Trasa domyślna może wpłynąć na wszystkie urządzenia w domu. |
| `keenetic` | [KeeneticOS](https://support.keenetic.com/peak/kn-2710/en/16937-wireguard-vpn.html) z WireGuard. W Inne połączenia → WireGuard wybierz Import z pliku. Sprawdź [dostęp do internetu przez tunel](https://support.keenetic.com/peak/kn-2710/en/21424-internet-access-through-a-wireguard-vpn-tunnel.html) i priorytety połączeń. |
| `mikrotik` | [RouterOS](https://manual.mikrotik.com/docs/virtual-private-networks/wireguard/) z `wg-import config-file`. Prześlij `home.conf` do Files, a potem użyj polecenia importu z `steps.txt`. Usuń przesłany plik po imporcie. Sprawdź adres interfejsu, trasy, zaporę i źródłowy NAT. Sam import nie kieruje jeszcze telewizora przez VPN. |
| `asus-merlin` | [Asuswrt-Merlin](https://www.asuswrt-merlin.net/changelog) z WireGuard Client. W VPN → VPN Client wybierz WireGuard, zaimportuj plik i ustaw regułę urządzenia w VPN Director. |
| `gl-inet` | [GL.iNet firmware 4](https://docs.gl-inet.com/router/en/4/interface_guide/wireguard_client/). W VPN → WireGuard Client dodaj profil ręcznie i prześlij plik. Wybierz profil i urządzenia w VPN Dashboard. |
| `fritzbox` | [FRITZ!OS z importem WireGuard od dostawcy](https://fritz.com/en/apps/knowledge-base/FRITZ-Box-7590/3688_Setting-up-a-WireGuard-connection-to-a-VPN-provider-in-the-FRITZ-Box/). W Internet → Permit Access → VPN (WireGuard) dodaj połączenie sieciowe. Wybierz istniejącą konfigurację dla strony zdalnej i zaimportuj plik. Sprawdź, które urządzenia będą z niego korzystać. |

## Sprawdź i cofnij

Przed włączeniem sprawdź ustawienia DNS, IPv6 i opcję blokowania ruchu po zerwaniu tunelu. Bez niej router może wysyłać ruch bezpośrednio. Jeśli możesz, zacznij od jednego urządzenia. [Sprawdź jego adres](check-connection.pl.md) i upewnij się, że nowa strona przestaje się ładować po rozłączeniu serwera VPN.

Aby cofnąć zmiany, usuń nową regułę urządzenia, wyłącz i usuń nowy profil, a potem przywróć pierwotne trasy, zaporę i ustawienia DNS. W OpenWrt `ifdown pwhome` zatrzymuje tylko interfejs utworzony pod tą nazwą. W OpenClash zatrzymaj pakiet i przywróć poprzedni plik oraz tryb. Na MikroTiku przed wyłączeniem sprawdź nazwę interfejsu. Przywrócenie pełnej kopii zapasowej cofa też późniejsze zmiany i uruchamia router ponownie. Najpierw przeczytaj osobne kroki w `steps.txt`.

Coś nie działa? Zapytaj AI albo napisz do projektu na [Telegramie](https://t.me/david1799) lub [GitHubie](https://github.com/DavidVoitenko/proxy-workbench/discussions).
