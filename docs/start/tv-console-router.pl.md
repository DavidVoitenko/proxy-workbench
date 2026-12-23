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

Na telewizorze lub konsoli nie zawsze da się zainstalować VPN. Pomóc może komputer albo router. Znajdź swoje urządzenie.

| Urządzenie | Co może pomóc | Czy komputer musi być włączony? |
| --- | --- | --- |
| PlayStation, Nintendo Switch, telewizor z ustawieniem proxy | Adres z komputera | Tak |
| Xbox, inne telewizory | Kabel z komputera albo router | Tak albo router |
| Wszystkie urządzenia w domu | Router i własny serwer | Nie |

## PlayStation, Nintendo Switch, telewizor z ustawieniem proxy

1. Otwórz Proxy Workbench i wybierz po lewej **Internet**. Nie masz jeszcze aplikacji? [Pobierz ją](https://davidvoitenko.github.io/proxy-workbench/download.pl.html) i [bezpiecznie otwórz](../program/download-warnings.md#if-your-system-warns-about-a-download). Naciśnij **Połącz**.
2. Naciśnij **Telefon i inne urządzenia**, a potem **Telewizor i konsola** i **Konsola lub telewizor z ustawieniem proxy**.
3. Naciśnij **Pokaż adres i port**.
4. Na konsoli otwórz ustawienia sieci, wybierz swoją domową sieć, włącz serwer proxy i wpisz podany adres oraz port. Pola nazwy i hasła zostaw puste.
5. Uruchom na konsoli sprawdzanie internetu. Komputer zapyta, czy to Twoje urządzenie. Naciśnij **Tak, zezwól**.
6. Ponownie uruchom sprawdzanie na konsoli.

Sklep, filmy i pobierane pliki będą teraz korzystać z komputera. Gry online przeważnie go omijają; do nich potrzebny jest router. Gdy komputer jest wyłączony, wyłącz też proxy na konsoli, bo inaczej nie będzie internetu.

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
