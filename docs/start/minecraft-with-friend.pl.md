---
layout: guide
lang: pl
title: "Minecraft ze znajomym"
description: "Minecraft ze znajomym: Java, Bedrock, LAN. Zostaw komputer włączony. Przy CGNAT może być potrzebny pośrednik."
entrance: open
order: 34.5
---

# Minecraft ze znajomym

[English](minecraft-with-friend.md)

W przypadku świata LAN zastąp 51234 portem pokazanym na czacie w grze. Uruchom świat przed połączeniem. Dla serwerów publicznych zobacz [Minecraft](minecraft.pl.md).

Java · `--preset minecraft_java` → `10.66.0.1:25565` (TCP)

LAN · `--port 51234` → `10.66.0.1:51234`

Bedrock · `--preset minecraft_bedrock` → `10.66.0.1:19132` (UDP)

## Z okna aplikacji

Krótka droga znajduje się w **Internet → Wszystkie sposoby i ustawienia → Gry → Zaproś znajomego do Minecrafta**:

1. Wybierz **Minecraft Java** lub **Minecraft Bedrock**. Opcjonalnie wpisz własny port LAN (na przykład `51234`) i dostępny z zewnątrz adres WireGuard (`host:port`).
2. Potwierdź zgodę i naciśnij **Utwórz zaproszenie**. Okno pokaże adres w grze (`10.66.0.1:port`), przyciski kopiowania dla linku `wireguard://` i konfiguracji klienta oraz kod QR WireGuard dla znajomego (sam link nie jest wyświetlany na ekranie, bo zawiera klucz prywatny). Znajomy zobaczy adres tego komputera.
3. Zostaw konfigurację komputera głównego tylko na tym komputerze. Najpierw zezwól w zaporze tylko na port gry dla adresów `10.66.0.0/24`, a potem zastosuj konfigurację w WireGuard. Sam WireGuard nie ogranicza portów. Bez tej reguły znajomy zobaczy wszystko, co ten komputer udostępnia w sieci. Wyślij znajomemu prywatnie tylko link, kod QR lub konfigurację klienta.
4. Połączenie znajomego zobaczysz w aplikacji WireGuard. Status **Znajomy połączony** na liście zaproszeń pojawia się tylko przy połączeniu przez lokalną bramę aplikacji.
5. Po grze wyłącz tunel w WireGuard i naciśnij **Zamknij dostęp**. Aplikacja unieważnia wszystkie zaproszenia do Minecrafta, ale nie zatrzymuje tunelu, który już działa. Aktywne tryby ochrony (wyłącznik awaryjny, „Zawsze ukrywaj mój adres”, dodatkowa ochrona lub Tor) zawsze mają pierwszeństwo i blokują zaproszenia.

**Tunel WireGuard działa osobno od aplikacji.** Gdy skończy się czas albo zamkniesz dostęp w oknie aplikacji, wyłącz tunel również w WireGuard albo wczytaj tam nowy profil: stary działa, dopóki go nie usuniesz. Pozostałe porty blokuje zapora tego komputera, więc skonfiguruj ją przed połączeniem.

## 1. WireGuard · UDP 51820

Zostaw domowy komputer włączony i nie usypiaj go. Zastąp HOST dostępnym z zewnątrz adresem WireGuard. Przy CGNAT może być potrzebny działający serwer pośredniczący (`--relay HOST:PORT` zamiast `--endpoint`). Podgląd sprawdza wpisane dane, nie otwiera portów ani nie testuje dostępności. Bez podanego adresu domyślnie używany jest adres lokalny tego komputera.

```sh
proxy-workbench peers presets
proxy-workbench peers preview --preset minecraft_java --endpoint HOST:51820
```

## 2. CODE → WireGuard

Na tym samym domowym komputerze i z tym samym folderem danych w ciągu dwóch minut zastąp CODE kodem potwierdzenia z podglądu. Uruchom oba polecenia po kolei. Gdy drugie polecenie czeka na dane, wklej jednorazowe zaproszenie. Domyślnie wygasa ono po 15 minutach.

```sh
proxy-workbench peers invite --confirm CODE
proxy-workbench peers claim --ticket-stdin
```

Prześlij prywatnie na drugie urządzenie tylko utworzony profil klienta i zaimportuj go w WireGuard. Profil komputera głównego z następnego polecenia zostaw na domowym komputerze. Zastosuj go tam i ogranicz dostęp w zaporze przed połączeniem. Polecenia tylko przygotowują pliki. WireGuard, trasowanie i ograniczenia portów wymagają osobnej konfiguracji. To bezpośrednie połączenie działa poza obecnym VPN. Zostaw je wyłączone, jeśli koliduje z Twoją ochroną.

```sh
proxy-workbench peers wg-host
```

## 3. PEER_ID

Wyłącz tunel, sprawdź identyfikator urządzenia i zastąp PEER_ID. Po unieważnieniu lub wygaśnięciu dostępu zastosuj zaktualizowany profil komputera głównego albo usuń urządzenie w WireGuard. Wcześniej zaimportowana kopia pozostaje aktywna do czasu aktualizacji.

```sh
proxy-workbench peers status --json
proxy-workbench peers revoke --peer PEER_ID
proxy-workbench peers wg-host
```

[Serwer Minecraft odrzuca VPN lub proxy](minecraft.pl.md) · [Domowy internet w podróży](home-exit.pl.md)

Coś nie działa? Zapytaj AI albo napisz do projektu na [Telegramie](https://t.me/david1799) lub [GitHubie](https://github.com/DavidVoitenko/proxy-workbench/discussions).
