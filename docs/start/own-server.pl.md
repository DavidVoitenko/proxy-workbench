---
layout: guide
lang: pl
title: "Skonfiguruj własny serwer"
description: "Wynajmij mały serwer za granicą, a aplikacja zrobi z niego Twoje prywatne wyjście do internetu."
entrance: open
order: 8
---

# Skonfiguruj własny serwer

[English](own-server.md)

<!-- {% comment %} The site shows its own note about the version here. -->
> **Potrzebujesz wersji nowszej niż 3.3.3.** Numer Twojej wersji widać na dole strony aplikacji. Jeśli na [liście wydań](https://github.com/DavidVoitenko/proxy-workbench/releases) nie ma nic nowszego, tych przycisków nie ma jeszcze w aplikacji.
<!-- {% endcomment %} -->

Wynajmujesz mały serwer w innym kraju, a aplikacja go konfiguruje. Nikt inny z niego nie korzysta.

> **To jest trudniejsze niż inne instrukcje.** Trzeba wpisać dwa polecenia i zapłacić firmie hostingowej, czyli takiej, która wynajmuje serwery. Terminal to dla Ciebie nowość? Poproś kogoś, kto go zna, żeby usiadł obok Ciebie.

**Potrzebny przycisk: Skonfiguruj serwer**

## Co zrobić

1. Otwórz Terminal na Macu albo PowerShell w Windows. Wpisz `ssh-keygen -t ed25519` i naciskaj Enter, aż przestanie pytać. Tak powstaje plik klucza, który zastępuje hasło. Jeśli padnie pytanie o nadpisanie, wpisz `n`: masz już taki plik.
2. Wpisz `cat ~/.ssh/id_ed25519.pub`. Zobaczysz jeden wiersz, który zaczyna się od `ssh-ed25519`. Skopiuj go.
3. Zamów za granicą najmniejszy serwer z systemem **Debian** lub **Ubuntu**. Najpierw sprawdź cenę za miesiąc i to, czy firma przyjmuje Twoją kartę. Płać co miesiąc, a nie za cały rok. Wklej skopiowany wiersz tam, gdzie przy zamówieniu pytają o klucz SSH.
4. W Proxy Workbench wybierz **Otwarty internet**, potem na dole **Więcej** i **Własny serwer**.
5. W polu **Adres serwera** wklej adres nowego serwera. W polu **Plik klucza SSH na tym komputerze** wpisz `~/.ssh/id_ed25519`.
6. W polu **Strona maskująca** wpisz dużą zagraniczną stronę, która się u Ciebie otwiera. Obcy zobaczą ją zamiast Twojego serwera.
7. Kliknij **Zobacz, co się zmieni**. Zobaczysz listę zmian i odcisk serwera.
8. Porównaj ten odcisk z tym na stronie firmy hostingowej. Są różne? Nie idź dalej.
9. Kliknij **Skonfiguruj serwer** i poczekaj na słowo **Gotowe**.
10. Kliknij **Połącz** u góry.

<!-- screenshot: ../assets/screenshots/open/own-server-review.png | alt: Lista zmian na serwerze i jego odcisk -->

- Plik `id_ed25519` otwiera Twój serwer. Nigdy nikomu go nie wysyłaj.
- Firma hostingowa wie, kto płaci za serwer.
- Adres może później zostać zablokowany i nikt nie może obiecać, że tak się nie stanie.

## Jeśli się nie udało

- **„Nie udało się połączyć z serwerem”.** Sprawdź adres. Niektóre firmy hostingowe zamiast nazwy `root` używają innej, na przykład `ubuntu`: wpisz ją w polu **Użytkownik**.
- **Masz tylko hasło.** Otwórz konsolę serwera na stronie firmy hostingowej i zaloguj się. Uruchom to polecenie, a zamiast `LINE` wstaw swój wiersz z kroku 2: `umask 077; mkdir -p ~/.ssh; echo 'LINE' >> ~/.ssh/authorized_keys`
- **Strona firmy hostingowej nie pokazuje odcisku.** W tej samej konsoli uruchom `ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub`.
- **„Ta strona maskująca się nie nadaje”.** Wpisz inną dużą stronę.
- **Działało i przestało.** Kliknij **Sprawdź serwer**. Jeśli serwer działa, jego adres może być zablokowany: poproś firmę hostingową o inny.
- **Serwer nie jest już potrzebny.** Kliknij **Usuń z serwera**. Potem usuń sam serwer na stronie firmy hostingowej, inaczej nadal będziesz płacić.

Nie udało się? Zapytaj AI albo napisz do [pomocy projektu](https://github.com/DavidVoitenko/proxy-workbench/discussions).
