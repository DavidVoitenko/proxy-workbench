---
layout: guide
lang: pl
title: "Telewizor, konsola albo router"
description: "Korzystaj z VPN na telewizorze, PlayStation, Switchu, Xboxie, Apple TV albo w całym domu."
entrance: open
order: 18
---

# Telewizor, konsola albo router

[English](tv-console-router.md)

Na telewizorze lub konsoli nie zawsze da się zainstalować VPN. Proxy to adres telefonu lub komputera, przez który ruch internetowy przechodzi przez VPN. Pomóc może komputer, telefon z Androidem albo router. Znajdź swoje urządzenie.

| Urządzenie | Co może pomóc | Czy komputer musi być włączony? |
| --- | --- | --- |
| [PlayStation (PS5, PS4)](playstation.pl.md), [Nintendo Switch i Switch 2](nintendo-switch.pl.md), telewizor z ustawieniem proxy | Adres i port z telefonu z Androidem albo komputera | Tak (albo telefon) |
| [Android TV, Google TV, przystawki, Fire TV](android-tv.pl.md) | Nasza aplikacja bezpośrednio na telewizorze | Nie |
| [Xbox (Series X, Series S, One)](xbox.pl.md) | Hotspot Windows, kabel Ethernet z komputera z Windows albo router | Tak albo router |
| [Apple TV (tvOS)](android-tv.pl.md#telewizory-bez-androida-samsung-lg-i-inne) | Router, wyświetlanie całego ekranu przez AirPlay albo kabel HDMI | Tak albo router |
| [Telewizory bez Androida (Samsung, LG)](android-tv.pl.md#telewizory-bez-androida-samsung-lg-i-inne) | Kabel HDMI, wyświetlanie całego ekranu albo router (proxy tylko w rzadkich modelach) | Tak albo router |
| Wszystkie urządzenia w domu | Router i własny serwer | Nie |

Krótkie instrukcje dla urządzeń: [PlayStation](playstation.pl.md) · [Nintendo Switch](nintendo-switch.pl.md) · [Xbox](xbox.pl.md) · [Android TV, Fire TV, Apple TV, Samsung i LG](android-tv.pl.md).

## PlayStation, Nintendo Switch, telewizor z ustawieniem proxy (z komputera)

1. Otwórz Proxy Workbench i wybierz po lewej **Internet**. Nie masz jeszcze aplikacji? [Pobierz ją](https://davidvoitenko.github.io/proxy-workbench/download.pl.html) i [bezpiecznie otwórz](../program/download-warnings.md#if-your-system-warns-about-a-download). Naciśnij **Połącz**.
2. Naciśnij **Wszystkie sposoby i ustawienia → Połącz telefon, telewizor, konsolę lub router**, a potem **Telewizor i konsola** oraz **Konsola lub telewizor z ustawieniem proxy**.
3. Naciśnij **Pokaż adres i port**. Na tej stronie pojawią się **Adres** i **Port** (zwykle port `8888`, `8080` albo `3128`). W publicznej sieci Wi-Fi bez hasła aplikacja najpierw zapyta o zgodę, bo korzystają z niej obce osoby.
4. Na konsoli lub telewizorze otwórz ustawienia sieci, wybierz swoją domową sieć, włącz serwer proxy i wpisz ten adres oraz port. Pola nazwy i hasła zostaw puste.
5. Uruchom sprawdzanie internetu na konsoli. Może się nie udać za pierwszym razem. Komputer zapyta, czy to Twoje urządzenie. Naciśnij **Tak, zezwól**.
6. Ponownie uruchom sprawdzanie na konsoli.

Obok urządzenia komputer pokaże komunikat **Działa przez ten komputer.** Jednocześnie może korzystać z niego maksymalnie 8 urządzeń, a zgoda pozostaje zapisana po ponownym uruchomieniu, jeśli urządzenia są w tej samej sieci domowej. Naciśnij **Usuń** obok urządzenia albo **Wyłącz dla wszystkich**, aby zatrzymać udostępnianie. Urządzenia mają dostęp tylko do internetu, nigdy do samego komputera ani pozostałej części sieci domowej.

Sklep, filmy i pobierane pliki przechodzą wtedy przez komputer. Gry online najczęściej omijają proxy: do tego potrzebny jest router. Gdy komputer jest wyłączony, wyłącz też proxy na konsoli, bo inaczej nie będzie internetu.

## Z telefonu z Androidem

Na telewizorze z Android TV lub Google TV albo na przystawce TV zainstaluj Workbench VPN bezpośrednio na telewizorze. Telefon może udostępniać VPN konsoli PlayStation, Switchowi, innemu telewizorowi z menu proxy lub tabletowi połączonemu z tą samą siecią Wi-Fi albo z hotspotem telefonu:

1. Połącz Workbench VPN na telefonie przez serwer. Nie można udostępniać połączenia w trybie bezpośrednim, bez serwera.
2. Otwórz **Więcej → Udostępnij VPN** i naciśnij **Włącz udostępnianie**. Na stronie pojawią się **Adres** i **Port** (zwykle port `8899`).
3. Na telewizorze, konsoli lub tablecie otwórz ustawienia sieci, połącz się z tą samą siecią Wi-Fi albo hotspotem, wybierz ręczną konfigurację proxy i wpisz ten adres oraz port. Pola loginu i hasła zostaw puste.
4. Gdy urządzenie się połączy, telefon zapyta, czy należy do Ciebie. Naciśnij **Tak, zezwól**. Urządzenie pojawi się w sekcji **Dozwolone urządzenia** i będzie dozwolone tylko podczas tej sesji.

Sklep, filmy i pobierane pliki przechodzą przez telefon (tylko TCP). Gry online i aplikacje ignorujące proxy urządzenia omijają połączenie. Udostępnianie wyłączy się automatycznie po utracie VPN lub Wi-Fi. W każdej chwili możesz nacisnąć **Rozłącz** obok dozwolonego urządzenia albo **Wyłącz udostępnianie**. Potem wyłącz proxy na telewizorze lub konsoli, aby urządzenie znów miało internet.

## Udostępnij VPN dowolnemu urządzeniu za pomocą kodu QR

1. Na telefonie z Androidem, połączonym z VPN przez serwer, otwórz **Udostępnij VPN** i włącz udostępnianie. Telefon pokaże kod QR oraz lokalny adres i port.
2. Na drugim urządzeniu połącz się z tą samą siecią Wi-Fi albo hotspotem telefonu.
3. Na telefonie lub tablecie skieruj aparat na kod QR. Otworzy się strona z instrukcją dla tego urządzenia oraz przyciskami do skopiowania adresu i portu. Komputer, telewizor ani konsola nie mają aparatu: wpisz adres i port z ekranu telefonu.
   - **iPhone i iPad:** wykonaj kroki **Ustawienia → Wi-Fi → i → Konfiguruj proxy → Automatycznie**, używając widocznego na stronie adresu `/proxy.pac`, albo skonfiguruj proxy ręcznie.
   - **Inny telefon z Androidem:** w razie potrzeby pobierz Workbench VPN bezpośrednio z pierwszego telefonu, a potem naciśnij **Połącz przez ten telefon**, aby dodać go jako serwer i nawiązać połączenie. Rozmowy i gry online też będą działać przez pierwszy telefon, jeśli jego bieżący serwer obsługuje UDP. Strona pokazuje również ręczną konfigurację proxy Wi-Fi.
   - **Windows, macOS i Linux:** w ustawieniach proxy systemu użyj adresu automatycznego skryptu konfiguracji (`/proxy.pac`) albo skonfiguruj proxy ręcznie.
   - **ChromeOS, przeglądarki telewizorów i konsol:** wpisz ręcznie adres i port, a pola loginu i hasła zostaw puste.
4. Gdy drugie urządzenie rzeczywiście zacznie korzystać z proxy, pierwszy telefon zapyta, czy to Twoje urządzenie. Samo otwarcie strony konfiguracji lub `/proxy.pac` nie wywoła tego pytania. Naciśnij **Tak, zezwól** raz na tę sesję.

Plik `/proxy.pac` kieruje publiczne strony przez telefon bez przełączania na połączenie bezpośrednie, a bezpośrednio obsługuje tylko adresy sieci domowej. Przeglądarki, filmy i pobierane pliki przechodzą przez telefon, a większość gier online i część aplikacji omija proxy. Inny telefon z Androidem z Workbench VPN przesyła przez pierwszy telefon wszystkie aplikacje, w tym rozmowy i gry przez UDP, gdy serwer je obsługuje. Po zakończeniu udostępniania wyłącz proxy na drugim urządzeniu, aby znów miało internet.

## Apple TV, Samsung, LG lub Xbox

- **Xbox (Series X|S, One):** nie ma ustawienia proxy. Użyj hotspotu mobilnego Windows z opcją **Cały komputer**, kabla Ethernet z udostępnianiem internetu przez Windows albo routera. Zobacz instrukcję [Xbox](xbox.pl.md).
- **Apple TV (tvOS):** modele konsumenckie nie mają ręcznej konfiguracji proxy w ustawieniach Wi-Fi (dostępne są tylko profile konfiguracyjne przez MDM). Użyj routera z własnym serwerem, wyświetl cały ekran przez AirPlay z komputera lub telefonu połączonego z VPN albo użyj kabla HDMI.
- **Samsung (Tizen) i LG (webOS):** modele konsumenckie zwykle nie mają menu proxy, tylko ustawienia IP i DNS. Podłącz komputer kablem HDMI i wyświetl cały ekran.
- Przycisk przesyłania obrazu lub AirPlay w odtwarzaczu filmu nie pomoże: telewizor sam pobiera wtedy film, z pominięciem VPN. Zamiast tego wyświetl cały ekran (niektóre płatne usługi zabraniają wyświetlania ekranu).

## Dla zaawansowanych: router

Router wymaga [własnego serwera](i-have-a-key.pl.md). Darmowe serwery często przestają działać i wtedy cały dom traci internet. W sekcji **Wszystkie sposoby i ustawienia → Połącz telefon, telewizor, konsolę lub router → Router** aplikacja przygotuje plik dla routera z WireGuard lub OpenClash i wyjaśni, co z nim zrobić.

## Jeśli się nie udało

- **Telefon lub komputer nie pyta o zgodę.** Konsola musi być w tej samej domowej sieci. Sieć dla gości oddziela urządzenia. Jeśli zapora komputera zapyta o połączenia przychodzące, zezwól na nie.
- **Działało, ale przestało.** Router mógł nadać komputerowi lub telefonowi inny adres albo udostępnianie z telefonu mogło się zatrzymać. Na stronie widać aktualny adres. Wpisz go ponownie na konsoli.
- **Po zatrzymaniu nie ma internetu.** Wyłącz proxy w ustawieniach sieci konsoli lub telewizora.

Coś nie działa? Zapytaj AI albo [napisz do projektu](https://github.com/DavidVoitenko/proxy-workbench/discussions).
