---
layout: guide
lang: pl
title: "Czy mogę używać Proxy Workbench w pracy?"
description: "Użytek komercyjny i wewnętrzny jest dozwolony na licencjach AGPL-3.0 i GPL-3.0. Co oznacza licencja prostymi słowami i o co zapytać administratora IT."
entrance: open
order: 4.8
---

# Czy mogę używać Proxy Workbench w pracy?

[English](use-at-work.md)

Tak. Licencje open source Proxy Workbench pozwalają na bezpłatne używanie w firmie, także do celów komercyjnych i wewnętrznych. Zanim zainstalujesz go na służbowym komputerze albo uruchomisz w sieci firmowej, zapytaj administratora IT. Ta strona nie jest poradą prawną.

## AGPL-3.0 i GPL-3.0 prostymi słowami

- **Program na komputer, pakiet Python i kontener:** [AGPL-3.0-only](https://github.com/DavidVoitenko/proxy-workbench/blob/main/LICENSE).
- **Aplikacja na Androida:** [GPL-3.0](https://github.com/DavidVoitenko/proxy-workbench/blob/main/native/android-vpn/LICENSE) (zawiera wbudowany silnik Mihomo).
- **Użytek wewnętrzny i komercyjny:** dozwolony bez opłat. Uruchamianie kopii wewnątrz jednej organizacji nie jest rozpowszechnianiem ([GNU GPL FAQ](https://www.gnu.org/licenses/gpl-faq.html#InternalDistribution)).
- **Zmiany trzymane wewnątrz firmy:** nie musisz ich publikować, jeśli nikt spoza organizacji nie dostaje zmodyfikowanej kopii ani nie korzysta z niej przez sieć.
- **Zmiany przekazywane na zewnątrz lub udostępniane przez sieć:** jeśli przekazujesz zmodyfikowaną kopię innym albo w ramach AGPL-3.0 udostępniasz zmienioną wersję użytkownikom zewnętrznym przez sieć, musisz udostępnić im zmieniony kod źródłowy na tej samej licencji ([AGPL-3.0](https://www.gnu.org/licenses/agpl-3.0.html)).
- **Nie ma gwarancji.** Więcej: [Licencje](../program/licences.md).

## Komputer służbowy i dane firmy

1. **Najpierw zapytaj administratora IT.** Zasady firmowe często ograniczają instalowanie aplikacji, zmianę ustawień proxy/DNS albo omijanie zapory sieciowej.
2. **Nigdy nie wysyłaj danych służbowych przez serwery obcych osób.** Darmowe publiczne serwery i proxy należą do nieznajomych, którzy widzą nazwy stron i niezaszyfrowany ruch ([Czy to bezpieczne?](is-it-safe.pl.md)). Do pracy używaj tylko zatwierdzonych proxy firmowych albo [własnego serwera](own-server.pl.md).
3. **Do przeglądu bezpieczeństwa.** Każdy docelowy host i plik lokalny opisano w [technicznej dokumentacji prywatności](../privacy-technical.md). Automatyczne sprawdzanie aktualizacji można wyłączyć zmienną `PROXY_WORKBENCH_UPDATES=off`.
4. **Przeczytaj licencje w aplikacji.** Na komputerze otwórz **Jak to działa → Licencje**. Na Androidzie otwórz **Więcej → Pomoc → Licencje**.

Sprawdź też lokalne przepisy: [Czy VPN jest legalny tam, gdzie mieszkasz?](is-vpn-legal.pl.md).

Coś nie działa? Zapytaj AI albo napisz do projektu na [Telegramie](https://t.me/david1799) lub [GitHubie](https://github.com/DavidVoitenko/proxy-workbench/discussions).
