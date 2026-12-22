---
layout: guide
lang: pl
title: "Jeden adres dla mojego programu"
description: "Wpisz w swoim programie jeden adres, a aplikacja będzie zmieniać proxy, które za nim stoją."
entrance: proxies
order: 22
---

# Jeden adres dla mojego programu

[English](one-address.md)

Nie musisz ręcznie zmieniać proxy. Wpisz jeden adres w swoim programie i gotowe. Każde nowe połączenie przejdzie przez kolejne działające proxy, a aplikacja pominie te, które nie działają.

Najpierw [znajdź darmowe proxy](find-free-proxies.pl.md) albo [sprawdź własną listę](check-my-list.pl.md). Potrzebujesz co najmniej jednego działającego proxy.

**Potrzebny przycisk: Kopiuj adres**

## Co zrobić

1. Otwórz Proxy Workbench i wybierz po lewej **Gateway rotacyjny**. Nie masz jeszcze aplikacji? [Pobierz ją](https://davidvoitenko.github.io/proxy-workbench/download.pl.html) i [bezpiecznie otwórz](../download-warnings.md#if-your-system-warns-about-a-download). U góry zobaczysz napis **Online** i adres, zwykle `127.0.0.1:8899`.
2. Widzisz napis **Offline**? Naciśnij **Uruchom proxy obrotowy**.
3. Naciśnij **Kopiuj adres**.
4. Otwórz ustawienia proxy swojego programu i wybierz typ **SOCKS5** lub **HTTP**.
5. Wpisz adres `127.0.0.1` i port `8899` albo wartości pokazywane przez aplikację. Jeśli program poprosi o login i hasło, skopiuj je z tej samej strony.
6. W tym programie otwórz dowolną stronę pokazującą Twój adres IP. Powinien być inny niż Twój własny.

![Strona Rotująca brama przed uruchomieniem, z przyciskiem Uruchom rotujące proxy](../assets/screenshots/gateway-dark.png)

Nie zamykaj Proxy Workbench, gdy korzysta z niego Twój program. Możesz zamknąć stronę aplikacji w przeglądarce. Z adresu można korzystać tylko na tym komputerze.

**Warto wiedzieć.** Darmowe proxy prowadzą nieznane osoby. Nie ustawiaj tego adresu w przeglądarce, której używasz na co dzień, i nigdy nie otwieraj przez nie poczty ani strony banku.

## Gdy potrzebujesz więcej

- **Innego adresu po odmowie strony albo co kilka minut.** Zobacz [Automatyczna zmiana wyjścia](../exit-rotation.md).
- **Tego samego adresu przez pewien czas.** Wpisz nazwę sesji jako login. Zobacz [podręcznik](../manual.en.md#gateway) (po angielsku).
- **Osobnego portu dla każdego kraju lub zadania.** Zobacz [Porty grupowe](../group-ports.md) (po angielsku).
- **Własnych i płatnych proxy.** Dodaj je w sekcji [Moje proxy](../personal.md) (po angielsku) i włącz [w tych samych ustawieniach](../exit-rotation.md).

## Jeśli się nie udało

- **„Proxy w puli” pokazuje 0.** W tej chwili nie działa żadne proxy. Wyszukaj je albo sprawdź ponownie.
- **Program w ogóle nie może się połączyć.** Porównaj adres i port z tymi w aplikacji. Spróbuj drugiego typu: HTTP albo SOCKS5.
- **Jedne strony się otwierają, a inne nie.** Proxy otwierające jedną stronę może być zablokowane na innej. Sprawdź proxy na potrzebnej Ci stronie.
- **Twój program to skrypt.** Zobacz gotowe przykłady dla [kilku języków](../clients-other-languages.md) (po angielsku) albo [podłącz go do API](api-mcp-n8n.pl.md).
- **Chcesz wrócić do poprzednich ustawień.** Wyłącz proxy w ustawieniach swojego programu.
