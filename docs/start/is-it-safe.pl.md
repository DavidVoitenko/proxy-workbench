---
layout: guide
lang: pl
title: "Czy to jest bezpieczne?"
description: "Kto widzi otwierane strony, co można robić przez serwer nieznajomego i co zrobić po wpisaniu hasła."
entrance: both
order: 15.5
---

# Czy to jest bezpieczne?

[English](is-it-safe.md)

Serwer nieznajomego nadaje się do stron i filmów. Nie używaj go do haseł, banku, pracy ani dokumentów.

Darmowymi serwerami i proxy zarządzają nieznajomi. Nie znamy ich i nie możemy za nich ręczyć. Aplikacja pobiera adresy z publicznych list w internecie. Nie wiadomo, dlaczego ktoś udostępnił swój serwer wszystkim. Może się nawet zdarzyć, że proxy jest otwarte przez pomyłkę.

## Kto co widzi

| Sposób połączenia | Kto widzi otwierane strony | Do czego się nadaje | Do czego się nie nadaje |
| --- | --- | --- | --- |
| **Bezpłatny serwer** | Jego właściciel, czyli nieznajomy. Widzi też Twój adres. | Strony i filmy bez logowania | Hasła, bank, praca, dokumenty, torrenty |
| **Darmowe proxy** | Właściciel, czyli nieznajomy, który widzi też Twój adres. Również operator internetu: połączenie z proxy zwykle nie jest szyfrowane. | Publiczne strony i sprawdzanie, jak strona wygląda w innym kraju | Hasła, bank, praca, dokumenty, torrenty |
| **Płatne proxy lub VPN** | Sprzedawca. Widzi też Twój adres i zazwyczaj wie, kto zapłacił. Przy proxy bez szyfrowania widzi go również operator internetu. | Wszystko, czemu ufasz na tyle, by powierzyć to sprzedawcy | Bank i dokumenty, chyba że ufasz sprzedawcy |
| [**Własny serwer**](own-server.pl.md) | Firma hostingowa widzi, dokąd trafiają dane z serwera, i zwykle wie, kto płaci. Nie ma tam nieznajomych. | Konta, poczta i codzienne sprawy. Bank może zablokować adres serwera. | Udostępnianie go nieznajomym: ich działania będą wyglądać tak, jakby to Ty je wykonał |
| **Bez serwera** | Jak zwykle, operator internetu. | Wszystko w zwykłym internecie, również bank | Ukrywanie adresu: strony go widzą |

Klucz udostępniony wszystkim na czacie lub kanale też daje darmowy serwer: zarządza nim nieznajomy. Aplikacja nie odróżni takiego klucza od własnego i traktuje go jak Twój.

Darmowy klucz WARP działa inaczej: właścicielem połączenia jest firma Cloudflare, która również widzi Twój adres.

Dlaczego torrenty się nie nadają: każda osoba udostępniająca ten sam plik widzi adres serwera, a jego właściciel dostaje skargi. Program do torrentów może też ominąć połączenie i pokazać Twój własny adres.

## Co Cię chroni

- **Szyfrowanie stron: `https://`.** Właściciel serwera widzi nazwę strony, ale nie treść, którą czytasz lub wpisujesz. Stronę oznaczoną przez przeglądarkę jako „Niezabezpieczona” można odczytać i zmienić. Jeśli przeglądarka ostrzega o certyfikacie, zamknij stronę.
- **Sprawdzanie certyfikatów.** Przed połączeniem aplikacja otwiera przez serwer prawdziwą stronę i sprawdza jej certyfikat. Nie korzysta z serwera, który go podmienia.
- **Strony bez szyfrowania.** Aplikacja nie przepuszcza przez znalezione darmowe serwery i proxy zwykłych stron `http://`: właściciel mógłby je czytać i zmieniać. Na telefonie możesz na to zezwolić do czasu rozłączenia: **Więcej → Dla zaawansowanych → Co jest teraz chronione**. Strony otwierają się przez klucz dodany samodzielnie.
- **Dwa serwery.** Połączenie może przechodzić kolejno przez dwa serwery. Pierwszy widzi Twój adres, ale nie strony; drugi widzi strony, ale nie Twój adres. Działa to wolniej. Nie pomaga, jeśli oba serwery należą do jednej osoby albo drugi jest proxy bez szyfrowania.

## Czego aplikacja nie potrafi

- Sprawdzić, kto zarządza darmowym serwerem i co zapisuje. Test pokazuje, że serwer działa, ale nie potwierdza, że można mu ufać.
- Sprawdzić każdej strony. Serwer może podrobić stronę, której nie sprawdzono. Wtedy ostrzeże Cię tylko przeglądarka.
- Nadzorować proxy skopiowanego do innego programu. Te testy tam nie działają.
- Ukryć Cię przed stroną, na której się zalogujesz.
- Ochronić przed wirusem w pliku ani fałszywą stroną.
- Ukryć przed operatorem internetu, że używasz VPN.

## Jeśli już coś wpiszesz przez serwer nieznajomego

1. Rozłącz się. Resztę zrób przez zwykły internet. Jeśli strona się wtedy nie otwiera, skorzystaj z własnego serwera albo z VPN, któremu ufasz.
2. Zmień hasło na tej stronie i wszędzie tam, gdzie używasz tego samego.
3. Włącz logowanie dwuetapowe: hasło i kod.
4. W ustawieniach konta wyloguj wszystkie pozostałe urządzenia.
5. Chodzi o kartę? Zadzwoń do banku pod numer wydrukowany na karcie.

Jeśli adres strony był prawidłowy, a przeglądarka nie oznaczyła jej jako „Niezabezpieczona” ani nie wyświetliła ostrzeżenia, najpewniej nikt nie zobaczył hasła. Mimo to warto je zmienić.

## Za co odpowiadasz

- **Prawo.** Przepisy dotyczące VPN i proxy różnią się w zależności od kraju. Sprawdź te, które obowiązują u Ciebie. Odpowiadasz za sposób korzystania z aplikacji.
- **Serwery innych osób.** Nie przeprowadzaj przez nie ataków, nie rozsyłaj spamu, nie włamuj się i nie pobieraj ogromnych plików. Korzystają z nich też inni.
- **Brak gwarancji.** Aplikacja jest darmowa i nie ma gwarancji, zgodnie z licencjami: [na komputer](https://github.com/DavidVoitenko/proxy-workbench/blob/main/LICENSE) i [na Androida](https://github.com/DavidVoitenko/proxy-workbench/blob/main/native/android-vpn/LICENSE). Ta strona nie jest poradą prawną.

## Gdzie znaleźć tę stronę w aplikacji

- **Na komputerze:** **Internet → Wszystkie sposoby i ustawienia → Czy to bezpieczne?** Ten sam odnośnik jest w pytaniu przed darmowymi serwerami i pod listą proxy.
- **Na telefonie z Androidem:** **Więcej → Pomoc → Czy to bezpieczne?**

Nie chcesz korzystać z serwerów nieznajomych? Wybierz [proxy lub VPN od zaufanej osoby](i-have-a-key.pl.md) albo skonfiguruj [własny serwer](own-server.pl.md). Informacje o adresach, z którymi łączy się sama aplikacja, znajdziesz w dokumencie [Prywatność](../privacy.md).

Nie udało się? Zapytaj AI albo napisz do [pomocy projektu](https://github.com/DavidVoitenko/proxy-workbench/discussions).
