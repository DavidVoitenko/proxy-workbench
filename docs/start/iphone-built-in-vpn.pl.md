---
layout: guide
lang: pl
title: "Wbudowany VPN na iPhonie: co potrafi, a czego nie"
description: "Dlaczego ustawienia iPhone’a obsługują własny serwer IKEv2, ale nie VLESS, WireGuard ani otwarte listy serwerów."
entrance: open
order: 14.9
---

# Wbudowany VPN na iPhonie: co potrafi, a czego nie

[English](iphone-built-in-vpn.md)

Chcesz mieć VPN na iPhonie tylko przez wbudowaną sekcję **Ustawienia → VPN** lub profil `.mobileconfig`, bez instalowania żadnej aplikacji z App Store.

## VPN Gate

Serwery prowadzą obce osoby. Mogą widzieć adresy stron i zapisywać historię połączeń. L2TP/IPsec używa starszego szyfrowania i wspólnego, publicznie znanego klucza.

[Bez aplikacji i App Store](https://proxyworkbench.com/iphone.pl.html#builtin) · Pokaż ostatni test

Sprawdź datę. Lista nie odświeża się sama. Pobierz profil w Safari, otwórz go i stuknij Pozwól. W Ustawieniach otwórz pobrany profil. Nie ma podpisu. Przed instalacją sprawdź, czy zawiera tylko połączenia VPN Gate, bez certyfikatów i zarządzania urządzeniem.

W Ustawieniach wybierz Ogólne → VPN i urządzenia zarządzane → VPN, wybierz serwer i włącz VPN. Po zerwaniu połączenia ruch może ominąć VPN. Ręcznie wybierz inny serwer. Aby usunąć wszystkie wpisy, otwórz profil Proxy Workbench · VPN Gate i stuknij Usuń profil.

Na stronie [VPN Gate](https://www.vpngate.net/en/) wybierz serwer L2TP/IPsec i przeczytaj warunki operatora. Na liście VPN dodaj konfigurację L2TP, wpisz adres serwera i [dane logowania](https://www.vpngate.net/en/howto_l2tp.aspx). Zdecyduj, czy przesyłać cały ruch przez VPN, i zapisz ustawienia.

## IKEv2

[Własny serwer IKEv2 dla urządzeń Apple](iphone-own-server.pl.md)

**Telefon i inne urządzenia → iPhone i Apple TV → Wbudowany VPN**

Jeśli masz własny serwer, zalecamy wbudowany VPN. Po skonfigurowaniu ten komputer nie będzie potrzebny. Użyj profilu tylko z własnego serwera. Przed instalacją sprawdź adres i certyfikaty. Wybierz profil IKEv2 w formacie XML o rozmiarze do 256 KB.

**Pokaż kod QR** · Jedno pobranie w sieci domowej w ciągu 5 minut. Nie pokazuj kodu innym. Otwórz link z kodu w Safari w tej samej sieci. Jeśli pojawi się ostrzeżenie, porównaj adres i odcisk certyfikatu. Zezwól na pobranie. W ciągu 8 minut wybierz Ustawienia → Pobrano profil → Instaluj.

**Anuluj pobieranie** · [sing-box](iphone-auto-switch.pl.md)

- **Co potrafi:** łączyć się z **własnym serwerem IKEv2** (na przykład strongSwan) dodanym ręcznie lub przez profil `.mobileconfig`, z nowoczesnym szyfrowaniem (takim jak AES-256-GCM i SHA2-256), nazwą użytkownika i hasłem (EAP), certyfikatem lub wspólnym kluczem, MOBIKE i regułami łączenia na żądanie. iPhone przyjmuje też profil `.mobileconfig` do szyfrowanego DNS (`proxy-workbench unblock share --dns`), choć sam DNS nie jest VPN-em.
- **Czego nie potrafi:** wbudowany klient Apple nie obsługuje `VLESS`, `VMess`, `Trojan`, `Shadowsocks`, `Hysteria 2`, `TUIC` ani `WireGuard`.

1. Jeśli masz już własny serwer IKEv2, otwórz **Ustawienia → Ogólne → VPN i zarządzanie urządzeniem → VPN → Dodaj konfigurację VPN**, wybierz **IKEv2**, wpisz **Server**, **Remote ID**, **Local ID** oraz login lub certyfikat, a potem włącz połączenie.
2. Jeśli Twój serwer IKEv2 daje plik `.mobileconfig`, otwórz go w **Safari** (inne przeglądarki tylko zapisują plik), naciśnij **Zezwól**, a w ciągu 8 minut otwórz **Ustawienia → Pobrano profil → Zainstaluj** ([Apple](https://support.apple.com/102400)).
3. Aby używać naszej otwartej listy serwerów albo klucza VLESS, Trojan, Shadowsocks lub WireGuard na iPhonie bez komputera, zainstaluj jedną darmową aplikację z App Store: zobacz [Twój iPhone: jeden dopasowany sposób](iphone.pl.md) oraz [Pięć darmowych aplikacji na iPhone’a](iphone-apps.pl.md).
4. Jeśli nie możesz instalować aplikacji, a masz komputer w tej samej sieci Wi-Fi, użyj jednoliniowego proxy Wi-Fi lub profilu szyfrowanego DNS: zobacz [Szyfrowany DNS i proxy Wi-Fi](iphone-dns-proxy.pl.md).

## Jeśli się nie udało

- **Wbudowany IKEv2 stoi na łączeniu lub zrywa.** Sieć może blokować IKEv2 (UDP 500/4500) albo serwer używa starszych szyfrów wycofanych w nowszych wersjach iOS. Przejdź na protokół z maskowaniem w [Hiddify lub Karing](iphone.pl.md).
- **Pobrany plik `.mobileconfig` zniknął.** Zainstaluj go w ciągu 8 minut w **Ustawienia → Pobrano profil**. Stare profile usuniesz w **Ustawienia → Ogólne → VPN i zarządzanie urządzeniem**.
- **Nie wiesz, która opcja pasuje do Twojego iPhone’a.** Odpowiedz na trzy krótkie pytania w [Twój iPhone: jeden dopasowany sposób](iphone.pl.md).

Coś nie działa? Zapytaj AI albo napisz do projektu na [Telegramie](https://t.me/david1799) lub [GitHubie](https://github.com/DavidVoitenko/proxy-workbench/discussions).
