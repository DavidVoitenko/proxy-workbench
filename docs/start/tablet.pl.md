---
layout: guide
lang: pl
title: "VPN na tablet: Android i iPad"
description: "Zainstaluj Workbench VPN na tablecie z Androidem (Android 8 lub nowszy) albo użyj darmowej aplikacji z App Store z naszą otwartą listą na iPadzie."
entrance: open
order: 3.5
---

# VPN na tablet: Android i iPad

[English](tablet.md)

Tak, to działa na tabletach. Tablet z Androidem (Android 8 lub nowszy) uruchamia bezpośrednio naszą darmową aplikację **Workbench VPN**. iPad (iPadOS 15 lub nowszy) łączy się przez darmową aplikację z App Store z naszą otwartą listą serwerów albo przez komputer lub telefon z Androidem.

**Potrzebny przycisk: Połącz**

## Na tablecie z Androidem

Potrzebujesz Androida 8 lub nowszego — konto nie jest potrzebne.

1. Na tablecie otwórz [stronę pobierania](https://proxyworkbench.com/download.pl.html#android) i naciśnij plik dla Androida (`.apk`). Najpierw pobierz `ARM64`; jeśli tablet go odrzuci, użyj `ARMv7` (albo `x86-64` na Chromebooku lub w emulatorze).
2. Otwórz pobrany plik. Zezwól przeglądarce na instalowanie aplikacji, gdy system zapyta, a potem naciśnij **Zainstaluj**.
3. Otwórz **Workbench VPN**, naciśnij **Zacznij**, potem **Połącz**.
4. Wybierz **Rozumiem, połącz**, aby uwzględnić darmowe serwery innych osób, albo **Bez serwerów innych osób**, aby je pominąć.
5. Potwierdź prośbę Androida o zgodę na VPN ([Google](https://support.google.com/android/answer/9089766)).
6. Poczekaj na komunikat **Połączono**, a potem w ustawieniach Androida wyłącz dla przeglądarki zgodę na instalowanie nieznanych aplikacji.

Błędy instalacji na Androidzie (w tym **Auto Blocker** na Samsungu), instalacja przez USB i dodatkowe opcje: [Otwórz zablokowane strony na telefonie z Androidem](phone-android.pl.md#does-not-install).

## Na iPadzie

Naszej aplikacji nie ma w App Store. Zamiast niej zainstaluj darmową aplikację zewnętrzną (tworzoną poza tym projektem) i dodaj naszą otwartą listę serwerów, sprawdzaną co 3 godziny:

1. Zainstaluj **Hiddify Proxy & VPN** z [App Store](https://apps.apple.com/app/id6596777532) (deweloper Holistic Resilience, iPadOS 15.5 lub nowszy). Jeśli nie ma jej w Twoim regionie, zainstaluj **Karing** z [App Store](https://apps.apple.com/app/id6472431552) (deweloper Supernova Nebula LLC, iPadOS 15.0 lub nowszy).
2. Otwórz [stronę serwerów](https://proxyworkbench.com/servers.pl.html) na iPadzie i przewiń do tabeli **Kraje**.
3. W Hiddify naciśnij **Hiddify** w wierszu dowolnego kraju poza własnym, potwierdź **Add profile?** → **OK** i naciśnij **Tap to connect**. W Karing naciśnij **Kopiuj link** i zaimportuj go według [instrukcji dla iPhone’a i iPada](iphone-without-computer.pl.md#jeśli-hiddify-nie-ma-w-twoim-app-store).
4. Zezwól na konfigurację VPN, gdy iPadOS zapyta ([Apple](https://support.apple.com/en-gb/guide/platform-support/sup7e57396ba/web)), i poczekaj na status **Connected**.

Możesz też połączyć iPada [przez komputer](phone-iphone.pl.md) albo [z telefonu z Androidem](android-hotspot-vpn.pl.md).

## Co warto wiedzieć

- Darmowe serwery należą do obcych osób, a ich właściciele widzą, jakie strony otwierasz. Nadają się do stron i wideo, ale nie do haseł, banku ani dokumentów. Zobacz [Czy to bezpieczne?](is-it-safe.pl.md).
- Aby przenieść własne serwery między urządzeniami z Androidem, użyj **Więcej → Przenieś na inny telefon** (działa też na tabletach).
- Darmowe serwery pojawiają się i znikają. Jeśli potrzebujesz stabilnego połączenia każdego dnia, dodaj [własny serwer](i-have-a-key.pl.md) albo [własne proxy](own-proxy.pl.md).

Coś nie działa? Zapytaj AI albo napisz do projektu na [Telegramie](https://t.me/david1799) lub [GitHubie](https://github.com/DavidVoitenko/proxy-workbench/discussions).
