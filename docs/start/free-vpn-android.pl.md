---
layout: guide
lang: pl
title: "Darmowy VPN na Androida bez rejestracji"
description: "Zainstaluj Workbench VPN na Androidzie 8 lub nowszym bez konta, reklam i zbędnych uprawnień, prosto z pliku APK."
entrance: open
order: 63
---

# Darmowy VPN na Androida bez rejestracji

[English](free-vpn-android.md)

**Workbench VPN** to darmowa aplikacja o otwartym kodzie źródłowym (GPL-3.0) na telefony i tablety z Androidem 8 lub nowszym. Nie wymaga konta, nie pokazuje reklam, nie potrzebuje komputera i pozwala połączyć się jednym dotknięciem.

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.pl.html">Pobierz Proxy Workbench</a></p>

## Jak zainstalować i połączyć się na Androidzie

1. Na telefonie otwórz [stronę pobierania](https://proxyworkbench.com/download.pl.html#android) i pobierz plik `.apk`. Wersja `ARM64` pasuje do prawie każdego nowoczesnego telefonu; starsze urządzenia i część przystawek TV wymagają `ARMv7`.
2. Otwórz plik. Gdy Android zapyta, zezwól przeglądarce na instalowanie aplikacji, a potem naciśnij **Zainstaluj**.
3. Uruchom **Workbench VPN**, naciśnij **Zacznij**, potem **Połącz**. Przeczytaj informację o darmowych serwerach i wybierz **Rozumiem, połącz** albo **Bez serwerów innych osób**.
4. Potwierdź prośbę Androida o VPN. Gdy zobaczysz **Połączono**, otwórz potrzebną stronę lub aplikację.
5. Następnie otwórz ustawienia Androida, wyszukaj „nieznane aplikacje” i wyłącz uprawnienie do instalacji dla przeglądarki.

Pełna instrukcja z funkcjami **Kraje**, **Do czego** (Wideo, Rozmowy, Gry, AI), ochroną **Szczelna** i **Double** oraz **Udostępnij VPN**: [instrukcja dla Androida](phone-android.pl.md). Darmowe serwery należą do nieznajomych: nie korzystaj przez nie z bankowości ani nie wpisuj haseł ([Czy to bezpieczne?](is-it-safe.pl.md)).

## Dlaczego aplikacja jest dostępna jako APK, a nie w Google Play?

Aplikacja jest publikowana w GitHub Releases jako podpisany plik APK z sumami kontrolnymi SHA-256, bez konta w sklepie i bez reklam. Zawsze pobieraj ją wyłącznie ze strony pobierania projektu, nigdy z czatów. Jeśli Android wymaga weryfikacji dewelopera dla niezweryfikowanych aplikacji, możesz też [zainstalować ją przez kabel USB](phone-android.pl.md#by-cable).

## Jakiej wersji Androida i jakich uprawnień wymaga?

Wymaga Androida 8 lub nowszego. Prosi tylko o uprawnienie do VPN, o dostęp do aparatu wyłącznie podczas skanowania kodu QR oraz o uprawnienie do instalowania własnych aktualizacji. Nigdy nie prosi o dostęp do kontaktów, lokalizacji, plików ani wiadomości ([wyjaśnienie uprawnień](android-permissions.pl.md)).

## Jak wykluczyć aplikację banku z VPN?

Otwórz **Więcej → Aplikacje przez VPN** i wyłącz swoją aplikację banku na liście. Możesz też wyszukiwać aplikacje po nazwie i wykluczyć z VPN Android Auto, SMS/RCS lub rozmowy przez Wi-Fi.

## Jeśli się nie udało

- **Samsung blokuje instalację.** Na czas instalacji wyłącz **Auto Blocker** w **Ustawienia → Bezpieczeństwo i prywatność**, a potem włącz go z powrotem.
- **„Podczas analizowania pakietu wystąpił problem.”** Sprawdź **Ustawienia → Informacje o telefonie**: potrzebny jest Android 8 lub nowszy. Starsze telefony mogą korzystać z VPN udostępnionego z komputera ([szczegóły](tv-console-router.pl.md)).
- **„Aplikacja nie została zainstalowana, ponieważ nie jest zgodna z telefonem.”** Wypróbuj plik APK `ARMv7` ze strony pobierania (albo `x86-64` dla Chromebooka lub emulatora).
- **Działa inny VPN.** Android pozwala tylko na jeden VPN naraz. Najpierw rozłącz drugą aplikację.

Coś nie działa? Zapytaj AI albo napisz do nas na [Telegramie](https://t.me/david1799) lub [GitHubie](https://github.com/DavidVoitenko/proxy-workbench/discussions).
