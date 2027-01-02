---
layout: guide
lang: pl
title: "Usuń aplikację"
description: "Jeden przycisk przywraca komputerowi jego ustawienia. Potem usuń program."
entrance: both
order: 5
---

# Usuń aplikację

[English](remove-the-app.md)

Nie potrzebujesz już Proxy Workbench? Najpierw przywróć komputerowi jego ustawienia, a potem usuń aplikację.

**Potrzebny przycisk: Usuń wszystko z tego komputera**

## Na komputerze

1. Otwórz aplikację i wybierz po lewej **Internet**. Naciśnij **Wszystkie sposoby i ustawienia**, a potem **Usuń wszystko z tego komputera**.
2. Naciśnij **Przywróć wszystko**. Aplikacja się rozłączy, przywróci ustawienia internetu, zamknie dostęp dla innych i przestanie uruchamiać się razem z komputerem. Sprawdzi każdą z tych rzeczy.
3. Poczekaj na komunikat **Przywrócono poprzednie ustawienia komputera**. Pozycja bez zaznaczenia wskaże, co jeszcze trzeba zrobić.
4. Nie potrzebujesz już serwerów, haseł ani wyników? Zaznacz **Rozumiem, że niczego nie da się odzyskać** i naciśnij **Usuń wszystko i zamknij aplikację**. Tych danych nie da się odzyskać.
5. Masz tu włączonego Telegrama? W Telegramie wybierz **Ustawienia → Zaawansowane → Typ połączenia** i **Wyłącz proxy**.
6. Zamknij aplikację i usuń program.
   - **Windows:** otwórz **Ustawienia → Aplikacje → Zainstalowane aplikacje**, znajdź **Proxy Workbench** i naciśnij **Odinstaluj**. Korzystasz z wersji przenośnej? Usuń jej folder.
   - **Mac:** w folderze **Aplikacje** przeciągnij **Proxy Workbench** do Kosza. Nie ma aplikacji w tym folderze? Jeśli została zainstalowana poleceniem, w Finderze naciśnij `Shift + Command + G` i wpisz `~/Applications`.
   - **Linux:** usuń plik AppImage.

Aplikacja skonfigurowała dla Ciebie serwer? Przed krokiem 1 naciśnij **Usuń z serwera**, zgodnie z [tą instrukcją](own-server.pl.md#jeśli-się-nie-udało). Potem zakończ wynajem na stronie firmy hostingowej, bo inaczej nadal będziesz płacić.

## Na telefonie

- **Android:** otwórz Workbench VPN i naciśnij **Rozłącz**. Potem usuń aplikację tak jak każdą inną.
- **iPhone:** usuń aplikację z App Store. Korzystasz ze sposobu bez aplikacji? Otwórz **Ustawienia → Wi-Fi**, naciśnij „i” obok swojej sieci, a potem **Konfiguruj proxy** i **Wyłącz**.

## Jeśli się nie udało

- **Nie ma internetu.** Zainstaluj aplikację ponownie, uruchom ją i pozwól jej [przywrócić ustawienia](it-does-not-work.pl.md#internet-całkiem-zniknął). Potem usuń ją jeszcze raz.
- **Program został już usunięty.** Zainstaluj go ponownie, wykonaj kroki 1–3 i usuń jeszcze raz.
- **Telegram się nie łączy.** Jego proxy nadal jest włączone: wykonaj krok 5.

Coś nie działa? Zapytaj AI albo napisz do projektu na [Telegramie](https://t.me/david1799) lub [GitHubie](https://github.com/DavidVoitenko/proxy-workbench/discussions).
