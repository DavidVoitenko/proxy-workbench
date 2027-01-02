---
layout: guide
lang: pl
title: "Wi-Fi w hotelu, kawiarni lub na lotnisku"
description: "Najpierw przejdź przez stronę logowania Wi-Fi, a potem pozwól Proxy Workbench połączyć się samodzielnie."
entrance: open
order: 36
---

# Wi-Fi w hotelu, kawiarni lub na lotnisku

[English](hotel-wifi.md)

Wi-Fi w hotelu, kawiarni lub na lotnisku prosi o zalogowanie się na własnej stronie, a VPN może blokować tę stronę lub zatrzymać się podczas łączenia.

1. Połącz się z Wi-Fi hotelu lub kawiarni, a potem otwórz Proxy Workbench. Na komputerze wybierz **Internet → Połącz**, na Androidzie naciśnij **Połącz**.
2. Gdy aplikacja poinformuje, że sieć wymaga najpierw zalogowania: na komputerze otwórz dowolną zwykłą stronę w przeglądarce, aby pojawiła się strona logowania Wi-Fi. Na Androidzie naciśnij **Otwórz stronę logowania** (lub **Zaloguj się**): poza VPN pójdzie tylko ta strona, a pozostałe aplikacje pozostaną chronione.
3. Dokończ logowanie (numer pokoju, kod dostępu lub przycisk akceptacji) i zamknij stronę logowania.
4. Poczekaj kilka sekund. Na komputerze wyszukiwanie wznowi się samo (aplikacja obserwuje sieć do 30 minut). Na Androidzie wyszukiwanie też ruszy samo po zalogowaniu.
5. Na przyszłe wyjazdy na komputerze otwórz **Wszystkie sposoby i ustawienia → Wybierz, które strony idą przez połączenie → Obce sieci**, oznacz domowe Wi-Fi przyciskiem **To moja sieć** i zaznacz **Włączaj VPN w sieciach, których nie oznaczono jako moje**. Pierwsze sekundy w nowej sieci nadal idą bez VPN.

Jeśli włączona jest opcja **Zawsze ukrywaj mój adres**, ochrona **Podwójna** lub Tor, internet pozostaje zablokowany do momentu połączenia. Najpierw naciśnij **Rozłącz**, zaloguj się na stronie Wi-Fi, a potem ponownie naciśnij **Połącz** ([Wszystko o połączeniu](../vpn/connection-control.md)).

W publicznym Wi-Fi nigdy nie wpisuj haseł i nie loguj się do banku przez darmowe serwery obcych osób ([Czy to jest bezpieczne?](is-it-safe.pl.md)).

## Jeśli się nie udało

- **Strona logowania się nie otwiera.** Naciśnij **Rozłącz**, otwórz zwykłą stronę w przeglądarce, aby wywołać ekran logowania, zaloguj się i ponownie naciśnij **Połącz**.
- **Po zalogowaniu nadal nie ma połączenia.** Poczekaj chwilę i naciśnij **Spróbuj ponownie** albo sprawdź, czy hotelowe Wi-Fi nie blokuje portów VPN ([Połączono, ale nic się nie otwiera](connected-but-nothing-opens.pl.md)).
- **Aplikacja nie wznawia wyszukiwania.** Pozostaw Proxy Workbench otwarty podczas logowania. Jeśli nadal nic się nie dzieje, naciśnij **Połącz** ręcznie.

Coś nie działa? Zapytaj AI albo napisz do projektu na [Telegramie](https://t.me/david1799) lub [GitHubie](https://github.com/DavidVoitenko/proxy-workbench/discussions).
