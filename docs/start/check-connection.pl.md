---
layout: guide
lang: pl
title: "Sprawdź szybkość i adres"
description: "Jednym przyciskiem sprawdzisz szybkość serwera, to, jak strony widzą jego adres, i czy coś omija VPN."
entrance: open
order: 13
---

# Sprawdź szybkość i adres

[English](check-connection.md)

Masz połączenie i chcesz sprawdzić, czy serwer jest dobry? Jeden przycisk odpowiada na trzy pytania: czy działa szybko, czy strony akceptują jego adres i czy coś omija VPN.

**Potrzebny przycisk: Szybkość i czystość**

## Sprawdź połączenie w tej przeglądarce

Otwórz stronę [Czy VPN działa?](https://proxyworkbench.com/vpn-check.pl.html). Przycisk **Sprawdź dokładniej** jest opcjonalny. Sprawdza on DNS przez bash.ws, WebRTC przez Cloudflare STUN oraz Twój widoczny adres przez Cloudflare. Te usługi widzą adres użyty podczas testu. Aby zakończyć, zamknij stronę. Wynik w przeglądarce nie potwierdza, jak łączy się inna aplikacja.

Na komputerze oznaczenie **Na podstawie adresu wyjściowego** znaczy, że aplikacja sprawdziła adres widziany przez strony. **Z listy** oraz **Na podstawie nazwy lub adresu serwera** to tylko wskazówki. Zwróć uwagę na czas sprawdzenia. **Jeszcze niesprawdzony** oznacza brak pomiaru.

## Na komputerze

1. Otwórz Proxy Workbench i wybierz po lewej **Internet**. Nie masz jeszcze aplikacji? [Pobierz ją](https://proxyworkbench.com/download.pl.html) i [bezpiecznie otwórz](../program/download-warnings.md#if-your-system-warns-about-a-download). Naciśnij **Połącz**.
2. Naciśnij **Szybkość i czystość**. Trzy karty wypełnią się po kolei, zwykle w mniej niż pół minuty.
3. Wynik na karcie jest zły? Naciśnij na niej **Inny serwer**. Aplikacja przejdzie do następnego i ponowi sprawdzanie.

<img src="../assets/screenshots/open/speed-check.pl.webp" alt="Trzy karty: szybkość, czystość adresu i wycieki" width="440">

## Na telefonie z Androidem

1. W [Workbench VPN](phone-android.pl.md) poczekaj, aż pojawi się **Połączono**, a potem naciśnij **Więcej** i **Szybkość i adres**. Tę samą stronę otwiera karta z ruchem na stronie głównej.
2. Naciśnij **Sprawdź**. Zajmie to około pół minuty i zużyje do 25 MB. Przy internecie komórkowym aplikacja najpierw zapyta o zgodę.
3. Zły wynik? Naciśnij **Inny serwer** i wybierz inny kraj lub serwer.

## Co oznaczają wyniki

- **Szybkość.** Najwyższa ocena wystarczy do filmów 4K, **Dobrze** do filmów HD, **Wolno** tylko do stron i wiadomości.
- **Czysty adres.** Czy adres serwera jest na czarnych listach i czy strony rozpoznają VPN? Przy darmowym serwerze często tak: ChatGPT i sklepy mogą wtedy prosić o potwierdzenie, że nie jesteś robotem. Jest na czarnej liście? Wybierz inny serwer.
- **Wycieki.** Czy strony mogą zobaczyć Twój adres z pominięciem VPN? **Wyciek**: połącz się ponownie. Nadal występuje? Wybierz inny serwer.
- **Nie udało się sprawdzić, wynik niejasny, niesprawdzony.** To nie znaczy, że serwer jest wadliwy: usługa nie odpowiedziała albo dwie usługi podały różne wyniki. Spróbuj później.

**Warto wiedzieć.** Czysty adres nie znaczy, że nieznajomy jest godny zaufania. Nie wpisuj haseł ani danych bankowych przez darmowe serwery. Aplikacja pyta zewnętrzne usługi o adres serwera. Które, opisano na stronie [Prywatność](../privacy.md).

## Jeśli się nie udało

- **Wszystko działa wolno, niezależnie od serwera.** Rozłącz się i sprawdź ponownie. Aplikacja zmierzy wtedy szybkość zwykłego internetu.
- **Strona odmawia dostępu, chociaż adres jest czysty.** Może blokować wszystkie adresy centrów danych. Częściej pomaga [własne proxy](own-proxy.pl.md) z domowym adresem.
- **Rozmowy w przeglądarce.** Sprawdzanie na telefonie nie wykryje wycieków wewnątrz przeglądarki. Na komputerze test obejmuje tylko tę przeglądarkę, w której go otworzysz.

Coś nie działa? Zapytaj AI albo napisz do projektu na [Telegramie](https://t.me/david1799) lub [GitHubie](https://github.com/DavidVoitenko/proxy-workbench/discussions).
