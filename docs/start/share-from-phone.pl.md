---
layout: guide
lang: pl
title: "Udostępnij VPN z telefonu innemu telefonowi lub komputerowi"
description: "Przekaż VPN z Androida na drugi telefon, przez kabel USB lub jako proxy, oraz poznaj trzy sposoby działające z iPhonem."
entrance: open
order: 2.25
---

# Udostępnij VPN z telefonu innemu telefonowi lub komputerowi

[English](share-from-phone.md)

Masz włączony VPN na telefonie i chcesz go udostępnić drugiemu telefonowi lub komputerowi, albo próba udostępnienia go z iPhone’a nie zadziałała.

**Udostępnij VPN** (na Androidzie)

## Z Androida na drugi telefon

1. Na pierwszym telefonie z Androidem połącz Workbench VPN przez serwer. Tryb bezpośredni (bez serwera) nie pozwala udostępniać połączenia.
2. Włącz hotspot w telefonie albo połącz oba telefony z tą samą siecią Wi-Fi (nie gościnną).
3. Otwórz **Więcej → Udostępnij VPN** i naciśnij **Włącz udostępnianie**. Pojawią się kod QR, **Adres** i **Port** (zwykle `8899`).
4. Na drugim telefonie zeskanuj kod QR:
   - Android z Workbench VPN: naciśnij **Połącz przez ten telefon**. Wszystkie aplikacje przechodzą przez pierwszy telefon, razem z rozmowami i grami po UDP, gdy serwer obsługuje UDP.
   - iPhone: otwórz stronę konfiguracji, skopiuj adres `/proxy.pac`, a potem otwórz Ustawienia → Wi-Fi → i → Konfiguruj proxy → Automatycznie i wklej go w pole URL (albo wpisz **Adres** i **Port** ręcznie).
   - Android bez aplikacji: otwórz ustawienia tej sieci Wi-Fi, wybierz ręczne proxy i wpisz **Adres** i **Port**.
5. Spróbuj otworzyć stronę na drugim telefonie. Naciśnij **Tak** na pierwszym telefonie z Androidem i odśwież stronę na drugim.

Przy ręcznych ustawieniach proxy lub `/proxy.pac` aplikacje ignorujące proxy mogą ujawnić Twój adres. Gdy skończysz, przywróć poprzednie ustawienia proxy.

## Z Androida na komputer przez USB lub Wi-Fi

Standardowy [hotspot i tethering USB w Androidzie](https://support.google.com/android/answer/9059108) pomijają aplikacje VPN ([VpnService](https://developer.android.com/reference/android/net/VpnService)). Użyj zamiast tego **Udostępnij VPN**:

1. Połącz Workbench VPN przez serwer na telefonie z Androidem.
2. Przy kablu USB (Windows, Linux lub macOS, gdy obsługiwany jest USB Ethernet) najpierw podłącz kabel do przesyłania danych i włącz tethering USB w ustawieniach sieci Androida. Bezprzewodowo włącz hotspot albo użyj tej samej sieci Wi-Fi.
3. Otwórz **Więcej → Udostępnij VPN** i naciśnij **Włącz udostępnianie**. Aplikacja pokaże lokalny **Adres**, **Port** (zwykle `8899`) i link `/proxy.pac`.
4. Na komputerze ustaw ten adres URL `/proxy.pac` albo ręczne proxy HTTP/HTTPS, wpisując **Adres** i **Port** (login i hasło zostaw puste): Windows (Ustawienia → Sieć i internet → Proxy), macOS (Ustawienia systemowe → Sieć → Szczegóły → Proxy), ustawienia sieci Linux albo pojedynczy program.
5. Otwórz dowolną stronę na komputerze i naciśnij **Tak** na telefonie z Androidem.

Tylko aplikacje korzystające z proxy wysyłają ruch TCP przez telefon. Gry używające UDP i aplikacje ignorujące proxy mogą ujawnić Twój adres. Gdy skończysz, przywróć poprzednie ustawienia proxy. Jeśli udostępnianie się zatrzyma, telefon spróbuje je wznowić po powrocie VPN. Nowy adres hotspotu może wymagać ponownego zatwierdzenia.

## Trzy sposoby, jeśli masz iPhone’a

[Hotspot osobisty](https://support.apple.com/en-us/111785) w iOS udostępnia dane komórkowe bezpośrednio i nie przekazuje aplikacji VPN firm trzecich innym urządzeniom. Użyj jednego z tych trzech sposobów:

1. Włącz Hotspot osobisty na iPhonie wyłącznie do internetu i uruchom [Proxy Workbench na komputerze](connect.pl.md) albo [Workbench VPN na Androidzie](phone-android.pl.md).
2. Uruchom [Proxy Workbench na komputerze](phone-iphone.pl.md) w tej samej sieci Wi-Fi i udostępnij VPN na iPhone’a i inne urządzenia (albo użyj [bramy domowej na Linuksie](home-gateway.pl.md)).
3. Skonfiguruj połączenie z [własnym serwerem](i-have-a-key.pl.md) na [routerze](home-router.pl.md) i sprawdź połączenie na każdym urządzeniu.

## Jeśli się nie udało

- Telefon z Androidem nie pyta o zgodę. Włącz tethering USB lub hotspot przed naciśnięciem **Włącz udostępnianie** i unikaj sieci gościnnych Wi-Fi, które izolują urządzenia.
- Brak internetu po zatrzymaniu. Przywróć poprzednie ustawienia proxy na drugim telefonie lub komputerze.
- Uwaga o prywatności. Nie wpisuj haseł ani nie korzystaj z bankowości przez darmowe serwery nieznajomych ([Czy to bezpieczne?](is-it-safe.pl.md)).

Coś nie działa? Zapytaj AI albo napisz do projektu na [Telegramie](https://t.me/david1799) lub [GitHubie](https://github.com/DavidVoitenko/proxy-workbench/discussions).
