---
layout: guide
lang: pl
title: "Automatyczne włączanie VPN na iPhonie: nieznane Wi-Fi i wybrane aplikacje"
description: "Utwórz przycisk VPN w aplikacji Skróty i łącz się po otwarciu aplikacji albo dołączeniu do nieznanej sieci Wi-Fi."
entrance: open
order: 14.1
---

# Automatyczne włączanie VPN na iPhonie: nieznane Wi-Fi i wybrane aplikacje

[English](iphone-auto-vpn.md)

Na iPhonie lub iPadzie skonfiguruj [sing-box](iphone-auto-switch.pl.md) albo [własny profil IKEv2](iphone-built-in-vpn.pl.md). Połącz się raz, zezwól na konfigurację VPN i sprawdź, czy pojawia się w **Ustawienia → VPN**. Profil proxy Wi-Fi nie tworzy połączenia VPN.

## Przycisk do łączenia lub przełączania

1. Otwórz aplikację **Skróty**, stuknij **+**, wyszukaj VPN i wybierz **Ustaw VPN**. Ta czynność systemowa jest dostępna od iOS 16.4. Wybierz **Połącz** oraz zapisany VPN. Do automatycznego uruchamiania używaj opcji **Połącz**, aby ponowne uruchomienie zostawiło VPN włączony.
2. Nazwij skrót „Start VPN”. Stuknij przycisk odtwarzania i sprawdź stan VPN w Ustawieniach. Jeśli aplikacji nie ma na liście, otwórz ją i włącz połączenie raz ręcznie. W [Karing](https://apps.apple.com/app/id6472431552) możesz też użyć własnej czynności aplikacji ustawionej na włączanie (**ON**).
3. Aby łączyć się jednym stuknięciem, otwórz menu skrótu i wybierz **Do ekranu początkowego**. Jeśli chcesz mieć ręczny przełącznik, powiel skrót i zamiast **Połącz** wybierz **Przełącz**. Drugie stuknięcie może Cię rozłączyć i ujawnić Twój prawdziwy adres. Trzymaj ten przycisk osobno od automatyzacji.
4. Aby przełączać się na inny zapisany VPN, powiel skrót „Start VPN” i wskaż inną konfigurację. Aby zmienić serwer w sing-box, wybierz profil w aplikacji. Automatyczny profil może sam zmieniać serwery.

## Po otwarciu wybranej aplikacji

1. W **Skróty → Automatyzacja** stuknij **+**, wybierz **Aplikacja** i zaznacz jedną lub kilka aplikacji.
2. Wybierz **Po otwarciu** oraz **Uruchamiaj natychmiast** (jeśli jest taka opcja). Stuknij **Dalej** i wybierz skrót „Start VPN”. Jeśli otworzy się pusta automatyzacja, dodaj czynność **Uruchom skrót** i wskaż „Start VPN”.
3. Zapisz, otwórz wybraną aplikację i sprawdź **Ustawienia → VPN**. Włączy to VPN dla całego urządzenia. Nawiązanie połączenia może chwilę potrwać, więc jeśli nawet pierwsze połączenie musi iść przez VPN, połącz się przed otwarciem aplikacji.

## Po dołączeniu do nieznanej sieci Wi-Fi

1. W **Skróty → Automatyzacja** stuknij **+**, wybierz **Wi-Fi**, następnie łączenie z siecią i **Dowolna sieć**. Wybierz **Uruchamiaj natychmiast**, jeśli jest dostępne.
2. Otwórz **Nowa pusta automatyzacja** i dodaj czynność **Pobierz szczegóły sieci**. Wybierz **Wi-Fi** oraz **Nazwa sieci**. Gdy pojawi się pytanie, zezwól na dostęp, aby skrót mógł odczytać nazwę sieci.
3. Dodaj czynność **Jeśli**. Jeśli **Nazwa sieci** to dokładna nazwa Twojego domowego Wi-Fi, użyj czynności **Zatrzymaj ten skrót**. W sekcji **W przeciwnym razie** dodaj **Uruchom skrót → „Start VPN”**. Zapisz. Dzięki temu skrót nie zmienia połączenia w domu. Jeśli chcesz używać VPN także w domu, uruchamiaj „Start VPN” przy każdym połączeniu z Wi-Fi bez warunku.
4. Przetestuj działanie w innej zaufanej sieci. Nazwę sieci można podrobić. Jeśli nie ma opcji **Dowolna sieć**, wskaż konkretne sieci albo uruchamiaj VPN przy rozłączaniu z siecią domową. Na starszych wersjach iOS może być wymagane potwierdzenie każdego uruchomienia.

[Poradnik Apple o wyzwalaczach automatyzacji](https://support.apple.com/guide/shortcuts/apdfbdbd7123/ios) · [Łącz na żądanie](https://support.apple.com/guide/platform-support/sup7e57396ba/web)

## Jak to wyłączyć

Otwórz **Skróty → Automatyzacja**, wybierz regułę i ją wyłącz albo przesuń palcem w lewo, aby ją usunąć. Działający VPN pozostanie wtedy włączony. Gdy chcesz wrócić do zwykłego internetu, rozłącz się w aplikacji lub w **Ustawienia → VPN**. Jeśli VPN sam łączy się ponownie, sprawdź opcję **Łącz na żądanie** w ustawieniach VPN albo [usuń konfigurację](turn-off-vpn.pl.md).

Coś nie działa? Zapytaj AI albo napisz do projektu na [Telegramie](https://t.me/david1799) lub [GitHubie](https://github.com/DavidVoitenko/proxy-workbench/discussions).
