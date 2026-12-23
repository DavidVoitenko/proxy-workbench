<!-- Generated. Edit packaging/readme/pl.yml and run python packaging/readme/build.py -->

<div align="center">

<picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/hero-dark.webp"><img src="docs/assets/hero-light.webp" alt="Otwarta furtka ogrodowa, jasna ścieżka prowadząca do świecącego globu, laptop i telefon z dużym okrągłym przyciskiem zasilania" width="100%"></picture>

# Proxy Workbench

**Darmowy VPN i darmowe proxy w jednej aplikacji. Jeden przycisk, bez konta.**

Naciśnij **Połącz**: aplikacja sama szuka sposobu na otwarcie zablokowanych stron i się łączy.

<a href="#download"><img src="docs/assets/readme/download.pl.svg" alt="Pobierz" height="56"></a>

Windows · macOS · Linux · Android · iPhone z aplikacją z App Store

<a href="#download"><img src="https://img.shields.io/github/v/release/DavidVoitenko/proxy-workbench?label=wersja&amp;color=0f9d6b" alt="wersja" height="20"></a> <a href="#download"><img src="https://img.shields.io/github/downloads/DavidVoitenko/proxy-workbench/total?label=pobra%C5%84&amp;color=0f9d6b" alt="pobrań" height="20"></a> <a href="LICENSE"><img src="https://img.shields.io/static/v1?label=licencja&amp;message=MIT&amp;color=0f9d6b" alt="licencja" height="20"></a>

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

[Co zrobić, gdy system wyświetla ostrzeżenie — instrukcja krok po kroku](docs/download-warnings.md#if-your-system-warns-about-a-download). Jaki masz komputer Mac? W menu Apple wybierz **Ten Mac** — zobaczysz tam nazwę układu lub procesora. Aktualizujesz aplikację? Najpierw [zachowaj kopię swoich danych](docs/storage.md#move-to-another-computer): zamknij aplikację i samodzielnie skopiuj cały folder danych. Wbudowana kopia nie obejmuje linków VPN, własnych serwerów ani zapisanych proxy.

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

GitHub się komuś nie otwiera? [Przekaż aplikację bez internetu](docs/start/without-internet.pl.md).

<p align="center"><a href="docs/start/connect.pl.md"><img src="docs/assets/screenshots/open/connected.webp" alt="Widok Internet po połączeniu, z krajem i dużym okrągłym przyciskiem" width="76%"></a> <a href="docs/start/phone-android.pl.md"><img src="docs/assets/screenshots/open/android-on.webp" alt="Workbench VPN na telefonie: połączenie, kraj i szybkość" width="21%"></a></p>

<table>
<tr>

<td width="50%" valign="top">

### Otwieraj zablokowane strony

Darmowy VPN na komputer i telefon.

**1.** Otwórz aplikację i wybierz **Internet**.

**2.** Naciśnij **Połącz**. Aplikacja raz zapyta, czy może używać darmowych serwerów innych osób.

**3.** Poczekaj na komunikat **Połączono** albo **Włączone, bez serwera** i otwórz stronę.

**[Jak połączyć się krok po kroku →](docs/start/connect.pl.md)**

</td>

<td width="50%" valign="top">

### Znajdź działające proxy

Darmowe adresy do testów, skryptów i programów.

**1.** Wybierz **Test** i wpisz stronę do sprawdzenia albo zostaw pole puste.

**2.** Naciśnij **Szukaj**. Aplikacja zostawi tylko proxy, które naprawdę otwierają tę stronę.

**3.** Naciśnij **Kopiuj** albo podaj programowi jeden adres, który sam zmienia proxy.

**[Jak znaleźć proxy krok po kroku →](docs/start/find-free-proxies.pl.md)**

</td>

</tr>
</table>

## Za darmo albo z własnym proxy lub serwerem

Aplikacja zawsze jest darmowa. Zacznij od jednego przycisku. Jeśli chcesz mieć stały adres, użyj kupionego proxy. Masz kupiony VPN? W takim razie użyj jego aplikacji.

|  | Darmowe serwery innych osób | Własne proxy | Własny serwer, dla zaawansowanych |
| --- | --- | --- | --- |
| **Cena** | Za darmo | Według cennika sprzedawcy | Wynajem małego serwera u firmy hostingowej |
| **Szybkość** | Za każdym razem inna. Aplikacja wybiera najszybszy znaleziony serwer | Zwykle stała, zależy od sprzedawcy | Stała, nikt inny z niego nie korzysta |
| **Kto widzi, jakie strony otwierasz** | Nieznajoma osoba prowadząca serwer. Przy darmowym proxy lub bez serwera także Twój dostawca internetu | Sprzedawca i Twój dostawca internetu | Firma hostingowa widzi adresy i wie, kto płaci |
| **Do czego się nadaje** | Strony, wiadomości i wideo. Nie do haseł ani banku | Na co dzień, gdy potrzebujesz stałego adresu w wybranym kraju | Na co dzień, do poczty i pracy, także do udostępnienia rodzinie |
| **Jak zacząć** | [Naciśnij jeden przycisk](docs/start/connect.pl.md) | [Wklej wiersz od sprzedawcy](docs/start/own-proxy.pl.md) | [Pozwól aplikacji skonfigurować serwer](docs/start/own-server.pl.md) |

## Wszystko, co potrafi aplikacja

| Co potrafi aplikacja | Na komputerze | Na telefonie z Androidem |
| --- | --- | --- |
| Otwieraj zablokowane strony jednym przyciskiem | ✓ | ✓ |
| Wybierz kraj | ✓ | ✓ |
| Połącz się przez własne proxy | ✓ | ✓ |
| Nie kieruj ruchu banku przez VPN | ✓ | ✓ |
| Dowiedz się, dlaczego strona się nie otwiera | ✓ | ✓ |
| Znajdź sposób akceptowany przez usługi AI | ✓ |  |
| Przywróć Telegram bez serwera | ✓ |  |
| Zachowaj zapas serwerów na czas, gdy otwierają się tylko zatwierdzone strony | ✓ | ✓ |
| Znajdź darmowe proxy i sprawdź je na swoich stronach | ✓ |  |
| Jeden adres dla programów, za którym zmieniają się proxy | ✓ |  |
| Przekaż aplikację bez internetu | ✓ | ✓ |
| Połącz ponownie po uruchomieniu komputera | ✓ | ✓ |
| Aktualizuj aplikację automatycznie | ✓ | ✓ |
| API, MCP, n8n i Docker | ✓ |  |

Aplikacja Ci pomogła? Kliknij gwiazdkę u góry tej strony. Dzięki temu inni też ją znajdą.

<a href="https://github.com/DavidVoitenko/proxy-workbench"><img src="docs/assets/readme/star.svg" alt="Star" height="44"></a>

No GitHub account? Send somebody the [link to the website](https://davidvoitenko.github.io/proxy-workbench/).

### VPN na komputerze

- **[Jeden przycisk](docs/start/connect.pl.md).** Aplikacja sama szuka sposobu: bez serwera, przez darmowe serwery albo sprawdzone darmowe proxy.
- **[Kraj](docs/start/connect.pl.md).** Najszybszy albo dowolny inny z listy.
- **[Własne proxy](docs/start/own-proxy.pl.md).** Wklej wiersz od sprzedawcy i naciśnij **Sprawdź i połącz**.
- **[Gdy serwer przestanie działać](docs/start/connect.pl.md),** aplikacja przełączy się na kolejny działający. Jeśli zezwolisz na darmowe serwery, może wybrać jeden z nich.
- **[Cały komputer czy przeglądarka](docs/start/whole-computer.pl.md).** Jeden przełącznik obejmuje wszystkie programy. Bez niego VPN obsługuje przeglądarkę i większość programów.
- **[Które strony](docs/start/whole-computer.pl.md).** Wszystkie, tylko te z listy albo wszystkie oprócz nich, na przykład strony banków.
- **[Strony, które muszą się otwierać](docs/start/connect.pl.md).** Podaj do ośmiu. Aplikacja połączy się tylko sposobem, który otwiera każdą z nich.
- **[Zawsze ukrywaj mój adres](docs/start/connect.pl.md).** Aplikacja pomija wtedy sposoby bez serwera. Bez opcji **Cały komputer** połączenia w przeglądarce i niektórych programach mogą omijać VPN.
- **[Brak internetu po zerwaniu połączenia](docs/start/whole-computer.pl.md).** Ta opcja jest domyślnie wyłączona. Strony w przeglądarce poczekają na VPN, zamiast otworzyć się poza nim. Dla wszystkich programów włącz też **Cały komputer**.
- **[Łączy ponownie po uruchomieniu komputera](docs/start/connect.pl.md)**, jeśli zaznaczysz **Łącz po uruchomieniu komputera**. Gdy włączysz **Cały komputer**, sam naciśnij **Połącz** — system za każdym razem poprosi o zgodę.
- **[Menu obok zegara](docs/start/connect.pl.md)** na Macu. W Windowsie włącz najpierw **Tryb zaawansowany**, potem **Jak to działa → Warstwa w tle → Pokaż ikonę w zasobniku systemowym**, a na końcu naciśnij **Zastosuj**.
- **[Strona bez serwera](docs/start/site-does-not-open.pl.md).** Aplikacja wysyła nazwę strony we fragmentach, których niektóre blokady nie rozpoznają.
- **[Telegram](docs/start/telegram.pl.md).** Wiadomości wracają bez serwera i bez konta w innym miejscu.
- **[Szyfrowany DNS](docs/manual.en.md#open).** Aplikacja pyta o adresy stron przez chronione połączenie. Jeśli nikt tam nie odpowie, pyta sieć jak dotychczas.
- **[Inny adres](docs/manual.en.md#open).** Wybierz inny serwer albo uzyskaj nowy adres dla swojego modemu, proxy mobilnego lub serwera w chmurze.
- **[Dlaczego strona się nie otwiera](docs/start/site-does-not-open.pl.md).** Wpisz adres, a aplikacja wyjaśni przyczynę prostymi słowami i pokaże przycisk, który może pomóc.

### Android

- **[Ten sam przycisk w telefonie](docs/start/phone-android.pl.md).** Nasza aplikacja, bez komputera i konta.
- **[Kraje](docs/start/phone-android.pl.md).** Najszybszy albo wybrany przez Ciebie.
- **[Które aplikacje korzystają z VPN](docs/start/phone-android.pl.md).** Bank i inne aplikacje możesz zostawić poza VPN.
- **[Własne proxy](docs/start/phone-android.pl.md).** Wklej wiersz od sprzedawcy albo zeskanuj kod.
- **[Strona się nie otwiera?](docs/start/phone-android.pl.md)** Telefon sam znajdzie przyczynę.
- **[Przekaż aplikację bliskiej osobie](docs/start/without-internet.pl.md).** Można ją wysłać z telefonu na telefon nawet bez internetu.

Aplikację na Androida przetestowano w emulatorze z Androidem 10 i 14; udało się też połączyć na jednym prawdziwym telefonie. Nie sprawdzono jej jeszcze w sieci z rzeczywistymi blokadami.

<p><img src="docs/assets/screenshots/open/android-on.webp" alt="Workbench VPN na telefonie: połączenie, kraj i szybkość" width="30%"> <img src="docs/assets/screenshots/open/android-countries.webp" alt="Workbench VPN: strona Kraje, paski pokazują szybkość odpowiedzi" width="30%"> <img src="docs/assets/screenshots/open/android-own-proxy.webp" alt="Workbench VPN: strona Moje proxy z przyciskiem Sprawdź i połącz" width="30%"></p>

### iPhone — trzy sposoby

- **[Bez własnego serwera](docs/start/phone-iphone.pl.md).** Komputer znajduje darmowe serwery i przekazuje telefonowi samoodświeżającą się listę.
- **[Bez żadnej aplikacji](docs/start/phone-iphone.pl.md).** iPhone łączy się z internetem przez komputer w tej samej sieci Wi-Fi.
- **[Z własnym proxy](docs/start/phone-iphone.pl.md).** Po zeskanowaniu kodu z komputera telefon działa już bez niego.

Te sposoby sprawdzono bez prawdziwego iPhone’a.

### Usługi AI

- **[Rzeczywiste sprawdzenie](docs/start/ai-services.pl.md).** ChatGPT, Claude, Gemini, Copilot, Grok, Perplexity, DeepSeek, Midjourney i Mistral: sprawdź, czy każda z nich akceptuje Twój adres i kraj.
- **[Znajdź sposób i połącz](docs/start/ai-services.pl.md).** Zaznacz potrzebne usługi, a aplikacja poszuka adresu akceptowanego przez wszystkie.

### Sieci, w których otwierają się tylko zatwierdzone strony

- **[Sprawdź](docs/start/allowed-sites-only.pl.md).** Czy Twoja sieć do nich należy? Na razie aplikacja zna zatwierdzone strony tylko w jednym kraju. Instrukcja pokazuje, jak sprawdzić to ręcznie.
- **[Zapas serwerów](docs/start/allowed-sites-only.pl.md).** Gdy sieć jeszcze działa, aplikacja zapisze do 200 sprawdzonych serwerów na dzień, gdy nie da się już nic pobrać.

Nikt nie może obiecać, że uda się ominąć takie ograniczenia. To zależy od operatora i regionu, a sytuacja zmienia się z dnia na dzień.

### Dla innych osób

- **[Przekaż aplikację bez internetu](docs/start/without-internet.pl.md).** Na pendrivie, przez Wi-Fi albo za pomocą kodów na ekranie.
- **[Z hasłem](docs/start/without-internet.pl.md).** Działające serwery możesz przenieść w jednym zabezpieczonym pliku.
- **[Połącz telefon](docs/start/phone-iphone.pl.md)** za pomocą kodu QR.

### Proxy

- **[Darmowe listy](docs/start/find-free-proxies.pl.md).** 112 publicznych list jest już w aplikacji. Możesz dodać własne.
- **[Własne proxy w różnych formatach](docs/start/own-proxy.pl.md).** Wklej wiersz, tabelę, wiadomość od sprzedawcy albo link.
- **[VPN przez darmowe proxy](docs/start/free-proxies-vpn.pl.md).** Aplikacja połączy się tylko wtedy, gdy potrzebne Ci strony otwierają się przez proxy.
- **[Sprawdzanie wybranych stron](docs/start/check-my-list.pl.md).** Rzeczywiste zapytania, tyle razy, ile chcesz, z oczekiwanym wynikiem.
- **[Kraj, szybkość i czas odpowiedzi](docs/speed-test.md)** każdego proxy.
- **[Anonimowość](docs/manual.en.md#check).** Sprawdź, czy proxy przekazuje stronie Twój adres.
- **[Podrobione certyfikaty](docs/start/free-proxies-vpn.pl.md).** Aplikacja pomija proxy, które zostanie przyłapane na podmianie certyfikatu sprawdzanej strony.
- **[Przyczyny](docs/manual.en.md#check).** Przy każdej nieudanej próbie znajdziesz wyjaśnienie: brak odpowiedzi, złe hasło, odmowa strony i inne.
- **[Historia](docs/manual.en.md#check).** Wcześniejsze wyniki zostają, więc sprawdzisz, które proxy działają najdłużej.
- **[Harmonogramy](docs/schedule-cli.md).** Aplikacja ponawia testy w wybranych godzinach, także na domowym serwerze.
- **[Płatne konta](docs/provider-adapters.md).** Pobierz listę od dostawcy i porównaj dostawców na stronach, które wybierzesz.
- **[Działanie na domowym routerze](docs/start/find-free-proxies.pl.md).** Gdy router odmawia nowych połączeń, wyszukiwanie zwalnia i ponawia próbę.

<a href="docs/start/find-free-proxies.pl.md"><img src="docs/assets/screenshots/open/quick-start-found.webp" alt="Aplikacja znalazła działające proxy i pokazuje przycisk Kopiuj" width="100%"></a>

### Jeden adres dla programów

- **[Jeden adres](docs/start/one-address.pl.md),** `127.0.0.1:8899` z loginem i hasłem obsługuje HTTP i SOCKS5, a dla każdego połączenia wybiera działające proxy.
- **[Automatyczna zmiana](docs/exit-rotation.md)** po włączeniu tej opcji, gdy połączenie się urwie albo minie kilka minut. Gdy strona https:// odmówi dostępu, naciśnij **Zmień teraz** albo zleć to skryptowi.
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
- **[GitHub Action](docs/github-action.md).** Tests a list of proxies, or your own proxy server, in a repository and makes a badge with real numbers.
- **[Rozszerzenie do przeglądarki](docs/browser-extension.md)** do Chrome i Firefoksa. Są też gotowe pliki dla [Home Assistant](docs/home-assistant.md), [Grafany](docs/group-metrics.md) i [Crawlee](docs/crawlee.md).
- **[Wiersz poleceń](docs/guide.md).** Prawie wszystko działa też w terminalu: `proxy-workbench --help` w pakiecie Pythona, `proxy-workbench-cli --help` w instalatorze Windows.

### Wygoda i prywatność

- **12 języków,** ciemny i jasny motyw.
- **[Aplikacja aktualizuje się sama](docs/auto-update.md)** z GitHuba i najpierw sprawdza plik. Na Macu ostatni krok wykonujesz samodzielnie, a Android może poprosić o potwierdzenie. Możesz to wyłączyć.
- **Bez konta** i bez statystyk użycia.
- **[Twoje linki i wyniki zostają na komputerze](docs/privacy.md),** w jednym folderze razem z ustawieniami.
- **[Przenieś dane na inny komputer](docs/start/new-computer.pl.md).** Zamknij aplikację i samodzielnie skopiuj cały folder danych. Wbudowana kopia nie obejmuje linków VPN, własnych serwerów ani zapisanych proxy.

### Dla zaawansowanych

- **[Podłącz własny serwer](docs/start/i-have-a-key.pl.md).** Linki i subskrypcje: VLESS, VMess, Trojan, Shadowsocks, Hysteria 2, TUIC, AnyTLS, WireGuard i AmneziaWG.
- **[Nowy serwer w jednym kroku](docs/start/own-server.pl.md).** Wynajmij serwer z Debianem lub Ubuntu. Aplikacja pokaże każdą zmianę i go skonfiguruje.
- **[Udostępnij swój internet](docs/start/help-relatives.pl.md).** Bliska osoba połączy się przez Twój komputer. Ustawisz dzienny limit.
- **[Własny serwer wejściowy](docs/start/own-entry-server.pl.md).** Siedem kroków; zanim zapłacisz za więcej, adres zostanie sprawdzony.
- **[Tor](docs/start/connect.pl.md).** Potrzebny jest Tor Browser na komputerze. Program ma mosty na sieci, które blokują Tora.
- **[Cloudflare WARP](docs/start/connect.pl.md).** Po zaakceptowaniu warunków Cloudflare aplikacja pobierze dla Ciebie darmowy link.
- **[Psiphon](docs/manual.en.md#open).** Działa z konsolową wersją Psiphona i jej plikiem ustawień, które musisz mieć.
- **[Gdy nic innego nie działa](docs/manual.en.md#open).** Tunel przez DNS lub serwer do rozmów (TURN).
- **[Pomóż nieznajomym korzystać z Tora](docs/manual.en.md#open).** Twój komputer przekazuje dalej zaszyfrowany ruch w wybranych przez Ciebie godzinach.
- **[Napisz, co działa u Twojego operatora](docs/manual.en.md#open).** To tekst bez danych osobowych, który możesz przeczytać przed wysłaniem.

Na początek nic z tego nie jest potrzebne. Najpierw wypróbuj jeden przycisk.

<a id="where-it-works"></a>

## Where it works

There is no table yet. It appears when at least five people have written about the same kind of network in one country.

**[Tell whether it works in your network](https://github.com/DavidVoitenko/proxy-workbench/issues/new?template=where-it-works.yml)**: four choices, two minutes. What you post on GitHub is public and shows your GitHub name. If that can harm you, do not post: everything in the app works without it.

## Instrukcje według potrzeb

Nie wiesz, od czego zacząć? [Odpowiedz na cztery pytania, a trafisz na właściwą stronę](docs/start/choose.pl.md).

- **Otwieraj strony:** [na tym komputerze](docs/start/connect.pl.md) · [na Androidzie](docs/start/phone-android.pl.md) · [na iPhonie](docs/start/phone-iphone.pl.md) · [przez własne proxy](docs/start/own-proxy.pl.md) · [usługi AI](docs/start/ai-services.pl.md) · [Telegram](docs/start/telegram.pl.md) · [na całym komputerze](docs/start/whole-computer.pl.md)
- **Proxy:** [znajdź darmowe](docs/start/find-free-proxies.pl.md) · [połącz się przez nie](docs/start/free-proxies-vpn.pl.md) · [sprawdź listę](docs/start/check-my-list.pl.md) · [jeden adres dla programu](docs/start/one-address.pl.md) · [skrypty, agenci AI, n8n](docs/start/api-mcp-n8n.pl.md)
- **Przekaż komuś aplikację:** [bez internetu](docs/start/without-internet.pl.md)
- **Problem:** [nie działa](docs/start/it-does-not-work.pl.md) · [strona się nie otwiera](docs/start/site-does-not-open.pl.md) · [otwiera się tylko kilka stron](docs/start/allowed-sites-only.pl.md) · [przenieś dane na nowy komputer](docs/start/new-computer.pl.md) · [usuń aplikację](docs/start/remove-the-app.pl.md)
- **Dla zaawansowanych:** [własny serwer](docs/start/i-have-a-key.pl.md) · [nowy serwer](docs/start/own-server.pl.md) · [własny serwer wejściowy](docs/start/own-entry-server.pl.md) · [udostępnij internet](docs/start/help-relatives.pl.md)

[Podręcznik użytkownika](docs/manual.en.md) · [Wszystkie dokumenty](https://davidvoitenko.github.io/proxy-workbench/guides.pl.html) · [Strona internetowa](https://davidvoitenko.github.io/proxy-workbench/)

## Co warto wiedzieć przed użyciem

- Żaden sposób nie działa w każdej sieci. Aplikacja próbuje kilku, ale czasem żaden nie pomaga.
- Projekt nie ma własnych serwerów i niczego nie sprzedaje. Darmowe serwery i proxy należą do obcych osób: nie wpisuj przez nie haseł ani nie otwieraj banku.
- VPN ukrywa Twój adres przed stronami, ale nie przed właścicielem serwera.
- Udany test dotyczy tej strony i tej chwili.
- Przepisy dotyczące VPN-ów i zablokowanych stron różnią się w zależności od kraju. Sprawdź, jakie obowiązują tam, gdzie mieszkasz.
- Aplikację na Androida przetestowano w emulatorze z Androidem 10 i 14; udało się też połączyć na jednym prawdziwym telefonie. Nie sprawdzono jej jeszcze w sieci z rzeczywistymi blokadami.
- VPN na komputerze przetestowano na prawdziwym silniku, serwerze Ubuntu i w sieci Tor, ale nie w sieci z rzeczywistymi blokadami. [Co zostało sprawdzone](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=tunnel)

## Prywatność

Bez konta, statystyk użycia i automatycznych raportów o awariach. Twoje linki i wyniki zostają na komputerze.<br>
Strony, serwery i proxy, z których korzystasz, widzą Twoje zapytania. [Co i gdzie jest zapisywane](docs/privacy.md)

## Dla programistów

Python 3.11 lub nowszy, lokalny interfejs webowy i natywna aplikacja na Androida. [Jak zorganizowany jest kod i jak go testować](CONTRIBUTING.pl.md) · [API](docs/api.md) · [MCP](docs/mcp-status.md) · [Plany](docs/next.pl.md) · [Historia zmian](CHANGELOG.md)

[![Indexed on TensorBlock MCP Index](https://mcp-index.tensorblock.co/v1/servers/github-davidvoitenko-proxy-workbench-5317a722/badge.svg)](https://www.tensorblock.co/mcp/servers/github-davidvoitenko-proxy-workbench-5317a722)

<a id="help"></a>

## Help in 5 minutes

What you post on GitHub is public and shows your GitHub name. If that can harm you, do not post: everything in the app works without it.

- **1 minute.** [Vote for what comes next](https://github.com/DavidVoitenko/proxy-workbench/discussions/categories/ideas?discussions_q=category%3AIdeas+sort%3Atop): press the arrow beside an idea.
- **2 minutes.** [Tell whether it works in your network](https://github.com/DavidVoitenko/proxy-workbench/issues/new?template=where-it-works.yml): the country, the kind of network and what helped.
- **5 minutes.** [Correct a clumsy phrase](https://github.com/DavidVoitenko/proxy-workbench/issues/new?template=translation.yml) in your language.
- **5 minutes.** [Send a list](https://github.com/DavidVoitenko/proxy-workbench/issues/new?template=list.yml) of free proxies or servers that you have found or keep yourself.
- **Without a GitHub account.** Send the [link to the website](https://davidvoitenko.github.io/proxy-workbench/) to somebody who needs it. Votes and answers on GitHub need an account, the app does not.

Napisz, co działa u Ciebie, a co nie: [Dyskusje](https://github.com/DavidVoitenko/proxy-workbench/discussions), w dowolnym języku. Chcesz napisać kod? Wybierz [zadanie dla początkujących](https://github.com/DavidVoitenko/proxy-workbench/labels/good%20first%20issue). Każde zawiera listę plików i sposób sprawdzenia wyniku. Instrukcje znajdziesz w [CONTRIBUTING.md](CONTRIBUTING.pl.md).

Dziękujemy wszystkim, którzy pomogli:

<a href="https://github.com/olaf6630"><img src="https://avatars.githubusercontent.com/u/218727472?s=96&amp;v=4" alt="olaf6630" title="olaf6630" width="48" height="48"></a>
<a href="https://github.com/MuhammadArsalanSiddique"><img src="https://avatars.githubusercontent.com/u/354846928?s=96&amp;v=4" alt="MuhammadArsalanSiddique" title="MuhammadArsalanSiddique" width="48" height="48"></a>
<a href="https://github.com/offline20"><img src="https://avatars.githubusercontent.com/u/125842988?s=96&amp;v=4" alt="offline20" title="offline20" width="48" height="48"></a>
<a href="https://github.com/nextammy"><img src="https://avatars.githubusercontent.com/u/211279635?s=96&amp;v=4" alt="nextammy" title="nextammy" width="48" height="48"></a>
<a href="https://github.com/Thejas10042001"><img src="https://avatars.githubusercontent.com/u/124007430?s=96&amp;v=4" alt="Thejas10042001" title="Thejas10042001" width="48" height="48"></a>
<a href="https://github.com/sapeyasapeya-create"><img src="https://avatars.githubusercontent.com/u/369740036?s=96&amp;v=4" alt="sapeyasapeya-create" title="sapeyasapeya-create" width="48" height="48"></a>
<a href="https://github.com/Ayuush2444"><img src="https://avatars.githubusercontent.com/u/100771119?s=96&amp;v=4" alt="Ayuush2444" title="Ayuush2444" width="48" height="48"></a>
<a href="https://github.com/m7wr"><img src="https://avatars.githubusercontent.com/u/191619217?s=96&amp;v=4" alt="m7wr" title="m7wr" width="48" height="48"></a>
<a href="https://github.com/gravion-ux"><img src="https://avatars.githubusercontent.com/u/257365443?s=96&amp;v=4" alt="gravion-ux" title="gravion-ux" width="48" height="48"></a>
<a href="https://github.com/epangar"><img src="https://avatars.githubusercontent.com/u/27685802?s=96&amp;v=4" alt="epangar" title="epangar" width="48" height="48"></a>
<a href="https://github.com/techkayacodes"><img src="https://avatars.githubusercontent.com/u/74741855?s=96&amp;v=4" alt="techkayacodes" title="techkayacodes" width="48" height="48"></a>
<a href="https://github.com/Preethikka12"><img src="https://avatars.githubusercontent.com/u/228422776?s=96&amp;v=4" alt="Preethikka12" title="Preethikka12" width="48" height="48"></a>
<a href="https://github.com/sapeya-dev"><img src="https://avatars.githubusercontent.com/u/371130022?s=96&amp;v=4" alt="sapeya-dev" title="sapeya-dev" width="48" height="48"></a>
<a href="https://github.com/vishwajeetbedse"><img src="https://avatars.githubusercontent.com/u/224478983?s=96&amp;v=4" alt="vishwajeetbedse" title="vishwajeetbedse" width="48" height="48"></a>
<a href="https://github.com/wilsonccccc"><img src="https://avatars.githubusercontent.com/u/6146503?s=96&amp;v=4" alt="wilsonccccc" title="wilsonccccc" width="48" height="48"></a>
<a href="https://github.com/dantebo3010"><img src="https://avatars.githubusercontent.com/u/307646199?s=96&amp;v=4" alt="dantebo3010" title="dantebo3010" width="48" height="48"></a>
<a href="https://github.com/ds0008"><img src="https://avatars.githubusercontent.com/u/174370393?s=96&amp;v=4" alt="ds0008" title="ds0008" width="48" height="48"></a>
<a href="https://github.com/Pushkar-33"><img src="https://avatars.githubusercontent.com/u/311401442?s=96&amp;v=4" alt="Pushkar-33" title="Pushkar-33" width="48" height="48"></a>

## Licencja

[MIT](LICENSE). Aplikacja na Androida ma własną licencję, [GPL-3.0](native/android-vpn/LICENSE).
