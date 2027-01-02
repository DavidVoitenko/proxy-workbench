---
layout: guide
lang: pl
title: "Home Assistant jako proxy VPN"
description: "Zbuduj lokalną aplikację Home Assistant i połącz urządzenie z ustawieniami proxy HTTP lub SOCKS5 ze swoim serwerem VLESS."
entrance: open
order: 34.2
---

# Home Assistant jako proxy VPN

[English](home-assistant-vpn.md)

Użyj tego sposobu w Home Assistant OS z Supervisor na 64-bitowym komputerze Intel, AMD lub ARM. Urządzenie albo aplikacja musi mieć pola na adres proxy, nazwę użytkownika i hasło. Z proxy korzystają tylko wysyłane do niego żądania. Inne aplikacje, DNS i UDP mogą nadal działać bezpośrednio. Jeśli Twój telewizor ma tylko pola bramy i DNS, użyj [przewodowej bramy Linux](home-gateway.pl.md).

Ta lokalna aplikacja korzysta z tego samego obrazu kontenera co brama. Supervisor daje jej wewnętrzną sieć. Nie zmienia tras ani DNS samego Home Assistant. [Panel monitorowania](../automation/home-assistant.md) jest osobną aplikacją.

## Instalacja lokalna

1. Na komputerze z zainstalowanym Proxy Workbench uruchom poniższe polecenie w folderze, w którym możesz zapisywać pliki. Wybierz nową nazwę folderu.

   ```sh
   python -m proxy_workbench.vpn.home_assistant pw_home
   ```

2. Skopiuj cały folder, razem z plikiem `.dockerignore` i folderem `translations`, do `/local_apps/pw_home` (dawniej `/addons/pw_home`) w Home Assistant, na przykład przez Sambę. Nie trzymaj w tym folderze kluczy.
3. Otwórz **Ustawienia → Aplikacje → Sklep z aplikacjami** (dawniej **Dodatki**). Sprawdź aktualizacje w menu, znajdź **Proxy Workbench Home** wśród aplikacji lokalnych i wybierz **Zainstaluj**. Budowanie wymaga opublikowanego obrazu dla Twojej wersji. Zobacz [instrukcje Supervisor](https://developers.home-assistant.io/docs/apps/tutorial/).
4. Otwórz **Konfiguracja**. W polu `server` wklej jeden osobisty link VLESS z TLS lub Reality. W polu `password` ustaw nowe losowe hasło o długości od 12 do 255 drukowalnych znaków ASCII bez spacji. Chroń dostęp do ustawień i kopii zapasowych. Zawierają oba sekrety.
5. Wyłącznie w zaufanej sieci domowej ustaw port hosta dla `7890/tcp` na `7890`, jeśli jest wolny. Ustaw `enabled` na true, zapisz i naciśnij **Uruchom**. Aplikacja uruchamia się ręcznie. Przy każdym uruchomieniu pobiera składnik VPN do nowego folderu tymczasowego.

## Połącz jedną aplikację i sprawdź

Wybierz w kliencie proxy HTTP lub SOCKS5. Wpisz lokalny adres Home Assistant, wybrany port, nazwę użytkownika `workbench` i swoje nowe hasło. W przypadku SOCKS5 wybierz zdalny DNS, jeśli ta opcja jest dostępna. Hasło przechodzi przez sieć lokalną bez szyfrowania. Nie otwieraj tego portu dla internetu. Wyłącz w kliencie automatyczne przełączanie na połączenie bezpośrednie.

[Sprawdź adres](check-connection.pl.md) w tej aplikacji. Zatrzymaj aplikację Home Assistant i otwórz nową stronę. Jeśli się załaduje, sprawdź, czy klient nie przełącza się na połączenie bezpośrednie.

## Cofnij zmiany

Przywróć w kliencie poprzednie ustawienia proxy. Zatrzymaj aplikację, wyłącz `enabled`, wyczyść port hosta i zapisz. Usuń sekrety albo odinstaluj aplikację, jeśli już jej nie potrzebujesz.

Coś nie działa? Zapytaj AI albo napisz do projektu na [Telegramie](https://t.me/david1799) lub [GitHubie](https://github.com/DavidVoitenko/proxy-workbench/discussions).
