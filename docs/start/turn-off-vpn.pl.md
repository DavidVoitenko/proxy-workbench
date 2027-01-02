---
layout: guide
lang: pl
title: "Jak wyłączyć lub usunąć dowolny VPN"
description: "Wyłącz albo usuń VPN na iPhonie, Androidzie, Windows lub Macu i przywróć internet, jeśli zniknął."
entrance: both
order: 6
---

# Jak wyłączyć lub usunąć dowolny VPN

[English](turn-off-vpn.md)

Wyłączenie VPN zostawia go na urządzeniu. Usunięcie kasuje go z urządzenia. Płatna subskrypcja w obu przypadkach trwa dalej: zobacz, [jak ją anulować](cancel-vpn-subscription.pl.md). Urządzenie jest służbowe albo szkolne? Najpierw zapytaj osoby, które się nim zajmują.

## iPhone i iPad

1. Otwórz **Ustawienia → Ogólne → VPN i zarządzanie urządzeniami**.
2. Aby wyłączyć VPN, rozłącz go w tym miejscu.
3. Aby go usunąć, naciśnij „i” obok niego, potem **Usuń VPN** i potwierdź ([Apple](https://support.apple.com/en-gb/guide/platform-support/sup7e57396ba/web)).
4. Usuń też aplikację VPN: przytrzymaj jej ikonę, wybierz **Usuń aplikację** i usuń ją ([Apple](https://support.apple.com/en-us/101550)).

## VPN na iPhonie włącza się sam

- **Łącz na żądanie.** Naciśnij „i” obok VPN. Jeśli widzisz opcję **Łącz na żądanie**, wyłącz ją.
- **Aplikacja.** Aplikacja VPN może sama dodać połączenie ponownie. Wyłącz w niej automatyczne łączenie albo usuń aplikację.
- **Profil.** W **Ustawienia → Ogólne → VPN i zarządzanie urządzeniami** naciśnij niechciany profil, potem **Usuń profil** i uruchom iPhone’a ponownie. Ustawienia i aplikacje z tego profilu również znikną ([Apple](https://support.apple.com/guide/personal-safety/review-and-delete-configuration-profiles-ips327569a75/web)).

## Android

1. Otwórz **Ustawienia → Sieć i internet → VPN**. Nazwy różnią się między telefonami: jeśli nie możesz znaleźć tej opcji, wyszukaj „VPN” w ustawieniach.
2. Naciśnij ikonę koła zębatego obok VPN. Wyłącz VPN. Jeśli opcja **Stały VPN** jest włączona, ją też wyłącz.
3. Aby usunąć VPN, naciśnij **Zapomnij** ([Google](https://support.google.com/android/answer/9089766)).
4. VPN zainstalował się razem z aplikacją? W **Google Play** naciśnij swoje zdjęcie profilowe, **Zarządzaj aplikacjami i urządzeniami**, **Zarządzaj**, wybierz aplikację i naciśnij **Odinstaluj** ([Google](https://support.google.com/googleplay/answer/13627402)).

## Windows

1. Aby wyłączyć VPN, wybierz ikonę sieci na pasku zadań i wyłącz przełącznik VPN. Te same połączenia znajdziesz w **Ustawienia → Sieć i internet → VPN** ([Microsoft](https://support.microsoft.com/en-us/windows/experience/connectivity-networking/connect-to-a-vpn-in-windows)).
2. VPN z własnym programem: otwórz **Ustawienia → Aplikacje → Zainstalowane aplikacje**, znajdź go, naciśnij trzy kropki i wybierz **Odinstaluj** ([Microsoft](https://support.microsoft.com/en-us/windows/uninstall-or-remove-apps-and-programs-in-windows-4b55f974-2cc6-2d2b-d092-5905080eaf98)).
3. Połączenie dodane do Windows ręcznie można usunąć w PowerShell: `Get-VpnConnection` pokazuje nazwy, a `Remove-VpnConnection -Name "nazwa"` usuwa wybrane połączenie ([Microsoft](https://learn.microsoft.com/en-us/powershell/module/vpnclient/remove-vpnconnection)).

## Mac

1. Otwórz **Ustawienia systemowe** i kliknij **VPN** po lewej. Wyłącz przełącznik.
2. Aby usunąć VPN, kliknij „i” obok niego, potem **Usuń konfigurację** ([Apple](https://support.apple.com/guide/mac-help/change-vpn-settings-on-mac-mchlp1579/mac)). Na tej samej stronie znajdziesz **Łącz na żądanie**: wyłącz tę opcję, jeśli VPN wraca.
3. Profil: **Ustawienia systemowe → Ogólne → Zarządzanie urządzeniami**, wybierz go i usuń ([Apple](https://support.apple.com/guide/personal-safety/review-and-delete-configuration-profiles-ips327569a75/web)).
4. Aplikacja: uruchom jej deinstalator, jeśli go ma, albo przeciągnij ją z folderu **Aplikacje** do Kosza ([Apple](https://support.apple.com/en-us/102610)).

## Brak internetu po wyłączeniu VPN

VPN może zostawić po sobie ustawienie proxy albo DNS. Najpierw uruchom komputer ponownie, a potem sprawdź te miejsca. Na komputerze służbowym takie ustawienia mogą być celowe.

- **Windows, proxy.** **Ustawienia → Sieć i internet → Proxy**: naciśnij **Konfiguruj** obok **Użyj serwera proxy**, wyłącz opcję i naciśnij **Zapisz**. Zrób to samo dla **Użyj skryptu instalacyjnego** ([Microsoft](https://support.microsoft.com/en-us/windows/experience/connectivity-networking/use-a-proxy-server-in-windows)).
- **Windows, DNS.** **Ustawienia → Sieć i internet → Wi-Fi** albo **Ethernet**, otwórz swoją sieć, naciśnij **Edytuj** obok **Przypisanie IP**, wybierz **Automatycznie (DHCP)** i naciśnij **Zapisz** ([Microsoft](https://support.microsoft.com/en-us/windows/experience/connectivity-networking/essential-network-settings-and-tasks-in-windows)). Najpierw zapisz stare wartości.
- **Mac, proxy.** **Ustawienia systemowe → Sieć**, Twoje połączenie, **Szczegóły → Proxy**: wyłącz serwery proxy, których nie ustawiałeś samodzielnie, i naciśnij **OK**.
- **Mac, DNS.** Te same **Szczegóły**, potem **DNS**: zaznacz serwer, którego nie dodawałeś, i naciśnij przycisk minusa ([Apple](https://support.apple.com/guide/mac-help/mh14127/mac)).

## Jeśli to był Proxy Workbench

- **Rozłącz** przywraca ustawienia internetu, które zmieniła aplikacja.
- Po awarii uruchom aplikację ponownie. Jeśli pokaże, że ustawienia nie wróciły, naciśnij **Szczegóły**, a potem **Przywróć ustawienia**.
- Włączyłeś szyfrowany DNS dla całego komputera? Naciśnij **Przywróć poprzednie ustawienia**.
- Aby usunąć wszystko, wykonaj kroki z instrukcji [Usuń aplikację](remove-the-app.pl.md).

Aplikacja cofa tylko własne zmiany. To, co zostawił inny VPN, usuwasz ręcznie według kroków powyżej.

Coś nie działa? Zapytaj AI albo napisz do projektu na [Telegramie](https://t.me/david1799) lub [GitHubie](https://github.com/DavidVoitenko/proxy-workbench/discussions).
