---
layout: guide
lang: pl
title: "Nie działa: co teraz"
description: "Znajdź komunikat, który pokazuje aplikacja, i sprawdź, co kliknąć."
entrance: both
order: 16
---

# Nie działa: co teraz

[English](it-does-not-work.md)

Zacznij od dużego napisu u góry sekcji **Otwarty internet**. Mówi, co się dzieje. Po lewej nie ma sekcji **Otwarty internet**? Jest tylko w wersjach nowszych niż 3.3.3. Numer Twojej wersji widać na dole strony aplikacji.

**Potrzebny przycisk: Sprawdź wszystkie**

## Co mówi ten napis

| Widzisz | Co zrobić |
| --- | --- |
| **Brak połączenia** | Kliknij duży zielony przycisk. |
| **Łączenie…** od kilku minut | Kliknij duży przycisk, żeby przerwać. Potem przejdź do kroków poniżej. |
| **Połączono. Możesz otwierać strony** | Odśwież stronę, którą chcesz otworzyć. Nadal się nie otwiera? Przejdź do kroku 3. |
| **Połączenie przerwane. Ponowne łączenie…** | Poczekaj minutę. Aplikacja wybiera inny klucz. |
| **Internet wstrzymany** | Klucze nie odpowiadają, a pole **Nie wychodź do internetu, gdy połączenie zniknie** jest zaznaczone. Kliknij **Rozłącz**, żeby internet wrócił. Będzie wtedy działać bez klucza: dostawca znowu zobaczy, jakie strony otwierasz. |
| **Nie udało się sprawdzić stanu** | Uruchom aplikację ponownie: znajdź jej ikonę obok zegara (na Macu u góry ekranu), wybierz **Zakończ (Quit)** i otwórz aplikację jeszcze raz. |

## Co zrobić

1. Kliknij **Klucze i ustawienia**, potem **Moje klucze** i **Sprawdź wszystkie**. Przy działającym kluczu pojawi się liczba, na przykład **84 ms**.
2. Przy wszystkich jest napis **Nie działa**? Poproś o nowy klucz albo wybierz [sposób bez klucza](no-key.pl.md).
3. Kliknij **Dlaczego ta strona się nie otwiera?**, wpisz adres i kliknij **Sprawdź przyczynę**. Zobaczysz przyczynę i przycisk, który może pomóc.

<!-- screenshot: ../assets/screenshots/open/keys-checked.png | alt: Lista kluczy po sprawdzeniu, z czasami odpowiedzi i napisem „Nie działa” -->

## Internet całkiem zniknął

Zrób zdjęcie tego fragmentu już teraz: bez internetu go nie otworzysz.

1. Uruchom Proxy Workbench. Jeśli zobaczysz **Przywróć ustawienia**, kliknij ten przycisk. Jeśli go nie ma, kliknij **Rozłącz**.
2. Aplikacja się nie uruchamia? Wyłącz proxy ręcznie.
   - **Windows:** otwórz **Ustawienia → Sieć i Internet → Serwer proxy**. W sekcji **Ręczna konfiguracja serwera proxy** wyłącz **Użyj serwera proxy**. W Windows 11 najpierw kliknij przycisk obok tego napisu, a na koniec **Zapisz**.
   - **Mac:** otwórz **Ustawienia systemowe → Sieć**, wybierz swoje połączenie, a potem **Szczegóły → Proxy**. Wyłącz **Proxy www (HTTP)** i **Bezpieczny proxy www (HTTPS)** i kliknij **OK**.

## Jeśli się nie udało

- **System nie pozwala otworzyć aplikacji.** Zobacz, [jak ją bezpiecznie otworzyć](../download-warnings.md#if-your-system-warns-about-a-download).
- **Za mało proxy.** Zobacz [Znajdź działające darmowe proxy](find-free-proxies.pl.md).
- **Chcesz kogoś zapytać.** Włącz **Tryb zaawansowany**, otwórz **Jak to działa** i kliknij **Zgłoś problem**. Opisz po kolei, co robisz, kliknij **Kopiuj zgłoszenie** i wklej je w [dyskusjach projektu](https://github.com/DavidVoitenko/proxy-workbench/discussions). Potrzebujesz bezpłatnego konta w serwisie GitHub, a sam serwis jest po angielsku. Możesz pisać po angielsku lub po rosyjsku. Każdy może to przeczytać, więc nigdy nie publikuj swoich kluczy, haseł ani adresów serwerów.

Nie udało się? Zapytaj AI albo napisz do [pomocy projektu](https://github.com/DavidVoitenko/proxy-workbench/discussions).
