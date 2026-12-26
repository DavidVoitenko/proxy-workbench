---
layout: guide
lang: pl
title: "Wbudowany VPN na iPhonie: co potrafi, a czego nie"
description: "Dlaczego ustawienia iPhone’a obsługują własny serwer IKEv2, ale nie VLESS, WireGuard ani otwarte listy serwerów."
entrance: open
order: 14.8
---

# Wbudowany VPN na iPhonie: co potrafi, a czego nie

[English](iphone-built-in-vpn.md)

Chcesz mieć VPN na iPhonie tylko przez wbudowaną sekcję **Ustawienia → VPN** lub profil `.mobileconfig`, bez instalowania żadnej aplikacji z App Store.

- **Co potrafi:** łączyć się z **własnym serwerem IKEv2** (na przykład strongSwan) dodanym ręcznie lub przez profil `.mobileconfig`, z nowoczesnym szyfrowaniem (takim jak AES-256-GCM i SHA2-256), nazwą użytkownika i hasłem (EAP), certyfikatem lub wspólnym kluczem, MOBIKE i regułami łączenia na żądanie. iPhone przyjmuje też profil `.mobileconfig` do szyfrowanego DNS (`proxy-workbench unblock share --dns`), choć sam DNS nie jest VPN-em.
- **Czego nie potrafi:** wbudowany klient Apple nie obsługuje `VLESS`, `VMess`, `Trojan`, `Shadowsocks`, `Hysteria 2`, `TUIC` ani `WireGuard`. Otwarte listy serwerów nie mogą łączyć się przez wbudowane ustawienia VPN. Konfiguracja własnego serwera w Proxy Workbench instaluje Mihomo, a nie IKEv2, więc aplikacja nie tworzy gotowego profilu VPN `.mobileconfig`. IKEv2 nie maskuje też ruchu i łatwo jest blokowany w sieciach filtrujących protokoły VPN.

1. Jeśli masz już własny serwer IKEv2, otwórz **Ustawienia → Ogólne → VPN i zarządzanie urządzeniem → VPN → Dodaj konfigurację VPN**, wybierz **IKEv2**, wpisz **Server**, **Remote ID**, **Local ID** oraz login lub certyfikat, a potem włącz połączenie.
2. Jeśli Twój serwer IKEv2 daje plik `.mobileconfig`, otwórz go w **Safari** (inne przeglądarki tylko zapisują plik), naciśnij **Zezwól**, a w ciągu 8 minut otwórz **Ustawienia → Pobrano profil → Zainstaluj** ([Apple](https://support.apple.com/102400)).
3. Aby używać naszej otwartej listy serwerów albo klucza VLESS, Trojan, Shadowsocks lub WireGuard na iPhonie bez komputera, zainstaluj jedną darmową aplikację z App Store: zobacz [Twój iPhone: jeden dopasowany sposób](iphone.pl.md) oraz [Pięć darmowych aplikacji na iPhone’a](iphone-apps.pl.md).
4. Jeśli nie możesz instalować aplikacji, a masz komputer w tej samej sieci Wi-Fi, użyj jednoliniowego proxy Wi-Fi lub profilu szyfrowanego DNS: zobacz [Szyfrowany DNS i proxy Wi-Fi](iphone-dns-proxy.pl.md).

## Jeśli się nie udało

- **Wbudowany IKEv2 stoi na łączeniu lub zrywa.** Sieć może blokować IKEv2 (UDP 500/4500) albo serwer używa starszych szyfrów wycofanych w nowszych wersjach iOS. Przejdź na protokół z maskowaniem w [Hiddify lub Karing](iphone.pl.md).
- **Pobrany plik `.mobileconfig` zniknął.** Zainstaluj go w ciągu 8 minut w **Ustawienia → Pobrano profil**. Stare profile usuniesz w **Ustawienia → Ogólne → VPN i zarządzanie urządzeniem**.
- **Nie wiesz, która opcja pasuje do Twojego iPhone’a.** Odpowiedz na trzy krótkie pytania w [Twój iPhone: jeden dopasowany sposób](iphone.pl.md).

Coś nie działa? Zapytaj AI albo napisz do projektu na [Telegramie](https://t.me/david1799) lub [GitHubie](https://github.com/DavidVoitenko/proxy-workbench/discussions).
