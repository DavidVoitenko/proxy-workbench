---
layout: guide
lang: pl
title: "PlayStation: PS5 i PS4 przez VPN"
description: "Wpisz adres i port z telefonu Android lub komputera w ustawieniach sieci PlayStation."
entrance: open
order: 17
---

# PlayStation: PS5 i PS4 przez VPN

[English](playstation.md)

Na PlayStation nie można zainstalować aplikacji VPN, ale w ustawieniach sieci można skonfigurować serwer proxy ([instrukcja Sony](https://www.playstation.com/en-us/support/connectivity/internet-connect-playstation/)). PlayStation nie obsługuje sieci działających wyłącznie na IPv6.

**Potrzebujesz:** PS5 lub PS4 oraz telefonu z Androidem albo komputera w tej samej sieci domowej (nie w sieci Wi-Fi dla gości).

**Potrzebny przycisk: Udostępnij VPN** (Android)

## Z telefonu z Androidem

1. Połącz **Workbench VPN** na telefonie przez serwer (udostępnianie nie działa w trybie bezpośrednim; [instrukcja instalacji](phone-android.pl.md)).
2. Otwórz **Więcej → Udostępnij VPN** i naciśnij **Włącz udostępnianie**. Pojawią się **Adres** i **Port** (zwykle `8899`).
3. Połącz PlayStation z tą samą siecią Wi-Fi, hotspotem telefonu albo kablem LAN z tym samym domowym routerem.
4. Otwórz pola serwera proxy:
   - PS5: Ustawienia → Sieć → Ustawienia → Skonfiguruj połączenie internetowe. Zaznacz swoją sieć, naciśnij Options na kontrolerze, wybierz Ustawienia zaawansowane, a potem Serwer proxy.
   - PS4: Ustawienia → Sieć → Skonfiguruj połączenie internetowe → Niestandardowe (pozostaw IP, DHCP, DNS i MTU na Automatycznie, aż pojawi się Serwer proxy).
5. Ustaw Serwer proxy na Użyj i wypełnij dokładne pola: Adres (z pola **Adres** na telefonie lub komputerze) oraz Numer portu (z pola **Port**). Nie ma tu pól logowania. Wybierz Gotowe.
6. Uruchom test połączenia internetowego. Naciśnij **Tak** na telefonie, a potem uruchom test jeszcze raz na PlayStation.

**Jak sprawdzić, czy działa:** test kończy się powodzeniem, konsola pojawia się w sekcji **Dozwolone urządzenia**, a sklep otwiera się w kraju VPN.

## Z komputera

1. Otwórz Proxy Workbench na komputerze i po lewej wybierz **Internet**. Nie masz jeszcze aplikacji? [Pobierz ją](https://proxyworkbench.com/download.pl.html) i [bezpiecznie otwórz](../program/download-warnings.md#if-your-system-warns-about-a-download). Naciśnij **Połącz**.
2. Naciśnij **Wszystkie sposoby i ustawienia → Połącz telefon, telewizor, konsolę lub router**, potem **Telewizor i konsola**, **Konsola lub telewizor z ustawieniem proxy** i **Pokaż adres i port**. Na tej stronie pojawią się **Adres** i **Port** (port to zwykle `8888`, `8080` lub `3128`). W publicznej sieci Wi-Fi bez hasła aplikacja najpierw zapyta o zgodę, ponieważ korzystają z niej obce osoby.
3. Wpisz ten adres i port na PS5 lub PS4 w tym samym menu Serwer proxy i wybierz Użyj.
4. Uruchom test połączenia internetowego na PlayStation. Naciśnij **Tak, zezwól** na komputerze, a potem ponownie uruchom test na konsoli.

**Jak sprawdzić, czy działa:** obok adresu konsoli na komputerze pojawia się komunikat **Działa przez ten komputer.**, a test PlayStation kończy się powodzeniem.

W systemie Windows 11 24H2 lub nowszym możesz też udostępnić samo połączenie VPN przez tymczasową sieć Wi-Fi bez ustawiania proxy: uruchom Proxy Workbench jako administrator, połącz się przez serwer z opcjami **Cały komputer** i **Zawsze ukrywaj mój adres**, naciśnij **Udostępnij połączenie VPN przez Wi-Fi** w sekcji **Telewizor i konsola**, połącz PlayStation z tą siecią i ustaw ręcznie DNS na `1.1.1.1` oraz `1.0.0.1`. Ten sposób przenosi również UDP (gry online i czat głosowy) oraz blokuje bezpośredni internet, jeśli VPN się rozłączy. Aby zakończyć, naciśnij **Wyłącz udostępnianie przez Wi-Fi i przywróć ustawienia**.

## Co przechodzi przez VPN i jak wrócić do poprzednich ustawień

- PlayStation Store, aplikacje wideo i pobierane gry przechodzą przez VPN (tylko TCP).
- Gry online przeważnie używają UDP i omijają serwer proxy. Do gry online potrzebujesz [własnego serwera](i-have-a-key.pl.md) na routerze, tymczasowej sieci Wi-Fi w Windows 11 24H2 lub nowszym (opisanej wyżej) albo [VPN dla całego domu](home-gateway.pl.md) na przewodowym komputerze z Linuksem i własnym serwerem (darmowe serwery nadają się do sklepu, filmów i pobierania, nie do gry online ze znajomymi). Zobacz [telewizor, konsola albo router](tv-console-router.pl.md).
- Na telefonie z Androidem zgoda obowiązuje tylko w bieżącej sesji. Jeśli VPN lub Wi-Fi przestanie działać, udostępnianie wyłączy się automatycznie. Naciśnij **Rozłącz** obok urządzenia albo **Wyłącz udostępnianie**, aby je zakończyć.
- Na komputerze dostęp pozostaje zapisany w tej samej sieci domowej po ponownym uruchomieniu (do 8 urządzeń naraz). Naciśnij **Usuń** obok urządzenia albo **Wyłącz dla wszystkich**, aby zakończyć udostępnianie.
- Gdy udostępnianie się zatrzyma lub komputer będzie wyłączony, PlayStation nie będzie mieć internetu. Otwórz to samo menu Serwer proxy i ustaw Nie używaj.

## Jeśli się nie udało

- **Telefon ani komputer o nic nie pyta.** Konsola musi być w tej samej sieci domowej, a nie w sieci Wi-Fi dla gości. Zezwól na połączenia przychodzące, jeśli zapyta o nie zapora komputera.
- **Działało, ale przestało.** Router mógł przydzielić telefonowi albo komputerowi nowy adres lub udostępnianie na telefonie się zatrzymało. Ponownie sprawdź ekran i wpisz aktualny adres oraz port na konsoli.
- **Sklep się otwiera, ale gra online nie działa.** Ruch z gry przez UDP omija serwer proxy. Do gry online potrzebny jest router z własnym serwerem.
- **Nie ma internetu po wyłączeniu udostępniania.** Ustaw Serwer proxy z powrotem na Nie używaj na PlayStation.

Coś nie działa? Zapytaj AI albo napisz do projektu na [Telegramie](https://t.me/david1799) lub [GitHubie](https://github.com/DavidVoitenko/proxy-workbench/discussions).
