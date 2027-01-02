---
layout: guide
lang: pl
title: "Używaj Safari na Macu przez Proxy Workbench"
description: "Skieruj ruch z Safari przez Proxy Workbench za pomocą ustawień proxy systemu macOS, bez rozszerzenia do przeglądarki."
entrance: open
order: 41
---

# Używaj Safari na Macu przez Proxy Workbench

[English](safari-mac.md)

Korzystasz z Safari na Macu i chcesz puścić jego ruch przez Proxy Workbench, ponieważ nasze rozszerzenie działa w Chrome i Firefox, a nie w Safari.

Nie masz jeszcze aplikacji? [Zainstaluj ją na Macu](mac.md).

1. Otwórz Proxy Workbench na Macu, wybierz po lewej **Internet** i naciśnij **Połącz**.
2. Poczekaj na komunikat **Połączono** lub **Włączone, bez serwera**. W domyślnym trybie **Przeglądarka i większość programów** Proxy Workbench ustawia proxy HTTP i HTTPS systemu macOS dla aktywnego połączenia sieciowego, a Safari korzysta z niego automatycznie ([ustawienia proxy Apple](https://support.apple.com/guide/mac-help/mchlp2591/mac)).
3. Jeśli macOS poprosi o hasło administratora, aby zmienić ustawienia proxy sieciowego, potwierdź je w oknie systemowym.
4. Otwórz Safari i sprawdź, jaki adres widzą strony ([Sprawdź szybkość i adres](check-connection.pl.md)). Gdy aplikacja pokazuje **Włączone, bez serwera**, strony nadal widzą Twój własny adres.
5. Gdy skończysz, naciśnij **Rozłącz** w aplikacji lub na pasku menu Maca obok zegara. Proxy Workbench przywróci poprzednie ustawienia proxy systemu macOS.

Nie wpisuj haseł i nie korzystaj z bankowości przez darmowe serwery obcych osób ([Czy to jest bezpieczne?](is-it-safe.pl.md)).

## Jeśli się nie udało

- **Safari ignoruje proxy lub pokazuje stary kraj.** Sprawdź [Przekazywanie prywatne iCloud](https://support.apple.com/en-us/102602) w **Ustawienia systemowe → Konto Apple → iCloud → Przekazywanie prywatne** i wstrzymaj je na czas korzystania z Proxy Workbench albo włącz [**Cały komputer**](whole-computer.pl.md).
- **Chcesz sprawdzić, co ustawił macOS.** W Safari otwórz **Safari → Ustawienia → Zaawansowane → Proxy → Zmień ustawienia** ([Apple](https://support.apple.com/guide/mac-help/mchlp2591/mac)).
- **Inny VPN jest już włączony.** Rozłącz go lub zobacz [Zostaw inny VPN włączony podczas przeglądania](../vpn/connection-control.md#keep-another-vpn-on-while-browsing).
- **Brak internetu po awarii.** Otwórz Proxy Workbench ponownie, aby przywrócił ustawienia, lub zobacz [Napraw internet po VPN](fix-internet.pl.md).

Coś nie działa? Zapytaj AI albo napisz do projektu na [Telegramie](https://t.me/david1799) lub [GitHubie](https://github.com/DavidVoitenko/proxy-workbench/discussions).
