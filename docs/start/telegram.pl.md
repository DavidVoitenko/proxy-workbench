---
layout: guide
lang: pl
title: "Przywróć działanie Telegrama na komputerze"
description: "Włącz wiadomości w Telegramie bez serwera i konta, gdy aplikacja jest uruchomiona."
entrance: open
order: 6
---

# Przywróć działanie Telegrama na komputerze

[English](telegram.md)

Nie potrzebujesz serwera. Aplikacja przekazuje połączenie Telegrama przez adres używany przez jego własną stronę, więc nikt nie pośredniczy w połączeniu. Telegram nadal sam szyfruje wiadomości. Ta metoda służy do wysyłania wiadomości. Aby dzwonić, [połącz się jednym przyciskiem](connect.pl.md) i włącz [**Cały komputer**](whole-computer.pl.md).

**Potrzebny przycisk: Włącz dla Telegrama**

## Co zrobić

1. Otwórz Proxy Workbench i wybierz po lewej **Internet**. Nie masz jeszcze aplikacji? [Pobierz ją](https://davidvoitenko.github.io/proxy-workbench/download.pl.html) i [bezpiecznie otwórz](../download-warnings.md#if-your-system-warns-about-a-download).
2. Naciśnij **Wszystkie sposoby i ustawienia**, potem **Bezpłatne sposoby: bez serwera, przez Telegram**, a następnie **Telegram**.
3. Naciśnij **Włącz dla Telegrama**. Przycisk zmieni nazwę na **Otwórz w Telegramie**.
4. Naciśnij **Otwórz w Telegramie**. Jeśli przeglądarka zapyta, czy otworzyć Telegram, zgódź się.
5. Telegram pokaże małe okno dotyczące serwera proxy z adresem `127.0.0.1`. To Twój komputer. Naciśnij **Połącz proxy**.
6. Po kilku sekundach czaty zaczną się aktualizować.

<img src="../assets/screenshots/open/telegram-on.webp" alt="Telegram jest włączony. Widoczny jest przycisk Otwórz w Telegramie" width="440">

**Warto wiedzieć.** Proxy Workbench nigdy nie prosi o kod ani hasło do Twojego konta Telegram.

Korzystając z Telegrama, pozostaw aplikację uruchomioną. Możesz zamknąć jej stronę w przeglądarce. Aplikacja działa, dopóki jej nie zamkniesz (na Macu z menu obok zegara, w Windows wybierając **Zakończ Proxy Workbench** w menu Start). Po każdym uruchomieniu aplikacji ponownie włącz tę funkcję w tym miejscu. To rozwiązanie dotyczy tylko Telegrama na tym komputerze. Instrukcje dla telefonu znajdziesz na stronach [Android](phone-android.pl.md) i [iPhone](phone-iphone.pl.md).

## Gdy już tego nie potrzebujesz

W Telegramie otwórz **Ustawienia → Zaawansowany → Typ połączenia** i wybierz **Wyłącz proxy**. Jeśli usuniesz Proxy Workbench bez wykonania tego kroku, Telegram nadal będzie szukać aplikacji i nie połączy się.

## Jeśli się nie udało

- **Telegram bez końca próbuje się połączyć.** W aplikacji naciśnij **Wyłącz**, potem ponownie **Włącz dla Telegrama** i **Otwórz w Telegramie**.
- **Telegram przestał działać po zamknięciu aplikacji albo ponownym uruchomieniu komputera.** Uruchom aplikację, otwórz to samo miejsce i ponownie naciśnij **Włącz dla Telegrama**. Telegram połączy się sam. Możesz też wyłączyć proxy zgodnie z instrukcją powyżej.
- **Nic nie pomaga.** Twoja sieć może blokować również stronę Telegrama. Wtedy [połącz się jednym przyciskiem](connect.pl.md).
