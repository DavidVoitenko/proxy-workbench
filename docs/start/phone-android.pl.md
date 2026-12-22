---
layout: guide
lang: pl
title: "Otwórz zablokowane strony na telefonie z Androidem"
description: "Zainstaluj jedną aplikację i naciśnij jeden przycisk. Na początek nie potrzebujesz komputera, klucza ani konta."
entrance: open
order: 5
---

# Otwórz zablokowane strony na telefonie z Androidem

[English](phone-android.md)

<!-- {% comment %} The site shows its own note about the version here. -->
> **Potrzebujesz aplikacji Workbench VPN nowszej niż 3.3.3.** Wersja 3.3.3 działa tylko z Twoim własnym serwerem Trojan/TLS i nie ma takiego przycisku. Jeśli na [liście wydań](https://github.com/DavidVoitenko/proxy-workbench/releases) nie ma nic nowszego, poczekaj na następną wersję.
<!-- {% endcomment %} -->

Na telefon jest osobna aplikacja, Workbench VPN. Na początek nie potrzebujesz komputera, klucza ani konta. Aplikacja jest przeznaczona dla telefonów z Androidem 10 lub nowszym.

> **Aplikacja jest nowa.** Nikt jeszcze nie sprawdził jej na prawdziwych telefonach, więc na Twoim może nie zadziałać. Możesz ją usunąć w każdej chwili.

**Potrzebny przycisk: Włącz (Turn on)**

## Co zrobić

1. Na telefonie otwórz [stronę pobierania](https://davidvoitenko.github.io/proxy-workbench/download.pl.html) i dotknij pliku dla Androida. Jego nazwa kończy się na `.apk`. Pobieraj go tylko stamtąd, nigdy z czatu.
2. Otwórz pobrany plik. Android zapyta, czy przeglądarka może instalować aplikacje. Zezwól na to i dotknij **Zainstaluj**.
3. Cofnij to zezwolenie: w ustawieniach telefonu wpisz w wyszukiwarkę „nieznanych aplikacji”, wybierz swoją przeglądarkę i wyłącz tę opcję. Wtedy żadna strona nie podsunie Ci w ten sposób aplikacji.
4. Otwórz **Workbench VPN**, znajdź blok **Otwarty internet (Open internet)** i dotknij **Włącz (Turn on)**.
5. Android ostrzeże, że aplikacja będzie mogła monitorować Twój ruch w sieci. Tak samo ostrzega przed każdym VPN. Zgódź się. W aplikacji pojawi się napis **Obejście jest włączone · bez serwera (Bypass is on · no server)**.
6. Otwórz stronę, która wcześniej się nie otwierała.

<!-- screenshot: ../assets/screenshots/open/android-on.png | alt: Napis w Workbench VPN na telefonie: Obejście jest włączone, bez serwera (Bypass is on, no server) -->

Ten sposób ukrywa przed filtrem nazwę strony. Twój adres IP, czyli numer Twojego połączenia, pozostaje taki sam. Dlatego do niektórych stron potrzebny jest także klucz.

## Dodaj klucz, jeśli jakaś strona nadal się nie otwiera

1. Skopiuj [klucz](i-have-a-key.pl.md) na telefonie.
2. Dotknij **Dodaj linki lub subskrypcję (Add links or a subscription)**, potem **Wklej ze schowka (Paste from the clipboard)** i **Dalej (Next)**. Aplikacja pokaże, co znalazła. Klucz nazywa się w niej „węzeł” (node).
3. Dotknij **Dodaj węzły (Add the nodes)**, a potem **Włącz (Turn on)**. Pojawi się napis **Połączono (Connected)**.

## Jeśli się nie udało

- **Telefon ostrzega przed plikiem.** „Nieznany deweloper” to zwykły komunikat przy aplikacji spoza sklepu. Jeśli telefon podaje nazwę wirusa albo ostrzega, że aplikacja jest szkodliwa, przerwij i nie wyłączaj ochrony.
- **Plik się nie instaluje.** W ustawieniach, w sekcji **Informacje o telefonie**, sprawdź, czy telefon ma Androida 10 lub nowszego. Wersja pasuje? Przepisz komunikat i [zapytaj nas](it-does-not-work.pl.md).
- **Chcesz zobaczyć, co jest zablokowane.** Wyłącz obejście i dotknij **Sprawdź obejście (Test the bypass)**. Aplikacja spróbuje otworzyć YouTube, Discord i Instagram.
- **Włączony jest inny VPN.** Android pozwala tylko na jeden. Wyłącz tamten.
- **Aplikacja banku nie chce działać.** Gdy z niej korzystasz, wyłącz obejście: dotknij **Wyłącz (Turn off)**.
- **Otwierają się tylko strony banków i urzędów.** Przeczytaj [Otwierają się tylko dozwolone strony](allowed-sites-only.pl.md).
- **Aplikacja zachowuje się dziwnie.** Prosimy, [napisz nam, co się stało](it-does-not-work.pl.md). To pomoże naprawić aplikację dla innych.
