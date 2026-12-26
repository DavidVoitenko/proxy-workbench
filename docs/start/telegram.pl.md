---
layout: guide
lang: pl
title: "Przywróć działanie Telegrama"
description: "Włącz wiadomości w Telegramie bez serwera i konta, gdy aplikacja jest uruchomiona."
entrance: open
order: 7
---

# Przywróć działanie Telegrama

[English](telegram.md)

Na komputerze nie potrzebujesz serwera. Aplikacja uruchamia lokalne web-proxy na `127.0.0.1` (MTProto/SOCKS5) i przesyła ruch Telegrama wewnątrz TLS WebSocket do oficjalnego wejścia webowego (`web.telegram.org`, [transporty MTProto Telegrama](https://core.telegram.org/mtproto/mtproto-transports)), bez serwera innych osób. Gdy aktywne jest obejście bez serwera, wejście webowe idzie przez nie, a jeśli adresy webowe zawiodą przy włączonym VPN, aplikacja przełącza się na działający VPN. Twój dostawca internetu widzi ten adres. Telegram nadal sam szyfruje wiadomości. Ta metoda służy do wysyłania wiadomości. Aby dzwonić, [połącz się jednym przyciskiem](connect.pl.md) i włącz [**Cały komputer**](whole-computer.pl.md). Potrzebujesz zamiast tego sprawdzonego proxy SOCKS5? Zobacz [działające darmowe proxy do Telegrama](free-telegram-proxy.pl.md).

**Potrzebny przycisk: Włącz dla Telegrama**

## Na komputerze

1. Otwórz Proxy Workbench i wybierz po lewej **Internet**. Nie masz jeszcze aplikacji? [Pobierz ją](https://proxyworkbench.com/download.pl.html) i [bezpiecznie otwórz](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Naciśnij **Wszystkie sposoby i ustawienia**, potem **Bezpłatne sposoby: bez serwera, przez Telegram**, a następnie **Telegram**.
3. Naciśnij **Włącz dla Telegrama**. Gdy przycisk zmieni się na **Otwórz w Telegramie**, naciśnij go ponownie.
4. Telegram pokaże małe okno dotyczące serwera proxy z adresem `127.0.0.1`. To Twój komputer. Naciśnij **Połącz proxy**.
5. Po kilku sekundach czaty zaczną się aktualizować.

<img src="../assets/screenshots/open/telegram-on.pl.webp" alt="Telegram jest włączony. Widoczny jest przycisk Otwórz w Telegramie" width="440">

**Warto wiedzieć.** Proxy Workbench nigdy nie prosi o kod ani hasło do Twojego konta Telegram.

Korzystając z Telegrama, pozostaw aplikację uruchomioną. Możesz zamknąć jej stronę w przeglądarce. Aplikacja działa, dopóki jej nie zamkniesz (na Macu z menu obok zegara, w Windows wybierając **Zakończ Proxy Workbench** w menu Start). Po każdym uruchomieniu aplikacji ponownie włącz tę funkcję w tym miejscu. To rozwiązanie dotyczy tylko Telegrama na tym komputerze.

## Na telefonie z Androidem

1. Otwórz [Workbench VPN](phone-android.pl.md) i naciśnij **Połącz**.
2. Poczekaj na komunikat **Połączono** i sprawdź wiersz poniżej. Czy podano kraj? Telegram łączy się wtedy przez serwer. Otwórz go.
3. Wiersz pokazuje **Bez serwera**? Inne strony mogą się otwierać, ale Telegram może nie działać. Naciśnij **Kraje**, wybierz kraj i połącz się ponownie: aplikacja użyje teraz tylko serwerów.

Na iPhonie skorzystaj z jednego z [tych trzech sposobów](phone-iphone.pl.md).

## Gdy już tego nie potrzebujesz

W Telegramie otwórz **Ustawienia → Zaawansowane → Typ połączenia** i wybierz **Wyłącz proxy**. Jeśli usuniesz Proxy Workbench bez wykonania tego kroku, Telegram nadal będzie szukać aplikacji i nie połączy się.

## Jeśli się nie udało

- **Telegram bez końca próbuje się połączyć.** W aplikacji naciśnij **Wyłącz**, potem ponownie **Włącz dla Telegrama** i **Otwórz w Telegramie**.
- **Telegram przestał działać po zamknięciu aplikacji albo ponownym uruchomieniu komputera.** Uruchom aplikację, otwórz to samo miejsce i ponownie naciśnij **Włącz dla Telegrama**. Telegram połączy się sam. Możesz też wyłączyć proxy zgodnie z instrukcją powyżej.
- **Nic nie pomaga.** Twoja sieć może blokować również stronę Telegrama. Wtedy [połącz się jednym przyciskiem](connect.pl.md).

Coś nie działa? Zapytaj AI albo napisz do projektu na [Telegramie](https://t.me/david1799) lub [GitHubie](https://github.com/DavidVoitenko/proxy-workbench/discussions).
