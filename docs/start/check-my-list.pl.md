---
layout: guide
lang: pl
title: "Sprawdź własną listę proxy"
description: "Wklej swoją listę i zobacz, które proxy otwierają potrzebną Ci stronę."
entrance: proxies
order: 21
---

# Sprawdź własną listę proxy

[English](check-my-list.md)

Masz listę proxy i chcesz sprawdzić, które z nich otwierają potrzebną Ci stronę.

**Potrzebny przycisk: Znajdź i sprawdź**

## Co zrobić

1. Otwórz Proxy Workbench i wybierz po lewej **Źródła**. Nie masz jeszcze aplikacji? [Pobierz ją](https://davidvoitenko.github.io/proxy-workbench/download.pl.html) i [bezpiecznie otwórz](../download-warnings.md#if-your-system-warns-about-a-download).
2. Usuń zaznaczenie przy **Wczytuj proxy ze źródeł**. Aplikacja nie będzie wtedy dodawać proxy z publicznych list.
3. W sekcji **Dodaj własną listę** wklej proxy, po jednym w każdym wierszu. Mogą wyglądać tak: `203.0.113.5:8080` lub `socks5://203.0.113.5:1080`. Możesz też nacisnąć **↑ Wybierz plik TXT**.
4. Wybierz po lewej **Skanowanie** i naciśnij **Szybki start**, jeśli ta sekcja nie jest jeszcze otwarta.
5. W polu **Do czego potrzebujesz?** wybierz **Moja strona internetowa** i wpisz adres strony, którą możesz sprawdzać.
6. Naciśnij **Znajdź i sprawdź**. Wiersz poniżej pokazuje liczbę działających proxy.
7. Naciśnij **Kopiuj**, aby je skopiować, albo otwórz **Wyniki**, aby zobaczyć szybkość każdego proxy.

![Strona Źródła: publiczne listy po lewej, własna lista po prawej](../assets/screenshots/sources-dark.png)

## Jeśli się nie udało

- **Twoje proxy wymagają loginu i hasła.** Ta lista ich nie przyjmuje. Zamiast niej skorzystaj z sekcji [Moje proxy](../personal.md) (po angielsku).
- **Aplikacja zatrzymała się na 20 proxy.** W polu **Zatrzymaj po znalezieniu** wpisz liczbę proxy na swojej liście.
- **Nic nie znaleziono.** Otwórz **Wyniki** i wybierz **Nieudane**, żeby zobaczyć przyczyny. Jeśli wiersze nie zawierają protokołu, w sekcji **Źródła** zaznacz **Próbuj HTTP, SOCKS4 i SOCKS5 dla adresów bez protokołu**.
- **Na liście są adresy, które nie należą do Ciebie.** Aplikacja pamięta adresy zebrane wcześniej.
- **Nie udało się sprawdzić wszystkiego na czas.** To szybkie sprawdzanie kończy się po trzech minutach. Przy długiej liście użyj pełnego formularza w sekcji **Skanowanie**. Wyjaśnia go [podręcznik](../manual.en.md#check) (po angielsku).
