---
layout: guide
lang: pl
title: "Wybierz, co przechodzi przez VPN"
description: "Cały komputer czy tylko przeglądarka, wszystkie strony czy tylko niektóre."
entrance: open
order: 9
---

# Wybierz, co przechodzi przez VPN

[English](whole-computer.md)

Na początku VPN obsługuje przeglądarkę i większość programów. Niektóre programy go ignorują i łączą się z internetem jak wcześniej. Jeden przełącznik obejmuje wszystkie programy.

**Potrzebny przełącznik: Cały komputer**

## Cały komputer

1. Otwórz Proxy Workbench i po lewej wybierz **Otwarty internet**. Nie masz jeszcze aplikacji? [Pobierz ją](https://davidvoitenko.github.io/proxy-workbench/download.pl.html) i [bezpiecznie otwórz](../download-warnings.md#if-your-system-warns-about-a-download).
2. Naciśnij **Połącz** i poczekaj na komunikat **Połączono**.
3. Włącz **Cały komputer**.
4. System poprosi o zgodę. Na Macu lub Linuksie wpisz swoje hasło, a w Windows naciśnij **Tak**. To okno systemowe. Aplikacja nie widzi Twojego hasła.
5. Poczekaj, aż pod przełącznikiem pojawi się informacja **Wszystkie przeglądarki i aplikacje**.

<!-- screenshot: ../assets/screenshots/open/whole-computer.png | alt: Włączony przełącznik Cały komputer, a pod nim informacja Wszystkie przeglądarki i aplikacje -->

Po wyłączeniu przełącznika VPN znów będzie obsługiwać tylko przeglądarkę i większość programów. Nic nie jest instalowane w systemie, dlatego po ponownym uruchomieniu aplikacji znów poprosi on o zgodę.

## Tylko niektóre strony

1. Naciśnij **Wszystkie sposoby i ustawienia**, a potem **Wybierz, które strony mają przechodzić przez połączenie**.
2. Wybierz jedną z trzech opcji:
   - **Wszystko.**
   - **Tylko strony z mojej listy.** Pozostałe otwierają się bezpośrednio, tak jak bez VPN.
   - **Wszystkie oprócz.** To dobre rozwiązanie dla banku i innych stron, które nie działają przez VPN.
3. Wpisz adresy stron, każdy w osobnym wierszu.
4. Naciśnij **Zapisz**.

Strony otwierane bezpośrednio zawsze widzą Twój adres.

## Bez dostępu poza VPN

W tym samym miejscu zaznacz **Nie łącz z internetem, jeśli połączenie zostanie przerwane**. Jeśli VPN przestanie działać, strony zaczekają, aż połączenie wróci. Aby połączyć się bez VPN, naciśnij **Rozłącz**.

## Jeśli się nie udało

- **Zamknąłeś okno systemowe.** Włącz przełącznik ponownie i wyraź zgodę.
- **Korzystasz z komputera w pracy albo w szkole.** System może na to nie pozwolić. Zostaw przełącznik wyłączony. Przeglądarka będzie działać bez niego.
- **Jest włączony inny VPN.** Najpierw go wyłącz.
- **Linux nie pokazuje okna z prośbą o hasło.** Środowisko graficzne potrzebuje programu `pkexec`. Zainstaluj pakiet `polkit` i spróbuj ponownie.
- **Strona nie chce się otworzyć.** Dodaj ją do listy **Wszystkie oprócz**.
