---
layout: guide
lang: pl
title: "Zdalny dostęp do domowego komputera"
description: "Zdalny dostęp do domowego komputera: Moonlight, Steam Link, TCP. Zostaw komputer włączony. Przy CGNAT może być potrzebny pośrednik."
entrance: open
order: 34.4
---

# Zdalny dostęp do domowego komputera

[English](home-pc-remote.md)

| Profil | Dozwolone porty | Co pozostaje zamknięte |
| --- | --- | --- |
| `desktop` | TCP `3389` (albo własny port, np. `5900` dla VNC) | Wszystkie inne porty, sieć domowa, internet |
| `files` | TCP `22` (albo własny port, np. `445` dla SMB) | Wszystkie inne porty, sieć domowa, internet |
| `single` | Jeden wybrany port (`tcp`, `udp` albo `both`) | Wszystkie inne porty, sieć domowa, internet |
| `moonlight` | TCP `47984, 47989, 48010`; UDP `47998, 47999, 48000` | Wszystkie inne porty, sieć domowa, internet |
| `steam_link` | TCP `27036`; UDP `27031, 27036` | Wszystkie inne porty, sieć domowa, internet |

Moonlight · `--preset moonlight` → `10.66.0.1`

Steam Link · `--preset steam_link` → `10.66.0.1`

TCP · `--preset single --port 3389 --protocol tcp`

## Zarządzanie z okna aplikacji

Otwórz **Internet → Wszystkie sposoby i ustawienia → Komputer domowy z innego miasta** (albo wyszukaj **Komputer domowy** na stronie **Narzędzia**).

1. **Domyślnie zamknięte.** Dopóki nie sprawdzisz podglądu i nie włączysz dostępu, aplikacja nie tworzy pliku danych i nie otwiera żadnych portów.
2. **Wybierz, co otworzyć:** pulpit (`RDP · TCP 3389` albo `VNC · TCP 5900`), pliki (`SFTP / SSH · TCP 22` albo `SMB · TCP 445`), **Moonlight**, **Steam Link** albo jeden własny port (`TCP`, `UDP` lub oba).
3. **Ustaw wymagany czas wygaśnięcia.** Nie można włączyć dostępu bez czasu działania od 1 godziny do 30 dni (720 godzin). Po tym czasie aplikacja cofa dostęp urządzenia, a Ty sam usuwasz je z WireGuard (krok 7).
4. **Sprawdź podgląd.** Wybierz **Zobacz, co się zmieni**, sprawdź porty, czas działania, uwagę o NAT i to, co widzą inni (Twój dostawca widzi adres domowy i bezpośrednie połączenie poza bieżącym VPN, a ruch wewnątrz WireGuard pozostaje zaszyfrowany). Następnie wybierz **Włącz dostęp i uzyskaj kod**.
5. **Połącz drugie urządzenie.** Wyślij jednorazowy kod prywatnie albo wybierz **Przygotuj profil WireGuard** i zaimportuj plik `.conf` (lub kod QR) w WireGuard na drugim urządzeniu. Możesz też użyć gotowego kodu jednorazowego z terminala w sekcji **Aktywuj istniejący kod jednorazowy**.
6. **Zamknij pozostałe porty i uruchom tunel w domu.** Wybierz **Profil dla tego komputera**. Najpierw w zaporze tego komputera zezwól tylko na wybrane porty dla adresów `10.66.0.0/24`, a potem zastosuj profil w WireGuard. Sam WireGuard nie ogranicza portów. Bez tej reguły drugie urządzenie zobaczy wszystko, co ten komputer udostępnia w sieci.
7. **Wyłącz dostęp.** **Rozłącz** cofa dostęp jednego urządzenia, a **Wyłącz dostęp** cofa dostęp wszystkich. Działający tunel WireGuard o tym nie wie — wyłącz go ręcznie albo zastosuj nowy profil dla tego komputera. Zrób to samo, gdy upłynie czas. Lista pokazuje, które urządzenia czekają na aktywację i które mają ważny dostęp. Połączenia przez samego WireGuard nie są tam widoczne — zobaczysz je w aplikacji WireGuard.

Aktywne tryby ochrony (odcinanie internetu przy zerwaniu połączenia, „Zawsze ukrywaj mój adres”, podwójna ochrona lub Tor) powodują, że aplikacja odmawia nowego dostępu i zatrzymuje własną sesję. Tunel uruchomiony w WireGuard wyłącz tam samodzielnie. Za NAT dostawcy bezpośrednie połączenia przychodzące mogą nie działać — w takiej sytuacji użyj własnego dostępnego serwera pośredniczącego (`HOST:PORT`).

## Z terminala

### 1. WireGuard · UDP 51820

Zostaw domowy komputer włączony i nie pozwól mu się uśpić. Zastąp HOST adresem WireGuard dostępnym z zewnątrz. Przy CGNAT może być potrzebny gotowy serwer pośredniczący (`--relay HOST:PORT` zamiast `--endpoint`). Podgląd sprawdza dane wejściowe bez otwierania portów i bez testowania dostępności. Bez podanego adresu domyślnie używany jest adres lokalny tego komputera.

```sh
proxy-workbench peers presets
proxy-workbench peers preview --preset moonlight --endpoint HOST:51820
```

### 2. CODE → WireGuard

Na tym samym komputerze domowym i z tym samym folderem danych w ciągu dwóch minut zastąp CODE kodem potwierdzenia z podglądu. Uruchom oba polecenia po kolei. Gdy drugie polecenie czeka na dane, wklej jednorazowe zaproszenie. Domyślnie wygasa ono po 15 minutach.

```sh
proxy-workbench peers invite --confirm CODE
proxy-workbench peers claim --ticket-stdin
```

Prześlij prywatnie tylko wynikowy profil klienta na drugie urządzenie i zaimportuj go w WireGuard. Profil hosta z następnego polecenia zostaw na komputerze domowym. Zastosuj go tam i przed połączeniem ogranicz dostęp za pomocą zapory. Polecenia przygotowują pliki. WireGuard, routing i ograniczenia portów wymagają osobnej konfiguracji. To bezpośrednie połączenie działa poza bieżącym VPN. Nie włączaj go, jeśli koliduje z Twoją ochroną.

```sh
proxy-workbench peers wg-host
```

### 3. PEER_ID

Wyłącz tunel, sprawdź identyfikator i zastąp PEER_ID. Po cofnięciu lub wygaśnięciu dostępu zastosuj zaktualizowany profil hosta albo usuń urządzenie w WireGuard. Wcześniej zaimportowana kopia pozostaje aktywna do czasu aktualizacji.

```sh
proxy-workbench peers status --json
proxy-workbench peers revoke --peer PEER_ID
proxy-workbench peers wg-host
```

[Domowy internet w podróży](home-exit.pl.md) · [Minecraft ze znajomym](minecraft-with-friend.pl.md)

Coś nie działa? Zapytaj AI albo napisz do projektu na [Telegramie](https://t.me/david1799) lub [GitHubie](https://github.com/DavidVoitenko/proxy-workbench/discussions).
