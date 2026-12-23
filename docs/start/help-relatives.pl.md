---
layout: guide
lang: pl
title: "Udostępnij swój internet bliskiej osobie"
description: "U Ciebie strony otwierają się bez przeszkód. Pozwól bliskiej osobie korzystać z internetu przez Twój komputer."
entrance: open
order: 7
---

# Udostępnij swój internet bliskiej osobie

[English](help-relatives.md)

<!-- {% comment %} The site shows its own note about the version here. -->
> **Potrzebujesz wersji nowszej niż 3.3.3.** Numer Twojej wersji widać na dole strony aplikacji. Jeśli na [liście wydań](https://github.com/DavidVoitenko/proxy-workbench/releases) nie ma nic nowszego, tych przycisków nie ma jeszcze w aplikacji.
<!-- {% endcomment %} -->

U Ciebie strony otwierają się bez przeszkód, a u kogoś bliskiego nie. Ta osoba może korzystać z internetu przez Twój domowy komputer, dopóki jest on włączony. To nic nie kosztuje. Uda się tylko wtedy, gdy Twój dostawca internetu pozwala innym łączyć się z Twoim komputerem: aplikacja sprawdzi to na początku.

> **Wszystko, co Twój gość robi w internecie, będzie wyglądać tak, jakby pochodziło od Ciebie.** Twój dostawca widzi, jakie strony otwiera gość. Udostępniaj internet tylko osobom, którym ufasz, i sprawdź, czy dostawca na to pozwala.

**Potrzebny przycisk: Zacznij udostępniać**

## Co zrobić

1. Na swoim komputerze otwórz Proxy Workbench i wybierz po lewej **Otwarty internet**. Za pierwszym razem kliknij **Otwierać zablokowane strony**. Nie masz jeszcze aplikacji? [Pobierz ją](https://davidvoitenko.github.io/proxy-workbench/download.pl.html) i [bezpiecznie otwórz](../download-warnings.md#if-your-system-warns-about-a-download).
2. Kliknij **Telefon i inne osoby**, a potem **Pomóż bliskiej osobie: udostępnij swój internet**. Zobaczysz ostrzeżenie i trzy liczby: 2000 MB na dobę, 30 dni, jedna osoba. Możesz ich nie zmieniać.
3. Kliknij **Zobacz, co się zmieni**. Aplikacja pokaże, jakie porty otworzy na tym komputerze.
4. Zaznacz **Ufam tym osobom i rozumiem ryzyko**.
5. Kliknij **Zacznij udostępniać**. Jeśli Windows lub macOS zapyta, czy zezwolić na połączenia przychodzące, zgódź się.
6. Kliknij **Kopiuj zaproszenie**. Wyślij je tylko tej osobie i w taki sposób, który na pewno u niej działa, na przykład e-mailem. Nigdy nie wklejaj go na czacie grupowym: każdy, kto je ma, może korzystać z Twojego internetu.

<!-- screenshot: ../assets/screenshots/open/help-sharing.png | alt: Udostępnianie jest włączone, widać przyciski „Kopiuj zaproszenie” i „Przestań udostępniać” -->

## Co robi bliska osoba

1. W sekcji **Otwarty internet** klika **Sposoby bez własnego klucza**, a potem **Zaproszenie od bliskiej osoby**.
2. Wkleja całe zaproszenie, klika **Dodaj**, a potem **Połącz**.

W telefonie zaproszenie to zwykły klucz: zobacz instrukcje dla [Androida](phone-android.pl.md) lub [iPhone’a](phone-iphone.pl.md). Bliska osoba nie ma aplikacji i nie może jej pobrać? [Przekaż ją bez internetu](without-internet.pl.md).

Pilnuj, żeby komputer się nie usypiał. Żeby zakończyć, kliknij **Przestań udostępniać**.

## Jeśli się nie udało

- **„Twój dostawca nie pozwala łączyć się z tym komputerem z zewnątrz”.** Wielu dostawców ukrywa kilka domów za jednym adresem. Wynajmij [własny serwer](own-server.pl.md) i wyślij bliskiej osobie klucz do niego.
- **Działało i przestało.** Prawdopodobnie zmienił się adres Twojego domowego internetu. Kliknij **Kopiuj zaproszenie** obok imienia gościa i wyślij je jeszcze raz.
- **Działa wolno.** Każda strona przechodzi przez Twoje łącze dwa razy, tam i z powrotem.
- **U Ciebie strony też są zablokowane.** Udostępnianie nie pomoże. Jeśli masz działający klucz, [przekaż go](without-internet.pl.md).

Nie udało się? Zapytaj AI albo napisz do [pomocy projektu](https://github.com/DavidVoitenko/proxy-workbench/discussions).
