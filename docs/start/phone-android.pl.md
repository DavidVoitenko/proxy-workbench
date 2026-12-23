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

> **Aplikacja jest nowa.** Testowaliśmy ją na emulatorze z Androidem 10 i 14, a także połączyła się na jednym prawdziwym telefonie. Nikt nie sprawdzał jej jeszcze w sieci z prawdziwymi blokadami. Może u Ciebie nie działać. W każdej chwili możesz ją usunąć.

**Potrzebny przycisk: Połącz**

## Co zrobić

1. Otwórz w telefonie [stronę pobierania](https://davidvoitenko.github.io/proxy-workbench/download.pl.html) i naciśnij plik dla Androida. Jego nazwa kończy się na `.apk`. Pobierz go tylko z tej strony, nigdy z czatu.
2. Otwórz pobrany plik. Android zapyta, czy przeglądarka może instalować aplikacje. Zezwól na to i naciśnij **Zainstaluj**.
3. Otwórz **Workbench VPN** i naciśnij **Zacznij**, a potem **Połącz**.
4. Aplikacja zapyta o darmowe serwery. Naciśnij **Rozumiem, połącz** albo **Bez cudzych serwerów**.
5. Android ostrzeże, że aplikacja może monitorować ruch internetowy. Takie ostrzeżenie pojawia się przy każdym VPN. Zaakceptuj je.
6. Gdy zobaczysz komunikat **Połączono**, otwórz stronę, która wcześniej się nie otwierała.
7. Cofnij zgodę z kroku 2: w ustawieniach telefonu wyszukaj „nieznane aplikacje”, wybierz swoją przeglądarkę i wyłącz tę opcję.

<img src="../assets/screenshots/open/android-on.webp" alt="Workbench VPN na telefonie: komunikat Połączono, kraj i prędkość" width="260">

**Warto wiedzieć.** Darmowe serwery należą do nieznajomych. Ich właściciel widzi, jakie strony otwierasz. Możesz przeglądać strony i oglądać filmy, ale haseł i banku lepiej przez nie nie używać. Gdy aplikacja korzysta ze sposobu bez serwera, Twój dostawca internetu nadal widzi, jakie strony otwierasz.

## Co jeszcze potrafi aplikacja

<p><img src="../assets/screenshots/open/android-countries.webp" alt="Strona Kraje: Najszybszy i lista, paski pokazują szybkość odpowiedzi każdego kraju" width="260"> <img src="../assets/screenshots/open/android-own-proxy.webp" alt="Strona Moje własne proxy z przyciskiem Sprawdź i połącz" width="260"></p>

- **Inny kraj.** Na dole naciśnij **Kraje** i wybierz kraj. Na początku wybrany jest **Najszybszy**.
- **Nie kieruj banku przez VPN.** Naciśnij **Więcej**, potem **Aplikacje przez VPN** i wyłącz bank na liście.
- **Własne proxy.** Naciśnij **Więcej**, potem **Moje własne proxy**. Wklej wiersz od sprzedawcy i naciśnij **Sprawdź i połącz**. [Dowiedz się więcej](own-proxy.pl.md).
- **ChatGPT i inne usługi AI.** Naciśnij **Więcej**, a potem **Usługi AI**. Wybierz potrzebne usługi, a aplikacja znajdzie serwer, który je obsłuży. [Więcej informacji](ai-services.pl.md).
- **Automatyczne włączanie.** Naciśnij **Więcej**, a potem **Włączaj automatycznie**. Na stronie zobaczysz dwa kroki w ustawieniach Androida.
- **Przekaż aplikację komuś w pobliżu.** Naciśnij **Więcej**, potem **Udostępnij aplikację**. Kod wymaga internetu w drugim telefonie. Bez internetu wybierz **Udostępnij przez Wi-Fi** albo **Wyślij jako plik**.
- **Zawsze ukrywaj swój adres.** Naciśnij **Więcej**, potem **Strony przez VPN** i włącz **Zawsze ukrywaj mój adres**. Strony będą otwierać się tylko przez serwer. Jeśli Android sam zamknie aplikację, znów zobaczą Twój adres. Zapobiegnie temu opcja **Blokuj połączenia bez VPN** w ustawieniach VPN Androida.
- **Nowe wersje.** Aplikacja aktualizuje się sama. Czasem Android poprosi o potwierdzenie. Wszystkie informacje znajdziesz w **Więcej → Aktualizacja**.

Aplikacja zapewnia połączenie, a nie listę proxy. Aby znaleźć i skopiować proxy, [użyj komputera](find-free-proxies.pl.md).

## Jeśli się nie udało

- **Telefon ostrzega przed plikiem.** Określenie „nieznany deweloper” jest typowe dla aplikacji spoza sklepu. Jeśli telefon wykryje wirusa albo nazwie aplikację szkodliwą, przerwij i nie wyłączaj zabezpieczeń.
- **Nie można zainstalować pliku.** W ustawieniach otwórz **Informacje o telefonie** i sprawdź, czy masz Androida 10 lub nowszego.
- **„Nie udało się połączyć”.** Naciśnij **Spróbuj ponownie**. Jeśli widzisz przycisk **Wybierz inną sieć**, spróbuj tego.
- **Jedna strona się nie otwiera.** Naciśnij **Więcej**, potem **Pomoc** i **Strona się nie otwiera?**. Wpisz jej adres.
- **Jest włączony inny VPN.** Android pozwala korzystać tylko z jednego VPN naraz. Wyłącz ten drugi.
- **Działają tylko niektóre strony, na przykład banki.** Przeczytaj [otwierają się tylko dozwolone strony](allowed-sites-only.pl.md).
- **Aplikacja działa dziwnie.** [Daj nam znać](it-does-not-work.pl.md#zapytaj-innych). Dzięki temu możemy poprawić ją dla wszystkich.

## Dla zaawansowanych

- **Własny serwer.** Pole w **Więcej → Moje własne proxy** przyjmuje też linki takie jak `vless://…`. [Własny serwer](i-have-a-key.pl.md).
- **Serwery z komputera.** Na komputerze naciśnij **Połącz telefon**, wybierz **Android** i skieruj aparat na kod: pobierze aplikację. Naciśnij **Aplikacja jest zainstalowana**. Zeskanuj kolejny kod z serwerami w samej aplikacji: **Więcej → Moje własne proxy → Zeskanuj kod QR**.

Nie udało się? Zapytaj AI albo napisz do [pomocy projektu](https://github.com/DavidVoitenko/proxy-workbench/discussions).
