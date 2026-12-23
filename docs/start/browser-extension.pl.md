---
layout: guide
lang: pl
title: "Rozszerzenie do przeglądarki z jednym przyciskiem"
description: "Zainstaluj rozszerzenie w Chrome, Edge, Brave, Operze lub Firefoxie, aby kierować przez sprawdzone darmowe proxy, własne proxy albo lokalną bramę tylko ruch tej przeglądarki."
entrance: open
order: 3.5
---

# Rozszerzenie do przeglądarki z jednym przyciskiem

[English](browser-extension.md)

Rozszerzenie jest przeznaczone do komputera, na którym nie można instalować programów. Zmienia adres tylko w tej przeglądarce i nie wymaga uprawnień administratora.

**Potrzebny przycisk: Połącz**

## Przygotuj archiwum

Zbuduj archiwa ZIP ze źródeł w powtarzalny sposób:

```sh
python3 packaging/build_extension.py --target all --out dist/extension --unpack
```

W folderze `dist/extension` powstaną archiwa dla Chrome i Firefox, pliki `.sha256` oraz rozpakowane foldery `chrome` i `firefox`. Przed instalacją sprawdź sumę kontrolną.

## Instalacja w Chrome, Edge, Brave i Operze

1. Rozpakuj archiwum `proxy-workbench-extension-chrome-*.zip` do folderu (albo użyj gotowego folderu `dist/extension/chrome`).
2. Otwórz stronę rozszerzeń: `chrome://extensions`, `edge://extensions`, `brave://extensions` albo `opera://extensions`.
3. Włącz **Tryb programisty**.
4. Kliknij **Załaduj rozpakowane** i wybierz folder z plikiem `manifest.json`.
5. Przypnij Proxy Workbench do paska narzędzi.

## Instalacja w Firefoxie

1. Rozpakuj archiwum `proxy-workbench-extension-firefox-*.zip` do folderu (albo użyj gotowego folderu `dist/extension/firefox`).
2. Otwórz `about:debugging#/runtime/this-firefox`.
3. Kliknij **Wczytaj tymczasowy dodatek** i wybierz plik `manifest.json` z tego folderu.

Dopóki rozszerzenie nie zostanie opublikowane w sklepach, Firefox zapomina tymczasowe dodatki po każdym ponownym uruchomieniu. Po ponownym otwarciu Firefoxa znów wczytaj plik `manifest.json`.

## Jak korzystać

1. Kliknij ikonę rozszerzenia i wybierz źródło:
   - **Darmowe sprawdzone**: proxy HTTP i SOCKS5 sprawdzane co trzy godziny przez GitHub Actions tego projektu, z zapasowymi kopiami.
   - **Moje proxy**: adres, port oraz opcjonalnie nazwa użytkownika i hasło. W przypadku proxy wymagającego nazwy użytkownika kliknij **Zezwól na logowanie do proxy**.
   - **Lokalna brama**: Proxy Workbench uruchomiony na tym komputerze (domyślnie `127.0.0.1:8899`).
2. W przypadku darmowych proxy wybierz **Kraj** (początkowo wybrany jest **Najszybszy**) i kliknij **Połącz**.
3. Przed pierwszym połączeniem przez darmowe proxy rozszerzenie wyświetli ostrzeżenie. Przeczytaj je i kliknij **Rozumiem, połącz**.
4. Rozszerzenie sprawdza kolejne adresy, maksymalnie 12, każdy z limitem 6 s, i pokazuje postęp: **Sprawdzanie proxy 3 z 12**.
5. Gdy plakietka pokaże **WŁ.**, otwórz stronę. Po zakończeniu kliknij **Rozłącz**.

## Które strony korzystają z proxy

Otwórz **Ustawienia** w oknie rozszerzenia:

- **Wszystkie strony** albo **Tylko wskazane strony** (z przyciskami YouTube, Instagram, X, ChatGPT, Discord i Spotify oraz polem na własne domeny).
- **Pomijaj proxy**: dodaj domeny, na przykład banków, które mają łączyć się bezpośrednio. `localhost` i prywatne zakresy adresów IP zawsze łączą się bezpośrednio.

## Warto wiedzieć

- **Tylko ta przeglądarka.** Rozszerzenie nie zmienia ustawień całego komputera i nie jest systemowym VPN. Pozostałe programy łączą się bezpośrednio.
- **Serwery innych osób.** Darmowe proxy należą do innych osób. Właściciel widzi, jakie strony otwierasz. Nie wpisuj tam haseł ani nie otwieraj banku.
- **Tylko HTTPS.** Przez darmowe proxy przechodzą wyłącznie adresy `https://` i `wss://`. Strony `http://` są blokowane, zamiast przesyłania ich jawnym tekstem.
- **WebRTC.** Podczas połączenia rozszerzenie ustawia `webRTCIPHandlingPolicy` na `disable_non_proxied_udp`, jeśli pozwala na to przeglądarka. Jeśli ustawienie blokuje polityka przeglądarki, WebRTC nadal może ujawnić Twój prawdziwy adres.
- **Etykiety krajów.** Zwykły plik `proxies.txt` nie zawiera kraju przy każdym wierszu. Jeśli metadane podają tylko liczbę proxy dla każdego kraju, rozszerzenie informuje o tym wprost.
- **Brak zbierania danych.** Żadne dane nie są zbierane ani wysyłane. Ustawienia pozostają w tej przeglądarce.

## Jeśli się nie udało

- **„Nie znaleziono działającego proxy”.** Rozszerzenie sprawdziło maksymalnie 12 adresów i wyłączyło proxy. Spróbuj wybrać inny kraj, kliknij **Odśwież listę** albo ponów próbę później.
- **„Nie można wczytać listy proxy”.** Ta sieć blokuje GitHub i jego kopie. Użyj **Moje proxy** albo **Lokalna brama**.
- **Proxy przestało działać podczas używania.** W przypadku darmowych proxy rozszerzenie próbuje kolejnego adresu i aktualizuje plakietkę (`...` podczas wyszukiwania, `WŁ.` po połączeniu, `X` po błędzie). Własne proxy i lokalna brama nie przełączają się na serwer innej osoby.
- **Bank albo lokalna strona nie działa.** Dodaj jej domenę do **Pomijaj proxy** i kliknij **Zapisz**.
- **Własne proxy z hasłem nie działa.** Sprawdź nazwa użytkownika i hasło, a następnie kliknij **Zezwól na logowanie do proxy**.
- **Potrzebujesz VPN dla całego komputera.** Użyj aplikacji Proxy Workbench na komputer: [Otwórz zablokowane strony jednym przyciskiem](connect.pl.md).

Nie udało się? Zapytaj AI albo napisz do [pomocy projektu](https://github.com/DavidVoitenko/proxy-workbench/discussions).
