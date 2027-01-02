---
layout: guide
lang: pl
title: "Podłącz skrypt, agenta AI lub n8n"
description: "Pobierz działające proxy z lokalnego adresu i wybierz, jak podłączyć więcej."
entrance: proxies
order: 23
---

# Podłącz skrypt, agenta AI lub n8n

[English](api-mcp-n8n.md)

Ta strona jest dla osób, które piszą skrypty lub tworzą automatyzacje. Twój skrypt pyta aplikację na Twoim własnym komputerze i dostaje działające proxy. Nic nie jest udostępniane na zewnątrz.

Najpierw [znajdź darmowe proxy](find-free-proxies.pl.md) albo [sprawdź własną listę](check-my-list.pl.md). Darmowe proxy prowadzą obcy ludzie, więc nie wysyłaj przez nie haseł ani prywatnych danych.

**Potrzebny przycisk: Kopiuj**

## Co zrobić

1. Otwórz Proxy Workbench i wybierz po lewej **Brama**.
2. Otwórz **Więcej ustawień**. Na dole strony znajdź wiersz **API dla Twoich programów:** i kliknij **Kopiuj**.
3. Wklej skopiowany adres w przeglądarce. Zobaczysz jedno działające proxy. Odśwież stronę, żeby dostać inne.
4. Użyj tego samego adresu w swoim skrypcie:

   ```sh
   curl 'http://127.0.0.1:8765/random?protocol=socks5&format=txt'
   ```

<!-- screenshot: ../assets/screenshots/open/api-line.png | alt: Wiersz „API dla Twoich programów” z przyciskiem „Kopiuj” -->

## Gdy potrzebujesz więcej

- **Uruchamianie sprawdzania i odczytywanie wyników z programu.** Włącz u góry tryb **Tryb zaawansowany**, otwórz **Klucze API** i kliknij **Wystaw pierwszy klucz**. Sekret jest pokazywany tylko raz. Dalej postępuj według [opisu API](../automation/api.md) (po angielsku).
- **Agent AI.** Lokalny serwer MCP mówi mu, ile proxy działa i jak przebiega sprawdzanie. Tylko odczytuje dane, dopóki nie zezwolisz na więcej. [Instrukcja MCP](../automation/mcp-status.md) (po angielsku)
- **n8n.** Na własnym serwerze n8n zainstaluj węzeł społeczności `n8n-nodes-proxy-workbench`. [Instrukcja n8n](../automation/n8n.md) (po angielsku)

## Jeśli się nie udało

- **Przeglądarka pokazuje błąd zamiast proxy.** Być może nie ma teraz żadnego proxy SOCKS5. Zmień w adresie `socks5` na `all` albo wyszukaj ponownie.
- **Przeglądarka nie może otworzyć adresu.** Proxy Workbench musi działać na tym samym komputerze. Porównaj port z tym w aplikacji.
- **API odpowiada 403.** Klucz nie ma potrzebnego uprawnienia. Wystaw inny, z tym uprawnieniem.
- **Używasz Dockera.** Wewnątrz kontenera `127.0.0.1` oznacza sam kontener. Zobacz [instrukcję dla Dockera](../automation/docker.md) (po angielsku).
- **Nazwy po lewej są inne.** Włączony jest tryb **Tryb zaawansowany**. Naciśnij go u góry, aby wrócić do prostego widoku opisanego na tej stronie.

Coś nie działa? Zapytaj AI albo napisz do projektu na [Telegramie](https://t.me/david1799) lub [GitHubie](https://github.com/DavidVoitenko/proxy-workbench/discussions).
