---
layout: guide
lang: pl
title: "Starszy iPhone: którą darmową aplikację zainstalować na Twojej wersji iOS"
description: "Tabela darmowych aplikacji z App Store według wersji iOS i co zrobić na iPhonie z iOS 12, 13 lub 14."
entrance: open
order: 14.2
---

# Starszy iPhone: którą darmową aplikację zainstalować na Twojej wersji iOS

[English](iphone-old.md)

Sprawdź swoją wersję iOS w **Ustawienia → Ogólne → To urządzenie** ([Apple](https://support.apple.com/109065)). Na iOS 15 i nowszych wszystkie pięć głównych darmowych aplikacji z App Store instaluje się bezpośrednio. Na iOS 12–14 użyj [Fair VPN](https://apps.apple.com/app/id1533873488), [OneClick](https://apps.apple.com/app/id1545555197) albo połącz się przez komputer w domowej sieci Wi-Fi bez aplikacji na iPhonie.

| Wersja iOS | Darmowa aplikacja (deweloper) | Warto wiedzieć |
| --- | --- | --- |
| iOS 15.5 lub nowsza | [Hiddify Proxy & VPN](https://apps.apple.com/app/id6596777532) (Holistic Resilience) i każda aplikacja dla iOS 15.0 | [Strona serwerów](https://proxyworkbench.com/servers.pl.html) ma przycisk **Hiddify** do dodawania jednym stuknięciem |
| iOS 15.0 lub nowsza | [Karing](https://apps.apple.com/app/id6472431552) (SUPERNOVA NEBULA LLC), [Happ - Proxy Utility](https://apps.apple.com/app/id6504287215) (Flyfrog LLC), [Streisand](https://apps.apple.com/app/id6450534064) (ARCADIA ODYSSEY INC.), [V2Box - V2ray Client](https://apps.apple.com/app/id6446814690) (techlaim) | Wklej link subskrypcji ze [strony serwerów](https://proxyworkbench.com/servers.pl.html); zobacz [tabelę pięciu aplikacji](iphone-apps.pl.md) |
| iOS 14.0–14.8 | [OneClick](https://apps.apple.com/app/id1545555197) (WE MUM PTY LTD), [Fair VPN](https://apps.apple.com/app/id1533873488) (UltraReach Internet Corp.) | OneClick obsługuje Shadowsocks, Trojan i VMess; działa też nasz [profil szyfrowanego DNS](iphone-dns-proxy.pl.md) ([Apple](https://support.apple.com/102400)) |
| iOS 13.0–13.7 | [Fair VPN](https://apps.apple.com/app/id1533873488) (UltraReach Internet Corp.), [1.1.1.1](https://apps.apple.com/app/id1423538627) (Cloudflare Inc.) | 1.1.1.1 daje szyfrowany DNS i WARP, choć w sieciach z blokadami może być blokowany |
| iOS 12.0–12.5 | [Fair VPN](https://apps.apple.com/app/id1533873488) (UltraReach Internet Corp.) | Obsługuje VLESS, VMess, Trojan i Shadowsocks |

Minimalne wersje iOS i to, że aplikacje są darmowe, sprawdzono w App Store (`itunes.apple.com/lookup`).

## Co zrobić na iOS 12–14

1. Zainstaluj [Fair VPN](https://apps.apple.com/app/id1533873488) (iOS 12+) albo [OneClick](https://apps.apple.com/app/id1545555197) (iOS 14+). Dostępność aplikacji zależy od kraju Twojego konta Apple.
2. Otwórz [stronę serwerów](https://proxyworkbench.com/servers.pl.html) i skopiuj link dowolnego kraju oprócz swojego albo wklej własny klucz serwera. Starsze aplikacje mogą pomijać nowsze protokoły (takie jak REALITY czy Hysteria2), więc wybieraj zwykłe wpisy VLESS, VMess, Trojan lub Shadowsocks albo własny serwer.
3. Jeśli żadna aplikacja nie instaluje się na iPhonie, użyj opcji **Bez aplikacji, przez to Wi-Fi** z komputera ([instrukcja](phone-iphone.pl.md#2-bez-aplikacji-przez-tę-sieć-wi-fi)) albo [bramy domowej](home-gateway.pl.md) na Linuksie. Oba sposoby działają na każdej wersji iOS z Wi-Fi.

Te aplikacje tworzą inne osoby i nasz projekt nie ma nad nimi kontroli. Sprawdź nazwę dewelopera w App Store, aby nie zainstalować płatnego odpowiednika.

Darmowe serwery prowadzą nieznajomi i widzą, jakie strony otwierasz. Nie wpisuj przez nie haseł ani nie loguj się do banku.

Coś nie działa? Zapytaj AI albo napisz do projektu na [Telegramie](https://t.me/david1799) lub [GitHubie](https://github.com/DavidVoitenko/proxy-workbench/discussions).
