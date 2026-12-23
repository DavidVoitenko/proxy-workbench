---
layout: guide
lang: pl
title: "Sprawdź własną listę proxy"
description: "Wklej swoją listę i zobacz, które proxy otwierają potrzebną Ci stronę."
entrance: proxies
order: 13
---

# Sprawdź własną listę proxy

[English](check-my-list.md)

Masz listę proxy i chcesz wiedzieć, które z nich otwierają potrzebną Ci stronę.

**Potrzebny przycisk: Znajdź i sprawdź**

## Co zrobić

1. Otwórz Proxy Workbench i wybierz po lewej **Źródła**. Nie masz jeszcze aplikacji? [Pobierz ją](https://davidvoitenko.github.io/proxy-workbench/download.pl.html) i [bezpiecznie otwórz](../download-warnings.md#if-your-system-warns-about-a-download).
2. Odznacz **Wczytaj proxy ze źródeł**. Teraz aplikacja nie doda niczego z publicznych list.
3. W sekcji **Dodaj własną listę** wklej swoje proxy, po jednym w wierszu. Wyglądają tak: `203.0.113.5:8080` lub `socks5://203.0.113.5:1080`. Możesz też kliknąć **↑ Wybierz plik TXT**.
4. Po lewej wybierz **Skanowanie** i kliknij **Szybki start**, jeśli nie jest jeszcze rozwinięty.
5. W polu **Do czego potrzebujesz proxy?** wybierz **Moja witryna** i wpisz adres strony, którą wolno Ci sprawdzać.
6. W polu **Zatrzymaj po znalezieniu** wpisz, ile proxy jest na Twojej liście. Inaczej aplikacja zatrzyma się na 20.
7. Kliknij **Znajdź i sprawdź**. Wiersz poniżej pokazuje, ile proxy działa.
8. Kliknij **Kopiuj**, żeby je skopiować, albo **Wyniki**, żeby zobaczyć szybkość każdego z nich.

![Sekcja „Źródła”: po lewej publiczne listy, po prawej Twoja własna](../assets/screenshots/sources-dark.png)

## Jeśli się nie udało

- **Twoje proxy mają login i hasło.** Ta lista takich nie przyjmuje. Zamiast niej użyj sekcji [Moje serwery proxy](../personal.md) (po angielsku).
- **Nic nie znaleziono.** Otwórz **Wyniki** i wybierz **Nieudane**, żeby zobaczyć przyczyny. Jeśli w wierszach nie ma protokołu, zaznacz w sekcji **Źródła** pole **Próbuj HTTP, SOCKS4 i SOCKS5 dla adresów bez protokołu**.
- **Są tam adresy, które nie są Twoje.** Aplikacja pamięta to, co zebrała wcześniej.
- **Nie wszystko zdążyło się sprawdzić.** To szybkie sprawdzanie kończy się po trzech minutach. Przy długiej liście użyj pełnego formularza w sekcji **Skanowanie**. Objaśnia go [podręcznik](../manual.en.md#check) (po angielsku).

Nie udało się? Zapytaj AI albo napisz do [pomocy projektu](https://github.com/DavidVoitenko/proxy-workbench/discussions).
