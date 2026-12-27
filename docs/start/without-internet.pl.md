---
layout: guide
lang: pl
title: "Przekaż aplikację bez internetu"
description: "Przekaż aplikację i swoje serwery komuś w pobliżu przez Wi-Fi, za pomocą kodów albo na pendrivie."
entrance: open
order: 15
---

# Przekaż aplikację bez internetu

[English](without-internet.md)

Druga osoba nie może otworzyć strony pobierania. Przekaż jej aplikację i działające serwery samodzielnie.

> **Ktoś przekazuje Ci aplikację?** Przyjmij ją tylko od znanej Ci osoby. Program od nieznajomego może zrobić wszystko na Twoim urządzeniu.

**Potrzebny przycisk: Udostępnij aplikację**

## Jesteście w jednym miejscu: przez Wi-Fi

1. Otwórz Proxy Workbench i wybierz po lewej **Internet**. Nie masz jeszcze aplikacji? [Pobierz ją](https://proxyworkbench.com/download.pl.html) i [bezpiecznie otwórz](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Naciśnij **Wszystkie sposoby i ustawienia**, a potem **Udostępnij aplikację**. Otwórz **GitHub się nie otwiera?** i naciśnij **Przekaż bez internetu**.
3. W polu **Dodaj aplikację dla** wybierz system drugiego urządzenia.
4. Naciśnij **Udostępnij przez Wi-Fi**. Zobaczysz kod QR i numer.
5. Druga osoba łączy się z tą samą siecią Wi-Fi, kieruje aparat na kod QR i otwiera stronę. Przeglądarka może ostrzec o certyfikacie: to normalne, strona znajduje się na Twoim komputerze. Następnie wpisuje numer.
6. Pobiera aplikację z tej strony i ją otwiera.

<img src="../assets/screenshots/open/handoff-page.webp" alt="Kod i numer dla drugiego urządzenia" width="440">

Z telefonu z Androidem można to zrobić szybciej: naciśnij **Więcej**, potem **Udostępnij aplikację**, **GitHub się nie otwiera?** i **Udostępnij przez Wi-Fi**. Sieć Wi-Fi nie musi mieć internetu. Wystarczy hotspot telefonu.

## Przenosisz aplikację na pendrivie

1. Pobierz aplikację dla drugiego komputera ze [strony pobierania](https://proxyworkbench.com/download.pl.html). [Porównaj sumę kontrolną](../program/download-warnings.md#step-2-compare-the-checksum) i skopiuj plik na pendrive.
2. Otwórz Proxy Workbench, wybierz **Internet**, następnie **Wszystkie sposoby i ustawienia** oraz **Udostępnij aplikację**. Otwórz **GitHub się nie otwiera?**, naciśnij **Przekaż bez internetu** i wybierz serwery w polu **Które serwery przekazać**.
3. Naciśnij **Utwórz plik**. Zobaczysz plik z nazwą kończącą się na `.pwopen` oraz hasło.
4. Skopiuj plik na pendrive. Zapisz hasło na kartce i przechowuj ją osobno.
5. Na drugim komputerze skopiuj oba pliki z pendrive’a i [bezpiecznie otwórz aplikację](../program/download-warnings.md#step-3-open-the-file).
6. W aplikacji przejdź do tego samego miejsca: **Udostępnij aplikację → GitHub się nie otwiera? → Przekaż bez internetu**. Naciśnij **Mam plik od kogoś**, wybierz plik kończący się na `.pwopen` i wpisz hasło.
7. Naciśnij **Sprawdź plik**, a potem **Dodaj serwery i zapisz pliki**. Na koniec naciśnij **Połącz**.

<!-- screenshot: ../assets/screenshots/open/handoff-saved.png | alt: Plik jest zapisany, a aplikacja pokazuje jego hasło -->

**Warto wiedzieć.** Osoba, której przekażesz swoje serwery, będzie z nich korzystać tak jak Ty. Przekazuj je tylko zaufanym osobom.

## Jeśli się nie udało

- **Nie możesz znaleźć zapisanego pliku.** Naciśnij **Kopiuj** obok jego ścieżki. Na Macu naciśnij Cmd+Shift+G w Finderze i wklej ścieżkę. W Windows wklej ją w pasek adresu folderu, usuń z końca nazwę pliku i naciśnij Enter.
- **Drugi komputer informuje, że brakuje części aplikacji.** Prawdopodobnie usunął ją program antywirusowy: [co zrobić](../program/download-warnings.md#the-antivirus-removes-only-the-network-component). Możesz też nacisnąć **Weź z pliku** i wybrać plik `.pwopen`, jeśli umieszczono w nim aplikację dla tego systemu.
- **Hasło nie pasuje.** Porównaj je z tym zapisanym na kartce, znak po znaku. Nie zawiera liter I, L, O ani U.
- **Przeglądarka ostrzega o certyfikacie strony.** To normalne: strona znajduje się na Twoim komputerze. Porównaj numer.
- **Druga osoba ma iPhone’a.** Zobacz instrukcję [Połącz iPhone’a](phone-iphone.pl.md).

Coś nie działa? Zapytaj AI albo napisz do projektu na [Telegramie](https://t.me/david1799) lub [GitHubie](https://github.com/DavidVoitenko/proxy-workbench/discussions).
