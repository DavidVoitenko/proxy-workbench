---
layout: guide
lang: pl
title: "Jeden adres dla mojego programu"
description: "Wpisz w swoim programie jeden adres, a aplikacja będzie zmieniać proxy, które za nim stoją."
entrance: proxies
order: 14
---

# Jeden adres dla mojego programu

[English](one-address.md)

Nie musisz zmieniać proxy ręcznie. Wpisz w swoim programie jeden adres, tylko raz. Każde nowe połączenie idzie przez następne działające proxy, a te, które zawodzą, aplikacja pomija.

Najpierw [znajdź darmowe proxy](find-free-proxies.pl.md) albo [sprawdź własną listę](check-my-list.pl.md): aplikacja potrzebuje co najmniej jednego działającego.

> **Nie ustawiaj tego adresu w przeglądarce, której używasz na co dzień.** Darmowe proxy prowadzą obcy ludzie. Nigdy nie wchodź przez nie na swoją pocztę ani na strony banku i urzędów.

**Potrzebny przycisk: Kopiuj adres**

## Co zrobić

1. Otwórz Proxy Workbench i wybierz po lewej **Gateway rotacyjny**. U góry zobaczysz napis **Online** i adres, zwykle `127.0.0.1:8899`.
2. Jest tam napis **Offline**? Kliknij **Uruchom proxy obrotowy**.
3. Kliknij **Kopiuj adres**.
4. Otwórz ustawienia proxy swojego programu. Wybierz typ **SOCKS5** lub **HTTP**. Jako adres wpisz `127.0.0.1`, a jako port `8899` albo to, co pokazuje aplikacja.
5. W tym programie otwórz dowolną stronę, która pokazuje adres IP. Nie powinien to być Twój własny adres.

![Sekcja „Gateway rotacyjny” przed uruchomieniem, z przyciskiem „Uruchom proxy obrotowy”](../assets/screenshots/gateway-dark.png)

Proxy Workbench musi działać tak długo, jak długo działa Twój program. Jego stronę w przeglądarce możesz zamknąć. Adres jest dostępny tylko dla tego komputera.

## Jeśli się nie udało

- **„Proxy w puli” pokazuje 0.** W tej chwili nie działa żadne proxy. Wyszukaj lub sprawdź ponownie.
- **Program w ogóle nie może się połączyć.** Porównaj adres i port z tymi w aplikacji. Spróbuj drugiego typu, HTTP lub SOCKS5.
- **Jedne strony się otwierają, a inne nie.** Proxy, które otwiera jedną stronę, na innej może być zablokowane. Sprawdź proxy na tej stronie, której potrzebujesz.
- **Twój program to skrypt.** Zobacz gotowe przykłady dla [kilku języków](../clients-other-languages.md) (po angielsku) albo [podłącz go do API](api-mcp-n8n.pl.md).
- **Chcesz wrócić do poprzedniego stanu.** Wyłącz proxy w ustawieniach swojego programu.

Nie udało się? Zapytaj AI albo napisz do [pomocy projektu](https://github.com/DavidVoitenko/proxy-workbench/discussions).
