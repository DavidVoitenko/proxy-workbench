---
layout: guide
lang: pl
title: "VPN na telefonie lub tablecie Huawei"
description: "Sprawdź, czy Twoje urządzenie Huawei ma EMUI/HarmonyOS 2 do 4 czy HarmonyOS NEXT (5+), aby zainstalować Workbench VPN albo użyć proxy."
entrance: open
order: 2.3
---

# VPN na telefonie lub tablecie Huawei

[English](huawei.md)

Chcesz zainstalować Workbench VPN na urządzeniu Huawei i nie wiesz, czy plik `.apk` da się zainstalować, czy potrzebujesz proxy z komputera.

## Sprawdź zgodność z Androidem

Sprawdź Ustawienia → Informacje o telefonie (zobacz [pomoc Huawei](https://consumer.huawei.com/en/support/) i [Huawei Developers](https://developer.huawei.com/consumer/en/)):

| Wersja systemu | Czy uruchomi Workbench VPN? | Co zrobić |
| --- | --- | --- |
| EMUI 8 do 14 | Jeśli urządzenie obsługuje Androida 8 lub nowszego | Zainstaluj Workbench VPN według instrukcji poniżej |
| HarmonyOS 2 do 4 z obsługą aplikacji na Androida | Jeśli urządzenie obsługuje Androida 8 lub nowszego | Zainstaluj Workbench VPN według instrukcji poniżej |
| EMUI 5 lub starsza (Android 7 lub starszy) | Nie | Użyj proxy Wi-Fi z [komputera](tv-console-router.pl.md) albo [innego telefonu](share-from-phone.pl.md) |
| HarmonyOS NEXT / HarmonyOS 5+ | Nie | Nie uruchamia plików `.apk` z Androida; użyj proxy z [komputera](tv-console-router.pl.md), [innego telefonu](share-from-phone.pl.md) albo [routera](home-router.pl.md) |

## Instalacja na EMUI 8+ lub HarmonyOS 2 do 4 (Android)

1. Otwórz [stronę pobierania](https://proxyworkbench.com/download.pl.html#android) i pobierz plik `ARM64` `.apk`.
2. Otwórz Ustawienia → Zabezpieczenia (lub Bezpieczeństwo i prywatność) → Więcej ustawień → Instalowanie aplikacji z zewnętrznych źródeł i zezwól swojej przeglądarce.
3. Otwórz pobrany plik `.apk`. Jeśli ochrona HarmonyOS App Guard ostrzeże, że aplikacja nie pochodzi z AppGallery, kontynuuj tylko wtedy, gdy pobrano go z naszej oficjalnej strony i sprawdzono jego sumę SHA-256.
4. Otwórz Workbench VPN, naciśnij **Zacznij**, potem **Połącz** i potwierdź prośbę o VPN.
5. Wyłącz uprawnienie dla zewnętrznych źródeł z kroku 2. Opcjonalnie otwórz Ustawienia → Bateria → Uruchamianie aplikacji, znajdź Workbench VPN, wyłącz zarządzanie automatyczne i zostaw włączone działanie w tle, żeby telefon nie zamykał VPN.

Darmowe serwery należą do nieznajomych, którzy widzą, jakie strony odwiedzasz. Nie korzystaj przez nie z bankowości i nie wpisuj haseł ([Czy to bezpieczne?](is-it-safe.pl.md)).

## Jeśli się nie udało

- Plik się nie otwiera albo pokazuje brak zgodności. Twoje urządzenie może mieć HarmonyOS NEXT (5+) lub EMUI 5 albo starszą wersję. Użyj proxy Wi-Fi z [komputera](tv-console-router.pl.md), [telefonu z Androidem](share-from-phone.pl.md) albo [routera z własnym serwerem](home-router.pl.md).
- System zgłasza złośliwe oprogramowanie lub wirusa. Natychmiast się zatrzymaj i nie omijaj ostrzeżenia; sprawdź sumę SHA-256 pliku na stronie pobierania.
- VPN rozłącza się po zgaszeniu ekranu. Sprawdź ustawienie baterii Uruchamianie aplikacji z kroku 5.

Coś nie działa? Zapytaj AI albo napisz do projektu na [Telegramie](https://t.me/david1799) lub [GitHubie](https://github.com/DavidVoitenko/proxy-workbench/discussions).
