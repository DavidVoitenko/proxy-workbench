---
layout: guide
lang: pl
title: "Fire TV Stick: zainstaluj naszą aplikację VPN"
description: "Zainstaluj Workbench VPN na Fire TV z Fire OS 7 lub nowszym, obsługuj go pilotem i usuń, gdy nie będzie już potrzebny."
entrance: open
order: 20.6
---

# Fire TV Stick: zainstaluj naszą aplikację VPN

[English](fire-tv.md)

**Potrzebny przycisk: Połącz**

## Czy zadziała na moim Fire TV

Otwórz Ustawienia → Mój Fire TV (albo Urządzenie i oprogramowanie) → Informacje i znajdź wersję systemu.

- **Fire OS 7 lub nowszy:** aplikację można zainstalować. Według [listy Amazona](https://developer.amazon.com/docs/device-specs/device-specifications-fire-tv-streaming-media-player.html) są to między innymi Fire TV Stick 4K (2023), 4K Max (2023) i 4K Plus (2025). Dotyczy to na przykład Sticka 3. generacji, Stick Lite i pierwszego 4K Max.
- **Fire OS 6 lub starszy:** nie zainstaluje się, bo nasza aplikacja wymaga Androida 8, a [Fire OS 6 to Android 7.1](https://developer.amazon.com/docs/fire-tv/fire-os-overview.html).
- **Vega OS:** nasz plik dla Androida tam się nie instaluje. Takie przystawki to na przykład 4K Select i modele z 2026 roku, zobacz [listę](https://developer.amazon.com/docs/device-specs/device-specifications-fire-tv-streaming-media-player.html).

Jeśli nie pasuje, użyj kabla HDMI z komputera albo [routera z własnym serwerem](tv-console-router.pl.md#dla-zaawansowanych-router).

## Zainstaluj naszą aplikację na Androida

1. Otwórz Ustawienia → Mój Fire TV → Informacje, wybierz nazwę urządzenia i naciśnij środkowy przycisk 7 razy. Pojawią się Opcje programisty.
2. W Amazon Appstore zainstaluj aplikację do pobierania plików z adresu, na przykład Downloader.
3. W Opcjach programisty [zezwól na aplikacje z nieznanych źródeł](https://developer.amazon.com/docs/fire-tv/connecting-adb-to-device.html) (albo Zainstaluj nieznane aplikacje) dla tej aplikacji.
4. Otwórz w niej [stronę pobierania](https://proxyworkbench.com/download.pl.html) i pobierz plik `android-armv7.apk` ([który plik](../phone/personal-vpn-android.md#which-file-to-take)). Jeśli Fire TV go odrzuci, pobierz `android-arm64.apk`.
5. Zainstaluj go, otwórz **Workbench VPN** i ponownie wyłącz zgodę z kroku 3.
6. Naciśnij **Połącz**, wybierz **Rozumiem, połącz** (także serwery innych osób) albo **Bez serwerów innych osób**, i zaakceptuj prośbę o połączenie VPN.

Nie wpisuj haseł i nie otwieraj banku przez serwery obcych osób.

## Pilot w naszej aplikacji na Androida

- Strzałki przesuwają jasną ramkę, środkowy przycisk zatwierdza, Wstecz wraca do poprzedniego ekranu.
- Naciśnij strzałkę w dół poniżej ostatniego wiersza, aby przejść do **Start**, **Kraje** i **Więcej**.
- Telewizor nie ma aparatu: kodu QR własnego serwera nie da się tutaj zeskanować.
- Jeśli aplikacja napisze, że Android nie pokazał okna zgody, VPN nie może się uruchomić. Wyłącz inny VPN ustawiony jako stały; jeśli to nie pomoże, użyj kabla albo routera.

## Usuń aplikację

Naciśnij **Rozłącz**, a potem na Fire TV otwórz Ustawienia → Aplikacje → Zarządzaj zainstalowanymi aplikacjami → Workbench VPN → [Odinstaluj](https://www.amazon.com/gp/help/customer/display.html?nodeId=G45H7PUWXUSTAY48).

Coś nie działa? Zapytaj AI albo napisz do projektu na [Telegramie](https://t.me/david1799) lub [GitHubie](https://github.com/DavidVoitenko/proxy-workbench/discussions).
