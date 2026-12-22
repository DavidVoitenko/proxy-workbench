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

Kupione proxy albo proxy z pracy możesz wkleić bez przerabiania wiadomości od sprzedawcy. Aplikacja odczyta pojedynczy wiersz, tabelę, e-mail z danymi „Login: … Hasło: …” albo link z Telegrama.

**Potrzebny przycisk: Dodaj i połącz**

## Na komputerze

1. Skopiuj wszystko, co przysłał sprzedawca.
2. Otwórz Proxy Workbench i po lewej wybierz **Otwarty internet**. Nie masz jeszcze aplikacji? [Pobierz ją](https://davidvoitenko.github.io/proxy-workbench/download.pl.html) i [bezpiecznie otwórz](../download-warnings.md#if-your-system-warns-about-a-download).
3. Naciśnij **Mój serwer lub proxy** i wklej skopiowany tekst.
4. Naciśnij **Dodaj i połącz**. Aplikacja rozpozna rodzaj proxy, sprawdzi, czy otwierają się przez nie strony, i połączy się.
5. Gdy zobaczysz komunikat **Połączono**, sprawdź kraj. Aplikacja powie Ci, jeśli różni się od kraju obiecanego przez sprzedawcę.

<img src="../assets/screenshots/open/own-proxy-checked.webp" alt="Wklejone proxy po sprawdzeniu, z krajem i czasem odpowiedzi" width="440">

## Na telefonie

- **Android:** w aplikacji [Workbench VPN](phone-android.pl.md) naciśnij **Więcej**, potem **Mój serwer** i **Masz proxy?**.
- **iPhone:** dodaj proxy na komputerze, a potem [przekaż je za pomocą kodu](phone-iphone.pl.md#1-z-własnym-serwerem).

## Jeden adres czy kilka

- **Kilka proxy.** Wklej je wszystkie, każde w osobnym wierszu. Aplikacja wybierze najszybsze i przejdzie do następnego, jeśli przestanie działać.
- **Zawsze ten sam adres.** W sekcji **Wszystkie sposoby i ustawienia → Wybierz lub sprawdź moje klucze** wybierz jedno proxy. Aplikacja będzie używać właśnie tego adresu.
- **Nowy adres przy każdym połączeniu.** Ta opcja jest dla programów, nie dla przeglądarki: [jeden adres dla mojego programu](one-address.pl.md).
- **Sprawdź długą listę na swojej stronie.** Zobacz [sprawdź własną listę](check-my-list.pl.md).

**Warto wiedzieć.** Sprzedawca widzi, jakie strony otwierasz. Zwykłe proxy nie ukrywa tego również przed Twoją siecią.

## Jeśli się nie udało

- **„Nieprawidłowy login lub hasło”.** Skopiuj dane ponownie. Niektórzy sprzedawcy pozwalają na połączenie tylko z adresu podanego na koncie.
- **Proxy nie odpowiada.** Sprawdź na swoim koncie, czy jest opłacone i włączone.
- **Aplikacja pyta o rodzaj proxy.** Znajdź w wiadomości od sprzedawcy oznaczenie HTTP, HTTPS albo SOCKS5 i wybierz je.
- **SOCKS4.** VPN nie obsługuje tego starszego rodzaju. Poproś sprzedawcę o SOCKS5.
- **Strona odrzuca ten adres.** Wiele osób używa tego samego proxy. Poproś o inny adres.
