---
layout: guide
lang: pl
title: "Nintendo Switch i Switch 2 przez VPN"
description: "Wpisz adres i port z telefonu Android lub komputera w ustawieniach sieci Switch."
entrance: open
order: 18
---

# Nintendo Switch i Switch 2 przez VPN

[English](nintendo-switch.md)

Na Nintendo Switch ani Switch 2 nie można zainstalować aplikacji VPN, ale w ustawieniach sieci można ręcznie ustawić serwer proxy. Serwer proxy to adres telefonu lub komputera, który przesyła ruch internetowy konsoli przez VPN.

**Potrzebne urządzenia:** Nintendo Switch lub Switch 2 oraz telefon z Androidem albo komputer w tej samej domowej sieci Wi-Fi lub połączony z hotspotem telefonu (ewentualnie podłączony przewodowo do tego samego routera). Sieć Wi-Fi dla gości oddziela urządzenia i nie będzie działać.

**Potrzebny przycisk: Udostępnij VPN** (Android)

## Z telefonu z Androidem

1. Połącz **Workbench VPN** na telefonie przez serwer. Udostępnianie nie działa w trybie bezpośrednim, bez serwera. Jak zainstalować aplikację: [Android](phone-android.pl.md).
2. Na stronie głównej naciśnij **Udostępnij VPN telewizorowi** (albo otwórz **Więcej → Udostępnij VPN**) i naciśnij **Włącz udostępnianie**. Nie zamykaj tej strony: tuż pod instrukcjami są **Adres** i **Port** (port to zwykle `8899`).
3. Połącz Switch lub Switch 2 z tą samą siecią Wi-Fi, z hotspotem telefonu albo kablem LAN z tym samym routerem.
4. Otwórz ustawienia serwera proxy ([poradnik Nintendo](https://en-americas-support.nintendo.com/app/answers/detail/a_id/22411)): Menu HOME → Ustawienia konsoli → Internet → Ustawienia internetu. Dla Wi-Fi wybierz swoją sieć w sekcji Zarejestrowane sieci; na Switch 2 z kablem LAN przez stację dokującą wybierz Połączenie przewodowe w sekcji Zapisane sieci. Wybierz Zmień ustawienia → Ustawienia proxy → Wł.
5. Wpisz adres telefonu w polu Serwer, a port w polu Port. Pozostaw Automatyczne uwierzytelnianie wyłączone (nie wpisuj loginu ani hasła). Wybierz Zapisz, a potem **OK**.
6. Połącz się z siecią albo uruchom Test połączenia. Telefon zapyta, czy urządzenie należy do Ciebie: naciśnij **Tak**. Ponownie uruchom Test połączenia na konsoli.

**Jak sprawdzić, czy działa:** Test połączenia kończy się powodzeniem, adres konsoli pojawia się na telefonie w sekcji **Dozwolone urządzenia**, a Nintendo eShop lub film otwiera się w kraju serwera VPN.

## Z komputera

1. Otwórz Proxy Workbench na komputerze i wybierz po lewej **Internet**. Nie masz jeszcze aplikacji? [Pobierz ją](https://proxyworkbench.com/download.pl.html) i [bezpiecznie otwórz](../program/download-warnings.md#if-your-system-warns-about-a-download). Naciśnij **Połącz**.
2. Naciśnij **Wszystkie sposoby i ustawienia → Połącz telefon, telewizor, konsolę lub router**, potem **Telewizor i konsola**, **Konsola lub telewizor z ustawieniem proxy** i **Pokaż adres i port**. Na tej stronie pojawią się **Adres** i **Port** (zwykle port `8888`, `8080` lub `3128`). W publicznej sieci Wi-Fi bez hasła aplikacja najpierw zapyta, bo korzystają z niej też obce osoby.
3. Wpisz ten adres i port na Switchu lub Switch 2 w Ustawieniach proxy, pozostaw Automatyczne uwierzytelnianie wyłączone i wybierz Zapisz, a potem **OK**.
4. Uruchom Test połączenia na konsoli. Na komputerze naciśnij **Tak, zezwól**, a potem ponownie uruchom Test połączenia.

**Jak sprawdzić, czy działa:** obok adresu konsoli na komputerze pojawia się komunikat **Działa przez ten komputer.**, a Test połączenia kończy się powodzeniem.

W systemie Windows 11 24H2 lub nowszym możesz też udostępnić samo połączenie VPN przez tymczasową sieć Wi-Fi bez ustawiania proxy: uruchom Proxy Workbench jako administrator, połącz się przez serwer z opcjami **Cały komputer** i **Zawsze ukrywaj mój adres**, naciśnij **Udostępnij połączenie VPN przez Wi-Fi** w sekcji **Telewizor i konsola**, połącz się z tą siecią na Switchu lub Switch 2 i ręcznie ustaw DNS na `1.1.1.1` oraz `1.0.0.1`. Ta metoda obsługuje też UDP (gry online i czat głosowy) oraz blokuje bezpośredni dostęp do internetu, gdy VPN się rozłączy. Aby zakończyć, naciśnij **Wyłącz udostępnianie przez Wi-Fi i przywróć ustawienia**.

## Co przechodzi przez VPN i jak wrócić do poprzednich ustawień

- Nintendo eShop, aktualizacje, pobieranie i filmy przechodzą przez VPN (tylko TCP).
- Gry online przeważnie używają UDP i omijają serwer proxy. Do gier online potrzebny jest router z [własnym serwerem](i-have-a-key.pl.md) albo tymczasowa sieć Wi-Fi w Windows 11 24H2 lub nowszym (opisana wyżej). Zobacz [telewizor, konsola albo router](tv-console-router.pl.md).
- Na telefonie z Androidem zgoda obowiązuje tylko w tej sesji. Jeśli VPN lub Wi-Fi przestanie działać, udostępnianie wyłączy się automatycznie. Naciśnij **Rozłącz** obok urządzenia albo **Wyłącz udostępnianie**, aby zakończyć udostępnianie.
- Na komputerze dostęp pozostaje zapisany po ponownym uruchomieniu, jeśli komputer jest w tej samej sieci domowej (jednocześnie może korzystać do 8 urządzeń). Naciśnij **Usuń** obok urządzenia albo **Wyłącz dla wszystkich**, aby zakończyć udostępnianie.
- Gdy udostępnianie zostanie wyłączone albo komputer będzie wyłączony, konsola nie ma internetu. Wyłącz Ustawienia proxy i wybierz Zapisz.

## Jeśli się nie udało

- **Telefon ani komputer o nic nie pyta.** Konsola musi być w tej samej sieci domowej, a nie w sieci Wi-Fi dla gości. Zezwól na połączenia przychodzące, jeśli zapyta o nie zapora komputera.
- **Działało, ale przestało.** Router mógł przydzielić telefonowi albo komputerowi nowy adres lub udostępnianie z telefonu mogło się zatrzymać. Sprawdź ekran i wpisz aktualny adres oraz port.
- **eShop się otwiera, ale gra online nie działa.** Ruch z gry przez UDP omija serwer proxy. Do gier online potrzebny jest router z własnym serwerem.
- **Po wyłączeniu udostępniania nie ma internetu.** Wyłącz Ustawienia proxy na Switchu lub Switch 2 i zapisz zmiany.

Coś nie działa? Zapytaj AI albo napisz do projektu na [Telegramie](https://t.me/david1799) lub [GitHubie](https://github.com/DavidVoitenko/proxy-workbench/discussions).
