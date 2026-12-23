# Plan rozwoju

[English](next.md#en) · [Русский](next.md#ru) · [Українська](next.uk.md) · [Deutsch](next.de.md) · [Español](next.es.md) · [Français](next.fr.md) · [Italiano](next.it.md) · [Polski](next.pl.md) · [Português](next.pt.md) · [Türkçe](next.tr.md) · [日本語](next.ja.md) · [简体中文](next.zh-CN.md)

## Co dalej

Cel: **jeden przycisk, który otwiera internet na każdym urządzeniu w domu.** W kolejce:

| Co | Po co | Co się pojawi |
| --- | --- | --- |
| **Rozszerzenie do przeglądarki w sklepach** | Na komputerach, na których nie można niczego zainstalować | Chrome, Firefox i Edge: jeden przycisk i lista stron. Rozszerzenie będzie można zainstalować ze sklepu przeglądarki. |
| **Router** | Konfigurujesz raz i działa w całym domu | Pakiet dla routerów OpenWrt z tym samym przyciskiem, później także dla innych routerów. |
| **Własna aplikacja na iPhone’a i Apple TV** | Nie trzeba szukać innych aplikacji | Najpierw potrzebne jest płatne konto deweloperskie Apple. |
| **Podpisane aplikacje dla Windows i Maca** | Instalacja bez ostrzeżeń systemu | Podpisane instalatory dla Windowsa i Maca oraz WinGet, Microsoft Store i Homebrew. |
| **Google Play i F-Droid** | Instalacja i aktualizacja aplikacji na Androida w jednym kroku | Publikacja Workbench VPN w Google Play i F-Droid. |
| **UDP i rozmowy głosowe przy udostępnianiu VPN z telefonu** | Gry online i rozmowy głosowe przez telefon, bez routera | Obsługa UDP i rozmów głosowych przy udostępnianiu VPN z Androida. Sklep, filmy i pobieranie już korzystają z proxy. |
| **Utrata pakietów w teście dla graczy** | Wykrywanie niestabilnych serwerów przed meczem | Pomiar utraty pakietów UDP i czasu odpowiedzi na Androidzie i komputerze. |
| **VPN tylko dla wybranych programów** | Przeglądarka przez VPN, bank i gry bezpośrednio | Jeden przełącznik na komputerze, tak jak na Androidzie. |
| **Mapa: co działa i gdzie** | Z wyprzedzeniem sprawdzisz, co zadziała u twojego operatora | Dobrowolne zgłoszenia bez adresów i nazwisk oraz zestawienie dla poszczególnych krajów. |
| **Serwer rodzinny** | Jeden serwer dla bliskich, bez konieczności konfiguracji | Zaproszenie przez link, limity i nowy adres, gdy stary zostanie zablokowany. |
| **Niezależna kontrola bezpieczeństwa** | Zaufanie oparte na czymś więcej niż naszych słowach | Zewnętrzny audyt VPN i aplikacji na Androida z publicznym raportem. |
| **Przewodniki po filmach i serwisach wideo** | Dowiedz się, w którym kraju film jest dostępny | Instrukcje krok po kroku dla popularnych serwisów wideo, z testem przed naciśnięciem „Odtwórz”. |
| **Kod QR przed kamerą komputera** | Przenieś serwer z telefonu na komputer bez wpisywania danych | Aplikacja odczyta kod z kamery lub z obrazu. |

To plany, nie obietnice: nie ma terminów, a kolejność może się zmienić. [Zagłosuj, co zrobić najpierw](https://github.com/DavidVoitenko/proxy-workbench/discussions/categories/ideas) · [Zaproponuj coś własnego](https://github.com/DavidVoitenko/proxy-workbench/issues/new/choose) · [Podejmij się małego zadania](https://github.com/DavidVoitenko/proxy-workbench/labels/good%20first%20issue)

## Dostępne już w 4.1.0

VPN jednym przyciskiem na komputerze i Androidzie (w tym na Android TV z pilotem), tryb dyskretny i podwójna ochrona, bezpłatne proxy na komputerze i telefonie, iPhone przez komputer, konsola, telewizor i router przez komputer. Telefon udostępnia VPN przez kod QR, sam go włącza w nieznanej sieci Wi-Fi, może ukryć się za inną ikoną i blokadą, przenosi się na nowy telefon za pomocą jednego kodu i po około trzech sekundach przełącza na inny serwer, gdy poprzedni przestaje odpowiadać. Serwer dobierany jest do zadania: filmów, rozmów, gier lub AI. GitHub co trzy godziny sprawdza listę serwerów i bezpłatnych proxy. [Wszystko, co potrafi aplikacja](../../README.md#everything)

Pełna lista funkcji i ich stan są na [interaktywnej mapie](https://davidvoitenko.github.io/proxy-workbench/roadmap.html), po rosyjsku.
