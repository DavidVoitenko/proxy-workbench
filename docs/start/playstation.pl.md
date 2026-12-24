---
layout: guide
lang: pl
title: "PlayStation: PS5 i PS4 przez VPN"
description: "Wpisz adres i port z telefonu Android lub komputera w ustawieniach sieci PlayStation."
entrance: open
order: 18.1
---

# PlayStation: PS5 i PS4 przez VPN

[Русский](playstation.ru.md)

Na PlayStation nie można zainstalować aplikacji VPN, ale w ustawieniach sieci można skonfigurować serwer proxy. Proxy to adres telefonu lub komputera, który przesyła ruch internetowy konsoli przez VPN.

**Potrzebujesz:** PS5 lub PS4 oraz telefonu z Androidem albo komputera połączonego z tą samą domową siecią Wi-Fi lub hotspotem telefonu (albo z tym samym routerem kablem). Sieć Wi-Fi dla gości oddziela urządzenia i nie będzie działać.

**Potrzebny przycisk: Udostępnij VPN** (Android)

## Z telefonu z Androidem

1. Połącz **Workbench VPN** na telefonie przez serwer. Udostępnianie nie działa w trybie bezpośrednim. Jak zainstalować aplikację: [Android](phone-android.pl.md).
2. Otwórz **Więcej → Udostępnij VPN** i naciśnij **Włącz udostępnianie**. Zostaw tę stronę otwartą: **Adres** i **Port** znajdują się bezpośrednio pod instrukcjami (port to zwykle `8899`).
3. Połącz PlayStation z tą samą siecią Wi-Fi, hotspotem telefonu albo kablem LAN z tym samym domowym routerem.
4. Otwórz ustawienia serwera proxy na konsoli:
   - Na PS5 otwórz Ustawienia → Sieć → Ustawienia → Skonfiguruj połączenie internetowe. Zaznacz swoją sieć Wi-Fi lub LAN, naciśnij przycisk Options na kontrolerze DualSense, wybierz Ustawienia zaawansowane i otwórz Serwer proxy.
   - Na PS4 otwórz Ustawienia → Sieć → Skonfiguruj połączenie internetowe, wybierz Użyj Wi-Fi lub Użyj kabla LAN, a potem Niestandardowe. Pozostaw Ustawienia adresu IP na Automatycznie, Nazwę hosta DHCP na Nie określaj, Ustawienia DNS na Automatycznie i Ustawienia MTU na Automatycznie, aż pojawi się Serwer proxy.
   - Jeśli nazwa opcji zmieni się po aktualizacji systemu, otwórz ustawienia zapisanej sieci i poszukaj Serwera proxy.
5. Wybierz Użyj i wpisz adres oraz port pokazane na telefonie. PlayStation nie ma pól na login ani hasło do serwera proxy.
6. Uruchom test połączenia internetowego na konsoli. Telefon zapyta, czy urządzenie należy do Ciebie: naciśnij **Tak, zezwól**. Ponownie uruchom test połączenia internetowego.

**Jak sprawdzić, czy działa:** test połączenia na PlayStation kończy się powodzeniem, adres konsoli pojawia się na telefonie w sekcji **Dozwolone urządzenia**, a sklep lub film otwiera się tak, jak w kraju VPN.

## Z komputera

1. Otwórz Proxy Workbench na komputerze i po lewej wybierz **Internet**. Nie masz jeszcze aplikacji? [Pobierz ją](https://davidvoitenko.github.io/proxy-workbench/download.pl.html) i [bezpiecznie otwórz](../program/download-warnings.md#if-your-system-warns-about-a-download). Naciśnij **Połącz**.
2. Naciśnij **Wszystkie sposoby i ustawienia → Połącz telefon, telewizor, konsolę lub router**, potem **Telewizor i konsola**, **Konsola lub telewizor z ustawieniem proxy** i **Pokaż adres i port**. Na tej stronie pojawią się **Adres** i **Port** (port to zwykle `8888`, `8080` lub `3128`). W publicznej sieci Wi-Fi bez hasła aplikacja najpierw zapyta o zgodę, ponieważ korzystają z niej obce osoby.
3. Wpisz ten adres i port na PS5 lub PS4 w tym samym menu Serwer proxy i wybierz Użyj.
4. Uruchom test połączenia internetowego na PlayStation. Naciśnij **Tak, zezwól** na komputerze, a potem ponownie uruchom test na konsoli.

**Jak sprawdzić, czy działa:** obok adresu konsoli na komputerze pojawia się komunikat **Działa przez ten komputer.**, a test PlayStation kończy się powodzeniem.

## Co przechodzi przez VPN i jak wrócić do poprzednich ustawień

- PlayStation Store, aplikacje wideo i pobierane gry przechodzą przez VPN (tylko TCP).
- Gry online przeważnie używają UDP i omijają serwer proxy. Do gry online potrzebny jest router z [własnym serwerem](i-have-a-key.pl.md). Zobacz [telewizor, konsola albo router](tv-console-router.pl.md).
- Na telefonie z Androidem zgoda obowiązuje tylko w bieżącej sesji. Jeśli VPN lub Wi-Fi przestanie działać, udostępnianie wyłączy się automatycznie. Naciśnij **Rozłącz** obok urządzenia albo **Wyłącz udostępnianie**, aby je zakończyć.
- Na komputerze dostęp pozostaje zapisany w tej samej sieci domowej po ponownym uruchomieniu (do 8 urządzeń naraz). Naciśnij **Usuń** obok urządzenia albo **Wyłącz dla wszystkich**, aby zakończyć udostępnianie.
- Gdy udostępnianie się zatrzyma lub komputer będzie wyłączony, PlayStation nie będzie mieć internetu. Otwórz to samo menu Serwer proxy i ustaw Nie używaj.

## Jeśli się nie udało

- **Telefon ani komputer o nic nie pyta.** Konsola musi być w tej samej sieci domowej, a nie w sieci Wi-Fi dla gości. Zezwól na połączenia przychodzące, jeśli zapyta o nie zapora komputera.
- **Działało, ale przestało.** Router mógł przydzielić telefonowi albo komputerowi nowy adres lub udostępnianie na telefonie się zatrzymało. Ponownie sprawdź ekran i wpisz aktualny adres oraz port na konsoli.
- **Sklep się otwiera, ale gra online nie działa.** Ruch z gry przez UDP omija serwer proxy. Do gry online potrzebny jest router z własnym serwerem.
- **Nie ma internetu po wyłączeniu udostępniania.** Ustaw Serwer proxy z powrotem na Nie używaj na PlayStation.

Coś nie działa? Zapytaj AI albo [napisz do projektu](https://github.com/DavidVoitenko/proxy-workbench/discussions).
