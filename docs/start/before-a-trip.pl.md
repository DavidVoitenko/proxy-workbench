---
layout: guide
lang: pl
title: "Przygotuj się przed wyjazdem"
description: "Zapisz aplikację, zapas serwerów i pliki offline, dopóki zwykły internet jeszcze działa."
entrance: open
order: 35
---

# Przygotuj się przed wyjazdem

[English](before-a-trip.md)

Wyjeżdżasz tam, gdzie strona pobierania lub zwykłe serwery mogą być zablokowane, dlatego chcesz mieć aplikację i działające serwery gotowe przed wyjazdem.

1. Zaktualizuj Proxy Workbench na komputerze i telefonie z Androidem, dopóki masz zwykły internet. Zapisz instalator na pendrivie lub telefonie ze [strony pobierania](https://proxyworkbench.com/download.pl.html) i [porównaj jego sumę kontrolną](../program/download-warnings.md).
2. Otwórz **Internet → Kraj** (na Androidzie: **Kraje**), sprawdź kilka potrzebnych krajów i oznacz gwiazdką działające serwery, aby aplikacja próbowała ich w pierwszej kolejności ([Wybierz kraj](choose-country.pl.md)).
3. Przygotuj zapas w zwykłej sieci Wi-Fi: otwórz **Wszystkie sposoby i ustawienia → Sprawdź, dlaczego strona się nie otwiera** i naciśnij **Przygotuj** (na Androidzie: w sekcji **Sieci z ograniczeniami** naciśnij **Przygotuj**). Aplikacja zapisze działające serwery z wyprzedzeniem ([Otwierają się tylko dozwolone strony](allowed-sites-only.pl.md)).
4. Jeśli masz własny serwer, dodaj go w sekcji **Mam własne proxy** i sprawdź, czy się łączy ([Podłącz własny serwer](i-have-a-key.pl.md)). Darmowe serwery pojawiają się i znikają, więc nie nadają się do haseł ani bankowości.
5. Utwórz plik zapasowy `.pwopen` w sekcji **Wszystkie sposoby i ustawienia → Udostępnij aplikację → GitHub się nie otwiera? → Przekaż bez internetu → Utwórz plik**, a hasło zapisz osobno na papierze ([Przekaż aplikację bez internetu](without-internet.pl.md)).
6. Jeśli chcesz automatycznej ochrony w kawiarniach i hotelowym Wi-Fi, otwórz **Wszystkie sposoby i ustawienia → Obce sieci** i włącz **Włączaj VPN w sieciach, których nie oznaczono jako moje**. Przed wyjazdem sprawdź lokalne przepisy ([Czy VPN jest legalny tam, gdzie mieszkasz?](is-vpn-legal.pl.md)).

Proxy Workbench nie tworzy jeszcze gotowego pakietu podróżnego dla wybranego kraju jednym kliknięciem, więc te kroki zbierają te same elementy ręcznie.

## Jeśli się nie udało

- **Zapas jest pusty lub nieaktualny.** Uruchom **Przygotuj** ponownie w zwykłym Wi-Fi przed wyjazdem i raz zezwól na darmowe serwery, jeśli zamierzasz z nich korzystać.
- **Strona pobierania nie otwiera się po przyjeździe.** Zainstaluj aplikację z pendrive’a lub pliku `.pwopen` albo przekaż ją z drugiego urządzenia przez Wi-Fi ([Przekaż aplikację bez internetu](without-internet.pl.md)).
- **Kraj docelowy ogranicza korzystanie z VPN.** Najpierw sprawdź lokalne prawo i wyłącz aplikację tam, gdzie jest to wymagane ([Czy VPN jest legalny tam, gdzie mieszkasz?](is-vpn-legal.pl.md)).

Coś nie działa? Zapytaj AI albo napisz do projektu na [Telegramie](https://t.me/david1799) lub [GitHubie](https://github.com/DavidVoitenko/proxy-workbench/discussions).
