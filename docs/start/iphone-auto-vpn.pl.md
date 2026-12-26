---
layout: guide
lang: pl
title: "Automatyczne włączanie VPN na iPhonie: nieznane Wi-Fi i wybrane aplikacje"
description: "Jak automatycznie włączać VPN na iPhonie za pomocą aplikacji Skróty, funkcji Łącz na żądanie i co obsługuje nasz generator profilu konfiguracji."
entrance: open
order: 14.1
---

# Automatyczne włączanie VPN na iPhonie: nieznane Wi-Fi i wybrane aplikacje

[English](iphone-auto-vpn.md)

Bez komputera iPhone może sam włączać VPN, gdy otwierasz wybraną aplikację albo wychodzisz z domowej sieci Wi-Fi, dzięki aplikacji Apple **Skróty** ([Apple](https://support.apple.com/guide/shortcuts/apdfbdbd7123/ios)) i [Karing](https://apps.apple.com/app/id6472431552). Aby VPN był włączony cały czas, użyj funkcji iOS **Łącz na żądanie** ([Apple](https://support.apple.com/guide/platform-support/sup7e57396ba/web)).

## Przy wybranej aplikacji

Hiddify nie ma akcji w Skrótach do uruchamiania tunelu spoza aplikacji, więc użyj **Karing**. Najpierw połącz się raz ręcznie w Karing, aby iOS zapisał konfigurację VPN.

1. Otwórz **Skróty** i przejdź do karty **Automatyzacja**.
2. Naciśnij **+** i wybierz **Aplikacja**.
3. Wybierz potrzebną aplikację, zostaw **Po otwarciu**, wybierz **Uruchamiaj natychmiast** i naciśnij **Dalej**.
4. Naciśnij **Nowa pusta automatyzacja**, wyszukaj **Karing**, dodaj akcję przełączania VPN i ustaw **ON** na włączone.
5. Naciśnij **Gotowe**. Aby wyłączać VPN po zamknięciu aplikacji, utwórz drugą automatyzację z opcją **Po zamknięciu** i wyłączonym przełącznikiem.

Na niektórych wersjach iOS przełącznik Karing w Skrótach może nie zmieniać stanu: wtedy naciśnij tarczę bezpośrednio w aplikacji Karing.

## W nieznanym Wi-Fi

Skróty reagują na nazwane sieci, a nie na dowolne nieznane Wi-Fi, więc wskaż swoją sieć domową:

1. W aplikacji **Skróty** otwórz **Automatyzacja → + → Wi-Fi** ([Apple](https://support.apple.com/guide/shortcuts/apdfbdbd7123/ios)).
2. Wybierz swoją sieć domową, wskaż rozłączenie z nią, wybierz **Uruchamiaj natychmiast** i dodaj akcję **Karing** włączającą VPN.
3. Utwórz drugą automatyzację, która wyłącza **Karing**, gdy łączysz się z domową siecią.

Aby VPN był połączony cały czas, otwórz **Ustawienia → VPN**, naciśnij „i” obok **Karing** i włącz **Łącz na żądanie** (lub opcję **Always keep connected** w aplikacji Karing).

Jeśli VPN cały czas włącza się sam i chcesz to zatrzymać, zobacz [Jak wyłączyć lub usunąć dowolny VPN](turn-off-vpn.pl.md).

Coś nie działa? Zapytaj AI albo napisz do projektu na [Telegramie](https://t.me/david1799) lub [GitHubie](https://github.com/DavidVoitenko/proxy-workbench/discussions).
