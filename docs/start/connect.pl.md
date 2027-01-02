---
layout: guide
lang: pl
title: "Otwórz zablokowane strony jednym przyciskiem"
description: "Naciśnij Połącz. Aplikacja poszuka działającego sposobu, bezpłatnie i bez konta."
entrance: open
order: 1
---

# Otwórz zablokowane strony jednym przyciskiem

[English](connect.md)

To darmowy VPN na komputer. Naciśnij jeden przycisk, a aplikacja sama poszuka działającego sposobu. Nie potrzebujesz konta ani żadnych ustawień.

**Potrzebny przycisk: Połącz**

## Co zrobić

1. Otwórz Proxy Workbench i po lewej wybierz **Internet**. Nie masz jeszcze aplikacji? [Pobierz ją](https://proxyworkbench.com/download.pl.html) i [bezpiecznie otwórz](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Naciśnij **Połącz**. Za pierwszym razem aplikacja zapyta o darmowe serwery. Obsługują je nieznajomi i widzą, jakie strony otwierasz: nadają się do stron i filmów, ale nie do wpisywania haseł ani korzystania z banku. Naciśnij **Rozumiem, połącz** albo **Tylko bez cudzych serwerów**, jeśli chcesz z nich zrezygnować.
3. Poczekaj, zwykle krócej niż minutę.
4. Gdy zobaczysz **Połączono** albo **Włączone, bez serwera**, otwórz stronę, która wcześniej się nie otwierała.
5. Gotowe? Naciśnij **Rozłącz**.

![Aplikacja jest połączona: duży okrągły przycisk, kraj i prędkość](../assets/screenshots/open/connected.pl.webp)

> **Warto wiedzieć.** Gdy aplikacja łączy się przez darmowe proxy albo bez serwera, Twój dostawca internetu nadal widzi, jakie strony otwierasz.

## Jeśli się nie udało

[Trzy pytania i jeden krok](it-does-not-work.pl.md#tree)

- **„Jeszcze się nie udało”.** Internet działa, ale ta sieć zablokowała wszystkie sposoby znalezione przez aplikację. Naciśnij **Spróbuj ponownie**.
- **Nie pomogło.** Zostaw aplikację otwartą i połącz się z inną siecią Wi-Fi albo z hotspotem telefonu. Przez półtorej godziny aplikacja będzie wykrywać nową sieć i sama ponawiać wyszukiwanie. Nic się nie dzieje? Naciśnij **Spróbuj ponownie**.
- **„Ta sieć wymaga najpierw zalogowania lub opłaty”.** Otwórz dowolną stronę w przeglądarce i wykonaj te czynności. Wyszukiwanie będzie kontynuowane automatycznie.
- **Nic nie pomaga.** Spróbuj ponownie później albo połącz się z inną siecią. Darmowe serwery pojawiają się i znikają. Jeśli masz kupione proxy, [połącz się przez nie](own-proxy.pl.md).
- **Jedna strona nadal się nie otwiera.** Naciśnij **Wszystkie sposoby i ustawienia**, potem **Sprawdź, dlaczego strona się nie otwiera**, i [wpisz jej adres](site-does-not-open.pl.md).
- **Jeden program nie korzysta z VPN.** Włącz [**Cały komputer**](whole-computer.pl.md).
- **Bank nie działa.** Na czas korzystania z niego naciśnij **Rozłącz** albo [pozwól bankowi omijać VPN](whole-computer.pl.md#tylko-niektóre-strony).
- **Po awarii zniknął internet.** Uruchom aplikację ponownie. [Dowiedz się więcej](it-does-not-work.pl.md#internet-całkiem-zniknął).

## Co jeszcze możesz zrobić

- **Wybrać kraj.** Naciśnij **Kraj**. Na początku wybrany jest **Najszybszy**. Gdy masz połączenie, naciśnij kartę z nazwą kraju.
- **Prosty widok i kolejne kroki.** Pierwszy ekran przypomina, że obie części pozostają w menu, a stronę startową można zmienić na dole okna. **Prosty widok** zostawia jeden duży przycisk połączenia i komunikaty bezpieczeństwa. Puste ekrany i komunikaty o błędach pokazują jeden wyraźny przycisk z kolejnym krokiem.
- **Nie robić nic, gdy serwer przestanie działać.** Aplikacja sama przejdzie do następnego. Jeśli nie odpowiada żaden z Twoich serwerów ani proxy, aplikacja najpierw zapyta, zanim użyje serwera obcej osoby. Dopóki nie odpowiesz, żadna strona się nie otworzy.
- **Zamknąć stronę.** Połączenie pozostanie aktywne. Aby się rozłączyć, ponownie otwórz Proxy Workbench. Na Macu możesz to zrobić również z menu obok zegara.
- **Uruchomić komputer ponownie.** Włącz **Łącz po uruchomieniu komputera** w sekcji **Wszystkie sposoby i ustawienia → Wybierz, które strony idą przez połączenie**. Aplikacja uruchomi się wtedy i połączy ponownie. Gdy włączony jest **Cały komputer**, naciśnij **Połącz** samodzielnie: system za każdym razem poprosi o zgodę.
- **Wskazać strony, które muszą się otwierać.** Naciśnij **Wszystkie sposoby i ustawienia**, potem **Ustaw strony, które muszą się otwierać** i **Które strony muszą się otwierać?** Wpisz maksymalnie osiem adresów i naciśnij **Zapisz**. Aplikacja połączy się tylko przez sposób, który otwiera je wszystkie.
- **Zawsze ukrywać swój adres.** <a id="always-hide"></a>Niektóre sposoby otwierają stronę bez serwera. Wtedy strona widzi Twój adres. Naciśnij **Wszystkie sposoby i ustawienia**, potem **Wybierz, które strony idą przez połączenie**, zaznacz **Zawsze ukrywaj mój adres** i naciśnij **Zapisz**. Aplikacja pominie wtedy te sposoby. Połączenia w przeglądarce i niektórych programach nadal mogą ominąć VPN: włącz też [**Cały komputer**](whole-computer.pl.md).

<a id="one-command"></a>

## Zainstaluj jednym poleceniem

Najpierw zamknij Proxy Workbench. Aby przeczytać skrypt przed uruchomieniem, uruchom tylko część przed znakiem `|`.

**macOS i Linux**

```sh
curl -fsSL https://proxyworkbench.com/install.sh | sh
```

**Windows PowerShell 5.1 lub nowszy**

```powershell
irm https://proxyworkbench.com/install.ps1 | iex
```

Skrypt wybiera najnowsze wydanie dla Twojego komputera i sprawdza jego sumę SHA-256 na GitHubie. Nie weryfikuje to wydawcy. Na Macu poszukaj aplikacji w `~/Applications` i [przeczytaj ostrzeżenie przy pierwszym uruchomieniu](../program/download-warnings.md). Na Linuksie skrypt dodaje wpis w menu i `~/.local/bin/proxy-workbench`. W Windows uruchamia instalator dla Twojego konta.

- **Podgląd:** zamień `| sh` na `| PW_DRY_RUN=1 sh`. W PowerShell najpierw uruchom `$env:PW_DRY_RUN='1'`.
- **Wybór wersji:** w ten sam sposób użyj `PW_VERSION` zamiast `PW_DRY_RUN` oraz numeru, na przykład `4.2.0`, zamiast `1`.
- **Usunięcie aplikacji z zachowaniem danych:** zamień `| sh` na `| sh -s -- --uninstall`. W nowym oknie PowerShell uruchom `$env:PW_UNINSTALL='1'`, a potem powyższe polecenie dla Windows. Zamknij to okno, aby wyczyścić ustawienie. Aplikacja najpierw przywraca ustawienia systemowe. Jeśli to się nie uda, zostaje na komputerze, a skrypt podaje, [co zrobić](remove-the-app.pl.md).

Na Linuksie i macOS skrypt raz uruchamia nową aplikację, zanim zgłosi powodzenie. Jeśli system nie może jej uruchomić, skrypt podaje przyczynę i rozwiązanie. Polecenie działa nadal po tym, jak aplikacja [sama się zaktualizuje](../program/auto-update.md). Plik, który nie pochodzi ani z tego skryptu, ani z jednego z naszych wydań, zostaje na miejscu.

## Dla zaawansowanych

- **Tor.** Naciśnij **Wszystkie sposoby i ustawienia**, potem **Dla zaawansowanych** i **Tor**. Naciśnij **Pobierz Tor**, jeśli aplikacja to oferuje, potem **Włącz**, wróć na pierwszą stronę i naciśnij **Połącz**. Tor działa wolno. Dostawca internetu może widzieć, że z niego korzystasz, ale nie zobaczy, jakie strony otwierasz.
- **Cloudflare WARP.** Jeszcze jeden darmowy sposób przez firmę Cloudflare. Naciśnij **Wszystkie sposoby i ustawienia**, potem **Dla zaawansowanych** i **Cloudflare WARP**. Zaznacz **Akceptuję warunki Cloudflare** i naciśnij **Pobierz klucz**. Następnie ponownie naciśnij **Połącz**.
- **Więcej.** [Podłącz własny serwer](i-have-a-key.pl.md) lub [udostępnij swój internet](help-relatives.pl.md).

Coś nie działa? Zapytaj AI albo napisz do projektu na [Telegramie](https://t.me/david1799) lub [GitHubie](https://github.com/DavidVoitenko/proxy-workbench/discussions).
