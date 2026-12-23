---
layout: guide
lang: pl
title: "PlayStation: PS5 i PS4 przez VPN"
description: "Wpisz adres i port z telefonu Android lub komputera w ustawieniach sieci PlayStation."
entrance: open
order: 18.1
---

# PlayStation: PS5 i PS4 przez VPN

[English](playstation.md)

Na PlayStation nie można zainstalować aplikacji VPN, ale w ustawieniach sieci można podać serwer proxy. Użyj telefonu Android albo komputera w tej samej sieci domowej.

**Potrzebny przycisk: Udostępnij VPN telewizorowi** (Android)

## Z telefonu Android

1. Połącz **Workbench VPN** na telefonie przez serwer. Udostępnianie nie działa w trybie bezpośrednim, bez serwera. Jak zainstalować aplikację: [Android](phone-android.pl.md).
2. Otwórz **Więcej → Udostępnij VPN telewizorowi** i naciśnij **Włącz udostępnianie**. Na ekranie pojawią się adres i port. Zostaw tę stronę otwartą.
3. Połącz PlayStation z tą samą siecią Wi-Fi, z hotspotem telefonu albo kablem LAN z tym samym routerem domowym.
4. Otwórz ustawienia serwera proxy na konsoli:
   - Na PS5 otwórz Ustawienia → Sieć → Ustawienia → Skonfiguruj połączenie internetowe, wybierz swoją sieć, naciśnij przycisk Options na kontrolerze, otwórz Ustawienia zaawansowane i znajdź Serwer proxy.
   - Na PS4 otwórz Ustawienia → Sieć → Skonfiguruj połączenie internetowe, wybierz Wi-Fi lub Kabel LAN, a potem Niestandardowe. Pozostaw ustawienia adresu IP, DHCP, DNS i MTU jako automatyczne albo wybierz Nie określaj, aż pojawi się Serwer proxy.
   - Jeśli nazwa opcji zmieniła się po aktualizacji systemu, otwórz ustawienia zapisanej sieci i poszukaj serwera proxy.
5. Wybierz Użyj i wpisz adres oraz port z telefonu. PlayStation nie ma pól na login ani hasło do serwera proxy.
6. Uruchom Test połączenia internetowego. Telefon zapyta, czy urządzenie należy do Ciebie: naciśnij **Tak**. Ponownie uruchom test na PlayStation.

## Z komputera

1. Otwórz Proxy Workbench na komputerze i wybierz po lewej **Internet**. Nie masz jeszcze aplikacji? [Pobierz ją](https://davidvoitenko.github.io/proxy-workbench/download.pl.html) i [bezpiecznie otwórz](../program/download-warnings.md#if-your-system-warns-about-a-download). Naciśnij **Połącz**.
2. Naciśnij **Telefon i inne urządzenia**, potem **Telewizor i konsola**, **Konsola lub telewizor z ustawieniem proxy** i **Pokaż adres i port**.
3. Wpisz ten adres i port na PS5 lub PS4 w tym samym menu Serwer proxy.
4. Uruchom test połączenia internetowego na PlayStation. Na komputerze naciśnij **Tak, zezwól**, a potem ponownie uruchom test na konsoli.

## Co przechodzi przez VPN i jak wrócić do poprzednich ustawień

- PlayStation Store, aplikacje wideo i pobierane gry korzystają z VPN.
- Gry online przeważnie używają UDP i omijają serwer proxy. Do nich potrzebny jest router z [własnym serwerem](i-have-a-key.pl.md). Zobacz [telewizor, konsola albo router](tv-console-router.pl.md).
- Zgoda na telefonie obowiązuje tylko w bieżącej sesji. Jeśli VPN lub Wi-Fi przestanie działać, udostępnianie wyłączy się automatycznie.
- Gdy udostępnianie zostanie wyłączone albo komputer będzie wyłączony, PlayStation straci internet. W tym samym menu sieci ustaw Serwer proxy z powrotem na Nie używaj.

## Jeśli się nie udało

- **Telefon ani komputer o nic nie pyta.** Konsola musi być w tej samej sieci domowej. Sieć dla gości oddziela urządzenia. Zezwól na połączenia przychodzące, jeśli komputer o to zapyta.
- **Działało, ale przestało.** Router mógł przydzielić telefonowi albo komputerowi nowy adres lub udostępnianie na telefonie się zatrzymało. Sprawdź adres i wpisz go ponownie.
- **Sklep się otwiera, ale gra online nie działa.** Ruch z gry przez UDP omija serwer proxy. Do gry online potrzebny jest router.

Nie udało się? Zapytaj AI albo napisz do [pomocy projektu](https://github.com/DavidVoitenko/proxy-workbench/discussions).
