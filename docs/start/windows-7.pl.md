---
layout: guide
lang: pl
title: "Windows 7: udostępnij VPN z nowszego komputera"
description: "Skieruj ruch przeglądarki na komputerze z Windows 7 przez Proxy Workbench działający na nowszym komputerze w domu."
entrance: open
order: 40
---

# Windows 7: udostępnij VPN z nowszego komputera

[English](windows-7.md)

Proxy Workbench nie działa na Windows 7, dlatego starszy komputer z Windows 7 może skorzystać z VPN nowszego komputera w tej samej sieci domowej.

1. Na nowszym komputerze z Windows, macOS lub Linux w tej samej sieci domowej otwórz Proxy Workbench, przejdź do **Internet** i naciśnij **Połącz**.
2. Otwórz **Wszystkie sposoby i ustawienia → Połącz telefon, telewizor, konsolę lub router → Telewizor i konsola → Konsola lub telewizor z ustawieniem proxy**, a potem naciśnij **Pokaż adres i port**. Zapisz **Adres** i **Port** (zwykle `8888`, `8080` lub `3128`).
3. Połącz komputer z Windows 7 z tym samym routerem domowym (Wi-Fi lub kabel, nie sieć gościnna).
4. Na Windows 7 otwórz **Panel sterowania → Sieć i Internet → Opcje internetowe → Połączenia → Ustawienia sieci LAN**.
5. Zaznacz **Użyj serwera proxy dla sieci LAN**, wpisz **Adres** i **Port** z nowszego komputera, zaznacz **Nie używaj serwera proxy dla adresów lokalnych** i kliknij **OK** dwa razy.
6. Otwórz stronę internetową na Windows 7 (za pierwszym razem może się nie załadować), naciśnij **Tak, zezwól** na nowszym komputerze i odśwież stronę.

[Microsoft zakończył aktualizacje zabezpieczeń dla Windows 7](https://learn.microsoft.com/en-us/lifecycle/products/windows-7) w styczniu 2020 roku. Nie używaj Windows 7 do bankowości internetowej, haseł do poczty ani ważnych kont i nie przesyłaj loginów przez darmowe serwery obcych osób ([Czy to jest bezpieczne?](is-it-safe.pl.md)).

Niektóre programy ignorują ustawienia proxy sieci LAN w Windows. W Firefox wybierz **Używaj systemowych ustawień serwera proxy** albo wpisz ten sam adres i port. Gdy nowszy komputer jest wyłączony lub udostępnianie się zatrzyma, odznacz **Użyj serwera proxy dla sieci LAN** na Windows 7, aby odzyskać dostęp do internetu.

## Jeśli się nie udało

- **Nowszy komputer nie pyta o zgodę.** Upewnij się, że oba komputery są w tej samej sieci (nie gościnnej). Jeśli zapora na nowszym komputerze zapyta o połączenia przychodzące, zezwól na nie.
- **Działało i przestało po restarcie.** Router mógł przydzielić nowszemu komputerowi nowy adres. Sprawdź stronę i zaktualizuj adres na Windows 7.
- **Brak internetu po zatrzymaniu.** Odznacz **Użyj serwera proxy dla sieci LAN** w oknie **Ustawienia sieci LAN** na Windows 7.

Coś nie działa? Zapytaj AI albo napisz do projektu na [Telegramie](https://t.me/david1799) lub [GitHubie](https://github.com/DavidVoitenko/proxy-workbench/discussions).
