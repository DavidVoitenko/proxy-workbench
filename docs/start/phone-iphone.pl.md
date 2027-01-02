---
layout: guide
lang: pl
title: "Połącz iPhone’a: trzy sposoby"
description: "Użyj sing-box, połącz się z własnym serwerem IKEv2 albo skonfiguruj domowe Wi-Fi jednym profilem."
entrance: open
order: 3
---

# Połącz iPhone’a: trzy sposoby

[English](phone-iphone.md)

W Proxy Workbench otwórz **Telefon i inne urządzenia → iPhone i Apple TV**, aby skonfigurować iPhone’a lub iPada. Do sing-box wystarczy dostęp do internetu. Aby przekazać prywatny profil, połącz oba urządzenia z tą samą siecią domową. Płatne konto Apple Developer nie jest potrzebne.

Nie masz komputera? [Skonfiguruj darmowy VPN na iPhonie bez komputera](iphone-without-computer.pl.md). Nie wiesz, który sposób wybrać? [Odpowiedz na trzy krótkie pytania](iphone.pl.md).

**Najpierw na komputerze:** otwórz Proxy Workbench, wybierz **Internet**, naciśnij **Wszystkie sposoby i ustawienia**, potem **Połącz telefon, telewizor, konsolę lub router** i **iPhone i Apple TV**. Nie masz jeszcze aplikacji? [Pobierz ją](https://proxyworkbench.com/download.pl.html) i [bezpiecznie otwórz](../program/download-warnings.md#if-your-system-warns-about-a-download).

| | Czego potrzebujesz | Działa poza domem |
| --- | --- | --- |
| [sing-box](#1-z-darmowymi-serwerami) | Darmowej aplikacji | Tak, lista aktualizuje się przez internet |
| [Wbudowany VPN](iphone-built-in-vpn.pl.md) | Własnego serwera IKEv2 | Tak |
| [Domowa sieć Wi-Fi](#2-bez-aplikacji-przez-tę-sieć-wi-fi) | Włączonego komputera | Nie |
| [Z własnym proxy](#3-z-własnym-proxy) | Kupionego proxy | Tak |

## 1. Z darmowymi serwerami

Wybierz sing-box. Zainstaluj [darmową aplikację](https://apps.apple.com/app/sing-box-mt/id6785326793), otwórz ją, dotknij **Install Network Extension**, potem **Zezwól** i wpisz kod iPhone’a. Następnie wybierz **Nowy profil** → **Zeskanuj kod QR**, zeskanuj kod z komputera i dotknij **Utwórz**. Automatyczna aktualizacja jest już włączona. Dotknij ▶︎, aby uruchomić VPN. Ten kod odczyta też aparat iPhone’a. Jeśli skaner jest niedostępny, [dodaj profil z poziomu telefonu](iphone-auto-switch.pl.md). [Profil przełącza serwery automatycznie](iphone-auto-switch.pl.md) i aktualizuje się nawet poza domem, bez komputera.

Na Macu z systemem macOS 13 lub nowszym zainstaluj [sing-box dla macOS](https://sing-box.sagernet.org/en/docs/clients/apple/). Naciśnij **Kopiuj link** w Proxy Workbench. Utwórz w sing-box profil typu Remote, wklej link, zapisz i włącz VPN. Profil możesz przenieść na [Apple TV](apple-tv.pl.md) z iPhone’a lub iPada.

Jeśli masz [własny serwer IKEv2](iphone-built-in-vpn.pl.md), wybierz **Wbudowany VPN**. Po zainstalowaniu profilu możesz łączyć się bez komputera i bez dodatkowej aplikacji. [Ustaw szybkie uruchamianie w aplikacji Skróty](iphone-auto-vpn.pl.md).

### Lista z tego komputera dla innej aplikacji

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

### Zainstaluj jeden profil

1. Połącz komputer przez serwer dla wszystkich stron. Używaj tej metody tylko we własnej sieci. Połącz iPhone’a lub iPada z tą samą domową siecią Wi-Fi. W oknie wybierz **Domowa sieć Wi-Fi**.
2. Wpisz dokładną nazwę sieci oraz hasło WPA2 lub WPA3. Naciśnij **Pokaż kod QR**. Profil zawiera to hasło. Proxy Workbench nie zapisuje go na komputerze.
3. Otwórz kod aparatem w Safari. Nie pokazuj kodu innym, bo daje dostęp do hasła. Link pozwala na jedno pobranie w ciągu pięciu minut. Jeśli Safari ostrzeże przed certyfikatem, porównaj adres i odcisk SHA-256 z ekranem komputera. Anuluj, jeśli się różnią albo nie możesz ich sprawdzić.
4. Zezwól na pobranie. W ciągu ośmiu minut otwórz **Ustawienia → Pobrano profil**, sprawdź nazwę sieci i dotknij **Instaluj**. W ustawieniach Wi-Fi sprawdź, czy opcja **Konfiguruj proxy** jest ustawiona na **Automatycznie**. Otwórz stronę w Safari. Aby zobaczyć listę urządzeń na komputerze, zamknij i ponownie otwórz **Telefon i inne urządzenia**.

Gdy komputer jest wyłączony, strony w Safari zwykle czekają albo pokazują błąd. Możesz zaznaczyć opcję zezwalającą na bezpośredni dostęp w razie awarii proxy. Wtedy strony mogą zobaczyć Twój adres. To pozwolenie zostaje na urządzeniu nawet wtedy, gdy później zmienisz ochronę na komputerze. Aby je cofnąć, zainstaluj nowy profil z odznaczoną opcją. Aplikacje ignorujące systemowe proxy nadal łączą się bezpośrednio. Dla takich aplikacji użyj VPN.

Naciśnij **Anuluj pobieranie**, aby wycofać link przed pobraniem. Aby cofnąć konfigurację po instalacji, usuń profil w **Ustawienia → Ogólne → VPN i zarządzanie urządzeniami**. Może być konieczne ponowne połączenie z Wi-Fi. **Przestań udostępniać wszystkim urządzeniom** na komputerze kończy udostępnianie, ale zostawia zainstalowany profil. Jeśli komputer lub telefon zmieni adres, wygeneruj nowy kod.

### Ręczna konfiguracja z bezpośrednim połączeniem w razie awarii

1. Na komputerze naciśnij **Połącz** i poczekaj na komunikat **Połączono**.
2. Wybierz **Bez aplikacji, przez to Wi-Fi**. Pojawi się kod.
3. Zeskanuj go iPhone’em, a na stronie naciśnij **Kopiuj adres**.
4. Na iPhonie otwórz **Ustawienia → Wi-Fi** i naciśnij ikonę „i” obok swojej sieci.
5. Na samym dole otwórz **Konfiguruj proxy**, wybierz **Automatycznie**, wklej adres w polu **URL** i naciśnij **Zapisz**.
6. Wróć na stronę i naciśnij **Sprawdź**.

Ta metoda działa w Safari i większości aplikacji. Połączenia, gry, poczta i niektóre komunikatory łączą się z pominięciem komputera. Telegram ma na tej samej stronie własny przycisk. To działa, dopóki nie wyłączysz udostępniania na komputerze, na maksymalnie ośmiu urządzeniach jednocześnie: aby dodać kolejny telefon, naciśnij **Jeszcze jeden telefon**. Jeśli komputer jest wyłączony albo przez około półtorej minuty nie ma połączenia, iPhone Cię o tym nie powiadomi: połączy się bezpośrednio z internetem, a strony zobaczą Twój prawdziwy adres. Gdy połączenie wróci, ten sam adres znów będzie działać. Nowy kod i nowy adres są potrzebne tylko wtedy, gdy router przydzieli komputerowi inny adres.

**Gdy skończysz,** w tym samym miejscu wybierz **Wył.**. W przeciwnym razie, gdy komputer będzie wyłączony, strony będą otwierać się powoli, wcale się nie otworzą albo otworzą się bezpośrednio i zobaczą Twój prawdziwy adres.

## 3. Z własnym proxy

1. Na komputerze [dodaj swoje proxy](own-proxy.pl.md) i połącz się.
2. Naciśnij **Wszystkie sposoby i ustawienia**, potem **Połącz telefon, telewizor, konsolę lub router**, **iPhone i Apple TV** i **Przez mój serwer**. Pojawi się kod.
3. Na iPhonie wykonaj kroki od 2 do 7 z sekcji „Lista z tego komputera dla innej aplikacji”.

Od tej pory telefon działa bez komputera. Kod daje dostęp do Twojego proxy, więc nie pokazuj go nieznajomym. Link do [własnego serwera](i-have-a-key.pl.md) możesz przekazać na telefon w ten sam sposób.

## Jeśli się nie udało

- **Strona nie otwiera się w telefonie.** Sprawdź, czy telefon korzysta z tej samej sieci Wi-Fi. Sieć dla gości często odseparowuje urządzenia.
- **W App Store nie ma tej aplikacji.** Wybór zależy od kraju ustawionego na Twoim koncie. Na komputerze naciśnij **Wybierz inną aplikację**.
- **Aplikacja od razu prosi o pieniądze.** Sprawdź, czy nazwa dewelopera zgadza się z nazwą na stronie. Istnieją podobne aplikacje, a niektóre uczciwe również są płatne. Możesz wybrać inną.
- **Telefon jest połączony, ale strony się nie otwierają.** Pokaż kod ponownie i przekaż nową listę albo skorzystaj z drugiego sposobu.
- **Twoje proxy nie pasuje.** Komputer poda przyczynę. Naciśnij **Wybierz inną aplikację**.
- **Nie masz komputera.** Skorzystaj z [instrukcji konfiguracji darmowego VPN bez komputera](iphone-without-computer.pl.md). Dla trzeciego sposobu z własnym proxy wystarczy jednorazowo komputer kogoś bliskiego.

Te aplikacje tworzą inne osoby i ten projekt nie ma nad nimi kontroli.

Zobacz też: [szyfrowany DNS w jednym pliku i proxy w Wi-Fi](iphone-dns-proxy.pl.md) · [pięć darmowych aplikacji bez komputera](iphone-apps.pl.md).

Coś nie działa? Zapytaj AI albo napisz do projektu na [Telegramie](https://t.me/david1799) lub [GitHubie](https://github.com/DavidVoitenko/proxy-workbench/discussions).
