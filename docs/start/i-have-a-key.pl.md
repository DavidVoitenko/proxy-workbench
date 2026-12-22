---
layout: guide
lang: pl
title: "Użyj własnego serwera lub proxy"
description: "Wklej link od usługi VPN, znajomej osoby albo z własnego serwera i połącz się."
entrance: expert
order: 30
---

# Użyj własnego serwera lub proxy

[English](i-have-a-key.md)

To nie jest konieczne: aplikacja znajdzie darmowe serwery również bez tego. Własny serwer działa pewniej i jest bezpieczniejszy, bo wiesz, kto nim zarządza.

Dostaniesz tekstowy link od usługi VPN, znajomej osoby albo z [własnego serwera](own-server.pl.md). Zaczyna się od `vless://`, `ss://`, `trojan://` lub podobnego zapisu. Niektórzy nazywają go kluczem. Link zaczynający się od `https://` może zawierać kilka serwerów.

**Potrzebny przycisk: Dodaj i połącz**

## Co zrobić

1. Skopiuj cały wiersz, od pierwszego do ostatniego znaku.
2. Otwórz Proxy Workbench i po lewej wybierz **Otwarty internet**. Nie masz jeszcze aplikacji? [Pobierz ją](https://davidvoitenko.github.io/proxy-workbench/download.pl.html) i [bezpiecznie otwórz](../download-warnings.md#if-your-system-warns-about-a-download).
3. Naciśnij **Mój serwer lub proxy**. Otworzy się duże pole.
4. Wklej link. Aplikacja pokaże, co rozpoznała.
5. Naciśnij **Dodaj i połącz**. Za pierwszym razem aplikacja pobierze też brakujący własny składnik, około 20 MB.
6. Gdy zobaczysz komunikat **Połączono**, otwórz stronę, która wcześniej się nie otwierała.

<img src="../assets/screenshots/open/own-server-added.webp" alt="Pole z wklejonym linkiem i przycisk Dodaj i połącz" width="440">

**Warto wiedzieć.** Właściciel serwera widzi, jakie strony otwierasz. Korzystaj więc z linków tylko od zaufanych osób i usług. Ten projekt niczego nie sprzedaje. Do przekazania linku nie potrzeba kodu z SMS-a ani hasła do banku. Kto o nie prosi, próbuje Cię oszukać.

## Kilka serwerów

- Możesz wkleić dowolną liczbę linków. Aplikacja wybierze najszybszy i przejdzie do następnego, gdy któryś przestanie działać.
- Własne serwery są zawsze używane przed darmowymi.
- Przy płatnym VPN aplikacja pokazuje pozostały transfer i datę wygaśnięcia, jeśli sprzedawca je podał.
- Chcesz przenieść je do telefonu? Zobacz instrukcje dla [Androida](phone-android.pl.md) i [iPhone’a](phone-iphone.pl.md).

## Jeśli się nie udało

- **Aplikacja nie rozpoznaje linku.** Brakuje jego części. Skopiuj go ponownie.
- **Dostałeś plik albo obraz z kodem QR.** Na telefonie użyj przycisku skanowania. Na komputerze poproś o link w postaci tekstu.
- **Żaden serwer nie odpowiada.** Serwer jest wyłączony albo zablokowany w Twojej sieci. Poproś sprzedawcę lub znajomą osobę o inny link.
- **Serwer odrzuca połączenie.** Link wygasł albo nie został opłacony. Poproś o nowy.
- **Masz proxy z loginem i hasłem.** Zobacz [własne proxy](own-proxy.pl.md).
