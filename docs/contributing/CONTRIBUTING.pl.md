# Jak pomóc Proxy Workbench

[English](../../CONTRIBUTING.md) · [Русский](CONTRIBUTING.ru.md) · [Українська](CONTRIBUTING.uk.md) · [Deutsch](CONTRIBUTING.de.md) · [Español](CONTRIBUTING.es.md) · [Français](CONTRIBUTING.fr.md) · [Italiano](CONTRIBUTING.it.md) · **Polski** · [Português](CONTRIBUTING.pt.md) · [Türkçe](CONTRIBUTING.tr.md) · [日本語](CONTRIBUTING.ja.md) · [简体中文](CONTRIBUTING.zh-CN.md)

Dziękujemy za pomoc. Zgłoszenia błędów, nowe publiczne źródła proxy, tłumaczenia, dokumentacja i kod są mile widziane.

Potrzebujesz tylko pomocy w konfiguracji? [Bot w Telegramie](https://t.me/ProxyWorkbenchBot) przeprowadzi Cię krok po kroku. Nowości i nowe wersje są na [kanale w Telegramie](https://t.me/ProxyWorkbench).

## Szybkie sposoby pomocy

**W pięć minut, bez kodu.** Wszystko, co publikujesz na GitHubie, jest publiczne i widoczne pod Twoją nazwą użytkownika. Jeśli może Ci to zaszkodzić, nie publikuj.

- **[Napisz, czy działa w Twojej sieci](https://github.com/DavidVoitenko/proxy-workbench/issues/new?template=where-it-works.yml).** Cztery odpowiedzi do wyboru. Z odpowiedzi powstaje tabela [Gdzie działa](../readme/README.pl.md#where-it-works).
- **[Zagłosuj na pomysł](https://github.com/DavidVoitenko/proxy-workbench/discussions/categories/ideas?discussions_q=category%3AIdeas+sort%3Atop)** strzałką obok niego albo dodaj własny.
- **[Prześlij listę](https://github.com/DavidVoitenko/proxy-workbench/issues/new?template=list.yml)** darmowych proxy lub serwerów, która sama się aktualizuje.
- **[Wskaż zdanie, które brzmi źle](https://github.com/DavidVoitenko/proxy-workbench/issues/new?template=translation.yml)** w Twoim języku.

**Gdy masz więcej czasu**

- **Zgłoś błąd:** skorzystaj z [formularza](https://github.com/DavidVoitenko/proxy-workbench/issues/new?template=bug_report.yml) i podaj system, wersję aplikacji oraz to, co powinno się stać. Informacje diagnostyczne w sekcji **Jak to działa** bardzo pomagają.
- **Popraw tłumaczenie.** Skorzystaj z [jednostronicowej instrukcji tłumaczenia](../development/translating.md). Uruchom `python packaging/locale_coverage.py --summary`, aby zobaczyć, którym z 12 słowników interfejsu przyda się pomoc.
- **Podejmij się zadania:** poszukaj zgłoszeń oznaczonych [`good first issue`](https://github.com/DavidVoitenko/proxy-workbench/labels/good%20first%20issue) lub [`help wanted`](https://github.com/DavidVoitenko/proxy-workbench/labels/help%20wanted), albo zadania na [liście planów](https://github.com/DavidVoitenko/proxy-workbench/issues/17).

Każda osoba, której zmiana zostanie scalona, jest wymieniana w opisie kolejnej wersji i na stronie głównej. Jeśli tego nie chcesz, napisz o tym w pull requeście. Przeczytaj też, [jak się do siebie odnosimy](../../.github/CODE_OF_CONDUCT.md).

## Twój pierwszy pull request

1. Wybierz zgłoszenie oznaczone [`good first issue`](https://github.com/DavidVoitenko/proxy-workbench/labels/good%20first%20issue) i zostaw komentarz, żeby nikt inny nie zaczął tej samej pracy. W każdym zgłoszeniu podano pliki, których dotyczy, i sposób sprawdzenia wyniku.
2. Zrób fork repozytorium i wykonaj kroki opisane w sekcji [Konfiguracja do pracy](#konfiguracja-do-pracy).
3. Wprowadź zmianę i uruchom testy podane w zgłoszeniu, na przykład `python -m unittest tests.project.test_feature_map`. Jeśli możesz, przed otwarciem pull requestu uruchom cały zestaw poleceniem `python packaging/run_tests.py`.
4. Otwórz pull request. Opisz, co użytkownik widzi przed zmianą i po niej, oraz podaj numer zgłoszenia (`Fixes #123`).

Możesz zadawać pytania w samym zgłoszeniu lub w [Discussions](https://github.com/DavidVoitenko/proxy-workbench/discussions). Pisz po rosyjsku lub angielsku.

## Utrzymanie odnośnika do sponsorowania

[GitHub Sponsors](../../.github/FUNDING.yml) to jedyna platforma finansowania skonfigurowana w tej kopii repozytorium. Nazwa użytkownika odpowiada właścicielowi repozytorium źródłowego. Przed publikacją sprawdź, czy właściciel ma aktywny, publiczny profil Sponsors i czy w repozytorium włączono sponsorowanie. Odnośnik przekierowujący do zwykłego profilu użytkownika nie potwierdza, że można wpłacać darowizny. Postępuj zgodnie z [instrukcją przycisku sponsorowania GitHub](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/customizing-your-repository/displaying-a-sponsor-button-in-your-repository).
Jeśli utrzymujesz fork, przed włączeniem sponsorowania sprawdź odbiorcę. Workbench nie obsługuje płatności, nie wyświetla ofert partnerskich ani nie zmienia sprawdzeń dostępnych dla współtwórców.

## Dla opiekunów projektu: strona na GitHubie

Pliki znajdują się w `packaging/community`. Polecenie `python packaging/community/setup_github.py` porównuje etykiety, pierwsze posty w Discussions i pierwsze zadania ze stroną, niczego nie zmieniając. Wskaż jedną część i dodaj `--apply`, aby zapisać zmiany.
W każdy poniedziałek przepływ pracy **Where it works** zlicza zgłoszenia dotyczące sieci i odświeża tabelę oraz grafiki w pliku README. Zgłoszenia z etykietą `invalid` są pomijane. Opis wydania sam dodaje nazwiska autorów commitów.

## Dbaj o aktualność instrukcji

Zmiana widocznego dla użytkownika działania wymaga uzupełnienia dokumentacji w tym samym pull requeście. Jeśli zmienia się czynność wykonywana przez użytkownika, zaktualizuj razem [podręcznik po angielsku](../program/manual.en.md) i [podręcznik po rosyjsku](../program/manual.ru.md). W obu językach zachowaj te same identyfikatory sekcji, aby przełączenie języka nie zmieniało miejsca w tekście. Nową funkcję dodaj do [indeksu dokumentacji](../README.md), linkując do konkretnej instrukcji. Oznacz funkcje wymagające wersji roboczej repozytorium. Instrukcje instalacji w obu plikach README muszą odpowiadać rzeczywistym wydaniom.

## Utrzymuj moduły w ryzach

Uruchom `python -I -B -S packaging/module_sizes.py` w katalogu repozytorium, aby wyświetlić dziesięć najdłuższych ręcznie napisanych plików źródłowych. Aby sprawdzić zgodność z proponowanym limitem 2000 wierszy, użyj tego samego polecenia z `--limit 2000`. Liczy ono fizyczne wiersze w śledzonych plikach, z pominięciem testów, katalogów, danych i sześciu [zbudowanych plików przeglądarkowych](../../frontend/README.md). Przed liczeniem dodaj nowe pliki do stagingu. Opcjonalny limit pokazuje każdy plik, który go przekracza, i kończy działanie kodem 1, jeśli taki plik istnieje. Nie blokuje wydania ani scalenia.

Duży moduł podziel według odpowiedzialności. Zachowaj działanie publicznych importów i uruchom te same testy działania przed przeniesieniem plików i po nim. Zmiany działania zgłaszaj osobno, aby recenzenci mogli porównać obie wersje.

## Umieszczaj pliki w odpowiednich folderach

Dokument [Co gdzie jest](../architecture.md) wyjaśnia, co powinno trafić do którego folderu. Jeśli Twoja gałąź lub pull request są starsze niż obecny układ folderów, nic nie przepadnie: scal `main` ze swoją gałęzią i uruchom `python packaging/layout/move.py`. Skrypt przeniesie nowe pliki do właściwych folderów oraz poprawi importy, ścieżki i linki. Jeśli scalenie sprawia trudność, zostaw pull request tak jak jest — przeniesiemy go za pomocą `packaging/layout/patch.py`.

## Konfiguracja do pracy

Używaj Pythona 3.11 lub nowszego oraz Gita. [Instrukcja API](../automation/api.md) opisuje wysyłanie zadań, postęp, wyniki i ponawianie prób.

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

Edytuj źródła plików `index.html`, `style.css`, `app.js`, `personal.js`, `providers.js` i `vpn-preview.js` w folderze [frontend](../../frontend/README.md). Uruchom `python -I -B -S frontend/build.py --write` i zapisz w jednym commicie zaktualizowane źródła oraz wygenerowane pliki. Pliki dostarczane przeglądarkom są również używane przez niezmienione testy przeglądarkowe. Pozostałe skrypty i dziesięć dodatkowych pakietów językowych edytuj bezpośrednio w `proxy_workbench/ui`.

## Sprawdzanie

Uruchamiaj lokalnie te same testy co CI, z katalogu głównego repozytorium. Testy korzystają ze sztucznych danych wejściowych, lokalnych plików testowych i tymczasowych baz danych.

```sh
python packaging/run_tests.py
node --check proxy_workbench/ui/app.js
```

Podczas wykrywania i uruchamiania testów skrypt ogranicza połączenia Pythona przez socket i DNS do interfejsu loopback. Próba połączenia zewnętrznego kończy testy niepowodzeniem, nawet jeśli aplikacja przechwyci wyjątek. Procesy potomne Pythona, które dziedziczą środowisko skryptu i ładują `sitecustomize`, podlegają tej samej ochronie. Inne programy, w tym Node, wymagają własnych lokalnych plików testowych. Aby sprawdzić cały proces bez dostępu do sieci, użyj izolacji sieciowej systemu operacyjnego.

Standardowe testy bramy używają symulowanego interfejsu i sprawdzają wskazany adres powiązania, gdy nasłuchujący serwer obsługuje interfejs loopback. Aby sprawdzić prawdziwy, prywatny interfejs LAN w zaufanej sieci, osobno uruchom `python -m unittest tests.support.live_lan.LiveLanRecipeTests`. Na krótko otworzy on uwierzytelniony serwer na wybranym interfejsie i pominie test, jeśli nie znajdzie prywatnego interfejsu.

Przy zmianach API sterującego zaktualizuj powiązane trasy i dołączony [dokument OpenAPI](../../proxy_workbench/openapi.json). Sprawdź API poleceniem `python -m unittest tests.web.api.test_apiv1_service tests.proxies.checks.test_api_combined_run`. Opcjonalny długi test API działa na macOS i Linuksie: `python -m tests.support.soak_api --seconds 900`.

## Licencja Twojego wkładu

Nowe wkłady są objęte licencją folderu, który zmieniasz: GPL-3.0-only w `native/android-vpn`, MIT w `integrations/n8n`, `integrations/home-assistant`, `examples/` i przepisach integracji w `integrations/`, AGPL-3.0-only we wszystkich pozostałych folderach.

Przesyłając wkład, zezwalasz także autorowi projektu (Davyd Voitenko) publikować go również na innych warunkach. Zachowujesz prawa autorskie i prawo do używania własnego kodu w dowolnym miejscu. Nie musisz niczego podpisywać.

- Wysyłaj tylko to, co pochodzi od Ciebie lub co masz prawo przekazać dalej. Przy cudzym kodzie podaj autora, adres i licencję.
- Nie kopiuj kodu z `native/android-vpn` do innych folderów — przeniosłoby to licencję GPL. W drugą stronę można.
- Nowa biblioteka może zatrzymać budowanie komunikatem „no known license”. [Co wtedy zrobić](../program/licences.md#for-contributors).

[Cała sekcja po angielsku](../../CONTRIBUTING.md#license-of-your-contribution)

## Pull requesty

- Każdy pull request powinien obejmować jedną zmianę. Dodaj lub zaktualizuj testy.
- Opisz, co użytkownik zobaczy przed zmianą i po niej.
- Dodaj wpis pod nagłówkiem **Unreleased** w pliku [CHANGELOG.md](../../CHANGELOG.md).
- CI musi przejść na Linuksie, macOS i Windows.

## Bezpieczeństwo

Luki w zabezpieczeniach zgłaszaj prywatnie przez [GitHub Security Advisories](https://github.com/DavidVoitenko/proxy-workbench/security/advisories/new), a nie w publicznym zgłoszeniu.

## Odpowiedzialne użycie

Wkład musi być zgodny z przeznaczeniem projektu: eksperymentami inżynieryjnymi, testami dostępności i kontrolą jakości. Zobacz [Privacy and responsible use](../privacy.md#before-your-first-check) (po angielsku).
