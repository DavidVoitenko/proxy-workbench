---
layout: guide
lang: pl
title: "Steam Deck: pierwsza aktualizacja i VPN w trybie gry"
description: "Zaktualizuj nowego Steam Decka przez sieć z VPN i utrzymaj aktywny VPN WireGuard w trybie gry bez zmiany SteamOS."
entrance: open
order: 19.5
---

# Steam Deck: pierwsza aktualizacja i VPN w trybie gry

[English](steam-deck.md)

Nowy Steam Deck nie może pobrać pierwszej aktualizacji w ograniczonej sieci albo VPN rozłącza się po powrocie do trybu gry.

## Pierwsze uruchomienie i aktualizacja

Na ekranie wstępnej konfiguracji nie ma pola proxy, a zwykły hotspot Androida omija VPN. Podłącz Steam Decka do sieci, która już kieruje ruch przez VPN:

- [Router z własnym serwerem](home-router.pl.md) albo [domowa brama na Linuksie](home-gateway.pl.md).
- Komputer z Windows z uruchomionym Proxy Workbench, włączoną opcją **Cały komputer** i udostępnianiem internetu dla hotspotu (zobacz [Xbox](xbox.pl.md)).

Zgodnie z [poradnikiem Valve](https://help.steampowered.com/en/faqs/view/69E3-14AF-9764-4C28) modele LCD są wysyłane w trybie przechowywania baterii: przed włączeniem Decka podłącz na chwilę ładowarkę.

## VPN w trybie gry

Dodanie profilu WireGuard w trybie pulpitu zapisuje go w NetworkManager bez zmiany plików systemowych SteamOS tylko do odczytu ([Steam Deck Desktop FAQ](https://help.steampowered.com/en/faqs/view/671A-4453-E8D2-323C)):

1. Naciśnij STEAM → Power → Switch to Desktop (prawy gładzik porusza kursorem; STEAM + X otwiera klawiaturę).
2. Zapisz plik WireGuard `.conf` dla [własnego serwera](i-have-a-key.pl.md) i skopiuj go na Steam Decka.
3. Otwórz System Settings → Connections (lub Network) → + → Import VPN connection, wybierz plik `.conf` i zapisz.
4. Kliknij Connect przy nowym połączeniu VPN i sprawdź, czy strona otwiera się w przeglądarce.
5. Kliknij dwukrotnie Return to Gaming Mode na pulpicie. Sprawdź, czy VPN jest nadal aktywny po przełączeniu trybu. Nie zakładaj, że przetrwa uśpienie lub restart. Aby go wyłączyć, wróć do trybu pulpitu i rozłącz.

Bez własnego serwera możesz ustawić ręczne proxy HTTP/HTTPS w ustawieniach sieci w trybie pulpitu, wpisując **Adres** i **Port** z funkcji [Udostępnij VPN na Androidzie](share-from-phone.pl.md) albo z komputera. Tylko aplikacje korzystające z proxy wysyłają przez nie ruch TCP. Gry online korzystające z UDP mogą ujawnić Twój adres.

## Jeśli się nie udało

- VPN zniknął po uśpieniu lub aktualizacji. Przełącz się do trybu pulpitu i ponownie połącz zapisany profil WireGuard. Nie instaluj narzędzi VPN przez `pacman`, ponieważ aktualizacje SteamOS usuwają zmiany systemowe.
- Brak internetu po zatrzymaniu udostępniania. Wyłącz ręczne proxy w ustawieniach sieci w trybie pulpitu.
- Pierwsza aktualizacja zatrzymuje się. Wypróbuj przewodowy adapter Ethernet podłączony do routera z VPN albo bliższy serwer.

Coś nie działa? Zapytaj AI albo napisz do projektu na [Telegramie](https://t.me/david1799) lub [GitHubie](https://github.com/DavidVoitenko/proxy-workbench/discussions).
