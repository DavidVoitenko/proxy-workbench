---
layout: guide
lang: pl
title: "Połącz iPhone’a: trzy sposoby"
description: "Z darmowymi serwerami z komputera, bez aplikacji przez tę samą sieć Wi-Fi albo z własnym proxy."
entrance: open
order: 3
---

# Połącz iPhone’a: trzy sposoby

[English](phone-iphone.md)

**Telefon i inne urządzenia → iPhone i Apple TV → VPN z automatyczną zmianą serwera**

Zainstaluj bezpłatną aplikację sing-box w wersji na iPhone’a lub iPada. Wybierz „Nowy profil” → „Zeskanuj kod QR”. Zapisz profil i zezwól na połączenie VPN. Działa bez tego komputera. Lista aktualizuje się automatycznie. Administratorzy publicznych serwerów mogą widzieć, jakie strony odwiedzasz.

[sing-box · Profil z dodatkowymi opcjami](iphone-auto-switch.pl.md) · [Bez aplikacji i App Store](iphone-built-in-vpn.pl.md) · [Dodaj Proxy Workbench do ekranu początkowego](iphone-home-screen.pl.md)

Nie masz komputera? [Skonfiguruj darmowy VPN na iPhonie bez komputera](iphone-without-computer.pl.md). Nie wiesz, który sposób wybrać? [Odpowiedz na trzy krótkie pytania](iphone.pl.md).

**Najpierw na komputerze:** otwórz Proxy Workbench, wybierz **Internet**, naciśnij **Wszystkie sposoby i ustawienia**, potem **Połącz telefon, telewizor, konsolę lub router** i **iPhone i Apple TV**. Nie masz jeszcze aplikacji? [Pobierz ją](https://proxyworkbench.com/download.pl.html) i [bezpiecznie otwórz](../program/download-warnings.md#if-your-system-warns-about-a-download).

| | Czego potrzebujesz | Działa poza domem |
| --- | --- | --- |
| [1. Z darmowymi serwerami](#1-z-darmowymi-serwerami) | Niczego własnego | Tak, dopóki serwery z listy działają |
| [2. Bez aplikacji](#2-bez-aplikacji-przez-tę-sieć-wi-fi) | Włączonego komputera | Nie |
| [3. Z własnym proxy](#3-z-własnym-proxy) | Kupionego proxy | Tak |

## 1. Z darmowymi serwerami

1. Na komputerze wybierz **Przez bezpłatne serwery** i naciśnij **Znajdź serwery i pokaż kod**. Komputer wyszuka darmowe serwery, sprawdzi je i pokaże kod.
2. Skieruj aparat iPhone’a na kod i otwórz stronę. Safari ostrzeże, że połączenie nie jest prywatne. To normalne, bo strona znajduje się na Twoim komputerze: naciśnij **Pokaż szczegóły**, a potem **odwiedź tę witrynę**.
3. Strona uzupełni pola automatycznie. Jeśli poprosi o kod, wpisz ten pokazany na komputerze i naciśnij **Odbierz**.
4. Naciśnij **Zainstaluj** obok nazwy aplikacji i pobierz ją z App Store.
5. Wróć na stronę i naciśnij **Dodaj do** obok tej samej nazwy.
6. Włącz połączenie w tej aplikacji. iPhone zapyta o konfigurację VPN. Naciśnij **Zezwól**.
7. Otwórz stronę, która wcześniej się nie otwierała.

<img src="../assets/screenshots/open/phone-qr.webp" alt="Komputer pokazuje kod dla iPhone’a" width="440">

Lista w telefonie aktualizuje się, gdy komputer jest włączony, a oba urządzenia korzystają z tej samej sieci Wi-Fi. Poza domem telefon zachowuje ostatnią listę, ale darmowe serwery szybko przestają działać.

Serwery prowadzą nieznajome osoby i widzą, jakie strony otwierasz. Nie wpisuj przez nie haseł ani nie otwieraj banku.

## 2. Bez aplikacji, przez tę sieć Wi-Fi

**Domowa sieć Wi-Fi**

Dla iPhone’a i iPada w tej sieci. Komputer musi być włączony i korzystać z serwera dla wszystkich stron. Profil skonfiguruje Wi-Fi i proxy. Hasło pozostanie w profilu na urządzeniu. Bez tego komputera strony w Safari będą się długo wczytywać lub pojawi się błąd. Aplikacje, które pomijają proxy, mogą łączyć się bezpośrednio. Udostępnianie trwa, aż je wyłączysz.

**Pokaż kod QR** · Jedno pobranie w sieci domowej w ciągu 5 minut. Nie pokazuj kodu innym. Otwórz link z kodu w Safari w tej samej sieci. Jeśli pojawi się ostrzeżenie, porównaj adres i odcisk certyfikatu. Zezwól na pobranie. W ciągu 8 minut wybierz Ustawienia → Pobrano profil → Instaluj.

**Przestań udostępniać wszystkim urządzeniom** · Wyłączono udostępnianie. Usuń profil Wi-Fi w ustawieniach urządzenia, aby przywrócić poprzedni sposób łączenia.

### Inne sposoby z użyciem tego komputera

1. Na komputerze naciśnij **Połącz** i poczekaj na komunikat **Połączono**.
2. Wybierz **Bez aplikacji, przez to Wi-Fi**. Pojawi się kod.
3. Zeskanuj go iPhone’em, a na stronie naciśnij **Skopiuj adres**.
4. Na iPhonie otwórz **Ustawienia → Wi-Fi** i naciśnij ikonę „i” obok swojej sieci.
5. Na samym dole otwórz **Konfiguruj proxy**, wybierz **Automatycznie**, wklej adres w polu **URL** i naciśnij **Zapisz**.
6. Wróć na stronę i naciśnij **Sprawdź**.

Ta metoda działa w Safari i większości aplikacji. Połączenia, gry, poczta i niektóre komunikatory łączą się z pominięciem komputera. Telegram ma na tej samej stronie własny przycisk. To działa, dopóki nie wyłączysz udostępniania na komputerze, na maksymalnie ośmiu urządzeniach jednocześnie: aby dodać kolejny telefon, naciśnij **Jeszcze jeden telefon**. Jeśli komputer jest wyłączony albo przez około półtorej minuty nie ma połączenia, iPhone Cię o tym nie powiadomi: połączy się bezpośrednio z internetem, a strony zobaczą Twój prawdziwy adres. Gdy połączenie wróci, ten sam adres znów będzie działać. Nowy kod i nowy adres są potrzebne tylko wtedy, gdy router przydzieli komputerowi inny adres.

**Gdy skończysz,** w tym samym miejscu wybierz **Wyłącz**. W przeciwnym razie, gdy komputer będzie wyłączony, strony będą otwierać się powoli, wcale się nie otworzą albo otworzą się bezpośrednio i zobaczą Twój prawdziwy adres.

## 3. Z własnym proxy

1. Na komputerze [dodaj swoje proxy](own-proxy.pl.md) i połącz się.
2. Naciśnij **Wszystkie sposoby i ustawienia**, potem **Połącz telefon, telewizor, konsolę lub router**, **iPhone i Apple TV** i **Przez mój serwer**. Pojawi się kod.
3. Na iPhonie wykonaj kroki od 2 do 7 z pierwszego sposobu.

Od tej pory telefon działa bez komputera. Kod daje dostęp do Twojego proxy, więc nie pokazuj go nieznajomym. Link do [własnego serwera](i-have-a-key.pl.md) możesz przekazać na telefon w ten sam sposób.

## Jeśli się nie udało

- **Strona nie otwiera się w telefonie.** Sprawdź, czy telefon korzysta z tej samej sieci Wi-Fi. Sieć dla gości często odseparowuje urządzenia.
- **W App Store nie ma tej aplikacji.** Wybór zależy od kraju ustawionego na Twoim koncie. Na komputerze naciśnij **Wybierz inną aplikację**.
- **Aplikacja od razu prosi o pieniądze.** Sprawdź, czy nazwa dewelopera zgadza się z nazwą na stronie. Istnieją podobne aplikacje, a niektóre uczciwe również są płatne. Możesz wybrać inną.
- **Telefon jest połączony, ale strony się nie otwierają.** Pokaż kod ponownie i przekaż nową listę albo skorzystaj z drugiego sposobu.
- **Twoje proxy nie pasuje.** Komputer poda przyczynę. Naciśnij **Wybierz inną aplikację**.
- **Nie masz komputera.** Skorzystaj z [instrukcji konfiguracji darmowego VPN bez komputera](iphone-without-computer.pl.md). Dla trzeciego sposobu z własnym proxy wystarczy jednorazowo komputer kogoś bliskiego.

Zobacz też: [szyfrowany DNS w jednym pliku i proxy w Wi-Fi](iphone-dns-proxy.pl.md) · [pięć darmowych aplikacji bez komputera](iphone-apps.pl.md).

Coś nie działa? Zapytaj AI albo napisz do projektu na [Telegramie](https://t.me/david1799) lub [GitHubie](https://github.com/DavidVoitenko/proxy-workbench/discussions).
