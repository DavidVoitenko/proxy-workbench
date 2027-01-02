---
layout: guide
lang: pl
title: "Własny serwer IKEv2 dla urządzeń Apple"
description: "Skonfiguruj strongSwan IKEv2 na własnym serwerze Linux i zainstaluj gotowy profil VPN .mobileconfig bez dodatkowych aplikacji."
entrance: open
order: 14.95
---

# Własny serwer IKEv2 dla urządzeń Apple

[English](iphone-own-server.md)

Chcesz mieć VPN na iPhonie, iPadzie, Macu lub Apple TV wyłącznie przez wbudowane ustawienia Apple (**Ustawienia → VPN**), bez instalowania aplikacji z App Store. Jedno polecenie instaluje strongSwan IKEv2 z pakietów systemowych na Twoim serwerze Debian lub Ubuntu i tworzy profil `.mobileconfig`.

- **Czego potrzebujesz:** prostego serwera Linux (Debian lub Ubuntu z systemd), dostępu przez klucz SSH oraz otwartych portów UDP 500 i 4500 w panelu hostingu. Jeśli chcesz używać certyfikatu Let's Encrypt, skieruj też nazwę domeny na serwer i otwórz port TCP 80.
- **Dwa rodzaje certyfikatu:** `--cert ca` tworzy własny urząd certyfikacji na Twoim komputerze (jego klucz prywatny nigdy nie opuszcza komputera) i działa ze zwykłym adresem IP lub domeną. `--cert letsencrypt --domain vpn.example.org` pobiera publiczny certyfikat Let's Encrypt i konfiguruje automatyczne odnawianie.
- **Uczciwe ograniczenie:** IKEv2 nie maskuje ruchu. W sieciach blokujących protokoły VPN (UDP 500/4500) połączenie może stać na łączeniu albo się zrywać. Wtedy użyj serwera z maskowaniem: zobacz [Twój iPhone: jeden dopasowany sposób](iphone.pl.md) oraz [Wbudowany VPN na iPhonie](iphone-built-in-vpn.pl.md).

## 1. Podgląd i instalacja na serwerze

Najpierw sprawdź klucz hosta serwera i porównaj jego odcisk z panelem hostingu:

```sh
proxy-workbench unblock server host-key YOUR_SERVER_IP
```

Podejrzyj wszystkie zmiany bez modyfikowania serwera:

```sh
proxy-workbench unblock ikev2 preview \
  --host YOUR_SERVER_IP --identity ~/.ssh/id_ed25519 \
  --host-key "ssh-ed25519 AAAA..." --device iPhone --platform iphone
```

Zainstaluj strongSwan i zapisz pierwszy profil `.mobileconfig` (program zapyta przed wprowadzeniem zmian):

```sh
proxy-workbench unblock ikev2 install \
  --host YOUR_SERVER_IP --identity ~/.ssh/id_ed25519 \
  --host-key "ssh-ed25519 AAAA..." --device iPhone --platform iphone \
  --output iphone.mobileconfig
```

Dla Let's Encrypt dodaj `--cert letsencrypt --domain vpn.example.org`.

Każdy profil kieruje cały ruch przez VPN (`IncludeAllNetworks`, zachowując dostęp do lokalnych urządzeń w domu) i włącza się automatycznie na żądanie. Dodaj `--except-wifi "Home"`, aby pomijać domowe Wi-Fi, albo `--no-always`, aby łączyć się tylko ręcznie.

## 2. Instalacja profilu na urządzeniach Apple

Aby przesłać profil w lokalnej sieci Wi-Fi jako kod QR, uruchom:

```sh
proxy-workbench unblock ikev2 profile iPhone --page
```

- **iPhone i iPad:** otwórz link w **Safari** (inne przeglądarki tylko zapisują plik), stuknij **Zezwól**, a potem w ciągu 8 minut otwórz **Ustawienia → Pobrano profil → Zainstaluj**. Włącz VPN w **Ustawienia → VPN**.
- **Mac:** otwórz plik `.mobileconfig`, a następnie przejdź do **Ustawienia systemowe → Ogólne → Zarządzanie urządzeniami** i go zainstaluj. Włącz VPN w **Ustawienia systemowe → Sieć → VPN**.
- **Apple TV:** system tvOS nie ma przeglądarki do bezpośredniego pobierania profili. Zainstaluj plik `.mobileconfig` przez Apple Configurator albo przez adres profilu MDM, a potem włącz VPN w **Ustawienia → Ogólne → Sieć → VPN**.

## 3. Dodawanie lub odbieranie dostępu urządzeniu

Każde urządzenie dostaje własny login i hasło, więc zgubienie jednego telefonu nie wpływa na pozostałe:

```sh
proxy-workbench unblock ikev2 add iPad --platform ipad --output ipad.mobileconfig
proxy-workbench unblock ikev2 devices
proxy-workbench unblock ikev2 revoke iPad
```

Odebranie dostępu aktualizuje serwer i od razu rozłącza aktywną sesję tylko tego urządzenia.

## 4. Sprawdzenie lub całkowite usunięcie

Sprawdź, czy strongSwan działa i nasłuchuje na portach UDP 500 i 4500:

```sh
proxy-workbench unblock ikev2 status
```

Usuń konfigurację, reguły zapory i NAT, przywróć przekierowanie ruchu i odinstaluj tylko pakiety dodane tym poleceniem:

```sh
proxy-workbench unblock ikev2 remove
```

Na każdym urządzeniu Apple otwórz **Ustawienia → Ogólne → VPN i zarządzanie urządzeniami** i stuknij **Usuń profil**.

## Jeśli się nie udało

- **VPN stoi na łączeniu.** Sprawdź, czy porty UDP 500 i 4500 są otwarte w panelu hostingu. Jeśli sieć filtruje IKEv2, przejdź na protokół z maskowaniem z poradnika [Twój iPhone: jeden dopasowany sposób](iphone.pl.md).
- **Let's Encrypt się nie powiódł.** Upewnij się, że domena wskazuje na adres IP serwera, a port TCP 80 jest wolny i otwarty. W przeciwnym razie użyj `--cert ca`.
- **Pobrany profil zniknął.** Zainstaluj go w **Safari** i w ciągu 8 minut otwórz **Ustawienia → Pobrano profil**.

Coś nie działa? Zapytaj AI albo napisz do projektu na [Telegramie](https://t.me/david1799) lub [GitHubie](https://github.com/DavidVoitenko/proxy-workbench/discussions).
