---
layout: guide
lang: pl
title: "Wiadomości i rozmowy w WhatsApp"
description: "Napraw rozmowy w WhatsApp przez VPN z UDP albo uruchom oficjalne proxy czatu WhatsApp do wiadomości."
entrance: open
order: 30
---

# Wiadomości i rozmowy w WhatsApp

[English](whatsapp.md)

Wiadomości w WhatsApp nie wysyłają się albo rozmowy głosowe i wideo ciągle się ponownie łączą i przerywają.

## Rozmowy i wiadomości na telefonie z Androidem

1. Otwórz [Workbench VPN](phone-android.pl.md), naciśnij **Do czego: wszystko** i wybierz **Rozmowy**, aby aplikacja wybierała serwery przepuszczające UDP z małym, równym opóźnieniem.
2. Naciśnij **Połącz** i upewnij się, że aplikacja łączy się przez serwer, a nie **Bez serwera**.
3. Jeśli rozmowy nadal się zacinają, otwórz **Więcej** → **Gry i rozmowy** i naciśnij **Znajdź serwer do gier**, aby porównać czasy odpowiedzi UDP.

## Rozmowy i wiadomości na komputerze

1. Otwórz Proxy Workbench, wybierz **Internet**, naciśnij **Połącz** i włącz **Cały komputer** ([Wybierz, co przechodzi przez VPN](whole-computer.pl.md)).
2. Rozmowy w WhatsApp wymagają portów UDP i TCP 3478, 3480 i 3484 ([FAQ rozmów WhatsApp](https://faq.whatsapp.com/1318057905455179)). Zwykłe proxy tylko dla przeglądarki nie obsługuje rozmów.

## Proxy do wiadomości bez VPN w telefonie

1. Na swoim serwerze z Linuksem i Dockerem zamień przykładowy adres na jego prywatny adres IPv4. Korzystaj z zaufanej sieci. Każdy, kto ma dostęp do portów TCP 443 i 587, może używać tego proxy.

   ```sh
   proxy-workbench chat-proxy whatsapp --host 192.168.40.2 --confirm
   ```

2. Przeczytaj plan i wpisz `yes`, aby pobrać oficjalny obraz i uruchomić proxy. Pomiń `--confirm`, jeśli chcesz zobaczyć tylko podgląd. Zapisz wyświetlone polecenie z `--stop`.
3. Zeskanuj kod QR telefonem, który ma dostęp do serwera. Otwarcie linku może wysłać adres do WhatsApp. Aby skonfigurować wszystko ręcznie, przejdź do **Ustawienia → Pamięć i dane → Proxy** ([FAQ proxy WhatsApp](https://faq.whatsapp.com/520504143274092)).
4. Aby zakończyć, wyłącz proxy w telefonie i uruchom zapisane polecenie. Więcej o prywatnych plikach konfiguracji i istniejącym poleceniu `whatsapp-proxy` znajdziesz w [poradniku proxy WhatsApp](../gateway/whatsapp-proxy.md).

Wbudowane proxy czatu WhatsApp przesyła wiadomości tekstowe i multimedia, ale nie rozmowy głosowe ani wideo. Wiadomości nadal są szyfrowane od nadawcy do odbiorcy przez WhatsApp.

## Jeśli się nie udało

- Rozmowy bez przerwy łączą się ponownie. Niektóre darmowe serwery blokują albo gubią ruch UDP. Naciśnij **Inny serwer** lub wybierz bliższy kraj. Do regularnych rozmów stabilniejszy jest [własny serwer](own-server.pl.md).
- Działa WhatsApp Web, ale aplikacja na komputerze nie. Upewnij się, że opcja **Cały komputer** jest włączona.
- Wiadomości przestają działać po zatrzymaniu proxy w Dockerze. Wyłącz ustawienie proxy w WhatsApp.

Coś nie działa? Zapytaj AI albo napisz do projektu na [Telegramie](https://t.me/david1799) lub [GitHubie](https://github.com/DavidVoitenko/proxy-workbench/discussions).
