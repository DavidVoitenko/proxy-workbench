---
layout: guide
lang: pl
title: "Szyfrowany DNS w jednym pliku i proxy Wi-Fi w jednej linii"
description: "Co Proxy Workbench już oferuje dla iPhone’a bez aplikacji: profil szyfrowanego DNS i automatyczne proxy Wi-Fi w jednej linii."
entrance: open
order: 14.6
---

# Szyfrowany DNS w jednym pliku i proxy Wi-Fi w jednej linii

[English](iphone-dns-proxy.md)

Obie opcje są już w Proxy Workbench i działają przez komputer w tej samej sieci Wi-Fi: profil szyfrowanego DNS uruchamia się z terminala, a proxy Wi-Fi w jednej linii jest dostępne wprost w aplikacji na komputerze. Poza domowym Wi-Fi żadna z nich nie zastępuje pełnego VPN-a.

## Szyfrowany DNS w jednym pliku (iOS 14 i nowszy)

Plik `.mobileconfig` szyfruje zapytania DNS przez Cloudflare (`cloudflare`), Google (`google`), Quad9 (`quad9`) lub AdGuard (`adguard`). To nie jest VPN: ukrywa tylko zapytania DNS przed prostymi blokadami i nie zmienia Twojego adresu IP ([Proxy, VPN, Tor lub DNS](vpn-proxy-tor-dns.pl.md)).

1. W terminalu na komputerze uruchom:

   ```sh
   proxy-workbench unblock share --dns cloudflare
   ```

   Możesz zamienić `cloudflare` na `google`, `quad9` lub `adguard`.
2. Zeskanuj kod QR aparatem iPhone’a w tej samej sieci Wi-Fi i otwórz stronę w **Safari** (inne przeglądarki nie zainstalują profilu). Ostrzeżenie o certyfikacie Twojego komputera jest normalne: kontynuuj tylko, jeśli adres się zgadza.
3. Naciśnij **Pobierz ustawienie** i **Zezwól**.
4. W ciągu 8 minut otwórz **Ustawienia → Pobrano profil** i naciśnij **Zainstaluj** ([Apple](https://support.apple.com/102400)).

Aby później usunąć profil, otwórz **Ustawienia → Ogólne → VPN i zarządzanie urządzeniami** i naciśnij **Usuń profil** ([Apple](https://support.apple.com/guide/personal-safety/ips327569a75/web)). Na razie nie ma przycisku w aplikacji ani bezpośredniego pliku `.mobileconfig` na stronie: działa to tylko z terminala. Więcej szczegółów: [Connect phones from the computer](../phone/phones-from-the-computer.md#encrypt-dns-requests-on-my-iphone).

## Proxy w jednej linii w Wi-Fi

Ten sposób kieruje Safari i większość aplikacji na iPhonie przez połączenie Proxy Workbench na komputerze bez instalowania aplikacji na iPhonie ([Apple](https://support.apple.com/guide/iphone/iphd1cf4268/ios)).

1. Na komputerze otwórz **Internet**, naciśnij **Połącz** i poczekaj na komunikat **Połączono**.
2. Naciśnij **Wszystkie sposoby i ustawienia → Połącz telefon, telewizor, konsolę lub router → iPhone → Bez aplikacji, przez to Wi-Fi**. (W terminalu: `proxy-workbench unblock share --wifi`.)
3. Zeskanuj kod QR na iPhonie i naciśnij **Skopiuj adres**.
4. Otwórz **Ustawienia → Wi-Fi**, naciśnij „i” obok swojej sieci, na dole otwórz **Konfiguruj proxy**, wybierz **Automatycznie**, wklej adres w polu **URL** i naciśnij **Zapisz**.
5. Wróć na stronę na telefonie i naciśnij **Sprawdź**.

**Ograniczenia:** działa tylko wtedy, gdy komputer jest włączony w tej samej sieci Wi-Fi (nie ma zdalnego proxy w jednej linii bez komputera w pobliżu). Rozmowy, gry, poczta i niektóre komunikatory omijają komputer. Gdy skończysz, ustaw **Konfiguruj proxy** z powrotem na **Wyłączona**, inaczej strony przestaną się otwierać, gdy komputer będzie wyłączony. Więcej szczegółów: [Połącz iPhone’a: trzy sposoby](phone-iphone.pl.md#2-bez-aplikacji-przez-tę-sieć-wi-fi).

Jeśli komputer korzysta z darmowych serwerów, prowadzą je nieznajomi i widzą, jakie strony otwierasz. Nie wpisuj przez nie haseł ani nie loguj się do banku.

Coś nie działa? Zapytaj AI albo napisz do projektu na [Telegramie](https://t.me/david1799) lub [GitHubie](https://github.com/DavidVoitenko/proxy-workbench/discussions).
