---
layout: guide
lang: pl
title: "Jakich uprawnień potrzebuje Workbench VPN na Androidzie?"
description: "Sprawdź, dlaczego Android pyta o dostęp do VPN, aparatu, powiadomień i aktualizacji."
entrance: open
order: 2.1
---

# Jakich uprawnień potrzebuje Workbench VPN na Androidzie?

[English](android-permissions.md)

Telefon informuje, że aplikacja może monitorować ruch sieciowy, i musisz zdecydować, czy na to pozwolić.

1. Sprawdź, czy komunikat pojawił się po naciśnięciu **Połącz** w [Workbench VPN](phone-android.pl.md). Anuluj, jeśli nie rozpoczynałeś połączenia.
2. Zdecyduj, komu ufasz przy połączeniu. Dostęp do VPN pozwala aplikacji kierować ruchem sieciowym. Osoba prowadząca serwer widzi, jakie strony odwiedzasz. [Kto co widzi](is-it-safe.pl.md)
3. Porównaj pozostałe prośby z listą poniżej. Uprawnienia sprawdzisz w ustawieniach telefonu według [instrukcji Androida](https://support.google.com/android/answer/9431959).

## Do czego służą uprawnienia

| Uprawnienie | Cel |
| --- | --- |
| Internet i stan sieci | Łączenie z serwerami i wykrywanie zmian sieci. |
| Usługa na pierwszym planie i jej specjalny typ dla VPN | Utrzymanie połączenia, gdy wyjdziesz z aplikacji. |
| Powiadomienia | Pokazywanie stanu połączenia i przycisków VPN. |
| Uruchamianie po restarcie | Sprawdzenie poprzedniego stanu VPN i ponowne połączenie lub informacja, że VPN jest wyłączony. |
| Aparat | Skanowanie kodu QR, gdy o to poprosisz. Zamiast tego możesz wkleić link. |
| Biometria | Prośba do systemu o potwierdzenie tożsamości, jeśli włączyłeś blokadę aplikacji. |
| Instalowanie pakietów i aktualizacja bez kolejnego pytania | Przekazanie Androidowi sprawdzonej aktualizacji samego Workbench VPN. Android może zainstalować ją automatycznie, gdy jest to dozwolone. |

Abyś mógł wybierać aplikacje, VPN pyta Androida, które aplikacje są zainstalowane. Ich nazwy zostają na telefonie. Lista uprawnień w pliku [AndroidManifest.xml](https://github.com/DavidVoitenko/proxy-workbench/blob/main/native/android-vpn/AndroidManifest.xml) nie zawiera dostępu do mikrofonu, kontaktów, wiadomości, lokalizacji ani wszystkich plików. Otwarcie wybranego przez Ciebie pliku daje dostęp tylko do tego pliku. Co aplikacja zapisuje i z czym się łączy, opisuje strona [Prywatność](../privacy.md).

## Jeśli komunikat wygląda obco

Anuluj i [sprawdź, skąd pochodzi aplikacja](phone-android.pl.md). Nie nadawaj dodatkowych uprawnień na czyjąś prośbę na czacie. Aby uzyskać pomoc, prześlij sam tekst komunikatu bez kodów i danych osobowych.

Coś nie działa? Zapytaj AI albo napisz do projektu na [Telegramie](https://t.me/david1799) lub [GitHubie](https://github.com/DavidVoitenko/proxy-workbench/discussions).
