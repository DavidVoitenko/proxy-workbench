---
layout: guide
lang: pl
title: "Darmowy VPN na Windows bez rejestracji"
description: "Zainstaluj Proxy Workbench na Windows 10 lub 11 bez konta i reklam, zweryfikuj plik i połącz się jednym przyciskiem."
entrance: open
order: 61
---

# Darmowy VPN na Windows bez rejestracji

[English](free-vpn-windows.md)

Proxy Workbench to darmowy VPN o otwartym kodzie źródłowym dla Windows 10 i 11 (64-bit) bez konta, reklam i dokumentów. Naciśnij **Połącz**, a aplikacja poszuka działającego serwera lub proxy, zachowując łatwe do przywrócenia ustawienia przeglądarki.

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.pl.html">Pobierz Proxy Workbench</a></p>

## Jak połączyć się na Windows

1. Pobierz instalator Windows (lub archiwum przenośne) ze [strony pobierania](https://proxyworkbench.com/download.pl.html) i przed otwarciem porównaj sumę kontrolną SHA-256. Możesz też użyć PowerShell: `irm https://proxyworkbench.com/install.ps1 | iex` ([szczegóły jednego polecenia](connect.pl.md#one-command)).
2. Uruchom plik. Jeśli Windows pokaże komunikat „System Windows chronił ten komputer”, kliknij **Więcej informacji** i **Uruchom mimo to** ([dlaczego system ostrzega](../program/download-warnings.md#if-your-system-warns-about-a-download)).
3. Otwórz Proxy Workbench, wybierz po lewej **Internet** i naciśnij **Połącz**.
4. Przeczytaj pierwszą informację o darmowych serwerach: prowadzą je nieznajomi i widzą, jakie strony otwierasz. Naciśnij **Rozumiem, połącz** albo **Tylko bez cudzych serwerów**, aby je pominąć.
5. Poczekaj na **Połączono** albo **Włączone, bez serwera**. Dla aplikacji poza przeglądarką włącz [**Cały komputer**](whole-computer.pl.md). Gdy skończysz, naciśnij **Rozłącz**.

Darmowe serwery należą do nieznajomych: nadają się do publicznych stron i filmów, ale nie do haseł, bankowości ani dokumentów służbowych ([Czy to bezpieczne?](is-it-safe.pl.md)). Kod źródłowy jest otwarty na licencji AGPL-3.0-only.

## Dlaczego Windows SmartScreen ostrzega przed instalatorem?

Wersja dla Windows nie ma jeszcze płatnego podpisu wydawcy, więc SmartScreen pokazuje „Nieznany wydawca” nawet przy prawdziwym pliku. Najpierw sprawdź sumę kontrolną SHA-256 na stronie pobierania i nigdy nie wyłączaj Smart App Control ani ostrzeżeń antywirusa.

## Czy działa na Windows 7 albo ze Smart App Control?

Proxy Workbench nie uruchamia się na Windows 7; starszy komputer może zamiast tego pożyczyć połączenie z nowszego komputera w tej samej sieci domowej ([instrukcja dla Windows 7](windows-7.pl.md)). Smart App Control blokuje niepodpisane aplikacje, więc zostaw go włączonym i użyj innego komputera albo [telefonu z Androidem](phone-android.pl.md).

## Czy mogę skierować przez VPN tylko jeden program na Windows?

Tak. W **Wszystkie sposoby i ustawienia → Wybierz, które strony idą przez połączenie → Programy** wybierz **Tylko te programy przez VPN**, dodaj program i włącz **Cały komputer, wszystkie programy (VPN)** ([szczegóły](one-program.pl.md)).

## Jeśli się nie udało

- **Antywirus usuwa `mihomo-`.** To dołączony do aplikacji sieciowy komponent open source. Wykonaj [dokładne kroki](../program/download-warnings.md#the-antivirus-removes-only-the-network-component) zamiast wyłączać antywirusa.
- **Z VPN korzysta tylko przeglądarka.** Włącz [**Cały komputer**](whole-computer.pl.md) i potwierdź okno uprawnień Windows.
- **Brak internetu po awarii.** Otwórz ponownie Proxy Workbench, aby przywrócił ustawienia proxy, albo przeczytaj [Napraw internet po VPN](fix-internet.pl.md).

Coś nie działa? Zapytaj AI albo napisz do projektu na [Telegramie](https://t.me/david1799) lub [GitHubie](https://github.com/DavidVoitenko/proxy-workbench/discussions).
