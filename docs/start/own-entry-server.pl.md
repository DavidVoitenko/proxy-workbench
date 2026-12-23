---
layout: guide
lang: pl
title: "Własny serwer wejściowy dla sieci z listą dozwolonych stron"
description: "Sprawdź adres, zanim zapłacisz więcej, a potem połącz dwa serwery w jedno wyjście."
entrance: open
order: 10
---

# Własny serwer wejściowy dla sieci z listą dozwolonych stron

[English](own-entry-server.md)

<!-- {% comment %} The site shows its own note about the version here. -->
> **Potrzebujesz wersji nowszej niż 3.3.3.** Numer Twojej wersji widać na dole strony aplikacji. Jeśli na [liście wydań](https://github.com/DavidVoitenko/proxy-workbench/releases) nie ma nic nowszego, tych przycisków nie ma jeszcze w aplikacji.
<!-- {% endcomment %} -->

Najpierw przeczytaj [Otwierają się tylko dozwolone strony](allowed-sites-only.pl.md): dowiesz się, ile to kosztuje, kto będzie wiedzieć, kim jesteś, i dlaczego nikt nie może zagwarantować wyniku.

Potrzebujesz [klucza do serwera za granicą](own-server.pl.md) i pieniędzy na drugi serwer, w kraju. Zanim pójdziesz dalej, aplikacja sprawdzi, czy sieć przepuszcza jego adres.

**Potrzebny przycisk: Sprawdź z tego komputera**

## Co zrobić

Wybierz **Otwarty internet**, potem **Dlaczego ta strona się nie otwiera?** i **Otwierają się tu tylko niektóre strony**. Aplikacja przeprowadzi Cię przez siedem kroków.

1. **Sprawdź sieć.** Wyłącz każdy VPN i połącz komputer z [hotspotem w telefonie](allowed-sites-only.pl.md#co-sprawdzić-najpierw). Kliknij **Sprawdź z tego komputera**.
2. **Serwer za granicą.** Wybierz klucz do swojego serwera za granicą i kliknij **Dalej**.
3. **Na czyje nazwisko jest serwer.** Przeczytaj ostrzeżenie. Idź dalej tylko wtedy, gdy się na to godzisz: zaznacz **Rozumiem, że dostawca wie, kim jestem** i kliknij **Dalej**.
4. **Wynajmij serwer w kraju.** Zamów najtańszy, z opłatą za godziny. Aplikacja pokaże wiersz, który zaczyna się od `ssh-ed25519`: wklej go tam, gdzie przy zamówieniu pytają o klucz SSH. Wpisz w aplikacji adres nowego serwera i zapłaconą kwotę, a potem kliknij **Dalej**.
5. **Sprawdź jego adres.** Znowu połącz się przez hotspot w telefonie i kliknij **Sprawdź z tego komputera**. To sprawdzenie decyduje o wszystkim.
   - **Adres się otwiera.** Przejdź do kroku 6.
   - **Adres się nie otwiera.** Najpierw zamów nowy adres, a dopiero potem usuń stary serwer. Inaczej możesz znowu dostać ten sam. Następnie wpisz nowy adres i kliknij **Weź inny adres**.
6. **Skonfiguruj serwer.** Połącz komputer ze zwykłym internetem i kliknij **Zacznij konfigurację**. Porównaj odcisk z tym na stronie firmy hostingowej. Zgadza się? Kliknij **Są takie same**, przeczytaj listę zmian i kliknij **Skonfiguruj serwer**.
7. **Sprawdź oba serwery razem.** Wróć do hotspotu i kliknij **Sprawdź z tego komputera**. Gdy zobaczysz **Wszystko działa**, kliknij **Połącz**.

<!-- screenshot: ../assets/screenshots/open/entry-check.png | alt: Aplikacja pokazuje, czy sieć przepuszcza adres serwera wejściowego -->

Aplikacja sumuje Twoje opłaty, więc widzisz, ile Cię to już kosztowało.

## Jeśli się nie udało

- **Trzy adresy z rzędu nie przeszły.** Wybierz **Inny dostawca** albo na tym zakończ. Kolejne próby w tym samym miejscu rzadko pomagają.
- **Nie możesz sprawdzić z tego komputera.** Przycisk **Poproś kogoś na miejscu** tworzy link. Ta osoba otwiera go w swojej aplikacji i odsyła Ci odpowiedź.
- **Działało i przestało.** Otwórz to samo miejsce i sprawdź jeszcze raz. Aplikacja powie, który z dwóch serwerów nie odpowiada.
- **Rezygnujesz.** Usuń oba serwery na stronach firm hostingowych, inaczej nadal będziesz płacić.

Nie udało się? Zapytaj AI albo napisz do [pomocy projektu](https://github.com/DavidVoitenko/proxy-workbench/discussions).
