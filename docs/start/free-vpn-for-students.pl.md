---
layout: guide
lang: pl
title: "Darmowy VPN dla studentów na prywatne urządzenia"
description: "Otwieraj publiczne materiały do nauki na własnym laptopie lub telefonie bez konta i karty, zgodnie z zasadami sieci uczelni."
entrance: open
order: 68
---

# Darmowy VPN dla studentów na prywatne urządzenia

[English](free-vpn-for-students.md)

Proxy Workbench jest darmowy, ma otwarty kod źródłowy i nie wymaga konta ani karty bankowej, więc studenci i uczniowie mogą używać go na prywatnych laptopach i telefonach tam, gdzie pozwalają na to lokalne zasady. Na zarządzanych komputerach szkolnych lub uczelnianych przestrzegaj regulaminu i poproś dział IT o sprawdzenie zablokowanych stron edukacyjnych, zamiast obchodzić filtry.

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.pl.html">Pobierz Proxy Workbench</a></p>

## Jak bezpiecznie używać do nauki

1. Najpierw sprawdź zasady sieci swojej szkoły lub uczelni ([W pracy](use-at-work.pl.md), [Dla nauczycieli i bibliotekarzy](teachers-and-libraries.pl.md)).
2. Przy czasopismach i artykułach naukowych najpierw wypróbuj oficjalny dostęp: proxy biblioteki, [eduroam](https://eduroam.org/), [OpenAthens](https://www.openathens.net/) albo legalne wersje open access przez [Unpaywall](https://unpaywall.org/).
3. Na własnym prywatnym urządzeniu pobierz Proxy Workbench ze [strony pobierania](https://proxyworkbench.com/download.pl.html) (albo wczytaj [rozszerzenie do przeglądarki](extension.pl.md), jeśli potrzebujesz tylko przeglądarki).
4. Jeśli używasz też uczelnianego VPN, zostaw wyłączoną opcję **Cały komputer** i dodaj portale uczelni oraz domeny biblioteki do listy **Wszystkie oprócz** ([poradnik o uczelnianym VPN](university-vpn.pl.md)).
5. Naciśnij **Połącz**, gdy otwierasz publiczne materiały do nauki, i naciśnij **Rozłącz**, zanim zalogujesz się na egzamin, do portalu uczelni, na pocztę albo do banku.

Nigdy nie wpisuj haseł ani danych logowania do egzaminów i nie przesyłaj dokumentów osobistych przez darmowe serwery nieznajomych ([Czy to bezpieczne?](is-it-safe.pl.md)). Do kont i codziennej nauki stabilniejszy i prywatny jest [własny serwer](own-server.pl.md).

## Czy mogę używać go razem z uczelnianym VPN?

Tak, w trybie samej przeglądarki. Zostaw wyłączony **Cały komputer**, dodaj wszystkie domeny uczelni w sekcji **Wszystkie sposoby i ustawienia → Wybierz, które strony idą przez połączenie → Wszystkie oprócz**, naciśnij **Zapisz** i zostaw wyłączoną opcję **Zawsze ukrywaj mój adres** ([instrukcja krok po kroku](university-vpn.pl.md)).

## Co zrobić, jeśli strona do nauki jest zablokowana na komputerze uczelni?

Nie obchodź filtrów na zarządzanym komputerze szkolnym ani uczelnianym. Wyślij dokładny adres URL i nazwę przedmiotu do działu IT lub bibliotekarza, korzystając z gotowego wzoru wiadomości w poradniku [Strona jest zablokowana w sieci szkolnej lub uczelnianej](school-or-university-block.pl.md).

## Czy bezpiecznie zdawać egzaminy lub logować się do portali uczelni przez darmowe serwery?

Nie. Darmowe serwery należą do nieznajomych, którzy widzą Twój adres IP i nazwy odwiedzanych stron. Zawsze rozłącz się albo dodaj domeny uczelni do listy **Wszystkie oprócz** przed logowaniem.

## Jeśli się nie udało

- **Portal uczelni odrzuca połączenie.** Dodaj wszystkie subdomeny uczelni do **Wszystkie oprócz**, zapisz i odśwież stronę.
- **Zarządzany laptop blokuje instalację lub ustawienia proxy.** Poproś dział IT uczelni, zamiast obchodzić zasady bezpieczeństwa na urządzeniu.
- **Wi-Fi uczelni wymaga logowania.** Najpierw otwórz zwykłą stronę w przeglądarce i zaloguj się; aplikacja potem wznowi wyszukiwanie.
- **Sieć przepuszcza tylko zatwierdzone strony.** Sprawdź, co nadal działa, w poradniku [Otwierają się tylko dozwolone strony](allowed-sites-only.pl.md).

Coś nie działa? Zapytaj AI albo napisz do nas na [Telegramie](https://t.me/david1799) lub [GitHubie](https://github.com/DavidVoitenko/proxy-workbench/discussions).
