---
layout: guide
lang: pl
title: "Mam klucz: jak się połączyć"
description: "Wklej otrzymany klucz, kliknij jeden przycisk i otwórz zablokowane strony."
entrance: open
order: 2
---

# Mam klucz: jak się połączyć

[English](i-have-a-key.md)

<!-- {% comment %} The site shows its own note about the version here. -->
> **Potrzebujesz wersji nowszej niż 3.3.3.** Numer Twojej wersji widać na dole strony aplikacji. Jeśli na [liście wydań](https://github.com/DavidVoitenko/proxy-workbench/releases) nie ma nic nowszego, tych przycisków nie ma jeszcze w aplikacji.
<!-- {% endcomment %} -->

Klucz to linijka tekstu, dzięki której Twój komputer może korzystać z serwera w innym kraju. Zablokowane strony otwierają się wtedy przez ten serwer. Klucz dostaniesz z usługi VPN, od znajomego albo z [własnego serwera](own-server.pl.md).

**Potrzebny przycisk: Połącz**

## Co zrobić

1. Otwórz Proxy Workbench i wybierz po lewej **Otwarty internet**. Za pierwszym razem kliknij **Otwierać zablokowane strony**. Nie masz jeszcze aplikacji? [Pobierz ją](https://davidvoitenko.github.io/proxy-workbench/download.pl.html) i [bezpiecznie otwórz](../download-warnings.md#if-your-system-warns-about-a-download).
2. Skopiuj cały klucz, od pierwszej do ostatniej litery. Zaczyna się od `vless://`, `ss://`, `trojan://` lub podobnie.
3. Wklej go do dużego pola i kliknij **Dodaj klucz**. Pojawi się duży zielony przycisk. Może to być też proxy, zapisane tak, jak podał je sprzedawca: `adres:port:login:hasło`, tabela albo wiersze typu „Login: …”.
4. Kliknij go. Jest na nim napis **Połącz**. Za pierwszym razem będzie to **Pobierz i połącz**: aplikacja pobiera wtedy swój brakujący składnik, około 20 MB. To normalne.
5. Poczekaj na napis **Połączono. Możesz otwierać strony**.
6. Otwórz stronę, która wcześniej się nie otwierała.

<!-- screenshot: ../assets/screenshots/open/key-connected.png | alt: Napis w aplikacji: Połączono. Możesz otwierać strony -->

**Gdy skończysz, zawsze kliknij Rozłącz.** Na czas połączenia aplikacja zmienia ustawienia sieci w komputerze. Jeśli po awarii lub przerwie w dostawie prądu nie masz internetu, uruchom aplikację: przywróci ustawienia. Jeśli zobaczysz **Przywróć ustawienia**, kliknij ten przycisk. Zrób zdjęcie tego akapitu: bez internetu go nie otworzysz. Aplikacja została zamknięta bez rozłączenia? Przy następnym uruchomieniu połączy się sama.

> Właściciel serwera może widzieć, jakie strony otwierasz. Używaj kluczy tylko od osób i usług, którym ufasz.
>
> Ten projekt nie sprzedaje ani nie rozsyła kluczy. Żeby dać Ci klucz, nikt nie potrzebuje kodu z SMS-a ani hasła do Twojego banku. Kto o nie prosi, ten jest oszustem.

## Jeśli się nie udało

- **Masz link, który zaczyna się od `https://`.** Jeśli ktoś dał Ci go jako klucz, to jest subskrypcja: wklej ją tak samo, zawiera od razu kilka kluczy. Adres zwykłej strony tu nie pasuje.
- **„To nie wygląda na klucz”.** Brakuje części klucza. Skopiuj go jeszcze raz.
- **„Żaden klucz nie odpowiedział”.** Serwer jest wyłączony lub zablokowany. Poproś o inny klucz albo [sprawdź, co blokuje sieć](site-does-not-open.pl.md).
- **„Składnik do połączenia się nie pobrał”.** Pochodzi z serwisu GitHub, a Twoja sieć może go blokować. Spróbuj innej sieci, na przykład internetu komórkowego z telefonu.
- **Mac prosi o hasło.** Niektóre Maki robią to przed zmianą ustawień sieci. To okno należy do systemu, a aplikacja nie widzi hasła.
- **Bank lub strona urzędu nie chce się otworzyć.** Gdy korzystasz z takiej strony, wyłącz połączenie: kliknij **Rozłącz**. Żeby następnym razem tego uniknąć, otwórz **Klucze i ustawienia**, a potem **Które strony idą przez połączenie**. Wybierz **Wszystkie oprócz**, wpisz adres tej strony i kliknij **Zapisz**.
- **Jeden z programów nadal niczego nie otwiera.** Słowo „Połączono” dotyczy przeglądarek i większości programów. Niektóre pomijają ustawienia komputera i łączą się z internetem bez klucza, tak jak wcześniej. Otwórz **Szczegóły** i wpisz podany tam **Adres lokalny** w ustawieniach proxy tego programu.

Nie udało się? Zapytaj AI albo napisz do [pomocy projektu](https://github.com/DavidVoitenko/proxy-workbench/discussions).
