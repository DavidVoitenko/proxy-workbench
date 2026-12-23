---
layout: guide
lang: pl
title: "Android TV, Google TV, przystawki, Samsung i LG"
description: "Jak zainstalować aplikację na Android TV, Google TV i Fire TV oraz co zrobić z telewizorem bez Androida."
entrance: open
order: 18.4
---

# Android TV, Google TV, przystawki, Samsung i LG

[English](android-tv.md)

Na Android TV, Google TV, przystawkach i Fire TV (jeśli można na nich instalować pliki APK) aplikację instaluje się bezpośrednio na telewizorze. W telewizorach bez Androida można użyć ustawienia proxy, jeśli jest dostępne, kabla HDMI albo routera.

**Potrzebny przycisk: Połącz**

## Android TV, Google TV, przystawka lub Fire TV

Potrzebny jest Android 10 lub nowszy. Pobierz plik `android-arm64.apk`. Jeśli telewizor go nie przyjmie, pobierz `android-armv7.apk`. Zobacz [który plik pobrać](../phone/personal-vpn-android.md#which-file-to-take).

### Jak przenieść APK na telewizor

- **Przez przeglądarkę lub Downloader na telewizorze.** Otwórz na telewizorze przeglądarkę lub aplikację Downloader, przejdź na [stronę pobierania](https://davidvoitenko.github.io/proxy-workbench/download.html) i pobierz APK dla Androida.
- **Na pamięci USB.** Pobierz APK na komputer, skopiuj go na pamięć USB, podłącz ją do telewizora i otwórz plik w menedżerze plików.
- **Z telefonu z Androidem przez Udostępnij przez Wi-Fi.** Na telefonie otwórz **Workbench VPN**, naciśnij **Więcej → Udostępnij aplikację → Udostępnij przez Wi-Fi**. W przeglądarce telewizora lub aplikacji Downloader podłączonej do tej samej sieci Wi-Fi otwórz adres wyświetlony na telefonie, wpisz kod i pobierz APK nawet bez internetu.

### Zezwól na instalację i połącz się pilotem

Nazwy menu mogą się nieco różnić w zależności od wersji systemu.

- Na Android TV i Google TV otwórz Ustawienia → Aplikacje → Bezpieczeństwo i ograniczenia (lub Dostęp specjalny do aplikacji → Instalowanie nieznanych aplikacji) i zezwól na instalację przeglądarce, aplikacji Downloader lub menedżerowi plików. Jeśli tej opcji nie ma, otwórz Ustawienia → System → Informacje, naciśnij 7 razy przycisk OK na pozycji Wersja systemu Android TV OS i sprawdź ponownie.
- Na Fire TV otwórz Ustawienia → Mój Fire TV (lub Urządzenie i oprogramowanie) → Informacje, naciśnij 7 razy przycisk wyboru na nazwie urządzenia, aby odblokować Opcje programisty, a następnie włącz Instalowanie nieznanych aplikacji (lub Aplikacje z nieznanych źródeł) dla aplikacji Downloader albo przeglądarki.

1. Zainstaluj APK i otwórz **Workbench VPN** z listy aplikacji telewizora.
2. Jasna ramka wskazuje wybrany element. Najpierw zaznaczony jest duży przycisk **Połącz**: naciśnij **OK**.
3. Strzałkami wybierz **Rozumiem, połącz** albo **Bez serwerów innych osób**, a następnie potwierdź systemowy komunikat o uprawnieniach VPN. Przycisk Wstecz wraca do poprzedniego ekranu. Strzałka w dół pod ostatnim wierszem prowadzi do kart na dole.
4. Po instalacji wyłącz zgodę na instalowanie aplikacji z nieznanych źródeł dla przeglądarki lub aplikacji Downloader.
5. Aby VPN włączał się po ponownym uruchomieniu telewizora, otwórz **Więcej → Włączaj automatycznie** i włącz stałą sieć VPN w ustawieniach Androida.

Gdy aplikacja działa bezpośrednio na telewizorze, sklep, filmy, pobierane pliki i aplikacje korzystają z VPN. Aplikacje wyłączone w **Więcej → Aplikacje przez VPN** łączą się bezpośrednio. Gry online korzystają z UDP, jeśli wybrany serwer obsługuje UDP.

## Telewizory bez Androida: Samsung, LG i inne

W większości domowych telewizorów Samsung (Tizen) i LG (webOS) w ustawieniach sieci nie ma opcji proxy. Można tam ustawić tylko adres IP i DNS. Ręczne proxy jest dostępne tylko w niektórych starszych lub komercyjnych modelach.

- **Jeśli telewizor ma ustawienie proxy.** Udostępnij VPN z telefonu z Androidem (**Więcej → Udostępnij VPN telewizorowi**) albo z komputera (**Telefon i inne urządzenia → Telewizor i konsola**). Wpisz adres i port w menu proxy telewizora, zostaw puste pola nazwy użytkownika i hasła, a następnie naciśnij **Tak**. Przez proxy będą przechodzić sklep, filmy i pobierane pliki. Gry online korzystające z UDP oraz aplikacje ignorujące proxy telewizora będą je omijać. Po zakończeniu udostępniania wyłącz proxy w telewizorze, aby odzyskał dostęp do internetu.
- **Kabel HDMI.** Podłącz komputer z Proxy Workbench do telewizora kablem HDMI i odtwórz film na komputerze. Przycisk przesyłania obrazu w odtwarzaczu nie pomoże, bo telewizor pobiera film samodzielnie, z pominięciem VPN. Zamiast tego wyświetl na telewizorze cały ekran komputera (niektóre płatne usługi zabraniają takiego przesyłania).
- **Router.** Router z WireGuard lub OpenClash i [własnym serwerem](i-have-a-key.pl.md) działa także przy wyłączonym komputerze. Zobacz [telewizor, konsola albo router](tv-console-router.pl.md).

## Jeśli się nie udało

- **Nie można zainstalować APK.** Spróbuj pliku `android-armv7.apk` i sprawdź, czy urządzenie ma Androida 10 lub nowszego.
- **Przystawka nie wyświetla prośby o uprawnienia VPN.** Niektóre przystawki TV usuwają to okno, a aplikacja o tym informuje. Użyj kabla HDMI albo routera.
- **W telewizorze Samsung lub LG nie ma menu proxy.** W domowych modelach z Tizen i webOS to normalne. Użyj kabla HDMI albo routera.
- **Po zakończeniu udostępniania telewizor stracił dostęp do internetu.** Wyłącz ręczne proxy w ustawieniach sieci telewizora.

Nie udało się? Zapytaj AI albo napisz do [pomocy projektu](https://github.com/DavidVoitenko/proxy-workbench/discussions).
