---
layout: guide
lang: pl
title: "Telewizor, konsola albo router"
description: "Korzystaj z VPN na telewizorze, PlayStation, Switchu, Xboxie, Apple TV albo w całym domu."
entrance: open
order: 16
---

# Telewizor, konsola albo router

[English](tv-console-router.md)

Na telewizorze lub konsoli nie zawsze da się zainstalować VPN. Proxy to adres telefonu lub komputera, przez który ruch internetowy przechodzi przez VPN. Pomóc może komputer, telefon z Androidem albo router. Znajdź swoje urządzenie.

| Urządzenie | Co może pomóc | Czy komputer musi być włączony? |
| --- | --- | --- |
| [PlayStation (PS5, PS4)](playstation.pl.md), [Nintendo Switch i Switch 2](nintendo-switch.pl.md), telewizor z ustawieniem proxy | Adres i port z telefonu z Androidem albo komputera | Tak (albo telefon) |
| [Telefon z Androidem starszy niż 8](#old-phone) | Adres i port z komputera | Tak |
| [Android TV, Google TV, przystawki, Fire TV](android-tv.pl.md) | Nasza aplikacja bezpośrednio na telewizorze | Nie |
| [Xbox (Series X, Series S, One)](xbox.pl.md) | Tymczasowe Wi-Fi jednym przyciskiem w Windows 11 24H2+, hotspot Windows albo kabel Ethernet, router lub [przewodowa brama Linux](home-gateway.pl.md) | Tak albo router / Linux |
| [Apple TV (tvOS)](apple-tv.pl.md) | Darmowa aplikacja z App Store (tvOS 17+), [przewodowa brama Linux](home-gateway.pl.md), router, wyświetlanie ekranu przez AirPlay albo HDMI | Nie (aplikacja/router) / Linux |
| [Telewizory bez Androida (Samsung, LG)](tv-samsung-lg.pl.md) | Kabel HDMI, wyświetlanie całego ekranu, router albo [przewodowa brama Linux](home-gateway.pl.md) (proxy tylko w rzadkich modelach) | Tak albo router / Linux |
| Wszystkie urządzenia w domu | Router i własny serwer albo [przewodowa brama Linux](home-gateway.pl.md) | Nie (router) / Linux |

Krótkie instrukcje dla urządzeń: [PlayStation](playstation.pl.md) · [Nintendo Switch](nintendo-switch.pl.md) · [Xbox](xbox.pl.md) · [Apple TV](apple-tv.pl.md) · [Android TV, Fire TV, Apple TV, Samsung i LG](android-tv.pl.md) · [VPN dla całego domu](home-gateway.pl.md) · [Jaki sposób pasuje do mojego telewizora](tv-brands.pl.md) · [Fire TV Stick](fire-tv.pl.md) · [Samsung i LG](tv-samsung-lg.pl.md).

## PlayStation, Nintendo Switch, telewizor z ustawieniem proxy (z komputera)

1. Otwórz Proxy Workbench i wybierz po lewej **Internet**. Nie masz jeszcze aplikacji? [Pobierz ją](https://proxyworkbench.com/download.pl.html) i [bezpiecznie otwórz](../program/download-warnings.md#if-your-system-warns-about-a-download). Naciśnij **Połącz**.
2. Naciśnij **Wszystkie sposoby i ustawienia → Połącz telefon, telewizor, konsolę lub router**, a potem **Telewizor i konsola** oraz **Konsola lub telewizor z ustawieniem proxy**.
3. Naciśnij **Pokaż adres i port**. Na tej stronie pojawią się **Adres** i **Port** (zwykle port `8888`, `8080` albo `3128`). W publicznej sieci Wi-Fi bez hasła aplikacja najpierw zapyta o zgodę, bo korzystają z niej obce osoby.
4. Na konsoli lub telewizorze otwórz ustawienia sieci, wybierz swoją domową sieć, włącz serwer proxy i wpisz ten adres oraz port. Pola nazwy i hasła zostaw puste.
5. Uruchom sprawdzanie internetu na konsoli. Może się nie udać za pierwszym razem. Komputer zapyta, czy to Twoje urządzenie. Naciśnij **Tak, zezwól**.
6. Ponownie uruchom sprawdzanie na konsoli.

Obok urządzenia komputer pokaże komunikat **Działa przez ten komputer.** Jednocześnie może korzystać z niego maksymalnie 8 urządzeń, a zgoda pozostaje zapisana po ponownym uruchomieniu, jeśli urządzenia są w tej samej sieci domowej. Naciśnij **Usuń** obok urządzenia albo **Wyłącz dla wszystkich**, aby zatrzymać udostępnianie. Urządzenia mają dostęp tylko do internetu, nigdy do samego komputera ani pozostałej części sieci domowej.

Sklep, filmy i pobierane pliki przechodzą wtedy przez komputer. Gry online najczęściej omijają proxy: do tego potrzebny jest router. Gdy komputer jest wyłączony, wyłącz też proxy na konsoli, bo inaczej nie będzie internetu.

<a id="old-phone"></a>

## Telefon z Androidem starszy niż 8

1. Wykonaj kroki 1–3 powyżej na komputerze, aby uzyskać **Adres** i **Port**.
2. Na telefonie otwórz **Ustawienia → Wi-Fi** (lub **Sieć i internet → Wi-Fi**). Przytrzymaj nazwę domowej sieci Wi-Fi albo dotknij jej ikony ustawień i wybierz **Modyfikuj sieć**.
3. Otwórz **Opcje zaawansowane**, ustaw **Proxy** na **Ręczne**, wpisz **Adres** i **Port** z komputera i dotknij **Zapisz**.
4. Otwórz stronę w przeglądarce na telefonie. Za pierwszym razem może się nie udać. Na komputerze naciśnij **Tak, zezwól**, a potem odśwież stronę na telefonie.

Niektóre aplikacje ignorują proxy Wi-Fi i omijają komputer. Gdy komputer jest wyłączony albo wychodzisz z domu, przestaw **Proxy** z powrotem na **Brak** w tych samych ustawieniach Wi-Fi, bo inaczej telefon nie będzie mieć internetu w tej sieci.

## Z telefonu z Androidem

Na telewizorze z Android TV lub Google TV albo na przystawce TV zainstaluj Workbench VPN bezpośrednio na telewizorze. Dla konsoli PlayStation, Switcha, innego telewizora z menu proxy lub tabletu w tej samej sieci Wi-Fi albo połączonego z hotspotem — telefon może udostępniać swój VPN ([dlaczego zwykły hotspot pomija VPN](android-hotspot-vpn.pl.md)):

1. Połącz Workbench VPN na telefonie przez serwer. Nie można udostępniać połączenia w trybie bezpośrednim, bez serwera.
2. Na stronie głównej naciśnij **Udostępnij VPN telewizorowi** (albo otwórz **Więcej → Udostępnij VPN**) i naciśnij **Włącz udostępnianie**. Na stronie pojawią się **Adres** i **Port** (zwykle port `8899`).
3. Na telewizorze, konsoli lub tablecie otwórz ustawienia sieci, połącz się z tą samą siecią Wi-Fi albo hotspotem, wybierz ręczną konfigurację proxy i wpisz ten adres oraz port. Pola loginu i hasła zostaw puste.
4. Gdy urządzenie się połączy, telefon zapyta, czy należy do Ciebie. Naciśnij **Tak**. Urządzenie pojawi się w sekcji **Dozwolone urządzenia** i będzie dozwolone tylko podczas tej sesji.

Przy ustawieniu proxy na telewizorze lub konsoli sklep, filmy i pobierane pliki przechodzą przez telefon (tylko TCP), a gry online i aplikacje ignorujące proxy urządzenia omijają połączenie. Udostępnianie wyłączy się automatycznie po utracie VPN lub Wi-Fi. W każdej chwili możesz nacisnąć **Rozłącz** obok dozwolonego urządzenia albo **Wyłącz udostępnianie**. Potem wyłącz proxy na telewizorze lub konsoli, aby urządzenie znów miało internet.

## Udostępnij VPN dowolnemu urządzeniu za pomocą kodu QR

1. Na telefonie z Androidem, połączonym z VPN przez serwer, otwórz **Udostępnij VPN** i włącz udostępnianie. Telefon pokaże kod QR oraz lokalny adres i port.
2. Na drugim urządzeniu połącz się z tą samą siecią Wi-Fi albo hotspotem telefonu.
3. Na telefonie lub tablecie skieruj aparat na kod QR. Otworzy się strona z instrukcją dla tego urządzenia oraz przyciskami do skopiowania adresu i portu. Komputer, telewizor ani konsola nie mają aparatu: wpisz adres i port z ekranu telefonu.
   - **iPhone i iPad:** wykonaj kroki **Ustawienia → Wi-Fi → i → Konfiguruj proxy → Automatycznie**, używając widocznego na stronie adresu `/proxy.pac`, albo skonfiguruj proxy ręcznie.
   - **Inny telefon z Androidem:** w razie potrzeby pobierz Workbench VPN bezpośrednio z pierwszego telefonu, a potem naciśnij **Połącz przez ten telefon**, aby dodać go jako serwer i nawiązać połączenie. Rozmowy i gry online też będą działać przez pierwszy telefon, jeśli jego bieżący serwer obsługuje UDP. Strona pokazuje również ręczną konfigurację proxy Wi-Fi.
   - **Windows, macOS i Linux:** w ustawieniach proxy systemu użyj adresu automatycznego skryptu konfiguracji (`/proxy.pac`) albo skonfiguruj proxy ręcznie.
   - **ChromeOS, przeglądarki telewizorów i konsol:** wpisz ręcznie adres i port, a pola loginu i hasła zostaw puste.
4. Gdy drugie urządzenie rzeczywiście zacznie korzystać z proxy, pierwszy telefon zapyta, czy to Twoje urządzenie. Samo otwarcie strony konfiguracji lub `/proxy.pac` nie wywoła tego pytania. Naciśnij **Tak** raz na tę sesję.

Plik `/proxy.pac` kieruje publiczne strony przez telefon bez przełączania na połączenie bezpośrednie, a bezpośrednio obsługuje tylko adresy sieci domowej. Przez proxy przeglądarki, filmy i pobierane pliki przechodzą przez telefon, a większość gier online i część aplikacji omija proxy. Inny telefon z Androidem z Workbench VPN przesyła przez pierwszy telefon wszystkie aplikacje, w tym rozmowy i gry przez UDP, gdy serwer je obsługuje. Po zakończeniu udostępniania wyłącz proxy na drugim urządzeniu, aby znów miało internet.

## Apple TV, Samsung, LG lub Xbox

- **Xbox (Series X|S, One):** nie ma ustawienia proxy. Użyj przycisku **Udostępnij połączenie VPN przez Wi-Fi** w Proxy Workbench na Windows 11 24H2+ (w sekcji **Telewizor i konsola**, uruchom jako administrator, ustaw ręcznie DNS `1.1.1.1` / `1.0.0.1` na konsoli), hotspotu mobilnego Windows z opcją **Cały komputer**, kabla Ethernet z udostępnianiem internetu przez Windows albo routera. Zobacz instrukcję [Xbox](xbox.pl.md).
- **Apple TV (tvOS):** modele konsumenckie nie mają ręcznej konfiguracji proxy w ustawieniach Wi-Fi (dostępne są tylko profile konfiguracyjne przez MDM). Zobacz [Apple TV przez VPN](apple-tv.pl.md), gdzie opisano darmowe aplikacje z App Store (tvOS 17+), domową bramę Linux, wyświetlanie ekranu przez AirPlay, kabel HDMI albo router.
- **Samsung (Tizen) i LG (webOS):** modele konsumenckie zwykle nie mają menu proxy, tylko ustawienia IP i DNS. Podłącz komputer kablem HDMI i wyświetl cały ekran.
- Przycisk przesyłania obrazu lub AirPlay w odtwarzaczu filmu nie pomoże: telewizor sam pobiera wtedy film, z pominięciem VPN. Zamiast tego wyświetl cały ekran (niektóre płatne usługi zabraniają wyświetlania ekranu).

## Dla zaawansowanych: router

Router wymaga [własnego serwera](i-have-a-key.pl.md). Darmowe serwery często przestają działać i wtedy cały dom traci internet. W sekcji **Wszystkie sposoby i ustawienia → Połącz telefon, telewizor, konsolę lub router → Router** aplikacja przygotuje plik dla routera z WireGuard lub OpenClash i wyjaśni, co z nim zrobić.

## Jeśli się nie udało

- **Telefon lub komputer nie pyta o zgodę.** Konsola musi być w tej samej domowej sieci. Sieć dla gości oddziela urządzenia. Jeśli zapora komputera zapyta o połączenia przychodzące, zezwól na nie.
- **Działało, ale przestało.** Router mógł nadać komputerowi lub telefonowi inny adres albo udostępnianie z telefonu mogło się zatrzymać. Na stronie widać aktualny adres. Wpisz go ponownie na konsoli.
- **Po zatrzymaniu nie ma internetu.** Wyłącz proxy w ustawieniach sieci konsoli lub telewizora.

Coś nie działa? Zapytaj AI albo napisz do projektu na [Telegramie](https://t.me/david1799) lub [GitHubie](https://github.com/DavidVoitenko/proxy-workbench/discussions).
