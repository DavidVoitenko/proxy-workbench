---
layout: guide
lang: pl
title: "Wybierz kraj"
description: "Wybierz darmowy serwer w potrzebnym kraju na komputerze albo telefonie z Androidem."
entrance: open
order: 5
---

# Wybierz kraj

[English](choose-country.md)

Niektóre strony otwierają się tylko dla osób z wybranych krajów. Wybierz kraj, a aplikacja poszuka tam darmowego serwera. Połączy się dopiero wtedy, gdy strony naprawdę zobaczą ten kraj. Zobacz, co działa teraz, na [liście krajów na żywo](free-vpn-by-country.pl.md).

**Potrzebny przycisk: Kraj**

## Na komputerze

1. Otwórz Proxy Workbench i wybierz po lewej **Internet**. Nie masz jeszcze aplikacji? [Pobierz ją](https://proxyworkbench.com/download.pl.html) i [bezpiecznie otwórz](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Naciśnij **Kraj**. Masz już połączenie? Naciśnij kartę z nazwą kraju.
3. Wpisz nazwę kraju po polsku albo po angielsku. Wystarczą też jego dwie litery.
4. Naciśnij nazwę kraju. Aplikacja sprawdzi tamtejsze serwery; może to potrwać do minuty. Obecne połączenie pozostanie do tego czasu włączone.
5. Gdy zobaczysz **Połączono**, otwórz stronę.

Strzałka obok kraju otwiera jego stronę. Zobaczysz tam do 50 znalezionych serwerów, ich szybkość i czas ostatniego sprawdzenia. Naciśnij serwer, aby się z nim połączyć, gwiazdkę, aby aplikacja wypróbowała go najpierw, albo przekreślone kółko, aby już go nie używać. **Szukaj więcej** nie przerywa połączenia. Ikona proxy obok kraju oraz **Proxy z tego kraju** na jego stronie otwierają sekcję **Proxy** z wybranym tym krajem; jeśli lista jest pusta, aplikacja zaproponuje rozpoczęcie wyszukiwania.

<img src="../assets/screenshots/open/countries.pl.webp" alt="Lista krajów z szybkością każdego z nich" width="440">

## Na telefonie z Androidem

1. Otwórz [Workbench VPN](phone-android.pl.md) i naciśnij u dołu **Kraje**.
2. Znajdź kraj i go wybierz. Kraj pod nagłówkiem **Jeszcze nie sprawdzono** działa tak samo.
3. Poczekaj. Zobaczysz, ile serwerów z tego kraju już sprawdzono. Obecne połączenie pozostanie aktywne, aż aplikacja znajdzie nowy serwer.
4. Gdy zobaczysz **Połączono**, otwórz stronę.

**Kolejność listy.** Nad krajami wybierz **Najszybsze**, **Nazwa**, **Najwięcej** lub **Region**.

**Wszystkie serwery z kraju.** Naciśnij kraj, z którym jesteś połączony, aby zobaczyć do 20 znalezionych serwerów, ich szybkość i czas ostatniego sprawdzenia. Naciśnij serwer, aby się z nim połączyć. Trzy kropki obok pokazują, jakie strony otwierają się przez ten serwer, pozwalają oznaczyć go gwiazdką lub wyłączyć. Za mało serwerów? Naciśnij **Znajdź tu więcej serwerów**. Połączenie pozostanie aktywne.

**Dlaczego przybywa krajów.** Część serwerów jest już w aplikacji, a duże listy są pobierane po pierwszym połączeniu. Dlatego w pierwszych minutach lista rośnie. Więcej informacji znajdziesz w aplikacji, na dole sekcji **Kraje**, pod nagłówkiem **Jak to działa**.

## Co pokazuje lista

- **Na listach.** Ile serwerów podaje, że znajduje się w tym kraju. Nie wiadomo jeszcze, ile z nich działa.
- **Działające.** Ile serwerów otworzyło już strony na Twoim komputerze lub telefonie.
- **Paski.** Im więcej pasków, tym szybciej odpowiadają serwery z tego kraju. Serwer już działał, a aplikacja sprawdziła, że naprawdę znajduje się w tym kraju.
- **Poszukamy tam serwera.** Dzisiejsze listy nie wymieniają żadnego serwera w tym kraju. Naciśnij ten kraj na komputerze, a aplikacja poszuka jeszcze raz. Telefon nie pokazuje takich krajów.
- **Gwiazdka.** Telefon lub komputer najpierw próbuje połączyć się z oznaczonym serwerem. To Ty go wybierasz.

Nie chcesz nigdy łączyć się przez konkretny kraj, na przykład swój? Na komputerze naciśnij na końcu listy **Nie łącz przez…** i zaznacz go.

Aby aplikacja znów wybrała kraj, wybierz **Najszybszy** (na komputerze i na telefonie z Androidem).

**Warto wiedzieć.** Serwerami zarządzają nieznajomi i widzą, jakie strony otwierasz. Nie wpisuj przez nie haseł ani nie otwieraj banku.

## Jeśli się nie udało

- **Nie znaleziono tam działającego serwera.** Naciśnij **Szukaj dalej** (tak samo na telefonie z Androidem). Możesz też wybrać sąsiedni kraj, w którym serwery teraz działają.
- **Serwer działa wolno.** Naciśnij **Inny serwer**, aby wypróbować kolejny w tym samym kraju.
- **Codziennie potrzebujesz jednego kraju.** Darmowe serwery znikają i pojawiają się ponownie. [Własne proxy](own-proxy.pl.md) w tym kraju działa pewniej.

Coś nie działa? Zapytaj AI albo napisz do projektu na [Telegramie](https://t.me/david1799) lub [GitHubie](https://github.com/DavidVoitenko/proxy-workbench/discussions).
