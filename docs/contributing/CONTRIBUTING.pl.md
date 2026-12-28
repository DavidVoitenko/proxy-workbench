# Jak pomóc Proxy Workbench

[English](../../CONTRIBUTING.md) · [Русский](CONTRIBUTING.ru.md) · [Українська](CONTRIBUTING.uk.md) · [Deutsch](CONTRIBUTING.de.md) · [Español](CONTRIBUTING.es.md) · [Français](CONTRIBUTING.fr.md) · [Italiano](CONTRIBUTING.it.md) · **Polski** · [Português](CONTRIBUTING.pt.md) · [Türkçe](CONTRIBUTING.tr.md) · [日本語](CONTRIBUTING.ja.md) · [简体中文](CONTRIBUTING.zh-CN.md)

Dziękujemy za pomoc. Zgłoszenia błędów, nowe publiczne źródła proxy, tłumaczenia, dokumentacja i kod są mile widziane.

Potrzebujesz tylko pomocy w konfiguracji? [Bot w Telegramie](https://t.me/ProxyWorkbenchBot) przeprowadzi Cię krok po kroku. Nowości i nowe wersje są na [kanale w Telegramie](https://t.me/ProxyWorkbench).

## Szybkie sposoby pomocy

- **Zgłoś błąd:** otwórz [issue](https://github.com/DavidVoitenko/proxy-workbench/issues) i podaj system, wersję aplikacji oraz to, co według Ciebie powinno się stać. Informacje diagnostyczne w sekcji **Jak to działa** bardzo pomagają.
- **Zaproponuj źródło:** dodaj je do [issue #6](https://github.com/DavidVoitenko/proxy-workbench/issues/6), podając URL i format udostępnianej listy.
- **Popraw tłumaczenie.** Skorzystaj z [krótkiej instrukcji tłumaczenia](../development/translating.md). Uruchom `python packaging/locale_coverage.py --summary`, aby zobaczyć, którym z 12 słowników interfejsu przyda się pomoc.
- **Podejmij się zadania:** poszukaj zgłoszeń oznaczonych [`good first issue`](https://github.com/DavidVoitenko/proxy-workbench/labels/good%20first%20issue) lub [`help wanted`](https://github.com/DavidVoitenko/proxy-workbench/labels/help%20wanted), albo zadania na [liście planów](https://github.com/DavidVoitenko/proxy-workbench/issues/17).

## Twój pierwszy pull request

1. Wybierz zgłoszenie oznaczone [`good first issue`](https://github.com/DavidVoitenko/proxy-workbench/labels/good%20first%20issue) i zostaw komentarz, żeby nikt inny nie zaczął tej samej pracy. W każdym zgłoszeniu podano pliki, których dotyczy, i sposób sprawdzenia wyniku.
2. Zrób fork repozytorium i wykonaj kroki opisane w sekcji [Konfiguracja do pracy](#konfiguracja-do-pracy).
3. Wprowadź zmianę i uruchom testy podane w zgłoszeniu, na przykład `python -m unittest tests.project.test_feature_map`. Jeśli możesz, przed otwarciem pull requestu uruchom cały zestaw poleceniem `python packaging/run_tests.py`.
4. Otwórz pull request. Opisz, co użytkownik widzi przed zmianą i po niej, oraz podaj numer zgłoszenia (`Fixes #123`).

Możesz zadawać pytania w samym zgłoszeniu lub w [Discussions](https://github.com/DavidVoitenko/proxy-workbench/discussions). Pisz po rosyjsku lub angielsku.

## Utrzymanie odnośnika do sponsorowania

[GitHub Sponsors](../../.github/FUNDING.yml) to jedyna platforma finansowania skonfigurowana w tym checkoutcie. Nazwa użytkownika odpowiada właścicielowi repozytorium źródłowego. Przed publikacją sprawdź, czy właściciel ma aktywny, publiczny profil Sponsors i czy w repozytorium włączono sponsorowanie. Odnośnik przekierowujący do zwykłego profilu użytkownika nie potwierdza, że można wpłacać darowizny. Postępuj zgodnie z [instrukcją przycisku sponsorowania GitHub](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/customizing-your-repository/displaying-a-sponsor-button-in-your-repository).
Jeśli utrzymujesz fork, przed włączeniem sponsorowania sprawdź odbiorcę. Workbench nie obsługuje płatności, nie wyświetla ofert partnerskich ani nie zmienia kontroli dostępnych dla współtwórców.

## Dbaj o aktualność instrukcji

Zmiana widocznego dla użytkownika działania wymaga uzupełnienia dokumentacji w tym samym pull requeście. Jeśli zmienia się sposób działania użytkownika, zaktualizuj razem [podręcznik po angielsku](../program/manual.en.md) i [podręcznik po rosyjsku](../program/manual.ru.md). W obu językach zachowaj te same identyfikatory sekcji, aby przełączenie języka nie zmieniało miejsca w tekście. Nową funkcję dodaj do [indeksu dokumentacji](../README.md), linkując do konkretnej instrukcji. Oznacz funkcje wymagające checkoutu do pracy nad kodem. Instrukcje instalacji w obu plikach README muszą odpowiadać rzeczywistym wydaniom.

## Utrzymuj moduły w ryzach

Uruchom `python -I -B -S packaging/module_sizes.py` w katalogu checkoutu, aby wyświetlić dziesięć najdłuższych ręcznie napisanych plików źródłowych. Aby sprawdzić zgodność z proponowanym limitem 2000 wierszy, użyj tego samego polecenia z `--limit 2000`. Liczy ono fizyczne wiersze w śledzonych plikach, z pominięciem testów, katalogów, danych i sześciu [złożonych plików przeglądarkowych](../../frontend/README.md). Przed liczeniem dodaj nowe pliki do stagingu. Opcjonalny limit pokazuje każdy plik, który go przekracza, i kończy działanie kodem 1, jeśli taki plik istnieje. Nie blokuje wydania ani scalenia.

Duży moduł podziel według odpowiedzialności. Zachowaj działanie publicznych importów i uruchom te same testy zachowania przed przeniesieniem plików i po nim. Zmiany działania zgłaszaj osobno, aby recenzenci mogli porównać obie wersje.

## Konfiguracja do pracy

Używaj Pythona 3.11 lub nowszego oraz Git. [Instrukcja API](../automation/api.md) opisuje wysyłanie zadań, postęp, wyniki i ponawianie prób.

```sh
git clone https://github.com/DavidVoitenko/proxy-workbench.git
cd proxy-workbench
python -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python -m proxy_workbench --version
```

W systemie Windows aktywuj środowisko w PowerShell poleceniem `.venv\Scripts\Activate.ps1`. Uruchom `python -m proxy_workbench`, aby otworzyć interfejs aplikacji.

## Kod przeglądarkowy

Edytuj źródła plików `index.html`, `style.css`, `app.js`, `personal.js`, `providers.js` i `vpn-preview.js` w folderze [frontend](../../frontend/README.md). Uruchom `python -I -B -S frontend/build.py --write` i razem zaktualizowanymi plikami wygenerowanymi zapisz źródła. Pliki dostarczane przeglądarkom są również używane przez niezmienione testy przeglądarkowe. Pozostałe skrypty i dziesięć dodatkowych pakietów językowych edytuj bezpośrednio w `proxy_workbench/ui`.

## Sprawdzanie

Uruchamiaj lokalnie te same testy co CI, z katalogu głównego repozytorium. Testy korzystają ze sztucznych danych wejściowych, lokalnych plików testowych i tymczasowych baz danych.

```sh
python packaging/run_tests.py
node --check proxy_workbench/ui/app.js
```

Podczas wykrywania i uruchamiania testów skrypt ogranicza połączenia Python przez socket i DNS do interfejsu loopback. Próba połączenia zewnętrznego kończy testy niepowodzeniem, nawet jeśli aplikacja przechwyci wyjątek. Procesy potomne Pythona, które dziedziczą środowisko skryptu i ładują `sitecustomize`, podlegają tej samej ochronie. Inne programy, w tym Node, wymagają własnych lokalnych plików testowych. Aby sprawdzić cały proces bez dostępu do sieci, użyj izolacji sieciowej systemu operacyjnego.

Standardowe testy bramy używają symulowanego interfejsu i sprawdzają wskazany adres powiązania, gdy nasłuchujący serwer obsługuje interfejs loopback. Aby sprawdzić prawdziwy, prywatny interfejs LAN w zaufanej sieci, osobno uruchom `python -m unittest tests.support.live_lan.LiveLanRecipeTests`. Na krótko otworzy on uwierzytelniony serwer na wybranym interfejsie i pominie test, jeśli nie znajdzie prywatnego interfejsu.

Przy zmianach API sterującego zaktualizuj powiązane trasy i dołączony [dokument OpenAPI](../../proxy_workbench/openapi.json). Sprawdź API poleceniem `python -m unittest tests.web.api.test_apiv1_service tests.proxies.checks.test_api_combined_run`. Opcjonalny długi test API działa na macOS i Linuxie: `python -m tests.support.soak_api --seconds 900`.

## Licencja twojego wkładu

Nowe wkłady są objęte licencją folderu, który zmieniasz: GPL-3.0-only w `native/android-vpn`, MIT w `integrations/n8n`, `integrations/home-assistant`, `examples/` i przepisach integracji w `integrations/`, AGPL-3.0-only we wszystkich pozostałych folderach.

Przesyłając wkład, zezwalasz także autorowi projektu (Davyd Voitenko) publikować go również na innych warunkach. Zachowujesz prawa autorskie i prawo do używania własnego kodu w dowolnym miejscu. Nie musisz niczego podpisywać. [Cała sekcja po angielsku](../../CONTRIBUTING.md#license-of-your-contribution)

## Pull requesty

- Każdy pull request powinien obejmować jedną zmianę. Dodaj lub zaktualizuj testy.
- Opisz, co użytkownik zobaczy przed zmianą i po niej.
- Dodaj wpis pod nagłówkiem **Unreleased** w pliku [CHANGELOG.md](../../CHANGELOG.md).
- CI musi przejść na Linuxie, macOS i Windows.

## Bezpieczeństwo

Luki w zabezpieczeniach zgłaszaj prywatnie przez [GitHub Security Advisories](https://github.com/DavidVoitenko/proxy-workbench/security/advisories/new), a nie w publicznym zgłoszeniu.

## Odpowiedzialne użycie

Wkład musi być zgodny z przeznaczeniem projektu: eksperymentami inżynieryjnymi, testami dostępności i kontrolą jakości. Zobacz [Privacy and responsible use](../privacy.md#before-your-first-check) (po angielsku).
