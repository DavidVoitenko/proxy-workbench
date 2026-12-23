---
layout: guide
lang: pl
title: "Przenieś aplikację na nowy komputer"
description: "W jednym folderze są serwery, ustawienia i wyniki. Skopiuj go, a aplikacja będzie działać dalej tak jak wcześniej."
entrance: open
order: 12
---

# Przenieś aplikację na nowy komputer

[English](new-computer.md)

Proxy, serwery, ustawienia i wyniki są w jednym folderze. Skopiuj go, a aplikacja będzie działać dalej tak jak wcześniej.

## Co zrobić

1. Zamknij aplikację na starym komputerze: na Macu z menu obok zegara, a w Windows wybierz **Quit Proxy Workbench** w menu Start. Zamknięcie jej strony nie wystarczy.
2. Otwórz folder z tabeli poniżej i przejdź poziom wyżej. Skopiuj cały folder `proxy-workbench` na pendrive.
3. Na nowym komputerze [pobierz aplikację](https://davidvoitenko.github.io/proxy-workbench/download.pl.html) i [przygotuj ją do użycia](../program/download-warnings.md#if-your-system-warns-about-a-download), ale jeszcze jej nie uruchamiaj.
4. Umieść folder `proxy-workbench` we wskazanym miejscu.
5. Uruchom aplikację. Proxy i ustawienia już tam będą. Naciśnij **Połącz**.
6. Usuń kopię z pendrive'a.

| System | Gdzie jest folder | Jak go otworzyć |
| --- | --- | --- |
| Windows | `%LOCALAPPDATA%\proxy-workbench` | Wklej tę ścieżkę w pasku adresu dowolnego folderu i naciśnij Enter |
| Mac | `~/Library/Application Support/proxy-workbench` | W Finderze naciśnij Cmd+Shift+G i wklej tę ścieżkę |
| Linux | Obok pliku AppImage, pod tą samą nazwą z dopiskiem `.profile` na końcu | Skopiuj razem plik i ten folder |

**Warto wiedzieć.** W folderze są Twoje linki i hasła. Nie wysyłaj go mailem i nie zostawiaj pendrive'a bez opieki.

## Jeśli się nie udało

- **Nie ma takiego folderu.** Korzystasz z przenośnej wersji na Windows? Jej dane są w folderze `data` obok programu — skopiuj właśnie ten folder. A może kiedyś wybrano inne miejsce? Aplikacja pokazuje je w sekcji **Jak to działa**.
- **Aplikacja na nowym komputerze jest pusta.** Folder jest w złym miejscu albo znajduje się w innym folderze o tej samej nazwie. Zamknij aplikację, sprawdź tabelę i spróbuj ponownie.
- **Aplikacja znowu prosi o login.** Loginy zapisywane przez sam system zostają na starym komputerze. Wpisz je ponownie.

Nie udało się? Zapytaj AI albo napisz do [pomocy projektu](https://github.com/DavidVoitenko/proxy-workbench/discussions).
