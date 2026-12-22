<!-- Generated. Edit packaging/readme/pl.yml and run python packaging/readme/build.py -->

<div align="center">

<picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/hero-dark.webp"><img src="docs/assets/hero-light.webp" alt="Otwarta furtka ogrodowa, jasna ścieżka prowadząca do świecącego globu, laptop i telefon z dużym okrągłym przyciskiem zasilania" width="100%"></picture>

# Proxy Workbench

**Darmowy VPN i darmowe proxy w jednej aplikacji. Jeden przycisk, bez konta.**

Naciśnij **Połącz**: aplikacja sama szuka działającego sposobu i łączy się, a zablokowane strony otwierają się w przeglądarce.

Windows · macOS · Linux · Android · iPhone z aplikacją z App Store

<sub><a href="README.md">English</a> · <a href="README.ru.md">Русский</a> · <a href="README.uk.md">Українська</a> · <b>Polski</b> · <a href="README.de.md">Deutsch</a> · <a href="README.fr.md">Français</a> · <a href="README.es.md">Español</a> · <a href="README.pt.md">Português</a> · <a href="README.it.md">Italiano</a> · <a href="README.tr.md">Türkçe</a> · <a href="README.ja.md">日本語</a> · <a href="README.zh-CN.md">简体中文</a></sub>

</div>

<a id="download"></a>

## Pobierz 4.0.0

Pobierz pierwszy plik z wiersza swojego systemu. W Windowsie i na Macu nie trzeba niczego więcej instalować. Przy pierwszym połączeniu aplikacja sama pobierze z GitHuba dodatkowy składnik, około 20 MB.

<details>
<summary>Windows lub macOS ostrzega przed plikiem? Jak go sprawdzić i otworzyć</summary>

Wersje 4.0.0 na Maca i Windowsa nie mają podpisu wydawcy, więc system wyświetla ostrzeżenie. Najpierw sprawdź, czy nikt nie podmienił pliku: jego SHA-256, czyli 64-znakowy odcisk, musi zgadzać się z wpisem w [SHA256SUMS](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/SHA256SUMS). **Nie otwieraj pliku**, jeśli brakuje sumy kontrolnej albo się nie zgadza. Zgodna suma kontrolna nie potwierdza tożsamości wydawcy.

W miejsce `FILE` wpisz nazwę pliku:

Windows · `(Get-FileHash -Algorithm SHA256 -LiteralPath 'FILE').Hash`<br>
macOS · `shasum -a 256 'FILE'`<br>
Linux · `sha256sum 'FILE'`

[Co zrobić, gdy system wyświetla ostrzeżenie — instrukcja krok po kroku](docs/download-warnings.md#if-your-system-warns-about-a-download). Jaki masz komputer Mac? W menu Apple wybierz **Ten Mac** — zobaczysz tam nazwę układu lub procesora. Aktualizujesz aplikację? Najpierw [zachowaj kopię swoich danych](docs/storage.md#move-to-another-computer).

</details>

| System | Pobierz |
| --- | --- |
| **Windows** (x64, prawie każdy komputer) | [Instalator](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-windows-x64-setup.exe) · [Przenośny ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-windows-x64-portable.zip) |
| **Mac**, układ Apple (M1 i nowsze) | [DMG](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-macos-arm64.dmg) · [ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-macos-arm64.zip) |
| **Mac**, procesor Intel | [DMG](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-macos-x86_64.dmg) · [ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-macos-x86_64.zip) |
| **Linux** | [AppImage x86_64](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-linux-x86_64.AppImage) · [AppImage ARM64](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-linux-arm64.AppImage) |
| **Android** 10 lub nowszy (ARM64, większość telefonów) | [Workbench VPN (APK)](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/workbench-vpn-4.0.0-android-arm64.apk) · [SHA-256](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/workbench-vpn-4.0.0-android-arm64.apk.sha256) |
| **iPhone** | [Trzy sposoby połączenia, bez naszej aplikacji](docs/start/phone-iphone.pl.md) |
| Dowolny system z Pythonem 3.11 lub nowszym | [Python wheel](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy_workbench-4.0.0-py3-none-any.whl) · [Konfiguracja](docs/manual.en.md#install) |

[Wszystkie pliki do pobrania](https://github.com/DavidVoitenko/proxy-workbench/releases/tag/v4.0.0) · [SHA256SUMS](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/SHA256SUMS) · [Kod źródłowy](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-v4.0.0.tar.gz)

<table>
<tr>

<td width="50%" valign="top">

### Otwieraj zablokowane strony

Darmowy VPN na komputer i telefon.

**1.** Otwórz aplikację i wybierz **Otwarty internet**.

**2.** Naciśnij **Połącz**. Aplikacja raz zapyta, czy może używać darmowych serwerów innych osób.

**3.** Poczekaj na komunikat **Połączono** i otwórz stronę.

<a href="docs/start/connect.pl.md"><img src="docs/assets/screenshots/open/connected.webp" alt="Widok Otwarty internet po połączeniu, z krajem i dużym okrągłym przyciskiem"></a>

**[Jak połączyć się krok po kroku →](docs/start/connect.pl.md)**

</td>

<td width="50%" valign="top">

### Znajdź działające proxy

Darmowe adresy do testów, skryptów i programów.

**1.** Otwórz **Skanowanie → Szybki start** i wybierz cel albo wpisz stronę do sprawdzenia.

**2.** Naciśnij **Znajdź i sprawdź**. Aplikacja zostawi tylko proxy, które naprawdę otwierają tę stronę.

**3.** Naciśnij **Kopiuj** albo podaj programowi jeden adres, który sam zmienia proxy.

<a href="docs/start/find-free-proxies.pl.md"><img src="docs/assets/screenshots/open/quick-start-found.webp" alt="Szybki start znalazł działające proxy i pokazuje przycisk Kopiuj"></a>

**[Jak znaleźć proxy krok po kroku →](docs/start/find-free-proxies.pl.md)**

</td>

</tr>
</table>

## Za darmo albo z własnym serwerem

Aplikacja zawsze jest darmowa. Wybierasz, czyich serwerów używa, i w każdej chwili możesz to zmienić.

|  | Darmowe serwery innych osób | Płatny VPN lub proxy | Własny serwer |
| --- | --- | --- | --- |
| **Cena** | Za darmo | Według cennika sprzedawcy | Wynajem małego serwera u firmy hostingowej |
| **Szybkość** | Za każdym razem inna. Aplikacja wybiera najszybszy znaleziony serwer | Zwykle stała, zależy od sprzedawcy | Stała, nikt inny z niego nie korzysta |
| **Kto widzi, jakie strony otwierasz** | Nieznajoma osoba prowadząca serwer | Sprzedawca | Firma hostingowa widzi adresy i wie, kto płaci |
| **Do czego się nadaje** | Strony, wiadomości i wideo. Nie do haseł ani banku | Na co dzień, gdy potrzebujesz stałego adresu w wybranym kraju | Na co dzień, do poczty i pracy, także do udostępnienia rodzinie |
| **Jak zacząć** | [Naciśnij jeden przycisk](docs/start/connect.pl.md) | [Paste the line from the seller](docs/start/own-proxy.pl.md) | [Pozwól aplikacji skonfigurować serwer](docs/start/own-server.pl.md) |

## Wszystko, co potrafi aplikacja

### VPN na komputerze

- **[Jeden przycisk](docs/start/connect.pl.md).** Aplikacja sama próbuje po kolei własnych serwerów, połączenia bez serwera, darmowych serwerów, sprawdzonych darmowych proxy i Tora.
- **[Kraj](docs/start/connect.pl.md).** Najszybszy albo dowolny inny z listy.
- **[Your own proxy](docs/start/own-proxy.pl.md).** Paste the line from the seller and press **Check and connect**.
- **[Gdy serwer przestanie działać](docs/start/connect.pl.md),** aplikacja przełączy się na kolejny działający.
- **[Cały komputer czy tylko przeglądarka](docs/start/whole-computer.pl.md).** Ty wybierasz, które programy korzystają z VPN.
- **[Które strony](docs/start/whole-computer.pl.md).** Wszystkie, tylko te z listy albo wszystkie oprócz nich, na przykład strony banków.
- **[Strony, które muszą się otwierać](docs/start/connect.pl.md).** Podaj do ośmiu. Aplikacja połączy się tylko przez serwer, który otwiera każdą z nich.
- **[Ukryj mój adres](docs/start/connect.pl.md).** Aplikacja pominie wtedy wszystkie sposoby, przy których strony widzą Twój adres.
- **[Brak internetu po zerwaniu połączenia](docs/start/whole-computer.pl.md).** Strony poczekają na VPN, zamiast otworzyć się poza nim. Ta opcja jest domyślnie wyłączona.
- **[Połącz ponownie po uruchomieniu komputera](docs/start/connect.pl.md),** jeśli wcześniej było połączenie.
- **[Menu obok zegara](docs/start/connect.pl.md).** Pokazuje stan połączenia i pozwala się rozłączyć bez otwierania aplikacji.
- **[Strona bez serwera](docs/start/site-does-not-open.pl.md).** Aplikacja wysyła nazwę strony we fragmentach, których niektóre blokady nie rozpoznają.
- **[Telegram](docs/start/telegram.pl.md).** Wiadomości wracają bez serwera i bez konta w innym miejscu.
- **[Szyfrowany DNS](docs/manual.en.md#open).** Sieć nie może odczytać ani podmienić adresów wyszukiwanych stron.
- **[Inny adres](docs/manual.en.md#open).** Wybierz inny serwer albo uzyskaj nowy adres dla swojego modemu, proxy mobilnego lub serwera w chmurze.
- **[Dlaczego strona się nie otwiera](docs/start/site-does-not-open.pl.md).** Wpisz adres, a aplikacja wyjaśni przyczynę prostymi słowami i pokaże przycisk, który może pomóc.

### Android

- **[Ten sam przycisk w telefonie](docs/start/phone-android.pl.md).** Nasza aplikacja, bez komputera i konta.
- **[Kraje](docs/start/phone-android.pl.md).** Najszybszy albo wybrany przez Ciebie.
- **[Które aplikacje korzystają z VPN](docs/start/phone-android.pl.md).** Bank i inne aplikacje możesz zostawić poza VPN.
- **[Własny serwer](docs/start/phone-android.pl.md).** Wklej link, zeskanuj kod albo otwórz plik.
- **[Strona się nie otwiera?](docs/start/phone-android.pl.md)** Telefon sam znajdzie przyczynę.
- **[Przekaż aplikację bliskiej osobie](docs/start/without-internet.pl.md).** Można ją wysłać z telefonu na telefon nawet bez internetu.

Aplikacja jest nowa i nikt nie wypróbował jej jeszcze na prawdziwym telefonie.

### iPhone — trzy sposoby

- **[Bez własnego serwera](docs/start/phone-iphone.pl.md).** Komputer znajduje darmowe serwery i przekazuje telefonowi samoodświeżającą się listę.
- **[Bez żadnej aplikacji](docs/start/phone-iphone.pl.md).** iPhone łączy się z internetem przez komputer w tej samej sieci Wi-Fi.
- **[Z własnym linkiem lub serwerem](docs/start/phone-iphone.pl.md).** Aplikacja z App Store skanuje kod wyświetlony na komputerze.

Te sposoby sprawdzono bez prawdziwego iPhone’a.

### Usługi AI

- **[Rzeczywiste sprawdzenie](docs/start/ai-services.pl.md).** ChatGPT, Claude, Gemini, Copilot, Grok, Perplexity, DeepSeek, Midjourney i Mistral: sprawdź, czy każda z nich akceptuje Twój adres i kraj.
- **[Znajdź sposób i połącz](docs/start/ai-services.pl.md).** Zaznacz potrzebne usługi, a aplikacja poszuka adresu akceptowanego przez wszystkie.

### Sieci, w których otwierają się tylko zatwierdzone strony

- **[Sprawdź](docs/start/allowed-sites-only.pl.md)**, czy Twoja sieć należy do takich sieci.
- **[Zapas serwerów](docs/start/allowed-sites-only.pl.md).** Gdy sieć jeszcze działa, aplikacja zapisze do 200 sprawdzonych serwerów na dzień, gdy nie da się już nic pobrać.

Nikt nie może obiecać, że uda się ominąć takie ograniczenia. To zależy od operatora i regionu, a sytuacja zmienia się z dnia na dzień.

### Dla innych osób

- **[Przekaż aplikację bez internetu](docs/start/without-internet.pl.md).** Na pendrivie, przez Wi-Fi albo za pomocą kodów na ekranie.
- **[Linki chronione hasłem](docs/start/without-internet.pl.md).** Serwery przeniesiesz w jednym zabezpieczonym pliku.
- **[Połącz telefon](docs/start/phone-iphone.pl.md)** za pomocą kodu QR.

### Proxy

- **[Darmowe listy](docs/start/find-free-proxies.pl.md).** 80 publicznych list jest już w aplikacji. Możesz dodać własne.
- **[Własne proxy w różnych formatach](docs/start/own-proxy.pl.md).** Wklej wiersz, tabelę, wiadomość od sprzedawcy albo link.
- **[VPN przez darmowe proxy](docs/start/free-proxies-vpn.pl.md).** Aplikacja połączy się tylko wtedy, gdy potrzebne Ci strony otwierają się przez proxy.
- **[Sprawdzanie wybranych stron](docs/start/check-my-list.pl.md).** Rzeczywiste zapytania, tyle razy, ile chcesz, z oczekiwanym wynikiem.
- **[Kraj, szybkość i czas odpowiedzi](docs/speed-test.md)** każdego proxy.
- **[Anonimowość](docs/manual.en.md#check).** Sprawdź, czy proxy przekazuje stronie Twój adres.
- **[Podrobione certyfikaty](docs/start/free-proxies-vpn.pl.md).** Aplikacja pomija proxy, które podmienia certyfikat strony.
- **[Przyczyny](docs/manual.en.md#check).** Przy każdej nieudanej próbie znajdziesz wyjaśnienie: brak odpowiedzi, złe hasło, odmowa strony i inne.
- **[Historia](docs/manual.en.md#check).** Wcześniejsze wyniki zostają, więc sprawdzisz, które proxy działają najdłużej.
- **[Harmonogramy](docs/schedule-cli.md).** Aplikacja ponawia testy w wybranych godzinach, także na domowym serwerze.
- **[Płatne konta](docs/provider-adapters.md).** Pobierz listę od dostawcy i porównaj dostawców na stronach, które wybierzesz.
- **[Działanie na domowym routerze](docs/start/find-free-proxies.pl.md).** Gdy router odmawia nowych połączeń, wyszukiwanie zwalnia i ponawia próbę.

### Jeden adres dla programów

- **[Jeden adres](docs/start/one-address.pl.md),** `127.0.0.1:8899`, obsługuje HTTP i SOCKS5, a dla każdego połączenia wybiera działające proxy.
- **[Automatyczna zmiana](docs/exit-rotation.md)**, gdy strona odmawia dostępu, połączenie się urywa albo minie kilka minut.
- **[Własne i płatne proxy](docs/exit-rotation.md)** też biorą udział. Płatne mają dzienny limit.
- **[Proxy mobilne](docs/exit-rotation.md).** Aplikacja otwiera link dostawcy i czeka na nowy adres.
- **[Jeden stały adres](docs/manual.en.md#gateway).** Nazwa sesji w loginie utrzymuje to samo proxy przez wybrany czas.
- **[Grupy](docs/group-ports.md).** Jeden port dla jednego kraju, drugi do innego zadania.
- **[Twoja sieć domowa](docs/manual.en.md#gateway).** Inne urządzenia mogą używać tego adresu po podaniu hasła.

### Eksport

- **[Pliki](docs/manual.en.md#export).** TXT, CSV, JSON, lista dla proxychains, plik PAC albo własny format.
- **[Przeglądarki antydetekcyjne](docs/antidetect.md).** AdsPower, Dolphin Anty, GoLogin, Multilogin, Octo Browser, Undetectable, Incogniton, MoreLogin i Kameleo.
- **[Clash i sing-box](docs/manual.en.md#export).** Gotowe profile do tych programów.
- **[Własna pula IPv6](docs/ipv6-prefix.md).** Jeden wynajęty serwer zamienia się w proxy, które przy każdym połączeniu dostaje nowy adres.

### Automatyzacja

- **[API](docs/api.md).** Uruchamiaj testy i odczytuj wyniki przez lokalne HTTP.
- **[MCP](docs/mcp-status.md).** Lokalny serwer dla agentów AI. Odczytuje dane, dopóki nie pozwolisz mu na więcej.
- **[n8n](docs/n8n.md).** Społecznościowe węzły `n8n-nodes-proxy-workbench`.
- **[Docker](docs/docker.md).** Testy, API i brama na serwerze lub NAS-ie.
- **[Wiersz poleceń](docs/guide.md).** Prawie wszystko działa też w terminalu: `proxy-workbench --help`.

### Wygoda i prywatność

- **12 języków,** ciemny i jasny motyw.
- **Bez konta** i bez statystyk użycia.
- **[Wszystko zostaje u Ciebie](docs/privacy.md).** Linki, ustawienia i wyniki są w jednym folderze na komputerze.
- **[Przenieś dane na inny komputer](docs/storage.md#move-to-another-computer).** Zabierz ze sobą kopię tego folderu.

### For experienced people

- **[Własny serwer lub proxy](docs/start/i-have-a-key.pl.md).** Linki i subskrypcje: VLESS, VMess, Trojan, Shadowsocks, Hysteria 2, TUIC, AnyTLS, WireGuard i AmneziaWG.
- **[Nowy serwer w jednym kroku](docs/start/own-server.pl.md).** Wynajmij serwer z Debianem lub Ubuntu. Aplikacja pokaże każdą zmianę i go skonfiguruje.
- **[Udostępnij swój internet](docs/start/help-relatives.pl.md).** Bliska osoba połączy się przez Twój komputer. Ustawisz dzienny limit.
- **[Własny serwer wejściowy](docs/start/own-entry-server.pl.md).** Siedem kroków; zanim zapłacisz za więcej, adres zostanie sprawdzony.
- **[Tor](docs/start/connect.pl.md).** Potrzebny jest Tor Browser na komputerze. Program ma mosty na sieci, które blokują Tora.
- **[Cloudflare WARP](docs/start/connect.pl.md).** Po zaakceptowaniu warunków Cloudflare aplikacja pobierze dla Ciebie darmowy link.
- **[Psiphon](docs/manual.en.md#open).** Użyj zainstalowanego już programu Psiphon jako kolejnego sposobu połączenia.
- **[Gdy nic innego nie działa](docs/manual.en.md#open).** Tunel przez DNS lub serwer do rozmów (TURN), dla zaawansowanych użytkowników.
- **[Pomóż nieznajomym korzystać z Tora](docs/manual.en.md#open).** Twój komputer przekazuje dalej zaszyfrowany ruch w wybranych przez Ciebie godzinach.
- **[Napisz, co działa u Twojego operatora](docs/manual.en.md#open).** To tekst bez danych osobowych, który możesz przeczytać przed wysłaniem.

You do not need any of this to begin. Try the one button first.

## Instrukcje według potrzeb

Nie wiesz, od czego zacząć? [Odpowiedz na cztery pytania, a trafisz na właściwą stronę](docs/start/choose.pl.md).

- **Open sites:** [on this computer](docs/start/connect.pl.md) · [on Android](docs/start/phone-android.pl.md) · [on an iPhone](docs/start/phone-iphone.pl.md) · [through my own proxy](docs/start/own-proxy.pl.md) · [AI services](docs/start/ai-services.pl.md) · [Telegram](docs/start/telegram.pl.md) · [for the whole computer](docs/start/whole-computer.pl.md)
- **Proxy:** [znajdź darmowe](docs/start/find-free-proxies.pl.md) · [połącz się przez nie](docs/start/free-proxies-vpn.pl.md) · [sprawdź listę](docs/start/check-my-list.pl.md) · [jeden adres dla programu](docs/start/one-address.pl.md) · [skrypty, agenci AI, n8n](docs/start/api-mcp-n8n.pl.md)
- **Give the app to somebody:** [without internet](docs/start/without-internet.pl.md)
- **Problemy:** [aplikacja nie działa](docs/start/it-does-not-work.pl.md) · [strona się nie otwiera](docs/start/site-does-not-open.pl.md) · [otwierają się tylko niektóre strony](docs/start/allowed-sites-only.pl.md)
- **For experienced people:** [your own server](docs/start/i-have-a-key.pl.md) · [a new server](docs/start/own-server.pl.md) · [your own entry server](docs/start/own-entry-server.pl.md) · [share your internet](docs/start/help-relatives.pl.md)

[Podręcznik użytkownika](docs/manual.en.md) · [Wszystkie dokumenty](docs/README.md) · [Strona internetowa](https://davidvoitenko.github.io/proxy-workbench/)

## Co warto wiedzieć przed użyciem

- Żaden sposób nie działa w każdej sieci. Aplikacja próbuje kilku, ale czasem żaden nie pomaga.
- Projekt nie ma własnych serwerów i niczego nie sprzedaje. Darmowe serwery i proxy należą do obcych osób: nie wpisuj przez nie haseł ani nie otwieraj banku.
- VPN ukrywa Twój adres przed stronami, ale nie przed właścicielem serwera.
- Udany test dotyczy tej strony i tej chwili.
- Przepisy dotyczące VPN-ów i zablokowanych stron różnią się w zależności od kraju. Sprawdź, jakie obowiązują tam, gdzie mieszkasz.
- VPN przetestowano na prawdziwym silniku, serwerze Ubuntu i w sieci Tor. Nikt nie próbował go jeszcze w sieci z rzeczywistymi blokadami ani na prawdziwym telefonie. [Co zostało sprawdzone](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=tunnel)

## Prywatność

Bez konta, statystyk użycia i automatycznych raportów o awariach. Twoje linki i wyniki zostają na komputerze.<br>
Strony, serwery i proxy, z których korzystasz, widzą Twoje zapytania. [Co i gdzie jest zapisywane](docs/privacy.md)

## Dla programistów

Python 3.11 lub nowszy, lokalny interfejs webowy i natywna aplikacja na Androida. [Jak zorganizowany jest kod i jak go testować](CONTRIBUTING.pl.md) · [API](docs/api.md) · [MCP](docs/mcp-status.md) · [Plany](docs/next.pl.md) · [Historia zmian](CHANGELOG.md)

[![Indexed on TensorBlock MCP Index](https://mcp-index.tensorblock.co/v1/servers/github-davidvoitenko-proxy-workbench-5317a722/badge.svg)](https://www.tensorblock.co/mcp/servers/github-davidvoitenko-proxy-workbench-5317a722)

## Jak pomóc

Napisz, co działa u Ciebie, a co nie: [Dyskusje](https://github.com/DavidVoitenko/proxy-workbench/discussions), w dowolnym języku. Chcesz napisać kod? Wybierz [zadanie dla początkujących](https://github.com/DavidVoitenko/proxy-workbench/labels/good%20first%20issue). Każde zawiera listę plików i sposób sprawdzenia wyniku. Instrukcje znajdziesz w [CONTRIBUTING.md](CONTRIBUTING.pl.md).

Dziękujemy wszystkim, którzy pomogli:

[![Współtwórcy](https://contrib.rocks/image?repo=DavidVoitenko/proxy-workbench)](https://github.com/DavidVoitenko/proxy-workbench/graphs/contributors)

## Licencja

[MIT](LICENSE). Aplikacja na Androida ma własną licencję, [GPL-3.0](native/android-vpn/LICENSE).
