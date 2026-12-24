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

Na komputerze wybierz po lewej **Internet** i spójrz na duży komunikat: wyjaśnia, co się dzieje. Na telefonie z Androidem zacznij od [Czy wszystko jest w porządku](#czy-wszystko-jest-w-porządku). Po lewej nie ma sekcji **Internet**? Pobierz wersję 4.0.0 lub nowszą ze [strony pobierania](https://davidvoitenko.github.io/proxy-workbench/download.pl.html).

**Potrzebny przycisk: Spróbuj ponownie**

## Co mówi komunikat

| Widzisz | Co zrobić |
| --- | --- |
| **Brak połączenia** | Naciśnij duży okrągły przycisk. |
| **Szukamy serwera** trwa ponad trzy minuty | Naciśnij przycisk, aby zatrzymać wyszukiwanie, a potem naciśnij go ponownie. |
| **Połączono** albo **Włączone, bez serwera**, ale strona nadal się nie otwiera | Odśwież stronę. Nadal się nie otwiera? Naciśnij **Wszystkie sposoby i ustawienia**, potem **Sprawdź, dlaczego strona się nie otwiera**, i [wpisz jej adres](site-does-not-open.pl.md). |
| **Słabe połączenie** | Poczekaj minutę. Aplikacja wybiera inny serwer. |
| **Jeszcze się nie udało** | Naciśnij **Spróbuj ponownie**, a potem połącz się z inną siecią Wi-Fi albo hotspotem telefonu. |
| **Brak internetu** | Sprawdź Wi-Fi albo kabel. Aplikacja nie pomoże bez dostępu do internetu. |

## Własne proxy nie odpowiada

1. Naciśnij **Wszystkie sposoby i ustawienia**, potem **Dla zaawansowanych** i **Moje serwery**.
2. Naciśnij **Sprawdź wszystkie**. Przy działającym proxy lub serwerze pojawi się czas, na przykład **84 ms**.
3. Przy każdym widzisz **Nie działa**? Poproś sprzedawcę o inne proxy. Albo usuń je, wróć do sekcji **Internet** i naciśnij **Połącz**: aplikacja poszuka darmowych serwerów.

<!-- screenshot: ../assets/screenshots/open/keys-checked.png | alt: Lista serwerów po sprawdzeniu, z czasami i informacją Nie działa -->

## Internet całkiem zniknął

Zrób teraz zdjęcie tego fragmentu. Bez internetu nie uda Ci się go otworzyć.

1. Uruchom Proxy Workbench i wybierz **Internet**. Jeśli aplikacja informuje, że ustawienia sieciowe komputera nie zostały przywrócone, naciśnij **Szczegóły**, a potem **Przywróć ustawienia**. Jeśli duży przycisk pokazuje **Rozłącz**, naciśnij go.
2. Aplikacja się nie uruchamia? Wyłącz proxy ręcznie.
   - **Windows:** otwórz **Ustawienia → Sieć i internet → Proxy** i znajdź **Ręczna konfiguracja serwera proxy**. W Windows 11 naciśnij przycisk obok **Użyj serwera proxy**, wyłącz przełącznik i naciśnij **Zapisz**. W Windows 10 wyłącz **Użyj serwera proxy**.
   - **Mac:** otwórz **Ustawienia systemowe → Sieć**, wybierz swoje połączenie, a potem **Szczegóły → Proxy**. Wyłącz **Proxy WWW (HTTP)** i **Bezpieczne proxy WWW (HTTPS)**, a następnie naciśnij **OK**.

## Czy wszystko jest w porządku

W aplikacji na Androida otwórz **Więcej**, potem **Pomoc** i dotknij pierwszego wiersza **Czy wszystko jest w porządku**. Ten sam wiersz pojawia się też po nieudanym połączeniu w sekcji **Inne sposoby**.

1. Dotknij **Sprawdź**.
2. Poczekaj kilka sekund. Aplikacja sprawdza internet, ustawienia telefonu, listy serwerów i VPN, a potem podpowiada, co najpierw naprawić.
3. Każdy wiersz pokazuje stan i, jeśli aplikacja może pomóc, jeden przycisk. Na dole znajduje się jedno krótkie zdanie z informacją, co zrobić najpierw.
4. Jeśli chcesz napisać do zespołu projektu, dotknij **Kopiuj raport**. Tekst nie zawiera adresów, nazw sieci, stron ani aplikacji.

Gdy ukrywasz swój adres albo używasz podwójnej ochrony, bezpośrednie sprawdzanie sieci jest pomijane, chyba że wyrazisz na nie zgodę.

## Zapytaj innych

1. Na komputerze włącz tryb **Zaawansowany**, otwórz **Jak to działa** i naciśnij **Zgłoś problem**. Na telefonie z Androidem skopiuj raport zgodnie z opisem powyżej i przejdź do kroku 3.
2. Opisz, co zrobiłeś, i naciśnij **Kopiuj zgłoszenie**. Każdy może przeczytać to, co opublikujesz, więc nie podawaj swoich linków, haseł ani adresów serwerów.
3. Opublikuj raport w [dyskusjach projektu](https://github.com/DavidVoitenko/proxy-workbench/discussions). Możesz napisać w dowolnym języku. Potrzebujesz bezpłatnego konta GitHub, a ta strona jest po angielsku.

## Jeśli się nie udało

- **System nie pozwala otworzyć aplikacji.** Zobacz, [jak bezpiecznie ją otworzyć](../program/download-warnings.md#if-your-system-warns-about-a-download).
- **Za mało proxy.** Zobacz [znajdź działające darmowe proxy](find-free-proxies.pl.md).
- **Aplikacja w telefonie nie działa.** Zobacz instrukcję dla [Androida](phone-android.pl.md#jeśli-się-nie-udało) albo [iPhone’a](phone-iphone.pl.md#jeśli-się-nie-udało).

Coś nie działa? Zapytaj AI albo napisz do [pomocy projektu](https://github.com/DavidVoitenko/proxy-workbench/discussions).
