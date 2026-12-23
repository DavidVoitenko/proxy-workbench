---
layout: guide
lang: pl
title: "Przekaż aplikację i klucze bez internetu"
description: "Przenieś aplikację i swoje klucze na inny komputer na pendrivie."
entrance: open
order: 11
---

# Przekaż aplikację i klucze bez internetu

[English](without-internet.md)

<!-- {% comment %} The site shows its own note about the version here. -->
> **Potrzebujesz wersji nowszej niż 3.3.3.** Numer Twojej wersji widać na dole strony aplikacji. Jeśli na [liście wydań](https://github.com/DavidVoitenko/proxy-workbench/releases) nie ma nic nowszego, tych przycisków nie ma jeszcze w aplikacji.
<!-- {% endcomment %} -->

Druga osoba nie może otworzyć strony pobierania ani wiadomości z kluczem. Zanieś jej aplikację i klucze na pendrivie. Klucze będą w pliku chronionym hasłem.

> **Ktoś przynosi pendrive Tobie?** Weź go tylko od osoby, którą znasz. Program z pendrive’a od obcej osoby może zrobić z Twoim komputerem wszystko. Ten, kto przynosi aplikację, najpierw ją sprawdza: zobacz krok 1.

**Potrzebny przycisk: Utwórz plik**

## Na Twoim komputerze

1. Pobierz aplikację dla drugiego komputera ze [strony pobierania](https://davidvoitenko.github.io/proxy-workbench/download.pl.html), w wersji na Windows lub na Maca. [Porównaj jej sumę kontrolną](../download-warnings.md#step-2-compare-the-checksum) i skopiuj plik na pendrive.
2. W Proxy Workbench wybierz **Otwarty internet**, potem **Telefon i inne osoby** i **Przekaż aplikację i klucze bez internetu**.
3. W polu **Które klucze przekazać** wybierz jeden klucz albo wszystkie działające.
4. Kliknij **Utwórz plik**. Zobaczysz, gdzie leży plik o nazwie zakończonej na `.pwopen`, i hasło do niego.
5. Skopiuj ten plik na pendrive. Hasło zapisz na kartce i trzymaj ją osobno, nie razem z pendrive’em.

<!-- screenshot: ../assets/screenshots/open/handoff-saved.png | alt: Plik z kluczami jest zapisany, a aplikacja pokazuje hasło do niego -->

## Na drugim komputerze

1. Skopiuj aplikację z pendrive’a i [bezpiecznie ją otwórz](../download-warnings.md#step-3-open-the-file). Skopiuj też plik `.pwopen`.
2. Przejdź w aplikacji do tego samego miejsca i kliknij **Mam plik od kogoś**.
3. Kliknij pole **Otrzymany plik (.pwopen)** i wybierz plik.
4. Wpisz hasło. Kliknij **Sprawdź plik**, a potem **Dodaj klucze i zapisz pliki**.
5. Kliknij **Połącz**.

Przy pierwszym połączeniu aplikacja i tak pobiera około 20 MB z serwisu GitHub, więc ten komputer raz potrzebuje otwartej sieci.

## Jeśli się nie udało

- **Nie możesz znaleźć zapisanego pliku.** Jego folder może być ukryty. Kliknij **Kopiuj** obok ścieżki. Na Macu naciśnij w Finderze Cmd+Shift+G i wklej ją. W Windows wklej ją w pasku adresu dowolnego folderu, usuń z końca nazwę pliku i naciśnij Enter.
- **„Składnik do połączenia się nie pobrał”.** GitHub jest tam zablokowany. Podłącz ten komputer jeden raz do innej sieci, na przykład u znajomych.
- **Hasło nie pasuje.** Porównaj je z kartką, grupa po grupie. Nigdy nie ma w nim liter I, L, O ani U.
- **Oba urządzenia są w jednym pokoju.** Przycisk **Udostępnij przez Wi-Fi** robi to samo bez pendrive’a.
- **Druga osoba ma telefon.** Skopiuj plik dla Androida na telefon za pomocą kabla. Aplikacja [działa bez klucza](phone-android.pl.md). Klucz dla iPhone’a mieści się w [kodzie na Twoim ekranie](phone-iphone.pl.md).

Nie udało się? Zapytaj AI albo napisz do [pomocy projektu](https://github.com/DavidVoitenko/proxy-workbench/discussions).
