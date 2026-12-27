---
layout: guide
lang: pl
title: "Darmowy VPN na Linuksa bez rejestracji"
description: "Uruchom Proxy Workbench na Linuksie przez AppImage, jedno polecenie lub CLI, z regułami dla aplikacji i obsługą serwera bez ekranu."
entrance: open
order: 64
---

# Darmowy VPN na Linuksa bez rejestracji

[English](free-vpn-linux.md)

Proxy Workbench to darmowy VPN o otwartym kodzie źródłowym (AGPL-3.0-only) na komputery i serwery z Linuksem, bez konta i reklam. Użyj pliku AppImage, instalacji jednym poleceniem albo wiersza poleceń CLI, aby skierować przez połączenie przeglądarkę, jeden program lub całą maszynę.

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.pl.html">Pobierz Proxy Workbench</a></p>

## Jak zainstalować i połączyć się na Linuksie

1. Pobierz plik AppImage dla Linuksa ze [strony pobierania](https://proxyworkbench.com/download.pl.html) i sprawdź go poleceniem `sha256sum 'FILE'`. Albo zainstaluj jednym poleceniem: `curl -fsSL https://proxyworkbench.com/install.sh | sh` ([szczegóły](connect.pl.md#one-command)).
2. Jeśli uruchamiasz AppImage bezpośrednio, wykonaj `chmod u+x 'FILE'` i włącz go. Aplikacja otworzy się w przeglądarce.
3. Wybierz po lewej **Internet** i naciśnij **Połącz**.
4. Przeczytaj pierwszą informację o darmowych serwerach i wybierz **Rozumiem, połącz** albo **Tylko bez cudzych serwerów**, aby je pominąć.
5. Dla narzędzi terminala i programów ignorujących proxy systemowe włącz [**Cały komputer**](whole-computer.pl.md) i potwierdź okno `polkit`/`pkexec`.

Darmowe serwery prowadzą nieznajomi: unikaj na nich haseł, bankowości i kluczy służbowych ([Czy to bezpieczne?](is-it-safe.pl.md)). Jeśli wolisz okienkową aplikację WireGuard, zobacz [WireGuard na Linuksie z oknem](wireguard-linux-window.pl.md).

## Czy działa na serwerze Linux bez ekranu?

Tak. Na jądrze 5.12 lub nowszym polecenie `sudo proxy-workbench unblock up --device --own --kill-switch --try-minutes 5` kieruje cały serwer przez Twój adres i utrzymuje dostęp do portu SSH. Pełne kroki i konfiguracja `systemd`: [Cały Linux przez jeden adres](linux-whole-system.pl.md).

## Czy mogę skierować przez VPN tylko jeden program na Linuksie?

Tak. W aplikacji na komputer wybierz **Tylko te programy przez VPN** w **Wybierz, które strony idą przez połączenie → Programy** i włącz **Cały komputer**. W terminalu przekaż `--device --only-app /path/to/program` ([szczegóły](whole-computer.pl.md#tylko-niektóre-programy)).

## Jak czysto odinstalować Proxy Workbench?

Uruchom `curl -fsSL https://proxyworkbench.com/install.sh | sh -s -- --uninstall`, aby usunąć aplikację z zachowaniem danych po przywróceniu ustawień proxy systemowego. Zobacz [Usuń aplikację](remove-the-app.pl.md), jeśli trzeba coś posprzątać ręcznie.

## Jeśli się nie udało

- **Przełącznik Cały komputer jest ukryty.** Zainstaluj `polkit` (`pkexec` w niektórych dystrybucjach) i uruchom aplikację ponownie.
- **Działa inny VPN (WireGuard, Tailscale).** `--device` nie nadpisze go; najpierw go rozłącz albo użyj trybu samej przeglądarki.
- **AppImage nie uruchamia się.** Sprawdź `chmod u+x 'FILE'` i czy system obsługuje FUSE, albo wypróbuj CLI w terminalu.
- **Darmowe serwery często się rozłączają.** Do stałych serwerów i komputerów roboczych stabilniejszy jest [własny serwer](own-server.pl.md).

Coś nie działa? Zapytaj AI albo napisz do projektu na [Telegramie](https://t.me/david1799) lub [GitHubie](https://github.com/DavidVoitenko/proxy-workbench/discussions).
