---
layout: guide
lang: pl
title: "Telewizor, konsola albo router"
description: "Korzystaj z VPN na telewizorze, PlayStation, Switchu, Xboxie albo w całym domu."
entrance: open
order: 18
---

# Telewizor, konsola albo router

[English](tv-console-router.md)

Na telewizorze lub konsoli nie zawsze da się zainstalować VPN. Pomóc może komputer, telefon z Androidem albo router. Znajdź swoje urządzenie.

| Urządzenie | Co może pomóc | Czy komputer musi być włączony? |
| --- | --- | --- |
| [PlayStation (PS5, PS4)](playstation.pl.md), [Nintendo Switch i Switch 2](nintendo-switch.pl.md), telewizor z ustawieniem proxy | Adres z telefonu z Androidem albo komputera | Tak (albo telefon) |
| [Android TV, Google TV, przystawki, Fire TV](android-tv.pl.md) | Nasza aplikacja bezpośrednio na telewizorze | Nie |
| [Xbox](xbox.pl.md), [telewizory bez Androida (Samsung, LG)](android-tv.pl.md#telewizory-bez-androida-samsung-lg-i-inne) | Hotspot Windows, kabel z komputera albo router | Tak albo router |
| Wszystkie urządzenia w domu | Router i własny serwer | Nie |

Krótkie instrukcje dla urządzeń: [PlayStation](playstation.pl.md) · [Nintendo Switch](nintendo-switch.pl.md) · [Xbox](xbox.pl.md) · [Android TV, Samsung i LG](android-tv.pl.md).

## PlayStation, Nintendo Switch, telewizor z ustawieniem proxy

1. Otwórz Proxy Workbench i wybierz po lewej **Internet**. Nie masz jeszcze aplikacji? [Pobierz ją](https://davidvoitenko.github.io/proxy-workbench/download.pl.html) i [bezpiecznie otwórz](../program/download-warnings.md#if-your-system-warns-about-a-download). Naciśnij **Połącz**.
2. Naciśnij **Telefon i inne urządzenia**, a potem **Telewizor i konsola** i **Konsola lub telewizor z ustawieniem proxy**.
3. Naciśnij **Pokaż adres i port**.
4. Na konsoli otwórz ustawienia sieci, wybierz swoją domową sieć, włącz serwer proxy i wpisz podany adres oraz port. Pola nazwy i hasła zostaw puste.
5. Uruchom na konsoli sprawdzanie internetu. Komputer zapyta, czy to Twoje urządzenie. Naciśnij **Tak, zezwól**.
6. Ponownie uruchom sprawdzanie na konsoli.

Sklep, filmy i pobierane pliki będą teraz korzystać z komputera. Gry online przeważnie go omijają; do nich potrzebny jest router. Gdy komputer jest wyłączony, wyłącz też proxy na konsoli, bo inaczej nie będzie internetu.

## Z telefonu z Androidem

Na telewizorze z Android TV lub przystawce zainstaluj Workbench VPN bezpośrednio na telewizorze. Telefon może udostępniać VPN konsoli PlayStation, Switchowi, innemu telewizorowi lub tabletowi połączonemu z tą samą siecią Wi-Fi albo z hotspotem telefonu:

1. Połącz Workbench VPN na telefonie przez serwer. Nie można udostępniać połączenia w trybie bezpośrednim, bez serwera.
2. Otwórz **Udostępnij VPN telewizorowi** i włącz udostępnianie. Na stronie pojawią się lokalny adres i port.
3. Na telewizorze, konsoli lub tablecie otwórz ustawienia sieci, połącz się z tą samą siecią Wi-Fi albo hotspotem, wybierz ręczną konfigurację proxy i wpisz ten adres oraz port. Pola loginu i hasła zostaw puste.
4. Gdy urządzenie się połączy, telefon zapyta, czy należy do Ciebie. Naciśnij **Tak**. Zgoda na połączenie urządzenia obowiązuje tylko podczas tej sesji.

Sklep, filmy i pobierane pliki przechodzą przez telefon. Gry online i aplikacje ignorujące proxy urządzenia omijają VPN. Udostępnianie wyłączy się automatycznie po utracie VPN lub Wi-Fi. Możesz w każdej chwili rozłączyć dowolne dozwolone urządzenie. Potem wyłącz proxy na telewizorze lub konsoli, aby urządzenie znów miało internet.

## Inny telewizor albo Xbox

- Połącz komputer z telewizorem kablem HDMI i odtwórz film na komputerze.
- Przycisk przesyłania obrazu w filmie nie pomoże: telewizor pobierze go bezpośrednio, z pominięciem VPN. Zamiast tego wyświetl na telewizorze cały ekran.
- Xbox nie ma ustawienia proxy. Pomoże tylko router.

## Dla zaawansowanych: router

Router wymaga [własnego serwera](i-have-a-key.pl.md). Darmowe serwery często przestają działać i wtedy cały dom traci internet. W **Telefon i inne urządzenia → Router** aplikacja przygotuje plik dla routera z WireGuard lub OpenClash i wyjaśni, co z nim zrobić.

## Jeśli się nie udało

- **Komputer nie pyta o zgodę.** Konsola musi być w tej samej domowej sieci. Sieć dla gości oddziela urządzenia. Jeśli komputer zapyta o połączenia przychodzące, zezwól na nie.
- **Działało, ale przestało.** Router nadał komputerowi inny adres. Nowy adres jest widoczny na stronie. Wpisz go na konsoli.

Nie udało się? Zapytaj AI albo napisz do [pomocy projektu](https://github.com/DavidVoitenko/proxy-workbench/discussions).
