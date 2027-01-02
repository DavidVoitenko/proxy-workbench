---
layout: guide
lang: pl
title: "Przekaż aplikację bez internetu"
description: "Przekaż aplikację i serwery na pendrivie, przez Bluetooth albo w tej samej sieci Wi-Fi. Sprawdź podpisany plik dla czterech systemów."
entrance: open
order: 15
---

# Przekaż aplikację bez internetu

[English](without-internet.md)

Druga osoba nie może otworzyć strony pobierania. Przekaż jej aplikację i działające serwery samodzielnie.

> **Ktoś przekazuje Ci aplikację?** Przyjmij ją tylko od znanej Ci osoby. Program od nieznajomego może zrobić wszystko na Twoim urządzeniu.

**Potrzebny przycisk: Udostępnij aplikację**

Aby jednym kliknięciem przygotować zestaw podróżny z wybranym krajem, instalatorami, profilami dla iPhone’a i krótką notatką, zobacz [Przygotuj się przed wyjazdem](before-a-trip.pl.md).

## Jeden plik dla czterech systemów

Plik `.pwpack` zawiera instalatory dla Windows, Maca, Linuksa i Androida oraz listę publicznych serwerów sprawdzonych przez projekt. Każdy może go przekazać na pendrivie, przez Bluetooth albo w sieci lokalnej. Możesz go sprawdzić bez internetu. VPN nadal potrzebuje działającego połączenia z internetem.

Od następnej aktualizacji po 4.8.0 projekt publikuje podpisany początek (`one/head`) oraz listę serwerów (`one/fresh.txt`) w gałęzi `spare`. Każdy, kto może otworzyć GitHub, złoży pełny plik `.pwpack` poleceniem `python -m proxy_workbench.delivery.offline_pack make --output proxy-workbench.pwpack --allow-network` (albo przygotuje [zestaw podróżny](before-a-trip.pl.md)). Standardowe wydania od 4.8.0 zawierają już wbudowany klucz aktualizacji projektu; opcja `--public-key-file publisher.pub` jest potrzebna tylko dla własnego klucza. Nigdy nie używaj klucza ani narzędzia dołączonego do nieznanego pliku.

1. Skopiuj plik na komputer. W tych poleceniach używamy nazwy `one.pwpack`. Zanim przekażesz plik dalej, sprawdź podpisy, datę ważności i sumy SHA-256.

   ```sh
   python -m proxy_workbench.delivery.offline_pack verify one.pwpack --public-key-file publisher.pub
   ```

2. Poszukaj `"ok": true`. Pole `bytes` pokazuje pełny rozmiar. Sprawdź nazwy w polu `files`, aby wybrać właściwy procesor. Aby zapisać instalatory w nowym folderze `apps`, uruchom:

   ```sh
   python -m proxy_workbench.delivery.offline_pack unpack one.pwpack --public-key-file publisher.pub --output apps
   ```

   Nic nie uruchamia się automatycznie. [Bezpiecznie otwórz właściwy plik](../program/download-warnings.md#step-3-open-the-file). Na Androida skopiuj właściwy plik APK do telefonu.

3. Gdy wróci internet, możesz przetestować serwery na docelowym komputerze. Wymaga to składnika sieciowego Workbench.

   **Sprawdzanie odbywa się poza połączeniem VPN Workbench.** Publiczne serwery mogą zobaczyć Twój adres. Tylko jeśli się na to zgadzasz, uruchom:

   ```sh
   python -m proxy_workbench.delivery.offline_pack check-servers one.pwpack --public-key-file publisher.pub --allow-network
   ```

   Do publicznej rezerwy trafią tylko te serwery, które odpowiedzą. Polecenie zatrzyma się, jeśli aplikacja korzysta z tego profilu albo zasady ochrony blokują sprawdzanie. Nie wyłączaj ochrony.

Plik traci ważność po trzech dniach od podpisania listy serwerów przez projekt. Jeśli sprawdzanie się nie uda, sprawdź zegar w systemie i poproś o świeży plik. Za każdym razem korzystaj z tego samego profilu Workbench, aby program pamiętał nowsze wersje i listy.

### Jeśli przygotowujesz plik albo GitHub nie działa

Wydawca umieszcza instalatory z jednego wydania, jego plik `SHA256SUMS` i podpisany plik `fresh.txt` w jednym folderze. W katalogu źródeł uruchom `python packaging/offline_pack.py --help`, aby zobaczyć dostępne opcje. Podaj wersję wydania i osobno zweryfikowaną sumę SHA-256 pliku `SHA256SUMS`. Pomiń `--output`, aby przed podpisaniem zobaczyć dokładny rozmiar. Podpisywać musi tylko wydawca. Wszyscy pozostali mogą przekazywać dalej ten sam plik.

Opcjonalne polecenia `fetch-list` i `fetch-update` wymagają `--allow-network`, ponieważ pobierają dane poza połączeniem VPN Workbench. Aby na przykład pobrać nową podpisaną listę do bieżącego folderu, uruchom:

```sh
python -m proxy_workbench.delivery.offline_pack fetch-list --output fresh.txt --allow-network --allow-backup
```

Z opcją `--allow-backup` polecenie najpierw próbuje GitHuba, a potem zapasowych adresów skonfigurowanych przez projekt. Udane przełączenie zapamiętuje na godzinę. Możesz też podać własny adres przez `--mirror https://…` (ta opcja włącza również `--allow-backup`). Pomiń tę opcję, aby korzystać wyłącznie z GitHuba. Jeśli nie skonfigurowano żadnego adresu zapasowego, dostępny jest tylko GitHub. Błędny podpis przerywa pobieranie. Dla Windows i Maca polecenie `python -m proxy_workbench.delivery.offline_pack fetch-update --help` pokazuje opcje zapisu podpisanej aktualizacji. Potrzebne będą wersja oraz osobno zweryfikowana suma SHA-256 pliku `updates.json`.

### Zapasowe miejsca na komputerze i Androidzie

Bez żadnej zmiany ustawień aplikacja pobiera listy serwerów z GitHuba, a gdy ten nie odpowiada, z kopii na jsDelivr i innych witrynach. Aktualizacje domyślnie pochodzą wyłącznie z GitHuba. Zapasowe miejsca pobierania dodają `raw.githubusercontent.com`, `cdn.jsdelivr.net` oraz Twój własny adres HTTPS dla aktualizacji, a także `proxyworkbench.com` i Twój adres dla list serwerów.

Od następnej aktualizacji po 4.8.0, gdy GitHub nie odpowiada, aplikacja szuka nowej wersji również w tych zapasowych miejscach. Znajduje się tam krótka notatka podpisana osobnym kluczem aktualizacji projektu (niezależnym od klucza list serwerów). Zawiera najnowszą wersję, sumy SHA-256 plików i części oraz wycofane wersje. Aplikacja ufa wyłącznie tej notatce i nigdy nie proponuje starszej ani wycofanej wersji. Jeśli te miejsca też są zablokowane, poproś o plik kogoś z dostępem do GitHuba lub przekaż go [przez Wi-Fi](#jesteście-w-jednym-miejscu-przez-wi-fi) albo [na pendrivie](#przenosisz-aplikację-na-pendrivie).

- **Na komputerze:** otwórz **Jak to działa → Aktualizacje → Zapasowe miejsca pobierania**, włącz przełącznik i opcjonalnie wpisz własny adres HTTPS. Nasze listy z innego adresu są przyjmowane tylko z naszym podpisem. Aktualizacja jest przyjmowana tylko z podpisem projektu i poprawną sumą SHA-256. Duże pliki przychodzą w sprawdzanych częściach, a przerwane pobieranie wznawia się od kolejnej części. **Diagnostyka** pokazuje źródło ostatniej listy i aktualizacji (Twój własny adres nigdy nie trafia do pakietu diagnostycznego).
- **Na Androidzie:** otwórz **Więcej → Dla zaawansowanych → Aktualizacja → Więcej → Zapasowe miejsca pobierania**. Aplikacja sięga po miejsca projektu tylko wtedy, gdy GitHub nie odpowiada albo gdy GitHub podaje nową wersję, ale nie udostępnia jej pliku. O Twój własny adres pyta przy każdym sprawdzeniu. Miejsce, do którego się zwraca, widzi Twój adres IP. Plik jest akceptowany tylko z podpisem naszej aplikacji. Źródło ostatnich list serwerów i aktualizacji widać na ekranie **Czy wszystko jest w porządku** oraz w jego zwykłym raporcie tekstowym (bez Twojego własnego adresu).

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
- **Hasło nie pasuje.** Porównaj je z tym zapisanym na kartce, grupa po grupie. Nie zawiera liter I, L, O ani U.
- **Przeglądarka ostrzega o certyfikacie strony.** To normalne: strona znajduje się na Twoim komputerze. Porównaj numer.
- **Druga osoba ma iPhone’a.** Zobacz instrukcję [Połącz iPhone’a](phone-iphone.pl.md).

Coś nie działa? Zapytaj AI albo napisz do projektu na [Telegramie](https://t.me/david1799) lub [GitHubie](https://github.com/DavidVoitenko/proxy-workbench/discussions).
