---
layout: guide
lang: pl
title: "Gemini jest niedostępne nawet z VPN"
description: "Sprawdź krok po kroku adres serwera, pliki cookie przeglądarki i kraj konta Google."
entrance: open
order: 28
---

# Gemini jest niedostępne nawet z VPN

[English](gemini.md)

Google Gemini informuje, że nie działa w Twoim kraju, albo nie chce się otworzyć nawet przy włączonym VPN.

## Co sprawdzić krok po kroku

1. Na komputerze otwórz **Wszystkie sposoby i ustawienia**, potem **Dla usług AI: ChatGPT, Claude, Gemini**, zaznacz Gemini i naciśnij **Znajdź sposób i połącz** ([ChatGPT i inne usługi AI](ai-services.pl.md)). Na Androidzie otwórz **Więcej** → **Dla usług AI** i wybierz Gemini.
2. Sprawdź, jaki kraj widzą strony, na [stronie sprawdzania połączenia](https://proxyworkbench.com/vpn-check.pl.html) i porównaj go z listą [obsługiwanych krajów Gemini](https://support.google.com/gemini/answer/13594961).
3. Otwórz `gemini.google.com` w nowym oknie prywatnym, aby przetestować stronę bez zapisanych plików cookie.
4. Sprawdź kraj konta Google, wymagania wiekowe i profil płatności. Google sprawdza przypisanie konta oraz zasady kont firmowych, szkolnych lub Family Link, a nie tylko adres IP. Jeśli przeprowadziłeś się na stałe i podany kraj jest błędny, sprawdź [formularz przypisania kraju Google](https://policies.google.com/country-association-form).
5. Jeśli korzystasz z aplikacji mobilnej Gemini, pamiętaj, że lista obsługiwanych krajów może różnić się od wersji przeglądarkowej i zależy też od kraju w Google Play.

Darmowe publiczne serwery są często blokowane przez Google lub oznaczane do weryfikacji. Nie wpisuj hasła do Google przez serwery prowadzone przez obce osoby ([Czy to bezpieczne?](is-it-safe.pl.md)); do zwykłego logowania użyj [własnego serwera](own-server.pl.md) albo [własnego proxy](own-proxy.pl.md).

## Jeśli się nie udało

- Serwer jest odrzucany. Wypróbuj **Inny serwer** albo wybierz inny kraj w sekcji **Dla usług AI**.
- Konto firmowe, szkolne lub zarządzane. Administrator może wyłączyć Gemini niezależnie od Twojej lokalizacji i VPN.
- Google prosi o potwierdzenie, że jesteś człowiekiem. Przejdź weryfikację samodzielnie w przeglądarce. Proxy Workbench nigdy nie rozwiązuje jej za Ciebie.

Coś nie działa? Zapytaj AI albo napisz do projektu na [Telegramie](https://t.me/david1799) lub [GitHubie](https://github.com/DavidVoitenko/proxy-workbench/discussions).
