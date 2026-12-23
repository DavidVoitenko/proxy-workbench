---
layout: guide
lang: pl
title: "Znajdź działające darmowe proxy"
description: "Zbierz darmowe proxy z publicznych list i zostaw tylko te, które otwierają potrzebną Ci stronę."
entrance: proxies
order: 12
---

# Znajdź działające darmowe proxy

[English](find-free-proxies.md)

> **Nie otwierają się zwykłe strony?** To nie jest strona dla Ciebie: przejdź do instrukcji [Strona lub komunikator się nie otwiera](site-does-not-open.pl.md). Darmowe proxy są wolne, szybko przestają działać i należą do obcych ludzi. Gdy z nich korzystasz, nigdy nie wpisuj haseł ani nie wchodź na stronę banku.

Proxy to cudzy komputer, który przekazuje dalej Twoje zapytania. Strona widzi wtedy jego adres zamiast Twojego. Proxy przydaje się, żeby sprawdzić stronę z innych krajów albo zbierać publiczne dane. Na publicznych listach są tysiące darmowych proxy, a większość z nich nie działa. Aplikacja sprawdza je, aż znajdzie wystarczająco dużo działających.

**Potrzebny przycisk: Znajdź i sprawdź**

## Co zrobić

1. Otwórz Proxy Workbench i wybierz po lewej **Skanowanie**. Nie masz jeszcze aplikacji? [Pobierz ją](https://davidvoitenko.github.io/proxy-workbench/download.pl.html) i [bezpiecznie otwórz](../download-warnings.md#if-your-system-warns-about-a-download).
2. Kliknij **Szybki start** u góry strony, jeśli nie jest jeszcze rozwinięty.
3. W polu **Do czego potrzebujesz proxy?** wybierz cel. Dla własnej strony wybierz **Moja witryna** i wpisz jej adres. Sprawdzaj tylko te strony, które wolno Ci sprawdzać.
4. Kliknij **Znajdź i sprawdź**. Wiersz poniżej pokazuje postęp: **Znaleziono 7 / 20**. Szukanie trwa do trzech minut.
5. Kliknij **Kopiuj**. Działające adresy są teraz w schowku, po jednym w wierszu.
6. Wklej adres w ustawieniach proxy swojego programu. Albo pozwól, żeby aplikacja sama je zmieniała: [Jeden adres dla mojego programu](one-address.pl.md).

<!-- screenshot: ../assets/screenshots/open/quick-start-found.png | alt: Szybki start znalazł działające proxy i pokazuje przycisk „Kopiuj” -->

## Jeśli się nie udało

- **Znaleziono mało albo nic.** Wyczyść pole **Kraje**, zaznacz **Wszystkie aktywne źródła** i jeszcze raz kliknij **Znajdź i sprawdź**.
- **„Usługa niedostępna”.** Sama strona nie odpowiada albo każe poczekać. Sprawdź jej adres i spróbuj później.
- **Godzinę temu działały, a teraz już nie.** Przy darmowych proxy to normalne. Sprawdź je ponownie tuż przed użyciem.
- **Chcesz wiedzieć, dlaczego któreś proxy odpadło.** Otwórz po lewej **Wyniki** i wybierz **Nieudane**.

Nie udało się? Zapytaj AI albo napisz do [pomocy projektu](https://github.com/DavidVoitenko/proxy-workbench/discussions).
