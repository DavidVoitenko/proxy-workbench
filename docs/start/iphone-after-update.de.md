---
layout: guide
lang: de
title: "VPN nach iPhone-Update kaputt: Schritt für Schritt prüfen"
description: "Sechs Prüfungen von einfach bis fortgeschritten, wenn ein VPN nach einem iOS-Update keine Verbindung mehr herstellt oder keine Websites lädt."
entrance: open
order: 14.3
---

# VPN nach iPhone-Update kaputt: Schritt für Schritt prüfen

[English](iphone-after-update.md)

Nach einem iOS-Update hört ein VPN meistens auf zu funktionieren, weil die Liste kostenloser Server abgelaufen ist, die App ein Update aus dem App Store braucht oder die gespeicherte VPN-Konfiguration neu erstellt werden muss. Gehen Sie die Schritte unten von einfach bis fortgeschritten durch und hören Sie auf, sobald Websites wieder laden.

## 1. Normales Internet testen und das iPhone neu starten

Schalten Sie das VPN in der App aus und öffnen Sie eine normale Website. Wenn nichts lädt, prüfen Sie zuerst WLAN oder mobile Daten und starten Sie das iPhone neu.

## 2. Serverliste aktualisieren

Kostenlose Server halten nicht lange.

- Tippen Sie in [Hiddify](https://apps.apple.com/app/id6596777532) auf der Profilkarte auf den Knopf mit den zwei Pfeilen.
- Öffnen Sie in [Karing](https://apps.apple.com/app/id6472431552) **Meine Profile** (My Profiles) und tippen Sie auf die Wolke mit dem Pfeil.
- Hilft das nicht, wählen Sie auf der [Serverseite](https://proxyworkbench.com/servers.de.html) ein anderes Land (außer Ihrem eigenen).

## 3. Die App im App Store aktualisieren

Öffnen Sie den App Store und installieren Sie verfügbare Updates für [Hiddify](https://apps.apple.com/app/id6596777532), [Karing](https://apps.apple.com/app/id6472431552), [Happ - Proxy Utility](https://apps.apple.com/app/id6504287215), [Streisand](https://apps.apple.com/app/id6450534064) oder [V2Box - V2ray Client](https://apps.apple.com/app/id6446814690). Nach einem größeren iOS-Update veröffentlichen Entwickler oft Korrekturen für den Tunnel.

## 4. Zweites VPN, WLAN-Proxy, DNS und Datum prüfen

- Öffnen Sie **Einstellungen → Allgemein → VPN & Geräteverwaltung** ([Apple](https://support.apple.com/guide/platform-support/sup7e57396ba/web)). Schalten Sie jedes andere VPN aus und prüfen Sie **DNS**: Ein altes DNS-Profil kann stören.
- Öffnen Sie **Einstellungen → WLAN**, tippen Sie neben Ihrem Netzwerk auf das „i“ und prüfen Sie **Proxy konfigurieren**. Außer Sie teilen die Verbindung Ihres Computers, stellen Sie dies auf **Ausgeschaltet**.
- Achten Sie darauf, dass Datum und Uhrzeit automatisch eingestellt sind: Eine falsche Uhrzeit bricht verschlüsselte Verbindungen ab.

## 5. VPN-Konfiguration löschen und neu anlegen

1. Öffnen Sie **Einstellungen → Allgemein → VPN & Geräteverwaltung → VPN** ([Apple](https://support.apple.com/guide/platform-support/sup7e57396ba/web)).
2. Tippen Sie neben der App auf das „i“, dann auf **VPN löschen** und bestätigen Sie.
3. Öffnen Sie die App erneut, tippen Sie auf Verbinden, dann auf **Erlauben** und geben Sie Ihren iPhone-Code ein.

Wenn Sie ein IKEv2-Profil nutzen: Ab iOS 26 hat Apple ältere Verfahren gestrichen (DES, 3DES, SHA-1 und schwache Schlüsselgruppen). Sie brauchen ein aktuelles Profil mit AES-256-GCM und SHA2-256.

## 6. Eine zweite App testen oder Netzwerkeinstellungen zurücksetzen

Wenn eine App weiterhin nicht funktioniert, fügen Sie dieselbe Liste zu einer zweiten App aus der [Tabelle mit fünf Apps](iphone-apps.de.md) hinzu. Als letzten Ausweg öffnen Sie **Einstellungen → Allgemein → iPhone übertragen/zurücksetzen → Zurücksetzen → Netzwerkeinstellungen** ([Apple](https://support.apple.com/guide/iphone/iphea1c2fe48/ios)). Dadurch werden gespeicherte WLAN-Passwörter und manuelle VPNs gelöscht, während Fotos, Apps und Dateien erhalten bleiben.

Verwandte Anleitungen: [Beliebiges VPN ausschalten oder entfernen](turn-off-vpn.de.md) · [Verbunden, aber nichts öffnet sich](connected-but-nothing-opens.de.md).

Funktioniert etwas nicht? Fragen Sie eine KI oder schreiben Sie dem Projekt auf [Telegram](https://t.me/david1799) oder [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
