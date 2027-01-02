---
layout: guide
lang: pl
title: "Darmowy VPN przez darmowe proxy"
description: "Aplikacja znajdzie darmowe proxy, sprawdzi je na wybranych stronach i połączy przez działające."
entrance: open
order: 11
---

# Darmowy VPN przez darmowe proxy

[English](free-proxies-vpn.md)

Przycisk **Połącz** i tak próbuje połączyć przez darmowe proxy, gdy nie znajdzie nic lepszego. Skorzystaj z tej strony, jeśli chcesz używać właśnie ich, na przykład tylko do jednej strony.

**Potrzebny przycisk: Znajdź i połącz**

## Co zrobić

1. Otwórz Proxy Workbench i po lewej wybierz **Internet**. Nie masz jeszcze aplikacji? [Pobierz ją](https://proxyworkbench.com/download.pl.html) i [bezpiecznie otwórz](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Naciśnij **Wszystkie sposoby i ustawienia**, a potem **Bezpłatne sposoby: bez serwera, przez Telegram**.
3. Otwórz **Bezpłatne proxy: znajdź, sprawdź i połącz**.
4. Wpisz adres potrzebnej strony albo zostaw pole puste.
5. Zaznacz **Rozumiem ryzyko i nie będę wpisywać haseł** i naciśnij **Znajdź i połącz**. Aplikacja przeszuka publiczne listy i pokaże licznik: **Sprawdzanie, które działają**.
6. Gdy zobaczysz komunikat **Połączono**, otwórz stronę.

<img src="../assets/screenshots/open/free-proxies.webp" alt="Aplikacja liczy sprawdzone darmowe proxy" width="440">

## Co sprawdza aplikacja

- Czy wskazana przez Ciebie strona naprawdę otwiera się przez proxy.
- Czy nikt w danej chwili nie podmienia certyfikatu tej strony. Proxy, które zostanie na tym przyłapane, jest odrzucane.
- Czy proxy nadal działa. Gdy przestanie, aplikacja przejdzie do następnego i poinformuje Cię, jeśli zostanie ich niewiele.

## Co widzi właściciel proxy

Te proxy prowadzą nieznane osoby. Właściciel widzi Twój adres i strony, które otwierasz. Nie widzi treści, które czytasz i wpisujesz na stronie z adresem `https://`. Twój dostawca internetu nadal widzi, jakie strony otwierasz.

**Nie używaj ich** do banku, poczty, pracy ani niczego, co wymaga hasła. W takich sytuacjach skorzystaj z [własnego proxy](own-proxy.pl.md).

## Jeśli się nie udało

- **Nie znaleziono proxy.** Zostaw pole adresu strony puste i naciśnij przycisk ponownie.
- **Działa wolno.** To normalne przy darmowych proxy. Naciśnij **Znajdź więcej bezpłatnych proxy**.
- **Działało, ale przestało.** Darmowe proxy działają przez godziny, nie miesiące. Wyszukaj ponownie.
- **Potrzebujesz samych adresów.** Zobacz [znajdź działające darmowe proxy](find-free-proxies.pl.md).

Coś nie działa? Zapytaj AI albo napisz do projektu na [Telegramie](https://t.me/david1799) lub [GitHubie](https://github.com/DavidVoitenko/proxy-workbench/discussions).
