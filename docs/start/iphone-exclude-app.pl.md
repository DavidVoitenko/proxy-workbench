---
layout: guide
lang: pl
title: "Wyłącz VPN dla jednej aplikacji na iPhonie"
description: "Dlaczego iOS zwykle nie pozwala wykluczyć jednej aplikacji z VPN i jakie praktyczne obejścia działają na iPhonie."
entrance: open
order: 14.4
---

# Wyłącz VPN dla jednej aplikacji na iPhonie

[English](iphone-exclude-app.md)

System iOS zwykle nie pozwala standardowej aplikacji VPN wykluczyć innej aplikacji po nazwie. Apple ogranicza reguły Per-App VPN do urządzeń zarządzanych przez organizację za pomocą MDM ([Apple](https://support.apple.com/guide/deployment/depae3d361d0/web)). Dlatego ani [Hiddify](https://apps.apple.com/app/id6596777532), ani [Karing](https://apps.apple.com/app/id6472431552) nie mają listy wykluczeń aplikacji jak Android.

## Co można zrobić zamiast tego

### 1. Reguła według nazwy strony (domeny)

Jeśli jedna usługa odrzuca VPN, dodaj jej domenę (na przykład domenę banku) do reguł bezpośredniego połączenia w [Karing](https://apps.apple.com/app/id6472431552) lub [Streisand](https://apps.apple.com/app/id6450534064). Połączenia z tą domeną pójdą bezpośrednio, a reszta ruchu zostanie w VPN.

### 2. Wyłącz VPN na czas otwarcia tej aplikacji

Za pomocą aplikacji Apple **Skróty** ([Apple](https://support.apple.com/guide/shortcuts/apdfbdbd7123/ios)) i **Karing** utwórz dwie automatyzacje:

1. **Automatyzacja → + → Aplikacja**: wybierz aplikację, ustaw **Po otwarciu**, wybierz **Uruchamiaj natychmiast** i dodaj czynność **Karing** wyłączającą VPN.
2. Utwórz drugą automatyzację z opcją **Po zamknięciu**, która ponownie włącza **Karing**.

Pełne kroki znajdziesz w instrukcji [Automatyczne włączanie VPN na iPhonie](iphone-auto-vpn.pl.md). Pamiętaj, że gdy ta aplikacja jest otwarta, cały ruch iPhone’a idzie bezpośrednio bez VPN.

### 3. Reguły regionalne w aplikacji

Podczas konfiguracji wybierz kraj, w którym teraz jesteś: **Region** w [Hiddify](https://apps.apple.com/app/id6596777532) albo **Kraj lub region** w [Karing](https://apps.apple.com/app/id6472431552). Dzięki temu wiele lokalnych stron automatycznie połączy się bezpośrednio bez tworzenia własnej listy.

### 4. Przez komputer w domu

Gdy iPhone łączy się przez Proxy Workbench opcją **Bez aplikacji, przez to Wi-Fi** ([instrukcja](phone-iphone.pl.md#2-bez-aplikacji-przez-tę-sieć-wi-fi)), otwórz na komputerze **Wszystkie sposoby i ustawienia → Wybierz, które strony idą przez połączenie → Wszystkie oprócz**, dodaj domeny i naciśnij **Zapisz**.

Na Androidzie i komputerach wykluczenie jednej aplikacji po nazwie działa bezpośrednio ([Jeden program przez VPN](one-program.pl.md)).

## Pamiętaj

Każda strona lub aplikacja łącząca się bezpośrednio widzi Twój prawdziwy adres IP, a dostawca internetu widzi, że ją otwierasz. W przypadku bankowości, haseł i płatności bezpośrednie połączenie jest zwykle bezpieczniejsze niż korzystanie z darmowych serwerów prowadzonych przez nieznajomych.

Coś nie działa? Zapytaj AI albo napisz do projektu na [Telegramie](https://t.me/david1799) lub [GitHubie](https://github.com/DavidVoitenko/proxy-workbench/discussions).
