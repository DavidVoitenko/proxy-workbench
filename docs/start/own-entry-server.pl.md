---
layout: guide
lang: pl
title: "Własny serwer wejściowy w sieci z dozwolonymi stronami"
description: "Sprawdź adres, zanim zapłacisz za resztę, a potem połącz dwa serwery w jedną drogę do internetu."
entrance: expert
order: 32
---

# Własny serwer wejściowy w sieci z dozwolonymi stronami

[English](own-entry-server.md)

Najpierw przeczytaj [Otwierają się tylko dozwolone strony](allowed-sites-only.pl.md): dowiesz się, ile to kosztuje, kto będzie wiedzieć, kim jesteś i dlaczego nikt nie może zagwarantować rezultatu.

Na razie aplikacja zna dozwolone strony tylko w jednym kraju i ta metoda ich wymaga. W innych krajach pierwszy test nie daje jasnej odpowiedzi.

Potrzebujesz [własnego serwera za granicą](own-server.pl.md) i pieniędzy na drugi serwer w kraju, czyli serwer wejściowy. Zanim przejdziesz dalej, aplikacja sprawdzi, czy sieć przepuszcza jego adres.

**Potrzebny przycisk: Sprawdź z tego komputera**

## Co zrobić

Otwórz Proxy Workbench i po lewej wybierz **Internet**. Nie masz jeszcze aplikacji? [Pobierz ją](https://proxyworkbench.com/download.pl.html) i [otwórz ją bezpiecznie](../program/download-warnings.md#if-your-system-warns-about-a-download). Naciśnij **Wszystkie sposoby i ustawienia → Sprawdź, dlaczego strona się nie otwiera**, a potem **Otwierają się tu tylko niektóre strony**. Aplikacja przeprowadzi Cię przez siedem kroków.

1. **Sprawdź sieć.** Wyłącz wszystkie VPN-y i połącz komputer z [hotspotem telefonu](allowed-sites-only.pl.md#na-komputerze). Naciśnij **Sprawdź z tego komputera**.
2. **Serwer za granicą.** Wybierz swój serwer za granicą i naciśnij **Dalej**.
3. **Na czyje nazwisko jest serwer.** Przeczytaj ostrzeżenie. Idź dalej tylko wtedy, gdy się na to zgadzasz: zaznacz **Rozumiem, że dostawca wie, kim jestem** i naciśnij **Dalej**.
4. **Wynajmij serwer w kraju.** Zamów najtańszy, z płatnością za godzinę. Aplikacja pokaże wiersz zaczynający się od `ssh-ed25519`: wklej go w polu na klucz SSH podczas zamawiania. Wpisz adres nowego serwera i naciśnij **Dalej**.
5. **Sprawdź jego adres.** Ponownie połącz się z hotspotem telefonu i naciśnij **Sprawdź z tego komputera**. Ten test przesądzi o wyniku.
   - **Adres się otwiera.** Przejdź do kroku 6.
   - **Nie otwiera się.** Najpierw zamów nowy adres, a dopiero potem usuń stary serwer. W przeciwnym razie możesz znowu dostać ten sam adres. Wpisz nowy adres i naciśnij **Weź inny adres**.
6. **Skonfiguruj serwer.** Połącz komputer ze zwykłym internetem i naciśnij **Zacznij konfigurację**. Porównaj odcisk z tym na stronie firmy hostingowej. Są takie same? Naciśnij **Są takie same**, przeczytaj listę zmian i naciśnij **Skonfiguruj serwer**.
7. **Sprawdź oba serwery razem.** Wróć do hotspotu telefonu i naciśnij **Sprawdź z tego komputera**. Gdy zobaczysz **Wszystko działa**, naciśnij **Połącz**.

<!-- screenshot: ../assets/screenshots/open/entry-check.png | alt: Aplikacja pokazuje, czy sieć przepuszcza adres serwera wejściowego -->

**Ważna informacja.** Z góry zdecyduj, ile możesz stracić. Aplikacja sumuje Twoje wydatki, więc widzisz, ile już zapłaciłeś.

## Jeśli się nie udało

- **Trzy adresy z rzędu nie przeszły testu.** Naciśnij **Inny dostawca** albo zakończ tutaj. Kolejne próby w tym samym miejscu rzadko pomagają.
- **Nie możesz sprawdzić z tego komputera.** Przycisk **Poproś kogoś na miejscu** utworzy link. Ta osoba otworzy go w swojej kopii aplikacji i prześle Ci odpowiedź.
- **Działało, ale przestało.** Otwórz tę samą sekcję i sprawdź ponownie. Aplikacja powie, który z dwóch serwerów nie odpowiada.
- **Rezygnujesz.** Usuń oba serwery na stronach firm hostingowych, bo inaczej nadal będziesz płacić.

Coś nie działa? Zapytaj AI albo napisz do projektu na [Telegramie](https://t.me/david1799) lub [GitHubie](https://github.com/DavidVoitenko/proxy-workbench/discussions).
