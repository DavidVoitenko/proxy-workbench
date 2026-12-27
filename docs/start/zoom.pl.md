---
layout: guide
lang: pl
title: "Zoom i spotkania wideo"
description: "Napraw zawieszające się albo niełączące rozmowy Zoom i wybierz serwer odpowiedni do spotkań wideo."
entrance: open
order: 32
---

# Zoom i spotkania wideo

[English](zoom.md)

Spotkania w Zoomie zawieszają się, przerywają dźwięk albo nie łączą się w Twojej sieci.

## Co zrobić

1. [Poradnik sieciowy Zoom](https://support.zoom.com/hc/en/article?id=zm_kb&sysparm_article=KB0060548) zaleca pomijanie serwerów proxy dla dźwięku i wideo w czasie rzeczywistym, ponieważ zwiększają one opóźnienie. Jeśli zgadzasz się, aby Zoom widział Twój adres IP, możesz go wykluczyć za pomocą opcji [Jeden program przez VPN](one-program.pl.md).
2. Jeśli Twoja sieć blokuje Zoom, otwórz Proxy Workbench, wybierz **Internet**, naciśnij **Połącz** i włącz **Cały komputer** ([Wybierz, co przechodzi przez VPN](whole-computer.pl.md)), aby strumienie multimediów UDP Zooma (porty 3478, 3479 oraz od 8801 do 8810 według [Pomocy Zoom](https://support.zoom.com/hc/en/article?id=zm_kb&sysparm_article=KB0060548)) szły przez VPN.
3. Wybierz pobliski kraj w sekcji **Kraj** ([Wybierz kraj](choose-country.pl.md)).
4. Przed spotkaniem naciśnij **Szybkość i czystość**, aby sprawdzić szybkość i stabilność ([Sprawdź szybkość i adres](check-connection.pl.md)).
5. Dołącz do krótkiej rozmowy testowej, aby sprawdzić mikrofon i kamerę.

## Na telefonie z Androidem

1. Otwórz [Workbench VPN](phone-android.pl.md), naciśnij **Do czego: wszystko** i wybierz **Rozmowy**.
2. Naciśnij **Połącz**, a jeśli dźwięk się opóźnia, sprawdź opóźnienie UDP w sekcji **Więcej** → **Gry i rozmowy**.

Darmowe publiczne serwery mogą zwolnić albo rozłączyć się w trakcie rozmowy. Do rozmów służbowych i długich spotkań stabilniejszy jest [własny serwer](own-server.pl.md).

## Jeśli się nie udało

- Przerywany dźwięk lub obraz. Wybierz bliższy kraj albo naciśnij **Inny serwer**, a w trakcie rozmowy wyłącz wideo HD.
- Zoom wyświetla błąd sieci. Sprawdź, czy opcja **Cały komputer** jest włączona. W sieciach firmowych i szkolnych restrykcyjne zapory sieciowe mogą całkowicie blokować ruch UDP.

Coś nie działa? Zapytaj AI albo napisz do projektu na [Telegramie](https://t.me/david1799) lub [GitHubie](https://github.com/DavidVoitenko/proxy-workbench/discussions).
