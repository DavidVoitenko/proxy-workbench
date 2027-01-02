---
layout: guide
lang: pl
title: "Napraw internet po VPN"
description: "Sprawdź, co zostawił wyłączony lub usunięty VPN w Windows, macOS lub Linuksie, przywróć ustawienia za Twoją zgodą i sprawdź kody błędów VPN w Windows."
entrance: both
order: 6.5
---

# Napraw internet po VPN

[English](fix-internet.md)

Wyłączyłeś lub usunąłeś VPN i strony przestały się otwierać. Inny program mógł zostawić po sobie proxy lub adres DNS. Jeśli chcesz najpierw wyłączyć albo usunąć sam VPN, zobacz [Jak wyłączyć lub usunąć dowolny VPN](turn-off-vpn.pl.md).

**Potrzebna karta: Napraw internet po VPN**

## 1. Sprawdź bez zmian

Otwórz kartę **Napraw internet po VPN** i naciśnij **Sprawdź**. Kontrola zostaje na Twoim komputerze, niczego nie zmienia i nie otwiera żadnych stron.

Sprawdza:
- Systemowe proxy i automatyczny wybór proxy (PAC lub WPAD) w Windows, macOS i Linuksie.
- Adresy DNS, w tym te wskazujące na `127.0.0.1` lub niedziałający adres, gdy nie działa żadna lokalna usługa DNS.
- Domyślne trasy i karty sieciowe pozostawione przez aplikacje VPN.
- Usługi w tle znanych narzędzi VPN i proxy.
- Zmienne środowiskowe proxy (`HTTP_PROXY`, `HTTPS_PROXY`, `ALL_PROXY`, `FTP_PROXY`, `NO_PROXY`).
- Proxy usług Windows (WinHTTP) i reguły DNS w Windows (NRPT).
- Aplikacje uruchamiane przy starcie i zaplanowane zadania, które mogą ponownie włączać proxy.

Nazwy aplikacji wyświetlane przy wierszu to tylko wskazówki. Prawdziwa przyczyna może być inna.

## 2. Naprawa za zgodą i Cofnij

Po sprawdzeniu aplikacja pokazuje listę bezpiecznych zmian z polami wyboru. Nic nie jest zaznaczone z góry.

1. Przeczytaj listę i zaznacz tylko te kroki, które chcesz wykonać.
2. Naciśnij **Zastosuj wybrane**. Przed każdym krokiem aplikacja zapisuje poprzednią wartość w pliku `~/.proxy-workbench/repair/undo.json`.
3. Aby przywrócić ustawienia, naciśnij **Sprawdź**, zaznacz zapisane kroki i naciśnij **Cofnij**.

Ponowne sprawdzenie nie psuje zapisanych kopii zapasowych. Jeśli inne narzędzie zmieniło ustawienie po zapisaniu kopii, aplikacja zostawi bez zmian i ustawienie, i kopię.

**Komputer służbowy lub zarządzany.** Jeśli wykryto zasady grupy, profile MDM lub reguły NRPT, karta pozwala tylko na sprawdzanie. Zapytaj administratora.

**Sam Proxy Workbench.** Jeśli aktywne jest własne połączenie, ochrona lub przywracanie aplikacji, karta tylko sprawdza ustawienia, aby nie kolidować z własnym przywracaniem. Aby usunąć wszystko, co ustawił Proxy Workbench, zobacz [Usuń aplikację](remove-the-app.pl.md).

## 3. Proxy włącza się samo z powrotem

Niektóre programy ponownie włączają systemowe proxy przy logowaniu lub według harmonogramu. Sprawdzenie oznacza:
- **Windows:** elementy Autostartu i włączone zaplanowane zadania, których nazwy lub polecenia wskazują na VPN albo zapis proxy (`ProxyEnable`, `ProxyServer`, `AutoConfigURL`, `winhttp set proxy`, `Set-ItemProperty` lub `reg add`).
- **macOS:** włączone pliki `.plist` w `~/Library/LaunchAgents`.
- **Linux:** włączone pliki `.desktop` w `~/.config/autostart`.

Wiersze oznaczone jako zapisujące proxy wskazują, że polecenie prawdopodobnie zmienia ustawienia proxy. Otwórz Autostart, Harmonogram zadań, Elementy logowania lub ustawienia autostartu środowiska graficznego, znajdź tę nazwę i wyłącz automatyczne proxy w samym programie.

## 4. WSL 2 i Docker

Obie opcje są proponowane osobno i działają tylko wtedy, gdy je zaznaczysz.

- **WSL 2 (Windows 11, kompilacja 22621 lub nowsza):** dodaje `dnsTunneling=true` i `autoProxy=true` w sekcji `[wsl2]` pliku `~/.wslconfig`, zachowując komentarze, znaki końca wiersza i inne sekcje. Zapisz pracę i uruchom WSL ponownie po zastosowaniu lub cofnięciu zmian.
- **Docker:** tworzy plik `~/.proxy-workbench/repair/docker-proxy.list` dla `docker run --env-file` ze wskazaniem na `http://host.docker.internal:<port>`. Aplikacja nigdy nie otwiera danych logowania Dockera. W Docker Engine na Linuksie dodaj `--add-host=host.docker.internal:host-gateway`. Jeśli ustawiłeś `DOCKER_HOST`, `DOCKER_CONTEXT` lub `DOCKER_CONFIG`, sprawdź te ustawienia bezpośrednio w Dockerze.

## 5. Kody błędów VPN w Windows

Wpisz kod w polu **Kod błędu VPN w Windows** w karcie naprawy albo uruchom to polecenie offline:

```sh
proxy-workbench diagnose vpn-error 809
```

Obsługiwane kody:

- **628:** Serwer zakończył połączenie. Otwórz **Ustawienia → Sieć i internet → VPN**. Wybierz połączenie, sprawdź adres i typ VPN u swojego dostawcy i spróbuj ponownie.
- **691:** Logowanie zostało odrzucone. W sekcji VPN wybierz połączenie → **Opcje zaawansowane** → **Wyczyść informacje logowania**. Wpisz dane ponownie. Jeśli błąd wraca, zapytaj administratora o dostęp.
- **720:** Nie udało się uzgodnić protokołu sieciowego. Naciśnij Win+R, wpisz `ncpa.cpl` i otwórz właściwości VPN → **Sieć**. Sprawdź, czy protokół IPv4 lub IPv6 wymagany przez dostawcę jest włączony.
- **789:** Nie powiodło się uzgodnienie zabezpieczeń L2TP/IPsec. Otwórz właściwości VPN → **Zabezpieczenia** → **Ustawienia zaawansowane**. Sprawdź metodę uwierzytelniania, certyfikat lub klucz wstępny u administratora.
- **806:** Serwer odpowiedział, ale nie udało się utworzyć tunelu. Dla PPTP poproś administratora o sprawdzenie protokołu GRE (protokół 47). W ustawieniach VPN wybierz inny typ, jeśli dostawca go obsługuje.
- **809:** Serwer VPN nie odpowiedział na czas. Otwórz VPN → **Opcje zaawansowane** → **Edytuj** i sprawdź adres. Dla IPsec poproś administratora o sprawdzenie portów UDP 500 i 4500.
- **868:** DNS nie znalazł adresu serwera. Otwórz VPN → **Opcje zaawansowane** → **Edytuj** i sprawdź nazwę. Jeśli jest poprawna, naciśnij **Sprawdź** w karcie naprawy i sprawdź DNS.

Coś nie działa? Zapytaj AI albo napisz do projektu na [Telegramie](https://t.me/david1799) lub [GitHubie](https://github.com/DavidVoitenko/proxy-workbench/discussions).
