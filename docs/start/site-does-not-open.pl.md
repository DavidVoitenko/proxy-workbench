---
layout: guide
lang: pl
title: "Nie otwiera się strona ani komunikator"
description: "Wpisz adres, sprawdź, co przeszkadza, i poznaj jeden przycisk, który może pomóc."
entrance: both
order: 2
---

# Nie otwiera się strona ani komunikator

[English](site-does-not-open.md)

Wpisz adres. Aplikacja ustali, co przeszkadza, i zaproponuje jeden przycisk, który może pomóc.

**Potrzebny przycisk: Sprawdź, dlaczego strona się nie otwiera**

## Co zrobić

1. Otwórz Proxy Workbench i po lewej wybierz **Internet**. Nie masz jeszcze aplikacji? [Pobierz ją](https://proxyworkbench.com/download.pl.html) i [otwórz ją bezpiecznie](../program/download-warnings.md#if-your-system-warns-about-a-download). Na telefonie z Androidem otwórz [Workbench VPN](phone-android.pl.md), naciśnij **Więcej**, potem **Strona się nie otwiera?**. Wpisz adres strony i naciśnij **Sprawdź**: aplikacja podpowie, co zrobić.
2. Naciśnij **Wszystkie sposoby i ustawienia**, potem **Sprawdź, dlaczego strona się nie otwiera**.
3. Wpisz adres strony, na przykład `example.org`. W przypadku komunikatora wpisz adres jego strony: `whatsapp.com`, `signal.org` lub `discord.com`. Telegram ma [własny przycisk](telegram.pl.md).
4. Naciśnij **Sprawdź przyczynę**. Po krótkiej chwili zobaczysz prostą informację o przyczynie, na przykład **Twoja sieć blokuje tę stronę**.
5. Naciśnij duży zielony przycisk pod informacją, na przykład **Otwórz przez serwer**.
6. Odśwież stronę.

<img src="../assets/screenshots/open/why-result.webp" alt="Powód, dla którego strona się nie otwiera, i zielony przycisk, który może pomóc" width="440">

## Jaki przycisk może się pojawić

- **Otwórz przez serwer.** Ta strona jest tutaj zablokowana. Aplikacja połączy się i ją otworzy.
- **Otwórz stronę bez serwera**, w sekcji **Inne sposoby**. Aplikacja szuka bezpłatnego sposobu na ominięcie blokady, bez serwera pośredniczącego. Strona będzie wtedy widzieć Twój własny adres.
- **Zmień adres IP** albo **Sposoby bez własnego serwera**, jeśli go nie masz. Sieć działa prawidłowo. To sama strona Ci odmawia, a inny adres może pomóc.

**Ważna informacja.** Aby sprawdzić stronę, aplikacja wysyła do niej zapytanie z Twojego komputera, więc Twoja sieć widzi je tak jak każdą inną wizytę.

## Jeśli się nie udało

- **„Stąd strona się otwiera”.** Twoja sieć jej nie blokuje. Odśwież stronę albo wyłącz rozszerzenia przeglądarki.
- **Strona się otwiera, ale komunikator nie.** Komunikator korzysta też z innych adresów. Naciśnij [**Połącz**](connect.pl.md).
- **„To przypuszczenie: część prób pozostała bez odpowiedzi”.** Odczekaj minutę i ponownie naciśnij **Sprawdź przyczynę**.
- **Otwierają się tylko niektóre strony, na przykład banków.** Przeczytaj [Otwierają się tylko dozwolone strony](allowed-sites-only.pl.md).
- **Usługa AI odmawia Ci dostępu.** Zobacz [ChatGPT i inne usługi AI](ai-services.pl.md).
- **Coś innego.** Przeczytaj [Nie działa: co teraz](it-does-not-work.pl.md).

Coś nie działa? Zapytaj AI albo napisz do projektu na [Telegramie](https://t.me/david1799) lub [GitHubie](https://github.com/DavidVoitenko/proxy-workbench/discussions).
