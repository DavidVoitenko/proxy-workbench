---
layout: guide
lang: pl
title: "VPN na iPhonie, który sam zmienia serwer"
description: "Wystarczy raz dodać profil do darmowej aplikacji. Od tej pory sama aktualizuje listę i przełącza się na działający serwer."
entrance: open
order: 14.05
---

# VPN na iPhonie, który sam zmienia serwer

[English](iphone-auto-switch.md)

Darmowy serwer może w każdej chwili przestać odpowiadać. Dodaj nasz profil, a aplikacja będzie miała do wyboru nawet 48 sprawdzonych serwerów. Sprawdza je i przełącza się na działający. Profil aktualizuje się sam.

## Z komputera

Otwórz **Telefon i inne urządzenia → iPhone i Apple TV → VPN z automatyczną zmianą serwera**. Zainstaluj bezpłatną aplikację sing-box w wersji na iPhone’a lub iPada. Otwórz ją i za pierwszym razem stuknij **Install Network Extension**. Następnie wybierz **Nowy profil → Zeskanuj kod QR**. [Zeskanuj kod na iPhonie lub iPadzie](phone-iphone.pl.md), zapisz profil i opcjonalnie [przenieś go na Apple TV](apple-tv.pl.md). Na Macu naciśnij **Kopiuj link** i wklej go do profilu typu Remote. Po konfiguracji komputer można wyłączyć.

## Jak to zrobić

Otwórz w Safari [stronę VPN na iPhone’a](https://proxyworkbench.com/iphone.pl.html).

1. Stuknij **Zainstaluj sing-box z App Store**. Jeśli masz już aplikację, przejdź do następnego kroku.
2. Zostaw **Wszystkie kraje** lub stuknij **Wybierz kraj**. Stuknij **Dodaj do sing-box**, potem **Otwórz** i potwierdź import. W sing-box stuknij **Import**, a potem **Create**.
3. Za pierwszym razem stuknij w sing-box **Install Network Extension**, potem **Pozwól** i wpisz kod iPhone’a. Wybierz nowy profil i stuknij ▶︎. Na stronie konfiguracji stuknij **Sprawdź VPN**.

Chcesz wybierać kraj dla poszczególnych stron lub blokować reklamy? W kroku 2 zostaw **Wszystkie kraje** i zaznacz **Profil z dodatkowymi opcjami**. Domyślnie ta opcja jest wyłączona. Strona sprawdzi listę na GitHubie. Jeśli nie znajdzie profilu, pozostanie wybrany zwykły profil. Odznacz pole, aby wrócić do zwykłego profilu.

Możesz też wybrać Karing, Hiddify lub Clash Mi. Na przycisku pojawi się nazwa aplikacji. Profil z dodatkowymi opcjami jest dostępny w sing-box i Clash Mi.

## Jak zmieniać ustawienia w jednym profilu

W sing-box 1.14 otwórz **Groups**, a w Clash Mi grupy proxy. Zwykły profil pod starym adresem pozostaje bez zmian. Po wybraniu profilu z dodatkowymi opcjami aplikacja sprawdza więcej serwerów i przez VPN pobiera z GitHuba listę adresów reklamowych. Jeśli lista jest niedostępna, pierwsze uruchomienie może się nie udać.

- **Kraj**. Domyślna opcja to **Najszybszy**. Każda flaga oznacza co najmniej dwa serwery w danym kraju. Aplikacja wybiera jeden z nich. Nazwy krajów są teraz w języku profilu. Jeśli po aktualizacji zamiast starego kodu kraju pojawi się **Najszybszy**, wybierz kraj po nazwie. W grupach stron może wrócić ustawienie **Jak pozostałe**.
- **Strony**. Osobne grupy mają YouTube, Instagram i Facebook, TikTok, X, Telegram, ChatGPT i inne AI, filmy i wideo, muzyka oraz gry. Wybierz kraj lub przywróć **Jak pozostałe**.
- **Reklamy i śledzenie**. Początkowo wybrana jest opcja **Pokazuj**. Wybierz **Blokuj**, aby zatrzymać połączenia z adresami z listy. Reklamy w samym filmie mogą się nadal wyświetlać.
- **Banki i sklepy**. Domyślna opcja to **Przez VPN**. Jeśli tutaj lub w grupie stron wybierzesz **Bezpośrednio**, te strony zobaczą Twój adres IP. Listy obejmują tylko znane nazwy domen. Inne adresy oraz aplikacje łączące się po adresie IP nadal korzystają z VPN.
- **Podwójna ochrona** jest domyślnie wyłączona. Na ekranie głównym sing-box otwórz **Mode**, a w Clash Mi grupę **Podwójna ochrona**. Po włączeniu tej opcji nowe połączenia przechodzą przez dwa serwery w różnych krajach. Ustawienia kraju i wyjątki dla połączeń bezpośrednich wtedy nie obowiązują. W sing-box przestaje też działać blokowanie reklam. Strony nie wczytają się, dopóki nie będzie dostępna para serwerów. Sprawdzamy, czy coś wskazuje na wspólnego właściciela, ale nie możemy potwierdzić, do kogo należy każdy serwer.

Po zmianie trybu zamknij dotychczasowe połączenia i ponownie otwórz stronę. Aby przywrócić ustawienia początkowe, wyłącz podwójną ochronę i wybierz pierwszą opcję w każdej grupie. Wróć do zwykłego profilu, aby zakończyć dodatkowe testy i pobieranie listy.

## Jak włączać VPN automatycznie

W sing-box otwórz **Settings** → **On Demand Rules** i wybierz **Always On**. iPhone sam włączy VPN po wybudzeniu i po zmianie sieci. Zobacz [automatyczne uruchamianie VPN](iphone-auto-vpn.pl.md).

## Warto wiedzieć

- Gdy VPN jest włączony, po awarii serwera strony czekają na połączenie. Wyjątkiem są strony, dla których samodzielnie wybierzesz **Bezpośrednio**.
- Drukarka i telewizor w Twojej sieci Wi-Fi pozostają dostępne.
- Serwerami zarządzają osoby, których nie znasz. Widzą, jakie strony otwierasz. Nie wpisuj haseł ani nie loguj się do banku przez te serwery. Aplikacje pochodzą od innych twórców.

## Gdy coś nie działa

- **Ten sam kraj?** Serwer może być w Twoim kraju. Sprawdź profil i przełącznik VPN w sing-box. Wybierz inny kraj i ponownie stuknij **Sprawdź VPN**.
- **Brak internetu?** Połącz się z Wi-Fi lub włącz dane komórkowe i stuknij **Sprawdź VPN**.
- **Lista ma ponad dobę?** Stuknij **Odśwież listę** i zaktualizuj profil w sing-box.
- **Po stuknięciu nic się nie otworzyło.** Najpierw zainstaluj aplikację, potem stuknij ponownie.
- **Strona nie wczytuje listy.** Na dole strony rozwiń **Przycisk nie działa?** i samodzielnie skopiuj adres profilu do aplikacji.
- **W aplikacji nadal są stare serwery.** W sing-box otwórz profil i włącz **Auto Update**.

Te adresy dotyczą tylko zwykłego profilu dla wszystkich krajów. Jeśli chcesz wybierać jeden kraj lub profil z dodatkowymi opcjami, najpierw zaznacz tę opcję na stronie konfiguracji, a potem skopiuj link.

Adres profilu dla sing-box, Karing i Hiddify to `https://raw.githubusercontent.com/DavidVoitenko/proxy-workbench/servers/iphone.json`, a dla Clash Mi `https://raw.githubusercontent.com/DavidVoitenko/proxy-workbench/servers/iphone.yaml`.

Zobacz też [VPN na iPhonie bez komputera](iphone-without-computer.pl.md) · [darmowe aplikacje na iPhone’a](iphone-apps.pl.md).

Aby zakończyć, wyłącz VPN w sing-box. Jeśli połączenie znów się uruchomi, wyłącz **Łącz na żądanie** w ustawieniach VPN.

[Dodaj Proxy Workbench do ekranu początkowego](iphone-home-screen.pl.md) · [Bez aplikacji i App Store](iphone-built-in-vpn.pl.md) · [Telegram](iphone-telegram.pl.md)

Coś nie działa? Zapytaj AI albo napisz do projektu na [Telegramie](https://t.me/david1799) lub [GitHubie](https://github.com/DavidVoitenko/proxy-workbench/discussions).
