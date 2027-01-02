---
layout: guide
lang: pl
title: "Hotspot Androida nie udostępnia VPN"
description: "Dlaczego zwykły hotspot na Androidzie omija VPN i jak udostępnić Workbench VPN laptopowi, tabletowi, telewizorowi lub konsoli."
entrance: open
order: 2.2
---

# Hotspot Androida nie udostępnia VPN

[English](android-hotspot-vpn.md)

Standardowy Android wysyła ruch z hotspotu prosto do operatora komórkowego i omija każdą aplikację VPN ([hotspot Androida](https://support.google.com/android/answer/9059108), [VpnService](https://developer.android.com/reference/android/net/VpnService)). Dlatego urządzenia podłączone do hotspotu widzą Twój zwykły adres. Aby skierować je przez VPN, włącz **Udostępnij VPN** w aplikacji **Workbench VPN**.

Gdy hotspot jest włączony, **Workbench VPN** pokazuje na głównym ekranie komunikat: **„Udostępniasz internet. Te urządzenia omijają VPN.”**

**Potrzebny przycisk: Udostępnij VPN** (na Androidzie)

## Jak udostępnić VPN na Androidzie

1. Połącz **Workbench VPN** przez serwer. Tryb bez serwera nie potrafi udostępniać połączenia.
2. Włącz hotspot w telefonie albo podłącz oba urządzenia do tej samej sieci Wi-Fi.
3. Na ekranie głównym naciśnij **Udostępnij VPN telewizorowi** (albo otwórz **Więcej → Udostępnij VPN**) i naciśnij **Włącz udostępnianie**. Pojawią się kod QR, **Adres** i **Port** (zwykle port `8899`).
4. Podłącz drugie urządzenie do tego samego hotspotu lub Wi-Fi i skonfiguruj je:
   - **Telefon lub tablet:** skieruj aparat na kod QR. Otworzy się strona konfiguracji z krokami i przyciskami kopiowania. Na iPhonie i iPadzie ustaw **Ustawienia → Wi-Fi → i → Konfiguruj proxy → Automatycznie** z adresem `/proxy.pac` z tej strony. Na innym telefonie z Androidem i **Workbench VPN** naciśnij **Połącz przez ten telefon**.
   - **Komputer, telewizor lub konsola:** otwórz ustawienia sieci, wybierz ręczne proxy i wpisz **Adres** oraz **Port** widoczne na telefonie. Login i hasło zostaw puste.
5. Gdy drugie urządzenie faktycznie otworzy stronę przez proxy, pierwszy telefon zapyta, czy to Twoje urządzenie. Naciśnij **Tak**.

Samo otwarcie strony konfiguracji albo `/proxy.pac` nie wywołuje prośby o zgodę. Każde zaakceptowane urządzenie pozostaje dozwolone tylko podczas tej sesji.

## Co przechodzi przez VPN

- Przez ustawienie proxy (komputer, iPhone, iPad, telewizor, konsola): przeglądarki, filmy i pobierane pliki idą przez telefon (tylko TCP). Większość gier online przez UDP i aplikacje ignorujące ustawienia proxy omijają VPN.
- **Na innym telefonie z Androidem i Workbench VPN:** wszystkie aplikacje przechodzą przez pierwszy telefon, w tym rozmowy i gry przez UDP, jeśli wybrany serwer obsługuje UDP.
- **Android TV lub przystawka TV:** lepiej zainstalować [Workbench VPN bezpośrednio na telewizorze](android-tv.pl.md).

Więcej szczegółów i rozwiązywanie problemów: [Telewizor, konsola albo router: z telefonu z Androidem](tv-console-router.pl.md#z-telefonu-z-androidem).

## Gdy skończysz

1. Naciśnij **Rozłącz** przy wybranym urządzeniu albo **Wyłącz udostępnianie** na Androidzie, aby zatrzymać je dla wszystkich. Udostępnianie wyłączy się też samo, jeśli zerwie się VPN lub Wi-Fi.
2. Na drugim urządzeniu ustaw ręczne lub automatyczne proxy z powrotem na **Wyłączone**, inaczej nie będzie miało internetu.

Nie otwieraj banku i nie wpisuj haseł przez darmowe serwery obcych osób ([Czy to bezpieczne?](is-it-safe.pl.md)).

Drugi telefon, komputer przez kabel USB, użycie telefonu jako proxy albo trzy sposoby z iPhone’em opisuje poradnik [Udostępnij VPN z telefonu innemu telefonowi lub komputerowi](share-from-phone.pl.md).

Coś nie działa? Zapytaj AI albo napisz do projektu na [Telegramie](https://t.me/david1799) lub [GitHubie](https://github.com/DavidVoitenko/proxy-workbench/discussions).
