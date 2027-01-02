---
layout: guide
lang: pl
title: "VPN dla całego domu: konsola, telewizor, iPhone"
description: "Połącz PlayStation, Xbox, Switch, Apple TV, telewizor lub telefon przez jeden kontener Docker na Linuksie, zmieniając tylko bramę i DNS."
entrance: open
order: 34
---

# VPN dla całego domu: konsola, telewizor, iPhone

[English](home-gateway.md)

## Czy to rozwiązanie jest dla mnie?

**Czego potrzebujesz:**

- Komputera z Linuksem, który działa cały czas i jest podłączony do routera **kablem Ethernet** (Raspberry Pi z 64-bitowym systemem, mini-komputer albo serwer NAS uruchamiający Docker z `macvlan`).
- Jądra Linuksa **4.11 lub nowszego**, `/dev/net/tun` oraz `nf_tables` (potrzebnego dla domyślnego trybu zamkniętego). Wiele starszych modeli NAS, w tym wiele modeli Synology, nie ma `/dev/net/tun` po ponownym uruchomieniu albo działa na jądrze 4.4 i nie spełnia tych wymagań. Najpierw sprawdź to na komputerze z Linuksem:

  ```sh
  uname -r; ls /dev/net/tun /proc/sys/net/ipv4/ip_unprivileged_port_start
  ```

  Wersja jądra musi być `4.11` lub wyższa i muszą istnieć obie ścieżki.
- Wi-Fi na komputerze z Linuksem nie działa w tym trybie (`macvlan` wymaga karty przewodowej), a Docker na Windows i Macu nie może nadać kontenerowi własnego adresu w sieci domowej.

**Kiedy lepszy będzie inny sposób:**

Jeśli nie masz stale włączonego komputera z Linuksem podłączonego kablem, brama Docker nie będzie dla Ciebie. Nadal możesz uruchomić [bramę sieciową na Macu lub Windows](#bez-linuksa-na-macu-lub-windows) dla wybranych urządzeń (HTTP i HTTPS z widoczną nazwą strony) albo użyć [trybu samego DNS dla telewizora](#jeśli-możesz-zmienić-tylko-dns), jeśli telewizor pozwala zmienić tylko DNS. Są też inne sposoby:

- [Xbox](xbox.pl.md): mobilny hotspot w Windows, kabel Ethernet z komputera z Windows albo router.
- [PlayStation](playstation.pl.md) i [Nintendo Switch](nintendo-switch.pl.md): proxy z telefonu z Androidem albo komputera.
- [Android TV i Google TV](android-tv.pl.md): zainstaluj Workbench VPN bezpośrednio na telewizorze.
- Samsung, LG i Apple TV: kabel HDMI, klonowanie całego ekranu albo router ([telewizor, konsola albo router](tv-console-router.pl.md)).

Na tym komputerze z Linuksem uruchamiasz jeden kontener, a na urządzeniu zmieniasz tylko **IP**, **Bramę** i **DNS**. Na konsoli ani telewizorze nic nie instalujesz, a router zostaje bez zmian.

> **Uczciwie o ograniczeniach:** darmowe serwery należą do nieznajomych, a ich właściciele widzą, jakie strony otwierasz w domu (banki, usługi płatnicze, konta sprzedawców i serwisy państwowe [z naszej listy](../vpn/finance-domain-sources.md) łączą się bezpośrednio, jeśli nie włączysz ukrywania adresu). Darmowe serwery sprawdzają się w sklepie, do filmów i pobierania, **nie** do gier online ze znajomymi: są za wolne i często nie przepuszczają UDP. Do gry online lub codziennego użycia w domu lepszy jest [Twój własny serwer](i-have-a-key.pl.md).

### Jeśli możesz zmienić tylko DNS

Na komputerze Mac lub Windows możesz uruchomić mały tryb samego DNS dla telewizora, który pozwala zmienić tylko DNS:

```sh
python -m proxy_workbench.vpn.home.desktop tv --host 192.168.1.10 --device 192.168.1.60 --port 19101 --site example.com --router-dns 192.168.1.1 --allow-direct
```

Jak to działa:

- Odpowiedzi dostają tylko urządzenia wskazane przez `--device`. To nie jest otwarty serwer DNS, a każde żądanie ma ścisłe limity rozmiaru i liczby zapytań.
- Dla każdej strony wymienionej w `--site` (i jej poddomen) DNS odpowiada adresem tego komputera oraz odrzuca skróty IPv6 i HTTPS/SVCB.
- Połączenia HTTPS z widoczną nazwą strony (SNI) są przekazywane bez zmian przez stały port Twojego osobistego serwera (`--port`). Ten port musi wskazywać na Twój własny serwer TLS, Reality lub WireGuard z wyłączonym ukrywaniem adresu i włączoną pojedynczą ochroną.
- Pozostałe strony i ich zapytania DNS idą bezpośrednio przez `--router-dns`. Musisz podać `--allow-direct`, aby jawnie to potwierdzić.

Uczciwe ograniczenia:

- Obsługiwany jest tylko HTTPS z widoczną nazwą strony. Szyfrowane ClientHello (ECH) oraz aplikacje z własnym DNS nie są przechwytywane.
- Jeśli włączona jest silniejsza ochrona (odcinanie internetu przy zerwaniu połączenia, ukrywanie adresu, podwójna ochrona lub Tor), program nie uruchomi się.
- Aby wrócić do zwykłych ustawień, zatrzymaj polecenie klawiszami `Ctrl+C` i przestaw DNS telewizora z powrotem na **Automatycznie**.

W kontenerze Docker na Linuksie nadal nie ma trybu samego DNS. Możesz też [użyć routera z własnym serwerem](home-router.pl.md). Dla aplikacji z polami proxy, użytkownika i hasła zobacz [Home Assistant](home-assistant-vpn.pl.md).

### Jeśli korzystasz ze Starlink

Potrzebujesz portu Ethernet w routerze albo zgodnego adaptera. Podłącz komputer kablem. Telewizor musi mieć do niego dostęp w tej samej sieci domowej. Odizolowana sieć gościnna może uniemożliwić otwarcie strony sprawdzającej. Użyj adresów ze swojej sieci, jak pokazano poniżej. Zostaw router w zwykłym trybie. Nie trzeba włączać trybu Bypass ani otwierać portów dla internetu.

## Konfiguracja

1. Pobierz [compose.gateway.yml](../../compose.gateway.yml) do folderu na komputerze z Linuksem podłączonym kablem (Raspberry Pi, mini-komputer albo zgodny NAS).
2. Utwórz obok plik `.env` ze swoją przewodową kartą sieciową, podsiecią domową, adresem routera i wolnym adresem dla kontenera (wartości wpisz w pojedynczych cudzysłowach):

   ```sh
   PW_NET_CARD='eth0'
   PW_NET_SUBNET='192.168.1.0/24'
   PW_NET_ROUTER='192.168.1.1'
   PW_NET_ADDRESS='192.168.1.250'
   PW_VPN_STRANGERS='yes'
   ```

   Polecenie `ip route` na tym komputerze pokazuje te liczby. W wierszu `default via 192.168.1.1 dev eth0` adres routera jest po `via`, a karta po `dev`. `PW_NET_CARD` musi być przewodowym interfejsem Ethernet połączonym z routerem kablem, nie Wi-Fi. Dla kontenera wybierz adres, którego nikt nie używa, najlepiej pod koniec podsieci.

   Masz klucz lub subskrypcję? Wpisz ją w `PW_VPN_KEY='...'` i usuń `PW_VPN_STRANGERS`.
3. Uruchom kontener: `docker compose -f compose.gateway.yml up -d`.
4. Poczekaj, aż `docker compose -f compose.gateway.yml ps` pokaże `healthy`.
5. Wyświetl dokładne liczby i kroki dla każdego urządzenia oraz kraj i opóźnienie używanego serwera:

   ```sh
   docker compose -f compose.gateway.yml exec vpn python -m proxy_workbench.vpn.container steps
   ```

6. Na PlayStation, Xbox, Switch, Apple TV, telewizorze (Android TV, Google TV, Samsung lub LG), iPhonie, Androidzie albo komputerze z Windows otwórz ustawienia sieci, wybierz **Ręcznie** (lub **Statyczny**) dla IP i DNS i wpisz wszystkie cztery wartości z powyższego polecenia: adres IP urządzenia, maskę podsieci (lub długość prefiksu), bramę (router) i DNS. Na iPhonie najpierw naciśnij **Zapisz** w **Konfiguruj IP**, potem otwórz **Konfiguruj DNS**, usuń stare wpisy, dodaj adres DNS i naciśnij **Zapisz**.

## Kroki dla telewizora

Nazwy pozycji w menu mogą się nieco różnić zależnie od modelu i roku. Wpisz cztery liczby wypisane przez polecenie `steps` (adres IP urządzenia, maskę podsieci lub długość prefiksu, bramę i DNS). Zarówno **Brama**, jak i **DNS** dostają adres kontenera.

- **Android TV / Google TV:** jeśli telewizor pozwala instalować pliki APK, prościej jest zainstalować [Workbench VPN bezpośrednio na telewizorze](android-tv.pl.md), bez komputera z Linuksem. Aby zamiast tego użyć bramy domowej, otwórz **Ustawienia → Sieć i internet → Twoja sieć Wi-Fi lub Ethernet → Ustawienia IP → Statyczny**. Wpisz adres IP urządzenia, bramę, długość prefiksu (na przykład `24`) i DNS 1.
- **Samsung (Tizen):** otwórz **Ustawienia → Ogólne (lub Połączenie) → Sieć → Stan sieci → Ustawienia IP**. Zmień **Ustawienie IP** na **Wprowadź ręcznie** (oraz **Ustawienie DNS** na **Wprowadź ręcznie**, jeśli jest pokazane osobno), a potem wpisz Adres IP, Maskę podsieci, Bramę i Serwer DNS.
- **LG (webOS):** otwórz **Ustawienia (ikona koła zębatego) → Wszystkie ustawienia → Ogólne → Sieć** (w starszych webOS: **Wszystkie ustawienia → Sieć**). Wybierz **Połączenie przewodowe (Ethernet)** albo **Połączenie Wi-Fi → Inne ustawienia sieci → Zaawansowane ustawienia Wi-Fi → Edytuj**. Wyłącz **Ustaw automatycznie**, wpisz Adres IP, Maskę podsieci, Bramę i Serwer DNS, a potem wybierz **Połącz**.
- **Roku:** brama nie zadziała tutaj. [Konfiguracja sieci Roku](https://support.roku.com/en-us/article/connect-to-wifi) pyta tylko o połączenie przewodowe lub Wi-Fi, sieć i hasło, bez pól na bramę ani DNS. Użyj routera z własnym serwerem albo [hotspotu z Windows](tv-samsung-lg.pl.md#through-a-windows-computer).

## Czy moja konsola naprawdę korzysta z VPN?

**Na urządzeniu z przeglądarką** (telewizor, telefon, komputer) otwórz `http://` i adres kontenera, na przykład `http://192.168.1.250`. Po kilku sekundach strona pokaże jeden z komunikatów:

- *To urządzenie korzysta z VPN*, z krajem i opóźnieniem.
- *To urządzenie nie korzysta z VPN*, oraz co wpisać.
- *Żaden serwer teraz nie działa*, oraz czy urządzenie jest zablokowane, czy łączy się bezpośrednio.

Strona ma tylko charakter informacyjny. Nie ma na niej nic do klikania i otwiera się wyłącznie dla urządzeń mogących korzystać z kontenera.

Zielony znacznik „VPN działa” pojawia się, gdy przeglądarka otworzy wewnętrzną stronę bramy zarówno po adresie, jak i po nazwie, a brama jest połączona z VPN. To sprawdza konfigurację przeglądarki. Nie zweryfikuje każdej aplikacji ani IPv6. Aby udostępnić wynik, przytnij zrzut ekranu tylko do ramki ze znacznikiem i trzema krokami. Adres urządzenia zostanie poza nią.

**Dla konsoli bez przeglądarki** zapytaj kontener, jaką drogą łączyło się każde urządzenie w ciągu ostatnich dziesięciu minut:

```sh
docker compose -f compose.gateway.yml exec vpn python -m proxy_workbench.vpn.container devices
```

```text
Now: the VPN works, delay 48 ms.

Devices of the last 10 minutes:

  Device         Through the VPN   Directly    Refused
  192.168.1.50   5 s ago           -           -
  192.168.1.70   -                 1 min ago   -   (always directly)
  192.168.1.99   -                 -           2 min ago
```

Adres konsoli znajdziesz w jej ustawieniach sieci. Otwórz na niej sklep i sprawdź ponownie: czas w kolumnie **Through the VPN** powinien być świeży. **Refused** może też oznaczać połączenie bez szyfrowania: przy darmowych serwerach kontener je zatrzymuje, bo właściciel serwera mógłby je odczytać. Lista zostaje w pamięci kontenera przez dziesięć minut i nie zawiera adresów stron.

## Różne reguły dla różnych urządzeń

Wszystkie ustawienia trafiają do pliku `.env`. Urządzenie wskazuje się po jego adresie, kilka rozdziela przecinkami. Nadaj więc takiemu urządzeniu **stały adres**: wpisz go ręcznie na urządzeniu albo zarezerwuj w routerze. Po zmianie uruchom `docker compose -f compose.gateway.yml up -d`.

### Telewizor działa dalej, gdy VPN przestanie działać

```sh
PW_VPN_DIRECT_WHEN_DOWN='192.168.1.70'
```

Dopóki serwer działa, telewizor idzie przez VPN jak wszystkie inne urządzenia. Gdy żaden serwer nie działa, telewizor łączy się z internetem bezpośrednio, a pozostałe urządzenia zostają zablokowane. Zmiana zajmuje do około minuty, a gdy tylko serwer wróci, telewizor znów idzie przez niego. Podczas połączenia bezpośredniego strony widzą Twój prawdziwy adres, a to, co jest zablokowane u Ciebie, się nie otwiera.

Urządzenie znajdujące się również w `PW_VPN_DEVICES` zostaje zablokowane: ta lista oznacza „tylko przez VPN”. Gdy sam kontener jest wyłączony, żadne urządzenie korzystające z niego nie ma internetu.

### Tryb dla dzieci

```sh
PW_VPN_KIDS='192.168.1.60, 192.168.1.61'
```

Dla tych urządzeń kontener blokuje strony dla dorosłych: około 48 000 nazw z publicznej [listy Stevena Blacka](https://github.com/StevenBlack/hosts) wraz z ich poddomenami. Listę pobiera przez VPN i odnawia raz w tygodniu. Jeśli odnowienie się nie powiedzie, zostaje stara lista. Jeśli nie ma żadnej listy, jak przy pierwszym uruchomieniu, te urządzenia zostają **bez internetu**, dopóki lista się nie pobierze.

**To pomoc, nie gwarancja.** Kontener zna tylko nazwy z listy, więc nowa strona przejdzie, tak samo jak obrazki w wyszukiwarce, komunikatorach i mediach społecznościowych. Dziecko może to obejść przez internet mobilny, inny VPN albo proxy na urządzeniu, inny adres lub bramę w ustawieniach sieci, włączone w routerze IPv6 albo przeglądarkę ukrywającą nazwy stron. Kontener nie może też włączyć filtra rodzinnego usługi DNS dla jednego urządzenia, bo używa jednego DNS dla wszystkich. Włącz też kontrolę rodzicielską na telefonie, konsoli lub telewizorze.

### Mniej reklam

```sh
PW_VPN_BLOCK_ADS='yes'
```

Dla wszystkich urządzeń kontener blokuje nazwy reklam i elementów śledzących za pomocą tej samej listy co przełącznik **Blokuj reklamy i elementy śledzące** w aplikacji na komputerze. Pomaga to na telewizorach, gdzie nie da się zainstalować blokera reklam. Reklamy pochodzące z tego samego adresu co wideo, na przykład w YouTube, zostają. Jeśli jakaś aplikacja przestanie działać, usuń ten wiersz.

### Gry

```sh
PW_VPN_UDP='yes'
```

Gry i rozmowy głosowe wymagają UDP, a wiele darmowych serwerów go nie przepuszcza. Z tym ustawieniem kontener po połączeniu sprawdza do ośmiu działających serwerów i zostawia ten, który przepuszcza UDP z najmniejszym opóźnieniem. Zajmuje to około pół minuty i pobieranie może się wtedy przerwać. Kontener nie zmienia serwera, gdy ktoś gra. `devices` i `steps` pokazują opóźnienie.

## Sprawdź IPv6

Kontener obsługuje wyłącznie IPv4. Jeśli router przydziela IPv6, urządzenia zachowują adres IPv6 i DNS IPv6 routera, więc część ruchu idzie prosto przez router z pominięciem VPN, nawet gdy żaden serwer VPN nie działa.

- **Jak to rozpoznać:** szczegóły sieci urządzenia pokazują adres IPv6 lub DNS IPv6 (długie adresy z dwukropkami `:`), strona sprawdzająca IP pokazuje Twój zwykły adres lub kraj zamiast kraju VPN albo strony nadal się otwierają, gdy żaden serwer VPN nie odpowiada.
- **Jak to naprawić:** najpierw wyłącz IPv6 w ustawieniach routera (większość telewizorów, konsol i telefonów nie ma własnego przełącznika IPv6). W Windows możesz też wyłączyć **Protokół internetowy w wersji 6 (TCP/IPv6)** we właściwościach karty sieciowej.

## Bez Linuksa: na Macu lub Windows

Jeśli nie masz stale włączonego komputera z Linuksem, możesz uruchomić bramę sieciową IPv4 w oknie terminala na zwykłym Macu lub komputerze z Windows dla wybranych urządzeń:

```sh
python -m proxy_workbench.vpn.home.desktop gateway --host 192.168.1.10 --device 192.168.1.60 --port 19101 --ipv4-only
```

- `--host` to adres tego komputera w prywatnej sieci domowej (nie publiczne Wi-Fi ani karta wirtualna).
- `--device` to adres każdego urządzenia, które może korzystać z bramy (powtórz `--device` dla kolejnych, maksymalnie 16).
- `--port` to stały port osobistego serwera otwarty w Proxy Workbench (Twój własny serwer TLS, Reality lub WireGuard, nigdy cudzy serwer).
- `--ipv4-only` potwierdza, że IPv6 na urządzeniu jest wyłączone.

Co pozostaje bezpieczne:

- Program nie zmienia tras, reguł zapory, systemowego proxy ani ARP na tym komputerze i nie włącza przekazywania pakietów. Udostępnianie internetu musi być wyłączone.
- Gdy zatrzymasz go klawiszami `Ctrl+C` albo gdy program się zawiesi, sieć tego komputera zostaje dokładnie taka jak wcześniej.
- Jeśli port serwera VPN przestanie działać, zmieni się albo stanie się niedostępny, brama zatrzyma się i nie wyśle ruchu internetowego urządzenia bezpośrednio.

Czego potrzebujesz i uczciwe ograniczenia:

- Porty 53, 80 i 443 muszą być wolne na `--host` (w macOS użycie portów poniżej 1024 wymaga uprawnień administratora, na przykład `sudo`).
- Ten tryb obsługuje wyłącznie IPv4 HTTP i HTTPS z widoczną nazwą strony (SNI). UDP, gry online i ukryte SNI (ECH) nie są obsługiwane.
- Na każdym urządzeniu wybierz **Ręcznie** (lub **Statyczny**) dla IPv4. Zostaw jego własny adres IP i maskę podsieci. Ustaw tylko **Bramę** i **DNS** na adres komputera (`--host`). Aby przywrócić urządzeniu zwykły internet, przestaw jego IP i DNS z powrotem na **Automatycznie**.

## Ruch nocny urządzeń domowych

Możesz sprawdzić, które urządzenie domowe ile danych pobiera między północą a 06:00 i dokąd. Dane są liczone wyłącznie w pamięci tego komputera. Ta opcja jest domyślnie wyłączona, pamięta dane najwyżej przez 24 godziny (lub do następnego dnia kalendarzowego), ma limit 512 wierszy, nigdy nie zapisuje niczego do pliku i nie wysyła nic na zewnątrz. Działa tylko w trybie bramy dla całego domu, nie w trybie samego DNS dla telewizora.

- Na Macu lub Windows dodaj `--night` do powyższego polecenia `gateway`. Podsumowanie wyświetli się po naciśnięciu `Ctrl+C`.
- W bramie Docker na Linuksie uruchom kontener poleceniem `python -m proxy_workbench.vpn.home.night --gateway`, a bieżące podsumowanie odczytaj poleceniem `python -m proxy_workbench.vpn.home.night show`.

## Gdy serwer przestanie działać i jak wrócić

Kontener musi działać przez cały czas, gdy urządzenia z niego korzystają. W domyślnym trybie zamkniętym blokada działa od pierwszej chwili uruchomienia kontenera (poza sekundą lub dwiema na start): gdy żaden serwer VPN nie odpowiada, ruch **IPv4** z tych urządzeń zatrzymuje się zamiast wychodzić bezpośrednio. Przy wyłączonym IPv6 na routerze lub urządzeniu nic nie wychodzi bezpośrednio.

Aby przywrócić urządzeniu zwykły internet, przestaw jego ustawienia IP i DNS z powrotem na **Automatycznie** (na LG: ponownie włącz **Ustaw automatycznie**).

Tylko telewizor ma działać dalej czy wszystkie urządzenia? Zobacz [Telewizor działa dalej, gdy VPN przestanie działać](#telewizor-działa-dalej-gdy-vpn-przestanie-działać). `PW_VPN_WHEN_DOWN='direct'` pozwala wszystkim urządzeniom łączyć się bezpośrednio.

Wszystkie ustawienia i działanie wewnątrz: [wdrożenie Docker](../automation/docker.md#home-gateway).

Coś nie działa? Zapytaj AI albo napisz do projektu na [Telegramie](https://t.me/david1799) lub [GitHubie](https://github.com/DavidVoitenko/proxy-workbench/discussions).
