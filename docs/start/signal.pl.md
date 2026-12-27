---
layout: guide
lang: pl
title: "Signal: wiadomości, rozmowy i proxy TLS"
description: "Połącz wiadomości i rozmowy Signal przez VPN albo wpisz link do proxy TLS Signal."
entrance: open
order: 31
---

# Signal: wiadomości, rozmowy i proxy TLS

[English](signal.md)

Signal nie wysyła wiadomości albo nie łączy rozmów głosowych i wideo w Twojej sieci.

## Co zrobić

1. Najpierw wypróbuj wbudowane w Signal omijanie blokad (Ustawienia Signal → Prywatność → Zaawansowane → Obejście cenzury / Censorship circumvention), jeśli ta opcja jest dostępna na Twoim urządzeniu.
2. Na komputerze otwórz Proxy Workbench, wybierz **Internet**, naciśnij **Połącz** i włącz **Cały komputer** ([Wybierz, co przechodzi przez VPN](whole-computer.pl.md)), aby aplikacja Signal Desktop i rozmowy przez UDP szły przez VPN.
3. Na telefonie otwórz link do proxy Signal (`https://signal.tube/#...`) od zaufanej osoby i potwierdź w Signal ([Pomoc Signal](https://support.signal.org/hc/articles/360056058012-Proxy-Support)).
4. Aby uruchomić własne proxy TLS na serwerze, skorzystaj z oficjalnego poradnika [Signal-TLS-Proxy](https://github.com/signalapp/Signal-TLS-Proxy). Proxy Workbench nie konfiguruje proxy TLS Signal automatycznie.

## Na telefonie z Androidem

1. Otwórz [Workbench VPN](phone-android.pl.md), naciśnij **Do czego: wszystko** i wybierz **Rozmowy**.
2. Naciśnij **Połącz** i sprawdź **Więcej** → **Gry i rozmowy**, jeśli jakość dźwięku jest niestabilna.

Signal szyfruje wiadomości i rozmowy od nadawcy do odbiorcy, więc serwer proxy ani VPN nie czyta treści wiadomości, chociaż proxy widzi Twój adres IP. Rozmowy w Signal wymagają portu TCP 443 i działają najlepiej, gdy dozwolony jest ruch UDP (w tym porty 3478 i 10000 dla rozmów grupowych, [Pomoc Signal](https://support.signal.org/hc/articles/360056058012-Proxy-Support)).

## Jeśli się nie udało

- Wiadomości działają, ale rozmowy nie. Serwer może blokować UDP. Naciśnij **Inny serwer** na komputerze albo użyj opcji **Gry i rozmowy** na Androidzie.
- Signal Desktop pozostaje offline. Sprawdź, czy opcja **Cały komputer** jest włączona.
- Link do proxy TLS nie łączy się. Zapytaj osobę, która prowadzi serwer, albo przełącz się na VPN.

Coś nie działa? Zapytaj AI albo napisz do projektu na [Telegramie](https://t.me/david1799) lub [GitHubie](https://github.com/DavidVoitenko/proxy-workbench/discussions).
