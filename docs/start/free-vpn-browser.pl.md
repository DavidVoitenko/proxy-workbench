---
layout: guide
lang: pl
title: "Darmowe rozszerzenie VPN do Chrome, Edge i Firefoxa"
description: "Wczytaj rozszerzenie open source bez instalowania programu i bez praw administratora w Chrome, Edge, Brave, Operze lub Firefoxie."
entrance: open
order: 66
---

# Darmowe rozszerzenie VPN do Chrome, Edge i Firefoxa

[English](free-vpn-browser.md)

Rozszerzenie do przeglądarki Proxy Workbench kieruje wyłącznie ruch tej przeglądarki przez sprawdzone darmowe proxy, własne proxy albo lokalną bramę. Jest darmowe, ma otwarty kod źródłowy, nie wymaga konta i działa bez instalowania programu na komputerze i bez uprawnień administratora.

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.pl.html">Pobierz Proxy Workbench</a></p>

## Jak wczytać rozszerzenie do przeglądarki

1. Pobierz archiwum ZIP dla swojej przeglądarki z [instrukcji rozszerzenia](extension.pl.md#pobierz-archiwum) (Chrome/Edge/Brave/Opera/Vivaldi/Yandex albo Firefox 109+) i rozpakuj je do folderu, który zostanie na swoim miejscu.
2. **Chrome, Edge, Brave, Opera:** otwórz `chrome://extensions` (lub `edge://extensions`, `brave://extensions`, `opera://extensions`), włącz **Tryb programisty**, kliknij **Załaduj rozpakowane** i wybierz folder z plikiem `manifest.json`.
3. **Firefox:** otwórz `about:debugging#/runtime/this-firefox`, kliknij **Wczytaj tymczasowy dodatek** i wskaż `manifest.json` (Firefox usuwa tymczasowe dodatki po zamknięciu, więc wczytaj go ponownie po restarcie).
4. Kliknij ikonę rozszerzenia, wybierz **Darmowe sprawdzone** (albo **Moje proxy** / **Lokalna brama**), wybierz **Kraj** i naciśnij **Połącz**.
5. Przeczytaj raz ostrzeżenie o darmowych proxy, poczekaj, aż znacznik na ikonie pokaże **ON**, a po zakończeniu naciśnij **Rozłącz**.

Darmowe proxy należą do nieznajomych i przesyłają wyłącznie `https://` oraz `wss://` (zwykłe `http://` jest blokowane na wybranych stronach). Nigdy nie wpisuj przez nie haseł ani nie otwieraj banku ([Czy to bezpieczne?](is-it-safe.pl.md)). Możesz też wybrać **Tylko ta strona**, **Tylko ta karta** (Firefox), **Tylko wskazane strony**, **Pomijaj proxy** oraz **Ogranicz WebRTC podczas połączenia** ([pełna instrukcja](extension.pl.md)).

## Czy rozszerzenie chroni inne programy na komputerze?

Nie. Rozszerzenie działa jak proxy wyłącznie w tej jednej przeglądarce, a nie jak VPN dla całego urządzenia. Pozostałe przeglądarki i programy łączą się bezpośrednio. Aby objąć cały komputer, zainstaluj aplikację na komputer ([instrukcja połączenia](connect.pl.md), [Cały komputer](whole-computer.pl.md)).

## Dlaczego nie ma go jeszcze w Chrome Web Store ani Firefox Add-ons?

Rozszerzenie nie jest jeszcze opublikowane w sklepach przeglądarek, więc wczytujesz je ręcznie z oficjalnego archiwum ZIP. Aktualizacje nie pobierają się same: pobierz nowe archiwum, podmień pliki w tym samym folderze i odśwież kartę rozszerzenia.

## A co z Safari na Macu?

Żadne z archiwów nie działa w Safari, ponieważ Safari wymaga osobnego natywnego rozszerzenia i podpisu Apple. Zainstaluj zamiast tego aplikację Proxy Workbench na Maca; Safari automatycznie skorzysta z jej proxy systemowego ([instrukcja dla Safari na Macu](safari-mac.pl.md)).

## Jeśli się nie udało

- **Nie można włączyć trybu programisty.** Polityka firmy lub szkoły blokuje ręczne dodawanie rozszerzeń w tej przeglądarce.
- **Nie znaleziono działającego proxy po 12 próbach.** Wybierz inny kraj, kliknij **Odśwież listę** albo spróbuj ponownie później.
- **Twój bank lub strona lokalna nie działa.** Dodaj jej domenę do **Pomijaj proxy** i kliknij **Zapisz**.
- **GitHub i kopie lustrzane są zablokowane.** Użyj zamiast tego trybu **Moje proxy** albo trybu **Lokalna brama**.

Coś nie działa? Zapytaj AI albo napisz do nas na [Telegramie](https://t.me/david1799) lub [GitHubie](https://github.com/DavidVoitenko/proxy-workbench/discussions).
