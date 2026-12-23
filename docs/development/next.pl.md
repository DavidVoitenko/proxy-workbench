# Plany rozwoju

[English](next.md#en) · [Русский](next.md#ru) · [Українська](next.uk.md) · [Deutsch](next.de.md) · [Español](next.es.md) · [Français](next.fr.md) · [Italiano](next.it.md) · [Polski](next.pl.md) · [Português](next.pt.md) · [Türkçe](next.tr.md) · [日本語](next.ja.md) · [简体中文](next.zh-CN.md)

## Co dalej

Cel: **jeden przycisk, który otwiera internet na każdym urządzeniu w domu.** Komputery i telefony z Androidem już mamy. W następnej kolejności:

| Co | Po co | Od czego zaczniemy |
| --- | --- | --- |
| **Telefon na równi z komputerem** | Wystarczy telefon, bez komputera | Wyszukiwanie darmowych proxy, strony, które muszą się otwierać, Telegram bez serwera i telefony z procesorem 32-bitowym. |
| **Telewizor** | Oglądanie filmów i korzystanie z aplikacji niedostępnych w Twoim kraju | Workbench VPN na Android TV i Google TV, obsługiwany pilotem. Inne telewizory przez router lub komputer. |
| **PlayStation, Xbox, Nintendo Switch** | Na konsoli nie da się zainstalować VPN | Komputer lub telefon udostępni konsoli już zabezpieczoną sieć. Osobno sprawdzimy gry: opóźnienie, czat głosowy i typ NAT. |
| **Router** | Konfigurujesz raz i działa w całym domu | Pakiet dla OpenWrt z tym samym przyciskiem, później dla innych routerów. |
| **Nasza aplikacja na iPhone’a i Apple TV** | Nie trzeba szukać aplikacji innych firm | Potrzebne będzie płatne konto deweloperskie Apple. |
| **Rozszerzenie do przeglądarki** | Na komputerach, na których nie można instalować programów | Chrome, Firefox i Edge, jeden przycisk oraz lista stron. |
| **Tryb do gier** | Mniejsze opóźnienie i działający czat głosowy | Wybór serwera według opóźnień i utraty pakietów, obsługa UDP, sprawdzenie przed uruchomieniem gry. |
| **Sprawdzana co godzinę lista** | Pierwszy działający proxy w kilka sekund | Serwer projektu sprawdza otwarte listy i przekazuje aplikacji podpisany wynik. Nie przechodzi przez niego ruch innych osób. |
| **Mapa: co działa i gdzie** | Z góry wiedzieć, który sposób zadziała u Twojego operatora | Dobrowolne raporty bez adresów i nazwisk oraz podsumowanie dla każdego kraju. |
| **Serwer dla rodziny** | Jeden serwer dla bliskich, bez konfiguracji po ich stronie | Zaproszenie przez link, limity i nowy adres, gdy stary zostanie zablokowany. |
| **Sklepy z aplikacjami** | Instalacja jednym krokiem | F-Droid, Google Play, Microsoft Store, Homebrew. |
| **Niezależny audyt bezpieczeństwa** | Zaufanie oparte na czymś więcej niż naszych słowach | Zewnętrzny audyt VPN i aplikacji na Androida z publicznym raportem. |

To plany, nie obietnice: nie ma terminów, a kolejność może się zmienić. [Zaproponuj coś lub podejmij się zadania](https://github.com/DavidVoitenko/proxy-workbench/issues).

## Co kończymy teraz

[Interaktywna lista zadań po rosyjsku](https://davidvoitenko.github.io/proxy-workbench/roadmap.html) · [Do sprawdzenia](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=review) · [W trakcie](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=partial) · [VPN](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=tunnel)

| Obszar | Co jeszcze trzeba zrobić |
| --- | --- |
| Otwarty internet | Sprawdzić omijanie blokad i asystenta do sieci z listą dozwolonych stron tam, gdzie blokady są rzeczywiste, oraz zebrać raporty od operatorów. |
| Telefony i modemy | Przetestować aplikację na Androida, przekazywanie kluczy na iPhone’a i zmianę adresu modemu na prawdziwych urządzeniach. |
| Windows, Mac i Linux | Przetestować proxy systemowe, szyfrowany DNS i tunel systemowy na różnych komputerach, także po uśpieniu i zmianie sieci. |
| Instalacja i aktualizacje | Podpisać aplikacje na Windows i Maca oraz opublikować pakiety w WinGet i PyPI. |
| Prywatne proxy i chmury | Sprawdzić zmianę adresu i szacowanie kosztów na prawdziwych kontach u dostawców. |
| Kod | Rozmieścić moduły w folderach bez zmiany ich działania. |

Nie ustalono jeszcze terminów wydań. Niektóre funkcje można już wypróbować na wybranych systemach. Warunki i wyniki testów opisano w [szczegółowej liście zadań po rosyjsku](implementation.ru.md), gdzie osobno wymieniono odłożone zadania i ograniczenia produktu.
