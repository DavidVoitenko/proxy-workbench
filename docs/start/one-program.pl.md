---
layout: guide
lang: pl
title: "Jeden program przez VPN"
description: "Pozwól jednemu programowi ominąć VPN albo skieruj przez VPN tylko jeden program."
entrance: open
order: 9
---

# Jeden program przez VPN

[English](one-program.md)

Gra albo program bankowy nie działa przez VPN? Pozwól mu łączyć się bezpośrednio. Możesz też zrobić odwrotnie: skierować przez VPN tylko jeden program.

## Jeden program bez VPN na komputerze

1. Otwórz Proxy Workbench i wybierz po lewej **Internet**. Nie masz jeszcze aplikacji? [Pobierz ją](https://proxyworkbench.com/download.pl.html) i [bezpiecznie otwórz](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Naciśnij **Wszystkie sposoby i ustawienia**, a potem **Wybierz, które strony idą przez połączenie**.
3. W sekcji **Programy bez VPN** naciśnij **Wybierz program** i wskaż jego plik. Zmiana zapisze się od razu.
4. Program uruchamia inny program, na przykład grę z launchera? Dodaj również tamten.

W tych programach strony zobaczą Twój własny adres. Lista jest wstrzymana, gdy włączono **Zawsze ukrywaj mój adres**. Na Macu z macOS 27 ten przycisk nie jest dostępny: system nie odróżnia programów. Wybierz **Wszystkie oprócz** i wpisz zamiast tego adresy stron.

## Tylko jeden program przez VPN na komputerze

1. W tym samym miejscu wybierz **Tylko programy, które ustawię samodzielnie** i naciśnij **Zapisz**.
2. Naciśnij **Połącz** i otwórz **Szczegóły**. Skopiuj **Adres lokalny**.
3. W ustawieniach programu znajdź pole proxy i wpisz ten adres.

Przeglądarka i wszystkie pozostałe programy będą łączyć się jak dotychczas.

## Na telefonie z Androidem

1. W aplikacji [Workbench VPN](phone-android.pl.md) naciśnij **Więcej**, a potem **Aplikacje przez VPN**.
2. Wyłącz aplikacje, które mają łączyć się poza VPN. Możesz wybrać do 50.

## Jeśli się nie udało

- **Program nadal łączy się przez VPN.** Zamknij go i uruchom ponownie. W Linuksie wybierz sam program, zwykle w `/usr/lib` lub `/opt`. Snap, Flatpak i AppImage nie działają w ten sposób.
- **Przy pozycji jest napis „nie znaleziono”.** Po aktualizacji plik programu znalazł się w innym miejscu. Usuń pozycję i wybierz program ponownie.
- **Program nie ma pola proxy.** Łatwiej będzie wybrać [**Cały komputer**](whole-computer.pl.md) i wskazać listę programów, które mają działać poza VPN.

Coś nie działa? Zapytaj AI albo napisz do projektu na [Telegramie](https://t.me/david1799) lub [GitHubie](https://github.com/DavidVoitenko/proxy-workbench/discussions).
