---
layout: guide
lang: pl
title: "Nie otwiera się ChatGPT ani inne usługi AI"
description: "Wybierz potrzebne usługi. Aplikacja znajdzie sposób, który naprawdę pozwoli Ci z nich korzystać, i połączy się."
entrance: open
order: 5
---

# Nie otwiera się ChatGPT ani inne usługi AI

[English](ai-services.md)

Usługa AI może wyświetlić swoją stronę, a mimo to odmówić dostępu z Twojego kraju albo adresu. Aplikacja sprawdza każdą usługę według jej własnych zasad, więc strona z komunikatem „niedostępna w Twoim kraju” nie oznacza, że usługa działa. Aplikacja obsługuje ChatGPT, Claude, Gemini, Copilot, Grok, Perplexity, DeepSeek, Midjourney i Mistral.

**Potrzebny przycisk: Znajdź sposób i połącz**

## Co zrobić

1. Otwórz Proxy Workbench i wybierz po lewej **Otwarty internet**. Nie masz jeszcze aplikacji? [Pobierz ją](https://davidvoitenko.github.io/proxy-workbench/download.pl.html) i [bezpiecznie otwórz](../download-warnings.md#if-your-system-warns-about-a-download).
2. Naciśnij **Otwórz usługi AI**.
3. Zaznacz potrzebne usługi. Wybierz tylko te, z których chcesz korzystać. Im więcej ich wybierzesz, tym trudniej znaleźć jeden adres dla wszystkich.
4. Naciśnij **Sprawdź z tego miejsca**. Jeśli przy każdej usłudze jest napis **Działa**, problem nie dotyczy sieci i nic więcej nie musisz robić.
5. Naciśnij **Znajdź sposób i połącz**. Aplikacja najpierw spróbuje użyć Twoich serwerów, a przed użyciem serwerów innych osób zapyta Cię o zgodę.
6. Poczekaj, aż przy każdej wybranej usłudze pojawi się napis **Działa**. Potem otwórz ją i zaloguj się jak zwykle.

<img src="../assets/screenshots/open/ai-services.webp" alt="Lista usług AI z wynikami sprawdzania" width="440">

## Co oznaczają wyniki

- **Działa.** Usługa wpuszcza ten adres. Aplikacja nie loguje się na konto, więc nie widzi jego ograniczeń.
- **Niedostępna w kraju tego adresu.** Potrzebujesz serwera w innym kraju.
- **Odrzuca ten adres.** Kraj jest odpowiedni, ale usługa zablokowała właśnie ten adres. Inny może zadziałać.
- **Sama usługa nie działa.** Poczekaj i spróbuj ponownie.
- **Nie wiadomo.** Otwórz usługę w przeglądarce i sprawdź.

**Warto wiedzieć.** Inny kraj nie zmienia warunków korzystania z usługi, a usługa może ograniczyć konto. OpenAI i Anthropic publikują listy obsługiwanych krajów: [ChatGPT](https://help.openai.com/en/articles/7947663-chatgpt-supported-countries), [Claude](https://www.anthropic.com/legal/supported-regions).

## Jeśli się nie udało

- **„Żaden serwer nie otworzył wszystkich potrzebnych stron”.** Zaznacz mniej usług i spróbuj ponownie. Na liście zobaczysz, która odmówiła dostępu.
- **Aplikacja pokazuje „Działa”, ale przeglądarka pyta, czy jesteś człowiekiem.** Potwierdź to samodzielnie w przeglądarce. Aplikacja nigdy nie robi tego za Ciebie.
- **Działało, ale przestało.** Usługa zablokowała adres. Naciśnij ponownie **Znajdź sposób i połącz**.
- **Często się to zdarza.** Te usługi blokują wiele darmowych adresów. [Własny serwer lub proxy](i-have-a-key.pl.md) działa stabilniej, a jego adres się nie zmienia.
- **Wolisz terminal.** `proxy-workbench unblock check` sprawdza połączenie z tego miejsca, a `proxy-workbench unblock up --auto --for chatgpt` szuka rozwiązania. Dla wszystkich usług wpisz `ai`.
