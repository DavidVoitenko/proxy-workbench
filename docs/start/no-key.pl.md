---
layout: guide
lang: pl
title: "Nie mam klucza ani serwera"
description: "Otwórz zablokowaną stronę za darmo: bez klucza, bez serwera i bez konta."
entrance: open
order: 3
---

# Nie mam klucza ani serwera

[English](no-key.md)

<!-- {% comment %} The site shows its own note about the version here. -->
> **Potrzebujesz wersji nowszej niż 3.3.3.** Numer Twojej wersji widać na dole strony aplikacji. Jeśli na [liście wydań](https://github.com/DavidVoitenko/proxy-workbench/releases) nie ma nic nowszego, tych przycisków nie ma jeszcze w aplikacji.
<!-- {% endcomment %} -->

Aplikacja próbuje sama otworzyć stronę, bez klucza i bez cudzego serwera. To nic nie kosztuje. Na jedne blokady to pomaga, na inne nie, więc trzeba spróbować.

**Potrzebny przycisk: Znajdź sposób**

## Co zrobić

1. Otwórz Proxy Workbench i wybierz po lewej **Otwarty internet**. Za pierwszym razem kliknij **Otwierać zablokowane strony**. Nie masz jeszcze aplikacji? [Pobierz ją](https://davidvoitenko.github.io/proxy-workbench/download.pl.html) i [bezpiecznie otwórz](../download-warnings.md#if-your-system-warns-about-a-download).
2. Kliknij **Nie mam klucza**. Otworzy się lista sposobów.
3. Kliknij **Otwórz stronę bez serwera** i wpisz adres strony.
4. Kliknij **Znajdź sposób**. Aplikacja wypróbuje po kolei kilka sposobów. Jeśli któryś zadziała, zobaczysz komunikat, który zaczyna się od słowa **Włączone.** Są w nim liczby: nie będą Ci potrzebne.
5. Pod komunikatem kliknij **Włącz dla przeglądarki i większości programów**. Za pierwszym razem aplikacja pobierze swój brakujący składnik, około 20 MB.
6. Poczekaj na napis **Połączono. Możesz otwierać strony**, a potem otwórz stronę.

<!-- screenshot: ../assets/screenshots/open/no-key-found.png | alt: Sposób na otwarcie strony znaleziony, widać przycisk „Włącz dla przeglądarki i większości programów” -->

Potrzebujesz jeszcze jednej strony? Powtórz dla niej kroki od 3 do 5. Wszystkie inne strony otwierają się bezpośrednio, jak wcześniej. Na koniec kliknij **Rozłącz**.

**Czego to nie ukrywa.** Strony nadal widzą Twój adres IP, a dostawca internetu widzi, na jakie strony wchodzisz. Adres IP to numer Twojego połączenia. Widać po nim dostawcę internetu i mniej więcej miasto, ale nie ulicę.

*Dla ciekawych:* wiele blokad rozpoznaje stronę po nazwie. Aplikacja wysyła tę nazwę w kawałkach i niektóre filtry jej nie zauważają.

## Jeśli się nie udało

**„Żaden sposób nie zadziałał dla tej strony”** oznacza, że potrzebny jest czyjś serwer. Próbuj po kolei.

- **Tor.** Bezpłatny i prywatny, ale wolny. Potrzebujesz programu Tor Browser ze strony [torproject.org](https://www.torproject.org/). Ta strona jest zablokowana? Wyślij słowo `windows` lub `osx` na adres gettor@torproject.org, a robot projektu Tor odeśle linki. Potem wróć, otwórz **Tor** na tej samej liście i kliknij **Włącz**. Gdy pojawi się napis, że Tor działa, kliknij duży przycisk **Połącz** u góry. Dostawca internetu może zauważyć, że używasz Tora, ale nie zobaczy, jakie strony otwierasz.
- **Bezpłatny klucz Cloudflare WARP.** Jest na dole strony, w sekcji **Więcej**. Przeczytaj warunki, zaznacz pole, kliknij **Pobierz klucz**, a potem **Połącz**. Sieci, które blokują VPN, często blokują także WARP.
- **Ktoś bliski lub znajomy za granicą.** Może [udostępnić Ci swój internet](help-relatives.pl.md).
- **[Własny serwer](own-server.pl.md).** Kosztuje, ale nikt inny z niego nie korzysta.
- **Serwery publiczne.** To ostateczność, bo prowadzą je obcy ludzie. Właściciel widzi, jakie strony otwierasz. Gdy korzystasz z takiego serwera, nigdy nie wpisuj haseł ani nie wchodź na stronę banku.

Jeśli otwierają się tylko strony banków i urzędów, przeczytaj [Otwierają się tylko dozwolone strony](allowed-sites-only.pl.md).

Nie udało się? Zapytaj AI albo napisz do [pomocy projektu](https://github.com/DavidVoitenko/proxy-workbench/discussions).
