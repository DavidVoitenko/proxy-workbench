---
layout: guide
lang: pl
title: "Darmowe proxy do Telegrama, które działa"
description: "Otwórz sprawdzone proxy SOCKS5 lub MTProto w Telegramie, użyj lokalnego mostka na komputerze lub połącz się z VPN."
entrance: open
order: 7.5
---

# Darmowe proxy do Telegrama, które działa

[English](free-telegram-proxy.md)

## Jak otworzyć proxy w Telegramie

1. Przejdź na stronę [Darmowe proxy do Telegrama](https://proxyworkbench.com/telegram-proxy.pl.html). Sprawdź, kiedy przetestowano listę.
2. Naciśnij **Otwórz w Telegramie**, a w aplikacji potwierdź przyciskiem **Połącz z proxy**. Jeśli aplikacja się nie otwiera, wybierz **Otwórz przez t.me**.
3. Aby zapisać adresy zapasowe, wybierz **Dodawaj po jednym**. Każde naciśnięcie otwiera jeden z trzech najszybszych dostępnych serwerów proxy. Potwierdź go w Telegramie i wróć na stronę po następny. Jednocześnie aktywny jest tylko jeden serwer proxy.

Właściciel proxy może zobaczyć Twój adres IP i godzinę połączenia. Telegram szyfruje wiadomości, więc właściciel nie może ich odczytać. Nie podawaj nikomu kodu logowania.

Jeśli proxy MTProto promuje jakiś kanał, zobaczysz go na liście czatów. Tester nie może tego sprawdzić przed zalogowaniem. Możesz zmienić proxy albo je wyłączyć.

## Gdy wiadomości przestaną przychodzić

W ustawieniach proxy Telegrama wybierz zapisany adres zapasowy. Możesz też wrócić na stronę, nacisnąć **Następny**, otworzyć nowy adres i ponownie potwierdzić połączenie. Jeśli żaden serwer nie odpowiada, odśwież stronę, by sprawdzić, czy jest nowsza lista, lub wypróbuj opisany niżej mostek lokalny.

## Jak wyłączyć lub usunąć proxy

Na telefonie otwórz **Ustawienia → Dane i pamięć → Ustawienia proxy**. W Telegram Desktop wybierz **Ustawienia → Zaawansowane → Typ połączenia**.

Wyłącz opcję **Używaj proxy** lub wybierz **Wyłącz proxy**. Aby usunąć zapisany adres, otwórz jego menu i wybierz **Usuń**. Ustawienia innych aplikacji pozostaną bez zmian.

## Jak sprawdzamy listę

Program na GitHubie dwukrotnie wysyła pierwsze żądanie Telegrama przez każdy serwer proxy SOCKS5 lub MTProto w odstępie co najmniej 10 sekund. Strona pokazuje do 20 adresów oraz dłuższy z dwóch czasów odpowiedzi dla każdego z nich. W Twojej sieci wyniki mogą się różnić. Test kończy się przed zalogowaniem. Nie sprawdza rozmów ani nie potwierdza tożsamości serwera.

Publiczne listy pochodzą z [monosans/proxy-list](https://github.com/monosans/proxy-list) ([MIT](https://github.com/monosans/proxy-list/blob/main/LICENSE)) i [0xRadikal/Free-Telegram-Proxy](https://github.com/0xRadikal/Free-Telegram-Proxy) ([MIT](https://github.com/0xRadikal/Free-Telegram-Proxy/blob/main/LICENSE)).

## Lokalny mostek na komputerze (bez cudzego serwera)

To najlepszy sposób na pisanie z komputera bez przesyłania ruchu przez cudze serwery.

1. Otwórz Proxy Workbench i wybierz **Internet**.
2. Otwórz **Wszystkie sposoby i ustawienia → Bezpłatne sposoby: bez serwera, przez Telegram → Telegram**.
3. Naciśnij **Włącz dla Telegrama**, potem **Otwórz w Telegramie**.
4. W Telegramie naciśnij **Połącz z proxy** (`127.0.0.1`). Nie zamykaj programu Proxy Workbench podczas rozmowy.

Pełną instrukcję, w tym sposób wyłączenia mostka, znajdziesz w poradniku [Jak przywrócić działanie Telegrama](telegram.pl.md).

## Inne sposoby wyszukiwania proxy SOCKS5

Te listy powstają na podstawie testów stron internetowych. Proxy trzeba jeszcze wypróbować w Telegramie.

- **Na stronie serwerów** otwórz [servers.pl.html](https://proxyworkbench.com/servers.pl.html#links-proxies) i skopiuj `proxies/socks5.txt`. Testy na GitHubie aktualizują plik co 3 godziny. Jeśli GitHub się nie otwiera, użyj linku **lustro**. Wklej adres w ustawieniach proxy Telegrama.
- **W programie na komputerze:** wybierz **Test → Więcej ustawień**, w polu **Do czego potrzebujesz proxy?** wybierz **Strona WWW Telegrama** i naciśnij **Szukaj**. Naciśnij **Kopiuj**, aby uzyskać listę działających adresów, albo włącz opcję **Brama** (`127.0.0.1:8899`) i naciśnij **Otwórz w Telegram Desktop**. Zobacz [Znajdź darmowe proxy](find-free-proxies.pl.md) i [Jeden adres dla mojego programu](one-address.pl.md).
- **Na telefonie z Androidem:** w **Workbench VPN** otwórz **Więcej → Darmowe proxy → Znajdź proxy**, przefiltruj według **SOCKS5**, skopiuj adres i wklej go w ustawieniach proxy Telegrama.

## Co warto wiedzieć o darmowych proxy do Telegrama

- **Rozmowy głosowe i wideo:** opcja **Strona WWW Telegrama** sprawdza tylko dostęp do publicznej strony. Nie sprawdza, czy działają rozmowy. Większość darmowych proxy SOCKS5 i lokalna brama nie obsługują UDP. Do rozmów połącz się jednym przyciskiem i włącz [**Cały komputer**](whole-computer.pl.md) (albo użyj **Workbench VPN** na Androidzie z serwerem, który przepuszcza UDP).
- **Krótki czas działania:** darmowe proxy szybko przestają działać. Sprawdzaj je tuż przed użyciem.
- **Bezpieczeństwo:** darmowymi serwerami proxy zarządzają nieznane osoby. Proxy Workbench nigdy nie prosi o kod logowania ani hasło do Telegrama ([FAQ Telegrama](https://telegram.org/faq)). Telegram nadal sam szyfruje wiadomości.
- **Własne proxy:** jeśli masz własną listę SOCKS5 albo MTProto, zobacz [Przenoszenie własnych ustawień SOCKS5 i MTProto](../gateway/telegram-profile.md).

Coś nie działa? Zapytaj AI albo napisz do projektu na [Telegramie](https://t.me/david1799) lub [GitHubie](https://github.com/DavidVoitenko/proxy-workbench/discussions).
