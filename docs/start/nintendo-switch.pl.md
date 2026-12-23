---
layout: guide
lang: pl
title: "Nintendo Switch i Switch 2 przez VPN"
description: "Wpisz adres i port z telefonu Android lub komputera w ustawieniach sieci Switch."
entrance: open
order: 18.2
---

# Nintendo Switch i Switch 2 przez VPN

[English](nintendo-switch.md)

Na Nintendo Switch ani Switch 2 nie można zainstalować aplikacji VPN, ale w ustawieniach sieci można ręcznie ustawić serwer proxy. Użyj telefonu Android albo komputera w tej samej sieci.

**Potrzebny przycisk: Udostępnij VPN telewizorowi** (Android)

## Z telefonu Android

1. Połącz **Workbench VPN** na telefonie przez serwer. Udostępnianie nie działa w trybie bezpośrednim, bez serwera. Jak zainstalować aplikację: [Android](phone-android.pl.md).
2. Otwórz **Więcej → Udostępnij VPN telewizorowi** i naciśnij **Włącz udostępnianie**. Na ekranie pojawią się adres i port.
3. Połącz Switch lub Switch 2 z tą samą siecią Wi-Fi, z hotspotem telefonu albo kablem LAN z tym samym routerem.
4. Otwórz ustawienia serwera proxy: Menu HOME → Ustawienia konsoli → Internet → Ustawienia internetu. Wybierz zapisaną sieć, naciśnij Zmień ustawienia i włącz Ustawienia proxy. Jeśli nazwa opcji różni się po aktualizacji systemu Switch lub Switch 2, otwórz ustawienia zapisanej sieci i poszukaj serwera proxy.
5. Wpisz adres z telefonu w polu Serwer, a port w polu Port. Pozostaw opcję Automatyczne uwierzytelnianie wyłączoną. Wybierz Zapisz, a potem **OK**.
6. Połącz się z siecią albo uruchom test połączenia. Telefon zapyta, czy urządzenie należy do Ciebie: naciśnij **Tak**. Ponownie uruchom test na konsoli.

## Z komputera

1. Otwórz Proxy Workbench na komputerze i wybierz po lewej **Internet**. Nie masz jeszcze aplikacji? [Pobierz ją](https://davidvoitenko.github.io/proxy-workbench/download.pl.html) i [bezpiecznie otwórz](../program/download-warnings.md#if-your-system-warns-about-a-download). Naciśnij **Połącz**.
2. Naciśnij **Telefon i inne urządzenia**, potem **Telewizor i konsola**, **Konsola lub telewizor z ustawieniem proxy** i **Pokaż adres i port**.
3. Wpisz ten adres i port na Switchu lub Switch 2 w Ustawieniach proxy i zapisz.
4. Uruchom test połączenia na konsoli. Na komputerze naciśnij **Tak, zezwól**, a potem ponownie uruchom test.

## Co przechodzi przez VPN i jak wrócić do poprzednich ustawień

- Nintendo eShop, aktualizacje, pobierane pliki i filmy korzystają z VPN.
- Gry online przeważnie używają UDP i omijają serwer proxy. Do nich potrzebny jest router z [własnym serwerem](i-have-a-key.pl.md). Zobacz [telewizor, konsola albo router](tv-console-router.pl.md).
- Zgoda na telefonie obowiązuje tylko w bieżącej sesji. Jeśli VPN lub Wi-Fi przestanie działać, udostępnianie wyłączy się automatycznie.
- Gdy udostępnianie zostanie wyłączone albo komputer będzie wyłączony, konsola straci internet. Wyłącz Ustawienia proxy i zapisz.

## Jeśli się nie udało

- **Telefon ani komputer o nic nie pyta.** Konsola musi być w tej samej sieci domowej. Sieć dla gości oddziela urządzenia. Zezwól na połączenia przychodzące, jeśli komputer o to zapyta.
- **Działało, ale przestało.** Router mógł przydzielić telefonowi albo komputerowi nowy adres lub udostępnianie na telefonie się zatrzymało. Sprawdź adres i wpisz go ponownie.
- **eShop się otwiera, ale gra online nie działa.** Ruch z gry przez UDP omija serwer proxy. Do gry online potrzebny jest router.

Nie udało się? Zapytaj AI albo napisz do [pomocy projektu](https://github.com/DavidVoitenko/proxy-workbench/discussions).
