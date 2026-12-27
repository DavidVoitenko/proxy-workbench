---
layout: guide
lang: pl
title: "VPN na Chromebooku: proxy lub aplikacja Android"
description: "Połącz Chromebooka przez proxy z telefonu lub komputera albo zainstaluj Workbench VPN przez Linuksa i ADB na prywatnym urządzeniu."
entrance: open
order: 3.6
---

# VPN na Chromebooku: proxy lub aplikacja Android

[English](chromebook.md)

Chcesz używać VPN na Chromebooku, ale ChromeOS nie instaluje plików `.apk` zwykłym kliknięciem jak telefon z Androidem.

## Najprostszy sposób: proxy z telefonu lub komputera

Nie potrzebujesz Linuksa ani ustawień deweloperskich ([ustawienia Wi-Fi w ChromeOS](https://support.google.com/chromebook/answer/1047420)):

1. Włącz udostępnianie z [telefonu z Androidem](share-from-phone.pl.md) albo [komputera](tv-console-router.pl.md) w tej samej sieci Wi-Fi (nie dla gości).
2. Na Chromebooku kliknij godzinę w prawym dolnym rogu → Ustawienia → Sieć → Wi-Fi → nazwa Twojej sieci.
3. Rozwiń sekcję Proxy, wybierz ręczną konfigurację serwera proxy i włącz opcję **Użyj tego samego serwera proxy dla wszystkich protokołów** (albo wklej link `/proxy.pac`, jeśli jest podany).
4. Wpisz **Adres** i **Port** widoczne na telefonie z Androidem lub komputerze. Pola loginu i hasła zostaw puste.
5. Otwórz dowolną stronę i naciśnij **Tak** na telefonie z Androidem lub **Tak, zezwól** na komputerze.

Gdy skończysz, przestaw Proxy z powrotem na bezpośrednie połączenie z internetem, bo inaczej Chromebook straci sieć. Tylko aplikacje korzystające z proxy wysyłają przez nie ruch.

## Zainstaluj aplikację Android przez Linuksa i ADB

Na prywatnym (niezarządzanym) Chromebooku, który obsługuje [aplikacje na Androida](https://support.google.com/chromebook/answer/7021273) oraz [Linuksa](https://support.google.com/chromebook/answer/9145439), możesz zainstalować Workbench VPN przez [debugowanie ADB](https://chromeos.dev/en/android-environment/deploying-apps):

Przed włączeniem ADB zrób kopię zapasową lokalnych plików. Późniejsze wyłączenie tej opcji może wymagać resetu do ustawień fabrycznych (Powerwash).

1. Otwórz Ustawienia → Dla programistów → Środowisko programistyczne Linux i wybierz **Włącz**.
2. W sekcji Środowisko programistyczne Linux otwórz **Twórz aplikacje na Androida** i włącz **Debugowanie ADB**. Chromebook uruchomi się ponownie.
3. Pobierz `.apk` ze [strony pobierania](https://proxyworkbench.com/download.pl.html#android): wybierz `x86-64` dla Chromebooków Intel/AMD albo `ARM64` dla Chromebooków ARM. Zapisz plik w folderze **Pliki systemu Linux**.
4. W terminalu Linuksa zainstaluj pakiet `adb`, jeśli go nie ma. Uruchom `adb connect arc`, potwierdź komunikat i wpisz `adb install filename.apk`.
5. Otwórz Workbench VPN z menu aplikacji, naciśnij **Zacznij** i **Połącz**.

Szkolne lub firmowe Chromebooki często blokują zarówno zmianę proxy, jak i ADB.

## Jeśli się nie udało

- Opcja ADB jest niewidoczna lub nieaktywna. Zarządzane Chromebooki szkolne lub firmowe wyłączają lokalne ADB; użyj proxy (jeśli jest dozwolone) albo [routera z własnym serwerem](home-router.pl.md).
- Aplikacja nie chce się zainstalować. Sprawdź, czy plik pasuje do procesora (`x86-64` lub `ARM64`).
- Uwaga o prywatności. Nie wpisuj haseł i nie otwieraj bankowości przez darmowe serwery obcych osób ([Czy to bezpieczne?](is-it-safe.pl.md)).

Coś nie działa? Zapytaj AI albo napisz do projektu na [Telegramie](https://t.me/david1799) lub [GitHubie](https://github.com/DavidVoitenko/proxy-workbench/discussions).
