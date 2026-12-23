<!-- Generated. Edit packaging/readme/pl.yml and run python packaging/readme/build.py -->

<div align="center">

<sub><a href="../../README.md">English</a> · <a href="README.ru.md">Русский</a> · <a href="README.uk.md">Українська</a> · <b>Polski</b> · <a href="README.de.md">Deutsch</a> · <a href="README.fr.md">Français</a> · <a href="README.es.md">Español</a> · <a href="README.pt.md">Português</a> · <a href="README.it.md">Italiano</a> · <a href="README.tr.md">Türkçe</a> · <a href="README.ja.md">日本語</a> · <a href="README.zh-CN.md">简体中文</a></sub>

<img src="../assets/icon.png" alt="" width="88">

# Proxy Workbench

### Darmowy VPN i darmowe proxy w jednej aplikacji.<br>Jeden przycisk, bez konta.

VPN: one button looks for a live server and connects when pages open through it.

Proxies: the app knows 112 public lists and keeps only the proxies that answer now.

Windows, macOS, Linux and Android. An iPhone connects through a computer.

<a href="#download"><img src="https://img.shields.io/github/v/release/DavidVoitenko/proxy-workbench?label=wersja&amp;color=0f9d6b" alt="wersja" height="20"></a> <a href="#download"><img src="https://img.shields.io/github/downloads/DavidVoitenko/proxy-workbench/total?label=pobra%C5%84&amp;color=0f9d6b" alt="pobrań" height="20"></a> <a href="#license"><img src="https://img.shields.io/static/v1?label=licencja&amp;message=MIT%20%C2%B7%20GPL-3.0&amp;color=0f9d6b" alt="licencja" height="20"></a>

<a href="https://davidvoitenko.github.io/proxy-workbench/start/connect.pl.html"><picture><source media="(prefers-color-scheme: dark)" srcset="../assets/screenshots/readme/connected-dark.pl.webp"><img src="../assets/screenshots/readme/connected-light.pl.webp" alt="Widok Internet po połączeniu, z krajem i dużym okrągłym przyciskiem" width="410"></picture></a> <a href="https://davidvoitenko.github.io/proxy-workbench/start/find-free-proxies.pl.html"><picture><source media="(prefers-color-scheme: dark)" srcset="../assets/screenshots/readme/quick-start-found-dark.pl.webp"><img src="../assets/screenshots/readme/quick-start-found-light.pl.webp" alt="Aplikacja znalazła działające proxy i pokazuje przycisk Kopiuj" width="410"></picture></a>

<sub>The app with example data.</sub>

<a href="https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/workbench-vpn-4.0.0-android-arm64.apk"><img src="../assets/buttons/android.svg" height="44" alt="Download for Android"></a> <a href="https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-windows-x64-setup.exe"><img src="../assets/buttons/windows.svg" height="44" alt="Download for Windows"></a> <a href="#download"><img src="../assets/buttons/mac.svg" height="44" alt="Choose the file for a Mac"></a> <a href="https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-linux-x86_64.AppImage"><img src="../assets/buttons/linux.svg" height="44" alt="Download for Linux"></a> <a href="https://davidvoitenko.github.io/proxy-workbench/start/phone-iphone.pl.html"><img src="../assets/buttons/iphone.svg" height="44" alt="Connect an iPhone, step by step"></a>

<sub>The files have no publisher signature yet: [how to check and open them](#check-the-file).</sub>

[Try it in the browser](https://davidvoitenko.github.io/proxy-workbench/demo.html?lang=pl) · [Is it safe?](#know) · [Everything it can do](#everything) · [Guides](#guides)

</div>

> Why free? The servers belong to other people, the project has none of its own. Do not type passwords or open your bank through them.

<a id="free-vpn"></a>

## Free VPN

1. Otwórz aplikację i wybierz **Internet**.
2. Naciśnij **Połącz**. Aplikacja raz zapyta, czy może używać darmowych serwerów innych osób.
3. Poczekaj na komunikat **Połączono** albo **Włączone, bez serwera** i otwórz stronę.

[Jak połączyć się krok po kroku](https://davidvoitenko.github.io/proxy-workbench/start/connect.pl.html)

<p align="center"><a href="https://davidvoitenko.github.io/proxy-workbench/start/phone-android.pl.html"><img src="../assets/screenshots/readme/android-on.webp" alt="Workbench VPN na telefonie: połączenie, kraj i szybkość" width="31%"></a> <a href="https://davidvoitenko.github.io/proxy-workbench/start/phone-android.pl.html"><img src="../assets/screenshots/readme/android-countries.webp" alt="Workbench VPN: strona Kraje, paski pokazują szybkość odpowiedzi" width="31%"></a> <a href="https://davidvoitenko.github.io/proxy-workbench/start/phone-android.pl.html"><img src="../assets/screenshots/readme/android-own-proxy.webp" alt="Workbench VPN: strona Moje proxy z przyciskiem Sprawdź i połącz" width="31%"></a><br><sub>The same button on an Android phone.</sub></p>

<a id="free-proxies"></a>

## Free proxies

1. Wybierz **Test** i wpisz stronę do sprawdzenia albo zostaw pole puste.
2. Naciśnij **Szukaj**. Aplikacja zostawi tylko proxy, które naprawdę otwierają tę stronę.
3. Naciśnij **Kopiuj** albo podaj programowi jeden adres, który sam zmienia proxy.

20 working proxies were found in 4 to 5 seconds, version 3.3.3 took 10 to 31 (our measurement on a home connection).

On an Android phone: **More → Free proxies → Find proxies**.

[Jak znaleźć proxy krok po kroku](https://davidvoitenko.github.io/proxy-workbench/start/find-free-proxies.pl.html)

<a id="know"></a>

## Co warto wiedzieć przed użyciem

| You use | Kto widzi, jakie strony otwierasz | Do czego się nadaje |
| --- | --- | --- |
| **Darmowe serwery innych osób**<br><sub>Za darmo</sub> | Nieznajoma osoba prowadząca serwer. Przy darmowym proxy lub bez serwera także Twój dostawca internetu | Strony, wiadomości i wideo. Nie do haseł ani banku<br>**Never:** passwords and the bank |
| **Własne proxy**<br><sub>Według cennika sprzedawcy</sub> | Sprzedawca i Twój dostawca internetu | Na co dzień, gdy potrzebujesz stałego adresu w wybranym kraju<br>**Never:** passwords without HTTPS |
| **Własny serwer, dla zaawansowanych**<br><sub>Wynajem małego serwera u firmy hostingowej</sub> | Firma hostingowa widzi adresy i wie, kto płaci | Na co dzień, do poczty i pracy, także do udostępnienia rodzinie<br>**Never:** giving its link to strangers |

Your address is not always hidden. If the screen says **On, without a server**, sites see your real one. [Always hide my address](https://davidvoitenko.github.io/proxy-workbench/start/connect.pl.html) rules that out. [Who sees what, in full](https://davidvoitenko.github.io/proxy-workbench/start/is-it-safe.html)<sup>EN</sup>

<details>
<summary><b>What else to know</b></summary>

- Żaden sposób nie działa w każdej sieci. Aplikacja próbuje kilku, ale czasem żaden nie pomaga.
- When everything but a few sites is closed for you, nobody gets out, and neither does this app.
- The owner of a free server or proxy can read and change pages without HTTPS.
- Przepisy dotyczące VPN-ów i zablokowanych stron różnią się w zależności od kraju. Sprawdź, jakie obowiązują tam, gdzie mieszkasz.

Bez konta, statystyk użycia i automatycznych raportów o awariach. Twoje linki i wyniki zostają na komputerze. Strony, serwery i proxy, z których korzystasz, widzą Twoje zapytania. [Co i gdzie jest zapisywane](../privacy.md)<sup>EN</sup>

</details>

<details>
<summary><b>How to check us</b></summary>

- GitHub builds the files from this code and signs a record of it: `gh attestation verify FILE --repo DavidVoitenko/proxy-workbench`.
- More than 18 000 automated tests run on Windows, macOS and Linux. [See the runs](https://github.com/DavidVoitenko/proxy-workbench/actions/workflows/ci.yml)
- Found a weakness? Tell us [privately](https://github.com/DavidVoitenko/proxy-workbench/security/advisories/new), not in a public issue.

Inside is [Mihomo v1.19.35](https://github.com/MetaCubeX/mihomo), the open-source program that carries the VPN. An installation with pip, or Docker, downloads it at the first connection, about 20 MB.

</details>

<a id="download"></a>

## Pobierz 4.0.0

<a id="check-the-file"></a>

<details>
<summary>Windows lub macOS ostrzega przed plikiem? Jak go sprawdzić i otworzyć</summary>

Wersje 4.0.0 na Maca i Windowsa nie mają podpisu wydawcy, więc system wyświetla ostrzeżenie. Najpierw sprawdź, czy nikt nie podmienił pliku: jego SHA-256, czyli 64-znakowy odcisk, musi zgadzać się z wpisem w [SHA256SUMS](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/SHA256SUMS). **Nie otwieraj pliku**, jeśli brakuje sumy kontrolnej albo się nie zgadza. Zgodna suma kontrolna nie potwierdza tożsamości wydawcy.

W miejsce `FILE` wpisz nazwę pliku:

Windows · `(Get-FileHash -Algorithm SHA256 -LiteralPath 'FILE').Hash`<br>
macOS · `shasum -a 256 'FILE'`<br>
Linux · `sha256sum 'FILE'`

[Co zrobić, gdy system wyświetla ostrzeżenie — instrukcja krok po kroku](../program/download-warnings.md#if-your-system-warns-about-a-download)<sup>EN</sup>. Jaki masz komputer Mac? W menu Apple wybierz **Ten Mac** — zobaczysz tam nazwę układu lub procesora. Aktualizujesz aplikację? Najpierw [zachowaj kopię swoich danych](../program/storage.md#move-to-another-computer)<sup>EN</sup>: zamknij aplikację i samodzielnie skopiuj cały folder danych. Wbudowana kopia nie obejmuje linków VPN, własnych serwerów ani zapisanych proxy.

</details>

| System | Pobierz |
| --- | --- |
| **Android** 10 lub nowszy (ARM64, większość telefonów) | [Download Workbench VPN (APK)](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/workbench-vpn-4.0.0-android-arm64.apk) · [How to install, step by step](https://davidvoitenko.github.io/proxy-workbench/start/phone-android.pl.html) · [TV, old phone, Chromebook](../phone/personal-vpn-android.md#which-file-to-take)<sup>EN</sup> |
| **iPhone** | [Trzy sposoby połączenia, bez naszej aplikacji](https://davidvoitenko.github.io/proxy-workbench/start/phone-iphone.pl.html) |
| **Windows** (x64, prawie każdy komputer) | [Instalator](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-windows-x64-setup.exe) · [Przenośny ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-windows-x64-portable.zip) |
| **Mac**, układ Apple (M1 i nowsze) | [DMG](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-macos-arm64.dmg) · [ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-macos-arm64.zip) |
| **Mac**, procesor Intel | [DMG](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-macos-x86_64.dmg) · [ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-macos-x86_64.zip) |
| **Linux** | [AppImage x86_64](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-linux-x86_64.AppImage) · [AppImage ARM64](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-linux-arm64.AppImage) |
| Dowolny system z Pythonem 3.11 lub nowszym | [Python wheel](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy_workbench-4.0.0-py3-none-any.whl) · [Konfiguracja](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#install) |

[Wszystkie pliki do pobrania](https://github.com/DavidVoitenko/proxy-workbench/releases/tag/v4.0.0) · [SHA256SUMS](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/SHA256SUMS) · [Kod źródłowy](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-v4.0.0.tar.gz)

Did it help? A star on the [project page](https://github.com/DavidVoitenko/proxy-workbench) makes the app easier to find. Everybody can see who gave one.

<a href="https://github.com/DavidVoitenko/proxy-workbench"><img src="../assets/buttons/star.svg" height="44" alt="Star"></a>

GitHub się komuś nie otwiera? [Przekaż aplikację bez internetu](https://davidvoitenko.github.io/proxy-workbench/start/without-internet.pl.html).

---

<a id="everything"></a>

# Wszystko, co potrafi aplikacja

## Simple

| Function | <sub>Na komputerze</sub> | <sub>Na telefonie z Androidem</sub> |
| --- | :---: | :---: |
| Otwieraj zablokowane strony jednym przyciskiem | ✓ | ✓ |
| Wybierz kraj | ✓ | ✓ |
| Sprawdź szybkość, reputację adresu i czy coś omija VPN | ✓ | ✓ |
| Połącz się przez własne proxy | ✓ | ✓ |
| Znajdź sposób akceptowany przez usługi AI | ✓ | ✓ |
| Znajdź darmowe proxy i sprawdź je na swoich stronach | ✓ | ✓ |
| Dowiedz się, dlaczego strona się nie otwiera | ✓ | ✓ |
| Nie kieruj ruchu banku przez VPN | ✓ | ✓ |
| Łącz się tylko przez serwer, który otwiera potrzebne Ci strony | ✓ | ✓ |
| Dwa serwery po kolei: żaden właściciel nie widzi jednocześnie Ciebie i odwiedzanych stron | ✓ | ✓ |
| Blokuj obcy serwer, który podmienia strony, i nie otwieraj przez niego stron bez szyfrowania | ✓ | ✓ |
| Blokuj reklamy i moduły śledzące podczas połączenia | ✓ | ✓ |
| Sprawdź, czy działają gry i rozmowy | ✓ | ✓ |
| Zachowaj zapas serwerów na czas, gdy otwierają się tylko zatwierdzone strony | ✓ | ✓ |
| Przekaż aplikację bez internetu | ✓ | ✓ |
| Połącz ponownie po uruchomieniu komputera | ✓ | ✓ |
| Nasza aplikacja na telewizor z Android TV lub Google TV | – | ✓ |
| Przywróć Telegram bez serwera | ✓ | – |
| Pomiń kraje, w których nie chcesz się znajdować | ✓ | – |
| Podłącz konsolę, telewizor lub router | ✓ | – |
| Check proxies on your own site | ✓ | – |
| Przywróć ustawienia przed usunięciem aplikacji | ✓ | – |

The same and more, each function with its guide:

<details>
<summary><b>VPN na komputerze</b> · <b>19</b></summary>

- [Jeden przycisk](https://davidvoitenko.github.io/proxy-workbench/start/connect.pl.html). Aplikacja sama szuka sposobu: bez serwera, przez darmowe serwery albo sprawdzone darmowe proxy.
- [Country](https://davidvoitenko.github.io/proxy-workbench/start/choose-country.html)<sup>EN</sup>. The fastest one, or any country of the free lists: the app looks for a server there and checks that sites really see that country.
- [Leave out countries](../vpn/internet-connection.md)<sup>EN</sup> where you do not want to be, for example your own.
- [Speed and a clean address](https://davidvoitenko.github.io/proxy-workbench/start/check-connection.html)<sup>EN</sup>. One button shows the speed, how sites see the address and whether anything goes past the VPN.
- [Własne proxy](https://davidvoitenko.github.io/proxy-workbench/start/own-proxy.pl.html). Wklej wiersz od sprzedawcy i naciśnij **Sprawdź i połącz**.
- [Gdy serwer przestanie działać](https://davidvoitenko.github.io/proxy-workbench/start/connect.pl.html), aplikacja przełączy się na kolejny działający. Jeśli zezwolisz na darmowe serwery, może wybrać jeden z nich.
- [Cały komputer czy przeglądarka](https://davidvoitenko.github.io/proxy-workbench/start/whole-computer.pl.html). Jeden przełącznik obejmuje wszystkie programy. Bez niego VPN obsługuje przeglądarkę i większość programów.
- [A console, a TV or a router](https://davidvoitenko.github.io/proxy-workbench/start/tv-console-router.html)<sup>EN</sup>. The computer gives a PlayStation, a Switch or a TV an address, and a router a file.
- [Które strony](https://davidvoitenko.github.io/proxy-workbench/start/whole-computer.pl.html). Wszystkie, tylko te z listy albo wszystkie oprócz nich, na przykład strony banków.
- [Programs without the VPN](https://davidvoitenko.github.io/proxy-workbench/start/one-program.html)<sup>EN</sup>. Choose the file of the program itself: Snap, Flatpak and AppImage do not work this way. On a Mac with macOS 27 list the sites instead.
- [Block ads and trackers](../vpn/internet-connection.md)<sup>EN</sup>. Off at first. Ads inside videos may stay.
- [Zawsze ukrywaj mój adres](https://davidvoitenko.github.io/proxy-workbench/start/connect.pl.html). Aplikacja pomija wtedy sposoby bez serwera. Bez opcji **Cały komputer** połączenia w przeglądarce i niektórych programach mogą omijać VPN.
- [Protection from strangers’ servers](../vpn/strangers-servers.md)<sup>EN</sup>. A free server that swaps a certificate or changes a page is dropped, and unencrypted pages do not go through it.
- [Double protection](../vpn/double-protection.md)<sup>EN</sup>. Two servers in a row in two countries: nobody on the way knows both you and your sites. It is slower.
- [Brak internetu po zerwaniu połączenia](https://davidvoitenko.github.io/proxy-workbench/start/whole-computer.pl.html). Ta opcja jest domyślnie wyłączona. Strony w przeglądarce poczekają na VPN, zamiast otworzyć się poza nim. Dla wszystkich programów włącz też **Cały komputer**.
- [A message when the connection is lost](../vpn/internet-connection.md)<sup>EN</sup>, also while the page is closed.
- [Łączy ponownie po uruchomieniu komputera](https://davidvoitenko.github.io/proxy-workbench/start/connect.pl.html), jeśli zaznaczysz **Łącz po uruchomieniu komputera**. Gdy włączysz **Cały komputer**, sam naciśnij **Połącz** — system za każdym razem poprosi o zgodę.
- [Telegram](https://davidvoitenko.github.io/proxy-workbench/start/telegram.pl.html). Wiadomości wracają bez serwera i bez konta w innym miejscu.
- [Dlaczego strona się nie otwiera](https://davidvoitenko.github.io/proxy-workbench/start/site-does-not-open.pl.html). Wpisz adres, a aplikacja wyjaśni przyczynę prostymi słowami i pokaże przycisk, który może pomóc.

</details>

<details>
<summary><b>Proxy</b> · <b>8</b></summary>

- [Free lists](https://davidvoitenko.github.io/proxy-workbench/start/find-free-proxies.pl.html). **Find** reads 13 lists chosen for a quick start. Tick **All enabled sources** under **More settings**, and it reads all 112. You can add your own.
- [Własne proxy w różnych formatach](https://davidvoitenko.github.io/proxy-workbench/start/own-proxy.pl.html). Wklej wiersz, tabelę, wiadomość od sprzedawcy albo link.
- [VPN przez darmowe proxy](https://davidvoitenko.github.io/proxy-workbench/start/free-proxies-vpn.pl.html). Aplikacja połączy się tylko wtedy, gdy potrzebne Ci strony otwierają się przez proxy.
- [Sprawdzanie wybranych stron](https://davidvoitenko.github.io/proxy-workbench/start/check-my-list.pl.html). Rzeczywiste zapytania, tyle razy, ile chcesz, z oczekiwanym wynikiem.
- [Response time](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#check)<sup>EN</sup> of every proxy that works, with each search.
- [Country](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#check)<sup>EN</sup> after one free download of the country database on the page **Sources**.
- [Speed and black lists](https://davidvoitenko.github.io/proxy-workbench/start/check-connection.html)<sup>EN</sup> with the button **Check speed and cleanliness**. Or tick **Only fast** or **Only clean** before the search.
- [Przyczyny](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#check)<sup>EN</sup>. Przy każdej nieudanej próbie znajdziesz wyjaśnienie: brak odpowiedzi, złe hasło, odmowa strony i inne.

</details>

<details>
<summary><b>Android</b> · <b>16</b></summary>

- [Ten sam przycisk w telefonie](https://davidvoitenko.github.io/proxy-workbench/start/phone-android.pl.html). Nasza aplikacja, bez komputera i konta.
- [Countries](https://davidvoitenko.github.io/proxy-workbench/start/choose-country.html)<sup>EN</sup>. The fastest one or any country of the free lists.
- [Check the connection](https://davidvoitenko.github.io/proxy-workbench/start/check-connection.html)<sup>EN</sup>. Speed, a clean address and leaks.
- [AI services](https://davidvoitenko.github.io/proxy-workbench/start/ai-services.pl.html). The app looks for a server that ChatGPT, Claude, Gemini and others accept.
- [Free proxies](https://davidvoitenko.github.io/proxy-workbench/start/find-free-proxies.pl.html). Up to 30 that work now, by country. Copy them or connect through one.
- [Które aplikacje korzystają z VPN](https://davidvoitenko.github.io/proxy-workbench/start/phone-android.pl.html). Bank i inne aplikacje możesz zostawić poza VPN.
- [Własne proxy](https://davidvoitenko.github.io/proxy-workbench/start/phone-android.pl.html). Wklej wiersz od sprzedawcy albo zeskanuj kod.
- [Double protection](https://davidvoitenko.github.io/proxy-workbench/start/phone-android.pl.html). Two servers in two countries: the first knows you and not the sites, the second the other way round.
- [Protection from strangers’ servers](../vpn/strangers-servers.md)<sup>EN</sup>. While you are connected the app goes on checking the certificates of well-known sites and drops a server that forges them.
- [Strona się nie otwiera?](https://davidvoitenko.github.io/proxy-workbench/start/phone-android.pl.html) Telefon sam znajdzie przyczynę.
- [Sites that must open](../phone/phone-extras.md)<sup>EN</sup>. Name up to four, and the app takes only a server that opens them all.
- [Block ads and trackers](../phone/phone-extras.md)<sup>EN</sup>. The list comes with the app. Ads inside videos may stay.
- [Calls and games](../phone/phone-extras.md)<sup>EN</sup>. After connecting, the app says whether they get through this server.
- [A button in the quick settings](../phone/phone-extras.md)<sup>EN</sup>. One tap turns the VPN on and off.
- [Android TV and Google TV](../phone/other-devices.md#android-tv)<sup>EN</sup>. The same app, with the remote.
- [Przekaż aplikację bliskiej osobie](https://davidvoitenko.github.io/proxy-workbench/start/without-internet.pl.html). Można ją wysłać z telefonu na telefon nawet bez internetu.

</details>

<details>
<summary><b>iPhone — trzy sposoby</b> · <b>3</b></summary>

- [Bez własnego serwera](https://davidvoitenko.github.io/proxy-workbench/start/phone-iphone.pl.html). Komputer znajduje darmowe serwery i przekazuje telefonowi samoodświeżającą się listę.
- [Bez żadnej aplikacji](https://davidvoitenko.github.io/proxy-workbench/start/phone-iphone.pl.html). iPhone łączy się z internetem przez komputer w tej samej sieci Wi-Fi.
- [Z własnym proxy](https://davidvoitenko.github.io/proxy-workbench/start/phone-iphone.pl.html). Po zeskanowaniu kodu z komputera telefon działa już bez niego.

</details>

<details>
<summary><b>Usługi AI</b> · <b>2</b></summary>

- [Rzeczywiste sprawdzenie](https://davidvoitenko.github.io/proxy-workbench/start/ai-services.pl.html). ChatGPT, Claude, Gemini, Copilot, Grok, Perplexity, DeepSeek, Midjourney i Mistral: sprawdź, czy każda z nich akceptuje Twój adres i kraj.
- [Znajdź sposób i połącz](https://davidvoitenko.github.io/proxy-workbench/start/ai-services.pl.html). Zaznacz potrzebne usługi, a aplikacja poszuka adresu akceptowanego przez wszystkie.

</details>

<details>
<summary><b>Sieci, w których otwierają się tylko zatwierdzone strony</b> · <b>2</b></summary>

- [Sprawdź](https://davidvoitenko.github.io/proxy-workbench/start/allowed-sites-only.pl.html). Czy Twoja sieć do nich należy? Na razie aplikacja zna zatwierdzone strony tylko w jednym kraju. Instrukcja pokazuje, jak sprawdzić to ręcznie.
- [Zapas serwerów](https://davidvoitenko.github.io/proxy-workbench/start/allowed-sites-only.pl.html). Gdy sieć jeszcze działa, aplikacja zapisze do 200 sprawdzonych serwerów na dzień, gdy nie da się już nic pobrać.

Nikt nie może obiecać, że uda się ominąć takie ograniczenia. To zależy od operatora i regionu, a sytuacja zmienia się z dnia na dzień.

</details>

<details>
<summary><b>Dla innych osób</b> · <b>3</b></summary>

- [Przekaż aplikację bez internetu](https://davidvoitenko.github.io/proxy-workbench/start/without-internet.pl.html). Na pendrivie, przez Wi-Fi albo za pomocą kodów na ekranie.
- [Z hasłem](https://davidvoitenko.github.io/proxy-workbench/start/without-internet.pl.html). Działające serwery możesz przenieść w jednym zabezpieczonym pliku.
- [Połącz telefon](https://davidvoitenko.github.io/proxy-workbench/start/phone-iphone.pl.html) za pomocą kodu QR.

</details>

<details>
<summary><b>Wygoda i prywatność</b> · <b>7</b></summary>

- 12 języków, ciemny i jasny motyw.
- [All tools on one page](../program/all-tools.md)<sup>EN</sup>, with a search for what you want to do.
- [Aplikacja aktualizuje się sama](../program/auto-update.md)<sup>EN</sup> z GitHuba i najpierw sprawdza plik. Na Macu ostatni krok wykonujesz samodzielnie, a Android może poprosić o potwierdzenie. Możesz to wyłączyć.
- Bez konta i bez statystyk użycia.
- [Twoje linki i wyniki zostają na komputerze](../privacy.md)<sup>EN</sup>, w jednym folderze razem z ustawieniami.
- [Przenieś dane na inny komputer](https://davidvoitenko.github.io/proxy-workbench/start/new-computer.pl.html). Zamknij aplikację i samodzielnie skopiuj cały folder danych. Wbudowana kopia nie obejmuje linków VPN, własnych serwerów ani zapisanych proxy.
- [Remove everything](https://davidvoitenko.github.io/proxy-workbench/start/remove-the-app.pl.html). One button gives the computer its own settings back and checks that.

</details>

<a id="experts"></a>

## Dla zaawansowanych

You do not need this to begin.

<details>
<summary><b>Your own server, Tor and other ways</b> · <b>11</b></summary>

- [Podłącz własny serwer](https://davidvoitenko.github.io/proxy-workbench/start/i-have-a-key.pl.html). Linki i subskrypcje: VLESS, VMess, Trojan, Shadowsocks, Hysteria 2, TUIC, AnyTLS, WireGuard i AmneziaWG.
- [A safe VPN of your own](https://davidvoitenko.github.io/proxy-workbench/start/buy-own-vpn.html)<sup>EN</sup>. Which server to rent, where, what it costs and what to press after that.
- [Nowy serwer w jednym kroku](https://davidvoitenko.github.io/proxy-workbench/start/own-server.pl.html). Wynajmij serwer z Debianem lub Ubuntu. Aplikacja pokaże każdą zmianę i go skonfiguruje.
- [Udostępnij swój internet](https://davidvoitenko.github.io/proxy-workbench/start/help-relatives.pl.html). Bliska osoba połączy się przez Twój komputer. Ustawisz dzienny limit.
- [Własny serwer wejściowy](https://davidvoitenko.github.io/proxy-workbench/start/own-entry-server.pl.html). Siedem kroków; zanim zapłacisz za więcej, adres zostanie sprawdzony.
- [Tor](../vpn/tor-and-warp.md)<sup>EN</sup>. On a computer it needs Tor Browser, on Android it is inside the app. With bridges for networks that block Tor.
- [Cloudflare WARP](../vpn/tor-and-warp.md)<sup>EN</sup>, on a computer and on Android, after you accept the terms of Cloudflare.
- [Psiphon](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#open)<sup>EN</sup>. Działa z konsolową wersją Psiphona i jej plikiem ustawień, które musisz mieć.
- [Gdy nic innego nie działa](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#open)<sup>EN</sup>. Tunel przez DNS lub serwer do rozmów (TURN).
- [Pomóż nieznajomym korzystać z Tora](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#open)<sup>EN</sup>. Twój komputer przekazuje dalej zaszyfrowany ruch w wybranych przez Ciebie godzinach.
- [Napisz, co działa u Twojego operatora](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#open)<sup>EN</sup>. To tekst bez danych osobowych, który możesz przeczytać przed wysłaniem.

</details>

<details>
<summary><b>The VPN in detail</b> · <b>5</b></summary>

- [Strony, które muszą się otwierać](https://davidvoitenko.github.io/proxy-workbench/start/connect.pl.html). Podaj do ośmiu. Aplikacja połączy się tylko sposobem, który otwiera każdą z nich.
- [Menu obok zegara](https://davidvoitenko.github.io/proxy-workbench/start/connect.pl.html) na Macu. W Windowsie włącz najpierw **Tryb zaawansowany**, potem **Jak to działa → Warstwa w tle → Pokaż ikonę w zasobniku systemowym**, a na końcu naciśnij **Zastosuj**.
- [Strona bez serwera](https://davidvoitenko.github.io/proxy-workbench/start/site-does-not-open.pl.html). Aplikacja wysyła nazwę strony we fragmentach, których niektóre blokady nie rozpoznają.
- [Szyfrowany DNS](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#open)<sup>EN</sup>. Aplikacja pyta o adresy stron przez chronione połączenie. Jeśli nikt tam nie odpowie, pyta sieć jak dotychczas.
- [Inny adres](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#open)<sup>EN</sup>. Wybierz inny serwer albo uzyskaj nowy adres dla swojego modemu, proxy mobilnego lub serwera w chmurze.

</details>

<details>
<summary><b>Checks of proxies in detail</b> · <b>7</b></summary>

- [Many proxies of your own](../proxies/own-proxies.md)<sup>EN</sup>. Paste the whole list from the seller. The address can change every few minutes, and each browser profile can have one of its own.
- [Anonimowość](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#check)<sup>EN</sup>. Sprawdź, czy proxy przekazuje stronie Twój adres.
- [Podrobione certyfikaty](https://davidvoitenko.github.io/proxy-workbench/start/free-proxies-vpn.pl.html). Aplikacja pomija proxy, które zostanie przyłapane na podmianie certyfikatu sprawdzanej strony.
- [Historia](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#check)<sup>EN</sup>. Wcześniejsze wyniki zostają, więc sprawdzisz, które proxy działają najdłużej.
- [Harmonogramy](../automation/schedule-cli.md)<sup>EN</sup>. Aplikacja ponawia testy w wybranych godzinach, także na domowym serwerze.
- [Płatne konta](../proxies/provider-adapters.md)<sup>EN</sup>. Pobierz listę od dostawcy i porównaj dostawców na stronach, które wybierzesz.
- [Działanie na domowym routerze](https://davidvoitenko.github.io/proxy-workbench/start/find-free-proxies.pl.html). Gdy router odmawia nowych połączeń, wyszukiwanie zwalnia i ponawia próbę.

</details>

<details>
<summary><b>Jeden adres dla programów</b> · <b>7</b></summary>

- [Jeden adres](https://davidvoitenko.github.io/proxy-workbench/start/one-address.pl.html), `127.0.0.1:8899` z loginem i hasłem obsługuje HTTP i SOCKS5, a dla każdego połączenia wybiera działające proxy.
- [Automatyczna zmiana](../gateway/exit-rotation.md)<sup>EN</sup> po włączeniu tej opcji, gdy połączenie się urwie albo minie kilka minut. Gdy strona https:// odmówi dostępu, naciśnij **Zmień teraz** albo zleć to skryptowi.
- [Własne i płatne proxy](../gateway/exit-rotation.md)<sup>EN</sup> też biorą udział. Płatne mają dzienny limit.
- [Proxy mobilne](../gateway/exit-rotation.md)<sup>EN</sup>. Aplikacja otwiera link dostawcy i czeka na nowy adres.
- [Jeden stały adres](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#gateway)<sup>EN</sup>. Nazwa sesji w loginie utrzymuje to samo proxy przez wybrany czas.
- [Grupy](../gateway/group-ports.md)<sup>EN</sup>. Jeden port dla jednego kraju, drugi do innego zadania.
- [Twoja sieć domowa](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#gateway)<sup>EN</sup>. Inne urządzenia mogą używać tego adresu po podaniu hasła.

</details>

<details>
<summary><b>Eksport</b> · <b>4</b></summary>

- [Pliki](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#export)<sup>EN</sup>. TXT, CSV, JSON, lista dla proxychains, plik PAC albo własny format.
- [Przeglądarki antydetekcyjne](../gateway/antidetect.md)<sup>EN</sup>. AdsPower, Dolphin Anty, GoLogin, Multilogin, Octo Browser, Undetectable, Incogniton, MoreLogin i Kameleo.
- [Clash i sing-box](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#export)<sup>EN</sup>. Gotowe profile do tych programów.
- [Własna pula IPv6](../gateway/ipv6-prefix.md)<sup>EN</sup>. Jeden wynajęty serwer zamienia się w proxy, które przy każdym połączeniu dostaje nowy adres.

</details>

<details>
<summary><b>Automatyzacja</b> · <b>7</b></summary>

- [API](../automation/api.md)<sup>EN</sup>. Uruchamiaj testy i odczytuj wyniki przez lokalne HTTP.
- [MCP](../automation/mcp-status.md)<sup>EN</sup>. Lokalny serwer dla agentów AI. Odczytuje dane, dopóki nie pozwolisz mu na więcej.
- [n8n](../automation/n8n.md)<sup>EN</sup>. Społecznościowe węzły `n8n-nodes-proxy-workbench`.
- [Docker](../automation/docker.md)<sup>EN</sup>. Testy, API i brama na serwerze lub NAS-ie.
- [A Linux server without a screen](../vpn/linux-server.md)<sup>EN</sup>. A VPN for the whole server over SSH, and a start together with the system.
- [Rozszerzenie do przeglądarki](../automation/browser-extension.md)<sup>EN</sup> do Chrome i Firefoksa. Są też gotowe pliki dla [Home Assistant](../automation/home-assistant.md)<sup>EN</sup>, [Grafany](../gateway/group-metrics.md)<sup>EN</sup> i [Crawlee](../automation/crawlee.md)<sup>EN</sup>.
- [Wiersz poleceń](../program/guide.md)<sup>EN</sup>. Prawie wszystko działa też w terminalu: `proxy-workbench --help` w pakiecie Pythona, `proxy-workbench-cli --help` w instalatorze Windows.

</details>

<details>
<summary><b>Why not just take a list from GitHub?</b></summary>

<p align="center"><a href="https://davidvoitenko.github.io/proxy-workbench/start/find-free-proxies.pl.html"><picture><source media="(prefers-color-scheme: dark)" srcset="../assets/screenshots/readme/proxies-dark.pl.webp"><img src="../assets/screenshots/readme/proxies-light.pl.webp" alt="The page Proxies: twenty addresses, each with its country, its kind and how fast it answers" width="100%"></picture></a><br><sub>Example data.</sub></p>

The addresses are the same, the app reads such lists too. The check is different.

|  | A ready-made list | The app |
| --- | --- | --- |
| **When** | When the file was made: minutes, hours or days ago | Now, after you press **Find** |
| **From where** | The computer of its author | Your computer and your network |
| **On what** | A site of the author’s choice, if any | The site that you type |
| **One dies** | Your script gets an error | The gateway takes the next one |

Many free proxies die within minutes. Search right before you need them.

**What you learn about every proxy**

- **With every search:** whether it opens your site, how fast it answers, and the reason when it fails.
- **With one more button,** **Check speed and cleanliness:** the speed in Mbit/s and whether black lists name the address.
- **After one free download:** the country of every proxy. The **Country database** is on the page **Sources**.
- **In Advanced mode:** whether the proxy passes your own address on, and whether public spam lists (DNSBL) name it.

</details>

<details>
<summary><b>For your script</b></summary>

```sh
# one checked proxy from the running app
curl 'http://127.0.0.1:8765/random?protocol=socks5&format=txt'

# five proxies that open your site, then stop (Python package)
proxy-workbench run --url https://example.com/ --check-as-collected --want 5 --cancel-on-goal
```

Or enter one address, `127.0.0.1:8899`, and the app changes the proxies behind it. [How to do it](https://davidvoitenko.github.io/proxy-workbench/start/one-address.pl.html) · [API, MCP, n8n](https://davidvoitenko.github.io/proxy-workbench/start/api-mcp-n8n.pl.html)

</details>

[Every single function, one line each](../program/functions.md)<sup>EN</sup>

<a id="guides"></a>

## Instrukcje według potrzeb

Nie wiesz, od czego zacząć? [Odpowiedz na cztery pytania, a trafisz na właściwą stronę](https://davidvoitenko.github.io/proxy-workbench/start/choose.pl.html).

Pages marked EN are in English.

- **Open sites:** [on this computer](https://davidvoitenko.github.io/proxy-workbench/start/connect.pl.html) · [on Android](https://davidvoitenko.github.io/proxy-workbench/start/phone-android.pl.html) · [on an iPhone](https://davidvoitenko.github.io/proxy-workbench/start/phone-iphone.pl.html) · [choose a country](https://davidvoitenko.github.io/proxy-workbench/start/choose-country.html)<sup>EN</sup> · [through my own proxy](https://davidvoitenko.github.io/proxy-workbench/start/own-proxy.pl.html) · [AI services](https://davidvoitenko.github.io/proxy-workbench/start/ai-services.pl.html) · [Telegram](https://davidvoitenko.github.io/proxy-workbench/start/telegram.pl.html) · [for the whole computer](https://davidvoitenko.github.io/proxy-workbench/start/whole-computer.pl.html) · [one program](https://davidvoitenko.github.io/proxy-workbench/start/one-program.html)<sup>EN</sup> · [a TV, a console or a router](https://davidvoitenko.github.io/proxy-workbench/start/tv-console-router.html)<sup>EN</sup>
- **Proxy:** [znajdź darmowe](https://davidvoitenko.github.io/proxy-workbench/start/find-free-proxies.pl.html) · [połącz się przez nie](https://davidvoitenko.github.io/proxy-workbench/start/free-proxies-vpn.pl.html) · [sprawdź listę](https://davidvoitenko.github.io/proxy-workbench/start/check-my-list.pl.html) · [jeden adres dla programu](https://davidvoitenko.github.io/proxy-workbench/start/one-address.pl.html) · [skrypty, agenci AI, n8n](https://davidvoitenko.github.io/proxy-workbench/start/api-mcp-n8n.pl.html)
- **Przekaż komuś aplikację:** [bez internetu](https://davidvoitenko.github.io/proxy-workbench/start/without-internet.pl.html)
- **Trouble:** [it does not work](https://davidvoitenko.github.io/proxy-workbench/start/it-does-not-work.pl.html) · [a site does not open](https://davidvoitenko.github.io/proxy-workbench/start/site-does-not-open.pl.html) · [is this server any good?](https://davidvoitenko.github.io/proxy-workbench/start/check-connection.html)<sup>EN</sup> · [only a few sites open](https://davidvoitenko.github.io/proxy-workbench/start/allowed-sites-only.pl.html) · [move to a new computer](https://davidvoitenko.github.io/proxy-workbench/start/new-computer.pl.html) · [remove the app](https://davidvoitenko.github.io/proxy-workbench/start/remove-the-app.pl.html)
- **For experienced people:** [a VPN of your own: what to buy](https://davidvoitenko.github.io/proxy-workbench/start/buy-own-vpn.html)<sup>EN</sup> · [your own server](https://davidvoitenko.github.io/proxy-workbench/start/i-have-a-key.pl.html) · [a new server](https://davidvoitenko.github.io/proxy-workbench/start/own-server.pl.html) · [your own entry server](https://davidvoitenko.github.io/proxy-workbench/start/own-entry-server.pl.html) · [share your internet](https://davidvoitenko.github.io/proxy-workbench/start/help-relatives.pl.html)

[Podręcznik użytkownika](https://davidvoitenko.github.io/proxy-workbench/manual.en.html)<sup>EN</sup> · [Wszystkie dokumenty](https://davidvoitenko.github.io/proxy-workbench/guides.pl.html) · [Strona internetowa](https://davidvoitenko.github.io/proxy-workbench/index.pl.html)

<a id="where-it-works"></a>

## Where it works

No table yet: it needs five answers about the same kind of network in one country.

[Tell us about yours](https://github.com/DavidVoitenko/proxy-workbench/issues/new?template=where-it-works.yml): four questions, two minutes. What you write on GitHub is public. If that can harm you, do not write.

<a id="help"></a>

## Help in 5 minutes

- **1 minute.** [Vote for what comes next](https://github.com/DavidVoitenko/proxy-workbench/discussions/categories/ideas?discussions_q=category%3AIdeas+sort%3Atop): press the arrow beside an idea.
- **2 minutes.** [Tell whether it works in your network](https://github.com/DavidVoitenko/proxy-workbench/issues/new?template=where-it-works.yml): the country, the kind of network and what helped.
- **5 minutes.** [Correct a clumsy phrase](https://github.com/DavidVoitenko/proxy-workbench/issues/new?template=translation.yml) in your language.
- **5 minutes.** [Send a list](https://github.com/DavidVoitenko/proxy-workbench/issues/new?template=list.yml) of free proxies or servers that you have found or keep yourself.

Napisz, co działa u Ciebie, a co nie: [Dyskusje](https://github.com/DavidVoitenko/proxy-workbench/discussions), w dowolnym języku. Chcesz napisać kod? Wybierz [zadanie dla początkujących](https://github.com/DavidVoitenko/proxy-workbench/labels/good%20first%20issue). Każde zawiera listę plików i sposób sprawdzenia wyniku. Instrukcje znajdziesz w [CONTRIBUTING.md](../contributing/CONTRIBUTING.pl.md).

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

## Dla programistów

A service in Python on your own computer with a web page, data in SQLite, Mihomo for the VPN. The Android app is separate: Java and an engine in Go.

```mermaid
flowchart LR
  P["Web page<br>frontend/"] --> S["Local service<br>proxy_workbench/"]
  S --> D[("SQLite")]
  S --> L["Public lists"] --> C["Check on your sites"]
  S --> G["One address<br>127.0.0.1:8899"]
  S --> M["Mihomo"] --> I(("Internet"))
  A["Android app<br>native/android-vpn/"] --> I
```

Python 3.11 lub nowszy, lokalny interfejs webowy i natywna aplikacja na Androida. [Jak zorganizowany jest kod i jak go testować](../contributing/CONTRIBUTING.pl.md) · [API](../automation/api.md)<sup>EN</sup> · [MCP](../automation/mcp-status.md)<sup>EN</sup> · [Plany](../development/next.pl.md) · [Historia zmian](../../CHANGELOG.md)

[![Indexed on TensorBlock MCP Index](https://mcp-index.tensorblock.co/v1/servers/github-davidvoitenko-proxy-workbench-5317a722/badge.svg)](https://www.tensorblock.co/mcp/servers/github-davidvoitenko-proxy-workbench-5317a722)

## What is where

- [`proxy_workbench`](../../proxy_workbench): The app for the computer, in Python
- [`frontend`](../../frontend): Its pages, before they are built
- [`native`](../../native): The Android app and the Mac app
- [`docs`](..): Guides, this website and the translations
- [`packaging`](../../packaging): How the files for download, the demo and this page are made
- [`integrations`](../../integrations): n8n, Home Assistant, Grafana, browsers and others
- [`examples`](../../examples): Files to copy and change
- [`tests`](../../tests): What runs before every version

<a id="license"></a>

## Licencja

Code of the program: [MIT](../../LICENSE). The Android app as a whole: [GPL-3.0](../../native/android-vpn/LICENSE), with the engine Mihomo inside. [All parts and their licences](../../THIRD_PARTY_NOTICES.md)
