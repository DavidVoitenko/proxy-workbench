---
layout: guide
lang: pl
title: "Dla zaawansowanych: podłącz własny serwer"
description: "Wklej link do własnego serwera, VLESS, Shadowsocks, Trojan i innych usług, a potem się połącz."
entrance: expert
order: 30
---

# Dla zaawansowanych: podłącz własny serwer

[English](i-have-a-key.md)

Nie musisz tego robić, aby zacząć: [jedno naciśnięcie](connect.pl.md) wystarczy, by aplikacja sama znalazła darmowe serwery. Masz kupiony VPN? Użyj jego aplikacji. Ta strona jest dla osób, które prowadzą własny serwer.

Serwer daje Ci link zaczynający się od `vless://`, `vmess://`, `ss://`, `trojan://`, `hysteria2://`, `tuic://`, `anytls://` lub `wireguard://`. Link zaczynający się od `https://` może zawierać kilka serwerów. Nie masz jeszcze serwera? [Aplikacja go skonfiguruje](own-server.pl.md).

**Potrzebny przycisk: Sprawdź i połącz**

## Co zrobić

1. Skopiuj cały wiersz, od pierwszego do ostatniego znaku.
2. Otwórz Proxy Workbench i po lewej wybierz **Internet**. Nie masz jeszcze aplikacji? [Pobierz ją](https://davidvoitenko.github.io/proxy-workbench/download.pl.html) i [bezpiecznie otwórz](../program/download-warnings.md#if-your-system-warns-about-a-download).
3. Naciśnij **Mam własne proxy**. Otworzy się pole, w którym można wkleić również link do serwera.
4. Wklej link. Aplikacja pokaże, co rozpoznała.
5. Naciśnij **Sprawdź i połącz**. Za pierwszym razem aplikacja pobierze też brakujący własny składnik, około 20 MB.
6. Gdy zobaczysz komunikat **Połączono**, otwórz stronę, która wcześniej się nie otwierała.

<img src="../assets/screenshots/open/own-server-added.webp" alt="Pole z wklejonym linkiem i przyciskiem Sprawdź i połącz" width="440">

**Warto wiedzieć.** Firma hostingowa widzi, dokąd kierowany jest ruch przez Twój serwer. Link otwiera dostęp do serwera, więc zachowaj go dla siebie.

## Kilka serwerów

- Możesz wkleić dowolną liczbę linków. Aplikacja wybierze najszybszy i przejdzie do następnego, gdy któryś przestanie działać.
- Własne serwery są zawsze używane przed darmowymi.
- Link `https://` pokazuje też, ile transferu zostało i kiedy się skończy, jeśli serwer udostępnia te informacje.
- Chcesz przenieść je do telefonu? Zobacz instrukcje dla [Androida](phone-android.pl.md) i [iPhone’a](phone-iphone.pl.md).

## Jeśli się nie udało

- **Aplikacja nie rozpoznaje linku.** Brakuje jego części. Skopiuj go ponownie.
- **Masz plik albo obraz z kodem QR.** Na telefonie z Androidem naciśnij **Więcej**, potem **Moje własne proxy** i **Zeskanuj kod QR**. Na komputerze wklej link jako tekst. Plik z końcówką `.pwopen` otworzysz w tym samym miejscu: naciśnij **Co jeszcze pasuje**, a potem **Otwórz plik**.
- **Żaden serwer nie odpowiada.** Serwer jest wyłączony albo zablokowany w tej sieci. Sprawdź go w panelu firmy hostingowej albo [skonfiguruj ponownie](own-server.pl.md).
- **Serwer odrzuca połączenie.** Link jest nieaktualny. Pobierz nowy z serwera.
- **Masz proxy z loginem i hasłem.** Zobacz [własne proxy](own-proxy.pl.md).

Nie udało się? Zapytaj AI albo napisz do [pomocy projektu](https://github.com/DavidVoitenko/proxy-workbench/discussions).
