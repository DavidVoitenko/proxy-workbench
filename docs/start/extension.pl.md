---
layout: guide
lang: pl
title: "Rozszerzenie do przeglądarki z jednym przyciskiem"
description: "Załaduj rozszerzenie w Chrome, Edge, Brave, Operze lub Firefoxie, aby kierować przez sprawdzone darmowe proxy, własne proxy albo lokalną bramę tylko ruch tej przeglądarki."
entrance: open
order: 3.5
---

# Rozszerzenie do przeglądarki z jednym przyciskiem

[English](extension.md)

Rozszerzenie jest przeznaczone do komputera, na którym nie można niczego instalować. Zmienia adres tylko w tej przeglądarce i nie wymaga uprawnień administratora.

**Potrzebny przycisk: Połącz**

## Pobierz archiwum

- Dla Chrome, Edge, Brave i Opery: [proxy-workbench-extension-chrome.zip](https://davidvoitenko.github.io/proxy-workbench/assets/extension/proxy-workbench-extension-chrome.zip)
- Dla wersji Firefox 109 lub nowszych: [proxy-workbench-extension-firefox.zip](https://davidvoitenko.github.io/proxy-workbench/assets/extension/proxy-workbench-extension-firefox.zip)

W sklepach przeglądarek nie ma jeszcze rozszerzenia, więc wczytaj je ręcznie. Nie potrzebujesz Pythona ani żadnego innego programu. Jeśli pobieranie się nie zaczyna, pobierz te same pliki [z GitHuba](https://github.com/DavidVoitenko/proxy-workbench/tree/main/docs/assets/extension).

## Instalacja w Chrome, Edge, Brave i Operze

1. Rozpakuj archiwum do folderu, który zostanie na swoim miejscu, na przykład w Dokumentach. Przeglądarka czyta rozszerzenie z tego folderu, więc go nie usuwaj ani nie przenoś.
2. Otwórz stronę rozszerzeń: `chrome://extensions`, `edge://extensions`, `brave://extensions` lub `opera://extensions`.
3. Włącz **Tryb programisty**.
4. Kliknij **Załaduj rozpakowane** i wybierz folder zawierający `manifest.json`.
5. Przypnij Proxy Workbench do paska narzędzi.

Nowa wersja nie pojawi się sama. Pobierz archiwum ponownie, zastąp pliki w tym samym folderze i kliknij okrągłą strzałkę na karcie rozszerzenia.

## Instalacja w Firefoxie

1. Rozpakuj archiwum do folderu.
2. Otwórz `about:debugging#/runtime/this-firefox`.
3. Kliknij **Wczytaj tymczasowy dodatek** i wybierz plik `manifest.json` z tego folderu.

Firefox przechowuje dodatek wczytany w ten sposób tylko do zamknięcia przeglądarki. Po każdym uruchomieniu ponownie wczytaj `manifest.json`. Tak będzie, dopóki rozszerzenie nie trafi do sklepu.

## Jak korzystać

1. Kliknij ikonę rozszerzenia i wybierz źródło:
   - **Darmowe sprawdzone**: proxy HTTP i SOCKS5 sprawdzane co trzy godziny przez GitHub Actions tego projektu, z zapasowymi kopiami.
   - **Moje proxy**: host, port oraz opcjonalnie nazwa użytkownika i hasło. W przypadku proxy wymagającego logowania kliknij **Zezwól na logowanie do proxy**.
   - **Lokalna brama**: Proxy Workbench uruchomiony na tym komputerze (domyślnie `127.0.0.1:8899`).
2. W przypadku darmowych proxy wybierz **Kraj** (domyślnie **Najszybszy**) i kliknij **Połącz**.
3. Przed pierwszym połączeniem przez darmowe proxy rozszerzenie wyświetli ostrzeżenie. Przeczytaj je i kliknij **Rozumiem, połącz**.
4. Rozszerzenie sprawdza kandydatów po kolei, maksymalnie 12 adresów, każdy z limitem 6 s, i pokazuje postęp: **Sprawdzanie proxy 3 z 12**.
5. Gdy plakietka pokaże **WŁ.**, otwórz stronę. Po zakończeniu kliknij **Rozłącz**.

## Które strony korzystają z proxy

Otwórz **Ustawienia** w oknie rozszerzenia:

- **Wszystkie strony** albo **Tylko wskazane strony** (z przyciskami YouTube, Instagram, X, ChatGPT, Discord i Spotify oraz polem na własne domeny).
- **Pomijaj proxy**: domeny, na przykład banków, które muszą łączyć się bezpośrednio. `localhost` i prywatne zakresy adresów IP zawsze łączą się bezpośrednio.

## Warto wiedzieć

- **Tylko ta przeglądarka.** Rozszerzenie nie zmienia ustawień całego komputera i nie jest systemowym VPN. Pozostałe programy łączą się bezpośrednio.
- **Serwery innych osób.** Darmowe proxy należą do innych osób. Właściciel widzi, jakie strony otwierasz. Nie wpisuj przez nie haseł ani nie otwieraj banku.
- **Tylko HTTPS.** Przez darmowe proxy przechodzą wyłącznie adresy `https://` i `wss://`. Strony `http://` są blokowane, zamiast przesyłania ich jawnym tekstem.
- **WebRTC.** Podczas połączenia rozszerzenie ustawia `webRTCIPHandlingPolicy` na `disable_non_proxied_udp`, jeśli pozwala na to przeglądarka. Jeśli polityka przeglądarki blokuje to ustawienie, WebRTC nadal może ujawnić Twój prawdziwy adres.
- **Etykiety krajów.** Zwykły plik `proxies.txt` nie zawiera kraju przy każdym wierszu. Jeśli metadane podają tylko liczbę proxy dla każdego kraju, rozszerzenie informuje o tym wprost.
- **Brak zbierania danych.** Żadne dane nie są zbierane ani nigdzie wysyłane. Ustawienia pozostają w tej przeglądarce.

## Jeśli się nie udało

- **Nie można włączyć trybu programisty.** Osoba zarządzająca tym komputerem zablokowała tę opcję i nie da się tam wczytać rozszerzenia.
- **Nie znaleziono działającego proxy.** Rozszerzenie sprawdziło maksymalnie 12 adresów i wyłączyło proxy. Spróbuj wybrać inny kraj, kliknij **Odśwież listę** albo ponów próbę później.
- **Nie można wczytać listy proxy z GitHub ani jego kopii.** Ta sieć blokuje GitHub i jego kopie. Użyj **Moje proxy** albo **Lokalna brama**.
- **Proxy przestało działać podczas używania.** W przypadku darmowych proxy rozszerzenie próbuje kolejnego adresu i aktualizuje plakietkę (`...` podczas wyszukiwania, `WŁ.` po połączeniu, `X` po błędzie). Własne proxy i lokalna brama nie przełączają się na serwer innej osoby.
- **Bank albo lokalna strona nie działa.** Dodaj jej domenę do **Pomijaj proxy** i kliknij **Zapisz**.
- **Własne proxy z hasłem nie działa.** Sprawdź nazwę użytkownika i hasło, a następnie kliknij **Zezwól na logowanie do proxy**.
- **Potrzebujesz VPN dla całego komputera.** Użyj aplikacji Proxy Workbench na komputer: [Otwórz zablokowane strony jednym przyciskiem](connect.pl.md).

## Zbuduj samodzielnie

Archiwa są tworzone z folderu [extensions/browser](https://github.com/DavidVoitenko/proxy-workbench/tree/main/extensions/browser). Jeśli chcesz zbudować je samodzielnie, pobierz kod źródłowy i uruchom to polecenie z użyciem wersji Python 3.11 lub nowszej. Otrzymasz te same pliki:

```sh
python3 packaging/build_extension.py --target all --out dist/extension --unpack
```

Coś nie działa? Zapytaj AI albo [napisz do projektu](https://github.com/DavidVoitenko/proxy-workbench/discussions).
