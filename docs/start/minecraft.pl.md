---
layout: guide
lang: pl
title: "Serwer Minecraft odrzuca VPN lub proxy"
description: "Pozwól Minecraftowi łączyć się bezpośrednio, gdy inne aplikacje zostają na VPN, na komputerze lub Androidzie."
entrance: open
order: 23
---

# Serwer Minecraft odrzuca VPN lub proxy

[English](minecraft.md)

Serwer wieloosobowy Minecraft odrzuca Twoje połączenie, gdy włączony jest VPN lub proxy.

Wiele serwerów wieloosobowych blokuje znane adresy VPN i proxy, aby powstrzymać boty i omijanie blokad. [Pomoc Minecraft](https://help.minecraft.net/hc/en-us) zaleca również sprawdzenie VPN, proxy, zapór, NAT i portów, gdy tryb wieloosobowy nie działa. Zrób wyjątek tylko wtedy, gdy zgadzasz się pokazać swój adres IP serwerowi gry. Inne programy korzystające z tego samego pliku Java również mogą wychodzić poza VPN.

## Na komputerze

1. Otwórz Proxy Workbench i wybierz po lewej **Internet**. Nie masz jeszcze aplikacji? [Pobierz ją](https://proxyworkbench.com/download.pl.html) i [bezpiecznie otwórz](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Naciśnij **Wszystkie sposoby i ustawienia**, a potem **Wybierz, które strony idą przez połączenie**.
3. Na Windows lub Linuksie w sekcji **Programy bez VPN** naciśnij **Wybierz program** i dodaj zarówno Minecraft Launcher, jak i plik gry lub Javy uruchamiany przez ten launcher (zobacz [Jeden program przez VPN](one-program.pl.md)).
4. Jeśli na Macu nie ma wyboru programu, wybierz **Wszystkie oprócz** i wpisz nazwę domeny serwera. Obejmuje to również jej subdomeny.
5. Naciśnij **Zapisz**, uruchom ponownie Minecrafta i dołącz do serwera jeszcze raz.

## Na telefonie z Androidem

1. Otwórz [Workbench VPN](phone-android.pl.md) i naciśnij **Więcej**, a potem **Aplikacje przez VPN**.
2. Wybierz **Wszystkie oprócz wybranych** i wyłącz Minecrafta. Serwer gry zobaczy Twój adres. Jeśli Android blokuje połączenia bez VPN, gra nie będzie miała dostępu do internetu.
3. Wróć, naciśnij **Połącz ponownie**, jeśli pojawi się taka prośba, i uruchom ponownie Minecrafta.

Na komputerze lista wyjątków jest wstrzymana, gdy włączona jest opcja **Zawsze ukrywaj mój adres**. Zawsze przestrzegaj zasad konkretnego serwera dotyczących VPN i proxy.

## Jeśli się nie udało

- Serwer nadal Cię odrzuca. Sprawdź, czy dodałeś plik wykonywalny Java używany przez launcher.
- Sam Minecraft jest zablokowany w Twojej sieci. Zostaw VPN włączony, wybierz **Cały komputer** i wypróbuj **Inny serwer** albo [własne proxy](own-proxy.pl.md) zamiast wykluczać grę.
- Inne błędy trybu wieloosobowego. Upewnij się, że wersja gry pasuje do serwera i sprawdź wskazówki dotyczące konta oraz zapory w [pomocy Minecraft](https://help.minecraft.net/hc/en-us).

Coś nie działa? Zapytaj AI albo napisz do projektu na [Telegramie](https://t.me/david1799) lub [GitHubie](https://github.com/DavidVoitenko/proxy-workbench/discussions).
