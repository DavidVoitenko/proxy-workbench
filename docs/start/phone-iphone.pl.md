---
layout: guide
lang: pl
title: "Połącz iPhone’a"
description: "Przenieś klucz z komputera na iPhone’a: wystarczy zeskanować jeden kod."
entrance: open
order: 6
---

# Połącz iPhone’a

[English](phone-iphone.md)

<!-- {% comment %} The site shows its own note about the version here. -->
> **Potrzebujesz wersji nowszej niż 3.3.3.** Numer Twojej wersji widać na dole strony aplikacji. Jeśli na [liście wydań](https://github.com/DavidVoitenko/proxy-workbench/releases) nie ma nic nowszego, tych przycisków nie ma jeszcze w aplikacji.
<!-- {% endcomment %} -->

**Bez [klucza](i-have-a-key.pl.md) nie da się połączyć iPhone’a.** Proxy Workbench nie ma własnej aplikacji na iPhone’a. Komputer pokazuje kod, a odczytuje go aplikacja z App Store. Potem telefon działa już bez komputera.

**Potrzebny przycisk: Pokaż kod QR**

## Co zrobić

1. Na iPhonie zainstaluj jedną z aplikacji z [listy poniżej](#którą-aplikację-zainstalować). Porównaj nazwę dewelopera: zdarzają się aplikacje łudząco podobne.
2. Na komputerze otwórz Proxy Workbench. Wybierz **Otwarty internet**, potem **Telefon i inne osoby** i **Połącz telefon**.
3. W polu **Aplikacja na telefonie** wybierz tę samą aplikację z listy dla iPhone’a. W polu **Klucz** wybierz swój klucz.
4. Kliknij **Pokaż kod QR**. Pojawi się czarno-biały kwadrat.
5. Na telefonie otwórz tę aplikację, dotknij plusa i wybierz skanowanie kodu. Skieruj aparat na kwadrat.
6. Włącz połączenie w tej aplikacji. iPhone zapyta, czy może ona dodać konfigurację VPN. Zezwól na to.
7. Otwórz stronę, która wcześniej się nie otwierała.

<!-- screenshot: ../assets/screenshots/open/phone-qr.png | alt: Komputer pokazuje kod QR z kluczem dla telefonu -->

## Którą aplikację zainstalować

- **Hiddify Proxy & VPN**, deweloper Holistic Resilience. Bezpłatna, skanuje kod.
- **Happ - Proxy Utility**, deweloper Flyfrog LLC. Bezpłatna, skanuje kod.
- **Streisand**, deweloper ARCADIA ODYSSEY INC. Bezpłatna, skanuje kod.
- **Shadowrocket**, deweloper Shadow Launch Technology Limited. $2.99, skanuje kod. Jest też w rosyjskim App Store.
- **Karing**, deweloper Supernova Nebula LLC. Bezpłatna, klucz trzeba wkleić. Jest też w rosyjskim App Store.

Tak było w amerykańskim i rosyjskim App Store 22 grudnia 2026 roku. Cena jest z amerykańskiego.

> Ten kod to Twój klucz. Nie pokazuj go obcym i nigdzie nie publikuj jego zdjęcia. Te aplikacje tworzą inni ludzie i nasz projekt nie ma nad nimi kontroli.

## Jeśli się nie udało

- **Nie ma kodu.** Dla aplikacji Karing komputer go nie pokazuje. Wyślij klucz do siebie, na przykład e-mailem, i skopiuj go na iPhonie. W Karing otwórz ustawienia, dodaj konfigurację, wklej klucz, wróć i połącz się.
- **Nie masz komputera.** Skopiuj klucz na iPhonie i w ten sam sposób wklej go do jednej z tych aplikacji.
- **W App Store nie ma tej aplikacji.** Wybierz inną z listy.
- **Bezpłatna aplikacja od razu chce pieniędzy.** To prawdopodobnie nie ta. Porównaj nazwę dewelopera.
- **„Klucze, których ta aplikacja nie obsługuje”.** Wybierz inną aplikację lub inny klucz.
- **Telefon się łączy, ale strony się nie otwierają.** Spróbuj innego klucza. Jeśli otwierają się tylko strony banków i urzędów, przeczytaj [Otwierają się tylko dozwolone strony](allowed-sites-only.pl.md).

Nie udało się? Zapytaj AI albo napisz do [pomocy projektu](https://github.com/DavidVoitenko/proxy-workbench/discussions).
