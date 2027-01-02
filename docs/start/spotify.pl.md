---
layout: guide
lang: pl
title: "Spotify przez Proxy Workbench"
description: "Wpisz lokalny adres proxy w Spotify na komputerze albo połącz Spotify na Androidzie."
entrance: open
order: 25
---

# Spotify przez Proxy Workbench

[English](spotify.md)

Spotify nie otwiera się w Twojej sieci albo chcesz, aby tylko aplikacja Spotify na komputerze korzystała z Proxy Workbench.

## Na komputerze

1. Otwórz Proxy Workbench i wybierz po lewej **Internet**. Nie masz jeszcze aplikacji? [Pobierz ją](https://proxyworkbench.com/download.pl.html) i [bezpiecznie otwórz](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Naciśnij **Wszystkie sposoby i ustawienia**, a następnie **Wybierz, które strony idą przez połączenie**.
3. Jeśli zgadzasz się, aby pozostałe aplikacje korzystały ze zwykłego połączenia i ujawniały Twój adres, wybierz **Tylko programy, które ustawię samodzielnie** i naciśnij **Zapisz**. Jeśli inne aplikacje też potrzebują VPN, zostaw zwykły tryb (zobacz [Jeden program przez VPN](one-program.pl.md)).
4. W razie potrzeby wybierz **Kraj**. Naciśnij **Połącz**.
5. Otwórz **Szczegóły** i skopiuj **Adres lokalny** (`127.0.0.1` i numer portu).
6. W aplikacji Spotify na komputerze otwórz menu profilu → Ustawienia, przewiń do ustawień proxy, wybierz HTTP lub SOCKS5, wpisz `127.0.0.1` i ten port, a potem uruchom Spotify ponownie.

## Na telefonie z Androidem

Spotify na Androidzie nie ma pola na proxy. Otwórz [Workbench VPN](phone-android.pl.md), wybierz obsługiwany kraj w sekcji **Kraje** i naciśnij **Połącz**.

## Co mówią zasady Spotify

Pomoc [Spotify Abuse Detection](https://support.spotify.com/us/article/abuse-detection/) informuje, że VPN lub proxy mogą wywołać błąd ochrony i prośbę o ich wyłączenie. Kraj konta jest powiązany z miejscem rejestracji i metodą płatności ([ustawienia kraju lub regionu Spotify](https://support.spotify.com/us/article/country-region-settings/)). Nie wpisuj hasła do Spotify ani danych karty płatniczej przez darmowe publiczne serwery ([Czy to jest bezpieczne?](is-it-safe.pl.md)).

## Jeśli się nie udało

- Spotify wyświetla informację, że nie może przetworzyć żądania. Naciśnij **Inny serwer** albo wypróbuj [własne proxy](own-proxy.pl.md), jeśli współdzielony adres został oznaczony przez Spotify.
- Brak sekcji proxy albo proxy nie działa. Ustaw proxy w Spotify z powrotem na brak proxy lub automatyczne wykrywanie, a następnie przełącz Proxy Workbench na **Wszystkie** i włącz **Cały komputer** ([Wybierz, co przechodzi przez VPN](whole-computer.pl.md)).
- Spotify przestaje działać po zamknięciu Proxy Workbench. Gdy Proxy Workbench nie jest uruchomiony, zmień ustawienia proxy w Spotify z powrotem na automatyczne wykrywanie lub brak proxy.

Coś nie działa? Zapytaj AI albo napisz do projektu na [Telegramie](https://t.me/david1799) lub [GitHubie](https://github.com/DavidVoitenko/proxy-workbench/discussions).
