---
layout: manual
lang: pl
title: "Pierwsze kroki z Proxy Workbench"
description: "Zainstaluj aplikację, przetestuj pierwszą listę, podłącz lokalny gateway i wyeksportuj działające proxy. Krótka instrukcja po polsku."
back_to_top: "Do góry"
all_guides: "Wszystkie poradniki"
---

# Pierwsze kroki z Proxy Workbench

*Polski · [Pełna instrukcja w języku angielskim](manual.en.md). To jest wersja skrócona. W razie rozbieżności obowiązuje wersja angielska.*

[Instalacja](#install) · [Pierwszy test](#check) · [Gateway](#gateway) · [Eksport](#export) · [Rozwiązywanie problemów](#help)

<a id="install"></a>

## Instalacja Proxy Workbench

> **Te instalatory nie są podpisane.** Porównaj SHA-256 z zaufaną wartością dla tego samego pliku. Jeśli suma się różni lub jest niedostępna, nie otwieraj pliku. [Ostrzeżenia przy pobieraniu](download-warnings.pl.md). Suma kontrolna nie potwierdza tożsamości wydawcy.

- **Mac z układem z serii M (Apple Silicon)** · [DMG](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-3.3.3-macos-arm64.dmg) · [ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-3.3.3-macos-arm64.zip)
- **Mac · Intel** · [DMG](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-3.3.3-macos-x86_64.dmg) · [ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-3.3.3-macos-x86_64.zip)
- **Windows x64** · [Instalator](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-3.3.3-windows-x64-setup.exe) · [Przenośny ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-3.3.3-windows-x64-portable.zip)
- [Pakiet wheel Pythona](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy_workbench-3.3.3-py3-none-any.whl) · [Pełne archiwum źródeł](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-v3.3.3.tar.gz) · [SHA256SUMS](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/SHA256SUMS)

Przed instalacją wykonaj kopię zapasową obszaru roboczego. W Windows 11 ARM64 po zalogowaniu może brakować ikony w zasobniku systemowym. Naciśnij **Alt+Tab**, aby wybrać okno Proxy Workbench, albo uruchom aplikację ponownie.

**Zainstaluj pakiet wheel.** Po zweryfikowaniu SHA-256 aktywuj środowisko wirtualne Pythona 3.11+. Uruchom te polecenia w folderze pobierania.

```sh
python -m pip install ./proxy_workbench-3.3.3-py3-none-any.whl
proxy-workbench
```

W Linuksie lub na innym komputerze z Pythonem 3.11+, Gitem i pipx zainstaluj źródła z tagu wersji i uruchom aplikację desktopową.

```sh
pipx install git+https://github.com/DavidVoitenko/proxy-workbench.git@v3.3.3
proxy-workbench
```

Jeśli po instalacji nie można znaleźć pliku wykonywalnego, uruchom `pipx ensurepath`, a następnie otwórz nowy terminal. W istniejącej kopii repozytorium użyj `Start.bat`, `Start.command` lub `./run.sh`.

<a id="check"></a>

## Pierwszy test

1. Użyj listy, którą kontrolujesz. W sekcji **Źródła** dodaj adres bez hasła. W przypadku kont z danymi logowania użyj sekcji **Moje serwery proxy** w [kopii repozytorium](personal.md).
2. W sekcji **Skanowanie** wybierz stronę HTTPS, którą masz prawo testować. Wskaż oczekiwany kod stanu. Jeśli strona może zwrócić błąd z kodem HTTP 200, wymagaj też krótkiego fragmentu tekstu, który pojawia się tylko w poprawnej odpowiedzi.
3. Uruchom test. Otwórz **Wyniki → Świeże** i rozwiń jedną odpowiedź. Upewnij się, że serwis odpowiedział zgodnie z oczekiwaniami. Samo udane połączenie nie wystarczy.
4. Skopiuj pasujące proxy albo je wyeksportuj. Jeśli lista jest krótka, przejrzyj błędy i filtr kraju, zanim zlecisz kolejne testy.

![Tabela wyników ze stanami i opóźnieniami](assets/screenshots/results-dark.png)

Aby w CLI przetestować lokalną listę bez danych logowania, wstaw własną nazwę pliku i URL. Polecenie tworzy osobny folder danych.

```sh
proxy-workbench run --no-sources --input ./my-proxies.txt --url https://example.org/health --data ./my-run
```

<a id="gateway"></a>

## Podłączanie aplikacji

Otwórz sekcję **Brama**, uruchom lokalny gateway i skopiuj wyświetlony adres. Wpisz go w ustawieniach proxy swojej aplikacji. Typowe wartości to `http://127.0.0.1:8899` i `socks5h://127.0.0.1:8899`. Użyj portu, który faktycznie pokazuje aplikacja. Pozostaw dostęp z sieci LAN wyłączony, chyba że świadomie chcesz udostępnić gateway innym.

Sprawdź w tej aplikacji, czy działa Twoja własna strona. Jeśli przeglądarka nie może się połączyć, sprawdź, czy gateway ma co najmniej jedno aktualne pasujące proxy i czy nadal działa. Po zatrzymaniu gatewaya przywróć w przeglądarce poprzednie ustawienie proxy. Wrażliwy ruch kieruj wyłącznie przez zaufane serwery.

<a id="export"></a>

## Eksport wyników

W sekcji **Wyniki** najpierw zastosuj filtry i sprawdź liczbę pozycji. Wybierz TXT, aby mieć jeden adres w wierszu, CSV dla tabeli albo JSON dla innego programu. Wyeksportowane pliki to migawki. Przed użyciem starego pliku ponownie sprawdź świeżość wyników. Nie umieszczaj danych logowania, prywatnych list ani raportów diagnostycznych w publicznych zgłoszeniach.

Aby ponownie wyeksportować istniejące pomiary bez nowego testu, użyj tego samego katalogu co wcześniej.

```sh
proxy-workbench export --data ./my-run --top 20 --sort quality
```

<a id="help"></a>

## Rozwiązywanie problemów

### Postęp zatrzymuje się podczas pomiaru prędkości

Przy pierwszym przebiegu pozostaw URL pomiaru prędkości pusty. Mierz tylko niewielką liczbę wybranych proxy, używając pliku, który należy do Ciebie. W kopii repozytorium ogranicz zarówno liczbę bajtów, jak i łączny czas pobierania, na przykład `--speedtest-bytes 5000000 --speedtest-timeout 12`. Limit czasu obejmuje całe pobieranie, także powolne, ale nieprzerwane. [Limity pomiaru prędkości](speed-test.md) · [Zgłoszenie 33](https://github.com/DavidVoitenko/proxy-workbench/issues/33)

### Nie pojawiają się świeże wyniki

Sprawdź pierwotny cel, oczekiwaną odpowiedź, czas ostatniego testu i wybrany profil. Jeśli cel zwraca 429 lub 503, przestrzegaj sugerowanego opóźnienia. Jeśli logowanie nie działa tylko dla jednego konta, sprawdź to konto i jego datę ważności w prywatnym magazynie. [Komunikaty o błędach](error-messages.md) · [Szczegółowy przewodnik](guide.md)

Tylko po angielsku: [lokalne API](manual.en.md#api) · [często zadawane pytania](manual.en.md#faq) · [opcje zaawansowane w każdej sekcji](manual.en.md)
