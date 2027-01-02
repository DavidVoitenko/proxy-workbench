---
layout: guide
lang: pl
title: "Pomóż innym połączyć się z internetem"
description: "Uruchom narzędzie Snowflake dla sieci Tor z poziomu Proxy Workbench z dziennymi limitami i godzinami działania."
entrance: expert
order: 33.5
---

# Pomóż innym połączyć się z internetem

[English](help-others-connect.md)

Twój internet jest otwarty i chcesz pomóc osobom w zablokowanych sieciach dotrzeć do sieci Tor tak, aby strony nie widziały Twojego adresu IP.

1. Zainstaluj `snowflake-proxy` od Tor Project. Skorzystaj z [instrukcji instalacji samodzielnego Snowflake](https://community.torproject.org/relay/setup/snowflake/). Jeśli nie chcesz instalować osobnego programu, możesz zamiast tego użyć rozszerzenia do przeglądarki [Snowflake](https://snowflake.torproject.org/). Pozostałe kroki dotyczą samodzielnego programu.
2. Otwórz stronę pomocy w Proxy Workbench. Przejdź do **Internet → Wszystkie sposoby i ustawienia → Z innymi osobami → Pomóż nieznajomym**.
3. Wybierz plik programu. Jeśli Proxy Workbench nie znalazł `snowflake-proxy` automatycznie, naciśnij **Wybierz…** i wskaż plik. Jeśli jeszcze go nie masz, w tej sekcji zobaczysz przycisk **Otwórz stronę Snowflake**.
4. Ustaw limity. Wpisz **Osób jednocześnie** (od 1 do 100), opcjonalny limit **Transfer na dobę, MB** oraz opcjonalne lokalne godziny (**Od której godziny** i **Do której godziny**). Zostaw pola dotyczące baterii i połączenia taryfowego niezaznaczone, aby program zatrzymywał się automatycznie.
5. Sprawdź ostrzeżenia i włącz. Naciśnij **Zobacz, co się zmieni**, przeczytaj ostrzeżenia (osoby, którym pomagasz, i Tor Project widzą Twój adres IP; strony widzą węzeł wyjściowy Tor; wysyłanie może zwolnić), zaznacz **Przeczytałem to i chcę pomagać** i naciśnij **Zacznij pomagać**.
6. Zatrzymaj lub zmień limity w dowolnej chwili. Naciśnij **Przestań pomagać**, aby wstrzymać działanie i zmienić ustawienia. Jeśli wolisz pomóc bezpośrednio znajomemu albo przekazać aplikację offline, zobacz [Udostępnij internet bliskiej osobie](help-relatives.pl.md) i [Przekaż aplikację dalej bez internetu](without-internet.pl.md).

## Jeśli się nie udało

Upewnij się, że wskazałeś właściwy plik wykonywalny `snowflake-proxy`. Wypełnij oba pola godzin albo zostaw oba puste, aby pomagać całą dobę. Restrykcyjny NAT lub zapora mogą blokować połączenia; więcej opcji znajdziesz w [Daj dostęp innym](../vpn/access-for-others.md).

Coś nie działa? Zapytaj AI albo napisz do projektu na [Telegramie](https://t.me/david1799) lub [GitHubie](https://github.com/DavidVoitenko/proxy-workbench/discussions).
