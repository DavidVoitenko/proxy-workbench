---
layout: guide
lang: pl
title: "Przywróć Telegram na komputerze"
description: "Włącz wiadomości w Telegramie bez klucza i bez serwera. Działają, dopóki działa aplikacja."
entrance: open
order: 4
---

# Przywróć Telegram na komputerze

[English](telegram.md)

<!-- {% comment %} The site shows its own note about the version here. -->
> **Potrzebujesz wersji nowszej niż 3.3.3.** Numer Twojej wersji widać na dole strony aplikacji. Jeśli na [liście wydań](https://github.com/DavidVoitenko/proxy-workbench/releases) nie ma nic nowszego, tych przycisków nie ma jeszcze w aplikacji.
<!-- {% endcomment %} -->

Nie potrzebujesz klucza ani serwera. Aplikacja łączy Telegram przez adres, z którego korzysta jego własna strona internetowa, więc po drodze nie ma cudzego serwera. Wiadomości szyfruje sam Telegram, tak jak zawsze. Ten sposób służy do wiadomości. Do dzwonienia potrzebujesz [klucza](i-have-a-key.pl.md).

**Potrzebny przycisk: Włącz dla Telegrama**

## Co zrobić

1. Otwórz Proxy Workbench i wybierz po lewej **Otwarty internet**. Za pierwszym razem kliknij **Otwierać zablokowane strony**. Nie masz jeszcze aplikacji? [Pobierz ją](https://davidvoitenko.github.io/proxy-workbench/download.pl.html) i [bezpiecznie otwórz](../download-warnings.md#if-your-system-warns-about-a-download).
2. Kliknij **Sposoby bez własnego klucza**, a potem **Telegram**.
3. Kliknij **Włącz dla Telegrama**. Napis na przycisku zmieni się na **Otwórz w Telegramie**.
4. Kliknij **Otwórz w Telegramie**. Jeśli przeglądarka zapyta, czy otworzyć Telegram, zgódź się.
5. Telegram pokaże małe okno z informacją o serwerze proxy i adresem `127.0.0.1`. To Twój własny komputer. Kliknij **Połącz z proxy**. Po kilku sekundach czaty zaczną się odświeżać.

<!-- screenshot: ../assets/screenshots/open/telegram-on.png | alt: Telegram jest włączony, widać przycisk „Otwórz w Telegramie” -->

Proxy Workbench nigdy nie prosi o kod ani o hasło do Twojego konta w Telegramie.

Aplikacja musi działać przez cały czas, gdy korzystasz z Telegrama. Jej stronę w przeglądarce możesz zamknąć: aplikacja działa dalej, dopóki nie wybierzesz **Zakończ (Quit)** w jej menu obok zegara. Ten sposób działa tylko dla Telegrama na tym komputerze. Jeśli chodzi o telefon, zobacz instrukcje dla [Androida](phone-android.pl.md) lub [iPhone’a](phone-iphone.pl.md).

## Gdy już tego nie potrzebujesz

W Telegramie otwórz **Ustawienia → Zaawansowane → Typ połączenia** i wybierz **Wyłącz proxy**. Jeśli usuniesz Proxy Workbench i zapomnisz o tym kroku, Telegram będzie go dalej szukać i się nie połączy.

## Jeśli się nie udało

- **Telegram ciągle się łączy.** W aplikacji kliknij **Wyłącz**, a potem znowu **Włącz dla Telegrama** i **Otwórz w Telegramie**.
- **Telegram przestał działać po zamknięciu aplikacji.** Uruchom aplikację ponownie albo wyłącz proxy tak, jak opisano wyżej.
- **Nic nie pomaga.** Twoja sieć może blokować także stronę Telegrama. Wtedy potrzebujesz [klucza](i-have-a-key.pl.md) albo [innego sposobu, bez klucza](no-key.pl.md).

Nie udało się? Zapytaj AI albo napisz do [pomocy projektu](https://github.com/DavidVoitenko/proxy-workbench/discussions).
