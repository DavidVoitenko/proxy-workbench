---
layout: guide
lang: pl
title: "Przygotuj się przed wyjazdem"
description: "Zapisz aplikację, zapas serwerów i pliki offline, dopóki zwykły internet jeszcze działa."
entrance: open
order: 35
---

# Przygotuj się przed wyjazdem

[English](before-a-trip.md)

Wyjeżdżasz tam, gdzie strona pobierania lub zwykłe serwery mogą być zablokowane, dlatego chcesz mieć aplikację i działające serwery gotowe przed wyjazdem.

## Utwórz zestaw podróżny jednym kliknięciem

1. Otwórz **Narzędzia** i naciśnij **Zestaw podróżny**.
2. Wybierz kraj docelowy, format zapisu (**Archiwum ZIP** lub **Folder**), potrzebne instalatory (Windows, Mac, Linux, Android) i zostaw zaznaczoną opcję **Dodaj pliki konfiguracji dla iPhone’a**, jeśli zabierasz iPhone’a.
3. Naciśnij **Pokaż rozmiar i zawartość**. Aplikacja pokaże łączny rozmiar, ilość danych do pobrania i sposób weryfikacji jeszcze przed rozpoczęciem pobierania. Instalatory już sprawdzone na tym komputerze zostaną użyte ponownie bez ponownego pobierania.
4. Naciśnij **Utwórz zestaw**. Aplikacja:
   - zapisze świeże, podpisane listy serwerów (`servers/`) z pierwszeństwem dla wybranego kraju oraz zaszyfrowany plik `.pwopen` (hasło wyświetla się osobno i **nie** jest zapisywane w zestawie);
   - pobierze wybrane instalatory, porówna je z sumami kontrolnymi SHA-256 danego wydania i sprawdzi typ każdego pliku (`installers/`);
   - doda profile dla iPhone’a (`iphone/`: sing-box JSON i Clash YAML);
   - zapisze krótką notatkę w Twoim języku (`README-<lang>.html` i `README-<lang>.txt`) oraz `SHA256SUMS.txt`.
5. Zapisz hasło do pliku `.pwopen` osobno na papierze i skopiuj folder lub plik ZIP na pendrive’a albo telefon.

Ten sam generator działa z wiersza poleceń (zamień `XX` na dwuliterowy kod kraju ISO):

```sh
proxy-workbench unblock tripkit plan XX --platform windows-x64 --format zip --lang en
proxy-workbench unblock tripkit build XX --platform windows-x64 --format zip --lang en --yes
proxy-workbench unblock tripkit verify path/to/kit.zip
```

Jeśli masz już plik `.pwpack` ([Przekaż aplikację bez internetu](without-internet.pl.md)), dodaj `--pack file.pwpack`, aby utworzyć zestaw bez ponownego pobierania.

## Kroki ręczne

1. Zaktualizuj Proxy Workbench na komputerze i telefonie z Androidem, dopóki masz zwykły internet. Zapisz instalator na pendrivie lub telefonie ze [strony pobierania](https://proxyworkbench.com/download.pl.html) i [porównaj jego sumę kontrolną](../program/download-warnings.md).
2. Otwórz **Internet → Kraj** (na Androidzie: **Kraje**), sprawdź kilka potrzebnych krajów i oznacz gwiazdką działające serwery, aby aplikacja próbowała ich w pierwszej kolejności ([Wybierz kraj](choose-country.pl.md)).
3. Przygotuj zapas w zwykłej sieci Wi-Fi: na komputerze naciśnij raz **Połącz** i zezwól na darmowe serwery przyciskiem **Rozumiem, połącz**, aby aplikacja zapisała do 200 serwerów; na Androidzie otwórz **Więcej → Sieci z ograniczeniami** i naciśnij **Przygotuj** ([Otwierają się tylko dozwolone strony](allowed-sites-only.pl.md)).
4. Jeśli masz własny serwer, dodaj go w sekcji **Mam własne proxy** i sprawdź, czy się łączy ([Podłącz własny serwer](i-have-a-key.pl.md)). Darmowe serwery pojawiają się i znikają, więc nie nadają się do haseł ani bankowości.
5. Utwórz plik zapasowy `.pwopen` w sekcji **Wszystkie sposoby i ustawienia → Udostępnij aplikację → GitHub się nie otwiera? → Przekaż bez internetu → Utwórz plik**, a hasło zapisz osobno na papierze ([Przekaż aplikację bez internetu](without-internet.pl.md)).
6. Jeśli chcesz automatycznej ochrony w kawiarniach i hotelowym Wi-Fi, otwórz **Wszystkie sposoby i ustawienia → Wybierz, które strony idą przez połączenie → Obce sieci** i włącz **Włączaj VPN w sieciach, których nie oznaczono jako moje**. Przed wyjazdem sprawdź lokalne przepisy ([Czy VPN jest legalny tam, gdzie mieszkasz?](is-vpn-legal.pl.md)).

## Jeśli się nie udało

- **Zapas jest pusty lub nieaktualny.** Przed wyjazdem zezwól raz na darmowe serwery w zwykłej sieci Wi-Fi na komputerze albo ponownie naciśnij **Przygotuj** na Androidzie.
- **Strona pobierania nie otwiera się po przyjeździe.** Zainstaluj aplikację z pendrive’a lub pliku `.pwopen` albo przekaż ją z drugiego urządzenia przez Wi-Fi ([Przekaż aplikację bez internetu](without-internet.pl.md)).
- **Kraj docelowy ogranicza korzystanie z VPN.** Najpierw sprawdź lokalne prawo i nie włączaj aplikacji tam, gdzie jest to wymagane ([Czy VPN jest legalny tam, gdzie mieszkasz?](is-vpn-legal.pl.md)).

Coś nie działa? Zapytaj AI albo napisz do projektu na [Telegramie](https://t.me/david1799) lub [GitHubie](https://github.com/DavidVoitenko/proxy-workbench/discussions).
