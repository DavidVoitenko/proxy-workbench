---
layout: guide
lang: pl
title: "Discord: głos i udostępnianie ekranu"
description: "Napraw błędy głosu w Discordzie przez VPN z obsługą UDP i kieruj przez VPN tylko Discorda."
entrance: open
order: 33
---

# Discord: głos i udostępnianie ekranu

[English](discord.md)

Czat Discorda się nie otwiera, głos zawiesza się na RTC Connecting lub No Route albo nie działa udostępnianie ekranu.

[Artykuł pomocy Discorda o błędach połączenia głosowego](https://support.discord.com/hc/articles/360028038312-Voice-Connection-Errors) podaje, że głos w Discordzie wymaga UDP i działa tylko z VPN obsługującym UDP. Proxy działające wyłącznie w przeglądarce nie przenosi ruchu głosowego Discorda.

## Tylko Discord przez VPN (Windows i Linux)

1. Otwórz Proxy Workbench i wybierz **Internet**. Naciśnij **Wszystkie sposoby i ustawienia**, a potem **Wybierz, które strony idą przez połączenie**.
2. Kontynuuj tylko wtedy, gdy inne programy mogą używać Twojego prawdziwego adresu. W sekcji **Programy** wybierz **Tylko te programy przez VPN**, naciśnij **Wybierz program** i wskaż Discord (jeśli aktualizacje umieszczają go w folderze z wersją, wybierz plik wykonywalny Discorda w środku).
3. Włącz **Cały komputer, wszystkie programy (VPN)**, aby aplikacja mogła kierować ruch osobno dla programów i obsługiwać UDP.
4. Naciśnij **Zapisz**, a potem **Połącz** ([Wybierz, co idzie przez VPN](whole-computer.pl.md)).

Jeśli na Macu nie ma wyboru programów, włącz **Cały komputer** do rozmów głosowych albo użyj **Tylko strony z mojej listy** do czatu w przeglądarce.

## Na telefonie z Androidem

1. Otwórz [Workbench VPN](phone-android.pl.md), naciśnij **Do czego: wszystko** i wybierz **Rozmowy** (lub otwórz **Więcej** → **Gry i rozmowy**).
2. Naciśnij **Połącz**. Jeśli zgadzasz się, aby inne aplikacje łączyły się bezpośrednio i ujawniały Twój adres stronom, otwórz **Więcej → Aplikacje przez VPN → Tylko wybrane** i zostaw zaznaczonego tylko Discorda.
3. Wróć i naciśnij **Połącz ponownie**, jeśli pojawi się taki monit. Jeśli Android blokuje połączenia bez VPN, pozostałe aplikacje nie będą miały dostępu do internetu.

Niektóre darmowe serwery blokują UDP. Do długich rozmów głosowych i udostępniania ekranu lepiej wybrać [własny serwer](own-server.pl.md). Nie wpisuj hasła do Discorda przez darmowe publiczne serwery ([Czy to bezpieczne?](is-it-safe.pl.md)).

## Jeśli się nie udało

- Głos stoi na RTC Connecting albo No Route. Upewnij się, że opcja **Cały komputer** jest włączona, a potem naciśnij **Inny serwer**, aby znaleźć taki, który przepuszcza UDP.
- Discord przestał działać po aktualizacji. Aktualizacja potrafi przenieść plik programu. Usuń stary wpis i ponownie wybierz nowy plik Discorda.
- Głos działa tylko w przeglądarce. Sprawdź lokalne reguły zapory lub antywirusa dla Discorda zgodnie z [pomocą Discorda](https://support.discord.com/hc/articles/360028038312-Voice-Connection-Errors).

Coś nie działa? Zapytaj AI albo napisz do projektu na [Telegramie](https://t.me/david1799) lub [GitHubie](https://github.com/DavidVoitenko/proxy-workbench/discussions).
