---
layout: guide
lang: pl
title: "Co wybrać: proxy, VPN, Tor czy DNS"
description: "Czym jest VPN, co widzi Twój dostawca internetu i co każdy sposób ukrywa przed dostawcą, stroną oraz właścicielem serwera."
entrance: open
order: 4.5
---

# Co wybrać: proxy, VPN, Tor czy DNS

[English](vpn-proxy-tor-dns.md)

## Czym jest VPN i co widzi dostawca internetu

VPN to zaszyfrowana droga z Twojego urządzenia do innego komputera, czyli serwera. Strony otwierają się właśnie stamtąd. Twój dostawca internetu widzi, że łączysz się z serwerem, kiedy i ile danych przesyłasz, ale nie widzi, jakie strony otwierasz. Widzi to natomiast właściciel serwera. VPN nie czyni Cię więc niewidzialnym: przenosi zaufanie z dostawcy internetu na właściciela serwera.

<!-- who-sees -->

## Co jest ukryte przed kim

| Sposób | Przed dostawcą: jakie strony otwierasz | Przed stroną: Twój adres | Przed właścicielem serwera |
| --- | --- | --- | --- |
| Proxy | Zwykle nieukryte | Ukryty w programie, który go używa | Widzi Twój adres i strony |
| VPN | Ukryte | Ukryty | Widzi Twój adres i strony |
| Tor | Ukryte | Ukryty | Żaden pojedynczy właściciel nie widzi obu naraz |
| Szyfrowany DNS | Tylko same zapytania: dostawca często nadal rozpoznaje stronę | Nieukryty | Usługa DNS widzi Twój adres i nazwy, o które pytasz |

**Proxy.** To pośrednik dla jednego programu, na przykład przeglądarki. Większość darmowych proxy nie szyfruje ruchu, więc dostawca widzi również otwierane strony.

**VPN.** Kieruje przeglądarkę albo cały komputer przez serwer. Połączenia głosowe w przeglądarce i część programów mogą go omijać, jeśli nie włączysz opcji dla [całego komputera](whole-computer.pl.md).

**Tor.** Przekazuje połączenie przez kilka serwerów różnych osób. Jest wolny. Dostawca może widzieć, że korzystasz z Tora, a wiele stron podchodzi do jego adresów podejrzliwie. Ostatni serwer widzi stronę, ale nie zna Twojego adresu. [Tor w aplikacji](../vpn/tor-and-warp.md).

**Szyfrowany DNS.** Ukrywa tylko pytanie „jaki jest adres tej strony” i chroni przed jego podmianą. Pomaga przy prostych blokadach, ale nie jest to VPN.

Przy każdym sposobie strona Cię poznaje, gdy się zalogujesz. Przy `https://` właściciel serwera widzi nazwę strony, nie to, co czytasz i wpisujesz. Darmowe serwery należą do nieznajomych: nie otwieraj przez nie banku i nie wpisuj haseł. Więcej: [Czy to bezpieczne?](is-it-safe.pl.md)

Coś nie działa? Zapytaj AI albo napisz do projektu na [Telegramie](https://t.me/david1799) lub [GitHubie](https://github.com/DavidVoitenko/proxy-workbench/discussions).
