---
layout: guide
lang: pl
title: "VPN Gate i darmowe serwery publiczne"
description: "Proxy Workbench nie zawiera serwerów VPN Gate. Zobacz, jak zamiast tego połączyć się z naszą własną listą darmowych serwerów."
entrance: open
order: 42
---

# VPN Gate i darmowe serwery publiczne

[English](vpn-gate.md)

Szukasz darmowych serwerów wolontariuszy takich jak [VPN Gate](https://www.vpngate.net/) (projekt Uniwersytetu Tsukuba) albo próbujesz otworzyć plik `.ovpn` z VPN Gate w Proxy Workbench.

Proxy Workbench **nie** zawiera serwerów VPN Gate i nie otwiera profili `.ovpn`, SoftEther, L2TP/IPsec ani MS-SSTP. Zamiast tego korzysta z własnego katalogu darmowych serwerów publicznych (VLESS, VMess, Shadowsocks, Trojan, Hysteria2 i innych), odświeżanego co 3 godziny na [stronie z aktywnymi serwerami](https://proxyworkbench.com/servers.pl.html).

1. Otwórz Proxy Workbench, przejdź do **Internet** i naciśnij **Połącz**. Jednorazowo zezwól na darmowe serwery przyciskiem **Rozumiem, połącz**.
2. Potrzebujesz Japonii lub innego kraju? Naciśnij **Kraj** (na Androidzie: **Kraje**), wpisz nazwę kraju lub `JP` i wybierz go ([Wybierz kraj](choose-country.pl.md)).
3. Aby sprawdzić, które kraje odpowiadają teraz, zajrzyj na [stronę serwerów](https://proxyworkbench.com/servers.pl.html).
4. Jeśli potrzebujesz konkretnie przekaźników SoftEther, OpenVPN lub L2TP/IPsec z VPN Gate, pobierz je bezpośrednio z [vpngate.net](https://www.vpngate.net/) i użyj klienta obsługującego te protokoły.

Zarówno przekaźniki wolontariuszy VPN Gate, jak i nasze darmowe serwery publiczne prowadzą obce osoby, które mogą widzieć, jakie strony otwierasz. Nigdy nie używaj ich do haseł ani bankowości internetowej ([Czy to jest bezpieczne?](is-it-safe.pl.md)).

## Jeśli się nie udało

- **Plik `.ovpn` jest odrzucany.** Proxy Workbench nie obsługuje OpenVPN ani SoftEther. Skorzystaj z naszych wbudowanych darmowych serwerów albo otwórz pliki VPN Gate w zalecanym dla nich kliencie.
- **Brak działającego serwera w wybranym kraju.** Naciśnij **Szukaj dalej** (na Androidzie: **Szukaj dalej**) albo wybierz sąsiedni kraj, który teraz odpowiada.
- **Potrzebujesz stabilnego serwera każdego dnia.** Darmowe serwery publiczne pojawiają się i znikają, więc rozważ [własny serwer](own-server.pl.md).

Coś nie działa? Zapytaj AI albo napisz do projektu na [Telegramie](https://t.me/david1799) lub [GitHubie](https://github.com/DavidVoitenko/proxy-workbench/discussions).
