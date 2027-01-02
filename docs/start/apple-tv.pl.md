---
layout: guide
lang: pl
title: "Apple TV przez VPN"
description: "Skonfiguruj VPN na Apple TV (tvOS 17 lub nowszym) w darmowej aplikacji z App Store dla własnego serwera albo użyj domowej bramy Linux bez instalowania aplikacji."
entrance: open
order: 20.8
---

# Apple TV przez VPN

[English](apple-tv.md)

Nasza aplikacja nie działa na Apple TV. Masz dwie główne możliwości: zainstalować na Apple TV (tvOS 17 lub nowszy) darmową zewnętrzną aplikację VPN i dodać swój serwer albo naszą otwartą listę, lub uruchomić naszą [bramę domową](home-gateway.pl.md) na przewodowym komputerze z Linuksem bez instalowania czegokolwiek na Apple TV.

## 1. Darmowa aplikacja z App Store na Apple TV (tvOS 17 lub nowszy)

### Ten sam profil sing-box co na iPhonie lub iPadzie

1. Zainstaluj [sing-box](https://apps.apple.com/app/sing-box-mt/id6785326793) z App Store na obu urządzeniach. Potrzebujesz tvOS 17 lub nowszego, iOS lub iPadOS 15 lub nowszego oraz tej samej wersji aplikacji na obu urządzeniach. Dostępność zależy od Twojego App Store.
2. Na telefonie lub tablecie [dodaj profil z automatycznym przełączaniem](iphone-auto-switch.pl.md). Możesz zeskanować kod na komputerze w sekcji **Telefon i inne urządzenia → iPhone i Apple TV**. Zapisz profil i zaznacz Auto Update.
3. Połącz oba urządzenia z tą samą siecią domową. Na czas przenoszenia sing-box poprosi o wyłączenie VPN na obu urządzeniach. W tym czasie ruch może iść bezpośrednio. Jeśli potrzebujesz ciągłej ochrony, odłóż przenoszenie na później. Zostaw aplikację sing-box otwartą na odblokowanym telefonie lub tablecie.
4. W sing-box na Apple TV wybierz New Profile → Import from iPhone or iPad → Select Device. Wybierz swoje urządzenie, potwierdź prośbę na nim i wskaż profil na telewizorze. Jeśli urządzenia nie widać, sprawdź, czy sing-box ma dostęp do sieci lokalnej, i upewnij się, że nie korzystasz z sieci gościnnej.
5. Wybierz zaimportowany profil na Apple TV, uruchom VPN, zaakceptuj prośbę systemu tvOS i otwórz potrzebną aplikację. Jeśli wcześniej wyłączyłeś VPN na telefonie lub tablecie, włącz go ponownie. Teraz telewizor może łączyć się bez telefonu i komputera. Aby się rozłączyć, wyłącz VPN w aplikacji sing-box na telewizorze.

[Oficjalna strona sing-box](https://sing-box.sagernet.org/en/docs/clients/apple/) · [Import na tvOS](https://sing-box.sagernet.org/en/docs/clients/apple/features/) · [Ekran wyboru urządzenia](https://github.com/SagerNet/sing-box-for-apple/blob/dev/ApplicationLibrary/Views/Profile/ImportProfileView.swift)

### Inne darmowe aplikacje

Od wersji [tvOS 17](https://developer.apple.com/documentation/tvos-release-notes/tvos-17-release-notes) Apple TV HD i Apple TV 4K obsługują natywne aplikacje VPN. Możesz też wypróbować te darmowe aplikacje. Dostępność zależy od Twojego App Store:

- **Karing** ([App Store](https://apps.apple.com/app/id6472431552), deweloper Supernova Nebula LLC, tvOS 17.0 lub nowszy).
- **Happ - Proxy Utility for TV** ([App Store](https://apps.apple.com/app/id6748297274), deweloper Flyfrog LLC, tvOS 17.6 lub nowszy).

Kroki:

1. Otwórz App Store na Apple TV i zainstaluj **Karing** albo **Happ - Proxy Utility for TV**. Sprawdź nazwę dewelopera, aby nie zainstalować podobnej aplikacji.
2. Przygotuj link do [własnego serwera](i-have-a-key.pl.md) albo skopiuj link listy kraju ze [strony serwerów](https://proxyworkbench.com/servers.pl.html).
3. Na ekranie importu w aplikacji (z telefonu lub z adresu internetowego) dodaj swój link do Apple TV.
4. Uruchom połączenie i zaakceptuj prośbę systemu tvOS o VPN.

Darmowe serwery z otwartej listy należą do obcych osób, które widzą otwierane strony: nie loguj się przez nie do ważnych kont ani banku ([Czy to bezpieczne?](is-it-safe.pl.md)).

## 2. Brama domowa na Linuksie (bez aplikacji na Apple TV)

Działa na każdym modelu Apple TV, także starszym, bez zmieniania routera. Potrzebujesz stale włączonego komputera z Linuksem i uruchomionym Dockerem, podłączonego do routera kablem Ethernet. Najpierw sprawdź, [czy to rozwiązanie pasuje do Ciebie](home-gateway.pl.md#czy-to-rozwiązanie-jest-dla-mnie).

1. Uruchom kontener i wykonaj polecenie `steps` z instrukcji [VPN dla całego domu](home-gateway.pl.md#konfiguracja).
2. Na Apple TV otwórz **Ustawienia → Sieć** i wybierz połączenie **Wi-Fi** albo **Ethernet**.
3. Otwórz **Konfiguruj IP**, wybierz **Ręcznie** i wpisz adres IP urządzenia, maskę podsieci oraz router (adres kontenera) pokazane przez `steps`.
4. Otwórz **Konfiguruj DNS**, wybierz **Ręcznie** i wpisz adres kontenera.
5. Wyłącz IPv6 w ustawieniach routera, aby ruch nie omijał bramy działającej tylko po IPv4 ([sprawdź IPv6](home-gateway.pl.md#sprawdź-ipv6)).

Aby przywrócić na Apple TV zwykły internet, przestaw **Konfiguruj IP** i **Konfiguruj DNS** z powrotem na **Automatycznie**.

## Inne sposoby

- **Klonowanie całego ekranu przez AirPlay:** włącz VPN na Macu, iPhonie lub iPadzie i sklonuj cały ekran na Apple TV ([Apple AirPlay](https://support.apple.com/en-us/102661)). Przycisk AirPlay wewnątrz odtwarzacza wideo omija VPN, bo Apple TV samo pobiera film.
- **Kabel HDMI albo router:** podłącz komputer przez HDMI albo skonfiguruj [router z własnym serwerem](tv-console-router.pl.md#dla-zaawansowanych-router).

Domowe modele Apple TV nie mają menu ręcznego proxy w ustawieniach Wi-Fi; ręczne proxy w tvOS wymaga profili konfiguracyjnych MDM.

Coś nie działa? Zapytaj AI albo napisz do projektu na [Telegramie](https://t.me/david1799) lub [GitHubie](https://github.com/DavidVoitenko/proxy-workbench/discussions).
