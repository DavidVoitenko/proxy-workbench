---
layout: guide
lang: pl
title: "Nie działa: co teraz"
description: "Znajdź komunikat aplikacji i sprawdź, co nacisnąć."
entrance: both
order: 30
---

# Nie działa: co teraz

[English](it-does-not-work.md)

Spójrz na duży komunikat u góry sekcji **Otwarty internet**. Wyjaśnia, co się dzieje. Nie widzisz po lewej **Otwartego internetu**? Pobierz wersję 4.0.0 lub nowszą ze [strony pobierania](https://davidvoitenko.github.io/proxy-workbench/download.pl.html).

**Potrzebny przycisk: Spróbuj ponownie**

## Co mówi komunikat

| Widzisz | Co zrobić |
| --- | --- |
| **Brak połączenia** | Naciśnij duży okrągły przycisk. |
| **Szukanie serwera** trwa ponad trzy minuty | Naciśnij przycisk, aby zatrzymać wyszukiwanie, a potem naciśnij go ponownie. |
| **Połączono**, ale strona nadal się nie otwiera | Odśwież stronę. Nadal się nie otwiera? Naciśnij **Nie otwiera się strona?** i [wpisz jej adres](site-does-not-open.pl.md). |
| **Słabe połączenie** | Poczekaj minutę. Aplikacja wybiera inny serwer. |
| **Jeszcze nie** | Naciśnij **Spróbuj ponownie**, a potem połącz się z inną siecią Wi-Fi albo hotspotem telefonu. |
| **Brak internetu** | Sprawdź Wi-Fi albo kabel. Aplikacja nie pomoże bez dostępu do internetu. |

## Własny serwer nie odpowiada

1. Naciśnij **Wszystkie sposoby i ustawienia**, a potem **Wybierz lub sprawdź moje klucze**.
2. Naciśnij **Sprawdź wszystkie**. Przy działającym serwerze pojawi się czas, na przykład **84 ms**.
3. Przy każdym widzisz **Nie działa**? Poproś o nowy link albo usuń stare i naciśnij **Połącz**. Aplikacja poszuka darmowych serwerów.

<!-- screenshot: ../assets/screenshots/open/keys-checked.png | alt: Lista serwerów po sprawdzeniu, z czasami i informacją Nie działa -->

## Internet całkiem zniknął

Zrób teraz zdjęcie tego fragmentu. Bez internetu nie uda Ci się go otworzyć.

1. Uruchom Proxy Workbench. Jeśli zobaczysz **Przywróć ustawienia**, naciśnij ten przycisk. Jeśli go nie ma, naciśnij **Rozłącz**.
2. Aplikacja się nie uruchamia? Wyłącz proxy ręcznie.
   - **Windows:** otwórz **Ustawienia → Sieć i internet → Proxy**. W sekcji **Ręczna konfiguracja serwera proxy** wyłącz **Użyj serwera proxy**. W Windows 11 najpierw naciśnij przycisk obok tej opcji, a na końcu **Zapisz**.
   - **Mac:** otwórz **Ustawienia systemowe → Sieć**, wybierz swoje połączenie, a potem **Szczegóły → Proxy**. Wyłącz **Proxy WWW (HTTP)** i **Bezpieczne proxy WWW (HTTPS)**, a następnie naciśnij **OK**.

## Zapytaj innych

1. Włącz **Tryb zaawansowany**, otwórz **Jak to działa** i naciśnij **Zgłoś problem**.
2. Opisz, co zrobiłeś, i naciśnij **Kopiuj raport**.
3. Opublikuj raport w [dyskusjach projektu](https://github.com/DavidVoitenko/proxy-workbench/discussions). Możesz napisać w dowolnym języku. Potrzebujesz bezpłatnego konta GitHub, a ta strona jest po angielsku.

Każdy może to przeczytać, więc nigdy nie publikuj swoich linków, haseł ani adresów serwerów.

## Jeśli się nie udało

- **System nie pozwala otworzyć aplikacji.** Zobacz, [jak bezpiecznie ją otworzyć](../download-warnings.md#if-your-system-warns-about-a-download).
- **Za mało proxy.** Zobacz [znajdź działające darmowe proxy](find-free-proxies.pl.md).
- **Aplikacja w telefonie nie działa.** Zobacz instrukcję dla [Androida](phone-android.pl.md#jeśli-się-nie-udało) albo [iPhone’a](phone-iphone.pl.md#jeśli-się-nie-udało).
