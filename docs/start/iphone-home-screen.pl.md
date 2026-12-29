---
layout: guide
lang: pl
title: "Proxy Workbench na ekranie początkowym iPhone’a"
description: "Dodaj ikonę w Safari, zaimportuj profil kraju i łącz się za pomocą skrótu. Sprawdź, jaki kraj widzą strony, i zachowaj ostatni wynik offline."
entrance: open
order: 14.06
---

# Proxy Workbench na ekranie początkowym iPhone’a

[English](iphone-home-screen.md)

Na iPhonie lub iPadzie otwórz [Proxy Workbench](https://proxyworkbench.com/my.pl.html) w Safari. Stuknij **Udostępnij → Do ekranu początkowego**. Jeśli widzisz opcję **Otwórz jako aplikację internetową**, zostaw ją włączoną. Stuknij **Dodaj**. Otwórz stronę z nowej ikony, gdy masz dostęp do internetu.

Wyszukujemy, sprawdzamy i aktualizujemy serwery. VPN włącza [aplikacja sing-box autorstwa SagerNet i współtwórców](https://github.com/SagerNet/sing-box-for-apple). Jest dostępna na [licencji GPL w wersji 3 lub nowszej](https://github.com/SagerNet/sing-box-for-apple/blob/main/LICENSE). Darmowymi serwerami zarządzają obce osoby, które mogą widzieć, jakie strony odwiedzasz. Nie wpisuj haseł ani nie korzystaj z bankowości internetowej.

## Pierwsze połączenie

1. Stuknij **Skonfiguruj**, a potem [**Zainstaluj sing-box z App Store**](https://apps.apple.com/app/id6785326793). Jeśli masz już aplikację, pomiń instalację.
2. Zostaw **Wszystkie kraje** lub stuknij **Wybierz kraj**. Stuknij **Dodaj do sing-box**, potem **Otwórz** i potwierdź import. W sing-box stuknij **Import**, a potem **Create**.
3. Za pierwszym razem stuknij w sing-box **Install Network Extension**, potem **Pozwól** i wpisz kod iPhone’a. Wybierz nowy profil i stuknij ▶︎. Na stronie konfiguracji stuknij **Sprawdź VPN**.

Chcesz wybierać kraj dla poszczególnych stron lub blokować reklamy? W kroku 2 zostaw **Wszystkie kraje** i zaznacz **Profil z dodatkowymi opcjami**. Domyślnie ta opcja jest wyłączona. Strona sprawdzi listę na GitHubie. Jeśli nie znajdzie profilu, pozostanie wybrany zwykły profil. Odznacz pole, aby wrócić do zwykłego profilu. W sing-box otwórz [Groups](iphone-auto-switch.pl.md). Jeśli masz już oba profile, wróć do zwykłego w sing-box.

## Jak połączyć się dużym przyciskiem

1. W aplikacji **Skróty** stuknij **+** i wyszukaj **sing-box**. Dodaj czynność **Start sing-box** i wybierz użyty przed chwilą profil Proxy Workbench.
2. Nazwij skrót **Proxy Workbench**. Uruchom go w aplikacji Skróty i sprawdź połączenie w sing-box.
3. W naszej aplikacji internetowej otwórz **Połączenie jednym stuknięciem** i włącz **Używaj mojego skrótu Proxy Workbench**. Od tej chwili przycisk **Połącz** [uruchamia ten skrót](https://support.apple.com/en-us/guide/shortcuts/apd624386f42/ios). iOS może poprosić o potwierdzenie. Wyłącz tę opcję, aby przywrócić przycisk **Skonfiguruj**. Rozłącz się w sing-box.

Czynność [Start sing-box](https://github.com/SagerNet/sing-box-for-apple/blob/main/IntentsExtension/ServiceIntents.swift) jest przeznaczona dla iOS 16 i nowszych wersji. Dostępne czynności zależą od wersji aplikacji i systemu iOS. Jeśli nie widzisz tej opcji, w iOS 16.4 lub nowszym wypróbuj czynność Apple [Ustaw VPN](https://support.apple.com/en-us/101583). Wybierz **Połącz** i konfigurację VPN **sing-box**. Jeśli nie ma jej na liście, połącz się w sing-box. Link do importu tylko dodaje profil.

Aby zmienić kraj, dodaj nowy profil i wybierz go w sing-box. Jeśli skrót wskazuje konkretny profil, wybierz nowy także w skrócie.

## Co oznacza wynik

Po stuknięciu **Sprawdź VPN** strona pyta Cloudflare, jaki kraj rozpoznaje na podstawie Twojego adresu IP. Porównaj go ze swoim krajem. Jeśli powtórzysz test bez zamykania strony, porówna ona też oba adresy. Wynik to tylko wskazówka. VPN może używać serwera w Twoim kraju, a adres może też zmienić proxy. Tylko iOS i sing-box mogą potwierdzić, czy VPN jest włączony. Aby poznać szczegóły, [sprawdź połączenie](https://proxyworkbench.com/vpn-check.pl.html).

Otwórz stronę z ikony i w sekcji **Do ekranu początkowego** włącz **Zachowaj kopię offline**. Poczekaj na komunikat **Dostępne offline**. Urządzenie zachowa stronę, wybór profilu, ostatni kraj i czas sprawdzenia oraz publiczne dane o liczbie serwerów. Nie zapisze Twojego adresu IP. Wyłącz opcję, aby usunąć kopię. Safari i strona otwierana z ikony mogą mieć osobne ustawienia. Offline widzisz tylko wynik ostatniego sprawdzenia.

## Nie działa?

- **Ten sam kraj?** Serwer może być w Twoim kraju. Sprawdź profil i przełącznik VPN w sing-box. Wybierz inny kraj i ponownie stuknij **Sprawdź VPN**.
- **Brak internetu?** Połącz się z Wi-Fi lub włącz dane komórkowe i stuknij **Sprawdź VPN**.
- **Lista ma ponad dobę?** Stuknij **Odśwież listę** i zaktualizuj profil w sing-box.

1. Jeśli import się nie uda, otwórz sekcję **Nie działa?** i skopiuj adres do nowego profilu zdalnego w sing-box. Nazwij go **Proxy Workbench**.
2. Jeśli skrót nie działa, sprawdź jego nazwę i profil. Spróbuj włączyć VPN w sing-box.
3. Odśwież listę krajów i wypróbuj inny profil. Zobacz [VPN na iPhonie bez komputera](iphone-without-computer.pl.md).

Coś nie działa? Zapytaj AI albo napisz do projektu na [Telegramie](https://t.me/david1799) lub [GitHubie](https://github.com/DavidVoitenko/proxy-workbench/discussions).
