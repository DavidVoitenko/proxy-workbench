---
layout: guide
lang: pl
title: "WireGuard na Linuxie z oknem"
description: "Połącz plik WireGuard lub AmneziaWG .conf w oknie Proxy Workbench na Linuxie."
entrance: expert
order: 37
---

# WireGuard na Linuxie z oknem

[English](wireguard-linux-window.md)

Masz plik WireGuard `.conf` na Linuxie i chcesz łączyć się z okna Proxy Workbench zamiast ręcznie uruchamiać `wg-quick`.

Proxy Workbench obsługuje już dwa sposoby użycia pliku `.conf` na Linuxie: wklejenie go w oknie **Internet** (obsługuje zarówno WireGuard, jak i AmneziaWG) albo rejestrację tymczasowego profilu w NetworkManagerze.

1. Otwórz Proxy Workbench na Linuxie i wybierz po lewej **Internet**. Nie masz jeszcze aplikacji? [Pobierz ją](https://proxyworkbench.com/download.pl.html) i [bezpiecznie otwórz](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Otwórz plik `.conf` w edytorze tekstu i skopiuj całą zawartość (zarówno `[Interface]`, jak i `[Peer]`). Jeśli wolisz wczytać plik raz z terminala, uruchom `proxy-workbench unblock add --file tunnel.conf` i pomiń krok 3.
3. Naciśnij **Mam własne proxy**, wklej zawartość w pole i naciśnij **Sprawdź i połącz**.
4. Poczekaj na komunikat **Połączono**. Aby przez WireGuard przechodziły także aplikacje spoza przeglądarki, otwórz **Wszystkie sposoby i ustawienia** i włącz **Cały komputer** (zobacz [Wybierz, co przechodzi przez VPN](whole-computer.pl.md)).
5. Naciśnij **Rozłącz**, gdy chcesz wrócić do zwykłego internetu.

## Natywny tryb NetworkManager (bez wklejania kluczy)

Jeśli chcesz, aby NetworkManager na Linuxie obsługiwał tunel bez wklejania kluczy w pole tekstowe, uruchom Desktop z `PROXY_WORKBENCH_HOST_VPN=1` (wymaga NetworkManager, `nmcli`, `busctl` z JSON oraz PyGObject). Wyłącz dostęp do bramy z sieci LAN, otwórz **Brama → Tymczasowy WireGuard**, wpisz pełną ścieżkę do pliku `.conf` (uprawnienia `0400` lub `0600`), a potem naciśnij **Sprawdź rejestrację → Zarejestruj profil** oraz **Sprawdź połączenie → Połącz VPN**. Pełne wymagania: [Przewodnik po profilu WireGuard](../vpn/wireguard-profile.md) (po rosyjsku).

## Jeśli się nie udało

- **Tekst nie jest rozpoznawany.** Upewnij się, że skopiowałeś w całości zarówno `[Interface]` (`PrivateKey`, `Address`), jak i `[Peer]` (`PublicKey`, `Endpoint`).
- **Opcja Cały komputer jest ukryta na Linuxie.** Zainstaluj `polkit` (`pkexec`) i uruchom ponownie Proxy Workbench.
- **Tymczasowy WireGuard odrzuca plik.** Uruchom `chmod 600 file.conf`, wyłącz dostęp do bramy z LAN oraz usuń polecenia `PreUp`/`PostUp` lub pola AmneziaWG. Dla AmneziaWG użyj powyższych kroków w zakładce **Internet**.
- **Chroń prywatność kluczy.** Nigdy nie wysyłaj pliku `.conf` ani jego kluczy na czacie czy w publicznych zgłoszeniach.

Coś nie działa? Zapytaj AI albo napisz do projektu na [Telegramie](https://t.me/david1799) lub [GitHubie](https://github.com/DavidVoitenko/proxy-workbench/discussions).
