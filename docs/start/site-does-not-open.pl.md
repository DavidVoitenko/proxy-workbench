---
layout: guide
lang: pl
title: "Strona lub komunikator się nie otwiera"
description: "Wpisz adres i sprawdź, co przeszkadza. Dostaniesz jeden przycisk, który może pomóc."
entrance: open
order: 1
---

# Strona lub komunikator się nie otwiera

[English](site-does-not-open.md)

<!-- {% comment %} The site shows its own note about the version here. -->
> **Potrzebujesz wersji nowszej niż 3.3.3.** Numer Twojej wersji widać na dole strony aplikacji. Jeśli na [liście wydań](https://github.com/DavidVoitenko/proxy-workbench/releases) nie ma nic nowszego, tych przycisków nie ma jeszcze w aplikacji.
<!-- {% endcomment %} -->

Wpisz adres. Aplikacja sprawdzi, co przeszkadza, i pokaże jeden przycisk, który może pomóc. Ta instrukcja dotyczy komputera. Na telefonie zacznij od instrukcji dla [Androida](phone-android.pl.md) lub [iPhone’a](phone-iphone.pl.md).

**Potrzebny przycisk: Sprawdź przyczynę**

## Co zrobić

1. Otwórz Proxy Workbench. Pojawi się jako strona w przeglądarce. Nie masz jeszcze aplikacji? [Pobierz ją](https://davidvoitenko.github.io/proxy-workbench/download.pl.html) i [bezpiecznie otwórz](../download-warnings.md#if-your-system-warns-about-a-download).
2. Po lewej wybierz **Otwarty internet**. Za pierwszym razem aplikacja zapyta, co chcesz zrobić: kliknij **Otwierać zablokowane strony**.
3. Kliknij **Dlaczego ta strona się nie otwiera?** Pojawi się pole na adres.
4. W polu **Adres strony** wpisz stronę, na przykład `example.org`. Dla komunikatora wpisz jego stronę internetową: `whatsapp.com`, `signal.org` lub `discord.com`. Telegram ma [osobny przycisk](telegram.pl.md).
5. Kliknij **Sprawdź przyczynę**. Po chwili zobaczysz przyczynę opisaną prostymi słowami, a pod nią zielony przycisk.
6. Kliknij ten zielony przycisk i zrób to, co mówi komunikat obok niego.
7. Odśwież stronę, która się nie otwierała.

<!-- screenshot: ../assets/screenshots/open/why-result.png | alt: Przyczyna, dla której strona się nie otwiera, i zielony przycisk, który może pomóc -->

## Jaki przycisk możesz zobaczyć

- **Otwórz stronę bez serwera.** Aplikacja szuka bezpłatnego sposobu na ominięcie blokady. Gdy napisze, że sposób jest włączony, kliknij **Włącz dla przeglądarki i większości programów**.
- **Dodaj klucz.** Ta strona otwiera się tylko przez serwer w innym kraju. [Mam klucz](i-have-a-key.pl.md) · [Nie mam klucza](no-key.pl.md)
- **Otwórz przez połączenie.** Masz już klucz i aplikacja go użyje.
- **Zmień adres IP.** Z siecią wszystko w porządku. To sama strona Cię nie wpuszcza.

## Jeśli się nie udało

- **„Stąd strona się otwiera”.** Twoja sieć jej nie blokuje. Odśwież stronę albo wyłącz rozszerzenia przeglądarki.
- **Strona komunikatora się otwiera, ale sam komunikator nie działa.** Komunikator korzysta też z innych adresów. [Połącz się za pomocą klucza](i-have-a-key.pl.md).
- **„To przypuszczenie”.** Część prób pozostała bez odpowiedzi. Poczekaj minutę i jeszcze raz kliknij **Sprawdź przyczynę**.
- **Otwierają się tylko strony banków i urzędów.** Przeczytaj [Otwierają się tylko dozwolone strony](allowed-sites-only.pl.md).
- **Po lewej nie ma sekcji „Otwarty internet”.** Jest tylko w wersjach nowszych niż 3.3.3. Numer Twojej wersji widać na dole strony aplikacji. Nowe wersje pojawiają się na [liście wydań](https://github.com/DavidVoitenko/proxy-workbench/releases).
- **Coś innego.** Przeczytaj [Nie działa: co teraz](it-does-not-work.pl.md).

Nie udało się? Zapytaj AI albo napisz do [pomocy projektu](https://github.com/DavidVoitenko/proxy-workbench/discussions).
