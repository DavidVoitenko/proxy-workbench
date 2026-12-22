---
layout: guide
lang: pl
title: "Otwórz zablokowane strony jednym przyciskiem"
description: "Naciśnij Połącz. Aplikacja sama znajdzie działający sposób, bezpłatnie i bez konta."
entrance: open
order: 1
---

# Otwórz zablokowane strony jednym przyciskiem

[English](connect.md)

To darmowy VPN na komputer. Naciśnij jeden przycisk, a aplikacja sama poszuka działającego sposobu. Nie potrzebujesz konta ani niczego konfigurować.

**Potrzebny przycisk: Połącz**

## Co zrobić

1. Otwórz Proxy Workbench i po lewej wybierz **Otwarty internet**. Nie masz jeszcze aplikacji? [Pobierz ją](https://davidvoitenko.github.io/proxy-workbench/download.pl.html) i [bezpiecznie otwórz](../download-warnings.md#if-your-system-warns-about-a-download). Zobaczysz duży okrągły przycisk.
2. Naciśnij **Połącz**. Za pierwszym razem aplikacja zapyta o bezpłatne serwery.
3. Naciśnij **Rozumiem, połącz**. Wolisz z nich nie korzystać? Naciśnij **Tylko bez cudzych serwerów**. Aplikacja będzie wtedy miała mniej sposobów do wypróbowania.
4. Poczekaj, zwykle krócej niż minutę. Zobaczysz komunikat **Szukanie serwera** i kolejne etapy wyszukiwania. Za pierwszym razem aplikacja pobierze też brakujący własny składnik, około 20 MB.
5. Gdy zobaczysz **Połączono**, otwórz stronę, która wcześniej się nie otwierała.
6. Gdy skończysz, naciśnij **Rozłącz**.

![Aplikacja jest połączona: duży okrągły przycisk, kraj i prędkość](../assets/screenshots/open/connected.webp)

**Warto wiedzieć.** Darmowe serwery należą do nieznajomych. Ich właściciel widzi, jakie strony otwierasz. Możesz przeglądać strony i oglądać filmy, ale haseł i banku lepiej przez nie nie używać.

## Jeśli się nie udało

- **„Jeszcze nie”.** Internet działa, ale ta sieć zablokowała wszystkie sposoby znalezione przez aplikację. Naciśnij **Spróbuj ponownie**.
- **Nie pomogło.** Połącz się z inną siecią Wi-Fi albo z hotspotem telefonu i naciśnij **Połącz**.
- **Nic nie pomaga.** Naciśnij **Poproś kogoś bliskiego o udostępnienie internetu**. Osoba, u której strony się otwierają, może [udostępnić Ci internet](help-relatives.pl.md).
- **Nie można pobrać brakującego składnika.** Naciśnij przycisk ponownie. Pobieranie będzie kontynuowane od miejsca, w którym się zatrzymało.
- **Jedna strona nadal się nie otwiera.** Naciśnij **Dlaczego ta strona się nie otwiera?** i [wpisz jej adres](site-does-not-open.pl.md).
- **Jeden program nie korzysta z VPN.** Włącz [**Cały komputer**](whole-computer.pl.md).
- **Bank nie działa.** Na czas korzystania z niego naciśnij **Rozłącz** albo [pozwól bankowi omijać VPN](whole-computer.pl.md#tylko-niektóre-strony).
- **Po awarii zniknął internet.** Uruchom aplikację ponownie. [Dowiedz się więcej](it-does-not-work.pl.md#internet-całkiem-zniknął).

## Co jeszcze możesz zrobić

- **Wybrać kraj.** Naciśnij **Kraj**. Na początku wybrany jest **Najszybszy**.
- **Nie robić nic, gdy serwer przestanie działać.** Aplikacja sama przejdzie do następnego.
- **Zamknąć stronę.** Połączenie pozostanie aktywne. Zobaczysz je w menu obok zegara. Tam możesz też się rozłączyć.
- **Uruchomić komputer ponownie.** Jeśli połączenie było aktywne, aplikacja połączy się ponownie po uruchomieniu.
- **Wskazać strony, które muszą się otwierać.** Naciśnij **Wszystkie sposoby i ustawienia**, a potem **Wybierz strony, które mają się otwierać**. Aplikacja połączy się tylko przez serwer, który otwiera wszystkie wskazane strony. Możesz podać ich najwyżej osiem.
- **Zawsze ukrywać swój adres.** Niektóre sposoby otwierają stronę bez serwera. Wtedy strona widzi Twój adres. Zaznacz **Zawsze ukrywaj mój adres**, a aplikacja pominie te sposoby.
- **Użyć Tora.** Zainstaluj Tor Browser z [torproject.org](https://www.torproject.org/). W sekcji **Wszystkie sposoby i ustawienia** otwórz **Tor** i naciśnij **Włącz**, a potem **Połącz**. Tor działa wolno. Dostawca internetu może widzieć, że z niego korzystasz, ale nie zobaczy, jakie strony otwierasz.
- **Użyć Cloudflare WARP.** Znajdziesz go również w sekcji **Wszystkie sposoby i ustawienia**. Jest bezpłatny, ale trzeba zaakceptować warunki Cloudflare.
