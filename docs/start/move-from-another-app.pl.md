---
layout: guide
lang: pl
title: "Przejdź z innej aplikacji VPN"
description: "Przenieś zgodne linki serwerów, subskrypcje i wyjątki stron do Proxy Workbench."
entrance: both
order: 4.5
---

# Przejdź z innej aplikacji VPN

[English](move-from-another-app.md)

Przechodzisz do Proxy Workbench z innej aplikacji VPN lub proxy i chcesz przenieść swoje serwery oraz listy stron bez przerywania połączenia.

**Co się przenosi:** linki (`vless://`, `vmess://`, `ss://`, w tym Outline, `trojan://`, `hysteria2://`, `tuic://`, `anytls://`, `wireguard://`, `vpn://` z AmneziaVPN), subskrypcje `https://`, Clash/Mihomo YAML, sing-box JSON, Xray/V2Ray JSON, SIP008 JSON, WireGuard/AmneziaWG `.conf`, listy Base64 i `.pwopen`.

**Co się nie przenosi:** OpenVPN (`.ovpn`), IKEv2, SoftEther i zamknięte płatne aplikacje VPN z logowaniem wyłącznie przez e-mail i hasło. Jeśli dostawca udostępnia plik WireGuard `.conf` w panelu konta, możesz zaimportować ten plik.

1. W starej aplikacji (takiej jak Hiddify, v2rayN, Nekobox, Clash, Outline, WireGuard lub AmneziaVPN) skopiuj linki serwerów albo adres subskrypcji, lub wyeksportuj plik konfiguracji. Trzymaj klucze w tajemnicy.
2. Rozłącz się i zamknij starą aplikację VPN, aby obie aplikacje sobie nie przeszkadzały ([Jak wyłączyć lub usunąć dowolny VPN](turn-off-vpn.pl.md)).
3. Otwórz Proxy Workbench, przejdź do **Internet** i naciśnij **Mam własne proxy**.
4. Wklej linki lub subskrypcję `https://` albo naciśnij **Co jeszcze pasuje → Otwórz plik**, aby wczytać plik `.conf`, YAML lub JSON. Na Androidzie otwórz **Więcej → Mój własny serwer lub proxy**, a potem wklej, naciśnij **Zeskanuj kod QR** lub **Otwórz plik**.
5. Naciśnij **Sprawdź i połącz**. Jeśli miałeś wyjątki dla stron łączących się bezpośrednio (na przykład banku), dodaj je w **Wszystkie sposoby i ustawienia → Wybierz, które strony idą przez połączenie → Wszystkie oprócz** ([Wybierz, co przechodzi przez VPN](whole-computer.pl.md)).

## Jeśli się nie udało

- **Aplikacja nie rozpoznaje pliku.** Konfiguracje `.ovpn`, IKEv2 i SoftEther nie są obsługiwane przez nasz silnik. Sprawdź, czy dostawca oferuje eksport VLESS, Shadowsocks lub WireGuard.
- **Żaden serwer nie odpowiada.** Upewnij się, że stary VPN jest całkowicie wyłączony i że Twój klucz nie wygasł ([Podłącz własny serwer](i-have-a-key.pl.md)).
- **Przenosisz sam Proxy Workbench na inny komputer.** Użyj zamiast tego [Przenieś aplikację na nowy komputer](new-computer.pl.md).

Coś nie działa? Zapytaj AI albo napisz do projektu na [Telegramie](https://t.me/david1799) lub [GitHubie](https://github.com/DavidVoitenko/proxy-workbench/discussions).
