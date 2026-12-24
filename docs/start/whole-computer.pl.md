---
layout: guide
lang: pl
title: "Wybierz, co przechodzi przez VPN"
description: "Cały komputer czy tylko przeglądarka, wszystkie strony czy tylko niektóre."
entrance: open
order: 7
---

# Wybierz, co przechodzi przez VPN

[English](whole-computer.md)

Na początku VPN obsługuje przeglądarkę i większość programów. Niektóre programy go ignorują i łączą się z internetem jak wcześniej. Jeden przełącznik obejmuje wszystkie programy.

**Potrzebny przełącznik: Cały komputer**

## Cały komputer

1. Otwórz Proxy Workbench i po lewej wybierz **Internet**. Nie masz jeszcze aplikacji? [Pobierz ją](https://davidvoitenko.github.io/proxy-workbench/download.pl.html) i [bezpiecznie otwórz](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Naciśnij **Połącz** i poczekaj na komunikat **Połączono**.
3. Naciśnij **Wszystkie sposoby i ustawienia** i włącz **Cały komputer**. Widzisz **Włączone, bez serwera** i nie ma przełącznika? Aplikacja działa teraz bez serwera. Naciśnij **Połącz przez serwer**, a potem włącz **Cały komputer**. Aby za każdym razem łączyć się przez serwer, wybierz **Wszystkie sposoby i ustawienia → Wybierz, które strony idą przez połączenie**, zaznacz **Zawsze ukrywaj mój adres**, naciśnij **Zapisz** i połącz się ponownie.
4. System poprosi o zgodę. Na Macu lub Linuksie wpisz swoje hasło, a w Windows naciśnij **Tak**. To okno systemowe. Aplikacja nie widzi Twojego hasła.
5. Poczekaj, aż pod przełącznikiem pojawi się informacja **Wszystkie przeglądarki i aplikacje**.

![Włączony przełącznik Cały komputer, a pod nim informacja Wszystkie przeglądarki i aplikacje](../assets/screenshots/open/whole-computer.webp)

Gdy przełącznik jest włączony, aplikacja korzysta tylko ze sposobów prowadzących przez serwer. Wyłącz go, a VPN znów będzie obsługiwać tylko przeglądarkę i większość programów. Nic nie jest instalowane w systemie, dlatego po ponownym uruchomieniu aplikacji znów poprosi ona o zgodę.

## Tylko niektóre strony

1. Naciśnij **Wszystkie sposoby i ustawienia**, a potem **Wybierz, które strony idą przez połączenie**.
2. Wybierz jedną z trzech opcji:
   - **Wszystkie.**
   - **Tylko strony z mojej listy.** Pozostałe otwierają się bezpośrednio, tak jak bez VPN.
   - **Wszystkie oprócz.** To dobre rozwiązanie dla banku i innych stron, które nie działają przez VPN.
3. Wpisz adresy stron, każdy w osobnym wierszu.
4. Naciśnij **Zapisz**.

Strony otwierane bezpośrednio zawsze widzą Twój adres.

## Gdy VPN przestanie działać

Żeby strony nie widziały Twojego prawdziwego adresu, gdy VPN przestanie działać, otwórz **Wszystkie sposoby i ustawienia → Wybierz, które strony idą przez połączenie**, zaznacz **Nie wychodź do internetu, gdy połączenie zniknie** i naciśnij **Zapisz**. Strony w przeglądarce zaczekają, aż VPN znów będzie działać. Programy, które ignorują VPN, nadal będą łączyć się poza nim: włącz też dla nich **Cały komputer**. Zamknięcie aplikacji albo naciśnięcie **Rozłącz** wyłącza tę ochronę.

## Jeśli się nie udało

- **Zamknąłeś okno systemowe.** Włącz przełącznik ponownie i wyraź zgodę.
- **Korzystasz z komputera w pracy albo w szkole.** System może na to nie pozwolić. Zostaw przełącznik wyłączony. Przeglądarka będzie działać bez niego.
- **Jest włączony inny VPN.** Najpierw go wyłącz.
- **Linux nie pokazuje przełącznika.** Środowisko graficzne potrzebuje programu `pkexec`. Zainstaluj pakiet `polkit` (w niektórych systemach `pkexec`) i ponownie uruchom aplikację.
- **Strona nie chce się otworzyć.** Dodaj ją do listy **Wszystkie oprócz**.

Nie udało się? Zapytaj AI albo napisz do [pomocy projektu](https://github.com/DavidVoitenko/proxy-workbench/discussions).
