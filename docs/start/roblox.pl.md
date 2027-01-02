---
layout: guide
lang: pl
title: "Roblox nie otwiera się lub rozłącza"
description: "Połącz Roblox na komputerze lub telefonie z Androidem i sprawdź, co zasady Roblox mówią o VPN."
entrance: open
order: 21
---

# Roblox nie otwiera się lub rozłącza

[English](roblox.md)

Roblox nie otwiera się, nie ładuje gier albo rozłącza się w Twojej sieci.

## Na komputerze

1. Otwórz Proxy Workbench i wybierz po lewej **Internet**. Nie masz jeszcze aplikacji? [Pobierz ją](https://proxyworkbench.com/download.pl.html) i [bezpiecznie otwórz](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Naciśnij **Połącz** i poczekaj na **Połączono**.
3. Otwórz **Wszystkie sposoby i ustawienia** i włącz **Cały komputer** (Roblox jest osobną aplikacją, nie tylko przeglądarką; zobacz [Wybierz, co przechodzi przez VPN](whole-computer.pl.md)).
4. Jeśli Roblox potrzebuje innego kraju, naciśnij **Kraj** i go wybierz ([Wybierz kraj](choose-country.pl.md)).
5. Uruchom Roblox i spróbuj dołączyć do gry.

## Na telefonie z Androidem

1. Otwórz [Workbench VPN](phone-android.pl.md) i naciśnij **Połącz**. Upewnij się, że łączy się przez serwer, a nie **Bez serwera**.
2. Naciśnij **Więcej**, potem **Gry i rozmowy** i naciśnij **Znajdź serwer do gier** (albo wybierz **Do czego: wszystko** → **Gry** na ekranie głównym).
3. Jeśli zgadzasz się, aby niezaznaczone aplikacje łączyły się bezpośrednio i ujawniały stronom Twój adres, zaznacz Roblox w sekcji **VPN tylko dla gry**. Sprawdź pozostałe zaznaczenia i naciśnij **Połącz ponownie**, jeśli się pojawi.

## Co mówią zasady Roblox

Roblox automatycznie wykrywa lokalizację konta na podstawie sygnałów urządzenia, w tym adresu IP ([lokalizacja konta Roblox](https://en.help.roblox.com/hc/en-us/articles/23030386766484-Account-Location)). Przed połączeniem przeczytaj [Warunki korzystania z Roblox](https://en.help.roblox.com/hc/en-us/articles/115004647846-Roblox-Terms-of-Use) oraz [Standardy społeczności](https://about.roblox.com/community-standards), ponieważ szybkie zmiany lokalizacji mogą wywołać kontrole bezpieczeństwa lub ograniczenia konta. Darmowe serwery prowadzą nieznajomi: nie wpisuj przez nie haseł ani danych płatności ([Czy to bezpieczne?](is-it-safe.pl.md)).

## Jeśli się nie udało

- Wysokie opóźnienie lub rozłączenia. VPN rzadko obniża ping; pomaga, gdy gra jest zablokowana. Naciśnij **Inny serwer**. Darmowe serwery często się zmieniają, więc [własny serwer](own-server.pl.md) albo [własne proxy](own-proxy.pl.md) to stabilniejsze rozwiązanie.
- Aplikacja pokazuje Włączone, bez serwera. Wybierz kraj w **Kraj** albo włącz **Zawsze ukrywaj mój adres**, aby aplikacja pomijała sposoby bez serwera.
- Tylko przeglądarka korzysta z VPN. Sprawdź, czy opcja **Cały komputer** jest włączona i czy systemowa prośba o uprawnienia została potwierdzona.

Coś nie działa? Zapytaj AI albo napisz do projektu na [Telegramie](https://t.me/david1799) lub [GitHubie](https://github.com/DavidVoitenko/proxy-workbench/discussions).
