---
layout: guide
lang: pl
title: "Działające darmowe proxy do Telegrama"
description: "Uruchom Telegrama przez lokalny mostek bez serwerów obcych osób, świeże darmowe proxy SOCKS5 sprawdzane co 3 godziny albo VPN jednym przyciskiem."
entrance: open
order: 7.5
---

# Działające darmowe proxy do Telegrama

[English](free-telegram-proxy.md)

W Proxy Workbench masz trzy sposoby: lokalny mostek na komputerze bez serwera innych osób, sprawdzone darmowe proxy SOCKS5 ze [strony serwerów](https://proxyworkbench.com/servers.pl.html#links-proxies) lub z aplikacji albo pełny VPN jednym przyciskiem.

**Potrzebny przycisk: Włącz dla Telegrama**

## 1. Lokalny mostek na komputerze (bez serwera obcych osób)

Najlepszy sposób na wiadomości na komputerze bez przesyłania ruchu przez nieznajomych:

1. Otwórz Proxy Workbench i wybierz **Internet**.
2. Otwórz **Wszystkie sposoby i ustawienia → Bezpłatne sposoby: bez serwera, przez Telegram → Telegram**.
3. Naciśnij **Włącz dla Telegrama**, potem **Otwórz w Telegramie**.
4. W Telegramie naciśnij **Połącz proxy** (`127.0.0.1`). Gdy piszesz, zostaw Proxy Workbench uruchomiony.

Pełne kroki i jak to później wyłączyć: [Przywróć działanie Telegrama](telegram.pl.md).

## 2. Sprawdzone darmowe proxy SOCKS5

- **Ze strony na żywo:** otwórz [servers.pl.html](https://proxyworkbench.com/servers.pl.html#links-proxies) i skopiuj `proxies/socks5.txt` (aktualizowane co 3 godziny przez sprawdzenia GitHuba; użyj linku **lustro**, jeśli GitHub się nie otwiera). Wklej adres w ustawieniach proxy Telegrama.
- **W programie na komputerze:** wybierz **Test → Więcej ustawień**, w polu **Do czego potrzebujesz proxy?** wybierz **Strona WWW Telegrama** i naciśnij **Szukaj**. Naciśnij **Kopiuj**, aby uzyskać listę działających adresów, albo włącz **Brama** (`127.0.0.1:8899`) i naciśnij **Otwórz w Telegram Desktop**. Zobacz [Znajdź darmowe proxy](find-free-proxies.pl.md) i [Jeden adres dla mojego programu](one-address.pl.md).
- **Na telefonie z Androidem:** w **Workbench VPN** otwórz **Więcej → Darmowe proxy → Znajdź proxy**, przefiltruj według **SOCKS5**, skopiuj adres i wklej go w ustawieniach proxy Telegrama.

## Szczerze o darmowych proxy do Telegrama

- **Rozmowy głosowe i wideo:** sprawdzanie opcji **Strona WWW Telegrama** testuje tylko publiczną stronę internetową, nie rozmowy. Większość darmowych proxy SOCKS5 i lokalna brama nie obsługują UDP. Do rozmów połącz się jednym przyciskiem i włącz [**Cały komputer**](whole-computer.pl.md) (albo użyj **Workbench VPN** na Androidzie z serwerem, który przepuszcza UDP).
- **Krótki czas działania:** darmowe proxy szybko przestają działać. Sprawdzaj je tuż przed użyciem.
- **Bezpieczeństwo:** darmowe proxy prowadzą nieznajomi. Proxy Workbench nigdy nie prosi o kod logowania ani hasło do Telegrama ([FAQ Telegrama](https://telegram.org/faq)). Telegram nadal sam szyfruje wiadomości.
- **Własne proxy:** jeśli masz własną listę SOCKS5 albo MTProto, zobacz [Transfer personal SOCKS5 and MTProto settings](../gateway/telegram-profile.md).

Coś nie działa? Zapytaj AI albo napisz do projektu na [Telegramie](https://t.me/david1799) lub [GitHubie](https://github.com/DavidVoitenko/proxy-workbench/discussions).
