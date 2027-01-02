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
3. Zamów najmniejszy serwer za granicą z systemem **Debian** lub **Ubuntu**. Najpierw sprawdź cenę miesięczną i płać co miesiąc, nie za cały rok. Wklej skopiowany wiersz w pole na klucz SSH podczas zamawiania.

## Potem pozwól aplikacji go skonfigurować

1. Otwórz Proxy Workbench i wybierz po lewej **Internet**. Nie masz jeszcze aplikacji? [Pobierz ją](https://proxyworkbench.com/download.pl.html) i [bezpiecznie otwórz](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Naciśnij **Wszystkie sposoby i ustawienia**, potem **Dla zaawansowanych** i **Skonfiguruj własny serwer**.
3. Wklej adres nowego serwera w polu **Adres serwera**. W polu **Plik klucza SSH na tym komputerze** wpisz `~/.ssh/id_ed25519`.
4. W polu **Strona maskująca** wpisz adres dużej zagranicznej strony, która otwiera się u Ciebie. Osoby z zewnątrz zobaczą tę stronę zamiast Twojego serwera.
5. Naciśnij **Zobacz, co się zmieni**. Porównaj odcisk klucza z tym na stronie firmy hostingowej. Różnią się? Zatrzymaj się.
6. Naciśnij **Skonfiguruj serwer** i poczekaj na komunikat **Gotowe**.
7. Naciśnij **Połącz**.

<!-- screenshot: ../assets/screenshots/open/own-server-review.png | alt: Lista zmian na serwerze i odcisk jego klucza -->

**Warto wiedzieć.** Firma hostingowa wie, kto płaci, a adres serwera może zostać później zablokowany. Plik `id_ed25519` umożliwia dostęp do serwera: nikomu go nie wysyłaj.

## Trzy sposoby połączenia na jednym serwerze

Wybierz tę instalację zamiast przycisku powyżej, jeśli chcesz mieć zapasowe sposoby połączenia dla komputera i telefonu z Androidem. Jeden adres obsługuje VLESS Reality z wymianą kluczy ML-KEM-768 i X25519, Hysteria 2 z maskowaniem Salamander oraz AmneziaWG. Zmiana sposobu połączenia nie pomoże, jeśli zablokowany zostanie cały adres.

Na komputerze otwórz folder z kodem źródłowym Proxy Workbench. Potrzebujesz Pythona 3.11 lub nowszego z pakietami z pliku `requirements.txt`, OpenSSH oraz wersji Go wskazanej w `native/android-vpn/engine/go.mod`. Go jest potrzebne tylko podczas instalacji. Serwer wymaga Debiana lub Ubuntu, procesora x86-64 lub ARM64, Pythona 3, systemd oraz nftables lub iptables.

W oknie 4.6 otwórz **Skonfiguruj własny serwer**. W polu **Sposób instalacji** wybierz **Własny serwer z trzema sposobami połączenia**. Jeśli brakuje Go lub plików źródłowych, wybierz **Wybierz instalację standardową**.

1. Wypełnij pola tak jak powyżej. Naciśnij **Zobacz, co się zmieni**. Gdy VPN jest rozłączony, aplikacja sprawdza stronę maskującą bezpośrednio i pobiera klucz serwera, jeśli zostawisz pole puste.
2. Sprawdź porty, programy i odcisk klucza SSH. Jeśli odcisk zgadza się z tym w panelu firmy hostingowej, potwierdź zmiany i naciśnij **Skonfiguruj trzy sposoby połączenia**. Przed zalogowaniem aplikacja czeka na Twoje potwierdzenie.
3. Dla komputera naciśnij **Kopiuj trzy klucze** i wklej ten wiersz w pole na klucz. Na telefonie zeskanuj jego kod QR. Naciśnij **Ukryj klucze**. Oba zestawy pozostają w folderze wskazanym na ekranie.

### Z terminala

Zastąp `SERVER` adresem serwera, a `COVER` nazwą strony maskującej bez `https://`. Uruchom to polecenie na komputerze.

```sh
python3 -m proxy_workbench.unblock.servers.strong install SERVER --cover COVER
```

1. Porównaj odcisk klucza SSH z panelem firmy hostingowej. Jeśli się zgadza, wpisz `yes`. Domyślne wartości to `root`, port 22 i `~/.ssh/id_ed25519`. Aby je zmienić, dodaj do każdego polecenia `--user ubuntu`, `--ssh-port 2222` lub `--identity PATH` z własnymi wartościami. Użytkownik musi mieć dostęp administratora bez pytania o hasło.
2. Sprawdź zmiany. Domyślne porty to 443 dla TCP i UDP oraz 51820 dla UDP. Aby wybrać inne, użyj `--port` i `--awg-port`. Program konfiguruje zaporę na serwerze. Jeśli firma hostingowa ma osobną zaporę, otwórz w niej te same porty. Wpisz `yes`, aby rozpocząć instalację. Komputer pobierze brakujące moduły Go, a serwer pobierze Mihomo z GitHuba. Obie usługi działają na osobnym koncie o nazwie `pwb-strong`.
3. Otwórz wskazany folder. Wklej cały wiersz z pliku `computer.txt` w pole na klucz w sekcji **Internet**. Aby przełączanie działało automatycznie, wybierz **Pierwszy działający po kolei**. Na Androidzie otwórz skaner kodów QR w Workbench VPN i zeskanuj plik `phone.svg` z ekranu komputera. Sprawdź, czy masz trzy wpisy, i zostaw włączony automatyczny wybór. Jeśli na liście są już inne serwery, aplikacja może wybierać również je.
4. Każde urządzenie otrzymuje własny zestaw. Pliki `.txt` i `.svg` dają taki sam dostęp. Traktuj je jak hasła i nie trzymaj ich w udostępnionych folderach.

### Zmiana portów, strony maskującej i kluczy

Wybierz dwa nowe wolne porty i zastąp `NEW-COVER` inną nazwą strony.

```sh
python3 -m proxy_workbench.unblock.servers.strong rotate SERVER --cover NEW-COVER --port 8443 --awg-port 51821
```

Poprzednie sposoby połączenia pozostają otwarte. Dodaj nowe zestawy na obu urządzeniach i wypróbuj nowe sposoby połączenia po kolei. Stare klucze działają, dopóki ich nie wycofasz. Potem uruchom jedno z poniższych poleceń.

- Aby wycofać stare sposoby połączenia i zostawić nowe, uruchom `python3 -m proxy_workbench.unblock.servers.strong finish SERVER`.
- Aby zostawić tylko poprzednie sposoby połączenia, uruchom `python3 -m proxy_workbench.unblock.servers.strong rollback SERVER`.

### Aktualizacje i usuwanie

Automatyczne aktualizacje są wyłączone. Uruchom `python3 -m proxy_workbench.unblock.servers.strong updates-on SERVER`, aby codziennie sprawdzać listę projektu na GitHubie pod kątem nowej wersji Mihomo. Serwer sprawdza sumy SHA-256 archiwum i programu oraz poprawność konfiguracji. Ponowne uruchomienie może przerwać połączenia Reality i Hysteria 2. Jeśli nowa wersja nie otworzy portów, przywracana jest poprzednia. Świeża instalacja buduje AmneziaWG osobno. Aby wyłączyć aktualizacje, uruchom `python3 -m proxy_workbench.unblock.servers.strong updates-off SERVER`.

Uruchom `python3 -m proxy_workbench.unblock.servers.strong remove SERVER`, aby usunąć usługi, harmonogram, pliki, reguły zapory i konto tej instalacji z serwera. Usuń stare wpisy i pliki na urządzeniach oraz zamknij porty otwarte w panelu firmy hostingowej. Opłaty za serwer trwają, dopóki nie anulujesz wynajmu.

## Jeśli się nie udało

- **„Nie udało się połączyć z serwerem”.** Sprawdź adres. Niektóre firmy zamiast `root` używają innej nazwy, na przykład `ubuntu`. Wpisz ją w polu **Użytkownik**.
- **Dostałeś tylko hasło.** Otwórz konsolę serwera na stronie firmy hostingowej i zaloguj się. Uruchom tę komendę, zastępując `LINE` swoim wierszem: `umask 077; mkdir -p ~/.ssh; echo 'LINE' >> ~/.ssh/authorized_keys`
- **Strona firmy hostingowej nie pokazuje odcisku klucza.** W tej samej konsoli uruchom `ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub`.
- **„Ta strona maskująca się nie nadaje”.** Wpisz adres innej dużej strony.
- **Działało, ale przestało.** Naciśnij **Sprawdź serwer**. Jeśli działa, adres mógł zostać zablokowany. Poproś firmę hostingową o inny.
- **Nie potrzebujesz już serwera.** Naciśnij **Usuń z serwera**. Potem usuń serwer na stronie firmy hostingowej, bo inaczej nadal będziesz za niego płacić.

Coś nie działa? Zapytaj AI albo napisz do projektu na [Telegramie](https://t.me/david1799) lub [GitHubie](https://github.com/DavidVoitenko/proxy-workbench/discussions).
