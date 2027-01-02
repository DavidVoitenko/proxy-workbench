---
layout: guide
lang: pl
title: "Darmowy VPN na Maca bez rejestracji"
description: "Używaj Proxy Workbench na macOS (Apple Silicon i Intel) bez konta i reklam, z obsługą Safari i trybu całego Maca."
entrance: open
order: 62
---

# Darmowy VPN na Maca bez rejestracji

[English](free-vpn-mac.md)

Proxy Workbench to darmowy VPN o otwartym kodzie źródłowym na macOS (Apple Silicon i Intel) bez konta, reklam i rejestracji. Domyślnie ustawia systemowe proxy macOS, dzięki czemu Safari i inne przeglądarki działają od razu, a po rozłączeniu przywraca poprzednie ustawienia.

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.pl.html">Pobierz Proxy Workbench</a></p>

## Jak połączyć się na Macu

1. Pobierz plik `.dmg` dla swojego Maca ze [strony pobierania](https://proxyworkbench.com/download.pl.html) (albo zainstaluj przez Terminal: `curl -fsSL https://proxyworkbench.com/install.sh | sh`) i najpierw sprawdź sumę kontrolną SHA-256.
2. Otwórz obraz dysku i przeciągnij Proxy Workbench do folderu **Aplikacje**.
3. Uruchom aplikację. Jeśli macOS wyświetli informację, że nie może zweryfikować aplikacji, kliknij **Gotowe**, otwórz **Ustawienia systemowe → Prywatność i ochrona → Ochrona** i kliknij **Otwórz mimo to** ([szczegóły](../program/download-warnings.md#if-your-system-warns-about-a-download)).
4. Wybierz po lewej **Internet** i naciśnij **Połącz**. Wpisz hasło administratora macOS, jeśli system zapyta o zmianę ustawień proxy.
5. Poczekaj na **Połączono** albo **Włączone, bez serwera**. Rozłącz się w aplikacji albo za pomocą ikony na pasku menu obok zegara.

Darmowe serwery prowadzą nieznajomi: nie korzystaj przez nie z bankowości internetowej, nie wpisuj haseł i nie otwieraj dokumentów służbowych ([Czy to bezpieczne?](is-it-safe.pl.md)). Dla programów, które ignorują proxy systemowe, włącz [**Cały komputer**](whole-computer.pl.md).

## Dlaczego macOS informuje, że nie może zweryfikować aplikacji?

Wersja dla Maca nie ma jeszcze płatnego podpisu Apple Developer, więc Gatekeeper ostrzega nawet przy prawdziwych plikach. Ten komunikat nie oznacza wykrycia złośliwego oprogramowania. Przed użyciem **Otwórz mimo to** sprawdź sumę kontrolną SHA-256 na stronie pobierania.

## Czy działa z Safari?

Tak. W domyślnym trybie **Przeglądarka i większość programów** Proxy Workbench aktualizuje ustawienia proxy HTTP i HTTPS w macOS, więc Safari korzysta z połączenia bez żadnego rozszerzenia ([instrukcja dla Safari na Macu](safari-mac.pl.md)).

## Czy mogę wybrać pojedyncze aplikacje do VPN na Macu?

Nie. macOS nie przekazuje aplikacji w pewny sposób informacji, który program otworzył połączenie, więc lista programów na Macu jest ukryta. Zamiast tego użyj opcji **Wszystkie oprócz** albo **Tylko strony z mojej listy** w sekcji **Wybierz, które strony idą przez połączenie** ([szczegóły](whole-computer.pl.md#tylko-niektóre-strony)).

## Jeśli się nie udało

- **Safari nadal pokazuje poprzedni kraj.** Wstrzymaj iCloud Private Relay w ustawieniach macOS albo włącz [**Cały komputer**](whole-computer.pl.md) ([instrukcja dla Safari](safari-mac.pl.md)).
- **Brakuje przycisku Otwórz mimo to.** Uruchom aplikację raz, aby macOS zapisał próbę; przycisk pojawia się na około godzinę.
- **Nie ma przycisku Gotowe.** Masz macOS 14 lub starszy. Kliknij **Anuluj**, potem w folderze **Aplikacje** kliknij aplikację, trzymając klawisz Control, wybierz **Otwórz** i jeszcze raz **Otwórz**.
- **Działa inny VPN.** Najpierw rozłącz drugi VPN albo zobacz [Połączono, ale nic się nie otwiera](connected-but-nothing-opens.pl.md).
- **Brak internetu po awarii.** Otwórz ponownie Proxy Workbench, aby przywrócił ustawienia proxy, albo zobacz [Napraw internet po VPN](fix-internet.pl.md).

Coś nie działa? Zapytaj AI albo napisz do nas na [Telegramie](https://t.me/david1799) lub [GitHubie](https://github.com/DavidVoitenko/proxy-workbench/discussions).
