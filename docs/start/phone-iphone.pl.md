---
layout: guide
lang: pl
title: "Połącz iPhone’a: trzy sposoby"
description: "Z własnym serwerem, z darmowymi serwerami z komputera albo bez aplikacji przez tę samą sieć Wi-Fi."
entrance: open
order: 3
---

# Połącz iPhone’a: trzy sposoby

[English](phone-iphone.md)

Nie mamy własnej aplikacji na iPhone’a. Wszystko przygotowuje komputer, a iPhone skanuje jeden kod. Komputer i telefon muszą być w tej samej sieci Wi-Fi.

**Najpierw na komputerze:** otwórz Proxy Workbench, wybierz **Otwarty internet**, naciśnij **Połącz telefon**, a potem **iPhone**. Nie masz jeszcze aplikacji? [Pobierz ją](https://davidvoitenko.github.io/proxy-workbench/download.pl.html) i [bezpiecznie otwórz](../download-warnings.md#if-your-system-warns-about-a-download).

| | Czego potrzebujesz | Działa poza domem |
| --- | --- | --- |
| [1. Z własnym serwerem](#1-z-własnym-serwerem) | Link od usługi VPN, znajomej osoby albo z własnego serwera | Tak |
| [2. Bez własnego serwera](#2-bez-własnego-serwera) | Niczego | Tak, dopóki serwery z listy działają |
| [3. Bez aplikacji](#3-bez-aplikacji-przez-tę-sieć-wi-fi) | Włączonego komputera | Nie |

## 1. Z własnym serwerem

1. Na komputerze [dodaj link](i-have-a-key.pl.md), a potem wybierz **Z własnym serwerem**. Pojawi się kod.
2. Skieruj aparat iPhone’a na kod i otwórz stronę.
3. Wpisz liczbę pokazaną na komputerze i naciśnij **Odbierz**.
4. Naciśnij **Zainstaluj** i pobierz aplikację z App Store.
5. Wróć na stronę i naciśnij **Dodaj do** obok nazwy aplikacji.
6. Włącz połączenie w tej aplikacji. iPhone zapyta o konfigurację VPN. Naciśnij **Pozwól**.
7. Otwórz stronę, która wcześniej się nie otwierała.

<img src="../assets/screenshots/open/phone-qr.webp" alt="Komputer pokazuje kod dla iPhone’a i liczbę do wpisania" width="440">

Od tej pory telefon działa bez komputera. Kod umożliwia dostęp do Twojego serwera, więc nie pokazuj go nieznajomym.

## 2. Bez własnego serwera

1. Na komputerze wybierz **Bez własnego serwera**.
2. Naciśnij **Znajdź serwery i pokaż kod**. Komputer wyszuka i sprawdzi darmowe serwery.
3. Na iPhonie wykonaj kroki od 2 do 7 z poprzedniej części.

Lista w telefonie aktualizuje się, gdy komputer jest włączony, a oba urządzenia korzystają z tej samej sieci Wi-Fi. Poza domem telefon zachowuje ostatnią listę, ale darmowe serwery szybko przestają działać.

Serwery prowadzą nieznajome osoby i widzą, jakie strony otwierasz. Nie wpisuj przez nie haseł ani nie otwieraj banku.

## 3. Bez aplikacji, przez tę sieć Wi-Fi

1. Na komputerze naciśnij **Połącz** i poczekaj na komunikat **Połączono**.
2. Wybierz **Bez aplikacji, przez tę sieć Wi-Fi**. Pojawi się kod.
3. Zeskanuj go iPhone’em, a na stronie naciśnij **Kopiuj adres**.
4. Na iPhonie otwórz **Ustawienia → Wi-Fi** i naciśnij ikonę „i” obok swojej sieci.
5. Na samym dole otwórz **Konfiguruj proxy**, wybierz **Automatycznie**, wklej adres w polu **URL** i naciśnij **Zapisz**.
6. Wróć na stronę i naciśnij **Sprawdź**.

Ta metoda działa w Safari i większości aplikacji. Połączenia, gry, poczta i niektóre komunikatory łączą się z pominięciem komputera. Telegram ma na tej samej stronie własny przycisk. Kod działa dla jednego telefonu i wygasa po dwóch godzinach.

**Gdy skończysz,** w tym samym miejscu wybierz **Wył.**. W przeciwnym razie, gdy komputer będzie wyłączony, strony będą otwierać się bardzo wolno albo wcale.

## Jeśli się nie udało

- **Strona nie otwiera się w telefonie.** Sprawdź, czy telefon korzysta z tej samej sieci Wi-Fi. Sieć dla gości często odseparowuje urządzenia.
- **W App Store w Twoim kraju nie ma aplikacji.** Na komputerze naciśnij **Wybierz inną aplikację**.
- **Aplikacja od razu prosi o pieniądze.** Sprawdź, czy nazwa dewelopera zgadza się z nazwą na stronie. Istnieją podobne aplikacje, a niektóre uczciwe również są płatne. Możesz wybrać inną.
- **Telefon jest połączony, ale strony się nie otwierają.** Pokaż kod ponownie i przekaż nową listę albo skorzystaj z trzeciego sposobu.
- **Twój serwer nie pasuje.** Komputer poda przyczynę. Wybierz inną aplikację albo serwer.
- **Nie masz komputera.** Zainstaluj jedną z tych aplikacji i wklej link od swojej usługi VPN: Happ, Streisand, Karing, Hiddify albo Shadowrocket.

Te aplikacje tworzą inne osoby i projekt nie ma nad nimi kontroli. Wszystkie trzy sposoby sprawdziliśmy bez prawdziwego iPhone’a.
