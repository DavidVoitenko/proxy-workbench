---
layout: guide
lang: pl
title: "Darmowy VPN na iPhone’a bez komputera"
description: "Dodaj naszą otwartą listę serwerów do darmowej aplikacji z App Store jednym dotknięciem, aby otwierać zablokowane strony na iPhonie lub iPadzie."
entrance: open
order: 14
---

# Darmowy VPN na iPhone’a bez komputera

[English](iphone-without-computer.md)

Nie mamy własnej aplikacji w App Store. Zainstaluj bezpłatną aplikację sing-box i dodaj nasz profil albo użyj wbudowanej funkcji VPN. Publiczne serwery prowadzą inne osoby. Nie odpowiadamy za nie.

[sing-box · Profil z dodatkowymi opcjami](iphone-auto-switch.pl.md) · [Bez aplikacji i App Store](iphone-built-in-vpn.pl.md) · [Dodaj Proxy Workbench do ekranu początkowego](iphone-home-screen.pl.md)

## sing-box

Otwórz w Safari [stronę VPN na iPhone’a](https://proxyworkbench.com/iphone.pl.html).

1. Stuknij **Zainstaluj sing-box z App Store**. Jeśli masz już aplikację, przejdź do następnego kroku.
2. Zostaw **Wszystkie kraje** lub stuknij **Wybierz kraj**. Stuknij **Dodaj do sing-box**, potem **Otwórz** i potwierdź import. W sing-box stuknij **Import**, a potem **Create**.
3. Za pierwszym razem stuknij w sing-box **Install Network Extension**, potem **Pozwól** i wpisz kod iPhone’a. Wybierz nowy profil i stuknij ▶︎. Na stronie konfiguracji stuknij **Sprawdź VPN**.

Aby zakończyć, wyłącz VPN w sing-box. Jeśli połączy się ponownie, wyłącz opcję Łącz na żądanie w ustawieniach VPN.

[Twój iPhone: jeden dopasowany sposób](iphone.pl.md) · [VPN na tablet: Android i iPad](tablet.pl.md)

Te serwery prowadzą nieznajomi, którzy widzą, jakie strony otwierasz. Nie wpisuj przez nie haseł ani nie otwieraj banku.

## Konfiguracja przez Hiddify

1. Zainstaluj **Hiddify Proxy & VPN** z [App Store](https://apps.apple.com/app/id6596777532), deweloper Holistic Resilience. Aplikacja jest darmowa i wymaga systemu iOS lub iPadOS 15.5 albo nowszego.
2. Otwórz Hiddify. Przy pierwszym uruchomieniu wybierz w sekcji **Region** kraj, w którym teraz jesteś, albo **Other**, jeśli go tam nie ma, i naciśnij **Start**.
3. Na iPhonie otwórz [stronę serwerów](https://proxyworkbench.com/servers.pl.html) i przewiń w dół do tabeli **Kraje**. Naciśnij **Hiddify** w wierszu dowolnego kraju oprócz własnego i zezwól na otwarcie aplikacji.
4. Hiddify zapyta **Add profile?** Naciśnij **OK** i poczekaj, aż lista zostanie dodana.
5. Naciśnij duży okrągły przycisk **Tap to connect**. Hiddify sam wybierze najszybszy serwer.
6. iPhone zapyta o konfigurację VPN: naciśnij **Zezwól**, a potem wpisz kod iPhone’a. Robisz to tylko raz.
7. Poczekaj na status **Connected** i otwórz stronę, która wcześniej się nie otwierała.

Aby wyłączyć VPN, naciśnij ten sam duży przycisk. Darmowe serwery nie działają długo. Jeśli strony przestaną się otwierać, naciśnij przycisk z dwiema strzałkami na karcie profilu, a Hiddify pobierze świeżą listę.

## Jeśli Hiddify nie ma w Twoim App Store

Dostępność aplikacji zależy od kraju Twojego konta Apple. Jeśli nie ma Hiddify, użyj aplikacji **Karing** (deweloper Supernova Nebula LLC, darmowa, iOS lub iPadOS 15.0 albo nowszy).

1. Zainstaluj [Karing](https://apps.apple.com/app/id6472431552) z App Store. Potem otwórz [stronę serwerów](https://proxyworkbench.com/servers.pl.html) i naciśnij **Kopiuj link** w wierszu wybranego kraju.
2. Otwórz Karing i naciśnij **Zaakceptuj i kontynuuj** (Accept & Continue). Wybierz swój język i naciśnij **Dalej** (Next) w prawym górnym rogu. W sekcji **Kraj lub region** (Country Or Region) wybierz kraj, w którym teraz jesteś. Potem naciśnij **Dalej**, a na ostatnim ekranie **Gotowe** (Done), nie zmieniając nic więcej. Menu dodawania listy otworzy się samo.
3. Naciśnij **Importuj ze schowka** (Import From Clipboard) i zezwól na wklejanie, jeśli iPhone zapyta.
4. Na ekranie **Dodaj link do profilu** (Add Profile Link) adres jest już wpisany. Jeśli pole **Uwaga** (Remark) jest puste, wpisz tam dowolną nazwę. Naciśnij przycisk ze znakiem ✓ w prawym górnym rogu, poczekaj na komunikat **Dodano pomyślnie** (Added successfully) i naciśnij **Ok**.
5. Naciśnij strzałkę w lewym górnym rogu, aby przejść do ekranu głównego, a potem okrągły przycisk z czerwoną tarczą na dole. iPhone zapyta o konfigurację VPN: naciśnij **Zezwól** i wpisz kod iPhone’a.
6. Gdy tarcza zmieni kolor na zielony, otwórz stronę, która wcześniej się nie otwierała.

Aby wyłączyć VPN, naciśnij tę samą tarczę. Karing sam aktualizuje listę co 12 godzin.

## Jeśli się nie udało

- **Link Hiddify na stronie serwerów nic nie otwiera.** Naciśnij **Kopiuj link** w tym samym wierszu. Potem w Hiddify naciśnij **+** w prawym górnym rogu i **Clipboard**. Jeśli iPhone zapyta, czy zezwolić na wklejanie, zezwól.
- **Aplikacja informuje, że nie udało się dodać profilu.** Obok przycisku **Kopiuj link** na stronie serwerów jest link **lustro** z tą samą listą pod innym adresem. Przytrzymaj na nim palec, skopiuj link i dodaj go do aplikacji zamiast głównego.
- **Cały czas się łączy albo wcześniej działało i przestało.** Darmowe serwery na Twojej liście mogły przestać działać, więc pobierz świeżą listę. W Hiddify naciśnij przycisk z dwiema strzałkami na karcie profilu. W aplikacji Karing otwórz **Moje profile** (My Profiles) i naciśnij chmurkę ze strzałką. Bez zmian? Skopiuj link innego kraju i dodaj go w ten sam sposób. W aplikacji Karing wpisz dla niego inną nazwę w polu **Uwaga**.
- **Połączono, ale strona się nie otwiera.** Wybierz inny serwer samodzielnie. W Hiddify naciśnij kartę serwera pod dużym przyciskiem. W aplikacji Karing naciśnij wiersz z serwerem na samym dole.
- **W Twoim App Store nie ma ani Hiddify, ani Karing.** Dostępność zależy od kraju Twojego konta Apple. Jeśli masz dostęp do komputera, wypróbuj [trzy sposoby z komputerem](phone-iphone.pl.md), w tym sposób zupełnie bez aplikacji.
- **Aplikacja prosi o pieniądze.** Zarówno Hiddify Proxy & VPN, jak i Karing są darmowe. Sprawdź nazwę dewelopera w App Store (Holistic Resilience dla Hiddify, Supernova Nebula LLC dla Karing): istnieją podobnie wyglądające podróbki.

Zobacz też: [profil VPN z automatycznym przełączaniem](iphone-auto-switch.pl.md) · [tabelę pięciu darmowych aplikacji](iphone-apps.pl.md) · [instrukcję dla starszego iPhone’a](iphone-old.pl.md) · [pomoc po aktualizacji iOS](iphone-after-update.pl.md).

Coś nie działa? Zapytaj AI albo napisz do projektu na [Telegramie](https://t.me/david1799) lub [GitHubie](https://github.com/DavidVoitenko/proxy-workbench/discussions).
