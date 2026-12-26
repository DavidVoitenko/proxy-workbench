---
layout: guide
lang: pl
title: "Darmowy VPN na iPhone’a przez Telegram Mini App"
description: "Jak nasza strona dla iPhone’a działa w Safari i wewnątrz Telegrama, dlaczego najpierw otwiera się Safari i co zrobić, gdy Telegram jest zablokowany."
entrance: open
order: 14.8
---

# Darmowy VPN na iPhone’a przez Telegram Mini App

[English](iphone-telegram.md)

Telegram nie może sam włączyć VPN na iPhonie: Apple pozwala na to tylko zainstalowanym aplikacjom. Telegram Mini App nie może nawet bezpośrednio uruchomić innej aplikacji, ponieważ Telegram pozwala otwierać wyłącznie zwykłe linki `http` i `https`.

Nasza [strona VPN na iPhone’a](https://proxyworkbench.com/iphone.pl.html) działa zarówno bezpośrednio w Safari, jak i jako Telegram Mini App, bez serwera ani zaplecza dla bota.

## Jak się połączyć

1. Otwórz [stronę VPN na iPhone’a](https://proxyworkbench.com/iphone.pl.html) (albo otwórz ją z bota projektu w Telegramie, gdy zostanie opublikowany).
2. Wybierz **Karing**, **Hiddify** lub **Happ** i zainstaluj aplikację z App Store, jeśli jeszcze jej nie masz.
3. Wybierz kraj (unikaj własnego kraju) albo zostaw **All countries**.
4. Naciśnij **Add to Karing** (lub wybraną aplikację).
   - W **Safari** przeglądarka od razu zapyta, czy otworzyć aplikację.
   - W **Telegramie** najpierw otworzy się Safari z jednym przyciskiem. Naciśnij tam **Open**, a potem potwierdź w okienku.
5. Potwierdź dodanie subskrypcji w aplikacji i naciśnij przycisk połączenia. Za pierwszym razem iPhone poprosi o zgodę na konfigurację VPN: naciśnij **Zezwól** i wpisz kod dostępu.

Pełne zrzuty ekranu krok po kroku i rozwiązywanie problemów dla każdej aplikacji znajdziesz w [Darmowy VPN na iPhone’a bez komputera](iphone-without-computer.pl.md), [tabeli pięciu darmowych aplikacji](iphone-apps.pl.md) oraz [wyborze sposobu dla iPhone’a](iphone.pl.md).

## Bezpieczeństwo i prywatność

- Darmowe serwery prowadzą obce osoby i widzą, jakie strony otwierasz. Nie wpisuj przez nie haseł i nie otwieraj banku.
- **Aplikacje tworzą inne osoby.** Sprawdź nazwę twórcy w App Store (Supernova Nebula LLC dla Karing, Holistic Resilience dla Hiddify, Flyfrog LLC dla Happ).
- **Nic nie jest odczytywane z Telegrama.** Nasza strona nie ładuje żadnego zewnętrznego skryptu z `telegram.org`. Po otwarciu w Telegramie natychmiast usuwa dane uruchomienia Telegrama (imię, ID konta i język) z adresu strony, nigdy ich nie czyta i niczego nie wysyła do projektu. GitHub widzi Twój adres IP podczas ładowania strony i listy serwerów, tak jak każda strona internetowa.

## Telegram się nie otwiera?

Mini App nie załaduje się, gdy sam Telegram jest zablokowany. Otwórz [stronę VPN na iPhone’a](https://proxyworkbench.com/iphone.pl.html) bezpośrednio w Safari albo zobacz [Działające darmowe proxy do Telegrama](free-telegram-proxy.pl.md), gdzie opisano darmowe proxy SOCKS5 i lokalny mostek na komputerze.

Coś nie działa? Zapytaj AI albo napisz do projektu na [Telegramie](https://t.me/david1799) lub [GitHubie](https://github.com/DavidVoitenko/proxy-workbench/discussions).
