---
layout: guide
lang: pl
title: "Skonfiguruj własny serwer"
description: "Wynajmij mały serwer, a aplikacja skonfiguruje na nim VPN tylko dla Ciebie."
entrance: expert
order: 31
---

# Skonfiguruj własny serwer

[English](own-server.md)

Dla zaawansowanych. Wynajmujesz mały serwer w innym kraju, a aplikacja go konfiguruje. Nikt inny z niego nie korzysta, więc cała jego szybkość jest do Twojej dyspozycji.

> **To trudniejsze niż pozostałe instrukcje.** Trzeba wpisać dwie komendy i zapłacić firmie hostingowej, czyli firmie wynajmującej serwery. Nigdy nie używałeś terminala? Poproś kogoś, kto usiądzie obok Ciebie.

**Potrzebny przycisk: Skonfiguruj serwer**

## Najpierw wynajmij serwer

1. Otwórz Terminal na Macu albo PowerShell w Windows. Wpisz `ssh-keygen -t ed25519` i naciskaj Enter, aż program przestanie pytać. W ten sposób utworzysz plik, który umożliwi otwieranie serwera zamiast wpisywania hasła. Jeśli pojawi się pytanie o zastąpienie pliku, wpisz `n`: masz już taki plik.
2. Wpisz `cat ~/.ssh/id_ed25519.pub`. Zobaczysz jeden wiersz zaczynający się od `ssh-ed25519`. Skopiuj go.
3. Zamów najmniejszy serwer za granicą z systemem **Debian** lub **Ubuntu**. Najpierw sprawdź cenę miesięczną i płać co miesiąc, nie za cały rok. Wklej skopiowany wiersz w polu na klucz SSH podczas zamawiania.

## Potem pozwól aplikacji go skonfigurować

1. Otwórz Proxy Workbench i wybierz po lewej **Internet**. Nie masz jeszcze aplikacji? [Pobierz ją](https://proxyworkbench.com/download.pl.html) i [bezpiecznie otwórz](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Naciśnij **Wszystkie sposoby i ustawienia**, potem **Dla zaawansowanych** i **Skonfiguruj własny serwer**.
3. Wklej adres nowego serwera w polu **Adres serwera**. W polu **Plik klucza SSH na tym komputerze** wpisz `~/.ssh/id_ed25519`.
4. W polu **Strona maskująca** wpisz adres dużej zagranicznej strony, która otwiera się u Ciebie. Osoby z zewnątrz zobaczą tę stronę zamiast Twojego serwera.
5. Naciśnij **Zobacz, co się zmieni**. Porównaj odcisk palca z tym na stronie firmy hostingowej. Różnią się? Zatrzymaj się.
6. Naciśnij **Skonfiguruj serwer** i poczekaj na komunikat **Gotowe**.
7. Naciśnij **Połącz**.

<!-- screenshot: ../assets/screenshots/open/own-server-review.png | alt: Lista zmian na serwerze i jego odcisk palca -->

**Warto wiedzieć.** Firma hostingowa wie, kto płaci, a adres serwera może zostać później zablokowany. Plik `id_ed25519` umożliwia dostęp do serwera: nikomu go nie wysyłaj.

## Jeśli się nie udało

- **„Nie udało się połączyć z serwerem”.** Sprawdź adres. Niektóre firmy zamiast `root` używają innej nazwy, na przykład `ubuntu`. Wpisz ją w polu **Użytkownik**.
- **Dostałeś tylko hasło.** Otwórz konsolę serwera na stronie firmy hostingowej i zaloguj się. Uruchom tę komendę, zastępując `LINE` swoim wierszem: `umask 077; mkdir -p ~/.ssh; echo 'LINE' >> ~/.ssh/authorized_keys`
- **Strona firmy hostingowej nie pokazuje odcisku palca.** W tej samej konsoli uruchom `ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub`.
- **„Ta strona maskująca się nie nadaje”.** Wpisz adres innej dużej strony.
- **Działało, ale przestało.** Naciśnij **Sprawdź serwer**. Jeśli działa, adres mógł zostać zablokowany. Poproś firmę hostingową o inny.
- **Nie potrzebujesz już serwera.** Naciśnij **Usuń z serwera**. Potem usuń serwer na stronie firmy hostingowej, bo inaczej nadal będziesz za niego płacić.

Coś nie działa? Zapytaj AI albo napisz do projektu na [Telegramie](https://t.me/david1799) lub [GitHubie](https://github.com/DavidVoitenko/proxy-workbench/discussions).
