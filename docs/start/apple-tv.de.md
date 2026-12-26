---
layout: guide
lang: de
title: "Apple TV über ein VPN"
description: "Richten Sie ein VPN auf Apple TV (tvOS 17 oder neuer) mit einer kostenlosen App-Store-App für Ihren eigenen Server ein, oder nutzen Sie das Linux-Heim-Gateway ohne Apps."
entrance: open
order: 20.8
---

# Apple TV über ein VPN

[English](apple-tv.md)

Unsere eigene App läuft nicht auf Apple TV. Sie haben zwei Hauptmöglichkeiten: Installieren Sie auf Apple TV (tvOS 17 oder neuer) eine kostenlose Drittanbieter-VPN-App, in der Sie Ihren eigenen Server oder unsere offene Liste eintragen, oder nutzen Sie unser [Heim-Gateway](home-gateway.de.md) auf einem verkabelten Linux-Computer, ohne etwas auf Apple TV zu installieren.

## 1. Kostenlose App aus dem App Store auf Apple TV (tvOS 17 oder neuer)

Seit [tvOS 17](https://developer.apple.com/documentation/tvos-release-notes/tvos-17-release-notes) unterstützen Apple TV HD und Apple TV 4K native VPN-Apps. Diese Client-Apps sind im App Store kostenlos und ohne In-App-Käufe (im US-Store geprüft; sie stammen nicht aus diesem Projekt, und die Verfügbarkeit hängt vom Land Ihres Apple-Kontos ab):

- **Karing** ([App Store](https://apps.apple.com/app/id6472431552), Entwickler Supernova Nebula LLC, tvOS 17.0 oder neuer).
- **Happ - Proxy Utility for TV** ([App Store](https://apps.apple.com/app/id6748297274), Entwickler Flyfrog LLC, tvOS 17.6 oder neuer).

Schritte:

1. Öffnen Sie den App Store auf Apple TV und installieren Sie **Karing** oder **Happ - Proxy Utility for TV**. Prüfen Sie den Entwicklernamen, damit Sie keine Nachahmung installieren.
2. Bereiten Sie einen Link für [Ihren eigenen Server](i-have-a-key.de.md) vor oder kopieren Sie einen Länderlisten-Link von der [Serverseite](https://proxyworkbench.com/servers.de.html).
3. Folgen Sie dem Importbildschirm der App (über ein Handy oder eine Webadresse), um Ihren Link auf Apple TV hinzuzufügen.
4. Starten Sie die Verbindung und erlauben Sie die VPN-Anfrage von tvOS.

Kostenlose Server aus der offenen Liste gehören Fremden, die sehen, welche Websites geöffnet werden: Melden Sie sich darüber nicht bei sensiblen Konten oder beim Online-Banking an ([Wie sicher ist das?](is-it-safe.de.md)).

## 2. Heim-Gateway auf Linux (keine App auf Apple TV)

Funktioniert auf jedem Apple-TV-Modell, auch älteren, ohne Ihren Router zu ändern. Sie brauchen einen immer laufenden Linux-Computer, der per Ethernet-Kabel mit dem Router verbunden ist und auf dem Docker läuft. Prüfen Sie zuerst [ob es für mich passt](home-gateway.de.md#passt-das-für-mich).

1. Starten Sie den Container und führen Sie den Befehl `steps` aus [VPN für das ganze Zuhause](home-gateway.de.md#einrichtung) aus.
2. Öffnen Sie auf Apple TV **Einstellungen → Netzwerk** und wählen Sie Ihre **WLAN**- oder **Ethernet**-Verbindung.
3. Öffnen Sie **IP konfigurieren**, wählen Sie **Manuell** und geben Sie IP-Adresse des Geräts, Subnetzmaske und Router (Container-Adresse) ein, die `steps` anzeigt.
4. Öffnen Sie **DNS konfigurieren**, wählen Sie **Manuell** und geben Sie die Container-Adresse ein.
5. Schalten Sie IPv6 in den Einstellungen Ihres Routers aus, damit kein Datenverkehr am reinen IPv4-Gateway vorbeigeht ([IPv6 prüfen](home-gateway.de.md#ipv6-prüfen)).

Um Apple TV auf normales Internet zurückzustellen, stellen Sie **IP konfigurieren** und **DNS konfigurieren** wieder auf **Automatisch**.

## Andere Wege

- **AirPlay-Bildschirmsynchronisierung:** Schalten Sie das VPN auf einem Mac, iPhone oder iPad ein und spiegeln Sie den ganzen Bildschirm auf Apple TV ([Apple AirPlay](https://support.apple.com/en-us/102661)). Die AirPlay-Taste im Videoplayer umgeht das VPN, weil Apple TV das Video selbst abruft.
- **HDMI-Kabel oder Router:** Verbinden Sie einen Computer per HDMI oder richten Sie einen [Router mit Ihrem eigenen Server](tv-console-router.de.md#für-erfahrene-ein-router) ein.

Handelsübliche Apple-TV-Modelle haben kein Menü für einen manuellen Proxy in den WLAN-Einstellungen; manuelle Proxys auf tvOS erfordern MDM-Konfigurationsprofile.

Funktioniert etwas nicht? Fragen Sie eine KI oder schreiben Sie dem Projekt auf [Telegram](https://t.me/david1799) oder [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
