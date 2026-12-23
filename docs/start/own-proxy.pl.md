---
layout: guide
lang: pl
title: "Połącz się przez własne proxy"
description: "Wklej wiadomość od sprzedawcy. Aplikacja sprawdzi proxy na wybranych stronach i połączy się."
entrance: open
order: 4
---

# Połącz się przez własne proxy

[English](own-proxy.md)

Kupione proxy: sprzedawca przysłał adres, port, login i hasło. Nie musisz przerabiać jego wiadomości. Aplikacja odczyta pojedynczy wiersz, tabelę, e-mail z danymi „Login: … Hasło: …” albo link z Telegrama.

**Potrzebny przycisk: Sprawdź i połącz**

## Na komputerze

1. Skopiuj wszystko, co przysłał sprzedawca.
2. Otwórz Proxy Workbench i po lewej wybierz **Internet**. Nie masz jeszcze aplikacji? [Pobierz ją](https://davidvoitenko.github.io/proxy-workbench/download.pl.html) i [bezpiecznie otwórz](../program/download-warnings.md#if-your-system-warns-about-a-download).
3. Naciśnij **Mam własne proxy** i wklej skopiowany tekst.
4. Naciśnij **Sprawdź i połącz**. Aplikacja rozpozna rodzaj proxy, sprawdzi, czy otwierają się przez nie strony, i połączy się.
5. Gdy zobaczysz komunikat **Połączono**, sprawdź kraj. Aplikacja powie Ci, jeśli różni się od kraju obiecanego przez sprzedawcę.

<img src="../assets/screenshots/open/own-proxy-checked.webp" alt="Wiadomość od sprzedawcy w polu, a pod nią przycisk Sprawdź i połącz" width="440">

## Na telefonie

- **Android:** w aplikacji [Workbench VPN](phone-android.pl.md) naciśnij **Więcej**, potem **Mój własny serwer lub proxy**. Wklej wiersz i naciśnij **Sprawdź i połącz**.
- **iPhone:** dodaj proxy na komputerze, a potem [przekaż je za pomocą kodu](phone-iphone.pl.md#3-z-własnym-proxy).

## Jeden adres czy kilka

- **Kilka proxy.** Wklej je wszystkie, każde w osobnym wierszu. Aplikacja wybierze najszybsze i przejdzie do następnego, jeśli przestanie działać. Jeśli żaden z Twoich serwerów ani proxy nie odpowiada, aplikacja zapyta, zanim użyje darmowego serwera.
- **Zawsze ten sam adres.** Otwórz **Wszystkie sposoby i ustawienia → Dla zaawansowanych → Moje serwery** i naciśnij **Użyj** obok jednego proxy. Aplikacja będzie używać właśnie tego adresu.
- **Nowy adres przy każdym połączeniu.** Ta opcja jest dla programów, nie dla przeglądarki: [jeden adres dla mojego programu](one-address.pl.md).
- **Sprawdź długą listę na swojej stronie.** Zobacz [sprawdź własną listę](check-my-list.pl.md).

**Warto wiedzieć.** Sprzedawca widzi, jakie strony otwierasz. Zwykłe proxy nie ukrywa tego również przed Twoją siecią.

## Jeśli się nie udało

- **„Nieprawidłowy login lub hasło”.** Skopiuj dane ponownie. Niektórzy sprzedawcy pozwalają na połączenie tylko z adresu podanego na koncie.
- **Proxy nie odpowiada.** Sprawdź na swoim koncie, czy jest opłacone i włączone.
- **Aplikacja pyta o rodzaj proxy.** Znajdź w wiadomości od sprzedawcy oznaczenie HTTP, HTTPS albo SOCKS5 i wybierz je.
- **SOCKS4.** VPN nie obsługuje tego starszego rodzaju. Poproś sprzedawcę o SOCKS5.
- **Strona odrzuca ten adres.** Wiele osób używa tego samego proxy. Poproś o inny adres.

Nie udało się? Zapytaj AI albo napisz do [pomocy projektu](https://github.com/DavidVoitenko/proxy-workbench/discussions).
