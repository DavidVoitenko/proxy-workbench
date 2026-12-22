# Proxy Workbench

[![Indexed on TensorBlock MCP Index](https://mcp-index.tensorblock.co/v1/servers/github-davidvoitenko-proxy-workbench-5317a722/badge.svg)](https://www.tensorblock.co/mcp/servers/github-davidvoitenko-proxy-workbench-5317a722)

[English](README.md) · [Русский](README.ru.md) · [Українська](README.uk.md) · **Polski** · [Deutsch](README.de.md) · [Français](README.fr.md) · [Español](README.es.md) · [Português](README.pt.md) · [Italiano](README.it.md) · [Türkçe](README.tr.md) · [日本語](README.ja.md) <!-- 简体中文: README.zh-CN.md -->

[Pobierz](#pobierz-333) · [Podręcznik](docs/manual.en.md) · [Mapa funkcji · RU](https://davidvoitenko.github.io/proxy-workbench/roadmap.html) · [VPN](docs/vpn-personal.md) · [Plany](docs/next.md#en)

*Odnośnik do podręcznika prowadzi do wersji angielskiej.*

**Znajdź darmowe proxy, które działają z potrzebnymi Ci usługami.**

Nie potrzebujesz własnej listy: Proxy Workbench zbiera adresy z publicznych źródeł, wysyła prawdziwe zapytania do wybranych przez Ciebie usług i zostawia proxy, które zwróciły oczekiwaną odpowiedź. Widzisz czasy odpowiedzi i przyczyny błędów. Pasujące adresy możesz wyeksportować albo używać ich przez jeden lokalny gateway. Możesz też zaimportować własne proxy.

**[Wypróbuj demo](https://davidvoitenko.github.io/proxy-workbench/demo.html)　·　[Pobierz 3.3.3](#pobierz-333)　·　[Skonfiguruj VPN na Androidzie](docs/personal-vpn-android.md)**

<a href="https://davidvoitenko.github.io/proxy-workbench/demo.html"><img src="docs/assets/screenshots/results-dark.png" alt="Tabela wyników Proxy Workbench z czasem odpowiedzi i wynikiem sprawdzenia każdego proxy" width="900"></a>

*Kliknij zrzut ekranu, aby wypróbować interfejs na przykładowych danych.*

## Pobierz 3.3.3

Wersje dla Windows i Maca zawierają już Pythona. Przed aktualizacją zrób kopię zapasową swoich danych.

> **Wersje 3.3.3 dla Maca i Windows nie mają podpisu wydawcy.** Zanim otworzysz pobrany plik, porównaj jego SHA-256 z wartością z zaufanego źródła dla tego samego wydania i tej samej nazwy pliku, wszystkie 64 znaki. **Nie otwieraj pliku**, jeśli sumy kontrolnej brakuje, jest inna albo ostrzeżenie nie znika. Zgodna suma kontrolna nie potwierdza tożsamości wydawcy. [Co zrobić, gdy system wyświetla ostrzeżenie](docs/download-warnings.md#if-your-system-warns-about-a-download)

<details>
<summary>Jak sprawdzić SHA-256</summary>

Windows · `(Get-FileHash -Algorithm SHA256 -LiteralPath 'FILE').Hash`<br>
macOS · `shasum -a 256 'FILE'`

</details>

| System | Pobierz |
| --- | --- |
| Windows x64 | [Instalator](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-3.3.3-windows-x64-setup.exe) · [Wersja przenośna ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-3.3.3-windows-x64-portable.zip) |
| Mac · Apple Silicon | [DMG](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-3.3.3-macos-arm64.dmg) · [ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-3.3.3-macos-arm64.zip) |
| Mac · Intel | [DMG](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-3.3.3-macos-x86_64.dmg) · [ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-3.3.3-macos-x86_64.zip) |
| Android 10+ · ARM64 · Workbench VPN | [APK](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/workbench-vpn-3.3.3-android-arm64.apk) · [SHA-256](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/workbench-vpn-3.3.3-android-arm64.apk.sha256) |
| Linux · Python 3.11+ | [Python wheel](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy_workbench-3.3.3-py3-none-any.whl) · [Instalacja](docs/manual.en.md#install) |

[Wszystkie pliki](https://github.com/DavidVoitenko/proxy-workbench/releases/tag/v3.3.3) · [SHA256SUMS](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/SHA256SUMS) · [Kod źródłowy](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-v3.3.3.tar.gz)

## Szybki start

1. Zacznij od publicznych źródeł, które są już zaznaczone w sekcji **Źródła**, albo dodaj własne adresy HTTP, HTTPS, SOCKS4 lub SOCKS5. Wpisy z hasłem trzymaj w sekcji **Moje serwery proxy**.
2. Podaj stronę i oczekiwaną odpowiedź, a potem uruchom sprawdzanie. Otwórz wiersz w **Wyniki → Świeże**, aby zobaczyć każdą próbę.
3. Wyeksportuj pasujące adresy albo uruchom [lokalny gateway](docs/manual.en.md#gateway) i wpisz jego adres w swojej aplikacji.

## Co możesz zrobić

- **Znajdować i porównywać źródła.** Nowa instalacja ma włączonych 106 obsługiwanych publicznych źródeł. Możesz dodać własne listy, zobaczyć, które źródła dają unikalne działające adresy, i sprawdzić, jak długo wyniki pozostają przydatne.
- **Sprawdzać pod kątem konkretnego zadania.** Sprawdzaj jedną lub kilka usług, które wolno Ci testować. Określ warunek sukcesu na podstawie statusu lub treści odpowiedzi, porównuj czasy odpowiedzi i szczegóły błędów oraz powtarzaj sprawdzanie, aby wyniki były świeże. Wynik pozytywny dotyczy tylko tej usługi i tego sprawdzenia.
- **Korzystać ze sprawdzonych adresów.** Filtruj i eksportuj wyniki, używaj lokalnego gatewaya HTTP/SOCKS5 albo uruchom sprawdzanie na serwerze NAS w Dockerze. Do integracji służą lokalne API, MCP i n8n. Workbench VPN na Androida to osobna aplikacja do Twoich własnych serwerów; nie dostarcza serwerów VPN.

## Agenci AI, n8n i skrypty

- **Serwer MCP dla agentów AI.** 18 narzędzi: stan puli i gatewaya, postęp zadań, a za Twoją wyraźną zgodą także prywatne sprawdzenie lub jedno zatwierdzone uruchomienie. Domyślnie tylko do odczytu, z limitem zapytań dla każdego agenta. Łączy się wyłącznie z Proxy Workbench działającym na `127.0.0.1`.
  Konfiguracja klienta, narzędzia i ograniczenia: [poradnik MCP](docs/mcp-status.md)
- **Węzły społeczności dla n8n.** Zainstaluj `n8n-nodes-proxy-workbench` we własnej instancji n8n (Settings → Community nodes): monitor gatewaya, wyzwalacz, sprawdzanie i stan uruchomień. [Poradnik n8n](docs/n8n.md)
- **Dowolna aplikacja lub skrypt.** Wskaż adres rotacyjnego gatewaya `127.0.0.1:8899` (HTTP i SOCKS5 na jednym porcie) albo użyj [lokalnego API](docs/api.md) lub [obrazu Dockera](docs/docker.md).

## Nowości w 3.3.3

- **VPN na Androida.** Wybierz własne serwery Trojan/TLS w aplikacji na komputerze i przenieś je na telefon w jednym pliku. Lista jest domyślnie szyfrowana. [Skonfiguruj Workbench VPN](docs/personal-vpn-android.md)
- **Stały port gatewaya.** W Windows możesz zmieniać sieć bez poprawiania ustawień proxy w każdej aplikacji.
- **Sterowanie w Windows przez Alt+Tab.** Jeśli w Windows 11 ARM64 brakuje ikony w zasobniku, przełącz się na okno Proxy Workbench. Możesz z niego otworzyć interfejs, uruchomić lub wstrzymać gateway albo zamknąć program.

## Mapa funkcji

Ze 196 pozycji **129 zostało sprawdzonych**, a **24 są zaimplementowane i czekają na sprawdzenie**. Kliknij liczbę, aby zobaczyć konkretne funkcje, środowiska, w których je przetestowano, i to, co zostało do zrobienia. Interaktywna mapa jest po rosyjsku.

| Obszar | [Sprawdzone](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=verified) | [Do sprawdzenia](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=review) | [Rozpoczęte](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=partial) | [Nierozpoczęte](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=open) | [Odłożone](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=deferred) | [Poza zakresem](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=limited) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| [Funkcje podstawowe](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=core) | [54](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=core&state=verified) | [7](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=core&state=review) | [2](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=core&state=partial) | 0 | 0 | [1](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=core&state=limited) |
| [Rozszerzenia](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=extra) | [22](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=extra&state=verified) | [4](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=extra&state=review) | [4](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=extra&state=partial) | [1](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=extra&state=open) | 0 | [3](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=extra&state=limited) |
| [VPN i powiązane narzędzia](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=vpn) | [53](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=vpn&state=verified) | [13](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=vpn&state=review) | [8](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=vpn&state=partial) | 0 | [5](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=vpn&state=deferred) | [19](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=vpn&state=limited) |
| **[Wszystkie 196 pozycji](https://davidvoitenko.github.io/proxy-workbench/roadmap.html)** | **[129](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=verified)** | **[24](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=review)** | **[14](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=partial)** | **[1](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=open)** | **[5](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=deferred)** | **[23](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=limited)** |

**VPN i urządzenia.** Workbench VPN na Androida 10+ ARM64 wymaga własnych serwerów. Aplikacja nie zawiera żadnych serwerów. Tunel dla całego systemu na komputerze wymaga osobnych usług. [Połączenia osobiste](docs/vpn-personal.md) · [Profile urządzeń](docs/vpn-devices.md) · [31 pozycji o VPN · RU](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=tunnel)

## Jak pomóc

Jesteś tu pierwszy raz? Wybierz [zadanie na początek](https://github.com/DavidVoitenko/proxy-workbench/labels/good%20first%20issue). W każdym podano potrzebne pliki i sposób sprawdzenia wyniku. Pytania i pomysły wpisuj w [Discussions](https://github.com/DavidVoitenko/proxy-workbench/discussions), po angielsku lub rosyjsku. Kolejne kroki opisuje [CONTRIBUTING.md](CONTRIBUTING.md).

Dziękujemy wszystkim, którzy pomogli:

[![Współtwórcy](https://contrib.rocks/image?repo=DavidVoitenko/proxy-workbench)](https://github.com/DavidVoitenko/proxy-workbench/graphs/contributors)

[Wszystkie poradniki](docs/README.md) · [API](docs/api.md) · [Docker](docs/docker.md) · [Prywatność](docs/privacy.md) · [Historia zmian](CHANGELOG.md) · [Jak pomóc](CONTRIBUTING.md) · [MIT](LICENSE)
