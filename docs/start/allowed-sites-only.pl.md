---
layout: guide
lang: pl
title: "Otwierają się tylko dozwolone strony"
description: "Sprawdź, czy Twoja sieć ma listę dozwolonych stron i co możesz z tym zrobić."
entrance: open
order: 9
---

# Otwierają się tylko dozwolone strony

[English](allowed-sites-only.md)

<!-- {% comment %} The site shows its own note about the version here. -->
> **Potrzebujesz wersji nowszej niż 3.3.3.** Numer Twojej wersji widać na dole strony aplikacji. Jeśli na [liście wydań](https://github.com/DavidVoitenko/proxy-workbench/releases) nie ma nic nowszego, tych przycisków nie ma jeszcze w aplikacji.
<!-- {% endcomment %} -->

W niektórych sieciach komórkowych otwierają się tylko strony z zatwierdzonej listy: urzędów, banków i kilku dużych firm. Reszta nie odpowiada, zwykłe klucze też nie.

**Nikt nie może zagwarantować wyjścia z takiej sieci, ta aplikacja też nie.** Decyduje jedno: czy sieć przepuszcza adres **serwera wejściowego**, czyli pierwszego serwera, z którym się łączysz. To zależy od operatora i regionu i może się zmienić w ciągu jednego dnia.

**Potrzebny przycisk: Sprawdź, czy otwierają się tu tylko dozwolone strony**

## Co sprawdzić najpierw

1. W telefonie wyłącz Wi-Fi i każdy VPN, a potem włącz w ustawieniach hotspot (na iPhonie **Hotspot osobisty**). Na komputerze wybierz ten telefon na liście sieci Wi-Fi. Komputer korzysta teraz z internetu komórkowego.
2. W Proxy Workbench wybierz **Otwarty internet** i kliknij **Dlaczego ta strona się nie otwiera?**
3. Kliknij **Sprawdź, czy otwierają się tu tylko dozwolone strony** i przeczytaj odpowiedź.

<!-- screenshot: ../assets/screenshots/open/allowed-check.png | alt: Odpowiedź na pytanie, czy w sieci działa lista dozwolonych stron -->

- **„Ta sieć nie ma listy dozwolonych stron”.** Wystarczy [zwykły klucz](i-have-a-key.pl.md).
- **„W tej sieci otwierają się teraz tylko dozwolone strony”.** Najpierw spróbuj innej sieci. W domowym internecie często nie ma takiej listy. Nie masz innej sieci? Poproś osobę, która dała Ci klucz, o taki, który jest przeznaczony dla sieci z listą dozwolonych stron.

Nie masz komputera? Jeśli w telefonie strona Twojego banku się otwiera, a `wikipedia.org` i `github.com` nie, wygląda to na listę dozwolonych stron.

## Zanim zapłacisz za własny serwer wejściowy

- **Ile to kosztuje.** Płacisz za dwa serwery: jeden za granicą, a drugi w kraju. Każdy adres, który nie przejdzie, też kosztuje. Wybierz opłatę za godziny i ustal sobie limit wydatków.
- **Kto będzie wiedzieć, kim jesteś.** Firma hostingowa w kraju, czyli ta, która wynajmuje serwer, wie, komu go wynajmuje, i może powiedzieć o tym władzom. Aplikacja nie może tego ukryć. W Rosji takie firmy od grudnia 2023 roku [muszą ustalać tożsamość klientów](https://legalacts.ru/doc/postanovlenie-pravitelstva-rf-ot-29112023-n-2011-ob-utverzhdenii/).
- **Szanse mogą być mniejsze niż wcześniej.** W styczniu 2026 roku [prasa podała](https://kod.ru/vpn-fail-bely-spisok), że wiele takich serwerów przestało działać. Przyczyny oficjalnie nie potwierdzono.

Mimo to chcesz spróbować? Przejdź do instrukcji [Własny serwer wejściowy](own-entry-server.pl.md).

## Jeśli się nie udało

- **Sprawdzenie nie daje jasnej odpowiedzi.** Poczekaj kilka minut i spróbuj ponownie. Ograniczenia pojawiają się i znikają.
- **Wczoraj działało.** Lista się zmienia. Powtórz sprawdzenie i jeszcze raz spróbuj innej sieci.
- **Chcesz tylko zadzwonić lub napisać.** Do zwykłych rozmów telefonicznych i SMS-ów internet nie jest potrzebny.

Nie udało się? Zapytaj AI albo napisz do [pomocy projektu](https://github.com/DavidVoitenko/proxy-workbench/discussions).
