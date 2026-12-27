---
layout: guide
lang: pl
title: "Błąd certyfikatu: podmiana czy zwykła sieć?"
description: "Co sprawdzić, gdy przeglądarka ostrzega o certyfikacie, aby odróżnić podszywanie się od zegara, Wi-Fi lub sieci firmowej."
entrance: both
order: 2.5
---

# Błąd certyfikatu: podmiana czy zwykła sieć?

[English](certificate-error.md)

Przeglądarka ostrzega o certyfikacie strony albo pisze, że połączenie nie jest prywatne, i nie wiesz, czy można bezpiecznie przejść dalej.

1. Zatrzymaj się i nie przechodź dalej. Nigdy nie wpisuj haseł, danych karty ani kodów na stronie z ostrzeżeniem o certyfikacie.
2. Sprawdź datę i godzinę na urządzeniu. Zły czas lub strefa czasowa sprawiają, że poprawne certyfikaty wyglądają na wygasłe lub jeszcze nieważne ([pomoc Chrome](https://support.google.com/chrome/answer/6098869), [pomoc Firefox](https://support.mozilla.org/kb/troubleshoot-security-error-codes-secure-websites)). Włącz automatyczny czas i odśwież stronę.
3. Sprawdź publiczne Wi-Fi i serwery obcych osób. W hotelu lub kawiarni najpierw dokończ logowanie do sieci. Jeśli używasz darmowego serwera lub proxy, rozłącz się albo zmień serwer. Przeczytaj o [sprawdzaniu certyfikatów](../vpn/certificate-errors.md) i o tym, jak aplikacja radzi sobie z publicznymi serwerami ([Ochrona przed serwerami obcych osób](../vpn/strangers-servers.md)).
4. Sprawdź sieć firmową lub skaner HTTPS w antywirusie. Otwórz szczegóły ostrzeżenia, aby zobaczyć wystawcę certyfikatu, i zapytaj administratora IT. Aby przetestować własną wewnętrzną usługę HTTPS w Proxy Workbench, zatwierdź tylko zweryfikowany przez administratora certyfikat główny SHA-256 dla tej jednej strony ([Firmowy CA dla jednej usługi](../gateway/personal-ca.md), [Firmowy CA](../gateway/corporate-ca.md)).
5. Spodziewaj się jednego lokalnego ostrzeżenia przy przekazywaniu przez Wi-Fi offline. Gdy odbierasz aplikację sposobem [Przekaż aplikację dalej bez internetu](without-internet.pl.md), przeglądarka ostrzega, bo strona pochodzi z urządzenia drugiej osoby. Używaj wyłącznie kodu QR pokazanego przez kogoś zaufanego. Przed wpisaniem numeru sprawdź adres na jego ekranie.
6. Sprawdź, czy problem dotyczy tylko jednej strony w różnych sieciach. Jeśli inne strony HTTPS otwierają się normalnie, właściciel tej strony może mieć wygasły lub źle skonfigurowany certyfikat.

## Jeśli się nie udało albo już przeszedłeś dalej

Rozłącz się z serwerami obcych osób i wróć do zwykłego połączenia lub [własnego serwera](own-server.pl.md). Jeśli po ostrzeżeniu wpisałeś hasło lub numer karty, wykonaj kroki naprawcze z instrukcji [Czy to bezpieczne?](is-it-safe.pl.md).

Coś nie działa? Zapytaj AI albo napisz do projektu na [Telegramie](https://t.me/david1799) lub [GitHubie](https://github.com/DavidVoitenko/proxy-workbench/discussions).
