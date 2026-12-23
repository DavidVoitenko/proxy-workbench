---
layout: guide
lang: pl
title: "Otwórz zablokowane strony na telefonie z Androidem"
description: "Zainstaluj jedną aplikację i naciśnij jeden przycisk. Nie potrzebujesz komputera ani konta."
entrance: open
order: 2
---

# Otwórz zablokowane strony na telefonie z Androidem

[English](phone-android.md)

Na telefonie możesz używać darmowej aplikacji Workbench VPN. Nie potrzebujesz komputera ani konta. Aplikacja jest przeznaczona na telefony z Androidem 10 lub nowszym.

**Potrzebny przycisk: Połącz**

## Co zrobić

1. Otwórz w telefonie [stronę pobierania](https://davidvoitenko.github.io/proxy-workbench/download.pl.html) i naciśnij plik dla Androida `.apk`. Pobierz go tylko z tej strony, nigdy z czatu.
2. Otwórz plik. Android zapyta, czy przeglądarka może instalować aplikacje. Zezwól na to i naciśnij **Zainstaluj**.
3. Otwórz **Workbench VPN**, naciśnij **Zacznij**, potem **Połącz** i **Rozumiem, połącz**. Aby zrezygnować z darmowych serwerów, naciśnij **Bez serwerów innych osób**.
4. Android ostrzeże, że aplikacja może monitorować ruch internetowy. Tak ostrzega o każdej aplikacji VPN, bo cały ruch przechodzi przez nią. Właściciel darmowego serwera może zobaczyć, jakie strony otwierasz. Jeśli Ci to odpowiada, wyraź zgodę.
5. Gdy zobaczysz **Połączono**, otwórz stronę, która wcześniej się nie otwierała.

<img src="../assets/screenshots/open/android-on.webp" alt="Workbench VPN na telefonie: komunikat Połączono, kraj i prędkość" width="260">

**Warto wiedzieć.** Darmowe serwery należą do nieznajomych. Ich właściciel widzi, jakie strony otwierasz. Możesz przeglądać strony i oglądać filmy, ale haseł i banku lepiej przez nie nie używać. Gdy aplikacja korzysta ze sposobu bez serwera, Twój dostawca internetu nadal widzi, jakie strony otwierasz.

## Co jeszcze potrafi aplikacja

<p><img src="../assets/screenshots/open/android-countries.webp" alt="Strona Kraje: Najszybszy i lista, paski pokazują szybkość odpowiedzi każdego kraju" width="260"> <img src="../assets/screenshots/open/android-own-proxy.webp" alt="Strona Mój własny serwer lub proxy z przyciskiem Sprawdź i połącz" width="260"></p>

- **Inny kraj.** Na dole naciśnij **Kraje** i wybierz kraj. Na początku wybrany jest **Najszybszy**. [Więcej informacji](choose-country.pl.md)
- **Czy ten serwer jest dobry?** Naciśnij **Szybkość i adres**, a potem **Sprawdź**. [Co oznaczają te informacje](check-connection.pl.md).
- **Co otwiera się przez ten serwer.** Naciśnij **Szybkość i adres**, a potem **Co się otwiera**. Aplikacja sprawdzi YouTube, Telegram, Instagram, usługi AI i inne strony. Dotknij tej, która się nie otworzyła, a aplikacja poszuka serwera, który ją otworzy.
- **Sieci, w których otwierają się tylko dozwolone strony.** Naciśnij **Więcej**, a potem **Sieci z ograniczeniami**. Zobaczysz, czy jesteś w takiej sieci i czy zapas serwerów jest gotowy. [Więcej informacji](allowed-sites-only.pl.md).
- **Nie kieruj banku przez VPN.** Naciśnij **Więcej**, potem **Aplikacje przez VPN** i wyłącz bank na liście.
- **Gry i rozmowy.** Naciśnij **Więcej**, a potem **Gry i rozmowy**. Zobaczysz czas odpowiedzi serwera dla rozmów i gier. Możesz poszukać serwera z mniejszym opóźnieniem i włączyć VPN tylko dla wybranej gry. VPN rzadko zmniejsza ping. Pomaga, gdy gra lub jej serwery są zablokowane.
- **Własne proxy.** Naciśnij **Więcej**, potem **Mój własny serwer lub proxy**. Wklej wiersz od sprzedawcy i naciśnij **Sprawdź i połącz**. [Dowiedz się więcej](own-proxy.pl.md).
- **ChatGPT i inne usługi AI.** Naciśnij **Więcej**, a potem **Dla usług AI**. Wybierz potrzebne usługi, a aplikacja poszuka serwera, który zaakceptują. [Więcej informacji](ai-services.pl.md).
- **Automatyczne włączanie.** Naciśnij **Więcej**, a potem **Włączaj automatycznie**. Na stronie zobaczysz dwa kroki w ustawieniach Androida.
- **Pauza i automatyczne wyłączenie.** Podczas połączenia naciśnij **Pauza**, aby wyłączyć VPN na 5 minut, 15 minut lub godzinę i włączyć go ponownie automatycznie. Możesz też wybrać **Wyłącz za godzinę**.
- **Przyciski w powiadomieniu.** Podczas połączenia powiadomienie zawiera przyciski **Rozłącz**, **Inny serwer** i **Pauza** na 15 minut.
- **Widżet na ekranie głównym.** Dodaj przycisk 2×1 z **Więcej → Włączaj automatycznie → Dodaj przycisk na ekranie głównym**, aby widzieć stan VPN i włączać go lub wyłączać.
- **Ostatnio używane kraje.** Na stronie głównej dotknij jednej z trzech ostatnich flag, aby połączyć się z danym krajem. Przytrzymaj flagę, aby ją usunąć.
- **Przekaż aplikację komuś w pobliżu.** Naciśnij **Więcej**, potem **Udostępnij aplikację**. Kod wymaga internetu w drugim telefonie. Bez internetu wybierz **Udostępnij przez Wi-Fi** albo **Wyślij jako plik**.
- **Zawsze ukrywaj swój adres.** Naciśnij **Więcej**, potem **Strony przez VPN** i włącz **Zawsze ukrywaj mój adres**. Strony będą otwierać się tylko przez serwer. Jeśli Android sam zamknie aplikację, znów zobaczą Twój adres. Zapobiegnie temu opcja **Blokuj połączenia bez VPN** w ustawieniach VPN Androida.
- **Nowe wersje.** Aplikacja aktualizuje się sama. Czasem Android poprosi o potwierdzenie. Wszystkie informacje znajdziesz w **Więcej → Aktualizacja**.
- **Darmowe proxy do innej aplikacji.** Naciśnij **Więcej**, a potem **Darmowe proxy**. [Więcej informacji](find-free-proxies.pl.md#na-telefonie-z-androidem).
- **Twój język.** Aplikacja zna 18 języków i dostosowuje się do języka telefonu. **Więcej → Język** zmienia tylko język aplikacji.

**Po instalacji.** Cofnij zgodę z kroku 2: w ustawieniach telefonu wyszukaj „nieznane aplikacje”, wybierz swoją przeglądarkę i wyłącz tę opcję.

**Dostęp aplikacji.** Aparat służy tylko do skanowania kodu; Android zawsze najpierw pyta o zgodę. Instalowanie aplikacji służy tylko do własnych aktualizacji. Aplikacja nie prosi o dostęp do kontaktów, lokalizacji, plików ani wiadomości.

## Jeśli się nie udało

- **Telefon ostrzega przed plikiem.** Określenie „nieznany deweloper” jest typowe dla aplikacji spoza sklepu. Jeśli telefon wykryje wirusa albo nazwie aplikację szkodliwą, przerwij i nie wyłączaj zabezpieczeń.
- **Nie można zainstalować pliku.** W ustawieniach otwórz **Informacje o telefonie** i sprawdź, czy masz Androida 10 lub nowszego.
- **„Nie udało się połączyć”.** Naciśnij **Spróbuj ponownie**. Jeśli widzisz przycisk **Wybierz inną sieć**, spróbuj tego.
- **Jedna strona się nie otwiera.** Naciśnij **Więcej**, potem **Strona się nie otwiera?**. Wpisz jej adres.
- **Jest włączony inny VPN.** Android pozwala korzystać tylko z jednego VPN naraz. Wyłącz ten drugi.
- **Działają tylko niektóre strony, na przykład banki.** Przeczytaj [otwierają się tylko dozwolone strony](allowed-sites-only.pl.md).

## Dla zaawansowanych

- **Automatyczna zmiana adresu.** Otwórz **Więcej → Dla zaawansowanych → Automatyczna zmiana adresu** i wybierz odstęp 10, 30 lub 60 minut. Aplikacja poszuka innego serwera w tle i przełączy się tylko wtedy, gdy zadziała.
- **Własny serwer.** Pole w **Więcej → Mój własny serwer lub proxy** przyjmuje też linki takie jak `vless://…`. [Własny serwer](i-have-a-key.pl.md).
- **Serwery z komputera.** Na komputerze naciśnij **Wszystkie sposoby i ustawienia**, potem **Połącz telefon, telewizor, konsolę lub router**, wybierz **Android** i skieruj aparat na kod: pobierze aplikację. Naciśnij **Aplikacja jest zainstalowana**. Zeskanuj kolejny kod z serwerami w samej aplikacji: **Więcej → Mój własny serwer lub proxy → Zeskanuj kod QR**.

Nie udało się? Zapytaj AI albo napisz do [pomocy projektu](https://github.com/DavidVoitenko/proxy-workbench/discussions).
