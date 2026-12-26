---
layout: guide
lang: pl
title: "Wskazówka dla nauczycieli i bibliotekarzy"
description: "Skonfiguruj Proxy Workbench na wspólnym komputerze bez praw administratora i wyjaśnij odwiedzającym zasady bezpiecznego korzystania."
entrance: open
order: 4.9
---

# Wskazówka dla nauczycieli i bibliotekarzy

[English](teachers-and-libraries.md)

Opiekujesz się wspólnymi komputerami w szkole lub bibliotece i chcesz wygodnie skonfigurować aplikację bez praw administratora oraz wyjaśnić użytkownikom zasady bezpieczeństwa.

1. Najpierw sprawdź lokalne zasady. Zapoznaj się z regulaminem szkoły lub biblioteki ([Czy mogę używać Proxy Workbench w pracy?](use-at-work.pl.md), [VPN bez rejestracji i reklam](no-account-no-ads.pl.md)), ale na zarządzanych komputerach zapytaj administratora IT przed zmianą ustawień sieciowych.
2. Użyj wersji przenośnej bez praw administratora. Rozpakuj przenośny pakiet ZIP dla Windows do folderu użytkownika z prawem zapisu albo uruchom plik AppImage na Linuksie: żadna z tych wersji nie instaluje usługi systemowej ([Tryb przenośny](../program/portable.md)). Najpierw zweryfikuj sumę SHA-256 ([Ostrzeżenia przy pobieraniu](../program/download-warnings.md)).
3. Zapewnij każdemu odwiedzającemu osobną sesję gościa. Nigdy nie zapisuj haseł ani linków do prywatnych serwerów na wspólnym komputerze. Po zakończeniu naciśnij **Rozłącz**, zamknij aplikację i zakończ sesję gościa. [Polecenie czyszczenia](../privacy.md) zachowuje ustawienia, osobiste wpisy, kopie zapasowe i dane przeglądarki.
4. Przekaż trzy proste zasady. Darmowe serwery należą do obcych osób, więc korzystaj z nich tylko do otwartego przeglądania, nigdy do haseł, poczty ani bankowości ([Czy to jest bezpieczne?](is-it-safe.pl.md)). Zamykaj każdą stronę pokazującą [błąd certyfikatu](certificate-error.pl.md). Po zakończeniu naciśnij **Rozłącz** ([Jak wyłączyć lub usunąć dowolny VPN](turn-off-vpn.pl.md)).
5. Pomóż odwiedzającym bezpiecznie zacząć na własnych urządzeniach. Pokaż wbudowane demo w przeglądarce bez żądań sieciowych albo przekaż zweryfikowane pliki offline ([Przekaż aplikację bez internetu](without-internet.pl.md)).

## Jeśli się nie udało

Sprawdź uprawnienia zapisu do folderu oraz kwarantannę programu antywirusowego, jeśli plik zniknął ([Ostrzeżenia przy pobieraniu](../program/download-warnings.md)). Jeśli sieć przepuszcza tylko kilka stron, zobacz [Otwierają się tylko dozwolone strony](allowed-sites-only.pl.md).

Coś nie działa? Zapytaj AI albo napisz do projektu na [Telegramie](https://t.me/david1799) lub [GitHubie](https://github.com/DavidVoitenko/proxy-workbench/discussions).
