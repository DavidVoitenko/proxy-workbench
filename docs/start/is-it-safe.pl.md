---
layout: guide
lang: pl
title: "Czy to jest bezpieczne?"
description: "Kto widzi otwierane strony, co można robić przez serwer nieznajomego i co zrobić po wpisaniu hasła."
entrance: open
order: 4
---

# Czy to jest bezpieczne?

[English](is-it-safe.md)

Serwer nieznajomego nadaje się do stron i filmów. Nie używaj go do haseł, banku, pracy ani dokumentów.

Darmowymi serwerami i proxy zarządzają nieznajomi. Nie znamy ich i nie możemy za nich ręczyć. Aplikacja pobiera ich adresy z publicznych list w internecie. Nie wiadomo, dlaczego ktoś udostępnił swój serwer wszystkim. Może się nawet zdarzyć, że proxy jest otwarte przez pomyłkę.

## Kto co widzi

<!-- who-sees -->

| Sposób połączenia | Kto widzi otwierane strony | Do czego się nadaje | Do czego się nie nadaje |
| --- | --- | --- | --- |
| **Bezpłatny serwer** | Jego właściciel, czyli nieznajomy. Widzi też Twój adres. | Strony i filmy bez logowania | Hasła, bank, praca, dokumenty, torrenty |
| **Darmowe proxy** | Właściciel, czyli nieznajomy, który widzi też Twój adres. Również dostawca internetu: połączenie z proxy zwykle nie jest szyfrowane. | Publiczne strony i sprawdzanie, jak strona wygląda w innym kraju | Hasła, bank, praca, dokumenty, torrenty |
| **Płatne proxy lub VPN** | Sprzedawca. Widzi też Twój adres i zazwyczaj wie, kto zapłacił. Przy proxy bez szyfrowania widzi go również dostawca internetu. | Wszystko, co powierzysz sprzedawcy | Bank i dokumenty, chyba że masz pewność, że sprzedawca jest godny zaufania |
| [**Własny serwer**](own-server.pl.md) | Firma hostingowa widzi, dokąd trafiają dane z serwera, i zwykle wie, kto płaci. Nie ma tam nieznajomych. | Konta, poczta i codzienne sprawy. Bank może odmówić połączenia z adresu serwera. | Udostępnianie go nieznajomym: ich działania będą wyglądać tak, jakby pochodziły od Ciebie |
| **Bez serwera** | Jak zwykle: dostawca internetu. | Wszystko w zwykłym internecie, również bank | Ukrywanie adresu: strony go widzą |

Klucz udostępniony wszystkim na czacie lub kanale też daje darmowy serwer: zarządza nim nieznajomy. Aplikacja nie odróżni takiego klucza od własnego i traktuje go jak Twój.

Darmowy klucz WARP działa inaczej: zamiast nieznajomego występuje firma Cloudflare, która również widzi Twój adres.

Dlaczego torrenty się nie nadają: każda osoba udostępniająca ten sam plik widzi adres serwera, a jego właściciel dostaje skargi. Program do torrentów może też ominąć połączenie i pokazać Twój własny adres.

## Co Cię chroni

- **Szyfrowanie stron: `https://`.** Właściciel serwera widzi nazwę strony, ale nie treść, którą czytasz lub wpisujesz. Stronę oznaczoną przez przeglądarkę jako „Niezabezpieczona” można odczytać i zmienić. Jeśli przeglądarka ostrzega o certyfikacie, zamknij stronę.
- **Sprawdzanie certyfikatów.** Przed połączeniem aplikacja otwiera przez serwer prawdziwą stronę i sprawdza jej certyfikat. Nie korzysta z serwera, który go podmienia.
- **Strony bez szyfrowania.** Aplikacja nie przepuszcza przez znalezione darmowe serwery i proxy zwykłych stron `http://`: właściciel mógłby je czytać i zmieniać. Na telefonie możesz na to zezwolić do czasu rozłączenia: **Więcej → Dla zaawansowanych → Co jest teraz chronione**. Przez klucz dodany samodzielnie takie strony się otwierają.
- **Dwa serwery.** Połączenie może przechodzić kolejno przez dwa serwery. Pierwszy widzi Twój adres, ale nie strony; drugi widzi strony, ale nie Twój adres. Działa to wolniej. Nie pomaga, jeśli oba serwery należą do jednej osoby albo drugi jest proxy bez szyfrowania. Jest też opcja **Szczelna**: na komputerze w **Wszystkie sposoby i ustawienia → Ochrona: zwykła, szczelna lub podwójna**, a na Androidzie w **Więcej → Ochrona**. To serwer, za którym stoi Cloudflare WARP. Dzięki temu właściciel serwera nie widzi otwieranych przez Ciebie stron, a Cloudflare nie widzi Twojego adresu. [Więcej informacji](../vpn/double-protection.md)

## Czego aplikacja nie potrafi

- Ustalić, kto prowadzi darmowy serwer ani co zapisuje. Sprawdzenie potwierdza, że serwer działa, ale nie że można mu ufać.
- Sprawdzić każdej strony. Serwer może podrobić stronę, której nie sprawdzono. Wtedy ostrzeże Cię tylko przeglądarka.
- Nadzorować proxy skopiowanego do innego programu. Te sprawdzenia tam nie działają.
- Ukryć Cię przed stroną, na której się zalogujesz.
- Ochronić Cię przed wirusem w pliku lub fałszywą stroną.
- Ukryć przed dostawcą internetu, że używasz VPN.

## Jeśli zdarzyło Ci się już coś wpisać przez serwer nieznajomego

1. Rozłącz się. Resztę zrób przez zwykły internet. Jeśli strona się wtedy nie otwiera, skorzystaj z własnego serwera albo z VPN, któremu ufasz.
2. Zmień hasło na tej stronie i wszędzie tam, gdzie używasz tego samego.
3. Włącz logowanie dwuetapowe: hasło i kod.
4. W ustawieniach konta wyloguj wszystkie pozostałe urządzenia.
5. Chodzi o kartę? Zadzwoń do banku pod numer wydrukowany na karcie.

Jeśli adres strony był prawidłowy, a przeglądarka nie oznaczyła jej jako „Niezabezpieczona” ani nie wyświetliła ostrzeżenia, najpewniej nikt nie zobaczył hasła. Mimo to warto je zmienić.

## Co zależy od Ciebie

- **Prawo.** Przepisy dotyczące VPN i proxy różnią się w zależności od kraju. Sprawdź, jakie obowiązują u Ciebie. Odpowiadasz za sposób korzystania z aplikacji ([Czy VPN jest legalny tam, gdzie mieszkasz?](is-vpn-legal.pl.md)).
- **W pracy.** Użytek komercyjny i wewnętrzny jest dozwolony na warunkach naszych licencji; najpierw zapytaj administratora IT ([Czy mogę używać Proxy Workbench w pracy?](use-at-work.pl.md)).
- **Bez konta i reklam.** Aplikacja nie wymaga rejestracji, nie ma reklam ani nie prosi o dokumenty ([VPN bez rejestracji, reklam i dokumentów](no-account-no-ads.pl.md)).
- **Serwery innych osób.** Nie przeprowadzaj przez nie ataków, nie rozsyłaj spamu, nie włamuj się i nie pobieraj ogromnych plików. Korzystają z nich też inni.
- **Brak gwarancji.** Aplikacja jest darmowa i nie jest objęta gwarancją, zgodnie z licencjami: [na komputer](https://github.com/DavidVoitenko/proxy-workbench/blob/main/LICENSE) i [na Androida](https://github.com/DavidVoitenko/proxy-workbench/blob/main/native/android-vpn/LICENSE). Ta strona nie jest poradą prawną. [Warunki korzystania](../terms.md)

## Gdzie znaleźć tę stronę w aplikacji

- **Na komputerze:** **Internet → Wszystkie sposoby i ustawienia → Czy to bezpieczne?** Ten sam odnośnik jest w pytaniu przed darmowymi serwerami i pod listą proxy.
- **Na telefonie z Androidem:** **Więcej → Pomoc → Jak bezpieczne to jest?**

## Jeśli VPN w telefonie naraża Cię na niebezpieczeństwo

Na Androidzie otwórz **Więcej → Aplikacja, która się nie wyróżnia**:

- **Ikona i nazwa na ekranie głównym.** Wybierz Kalkulator, Notatki, Pogodę lub Zegar na ekran główny i Android TV. Powiadomienia staną się neutralne i będą ukryte na ekranie blokady. Przycisk szybkich ustawień i widżet na ekranie głównym również pozostaną neutralne albo możesz je usunąć. Android nadal pokazuje prawdziwą nazwę w ustawieniach Androida, ikonę VPN na pasku stanu podczas połączenia oraz wymagane przez system powiadomienie.
- **Blokada aplikacji.** Wymagaj odcisku palca, rozpoznawania twarzy, PIN-u lub wzoru przy otwieraniu aplikacji, od razu albo po 1 lub 5 minutach działania w tle. Strony nigdy nie pojawiają się na liście ostatnich aplikacji. Połączenie, przycisk szybkich ustawień i przyciski powiadomień nadal działają, więc zawsze możesz wyłączyć połączenie.
- **Usuń wszystko.** Po jednym potwierdzeniu usuwa z telefonu wszystkie zapisane połączenia, ustawienia, listy i raporty, a następnie zamyka aplikację tak jak po instalacji.

Nie wiesz, czego potrzebujesz? [Proxy, VPN, Tor czy DNS](vpn-proxy-tor-dns.pl.md). Chcesz pozbyć się VPN? [Wyłącz go lub usuń](turn-off-vpn.pl.md) i [anuluj płatność](cancel-vpn-subscription.pl.md).

Nie chcesz korzystać z serwerów nieznajomych? Wybierz [proxy lub VPN od zaufanej osoby](i-have-a-key.pl.md) albo skonfiguruj [własny serwer](own-server.pl.md). Informacje o adresach, z którymi łączy się sama aplikacja, znajdziesz w dokumencie [Prywatność](../privacy.md).

Coś nie działa? Zapytaj AI albo napisz do projektu na [Telegramie](https://t.me/david1799) lub [GitHubie](https://github.com/DavidVoitenko/proxy-workbench/discussions).
