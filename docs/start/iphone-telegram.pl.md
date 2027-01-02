---
layout: guide
lang: pl
title: "VPN na iPhonie przez Telegram"
description: "Pobierz profil lub kod QR od bota, otwórz stronę konfiguracji w Safari albo dodaj serwer udostępniony przez znajomą osobę."
entrance: open
order: 14.8
---

# VPN na iPhonie przez Telegram

[Telegram · @ProxyWorkbenchBot](https://t.me/ProxyWorkbenchBot)

[English](iphone-telegram.md)

Otwórz [Mini App](https://t.me/ProxyWorkbenchBot?startapp) albo wyślij `/start` i stuknij **VPN na iPhone’a**. Polecenie `/iphone` otwiera kartę bezpośrednio. Jeśli Telegram nie działa, otwórz [stronę dla iPhone’a](https://proxyworkbench.com/iphone.pl.html) w Safari.

## Darmowy VPN w trzech krokach

1. Stuknij **1. Zainstaluj aplikację**. Zainstaluj darmową aplikację **sing-box** z App Store.
2. Wróć do Telegrama i stuknij **2. Dodaj nasz VPN**. Jeśli strona otworzy się wewnątrz Telegrama, otwórz menu przeglądarki i wybierz **Otwórz w Safari**. Stuknij **Dodaj do sing-box**, pozwól Safari otworzyć aplikację i potwierdź import. W sing-box stuknij **Import**, a potem **Create**.
3. Za pierwszym razem stuknij w sing-box **Install Network Extension**, potem **Pozwól** i wpisz kod iPhone’a. Wybierz nowy profil i stuknij ▶︎. Aplikacja sama zmienia serwery. Tym samym przełącznikiem wyłączysz VPN.

W Mini App stuknij numery kroków, aby oznaczyć je jako wykonane. Zielony przycisk otwiera następny krok. Włącz VPN w sing-box.

**Potrzebujesz konkretnego kraju?** Przed krokiem 2 stuknij **Wybierz kraj** albo wyślij `/country`. Kraje z najkrótszym czasem odpowiedzi z ostatniego testu są na początku. Liczba przy kraju oznacza liczbę odpowiadających serwerów. Wpisz nazwę lub kod kraju. Wybierz kraj, a potem stuknij **Dodaj nasz VPN**. Aby wyczyścić wybór, wybierz **Wszystkie kraje**. W Mini App stuknij gwiazdkę, aby zapisać kraj w ulubionych na tym urządzeniu. Stuknij ponownie, aby go usunąć.

Bot pokazuje, ile serwerów odpowiedziało i jak dawno były sprawdzane. Podaje czas testu w UTC. [Profil](iphone-auto-switch.pl.md) zawiera wybraną część serwerów. Jeśli lista ma ponad dobę, odśwież ją. Jeśli kraj zniknie, wybierz inny albo spróbuj później.

**Konfigurujesz inny telefon?** Stuknij **QR** na karcie iPhone’a. Na drugim telefonie zeskanuj kod aplikacją Aparat albo w sing-box wybierz **Nowy profil** → **Zeskanuj kod QR**. Możesz też dodać adres z podpisu jako profil zdalny. Plik to `iphone.json` dla wszystkich krajów albo `servers/CC.json` dla jednego kraju.

**Nie możesz się połączyć?** Stuknij **Nie działa?** albo wyślij `/help` i sprawdzaj po jednym kroku naraz. Zobacz [instrukcję](it-does-not-work.pl.md) albo wypróbuj [inne aplikacje na iPhone’a](iphone-without-computer.pl.md).

Użyj `/check`, aby porównać adresy. Stuknij pierwszy wiersz przed połączeniem, włącz VPN w sing-box i sprawdź drugi wiersz. Sama zmiana adresu nie dowodzi, że VPN działa. Polecenie `/proxy` daje proxy tylko dla Telegrama. Potwierdź je w Telegramie. Aby je wyłączyć, otwórz ustawienia proxy w Telegramie.

**Powiedz znajomemu** otwiera wybór czatu. Karta zawiera tylko publiczny link do bota. Sam wybierasz odbiorcę i potwierdzasz wysłanie. Dla innych urządzeń użyj `/android` i `/desktop`.

**Gdzie jest kanał?** Nowości i nowe wersje znajdziesz na kanale w Telegramie [@ProxyWorkbench](https://t.me/ProxyWorkbench). To nie jest bot: bot służy do konfiguracji, a kanał tylko publikuje nowości. Stuknij **Nowości na kanale** na pierwszym ekranie bota (obok **Strona**) albo obok **Powiedz znajomemu** po stuknięciu **Działa**. W Mini App otwórz **Pomoc** i znajdź **Znajdź nas w sieci**. Polecenie `/links` pokazuje kanał, [stronę](https://proxyworkbench.com/), GitHub, YouTube, TikTok i Instagram. Link otwiera się dopiero po stuknięciu.

## Użyj serwera od znajomej osoby

Właściciel prywatnego bota przekazuje Ci osobne jednorazowe zaproszenie. W prywatnym czacie wpisz `/start`, spację i ten kod. Skopiuj link serwera z odpowiedzi. W Karing wybierz **Dodaj profil** i **Importuj ze schowka** (Add Profile → Import From Clipboard) albo zeskanuj kod QR w aplikacji z innego ekranu. Ten link zawiera już klucz. Zachowaj go dla siebie i nie wklejaj na stronach internetowych.

Bot działa, dopóki komputer właściciela jest włączony, maksymalnie przez osiem godzin. Wyślij `/stop`, aby zrezygnować z dostępu. Zatrzyma to wysyłanie kolejnych odpowiedzi z serwerami. Tylko właściciel serwera może unieważnić otrzymany już klucz. Aby uruchomić własnego bota, zobacz [konfigurację dla właściciela](../../packaging/community/telegram-bot.md).

## Prywatność i pomoc

- Darmowymi serwerami zarządzają nieznajomi. Widzą, jakie strony otwierasz. Nie wpisuj przez nie haseł ani nie loguj się do banku.
- Ten bot działa na serwerach Telegrama. Aby odpowiedzieć, używa numeru czatu i języka oraz prowadzi licznik żądań przez jedną minutę. Po stuknięciu **Działa** menu czatu zapamiętuje ten wybór, żeby nie prosić ponownie o gwiazdkę. Bot nie zapisuje historii czatu.
- Mini App wczytuje skrypt Telegram Web App z `telegram.org` i pobiera listy serwerów z GitHuba, który widzi Twój adres IP. Cloudflare widzi go tylko po stuknięciu **Sprawdź**. Wyniki zostają wyłącznie w pamięci otwartego okna. Bot nigdy nie prosi o numer telefonu, hasło ani kod logowania.
- Jeśli Telegram się nie otwiera, użyj [Safari](https://proxyworkbench.com/iphone.pl.html) albo [poradnika o darmowym proxy do Telegrama](free-telegram-proxy.pl.md).

Coś nie działa? Zapytaj AI albo napisz do projektu na [Telegramie](https://t.me/david1799) lub [GitHubie](https://github.com/DavidVoitenko/proxy-workbench/discussions).
