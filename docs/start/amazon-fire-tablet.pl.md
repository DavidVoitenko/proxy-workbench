---
layout: guide
lang: pl
title: "VPN na tablecie Amazon Fire"
description: "Sprawdź, czy Twój tablet Fire ma Fire OS 7 czy starszą wersję, a następnie zainstaluj Workbench VPN lub użyj proxy przez Wi-Fi."
entrance: open
order: 3.7
---

# VPN na tablecie Amazon Fire

[English](amazon-fire-tablet.md)

Tablety Amazon Fire nie mają Google Play, a starsze wersje Fire OS są zbyt stare dla aplikacji Workbench VPN na Androida.

## Sprawdź wersję Fire OS

Otwórz **Settings → Device Options → System Updates**, aby zobaczyć wersję Fire OS (zobacz [listę modeli tabletów Amazon](https://developer.amazon.com/docs/device-specs/ft-identify-tablet-devices)):

- [Fire OS 8](https://developer.amazon.com/docs/fire-tablets/fire-os-8) (oparty na Androidzie 11, API 30) spełnia wymaganie wersji Androida. Są to na przykład Fire 7 (12. generacja, 2022), Fire HD 8 (12. generacja, 2022 i 2024), Fire HD 10 (13. generacja, 2023) oraz Fire Max 11 (13. generacja, 2023).
- [Fire OS 7](https://developer.amazon.com/docs/fire-tablets/fire-os-7) (oparty na Androidzie 9) też wystarczy.
- Fire OS 6 (oparty na Androidzie 7.1) lub starszy: Workbench VPN wymaga Androida 8 lub nowszego i nie zainstaluje się. Użyj proxy przez Wi-Fi z [telefonu](share-from-phone.pl.md) albo [komputera](tv-console-router.pl.md) lub użyj [routera](home-router.pl.md).

## Zainstaluj aplikację Android na Fire OS 7+

1. Otwórz Silk Browser na tablecie, wejdź na [stronę pobierania](https://proxyworkbench.com/download.pl.html#android) i pobierz plik `ARM64` `.apk`. Jeśli nie chce się zainstalować, spróbuj `ARMv7`.
2. Otwórz **Settings → Security & Privacy → Apps from Unknown Sources** (albo Install unknown apps).
3. Zezwól przeglądarce Silk Browser (lub aplikacji Pliki, którą otworzysz `.apk`) na instalowanie aplikacji.
4. Otwórz pobrany plik `.apk` i naciśnij **Install**.
5. Wróć do ustawienia z kroku 2 i ponownie wyłącz to pozwolenie.
6. Otwórz Workbench VPN, naciśnij **Zacznij**, potem **Połącz** i potwierdź prośbę o połączenie VPN.

Darmowe serwery należą do obcych osób, które widzą, jakie strony odwiedzasz. Unikaj przez nie bankowości i wpisywania haseł ([Czy to bezpieczne?](is-it-safe.pl.md)).

## Jeśli się nie udało

- **„There was a problem parsing the package”.** Najczęściej tablet działa na Fire OS 6 lub starszej wersji (Android 7.1 lub starszy) albo plik nie pobrał się do końca. Usuń plik i najpierw sprawdź wersję Fire OS.
- Błąd niewłaściwej architektury. Wypróbuj plik `ARMv7` `.apk` z tej samej strony pobierania.
- Ostrzeżenie o nieznanym deweloperze. To normalne poza sklepem Amazon Appstore. Jeśli komunikat wspomina o złośliwym oprogramowaniu lub wirusie, przerwij i nie wyłączaj zabezpieczeń.
- Potrzebujesz innego rozwiązania. Udostępnij VPN przez proxy Wi-Fi z [komputera](tv-console-router.pl.md) lub [telefonu z Androidem](share-from-phone.pl.md).

Coś nie działa? Zapytaj AI albo napisz do projektu na [Telegramie](https://t.me/david1799) lub [GitHubie](https://github.com/DavidVoitenko/proxy-workbench/discussions).
