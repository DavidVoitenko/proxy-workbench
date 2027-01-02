---
layout: guide
lang: pl
title: "Android TV, Google TV, przystawki, Apple TV, Samsung i LG"
description: "Jak zainstalować aplikację na Android TV, Google TV i Fire TV oraz co działa na Apple TV, telewizorach Samsung i LG."
entrance: open
order: 20
---

# Android TV, Google TV, przystawki, Apple TV, Samsung i LG

[English](android-tv.md)

Na Android TV, Google TV, przystawkach i Fire TV, na którym można instalować pliki APK, aplikację instaluje się bezpośrednio na telewizorze. W telewizorach bez Androida i Apple TV można użyć routera, sklonować cały ekran, podłączyć kabel HDMI albo skonfigurować proxy, jeśli jest dostępne.

Nie wiesz, jaki system ma Twój telewizor? [Który sposób pasuje do mojego telewizora](tv-brands.pl.md). Dla Fire TV Stick zobacz [Fire TV](fire-tv.pl.md) (wymaga Fire OS 7 lub nowszego). Dla Tizen i webOS zobacz [Samsung i LG](tv-samsung-lg.pl.md).

**Potrzebny przycisk: Połącz**

## Android TV, Google TV, przystawka lub Fire TV

Potrzebny jest Android 8 lub nowszy ([czym różnią się Android 8 i 9](../phone/old-android.md)). Pobierz plik `android-arm64.apk`. Jeśli telewizor go nie przyjmie, pobierz `android-armv7.apk`. Zobacz [który plik pobrać](../phone/personal-vpn-android.md#which-file-to-take).

### Jak przenieść APK na telewizor

- **Z komputera w sieci domowej.** Połącz oba urządzenia z tą samą zaufaną siecią domową. W opcjach programisty na telewizorze włącz debugowanie przez sieć (na nowszym Android TV i Google TV: debugowanie bezprzewodowe, a na Fire TV z Fire OS 7 lub nowszym: ADB Debugging). Otwórz Proxy Workbench na komputerze i przejdź do **Wszystkie sposoby i ustawienia → Połącz telefon, telewizor, konsolę lub router → Telewizor i konsola → Android TV, Google TV lub Fire TV → Znajdź telewizor**. Wyszukiwanie i przesyłanie danych odbywają się bezpośrednio między lokalnymi urządzeniami, poza VPN. Debugowanie bezprzewodowe z kodem parowania wymaga zainstalowanego na komputerze pakietu Android Platform Tools (`adb`). Sprawdź adres telewizora, naciśnij **Zainstaluj na telewizorze** i potwierdź debugowanie na telewizorze (wybierz zezwolenie tylko tym razem i nie zaznaczaj opcji „Zawsze zezwalaj”). Przed wysłaniem komputer sprawdza sumę kontrolną SHA-256 i podpis pliku APK. Po instalacji wyłącz debugowanie i usuń ten komputer z listy sparowanych urządzeń na telewizorze.
- **Przez przeglądarkę lub Downloader na telewizorze.** Otwórz na telewizorze przeglądarkę albo aplikację Downloader, przejdź na [stronę pobierania](https://proxyworkbench.com/download.pl.html) i pobierz APK dla Androida.
- **Na pamięci USB.** Pobierz APK na komputer, skopiuj go na pamięć USB, podłącz ją do telewizora i otwórz plik w menedżerze plików.
- **Z telefonu z Androidem przez Udostępnij przez Wi-Fi.** Na telefonie otwórz **Workbench VPN**, naciśnij **Więcej → Udostępnij aplikację → GitHub się nie otwiera? → Udostępnij przez Wi-Fi**. W przeglądarce telewizora lub aplikacji Downloader podłączonej do tej samej sieci Wi-Fi otwórz adres wyświetlony na telefonie, wpisz kod i pobierz APK nawet bez internetu.

### Zezwól na instalację i połącz się pilotem

Nazwy menu mogą się nieco różnić w zależności od wersji systemu.

- Na Android TV i Google TV otwórz Ustawienia → System → Informacje (na starszym Android TV: Ustawienia → Preferencje urządzenia → Informacje), zaznacz Wersja systemu Android TV OS (albo Wersja kompilacji) i naciśnij OK 7 razy, aby odblokować Opcje programisty. Następnie otwórz Ustawienia → Aplikacje → Bezpieczeństwo i ograniczenia (albo Dostęp specjalny do aplikacji → Instalowanie nieznanych aplikacji) i zezwól na instalowanie aplikacji przeglądarce, Downloaderowi albo menedżerowi plików.
- Na Fire TV otwórz Ustawienia → Mój Fire TV (albo Urządzenie i oprogramowanie) → Informacje, naciśnij przycisk Wybierz 7 razy na nazwie urządzenia, aby odblokować Opcje programisty, naciśnij Wstecz, otwórz Opcje programisty i włącz Instalowanie nieznanych aplikacji (albo Aplikacje z nieznanych źródeł) dla aplikacji Downloader lub przeglądarki.

1. Zainstaluj APK i otwórz **Workbench VPN** z listy aplikacji telewizora.
2. Jasna ramka wskazuje zaznaczony element. Najpierw zaznaczony jest duży przycisk **Połącz**: naciśnij **OK**.
3. Strzałkami wybierz **Rozumiem, połącz** albo **Bez serwerów innych osób**, a następnie potwierdź systemowy komunikat o uprawnieniach VPN. Przycisk Wstecz wraca do poprzedniego ekranu. Strzałka w dół pod ostatnim wierszem prowadzi do kart na dole.
4. Po instalacji wyłącz zgodę na instalowanie aplikacji z nieznanych źródeł dla przeglądarki lub aplikacji Downloader.
5. Aby VPN włączał się po ponownym uruchomieniu telewizora, otwórz **Więcej → Włączaj automatycznie** i włącz **Stały VPN** w ustawieniach Androida.

Za pomocą pilota:

- Małe przyciski w wierszu, takie jak gwiazdka i trzy kropki przy serwerze: naciśnij strzałkę w prawo na tym wierszu. Strzałka w lewo wraca.
- Długie strony, takie jak **Kraje** i **Więcej**: strzałka w lewo prowadzi z dowolnego wiersza od razu do kart na dole.
- Długie teksty przewijają się strzałką w dół, także tam, gdzie nie ma niczego do kliknięcia.
- **Linki.** Jeśli na telewizorze nie ma przeglądarki, aplikacja pokaże adres i kod dla telefonu.
- **Własny serwer bez wpisywania liter pilotem.** Otwórz **Więcej → Mój własny serwer lub proxy → Wpisz na telefonie**. Połącz telefon z tą samą siecią Wi-Fi, zeskanuj kod, wklej link lub wiersz i naciśnij **Wyślij do telewizora**. Telewizor pokaże, co przyszło, i zapyta przed zapisaniem. Tekst idzie przez Wi-Fi bez szyfrowania, więc rób to tylko w sieci domowej. Strona na telefonie działa, dopóki kod jest na ekranie, najwyżej 15 minut.

Gdy aplikacja działa bezpośrednio na telewizorze, sklep, filmy, pobierane pliki i aplikacje korzystają z VPN. Aplikacje wyłączone w **Więcej → Aplikacje przez VPN** łączą się bezpośrednio. Gry online korzystające z UDP działają, jeśli wybrany serwer obsługuje UDP.

Jeśli nie chcesz instalować aplikacji, Android TV i Google TV mają też ręczne proxy w menu Ustawienia → Sieć i internet → Twoja sieć Wi-Fi → Ustawienia proxy → Ręcznie. Udostępnij połączenie z telefonu lub komputera zgodnie z opisem w poradniku [telewizor, konsola albo router](tv-console-router.pl.md), ale lepiej zainstalować aplikację bezpośrednio.

## Telewizory bez Androida: Samsung, LG i inne

W większości domowych telewizorów Samsung (Tizen) i LG (webOS) w ustawieniach sieci nie ma opcji proxy. Można tam ustawić tylko adres IP i DNS. Ręczne proxy jest dostępne tylko w niektórych starszych lub komercyjnych modelach.

- **Apple TV (tvOS).** Konsumenckie modele Apple TV nie mają ręcznego proxy w ustawieniach Wi-Fi ani sieci. Proxy w tvOS można ustawić tylko za pomocą profili konfiguracyjnych MDM lub Apple Configurator. Użyj darmowej aplikacji VPN z App Store (tvOS 17 lub nowszy), bramy domowej, routera, klonowania całego ekranu przez AirPlay albo kabla HDMI. Zobacz [Apple TV przez VPN](apple-tv.pl.md).
- **Jeśli telewizor ma ustawienie proxy.** Udostępnij VPN z telefonu z Androidem (**Więcej → Udostępnij VPN**) albo z komputera (**Wszystkie sposoby i ustawienia → Połącz telefon, telewizor, konsolę lub router → Telewizor i konsola**). Wpisz adres i port w menu proxy telewizora, pozostaw puste pola nazwy użytkownika i hasła, a następnie naciśnij **Tak**. Przez proxy sklep, filmy i pobierane pliki przechodzą przez VPN (tylko TCP). Gry online korzystające z UDP i aplikacje ignorujące proxy telewizora omijają je. Po zakończeniu udostępniania wyłącz proxy w telewizorze, aby znów miał dostęp do internetu.
- **Kabel HDMI lub klonowanie całego ekranu.** Podłącz komputer z Proxy Workbench do telewizora kablem HDMI i odtwórz film na komputerze. Przycisk przesyłania obrazu lub AirPlay w odtwarzaczu nie pomoże, bo telewizor sam pobiera film, z pominięciem VPN. Zamiast tego sklonuj cały ekran (niektóre płatne usługi zabraniają klonowania ekranu).
- **Brama domowa na Linuksie.** Jeśli masz stale włączony komputer z Linuksem i Dockerem, podłączony do routera kablem Ethernet, możesz uruchomić [VPN dla całego domu](home-gateway.pl.md) i wpisać tylko IP, bramę i DNS na telewizorze Samsung, LG lub Apple TV bez zmieniania ustawień routera.
- **Router.** Router z WireGuard lub OpenClash i [własnym serwerem](i-have-a-key.pl.md) działa także przy wyłączonym komputerze. Zobacz [telewizor, konsola albo router](tv-console-router.pl.md).

## Jeśli się nie udało

- **Nie można zainstalować APK.** Spróbuj pliku `android-armv7.apk` i sprawdź, czy urządzenie ma Androida 8 lub nowszego.
- **Przystawka nie wyświetla prośby o uprawnienia VPN.** Niektóre przystawki TV usuwają to okno, a aplikacja o tym informuje. Użyj kabla HDMI albo routera.
- **W telewizorze Samsung, LG lub Apple TV nie ma menu proxy.** W domowych modelach z Tizen, webOS i tvOS to normalne. Użyj routera, klonowania całego ekranu albo kabla HDMI.
- **Po zakończeniu udostępniania telewizor stracił dostęp do internetu.** Wyłącz ręczne proxy w ustawieniach sieci telewizora.

Coś nie działa? Zapytaj AI albo napisz do projektu na [Telegramie](https://t.me/david1799) lub [GitHubie](https://github.com/DavidVoitenko/proxy-workbench/discussions).
