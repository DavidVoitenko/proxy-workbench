---
layout: guide
lang: pl
title: "Xbox przez VPN: hotspot, kabel lub router"
description: "Xbox nie ma ustawienia proxy. Możesz użyć hotspotu Windows, kabla z komputera albo routera."
entrance: open
order: 19
---

# Xbox przez VPN: hotspot, kabel lub router

[English](xbox.md)

Xbox Series X|S i Xbox One nie mają ustawienia proxy w menu sieci. W Ustawienia → Ogólne → Ustawienia sieci → Ustawienia zaawansowane są tylko ustawienia IP i DNS, alternatywny adres MAC, alternatywny port i znaczniki QoS. Nie można wpisać adresu i portu z telefonu ani komputera. Użyj komputera z Windows i włączonym VPN dla całego komputera albo routera.

**Co jest potrzebne:** Xbox Series X|S lub Xbox One oraz komputer z Windows z uruchomionym Proxy Workbench albo router z własnym serwerem.

**Potrzebny przycisk: Cały komputer**

## Hotspot mobilny na komputerze z Windows

W systemie Windows 11 24H2 lub nowszym Proxy Workbench może uruchomić tymczasową sieć Wi-Fi z VPN jednym przyciskiem:

1. Zamknij Proxy Workbench i uruchom program jako administrator.
2. Połącz się przez serwer, włącz **Cały komputer** oraz **Zawsze ukrywaj mój adres** i usuń wszystkie wyjątki dla aplikacji.
3. Otwórz **Wszystkie sposoby i ustawienia → Połącz telefon, telewizor, konsolę lub router → Telewizor i konsola** i naciśnij **Udostępnij połączenie VPN przez Wi-Fi**.
4. Na konsoli Xbox połącz się z pokazaną siecią Wi-Fi, wpisując nowe hasło, a w ustawieniach sieci konsoli ustaw ręcznie DNS na `1.1.1.1` i `1.0.0.1`.
5. Po zakończeniu naciśnij **Wyłącz udostępnianie przez Wi-Fi i przywróć ustawienia**. Przywróć poprzednie ustawienia DNS na konsoli Xbox. Gdy udostępnianie jest włączone, zerwanie połączenia VPN zatrzymuje ruch z konsoli.

W starszych wersjach Windows możesz spróbować ręcznie użyć wbudowanego hotspotu mobilnego:

1. Otwórz Proxy Workbench w Windows i wybierz po lewej **Internet**. Nie masz jeszcze aplikacji? [Pobierz ją](https://proxyworkbench.com/download.pl.html) i [bezpiecznie otwórz](../program/download-warnings.md#if-your-system-warns-about-a-download). Naciśnij **Połącz**.
2. Otwórz **Wszystkie sposoby i ustawienia** i włącz **Cały komputer**. Gdy Windows poprosi o zgodę, naciśnij **Tak** i poczekaj, aż pojawi się napis **Wszystkie przeglądarki i aplikacje**. Zobacz [wybierz, co przechodzi przez VPN](whole-computer.pl.md).
3. W Windows otwórz Ustawienia → Sieć i Internet → Hotspot mobilny. Wskaż połączenie internetowe do udostępnienia, wybierz Wi-Fi, zanotuj nazwę sieci i hasło, a następnie włącz Hotspot mobilny.
4. Na konsoli Xbox naciśnij przycisk Xbox, otwórz Profil i system → Ustawienia → Ogólne → Ustawienia sieci i połącz się z tą siecią Wi-Fi z komputera.

W niektórych wersjach Windows hotspot mobilny udostępnia bezpośrednio fizyczną kartę Wi-Fi lub Ethernet zamiast tunelu VPN. Sprawdź, czy sklep lub aplikacje na konsoli Xbox widzą kraj VPN. Jeśli Xbox nadal pokazuje Twój zwykły adres lub region, użyj powyższego przycisku w Windows 11 24H2+, poniższej metody z kablem Ethernet albo routera.

## Kabel Ethernet z komputera z Windows

1. Połącz konsolę Xbox z komputerem z Windows kablem Ethernet. W Proxy Workbench pozostaw włączoną opcję **Cały komputer**.
2. W Windows naciśnij Win+R, wpisz `ncpa.cpl` i naciśnij Enter. Otwórz właściwości aktywnej karty sieciowej VPN, przejdź do zakładki Udostępnianie, zezwól innym użytkownikom sieci na łączenie się przez połączenie internetowe tego komputera i wybierz kartę Ethernet podłączoną do konsoli Xbox.
3. Na konsoli Xbox otwórz Profil i system → Ustawienia → Ogólne → Ustawienia sieci → Ustawienia zaawansowane. Pozostaw ustawienia IP i DNS jako automatyczne.

## Router

To najpewniejszy sposób dla konsoli Xbox, a komputer może być wyłączony. Potrzebujesz [własnego serwera](i-have-a-key.pl.md). W Proxy Workbench otwórz **Wszystkie sposoby i ustawienia → Połącz telefon, telewizor, konsolę lub router** → **Router** i zapisz plik dla WireGuard lub OpenClash. Zobacz [telewizor, konsola albo router](tv-console-router.pl.md) oraz [konfigurację routera](../phone/other-devices.md#router).

Jeśli masz stale włączony komputer z Linuksem i Dockerem, podłączony do routera kablem Ethernet, możesz też użyć [VPN dla całego domu](home-gateway.pl.md): wskaż w ustawieniach konsoli Xbox adres IP, bramę i DNS tego kontenera, bez zmian w routerze. Do gry online i czatu głosowego przez UDP własny serwer nadal jest lepszy niż darmowy.

## Xbox Cloud Gaming

Zgodnie z [wymaganiami firmy Microsoft](https://support.xbox.com/en-US/help/games-apps/cloud-gaming/getting-started-cloud-gaming) granie w chmurze wymaga prędkości pobierania co najmniej 20 Mb/s (do 18 Mb/s dla 1080p i do 30 Mb/s dla 1440p), niskiego opóźnienia i małej utraty pakietów przez Ethernet lub Wi-Fi 5 GHz. Na komputerze sprawdź [Szybkość i adres](check-connection.pl.md); na Androidzie otwórz **Więcej → Gry i rozmowy** oraz **Więcej → Szybkość i adres** ([Android](phone-android.pl.md)). Darmowe serwery rzadko utrzymują stabilny strumień; użyj [własnego serwera](i-have-a-key.pl.md).

## Jak sprawdzić, czy działa

Uruchom test połączenia z siecią w ustawieniach sieci konsoli Xbox, a potem otwórz sklep lub aplikację wideo. Jeśli sklep lub usługa widzi kraj VPN, a nie Twój zwykły adres, ruch przechodzi przez VPN.

## Co przechodzi przez VPN i jak wrócić do poprzednich ustawień

- Przez tunel Windows lub router sklep, aplikacje wideo i pobierane pliki korzystają z VPN; gry online i czat głosowy przez UDP najlepiej działają z własnym serwerem na routerze.
- Po zakończeniu wyłącz hotspot mobilny lub udostępnianie połączenia internetowego w Windows i połącz konsolę Xbox ze zwykłą domową siecią Wi-Fi.

## Jeśli się nie udało

- **Xbox nadal widzi Twój zwykły adres.** Hotspot mobilny Windows mógł ominąć tunel VPN. Udostępnij połączenie kablem Ethernet z karty VPN albo użyj routera.
- **Gra online lub czat głosowy nie działa.** Przyczyną może być UDP albo NAT na darmowym serwerze. Wypróbuj inny serwer albo użyj własnego serwera na routerze.
- **Po odłączeniu kabla nie ma internetu.** Połącz konsolę Xbox z domową siecią Wi-Fi i sprawdź, czy ustawienia IP i DNS są automatyczne.

Coś nie działa? Zapytaj AI albo napisz do projektu na [Telegramie](https://t.me/david1799) lub [GitHubie](https://github.com/DavidVoitenko/proxy-workbench/discussions).
