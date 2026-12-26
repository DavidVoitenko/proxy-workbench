---
layout: guide
lang: pl
title: "Steruj Proxy Workbench z terminala"
description: "Łącz się, sprawdzaj stan i strony oraz rozłączaj się bez otwierania okna aplikacji."
entrance: expert
order: 35
---

# Steruj Proxy Workbench z terminala

[English](terminal-control.md)

Chcesz połączyć się, sprawdzić, czy dana strona się otwiera, i rozłączyć się z terminala bez otwierania okna albo sterować już działającym połączeniem.

W pakiecie Python polecenie brzmi `proxy-workbench`. Po instalacji z instalatora Windows jest to `proxy-workbench-cli`.

1. Zainstaluj raz składnik połączenia, jeśli go brakuje: `proxy-workbench unblock install`. Jeśli pobieranie jest zablokowane, przekaż zapisane archiwum Mihomo lub plik `.pwopen` przez `--file FILE`.
2. Opcjonalnie: zapisz własny klucz lub proxy poleceniem `proxy-workbench unblock add` (wklej wiersz i naciśnij Ctrl+D) albo `proxy-workbench unblock add --file FILE`. Pomiń ten krok w trybie automatycznym.
3. Połącz się i zostaw ten terminal otwarty:

   ```sh
   proxy-workbench unblock up --auto --system-proxy
   ```

   Dodaj `--agree`, aby zezwolić na publiczne serwery bez pytania, albo użyj `--own`, aby korzystać tylko z własnych kluczy. Bez `--system-proxy` otrzymasz jedynie lokalne proxy `127.0.0.1:PORT` (HTTP i SOCKS5). Dodaj `--try-minutes 5`, aby rozłączyć się automatycznie po pięciu minutach.
4. W drugim terminalu sprawdź stan i strony:

   ```sh
   proxy-workbench unblock status
   proxy-workbench unblock check example.com
   ```

   Bez nazwy strony `check` testuje usługi AI.
5. Rozłącz się, naciskając `Ctrl+C` w pierwszym terminalu albo uruchamiając `proxy-workbench unblock down` w innym terminalu.
6. Dla skryptów dodaj `--json` do `up`, `status`, `check` lub `down`.

## Jeśli się nie udało

- **Brakuje składnika (`core_missing`).** Najpierw uruchom `proxy-workbench unblock install` albo dodaj `--archive FILE` do `up`.
- **Brak zapisanych kluczy.** Uruchom `proxy-workbench unblock add` albo przekaż `--auto --agree` do `up`.
- **Inny terminal nie widzi połączenia.** Przekaż do obu poleceń ten sam katalog `--data FOLDER`.
- **Ustawienia sieci pozostały zmienione po awarii.** Uruchom `proxy-workbench unblock recover`.
- **Więcej opcji.** Zobacz [Wszystko o połączeniu](../vpn/connection-control.md) oraz [Serwer Linux bez ekranu](../vpn/linux-server.md).

Coś nie działa? Zapytaj AI albo napisz do projektu na [Telegramie](https://t.me/david1799) lub [GitHubie](https://github.com/DavidVoitenko/proxy-workbench/discussions).
