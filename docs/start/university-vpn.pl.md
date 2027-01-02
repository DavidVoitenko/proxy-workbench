---
layout: guide
lang: pl
title: "VPN uczelniany i Proxy Workbench razem"
description: "Zostaw VPN uczelni włączony dla stron uczelni, a inne strony otwieraj w przeglądarce przez Proxy Workbench."
entrance: open
order: 38
---

# VPN uczelniany i Proxy Workbench razem

[English](university-vpn.md)

Potrzebujesz włączonego VPN uczelni dla portali uczelnianych i baz bibliotecznych, a jednocześnie chcesz otwierać inne strony przez Proxy Workbench tak, aby oba VPN-y nie przeszkadzały sobie nawzajem.

1. Najpierw sprawdź zasady sieci na swojej uczelni ([Czy mogę używać Proxy Workbench w pracy?](use-at-work.pl.md)). Połącz się z VPN uczelni jak zwykle.
2. Otwórz Proxy Workbench i przejdź do **Internet → Wszystkie sposoby i ustawienia → Wybierz, które strony idą przez połączenie**.
3. Wybierz **Przeglądarka i większość programów** i zostaw **Cały komputer** wyłączony. Dzięki temu Proxy Workbench użyje proxy systemowego i nie naruszy tunelu uczelni.
4. Wybierz **Wszystkie oprócz**, wpisz domeny uczelni po jednej w wierszu (portal, poczta, biblioteka) i naciśnij **Zapisz**. Te strony pójdą bezpośrednio przez VPN uczelni.
5. Wróć do **Internet** i naciśnij **Połącz**. Jeśli próbowałeś opcji **Cały komputer** i pojawił się konflikt, naciśnij **Połącz tylko przeglądarkę**. Jeśli pojawi się baner ostrzegający o innym VPN, naciśnij **Wpisz nazwy stron służbowych**, aby przejrzeć swoją listę.

Zostaw opcję **Zawsze ukrywaj mój adres** wyłączoną, gdy korzystasz z wyjątków dla stron: po jej włączeniu wyjątki są ignorowane.

Nigdy nie korzystaj z kont uczelnianych, egzaminów ani zasobów wewnętrznych przez darmowe serwery obcych osób ([Czy to jest bezpieczne?](is-it-safe.pl.md)). W systemach Windows i Linux możesz też wykluczyć aplikację komputerową w sekcji **Programy bez VPN** ([Jeden program przez VPN](one-program.pl.md)); na macOS użyj powyższej listy stron.

## Jeśli się nie udało

- **Portal uczelni prosi o ponowne logowanie lub odrzuca adres.** Dodaj wszystkie subdomeny uczelni do **Wszystkie oprócz**, zapisz i odśwież stronę.
- **VPN uczelni blokuje zmiany lokalnego proxy.** Zapytaj pomoc techniczną IT uczelni. Nie próbuj omijać zasad sieciowych ustawionych przez uczelnię.
- **Konflikt nadal występuje.** Zobacz [Zostaw inny VPN włączony podczas przeglądania](../vpn/connection-control.md#keep-another-vpn-on-while-browsing) albo sprawdź [Połączono, ale nic się nie otwiera](connected-but-nothing-opens.pl.md).

Coś nie działa? Zapytaj AI albo napisz do projektu na [Telegramie](https://t.me/david1799) lub [GitHubie](https://github.com/DavidVoitenko/proxy-workbench/discussions).
