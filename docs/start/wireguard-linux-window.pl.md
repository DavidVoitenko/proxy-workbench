---
layout: guide
lang: pl
title: "WireGuard na Linuxie z oknem"
description: "Połącz plik WireGuard lub AmneziaWG .conf w oknie Proxy Workbench na Linuksie."
entrance: expert
order: 37
---

# WireGuard na Linuxie z oknem

[English](wireguard-linux-window.md)

Masz plik WireGuard `.conf` na Linuksie i chcesz łączyć się z okna Proxy Workbench zamiast ręcznie uruchamiać `wg-quick`.

Proxy Workbench potrafi otworzyć plik `.conf` prosto z okna za pomocą przycisku **Mam plik .conf** na karcie **Internet** (obsługuje zarówno WireGuard, jak i AmneziaWG), po wklejeniu tekstu albo przez rejestrację tymczasowego profilu w NetworkManagerze.

1. Otwórz Proxy Workbench i wybierz po lewej **Internet**. Nie masz jeszcze aplikacji? [Pobierz ją](https://proxyworkbench.com/download.pl.html) i [bezpiecznie otwórz](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Naciśnij **Mam plik .conf**, a potem wybierz swój plik `.conf` albo upuść go na pole.
3. Sprawdź kraj (jeśli uda się go rozpoznać bez sieci lub z nazwy pliku) oraz adres serwera. Właściciel tego serwera zobaczy, jakie strony otwierasz. Klucze pozostają ukryte i nigdy nie trafiają do dziennika. Jeśli w pliku jest błąd, aplikacja wyjaśni go prostymi słowami.
4. Naciśnij **Połącz**, aby zapisać serwer i połączyć się w zwykły sposób, albo **Tylko dodaj**, aby zachować go na liście na później.
5. Poczekaj na komunikat **Połączono**. Aby przez WireGuard przechodziły także aplikacje spoza przeglądarki, otwórz **Wszystkie sposoby i ustawienia** i włącz **Cały komputer** (zobacz [Wybierz, co przechodzi przez VPN](whole-computer.pl.md)).
6. Naciśnij **Rozłącz**, gdy chcesz wrócić do zwykłego internetu.

Jeśli wolisz wkleić tekst ręcznie, otwórz **Mam własne proxy**, wklej zawartość pliku (zarówno `[Interface]`, jak i `[Peer]`) i naciśnij **Sprawdź i połącz**. Z terminala możesz też jednorazowo wczytać plik poleceniem `proxy-workbench unblock add --file tunnel.conf`.

## Natywny tryb NetworkManager (bez wklejania kluczy)

Jeśli chcesz, aby NetworkManager na Linuksie obsługiwał tunel bez wklejania kluczy w pole tekstowe, uruchom Desktop z `PROXY_WORKBENCH_HOST_VPN=1` (wymaga NetworkManagera, `nmcli`, `busctl` z obsługą JSON oraz PyGObject). Wyłącz dostęp do bramy z sieci LAN, otwórz **Brama → Tymczasowy WireGuard**, wpisz pełną ścieżkę do pliku `.conf` (uprawnienia `0400` lub `0600`), a potem naciśnij **Sprawdź rejestrację → Zarejestruj profil** oraz **Sprawdź połączenie → Połącz VPN**. Pełne wymagania: [Przewodnik po profilu WireGuard](../vpn/wireguard-profile.md) (po rosyjsku).

## Jeśli się nie udało

- **Tekst nie jest rozpoznawany.** Upewnij się, że skopiowałeś w całości zarówno `[Interface]` (`PrivateKey`, `Address`), jak i `[Peer]` (`PublicKey`, `Endpoint`).
- **Opcja Cały komputer jest ukryta na Linuksie.** Zainstaluj `polkit` (`pkexec`) i uruchom ponownie Proxy Workbench.
- **Tymczasowy WireGuard odrzuca plik.** Uruchom `chmod 600 file.conf`, wyłącz dostęp do bramy z LAN oraz usuń polecenia `PreUp`/`PostUp` lub pola AmneziaWG. W przypadku AmneziaWG użyj powyższych kroków na karcie **Internet**.
- **Chroń prywatność kluczy.** Nigdy nie wysyłaj pliku `.conf` ani jego kluczy na czacie czy w publicznych zgłoszeniach.

Coś nie działa? Zapytaj AI albo napisz do projektu na [Telegramie](https://t.me/david1799) lub [GitHubie](https://github.com/DavidVoitenko/proxy-workbench/discussions).
