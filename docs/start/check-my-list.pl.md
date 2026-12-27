---
layout: guide
lang: pl
title: "Sprawdź własną listę proxy"
description: "Wklej swoją listę i zobacz, które proxy otwierają potrzebną Ci stronę."
entrance: proxies
order: 21
---

# Sprawdź własną listę proxy

[English](check-my-list.md)

Masz listę proxy i chcesz sprawdzić, które z nich otwierają potrzebną Ci stronę.

**Potrzebny przycisk: Szukaj**

## Co zrobić

1. Otwórz Proxy Workbench i wybierz po lewej **Źródła**. Nie masz jeszcze aplikacji? [Pobierz ją](https://proxyworkbench.com/download.pl.html) i [bezpiecznie otwórz](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Wyłącz **Wszystkie publiczne listy**. Aplikacja nie będzie wtedy dodawać proxy z publicznych list.
3. Otwórz **Więcej ustawień**. W sekcji **Dodaj własną listę** wklej proxy, po jednym w każdym wierszu. Mogą wyglądać tak: `203.0.113.5:8080` lub `socks5://203.0.113.5:1080`. Możesz też nacisnąć **↑ Wybierz plik TXT**.
4. Wybierz po lewej **Test**.
5. Wpisz adres strony, którą możesz sprawdzać.
6. Naciśnij **Szukaj**. Wiersz poniżej pokazuje liczbę działających proxy.
7. Naciśnij **Kopiuj**, aby je skopiować, albo wybierz po lewej **Proxy**, aby zobaczyć szybkość każdego proxy.

![Strona Źródła: publiczne listy w grupach, każda z przełącznikiem](../assets/screenshots/open/sources.webp)

## Proxy, które podszywają się pod strony

Niektóre darmowe proxy zamiast prawdziwej strony pokazują podrobioną kopię, aby odczytać to, co wpisujesz. Aplikacja szuka ich sama: każde proxy, które otworzyło Twoją stronę, prosi o certyfikaty dwóch znanych stron. Proxy z fałszywymi certyfikatami trafia do **Nieudane** z powodem „Podszywa się pod strony: pokazuje fałszywy certyfikat”. Nie używaj go nawet do stron bez hasła.

## Jeśli się nie udało

- **Twoje proxy wymagają loginu i hasła.** Ta lista ich nie przyjmuje. Użyj [własnego proxy](own-proxy.pl.md), aby się przez nie połączyć, albo sekcji [Moje proxy](../proxies/personal.md) (po angielsku), aby sprawdzić wiele proxy.
- **Aplikacja zatrzymała się na 20 proxy.** Na stronie **Test** otwórz **Więcej ustawień** i w polu **Zatrzymaj po znalezieniu** wpisz liczbę proxy na swojej liście.
- **Nic nie znaleziono.** Wybierz po lewej **Proxy**, otwórz **Więcej ustawień** i wybierz **Nieudane**, aby zobaczyć przyczyny. Jeśli wiersze nie zawierają protokołu, w sekcji **Źródła** otwórz **Więcej ustawień** i zaznacz **Próbuj HTTP, SOCKS4 i SOCKS5 dla adresów bez protokołu**.
- **Na liście są adresy, które nie należą do Ciebie.** Aplikacja pamięta adresy zebrane wcześniej.
- **Nie wszystko udało się sprawdzić na czas.** To szybkie sprawdzanie kończy się po trzech minutach. Przy długiej liście użyj pełnego formularza w **Więcej ustawień** na stronie **Test**. Wyjaśnia go [podręcznik](../program/manual.en.md#check) (po angielsku).
- **Nazwy po lewej są inne.** Jest włączony **Zaawansowany**. Naciśnij go u góry, aby wrócić do prostego widoku opisanego na tej stronie.

Coś nie działa? Zapytaj AI albo napisz do projektu na [Telegramie](https://t.me/david1799) lub [GitHubie](https://github.com/DavidVoitenko/proxy-workbench/discussions).
