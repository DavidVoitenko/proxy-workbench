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

Nie musisz ręcznie zmieniać proxy. Wpisz raz w swoim programie adres, login i hasło. Każde nowe połączenie przejdzie przez kolejne działające proxy, a aplikacja pominie te, które nie działają.

Najpierw [znajdź darmowe proxy](find-free-proxies.pl.md) albo [sprawdź własną listę](check-my-list.pl.md). Potrzebujesz co najmniej jednego działającego proxy.

**Potrzebny przycisk: Kopiuj**

## Co zrobić

1. Otwórz Proxy Workbench i wybierz po lewej **Brama**. Nie masz jeszcze aplikacji? [Pobierz ją](https://davidvoitenko.github.io/proxy-workbench/download.pl.html) i [bezpiecznie otwórz](../program/download-warnings.md#if-your-system-warns-about-a-download). U góry zobaczysz **Włączona**, a pod spodem adres, zwykle `127.0.0.1:8899`.
2. Widzisz **Wyłączona**? Włącz przełącznik obok.
3. Naciśnij **Kopiuj** obok adresu.
4. Otwórz ustawienia proxy swojego programu i wybierz typ **SOCKS5** lub **HTTP**.
5. Wpisz adres `127.0.0.1` i port `8899` albo wartości pokazywane przez aplikację. Skopiuj też login i hasło z tej samej strony: bez nich adres nie zadziała. Program ma jedno pole na wszystko? Wklej do niego tekst skopiowany w kroku 3: login i hasło już w nim są.
6. W tym programie otwórz dowolną stronę pokazującą Twój adres IP. Powinien być inny niż Twój własny.

![Strona z adresem dla programów](../assets/screenshots/open/gateway.webp)

Nie zamykaj Proxy Workbench, gdy korzysta z niego Twój program. Możesz zamknąć stronę aplikacji w przeglądarce. Z adresu można korzystać tylko na tym komputerze. Hasło nie zmienia się po ponownym uruchomieniu, więc wpisujesz je tylko raz. Ktoś je poznał? Naciśnij obok **Nowe hasło**, a potem wpisz nowe hasło w swoim programie.

**Warto wiedzieć.** Darmowe proxy prowadzą nieznane osoby. Nie ustawiaj tego adresu w przeglądarce, której używasz na co dzień, i nigdy nie otwieraj przez nie poczty ani strony banku.

## Gdy potrzebujesz więcej

- **Innego adresu po błędzie, co kilka minut albo od razu na żądanie.** Zobacz [Automatyczna zmiana wyjścia](../gateway/exit-rotation.md).
- **Tego samego adresu przez pewien czas.** Wpisz nazwę sesji jako login. Zobacz [podręcznik](../program/manual.en.md#gateway) (po angielsku).
- **Osobnego portu dla każdego kraju lub zadania.** Zobacz [Porty grupowe](../gateway/group-ports.md) (po angielsku).
- **Własnych i płatnych proxy.** Dodaj je w sekcji [Moje proxy](../proxies/personal.md) (po angielsku) i włącz [w tych samych ustawieniach](../gateway/exit-rotation.md).

## Jeśli się nie udało

- **„Proxy w puli” pokazuje 0.** Tę informację znajdziesz w **Więcej ustawień**. W tej chwili nie działa żadne proxy. Wyszukaj je albo sprawdź ponownie.
- **Nazwy po lewej stronie są inne.** Masz włączony **Tryb zaawansowany**. Naciśnij go u góry, aby wrócić do widoku prostego opisanego na tej stronie.
- **Program w ogóle nie może się połączyć.** Porównaj adres i port z tymi w aplikacji. Spróbuj drugiego typu: HTTP albo SOCKS5.
- **Jedne strony się otwierają, a inne nie.** Proxy otwierające jedną stronę może być zablokowane na innej. Sprawdź proxy na potrzebnej Ci stronie.
- **Twój program to skrypt.** Zobacz gotowe przykłady dla [kilku języków](../automation/clients-other-languages.md) (po angielsku) albo [podłącz go do API](api-mcp-n8n.pl.md).
- **Chcesz wrócić do poprzednich ustawień.** Wyłącz proxy w ustawieniach swojego programu.

Nie udało się? Zapytaj AI albo napisz do [pomocy projektu](https://github.com/DavidVoitenko/proxy-workbench/discussions).
