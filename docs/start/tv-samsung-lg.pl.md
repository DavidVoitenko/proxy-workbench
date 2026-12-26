---
layout: guide
lang: pl
title: "Telewizory Samsung i LG przez VPN"
description: "Nasza aplikacja VPN nie instaluje się na Tizenie ani webOS. Użyj bramy domowej albo komputera lub telefonu obok telewizora."
entrance: open
order: 20.3
---

# Telewizory Samsung i LG przez VPN

[English](tv-samsung-lg.md)

Telewizory Samsung działają na Tizenie, a LG na webOS. Naszej aplikacji nie da się na nich zainstalować. Ustawienia sieci pozwalają wpisać adres, maskę, bramę i DNS ([Samsung](https://www.samsung.com/us/support/troubleshoot/TSG10002209/), [LG](https://www.lg.com/us/support/help-library/lg-tv-how-to-manually-change-the-dns-server-settings--20150576570174)), ale nie mają menu dla proxy HTTP, więc nie da się wpisać adresu i portu z naszego programu.

## Przez bramę domową

**Czego potrzebujesz:** komputera z Linuksem, który jest ciągle włączony i podłączony do routera kablem. Najpierw [skonfiguruj bramę](home-gateway.pl.md): pokaże cztery liczby dla telewizora.

1. Samsung: otwórz Ustawienia → Ogólne (albo Połączenie) → Sieć → Stan sieci → Ustawienia IP. Ustaw ustawienie IP i ustawienie DNS na Wprowadź ręcznie.
2. LG z webOS 6 lub nowszym: otwórz Wszystkie ustawienia → Ogólne → Sieć, wybierz połączenie przewodowe albo Wi-Fi, potem Edytuj (dla Wi-Fi: Zaawansowane ustawienia Wi-Fi). Wyłącz opcję Ustaw automatycznie. W starszych modelach zacznij od Wszystkie ustawienia → Sieć albo Połączenie.
3. Wpisz adres IP, maskę podsieci, bramę i DNS z bramy domowej i połącz się.
4. Aby wrócić do poprzednich ustawień, znów ustaw wszystko na automatyczne.

[Sprawdź też IPv6](home-gateway.pl.md#sprawdź-ipv6) w routerze, bo inaczej część ruchu ominie VPN.

<a id="through-a-windows-computer"></a>

## Przez komputer z Windows

Telewizor łączy się z własną siecią Wi-Fi komputera.

1. W Proxy Workbench wybierz **Internet**, naciśnij **Połącz**, otwórz **Wszystkie sposoby i ustawienia** i włącz **Cały komputer**. Naciśnij **Tak**, gdy Windows zapyta.
2. W Windows otwórz Ustawienia → Sieć i internet → Hotspot mobilny i włącz go.
3. Na telewizorze połącz się z tą siecią Wi-Fi.

Niektóre wersje Windows udostępniają zwykłe połączenie z pominięciem VPN. Jeśli telewizor nadal pokazuje Twój zwykły kraj, użyj bramy domowej albo [kabla z komputera](xbox.pl.md#kabel-ethernet-z-komputera-z-windows).

## Pokaż ekran komputera lub telefonu

Film odtwarza się wtedy na Twoim urządzeniu, przez jego VPN, a telewizor tylko wyświetla obraz.

- Najprostszy jest kabel HDMI z komputera.
- Bez kabla: z Windows naciśnij [Win+K](https://support.microsoft.com/en-us/windows/hardware/display-graphics/screen-mirroring-and-projecting-to-your-pc-or-wireless-display), z Maca użyj [klonowania ekranu](https://support.apple.com/guide/mac-help/stream-video-and-audio-with-airplay-mchld7e543a0/mac), z telefonu użyj [klonowania Samsung](https://www.samsung.com/us/support/answer/ANS10001896/) albo [klonowania LG](https://www.lg.com/us/support/help-library/mirror-your-smartphone-to-your-lg-tv-wirelessly--20155311499809). Nie każdy model obsługuje każdą z tych opcji.
- Udostępniaj cały ekran. Przycisk przesyłania wewnątrz wideo sprawia, że telewizor sam pobiera film z pominięciem VPN.
- Samsung radzi wyłączyć VPN, jeśli klonowanie zgłasza błąd ustawień VPN. Wtedy użyj kabla. Niektóre płatne serwisy blokują klonowanie ekranu.

Hotspot z telefonu nie pomaga: nasza aplikacja mobilna udostępnia VPN przez adres i port, a w tych telewizorach nie ma gdzie ich wpisać.

Coś nie działa? Zapytaj AI albo napisz do projektu na [Telegramie](https://t.me/david1799) lub [GitHubie](https://github.com/DavidVoitenko/proxy-workbench/discussions).
