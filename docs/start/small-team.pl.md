---
layout: guide
lang: pl
title: "Małe biuro, odchodzący pracownicy i profile klientów"
description: "Udostępnij dostęp maksymalnie dziesięciu osobom, cofaj go po odejściu pracownika i oddziel konta klientów agencji."
entrance: expert
order: 34
---

# Małe biuro, odchodzący pracownicy i profile klientów

[English](small-team.md)

Prowadzisz mały zespół lub agencję i musisz zaprosić do dziesięciu osób, odciąć dostęp po odejściu pracownika oraz oddzielić konta klientów.

1. Najpierw przygotuj zaufane serwery. Sprawdź licencję i zasady w firmie ([Czy mogę używać Proxy Workbench w pracy?](use-at-work.pl.md)). Korzystaj z [własnego serwera](own-server.pl.md) albo płatnych proxy należących do zespołu — do danych służbowych nigdy nie używaj darmowych serwerów obcych osób.
2. Aby udostępnić połączenie maksymalnie dziesięciu osobom z jednym wspólnym adresem IPv4 na dedykowanym serwerze Linux, uruchom krok po kroku polecenie zespołowe ([Serwer Linux bez ekranu](../vpn/linux-server.md#team-server-for-up-to-ten-people)). Udostępnianie pozostaje wyłączone, dopóki nie dodasz `--confirm`. Polecenie obsługuje do trzech urządzeń na osobę, pokazuje dzienne limity transferu, prędkość i datę wygaśnięcia, a także pozwala zmieniać limity (`limits`) lub wypisać jednostkę `systemd` (`service`) bez modyfikowania systemu.
3. Jeśli zamiast tego chcesz udostępniać połączenie ze swojego komputera, otwórz **Internet → Wszystkie sposoby i ustawienia → Dla zaawansowanych → Udostępnij swój internet**, ustaw liczbę gości (do 20), dzienny transfer na osobę i liczbę dni (od 1 do 365), sprawdź otwarte porty i wyślij każdej osobie osobne zaproszenie ([Daj dostęp innym](../vpn/access-for-others.md)). Strony otwierane przez gości zobaczą Twój adres IP. Do prywatnych subskrypcji dla urządzeń (do 32 aktywnych dostępów, od 60 sekund do 90 dni) użyj funkcji [udzielania dostępu urządzeniom](../vpn/vpn-grants.md). Do dostępu tylko do odczytu do pul i kolekcji przez API v1 użyj [dostępu zespołowego](../gateway/team-access.md).
4. Cofnij wszystko dla odchodzącej osoby jednym działaniem. Powiąż raz identyfikatory dostępów urządzeń i kluczy API gościa każdej osoby poleceniem `team bind <member> <id>`. Gdy ktoś odchodzi, sprawdź podgląd poleceniem `team leave <member>` i potwierdź przez `team leave <member> --confirm`: polecenie cofnie wszystkie urządzenia tej osoby na serwerze, usunie jej stare prywatne pliki zaproszeń, cofnie powiązane dostępy urządzeń i klucze API gościa oraz wyświetli osobne listy `closed` i `failed`. Przy udostępnianiu z komputera naciśnij **Wyłącz** w wierszu tej osoby (goście Hysteria 2 mogą musieć połączyć się ponownie).
5. W razie potrzeby użyj logowania kontem służbowym (OIDC) dla HTTP API. Skopiuj gotowy przykład z [examples/team-oidc/](../../examples/team-oidc/compose.oidc.yml) (`oauth2-proxy` + `Caddy`): kontener API pozostaje w wewnętrznej sieci Docker bez wystawionych portów, a wyłączenie konta służbowego zamyka dostęp przy kolejnym sprawdzeniu `OIDC_COOKIE_REFRESH` (domyślnie co 15 minut). Ten przykład ogranicza tylko dostęp HTTP/API; dla tuneli VPN cofnij dostęp tej osoby poleceniem `team leave` albo zarządzaj urządzeniami przez własną sieć Headscale/Tailscale ([Użyj osobistego węzła wyjściowego Tailscale](../gateway/tailnet-exit.md)).
6. Wymień wspólne stałe klucze. Cofnięcie subskrypcji blokuje przyszłe pobrania, ale nie usuwa stałego klucza serwera zapisanego już na starym urządzeniu. Wymień ten klucz na swoim serwerze.
7. Oddziel konta klientów agencji (za zgodą klienta). Trzymaj osobne proxy każdego klienta w **Moje serwery proxy** albo utwórz po jednym lokalnym porcie TCP dla każdego klienta w **Brama rotacyjna → Porty grup** ([Porty grup](../gateway/group-ports.md)).
8. Przypisz każdy port klienta do osobnego profilu przeglądarki. Wyeksportuj porty do rozszerzenia przeglądarki ([Grupy przeglądarkowe](../gateway/browser-groups.md)) albo wyślij je do osobnych profili przyciskiem **Do przeglądarki antidetect** ([Przeglądarki antidetect](../gateway/antidetect.md)).

## Jeśli się nie udało

Jeśli Twój dostawca internetu blokuje połączenia przychodzące do udostępniania, rozważ [własny serwer](own-server.pl.md). Porty grup po restarcie aplikacji są wyłączone, więc włącz je ponownie w razie potrzeby. Jeśli były członek zespołu nadal się łączy, upewnij się, że na jego urządzeniu nie został skopiowany osobny stały klucz.

Coś nie działa? Zapytaj AI albo napisz do projektu na [Telegramie](https://t.me/david1799) lub [GitHubie](https://github.com/DavidVoitenko/proxy-workbench/discussions).
