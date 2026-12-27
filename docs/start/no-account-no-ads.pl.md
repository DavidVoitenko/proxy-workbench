---
layout: guide
lang: pl
title: "VPN bez rejestracji, reklam i dokumentów"
description: "Proxy Workbench nie wymaga konta, nie pokazuje reklam i nie prosi o dowód, e-mail ani numer telefonu. Sprawdź kroki połączenia i co zweryfikować."
entrance: open
order: 4.2
---

# VPN bez rejestracji, reklam i dokumentów

[English](no-account-no-ads.md)

Proxy Workbench i **Workbench VPN** nie wymagają rejestracji, nie pokazują reklam i nie proszą o dokumenty, e-mail, numer telefonu, kartę bankową ani potwierdzenie wieku. Pobierz aplikację, otwórz ją i naciśnij **Połącz**.

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.pl.html">Pobierz Proxy Workbench</a></p>

## Jak połączyć się bez rejestracji

1. Pobierz Proxy Workbench na komputer albo **Workbench VPN** na Androida ze [strony pobierania](https://proxyworkbench.com/download.pl.html). Na Windows i Mac najpierw sprawdź sumę kontrolną SHA-256 ([ostrzeżenia przy pobieraniu](../program/download-warnings.md#if-your-system-warns-about-a-download)).
2. Otwórz aplikację od razu: nie ma ekranu rejestracji, formularza e-mail ani kroku płatności.
3. Naciśnij **Połącz**. Przeczytaj pierwszą informację o darmowych serwerach, a potem naciśnij **Rozumiem, połącz** (albo **Tylko bez cudzych serwerów**, aby je pominąć).
4. Poczekaj na **Połączono** (także **Połączono** na Androidzie). Gdy skończysz, naciśnij **Rozłącz**.

Dla iPhone’a lub iPada zobacz [Darmowy VPN na iPhone’a bez komputera](iphone-without-computer.pl.md). Aby używać tylko przeglądarki bez instalacji programu, zobacz [Rozszerzenie do przeglądarki](extension.pl.md).

## Jak to działa tutaj

- **Bez konta.** Nie ma profili użytkowników, logowania ani własnych serwerów projektu.
- **Bez reklam i śledzenia.** Nie ma banerów, sieci reklamowych, statystyk użycia ani automatycznych raportów o awariach. Każdy adres, z którym łączy się aplikacja, jest wymieniony na stronie [Prywatność](../privacy.md).
- **Bez dokumentów.** Nikt nigdy nie prosi o paszport, dowód, numer telefonu, e-mail ani metodę płatności.
- **Otwarty kod i sprawdzone pliki.** Kod źródłowy jest otwarty ([AGPL-3.0-only](https://github.com/DavidVoitenko/proxy-workbench/blob/main/LICENSE) na komputerze, [GPL-3.0](https://github.com/DavidVoitenko/proxy-workbench/blob/main/native/android-vpn/LICENSE) na Androidzie) z sumami kontrolnymi SHA-256 wydań.

## Co sprawdzić w każdym darmowym VPN

- **Dlaczego jest darmowy?** Serwery kosztują. Sprawdź, czy aplikacja zarabia na reklamach, sprzedaży danych o przeglądaniu czy płatnych planach. Proxy Workbench korzysta z otwartych list serwerów innych osób zamiast utrzymywać płatną sieć.
- **Uprawnienia aplikacji.** Na Androidzie **Workbench VPN** prosi tylko o uprawnienie do VPN, o aparat wyłącznie do kodów QR i o własne aktualizacje ([wyjaśnienie uprawnień](android-permissions.pl.md)).
- **Czyste wyjście i własność.** Wybieraj narzędzia open source, które pozwalają czysto [wyłączyć lub usunąć VPN](turn-off-vpn.pl.md) i przełączyć się na [własny serwer](own-server.pl.md), kiedy potrzebujesz zaufania.

## Dlaczego jest darmowy bez reklam i konta?

Proxy Workbench to program open source, który łączy Cię przez publiczne listy serwerów i proxy innych osób albo przez Twój własny klucz. Nie ma subskrypcji, sieci reklamowej ani kont użytkowników do utrzymywania.

## Czy brak rejestracji oznacza, że jestem niewidzialny?

Nie. Ten, kto prowadzi darmowy serwer, nadal widzi Twój adres IP i nazwy otwieranych stron. Nigdy nie wpisuj haseł, nie otwieraj bankowości internetowej ani nie wysyłaj dokumentów przez serwery nieznajomych ([Czy to bezpieczne?](is-it-safe.pl.md)).

## Czy mogę używać go na telefonie również bez konta?

Tak. Na Androidzie 10 lub nowszym zainstaluj **Workbench VPN** ze strony pobierania i połącz się jednym dotknięciem bez zakładania profilu ([instrukcja dla Androida](phone-android.pl.md)).

## Jeśli się nie udało

- **System ostrzega przed niepodpisanym plikiem.** Porównaj sumę SHA-256 na stronie pobierania przed otwarciem ([szczegóły](../program/download-warnings.md#if-your-system-warns-about-a-download)).
- **Żaden darmowy serwer nie odpowiedział.** Naciśnij **Spróbuj ponownie**, wypróbuj inny kraj albo przeczytaj [Nie działa](it-does-not-work.pl.md).
- **Potrzebujesz logowania do banku lub ważnych kont.** Darmowe serwery należą do nieznajomych; użyj zamiast tego [własnego serwera](own-server.pl.md).

Coś nie działa? Zapytaj AI albo napisz do projektu na [Telegramie](https://t.me/david1799) lub [GitHubie](https://github.com/DavidVoitenko/proxy-workbench/discussions).
