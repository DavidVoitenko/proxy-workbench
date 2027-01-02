---
layout: guide
lang: pl
title: "Darmowy VPN na Linuksa bez rejestracji"
description: "Uruchom AppImage bez FUSE, zainstaluj przez pipx, włącz ikonę w zasobniku na Waylandzie i przywracaj ustawienia proxy w GNOME oraz KDE Plasma."
entrance: open
order: 64
---

# Darmowy VPN na Linuksa bez rejestracji

[English](free-vpn-linux.md)

Proxy Workbench możesz uruchomić bez konta i bez instalacji. W systemach Ubuntu, Debian, Fedora, Arch Linux, Linux Mint i openSUSE zacznij od pliku AppImage. Do otwarcia interfejsu wystarczy przeglądarka.

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.pl.html">Pobierz Proxy Workbench</a></p>

## Uruchom AppImage bez FUSE

1. Wybierz plik dla swojego procesora na [stronie pobierania](https://proxyworkbench.com/download.pl.html). Aby sprawdzić architekturę, uruchom `uname -m`. Wybierz x86_64 dla `x86_64` albo ARM64 dla `aarch64`.
2. Zapisz go w swoim folderze z prawem zapisu. W przykładach używamy nazwy `Workbench.AppImage`. Porównaj wynik `sha256sum Workbench.AppImage` z opublikowaną sumą kontrolną dla pobranego pliku.
3. Otwórz terminal w tym folderze i uruchom te polecenia jako zwykły użytkownik.

```sh
chmod u+x Workbench.AppImage
APPIMAGE_EXTRACT_AND_RUN=1 ./Workbench.AppImage
```

Pierwsze polecenie wystarczy uruchomić raz. Drugie rozpakowuje program na czas tego uruchomienia. Jeśli system ma FUSE, możesz otworzyć plik bezpośrednio. Dane zapisują się obok w folderze `Workbench.AppImage.profile`. Podczas przenoszenia zachowaj obie nazwy.

Wolisz instalację? Wypróbuj [instalator jednym poleceniem](connect.pl.md#one-command). Jeśli masz Pythona 3.11 lub nowszego i pipx, uruchom `pipx install proxy-workbench`, a potem `proxy-workbench`.

## Połącz się i przywróć ustawienia

1. W **GNOME** uruchom aplikację jak zwykle. Korzystaj ze zwykłego konta z prawem do zmiany ustawień GNOME. AppImage wymaga poleceń `gsettings` i `gdbus`.
2. W **KDE Plasma** proxy systemowe jest domyślnie wyłączone. Aby je włączyć, całkowicie zamknij aplikację i uruchom ją poniższym poleceniem. Dla pipx użyj `PROXY_WORKBENCH_SYSTEM_PROXY=1 proxy-workbench`.

   ```sh
   PROXY_WORKBENCH_SYSTEM_PROXY=1 APPIMAGE_EXTRACT_AND_RUN=1 ./Workbench.AppImage
   ```

3. Otwórz **Internet** i naciśnij **Połącz**. Przeczytaj ostrzeżenie. Aby używać wyłącznie własnych serwerów, wybierz **Tylko bez cudzych serwerów**. Operatorzy darmowych serwerów mogą widzieć otwierane adresy i niezaszyfrowane dane. [Przeczytaj o ryzyku](is-it-safe.pl.md).
4. **Rozłącz** przywraca poprzednie ustawienia. W KDE przy następnym uruchomieniu pomiń `PROXY_WORKBENCH_SYSTEM_PROXY=1`, aby zostawić tę opcję wyłączoną.

Proxy systemowe działa tylko w aplikacjach korzystających z ustawień HTTP i HTTPS pulpitu. Wyjątki dla stron pozostają bez zmian. Pozostałe aplikacje i zapytania DNS mogą nadal łączyć się bezpośrednio. KDE wymaga zwykłego folderu `~/.config` bez skonfigurowanego proxy ani zasad administratora. Uruchom ponownie aplikacje, które nadal używają starego adresu.

Po awarii osobny proces spróbuje przywrócić ustawienia. Jeśli ostrzeżenie nie znika, otwórz tę samą kopię aplikacji na tym samym koncie. Przy połączeniu przez **Brama** wybierz **Sprawdź przywracanie** (jeśli się pojawi), a potem **Przywróć poprzednie ustawienia**. Aplikacja zachowuje ręczne zmiany. Sprawdź je w ustawieniach sieci pulpitu.

## Cały komputer i uśpienie

Dla narzędzi terminala i aplikacji z własnymi ustawieniami otwórz **Internet → Wszystkie sposoby i ustawienia → [Cały komputer](whole-computer.pl.md)** i potwierdź okno systemowe. Potrzebne są `pkexec` i okno polkit. Uruchamiaj aplikację jako zwykły użytkownik. Jeśli działa inny VPN, sprawdź jego stan przed przełączeniem.

Sprawdź połączenie po wybudzeniu komputera albo zmianie Wi-Fi. Aby chronić się podczas przerw, włącz wcześniej **Nie wychodź do internetu, gdy połączenie zniknie**. Na serwerze bez ekranu zacznij od [pięciominutowej próby](linux-whole-system.pl.md). Jeśli masz plik WireGuard, zobacz [WireGuard na Linuksie z oknem](wireguard-linux-window.pl.md).

## Skieruj przez VPN tylko jedną aplikację

W ustawieniach trasy wybierz **Programy → Tylko te programy przez VPN**, dodaj plik programu i włącz **Cały komputer**. W terminalu przekaż `--device --only-app /path/to/program`. Pozostałe aplikacje i ich zapytania DNS łączą się bezpośrednio. [Przeczytaj o wyborze aplikacji](whole-computer.pl.md#tylko-niektóre-programy).

## Ikona w zasobniku na Waylandzie

Jeśli chcesz ikonę, zainstaluj pakiet poleceniem `pipx install --system-site-packages 'proxy-workbench[tray]'`. Pozwoli to aplikacji używać systemowych bibliotek Pythona. Potrzebujesz GTK 3, PyGObject, AppIndicator i panelu z obsługą StatusNotifier. W sekcji **Jak to działa** zaznacz **Pokaż ikonę w zasobniku systemowym** i naciśnij **Zastosuj**. Bez panelu ponownie otworzysz interfejs tym samym plikiem lub poleceniem.

## Aktualizacja i usuwanie

- Przed aktualizacją rozłącz się i zamknij aplikację. Zrób kopię zapasową pliku AppImage razem z folderem `.profile`. Aby zaktualizować ją w osobnym folderze, użyj [poleceń sprawdzających obie kopie](../program/portable.md#manage-a-linux-appimage-without-a-python-installation). Dla standardowej instalacji pipx uruchom `pipx upgrade proxy-workbench`.
- Przed usunięciem [przywróć ustawienia komputera](remove-the-app.pl.md). Potem usuń AppImage albo uruchom `pipx uninstall proxy-workbench`. Jeśli korzystałeś z instalatora jednym poleceniem, uruchom `curl -fsSL https://proxyworkbench.com/install.sh | sh -s -- --uninstall`. Dane możesz zostawić osobno.

## Jeśli się nie udało

- **AppImage się nie otwiera.** Sprawdź wolne miejsce i prawo do uruchamiania plików w folderze aplikacji oraz w folderze tymczasowym. Aby sprawdzić działanie offline, uruchom `APPIMAGE_EXTRACT_AND_RUN=1 ./Workbench.AppImage doctor --json --api-port 0 --gateway-port 0`.
- **Nie działają tylko nazwy stron.** Sprawdź, która usługa obsługuje DNS. Użyj `resolvectl status` dla systemd-resolved albo `nmcli device show` dla NetworkManager. Te polecenia tylko pokazują stan. Nie udostępniaj publicznie ich pełnego wyniku.
- **Darmowe serwery często się rozłączają.** Do regularnej pracy możesz podłączyć [własny serwer](own-server.pl.md).

Coś nie działa? Zapytaj AI albo napisz do nas na [Telegramie](https://t.me/david1799) lub [GitHubie](https://github.com/DavidVoitenko/proxy-workbench/discussions).
