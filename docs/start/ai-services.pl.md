---
layout: guide
lang: pl
title: "Nie otwiera się ChatGPT ani inne usługi AI"
description: "Wybierz potrzebne usługi. Aplikacja poszuka sposobu, który naprawdę pozwoli Ci z nich korzystać, i połączy się."
entrance: open
order: 6
---

# Nie otwiera się ChatGPT ani inne usługi AI

[English](ai-services.md)

Usługa AI może wyświetlić swoją stronę, a mimo to odmówić dostępu z Twojego kraju albo adresu. Aplikacja sprawdza każdą usługę według jej własnych zasad, więc strona z komunikatem „niedostępna w Twoim kraju” nie oznacza, że usługa działa. Aplikacja obsługuje ChatGPT, Claude, Gemini, Copilot, Grok, Perplexity, DeepSeek, Midjourney i Mistral.

**Potrzebny przycisk: Znajdź sposób i połącz**

## Na komputerze

1. Otwórz Proxy Workbench i wybierz po lewej **Internet**. Nie masz jeszcze aplikacji? [Pobierz ją](https://proxyworkbench.com/download.pl.html) i [bezpiecznie otwórz](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Naciśnij **Wszystkie sposoby i ustawienia**, a potem **Dla usług AI: ChatGPT, Claude, Gemini**.
3. Wybierz tylko potrzebne usługi i naciśnij **Sprawdź stąd**. Jeśli przy wszystkich jest napis **działa**, problem nie dotyczy sieci.
4. Naciśnij **Znajdź sposób i połącz**. Aplikacja najpierw spróbuje użyć Twoich serwerów, a przed użyciem serwerów innych osób zapyta Cię o zgodę.
5. Poczekaj na komunikat **Połączono** albo **Włączone, bez serwera**, otwórz usługę i zaloguj się jak zwykle.

Po wyrażeniu zgody na publiczne serwery aplikacja odczytuje też plik `opens.json` obok listy serwerów (najwyżej raz na trzy godziny; plik starszy niż 24 godziny jest ignorowany). Pod ChatGPT, Claude, Gemini i Copilot pokazuje, w ilu krajach usługi wpuszczają ruch, na przykład **Otwiera się w 53 z 55 krajów**. Gdy wybrany kraj odrzuca jedną z Twoich usług, aplikacja proponuje inne kraje i przycisk do przełączenia. Podczas wyszukiwania najpierw sprawdzane są kraje, w których otworzyły się wszystkie wybrane usługi, potem nieznane, a na końcu te, które odmówiły dostępu. Każdy serwer jest mimo to sprawdzany przed użyciem, a wybrany przez Ciebie kraj ma zawsze pierwszeństwo.

<img src="../assets/screenshots/open/ai-services.pl.webp" alt="Lista usług AI z wynikami sprawdzania" width="440">

## Na telefonie z Androidem

1. W aplikacji [Workbench VPN](phone-android.pl.md) naciśnij **Więcej**, a potem **Dla usług AI**.
2. Wybierz potrzebne usługi. Aplikacja poszuka serwera, który pozwoli korzystać z nich wszystkich, i połączy się.

## Co oznaczają wyniki

- **Działa.** Usługa wpuszcza ten adres. Aplikacja nie loguje się na konto, więc nie widzi jego ograniczeń.
- **Niedostępna w kraju tego adresu.** Potrzebujesz serwera w innym kraju.
- **Odrzuca ten adres.** Kraj jest odpowiedni, ale usługa zablokowała właśnie ten adres. Inny może zadziałać.
- **Sama usługa nie działa.** Poczekaj i spróbuj ponownie.
- **Nie wiadomo.** Otwórz usługę w przeglądarce i sprawdź.

**Warto wiedzieć.** Inny kraj nie zmienia warunków korzystania z usługi, a usługa może ograniczyć konto. OpenAI i Anthropic publikują listy obsługiwanych krajów: [ChatGPT](https://help.openai.com/en/articles/7947663-chatgpt-supported-countries), [Claude](https://www.anthropic.com/legal/supported-regions).

## Jeśli się nie udało

- **„Żadna z dostępnych w aplikacji metod nie otworzyła tych stron”.** Wybierz mniej usług i spróbuj ponownie. Komunikat wskaże te, które odmówiły dostępu.
- **Aplikacja pokazuje „działa”, ale przeglądarka pyta, czy jesteś człowiekiem.** Potwierdź to samodzielnie w przeglądarce. Aplikacja nigdy nie robi tego za Ciebie.
- **Działało, ale przestało.** Usługa zablokowała adres. Naciśnij ponownie **Znajdź sposób i połącz**.
- **Często się to zdarza.** Te usługi blokują wiele darmowych adresów. [Własne proxy](own-proxy.pl.md) działa stabilniej, a jego adres się nie zmienia.
- **Wolisz terminal.** Jeśli masz pakiet Pythona, `proxy-workbench unblock check` sprawdza połączenie z tego miejsca (i pokazuje te same liczby krajów oraz sugestie, gdy zapisany jest świeży plik `opens.json`), a `proxy-workbench unblock up --auto --for chatgpt --system-proxy` szuka rozwiązania i łączy przeglądarkę. Dla wszystkich usług wpisz `ai`. W instalatorze Windows polecenie to `proxy-workbench-cli`.

Coś nie działa? Zapytaj AI albo napisz do projektu na [Telegramie](https://t.me/david1799) lub [GitHubie](https://github.com/DavidVoitenko/proxy-workbench/discussions).
