---
layout: guide
lang: pl
title: "Znajdź działające darmowe proxy"
description: "Zbierz darmowe proxy z publicznych list i zostaw tylko te, które otwierają potrzebną Ci stronę."
entrance: proxies
order: 20
---

# Znajdź działające darmowe proxy

[English](find-free-proxies.md)

Proxy to komputer innej osoby, który przekazuje Twoje zapytania dalej. Strona widzi wtedy jego adres zamiast Twojego. Na publicznych listach są tysiące darmowych proxy, ale większość nie działa. Aplikacja sprawdza je i zostawia te, które działają.

Aplikacja zaczyna od listy sprawdzonej kilka godzin wcześniej, a gdy jej brakuje, pobiera inne publiczne listy. W obu przypadkach aplikacja jeszcze raz sprawdza każde proxy na Twoim urządzeniu.

> **Chcesz tylko otworzyć zablokowane strony?** [Naciśnij jeden przycisk](connect.pl.md). To prostsze i szybsze.

Działa to na komputerze i [na telefonie z Androidem](#na-telefonie-z-androidem).

**Potrzebny przycisk: Szukaj**

## Co zrobić

1. Otwórz Proxy Workbench i wybierz po lewej **Test**. Nie masz jeszcze aplikacji? [Pobierz ją](https://proxyworkbench.com/download.pl.html) i [bezpiecznie otwórz](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Wpisz stronę, którą proxy mają otwierać, albo zostaw pole puste. Sprawdzaj tylko strony, które możesz sprawdzać.
3. Naciśnij **Szukaj**. Wiersz poniżej pokazuje liczbę znalezionych proxy, na przykład **Znaleziono 7 / 20**. Wyszukiwanie trwa do trzech minut.
4. Naciśnij **Kopiuj**. Działające adresy zostaną skopiowane do schowka, po jednym w każdym wierszu.
5. W ustawieniach proxy swojego programu wklej jeden z adresów albo całą listę, jeśli program obsługuje listy. Możesz też pozwolić aplikacji przełączać je za Ciebie: [Jeden adres do mojego programu](one-address.pl.md).

![Aplikacja znalazła działające proxy](../assets/screenshots/open/quick-start-found.pl.webp)

## Na telefonie z Androidem

1. W aplikacji [Workbench VPN](phone-android.pl.md) naciśnij **Więcej**, a potem **Darmowe proxy**.
2. Naciśnij **Znajdź proxy**. Pierwsze zwykle pojawiają się w ciągu dziesięciu sekund. Wyszukiwanie kończy się po znalezieniu 30 proxy, po czterech minutach albo po opuszczeniu strony.
3. Potrzebujesz proxy z konkretnego kraju albo tylko **HTTP** lub **SOCKS5**? Wybierz odpowiednią opcję nad listą.
4. Naciśnij proxy, aby skopiować jego adres lub połączyć się przez nie. **Kopiuj wszystko** kopiuje całą listę.

**Warto wiedzieć.** Darmowe proxy prowadzą nieznane osoby. Nigdy nie wpisuj przez nie haseł ani nie otwieraj strony swojego banku.

## Jeśli się nie udało

- **Znaleziono niewiele proxy albo nie znaleziono żadnego.** Otwórz **Więcej ustawień**, wyczyść pole **Kraje**, zaznacz **Wszystkie aktywne źródła** i naciśnij ponownie **Szukaj**.
- **Proxy nie otwierają Telegrama ani YouTube.** Otwórz **Więcej ustawień**, wybierz Telegram lub YouTube w polu **Do czego potrzebujesz proxy?** i wyszukaj ponownie.
- **Są wolne albo strony biorą Cię za robota.** Zaznacz **Tylko szybkie** albo **Tylko czyste** pod przyciskiem **Szukaj**, a potem wyszukaj ponownie. Wyszukiwanie potrwa dłużej.
- **„Usługa niedostępna”.** Strona nie odpowiada albo prosi o odczekanie. Sprawdź jej adres i spróbuj później.
- **Godzinę temu działały, a teraz nie.** Darmowe proxy często tak działają. Sprawdź je ponownie tuż przed użyciem.
- **Chcesz wiedzieć, dlaczego proxy nie działa.** Wybierz po lewej **Proxy**, otwórz **Więcej ustawień** i wybierz **Nieudane**.
- **Podczas wyszukiwania domowy internet działa wolniej.** Wiele połączeń naraz obciąża router. Gdy router odrzuca połączenia, aplikacja zwalnia. Poczekaj na zakończenie wyszukiwania.
- **Nazwy po lewej są inne.** Jest włączony **Zaawansowany**. Naciśnij go u góry, aby wrócić do prostego widoku opisanego na tej stronie.

Coś nie działa? Zapytaj AI albo napisz do projektu na [Telegramie](https://t.me/david1799) lub [GitHubie](https://github.com/DavidVoitenko/proxy-workbench/discussions).
