---
layout: guide
lang: pl
title: "Usuń aplikację"
description: "Najpierw przywróć komputerowi jego własne ustawienia, a potem usuń program i jego dane."
entrance: open
order: 13
---

# Usuń aplikację

[English](remove-the-app.md)

Nie potrzebujesz już Proxy Workbench? Najpierw przywróć komputerowi jego własne ustawienia, a potem usuń aplikację.

## Na komputerze

1. Otwórz aplikację, wybierz **Internet** i naciśnij **Rozłącz**.
2. Naciśnij **Wszystkie sposoby i ustawienia**, a potem **Wybierz, które strony idą przez połączenie**. Odznacz **Łącz po uruchomieniu komputera** i naciśnij **Zapisz**.
3. Włączono tu Telegrama? W Telegramie wybierz **Ustawienia → Zaawansowany → Typ połączenia** i **Wyłącz proxy**.
4. Zamknij aplikację: na Macu z menu obok zegara, a w Windows wybierz **Quit Proxy Workbench** w menu Start.
5. Usuń program.
   - **Windows:** otwórz **Ustawienia → Aplikacje → Zainstalowane aplikacje**, znajdź **Proxy Workbench** i naciśnij **Odinstaluj**. Korzystasz z wersji przenośnej? Usuń jej folder.
   - **Mac:** w folderze **Programy** przeciągnij **Proxy Workbench** do Kosza.
   - **Linux:** usuń plik AppImage.
6. Twoje linki, serwery i wyniki zostaną na komputerze. Nie są Ci potrzebne? Usuń też [folder z danymi](new-computer.pl.md#co-zrobić).

Aplikacja skonfigurowała dla Ciebie serwer? Przed krokiem 4 naciśnij **Usuń z serwera**, zgodnie z [tą instrukcją](own-server.pl.md#jeśli-się-nie-udało). Potem zakończ wynajem na stronie firmy hostingowej, bo inaczej nadal będziesz płacić.

## Na telefonie

- **Android:** otwórz Workbench VPN i naciśnij **Rozłącz**. Potem usuń aplikację tak jak każdą inną.
- **iPhone:** usuń aplikację z App Store. Korzystasz ze sposobu bez aplikacji? Otwórz **Ustawienia → Wi-Fi**, naciśnij „i” obok swojej sieci, a potem **Konfiguruj proxy** i **Wyłączona**.

## Jeśli się nie udało

- **Nie ma internetu.** Zainstaluj aplikację ponownie, uruchom ją i pozwól jej [przywrócić ustawienia](it-does-not-work.pl.md#internet-całkiem-zniknął). Potem usuń ją jeszcze raz.
- **Telegram się nie łączy.** Jego proxy nadal jest włączone: wykonaj krok 3.

Nie udało się? Zapytaj AI albo napisz do [pomocy projektu](https://github.com/DavidVoitenko/proxy-workbench/discussions).
