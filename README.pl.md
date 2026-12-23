<!-- Generated. Edit packaging/readme/pl.yml and run python packaging/readme/build.py -->

<img src="docs/assets/icon.png" alt="" width="96" height="96">

# Proxy Workbench

**Jedna darmowa aplikacja do dwóch rzeczy: otwiera strony, które są u Ciebie zablokowane, i znajduje proxy, które naprawdę działają.** Działa na Twoim komputerze: znajduje serwer lub proxy, które odpowiada, i kieruje przez nie ruch przeglądarki i innych programów. Otwarty kod, bez konta.

[English](README.md) · [Русский](README.ru.md) · [Українська](README.uk.md) · **Polski** · [Deutsch](README.de.md) · [Français](README.fr.md) · [Español](README.es.md) · [Português](README.pt.md) · [Italiano](README.it.md) · [Türkçe](README.tr.md) · [日本語](README.ja.md) · [简体中文](README.zh-CN.md)

<table>
<tr>

<td width="50%" valign="top">

### Otwórz zablokowane strony

W Twojej sieci nie otwierają się strony z wiadomościami, komunikatory lub inne usługi.

**1.** W sekcji **Otwarty internet** wklej klucz i naciśnij **Dodaj klucz**. Klucz to linijka tekstu w rodzaju `vless://…` z usługi VPN, od znajomego albo z własnego serwera.

**2.** Naciśnij **Połącz** (za pierwszym razem **Pobierz i połącz**) i poczekaj na napis **Połączono**.

**3.** Nie masz klucza? Naciśnij **Nie mam klucza** i wybierz inny sposób.

**[Pobierz →](#download)**

</td>

<td width="50%" valign="top">

### Znajdź działające proxy

Proxy wysyła Twoje zapytania do strony spod innego adresu. Do testów, skryptów i domowych serwerów.

**1.** Otwórz **Skanowanie → Szybki start** i wybierz cel albo wpisz stronę, którą wolno Ci testować.

**2.** Naciśnij **Znajdź i sprawdź**. Aplikacja sprawdza adresy z publicznych list, najwyżej przez trzy minuty.

**3.** Naciśnij **Kopiuj** albo podaj swojemu programowi jeden adres z sekcji **Gateway rotacyjny**.

**[Wypróbuj demo →](https://davidvoitenko.github.io/proxy-workbench/demo.html)**

</td>

</tr>
</table>

**[Pobierz 4.0.0](#download)** · [Podręcznik użytkownika](docs/manual.en.md) · [Wszystkie instrukcje](docs/README.md) · [Strona internetowa](https://davidvoitenko.github.io/proxy-workbench/)

## Co potrafi

### Otwórz zablokowane strony

- **[Klucze i subskrypcje](docs/start/i-have-a-key.md).** VLESS, VMess, Trojan, Shadowsocks, Hysteria 2, TUIC, WireGuard. Aplikacja wybiera najszybszy klucz i zmienia go, gdy przestanie działać.
- **Wybór stron.** Decydujesz, co idzie przez klucz: wszystko, tylko strony z Twojej listy albo wszystko oprócz nich, na przykład oprócz Twojego banku.
- **[Bez klucza](docs/start/no-key.md).** Otwórz niektóre strony bezpośrednio, przywróć wiadomości w [Telegramie](docs/start/telegram.md) albo skorzystaj z Cloudflare WARP, serwerów publicznych lub Tora (z zainstalowanym Tor Browser).
- **[Dlaczego strona się nie otwiera](docs/start/site-does-not-open.md).** Prawdopodobna przyczyna i to, co może pomóc, także tam, gdzie [otwierają się tylko dozwolone strony](docs/start/allowed-sites-only.md).
- **[Własny serwer](docs/start/own-server.md).** Wynajmij serwer z systemem Debian lub Ubuntu. Aplikacja pokaże każdą zmianę, a potem go skonfiguruje.
- **Telefon i bliscy.** [Android](docs/start/phone-android.md), [iPhone](docs/start/phone-iphone.md), [aplikacja na pendrivie](docs/start/without-internet.md) i [Twój internet dla bliskiej osoby](docs/start/help-relatives.md), jeśli Twój dostawca internetu pozwala innym łączyć się z Tobą.
- **[Nie działa?](docs/start/it-does-not-work.md)** Znajdź swój komunikat i zobacz, co nacisnąć.

### Znajdź działające proxy

- **[Zbieranie](docs/start/find-free-proxies.md).** Od początku włączonych jest 112 publicznych list. Dodaj [własną listę](docs/start/check-my-list.md) i płatne proxy.
- **Sprawdzanie.** Czas odpowiedzi, kraj i przyczyna każdego niepowodzenia, na podstawie prawdziwych zapytań do stron, które wolno Ci testować. Także według harmonogramu, na komputerze lub NAS-ie.
- **[Używanie](docs/start/one-address.md).** Jeden adres, `127.0.0.1:8899`, przyjmuje HTTP i SOCKS5 i sam zmienia proxy. Eksport do TXT, CSV lub JSON.
- **[Automatyzacja](docs/start/api-mcp-n8n.md).** Skrypty, agenci AI i n8n.

<a href="https://davidvoitenko.github.io/proxy-workbench/demo.html"><img src="docs/assets/screenshots/results-dark.png" alt="Tabela wyników Proxy Workbench: czas odpowiedzi i wynik sprawdzenia każdego proxy" width="900"></a>

*Wyniki sprawdzania proxy. Kliknij zrzut ekranu, aby wypróbować interfejs na przykładowych danych.*

<a id="download"></a>

## Pobierz 4.0.0

W Windows i na Macu nie trzeba instalować nic więcej. Przy pierwszym połączeniu z zablokowanymi stronami aplikacja pobiera z GitHuba jeden składnik, około 20 MB. Aktualizujesz? Najpierw [zapisz kopię swoich danych](docs/storage.md#copy-a-workspace-in-desktop).

> **Wersje 4.0.0 dla Maca i Windows nie mają podpisu wydawcy.** Windows i macOS ostrzegą Cię o tym. Najpierw sprawdź, czy nikt nie podmienił pliku: jego SHA-256, czyli odcisk złożony z 64 znaków, musi zgadzać się z wierszem tego pliku w [SHA256SUMS](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/SHA256SUMS). **Nie otwieraj pliku**, jeśli sumy kontrolnej brakuje albo jest inna. Zgodna suma kontrolna nie potwierdza tożsamości wydawcy. [Co zrobić, gdy system pokazuje ostrzeżenie](docs/download-warnings.md#if-your-system-warns-about-a-download)

<details>
<summary>Jak sprawdzić SHA-256</summary>

Zamiast `FILE` wpisz nazwę pliku.

Windows · `(Get-FileHash -Algorithm SHA256 -LiteralPath 'FILE').Hash`<br>
macOS · `shasum -a 256 'FILE'`<br>
Linux · `sha256sum 'FILE'`

</details>

Weź pierwszy plik ze swojego wiersza. Mikroukład lub procesor sprawdzisz w menu Apple, w oknie **Ten Mac**.

| System | Pobierz |
| --- | --- |
| Windows (x64, prawie każdy komputer PC) | [Instalator](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-windows-x64-setup.exe) · [Wersja przenośna ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-windows-x64-portable.zip) |
| Mac, mikroukład Apple (M1 i nowsze) | [DMG](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-macos-arm64.dmg) · [ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-macos-arm64.zip) |
| Mac, procesor Intel | [DMG](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-macos-x86_64.dmg) · [ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-macos-x86_64.zip) |
| Android 10+ (ARM64, większość telefonów) | [Workbench VPN (APK)](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/workbench-vpn-4.0.0-android-arm64.apk) · [SHA-256](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/workbench-vpn-4.0.0-android-arm64.apk.sha256) · [ARMv7](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/workbench-vpn-4.0.0-android-armv7.apk) · [x86-64](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/workbench-vpn-4.0.0-android-x86_64.apk) |
| Linux | [AppImage x86_64](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-linux-x86_64.AppImage) · [AppImage ARM64](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-linux-arm64.AppImage) |
| Linux, Python 3.11+ | [Python wheel](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy_workbench-4.0.0-py3-none-any.whl) · [Instalacja](docs/manual.en.md#install) |

[Wszystkie pliki](https://github.com/DavidVoitenko/proxy-workbench/releases/tag/v4.0.0) · [SHA256SUMS](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/SHA256SUMS) · [Kod źródłowy](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-v4.0.0.tar.gz)

## Czego aplikacja nie obiecuje

- Żaden sposób nie działa w każdej sieci. Tam, gdzie otwierają się tylko dozwolone strony, wszystko zależy od adresu serwera, regionu i operatora.
- Projekt nie prowadzi serwerów i nie sprzedaje kluczy. Serwery publiczne i darmowe proxy prowadzą obcy ludzie: gdy z nich korzystasz, nigdy nie wpisuj haseł ani nie wchodź na stronę banku.
- To nie jest anonimowość. Właściciel serwera widzi, jakie strony odwiedzasz, a firma hostingowa zwykle wie, kto wynajmuje serwer.
- Udane sprawdzenie dotyczy tej strony w tej chwili.
- Przepisy o VPN i zablokowanych stronach są różne w różnych krajach i się zmieniają. Najpierw dowiedz się, co obowiązuje Ciebie.
- Nie wszystko sprawdzono w prawdziwych sieciach, a aplikacji na Androida nigdy nie sprawdzono na prawdziwych telefonach. Dotychczasowe wyniki, po rosyjsku: [proxy](https://davidvoitenko.github.io/proxy-workbench/roadmap.html), [VPN](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=tunnel).

## Prywatność

Bez konta, statystyk użycia i automatycznych raportów o awariach. Klucze i wyniki zostają na Twoim komputerze.<br>
Strony, serwery i proxy, z którymi się łączysz, widzą Twoje zapytania. [Szczegóły](docs/privacy.md)

## Dla programistów

- **[API](docs/api.md).** Uruchamianie sprawdzeń i odczyt wyników przez lokalny HTTP.
- **[MCP](docs/mcp-status.md).** Lokalny serwer dla agentów AI, domyślnie tylko do odczytu.
- **[n8n](docs/n8n.md).** Węzły społeczności `n8n-nodes-proxy-workbench`.
- **[Docker](docs/docker.md).** Sprawdzanie proxy, API i gateway na serwer lub NAS.
- **[Wiersz poleceń](docs/guide.md).** `proxy-workbench --help` z pakietu Pythona, `proxy-workbench-cli --help` w Windows, jeśli podczas instalacji dodasz to polecenie do PATH.

[![Indexed on TensorBlock MCP Index](https://mcp-index.tensorblock.co/v1/servers/github-davidvoitenko-proxy-workbench-5317a722/badge.svg)](https://www.tensorblock.co/mcp/servers/github-davidvoitenko-proxy-workbench-5317a722)

## Jak pomóc

Jesteś tu pierwszy raz? Wybierz zadanie z etykietą [good first issue](https://github.com/DavidVoitenko/proxy-workbench/labels/good%20first%20issue). W każdym zadaniu podano, których plików dotyczy i jak sprawdzić wynik. Pytania i pomysły są mile widziane w [Discussions](https://github.com/DavidVoitenko/proxy-workbench/discussions), po angielsku lub po rosyjsku. Kolejne kroki opisuje [CONTRIBUTING.md](CONTRIBUTING.pl.md).

Dziękujemy wszystkim, którzy pomogli:

[![Współtwórcy](https://contrib.rocks/image?repo=DavidVoitenko/proxy-workbench)](https://github.com/DavidVoitenko/proxy-workbench/graphs/contributors)

## Licencja

[MIT](LICENSE). Aplikacja na Androida ma własną licencję, [GPL-3.0](native/android-vpn/LICENSE).

[Historia zmian](CHANGELOG.md) · [Plany](docs/next.pl.md)
