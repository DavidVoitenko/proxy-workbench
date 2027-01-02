---
layout: guide
lang: de
title: "Samsung- und LG-Fernseher über ein VPN"
description: "Auf Tizen oder webOS lässt sich keine unserer VPN-Apps installieren. Nutzen Sie ein Heim-Gateway, einen Computer oder ein Handy neben dem Fernseher."
entrance: open
order: 20.3
---

# Samsung- und LG-Fernseher über ein VPN

[English](tv-samsung-lg.md)

Auf Samsung-Fernsehern läuft Tizen und auf LG-Fernsehern webOS. Unsere App lässt sich darauf nicht installieren. In den Netzwerkeinstellungen können Sie Adresse, Maske, Gateway und DNS eingeben ([Samsung](https://www.samsung.com/us/support/troubleshoot/TSG10002209/), [LG](https://www.lg.com/us/support/help-library/lg-tv-how-to-manually-change-the-dns-server-settings--20150576570174)), aber es gibt kein Menü für einen HTTP-Proxy. Eine Adresse und ein Port aus unserem Programm lassen sich dort also nicht eintragen.

## Über das Heim-Gateway

**Was Sie brauchen:** einen Linux-Computer, der immer läuft und per Kabel mit dem Router verbunden ist. [Richten Sie das Gateway](home-gateway.de.md) zuerst ein; es zeigt die vier Zahlen für den Fernseher.

1. Samsung: Öffnen Sie Einstellungen → Allgemein (oder Verbindung) → Netzwerk → Netzwerkstatus → IP-Einstellungen. Stellen Sie IP-Einstellung und DNS-Einstellung auf Manuell eingeben.
2. LG mit webOS 6 oder neuer: Öffnen Sie Alle Einstellungen → Allgemein → Netzwerk, wählen Sie die Kabel- oder WLAN-Verbindung und dann Bearbeiten (bei WLAN: Erweiterte WLAN-Einstellungen). Schalten Sie Automatisch einstellen aus. Auf älteren Modellen starten Sie unter Alle Einstellungen → Netzwerk oder Verbindung.
3. Geben Sie IP-Adresse, Subnetzmaske, Gateway und DNS aus dem Gateway ein und verbinden Sie sich.
4. Um das rückgängig zu machen, stellen Sie alles wieder auf automatisch.

Prüfen Sie auch [IPv6](home-gateway.de.md#ipv6-prüfen) im Router, sonst geht ein Teil des Datenverkehrs am VPN vorbei.

<a id="through-a-windows-computer"></a>

## Über einen Windows-Computer

Der Fernseher verbindet sich mit dem eigenen WLAN des Computers.

1. Wählen Sie in Proxy Workbench **Internet**, klicken Sie auf **Verbinden**, öffnen Sie **Alle Wege und Einstellungen** und schalten Sie **Ganzer Computer** ein. Klicken Sie auf **Ja**, wenn Windows fragt.
2. Öffnen Sie in Windows Einstellungen → Netzwerk und Internet → Mobiler Hotspot und schalten Sie ihn ein.
3. Verbinden Sie den Fernseher mit diesem WLAN.

Manche Windows-Versionen teilen die normale Verbindung am VPN vorbei. Wenn der Fernseher weiter Ihr übliches Land zeigt, nutzen Sie das Gateway oder ein [Kabel vom Computer](xbox.de.md#ethernet-kabel-von-einem-windows-computer).

## Den Bildschirm eines Computers oder Handys zeigen

Das Video läuft dann auf Ihrem Gerät über dessen VPN, und der Fernseher zeigt nur das Bild.

- Am einfachsten klappt es mit einem HDMI-Kabel vom Computer.
- Ohne Kabel: unter Windows [Win+K](https://support.microsoft.com/en-us/windows/hardware/display-graphics/screen-mirroring-and-projecting-to-your-pc-or-wireless-display), auf dem Mac [Bildschirmsynchronisierung](https://support.apple.com/guide/mac-help/stream-video-and-audio-with-airplay-mchld7e543a0/mac), auf dem Handy [Samsung-Spiegelung](https://www.samsung.com/us/support/answer/ANS10001896/) oder [LG-Spiegelung](https://www.lg.com/us/support/help-library/mirror-your-smartphone-to-your-lg-tv-wirelessly--20155311499809). Nicht jedes Modell unterstützt jede Variante.
- Spiegeln Sie den ganzen Bildschirm. Durch die Cast-Taste im Video lädt der Fernseher das Video selbst, am VPN vorbei.
- Samsung rät, das VPN auszuschalten, wenn die Spiegelung einen Fehler bei den VPN-Einstellungen meldet. Nutzen Sie in diesem Fall das Kabel. Manche Bezahldienste erlauben keine Spiegelung.

Ein Handy-Hotspot hilft nicht: Unsere Handy-App teilt das VPN über Adresse und Port, und diese Fernseher haben kein Feld dafür.

Funktioniert etwas nicht? Fragen Sie eine KI oder schreiben Sie dem Projekt auf [Telegram](https://t.me/david1799) oder [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
