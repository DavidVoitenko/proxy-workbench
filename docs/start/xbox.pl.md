---
layout: guide
lang: pl
title: "Xbox przez VPN: hotspot, kabel lub router"
description: "Xbox nie ma ustawienia proxy. Możesz użyć hotspotu Windows, kabla z komputera albo routera."
entrance: open
order: 18.3
---

# Xbox przez VPN: hotspot, kabel lub router

[Rosyjski](xbox.ru.md)

Xbox Series X|S i Xbox One nie mają ustawienia proxy w menu sieci. W Ustawienia → Ogólne → Ustawienia sieci → Ustawienia zaawansowane są tylko ustawienia IP i DNS, alternatywny adres MAC, alternatywny port i znaczniki QoS. Nie można wpisać adresu i portu z telefonu ani komputera. Użyj komputera z Windows z VPN dla całego komputera albo routera.

**Co jest potrzebne:** Xbox Series X|S lub Xbox One oraz komputer z Windows z uruchomionym Proxy Workbench albo router z własnym serwerem.

**Potrzebny przycisk: Cały komputer**

## Hotspot mobilny na komputerze z Windows

1. Otwórz Proxy Workbench w Windows i wybierz po lewej **Internet**. Nie masz jeszcze aplikacji? [Pobierz ją](https://davidvoitenko.github.io/proxy-workbench/download.pl.html) i [bezpiecznie otwórz](../program/download-warnings.md#if-your-system-warns-about-a-download). Naciśnij **Połącz**.
2. Otwórz **Wszystkie sposoby i ustawienia** i włącz **Cały komputer**. Gdy Windows poprosi o zgodę, naciśnij **Tak** i poczekaj na informację **Wszystkie przeglądarki i aplikacje**. Zobacz [wybór ruchu kierowanego przez VPN](whole-computer.pl.md).
3. W Windows otwórz Ustawienia → Sieć i Internet → Hotspot mobilny. Wybierz połączenie internetowe do udostępnienia, wybierz Wi-Fi, zanotuj nazwę sieci i hasło, a następnie włącz hotspot mobilny.
4. Na Xbox naciśnij przycisk Xbox, otwórz Profil i system → Ustawienia → Ogólne → Ustawienia sieci i połącz się z tą siecią Wi-Fi z komputera.

W niektórych wersjach Windows hotspot mobilny udostępnia bezpośrednio fizyczną kartę Wi-Fi lub Ethernet zamiast tunelu VPN. Sprawdź, czy sklep lub aplikacje na Xbox widzą kraj VPN. Jeśli Xbox nadal pokazuje Twój zwykły adres lub region, użyj poniższej metody z kablem Ethernet albo routera.

## Kabel Ethernet z komputera z Windows

1. Połącz Xbox z komputerem z Windows kablem Ethernet. W Proxy Workbench pozostaw włączony **Cały komputer**.
2. W Windows naciśnij Win+R, wpisz `ncpa.cpl` i naciśnij Enter. Otwórz właściwości aktywnej karty sieciowej VPN, przejdź do karty Udostępnianie, zezwól innym użytkownikom sieci na łączenie przez połączenie internetowe tego komputera i wybierz kartę Ethernet podłączoną do Xbox.
3. Na Xbox otwórz Profil i system → Ustawienia → Ogólne → Ustawienia sieci → Ustawienia zaawansowane. Pozostaw ustawienia IP i DNS jako automatyczne.

## Router

To najpewniejszy sposób dla Xbox, a komputer może być wyłączony. Potrzebujesz [własnego serwera](i-have-a-key.pl.md). W Proxy Workbench otwórz **Wszystkie sposoby i ustawienia → Połącz telefon, telewizor, konsolę lub router** → **Router** i zapisz plik dla WireGuard lub OpenClash. Zobacz [telewizor, konsola albo router](tv-console-router.pl.md) oraz [konfigurację routera](../phone/other-devices.md#router).

## Jak sprawdzić, czy działa

Uruchom test połączenia z siecią w ustawieniach sieci Xbox, a potem otwórz sklep lub aplikację wideo. Jeśli sklep lub usługa widzi kraj VPN, a nie Twój zwykły adres, ruch przechodzi przez VPN.

## Co przechodzi przez VPN i jak wrócić do poprzednich ustawień

- Gdy ruch Xbox przechodzi przez tunel Windows lub router, sklep, aplikacje wideo i pobierane pliki korzystają z VPN.
- Gry online i czat grupowy używają UDP. Na darmowych serwerach UDP może działać wolno lub powodować ścisły NAT. Do gry online przez UDP najpewniejszy jest router z własnym serwerem.
- Xbox nie ma ustawienia proxy, które trzeba wyłączyć. Po zakończeniu wyłącz hotspot mobilny lub udostępnianie połączenia internetowego w Windows i połącz Xbox ze zwykłą domową siecią Wi-Fi albo routerem.

## Jeśli się nie udało

- **Xbox nadal widzi Twój zwykły adres.** Hotspot mobilny Windows mógł ominąć kartę VPN. Udostępnij połączenie kablem Ethernet z karty VPN albo użyj routera.
- **Gra online lub czat głosowy nie działa.** Przyczyną może być UDP albo NAT na darmowym serwerze. Spróbuj innego serwera albo użyj własnego serwera na routerze.
- **Po odłączeniu kabla nie ma internetu.** Połącz Xbox z domową siecią Wi-Fi i sprawdź, czy ustawienia IP i DNS są automatyczne.

Nie udało się? Zapytaj AI albo napisz do [projektu](https://github.com/DavidVoitenko/proxy-workbench/discussions).
