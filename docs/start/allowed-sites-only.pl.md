---
layout: guide
lang: pl
title: "Otwierają się tylko dozwolone strony"
description: "Sprawdź, czy Twoja sieć wpuszcza tylko na niektóre strony i co możesz jeszcze zrobić."
entrance: open
order: 10
---

# Otwierają się tylko dozwolone strony

[English](allowed-sites-only.md)

W niektórych sieciach otwierają się tylko strony z zatwierdzonej listy, na przykład banki, strony urzędów i kilku dużych firm z Twojego kraju. Pozostałe strony się nie ładują. Zwykłe serwery również nie odpowiadają. Najczęściej zdarza się to w sieciach komórkowych.

**Nikt nie może obiecać, że uda się ominąć takie ograniczenie. Aplikacja również tego nie zagwarantuje.** Zależy to od operatora i regionu, a sytuacja może zmienić się w ciągu jednego dnia.

Gdy poza kilkoma stronami wszystko jest zablokowane, nikt nie wydostanie się z tej sieci.

**Potrzebny przycisk: Sprawdź, czy otwierają się tu tylko dozwolone strony**

## Na telefonie z Androidem

Nasza aplikacja [Workbench VPN](phone-android.pl.md) sprawdza sieć bezpośrednio w telefonie. Nie potrzebujesz komputera.

1. Wyłącz Wi-Fi i każdy VPN: telefon będzie teraz korzystać z internetu komórkowego.
2. Otwórz aplikację i naciśnij **Więcej**, potem **Sieci z ograniczeniami**.
3. Naciśnij **Sprawdź**.
4. Przeczytaj odpowiedź. Jest też widoczna na stronie głównej.
   - **„Zwykła sieć”.** Naciśnij **Początek** i **Połącz**: wystarczy jeden przycisk.
   - **„Otwierają się tylko dozwolone strony”.** Przejdź do kroku 5.
   - **Brak jasnej odpowiedzi.** Na razie aplikacja zna listę dozwolonych stron dla trzech krajów. W pozostałych krajach sprawdź to samodzielnie: jeśli otwiera się strona banku, ale `wikipedia.org` i `github.com` nie, przejdź do kroku 5.
5. Połącz się z inną siecią, na przykład z domowym Wi-Fi, i naciśnij **Połącz**.
6. Nie masz innej sieci? Naciśnij tutaj **Połącz**. Aplikacja spróbuje użyć wcześniej zapisanych serwerów.

**Przygotuj zawczasu.** Na tej samej stronie widać, ile serwerów jest w zapasie i kiedy go odświeżono. Przycisk **Przygotuj** pobiera go od razu. Zrób to w zwykłej sieci. Aplikacja odświeża zapas także sama: raz zezwól na darmowe serwery przyciskiem **Rozumiem, połącz**, a potem od czasu do czasu otwieraj aplikację przez Wi-Fi. Raz dziennie odświeża zapas do 100 działających serwerów, jeśli są listy dla takiej sieci.

## Na komputerze

1. W telefonie wyłącz Wi-Fi i każdy VPN, a potem włącz hotspot (na iPhonie **Hotspot osobisty**). Połącz z nim komputer: będzie teraz korzystać z internetu komórkowego.
2. Otwórz Proxy Workbench i wybierz po lewej **Internet**. Nie masz jeszcze aplikacji? [Pobierz ją](https://davidvoitenko.github.io/proxy-workbench/download.pl.html) i [bezpiecznie otwórz](../program/download-warnings.md#if-your-system-warns-about-a-download).
3. Naciśnij **Wszystkie sposoby i ustawienia**, potem **Sprawdź, dlaczego strona się nie otwiera**.
4. Naciśnij **Sprawdź, czy otwierają się tu tylko dozwolone strony** i przeczytaj odpowiedź.
   - **„Ta sieć nie ma listy dozwolonych stron”.** Wystarczy [jedno naciśnięcie](connect.pl.md).
   - **„W tej sieci otwierają się teraz tylko strony z listy dozwolonych”.** Przejdź do kroku 5.
   - **Brak jasnej odpowiedzi.** Na razie aplikacja zna listę dozwolonych stron dla trzech krajów. W pozostałych krajach sprawdź to samodzielnie: jeśli otwiera się strona banku, ale `wikipedia.org` i `github.com` nie, przejdź do kroku 5.
5. Połącz się z inną siecią, na przykład z domowym Wi-Fi, i naciśnij **Połącz**. W domowym internecie często nie ma takiej listy.
6. Nie masz innej sieci? Naciśnij **Połącz** tutaj. Aplikacja spróbuje użyć serwerów zapisanych wcześniej.

<img src="../assets/screenshots/open/allowed-check.webp" alt="Wynik sprawdzania, czy sieć ma listę dozwolonych stron" width="440">

Nie masz komputera pod ręką i używasz iPhone’a? Jeśli w telefonie otwiera się strona Twojego banku, ale `wikipedia.org` i `github.com` nie, prawdopodobnie działa taka lista.

## Przygotuj się, póki internet działa

W takiej sieci nie da się już nic pobrać, dlatego aplikacja na komputerze zapisuje serwery wcześniej.

1. Naciśnij raz **Połącz** i zezwól na użycie darmowych serwerów przyciskiem **Rozumiem, połącz**.
2. Od czasu do czasu uruchamiaj aplikację. Raz dziennie odświeża ona zapas, do 200 działających serwerów, i przechowuje go na Twoim komputerze.
3. Przekaż zapas komuś bliskiemu: [przekaż aplikację bez internetu](without-internet.pl.md).

Gdy sieć działa, nie wiadomo, które serwery połączą się po wprowadzeniu ograniczeń. Niektóre mogą działać, a czasem nie zadziała żaden.

## Ostatnia możliwość: własny serwer wejściowy

Wynajmujesz dwa serwery: jeden za granicą, drugi w kraju. To kosztuje, a każdy adres, który nie zadziała, również kosztuje. Firma hostingowa w kraju wie, kto wynajmuje serwer, i może mieć obowiązek przekazać tę informację władzom. Zasady różnią się w zależności od kraju, więc najpierw sprawdź, jakie obowiązują u Ciebie. [Jak to działa](own-entry-server.pl.md)

## Jeśli się nie udało

- **Sprawdzenie nie daje jasnej odpowiedzi.** W większości krajów to na razie normalne: sprawdź to samodzielnie, jak opisano wyżej. W przeciwnym razie poczekaj kilka minut i spróbuj ponownie. Ograniczenia mogą się pojawiać i znikać.
- **Wczoraj działało.** Lista się zmienia. Jeszcze raz spróbuj połączyć się z inną siecią.
- **Chcesz tylko zadzwonić lub napisać.** Do zwykłych rozmów telefonicznych i SMS-ów internet nie jest potrzebny.

Nie udało się? Zapytaj AI albo napisz do [pomocy projektu](https://github.com/DavidVoitenko/proxy-workbench/discussions).
