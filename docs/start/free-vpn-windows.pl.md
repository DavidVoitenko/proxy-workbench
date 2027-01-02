---
layout: guide
lang: pl
title: "Darmowy VPN na Windows bez rejestracji"
description: "Zainstaluj Proxy Workbench na Windows 10 lub 11 bez konta i reklam, zweryfikuj plik i połącz się jednym przyciskiem."
entrance: open
order: 61
---

# Darmowy VPN na Windows bez rejestracji

[English](free-vpn-windows.md)

Proxy Workbench to darmowy VPN o otwartym kodzie źródłowym dla Windows 10 i 11 (64-bit) bez konta, reklam i dokumentów. Naciśnij **Połącz**, a aplikacja poszuka działającego serwera lub proxy, a ustawienia przeglądarki możesz łatwo przywrócić.

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.pl.html">Pobierz Proxy Workbench</a></p>

## Jak połączyć się na Windows

1. Otwórz **Ustawienia → System → Informacje → Typ systemu**. Na [stronie pobierania](https://proxyworkbench.com/download.pl.html) wybierz plik z `windows-x64` dla procesora x64. Dla procesora ARM wybierz `windows-arm64`, jeśli wydanie go zawiera. Windows 11 na ARM uruchomi też wersję x64 przez emulację. Windows 10 na ARM tego nie potrafi.
2. [Sprawdź sumę kontrolną SHA-256](../program/download-warnings.md) dokładnie tego pliku. Uruchom instalator kończący się na `setup.exe` ze swojego konta. Zostaw sugerowany folder. Instalacja nie wymaga uprawnień administratora. Możesz też [zainstalować jednym poleceniem](connect.pl.md#one-command).
3. Otwórz Proxy Workbench, wybierz po lewej **Internet** i naciśnij **Połącz**.
4. Przeczytaj pierwszą informację o darmowych serwerach: prowadzą je nieznajomi i widzą, jakie strony otwierasz. Naciśnij **Rozumiem, połącz** albo **Tylko bez cudzych serwerów**, aby je pominąć.
5. Poczekaj na **Połączono** albo **Włączone, bez serwera**. Dla aplikacji poza przeglądarką włącz [**Cały komputer**](whole-computer.pl.md). Gdy skończysz, naciśnij **Rozłącz**.

Darmowe serwery należą do nieznajomych: nadają się do publicznych stron i filmów, ale nie do haseł, bankowości ani dokumentów służbowych ([Czy to bezpieczne?](is-it-safe.pl.md)). Kod źródłowy jest otwarty na licencji AGPL-3.0-only.

## Dlaczego Windows SmartScreen ostrzega przed instalatorem?

SmartScreen może pokazać komunikat „Nieznany wydawca” dla niepodpisanego programu. Jeśli suma kontrolna się zgadza, ufasz źródłu i jedyne ostrzeżenie dotyczy nieznanego wydawcy, wybierz **Więcej informacji → Uruchom mimo to**. Jeśli antywirus wskaże zagrożenie, zatrzymaj się i [sprawdź ostrzeżenie](../program/download-warnings.md). Nie wyłączaj ochrony.

## Jak uruchomić plik ZIP bez instalacji

Wybierz **Wyodrębnij wszystkie** i otwórz `proxy-workbench-gui.exe` w rozpakowanym folderze. Trzymaj wszystkie pliki razem, w tym archiwum Mihomo. Jeśli uruchomisz program prosto z archiwum ZIP, poprosi Cię najpierw o rozpakowanie plików. Domyślnie wersja ZIP i zainstalowana aplikacja dzielą dane bieżącego użytkownika Windows w `%LOCALAPPDATA%\proxy-workbench`. Inny użytkownik może zalogować się na swoje konto Windows, aby mieć osobny profil.

Chcesz trzymać dane obok programu? Przed pierwszym uruchomieniem rozpakuj ZIP do prywatnego lokalnego folderu poza OneDrive. Otwórz w tym folderze PowerShell i uruchom `.\proxy-workbench-cli.exe --portable`. Ten folder będzie przechowywał także Twoje ustawienia. Trzymaj go jako prywatny. Jeśli OneDrive przechowuje pliki tylko online, pobierz cały plik ZIP i rozpakuj go ponownie do pustego lokalnego folderu.

## Jak zaktualizować lub odinstalować

Zamknięcie karty przeglądarki nie wyłącza aplikacji. Zapisz swoją pracę i naciśnij **Rozłącz** przed aktualizacją. Jeśli instalator poprosi o zamknięcie aplikacji, **Tak** kontynuuje aktualizację, a **Nie** zostawia aplikację uruchomioną. Możesz też wybrać **Start → Quit Proxy Workbench**. Poczekaj, aż zakończą się wszystkie polecenia w otwartych terminalach.

Podczas odinstalowywania w **Ustawienia → Aplikacje** wybierz **Nie**, gdy instalator zapyta o usunięcie danych, jeśli chcesz zachować swoje serwery i ustawienia. Aby usunąć je również, najpierw [przywróć ustawienia komputera i usuń swoje dane](remove-the-app.pl.md). W przypadku wersji ZIP możesz potem usunąć rozpakowany folder.

## Czy działa na Windows 7 albo ze Smart App Control?

Starszy komputer z Windows 7 może korzystać z połączenia udostępnionego przez nowszy komputer w tej samej sieci domowej ([instrukcja dla Windows 7](windows-7.pl.md)). Jeśli Smart App Control blokuje niepodpisaną aplikację, zostaw ochronę włączoną i użyj innego komputera albo [telefonu z Androidem](phone-android.pl.md).

## Czy mogę skierować przez VPN tylko jeden program na Windows?

Tak. W **Wszystkie sposoby i ustawienia → Wybierz, które strony idą przez połączenie → Programy** wybierz **Tylko te programy przez VPN**, dodaj program i włącz **Cały komputer, wszystkie programy (VPN)** ([szczegóły](one-program.pl.md)).

## Jeśli się nie udało

- **Antywirus usuwa plik zaczynający się od `mihomo-`.** Sprawdź [nazwę pliku i ostrzeżenie](../program/download-warnings.md#the-antivirus-removes-only-the-network-component). Zostaw ochronę antywirusową włączoną.
- **Z VPN korzysta tylko przeglądarka.** Włącz [**Cały komputer**](whole-computer.pl.md) i potwierdź okno uprawnień Windows.
- **Po uśpieniu lub zmianie Wi-Fi.** Poczekaj, aż sieć się połączy, i sprawdź stan w sekcji **Internet**. Jeśli sieć poprosi o zalogowanie, wykonaj polecenia aplikacji. Na czas rozwiązywania problemu zostaw włączone odcinanie internetu przy zerwaniu połączenia (kill switch).
- **Brak internetu po awarii lub utracie zasilania.** Gdy się wylogujesz, uruchomisz ponownie lub wyłączysz komputer, aplikacja sama przywraca poprzednie proxy. Po awarii lub utracie zasilania otwórz ponownie tę samą kopię aplikacji na tym samym koncie Windows. Aplikacja spróbuje przywrócić poprzednie proxy dla Twojego połączenia. Jeśli pokaże powiadomienie o przywracaniu, wybierz **Sprawdź przywracanie** i obejrzyj ustawienia, zanim naciśniesz **Przywróć poprzednie ustawienia**. Jeśli inny program zmienił proxy, otwórz [Napraw internet po VPN](fix-internet.pl.md) i naciśnij **Sprawdź**. To niczego nie zmienia. Nie masz już aplikacji? W Windows otwórz **Ustawienia → Sieć i internet → Proxy → Użyj serwera proxy**. Jeśli jest tam adres `127.0.0.1`, wyłącz proxy.
- **Aplikacja nie uruchamia się z Windows.** Ponownie włącz w aplikacji [uruchamianie przy logowaniu](../program/windows-login.md), nawet jeśli wcześniej wyłączyłeś je w Menedżerze zadań.
- **Firmowe proxy i IPv6.** Zostaw ustawienia firmowe i IPv6 bez zmian. Jeśli polityka lub skrypt konfiguracji steruje proxy, zapytaj administratora, jak korzystać z VPN w tej sieci.
- **Strony otwierają się w Windows, ale nie działają w WSL 2.** W Windows 11 w kompilacji 22621 lub nowszej możesz osobno [zastosować ustawienia WSL 2](fix-internet.pl.md#4-wsl-2-i-docker) i cofnąć je przyciskiem **Cofnij**. Po każdej zmianie zapisz swoją pracę i uruchom WSL ponownie.

Coś nie działa? Zapytaj AI albo napisz do projektu na [Telegramie](https://t.me/david1799) lub [GitHubie](https://github.com/DavidVoitenko/proxy-workbench/discussions).
