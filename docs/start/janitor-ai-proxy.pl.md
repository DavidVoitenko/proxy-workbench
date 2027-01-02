---
layout: guide
lang: pl
title: "Proxy do Janitor AI: adres modelu, a nie proxy sieciowe"
description: "Dlaczego adresy IP:port nie pasują do zakładki Proxy w Janitor AI i co wpisać zamiast nich."
entrance: open
order: 6.5
---

# Proxy do Janitor AI: adres modelu, a nie proxy sieciowe

[English](janitor-ai-proxy.md)

Szukałeś „proxy do Janitor AI” i dostałeś adresy `IP:port` albo wkleiłeś adres `127.0.0.1` z Proxy Workbench do zakładki **Proxy** w Janitor AI i pojawił się błąd.

W Janitor AI (**API Settings → Proxy**) słowo **Proxy** oznacza **zgodny z OpenAI adres API modelu AI** (adres `https://` usługi modeli, takiej jak OpenRouter), a nie sieciowe proxy HTTP lub SOCKS5.

1. Oddziel dostęp do sieci od adresu modelu. Jeśli sama strona Janitor AI nie otwiera się w Twojej sieci, najpierw połącz przeglądarkę [jednym przyciskiem](connect.pl.md) w Proxy Workbench. **Nie** wklejaj `127.0.0.1` ani proxy sieciowego do ustawień Janitor AI.
2. Wybierz oficjalnego dostawcę modeli AI z API zgodnym z OpenAI (na przykład [OpenRouter](https://openrouter.ai/) lub inną zaufaną usługę) i utwórz klucz API na swoim koncie. Trzymaj ten klucz w tajemnicy.
3. Skopiuj dokładną nazwę **Model Name** (identyfikator modelu) z listy modeli dostawcy, nie zmieniając ani jednego znaku.
4. Na czacie Janitor AI otwórz menu → **API Settings → Proxy**, dodaj konfigurację i wypełnij:
   - **Model Name**: dokładny identyfikator modelu z kroku 3.
   - **Proxy URL** (API URL): adres API chat completions u dostawcy (dla OpenRouter: `https://openrouter.ai/api/v1/chat/completions`, bez niczego dopisanego na końcu).
   - **API Key**: Twój klucz API z kroku 2.
5. Naciśnij **Save Settings** i **odśwież kartę przeglądarki** (`F5`). Bez odświeżenia Janitor AI może zignorować nowe ustawienia.

## Jeśli się nie udało

- **Błąd `401` lub `403`.** Wklej klucz API ponownie bez zbędnych spacji i upewnij się, że jest aktywny na koncie dostawcy.
- **Błąd `404` albo nie znaleziono modelu.** Upewnij się, że adres kończy się na `/chat/completions` (dla OpenRouter), a identyfikator modelu jest dokładnie taki sam jak na stronie dostawcy.
- **Błąd `429` (limit zapytań).** Darmowe modele mają niskie limity żądań; odczekaj chwilę albo wybierz inny identyfikator modelu.
- **Sama strona Janitor AI się nie otwiera.** Zobacz [Nie otwiera się ChatGPT ani inne usługi AI](ai-services.pl.md) albo [Nie otwiera się strona ani komunikator](site-does-not-open.pl.md). Nigdy nie wysyłaj płatnych kluczy API przez niezaufane darmowe proxy ([Czy to jest bezpieczne?](is-it-safe.pl.md)).

Coś nie działa? Zapytaj AI albo napisz do projektu na [Telegramie](https://t.me/david1799) lub [GitHubie](https://github.com/DavidVoitenko/proxy-workbench/discussions).
