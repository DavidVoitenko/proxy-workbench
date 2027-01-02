---
layout: guide
lang: de
title: "VPN auf einem Huawei-Handy oder -Tablet"
description: "Prüfen Sie, ob Ihr Huawei-Gerät mit EMUI/HarmonyOS 2 bis 4 oder HarmonyOS NEXT (5+) läuft, um Workbench VPN zu installieren oder einen Proxy zu nutzen."
entrance: open
order: 2.3
---

# VPN auf einem Huawei-Handy oder -Tablet

[English](huawei.md)

Sie möchten Workbench VPN auf einem Huawei-Gerät nutzen und wissen nicht genau, ob sich die `.apk`-Datei installieren lässt oder ob Sie stattdessen einen Proxy vom Computer brauchen.

## Android-Kompatibilität prüfen

Sehen Sie unter Einstellungen → Über das Telefon nach (siehe [Huawei-Support](https://consumer.huawei.com/en/support/) und [Huawei Developers](https://developer.huawei.com/consumer/en/)):

| Systemversion | Läuft Workbench VPN? | Was tun? |
| --- | --- | --- |
| EMUI 8 bis 14 | Wenn das Gerät Android 8 oder neuer unterstützt | Workbench VPN direkt wie unten installieren |
| HarmonyOS 2 bis 4 mit Android-App-Unterstützung | Wenn das Gerät Android 8 oder neuer unterstützt | Workbench VPN direkt wie unten installieren |
| EMUI 5 oder älter (Android 7 oder älter) | Nein | WLAN-Proxy von einem [Computer](tv-console-router.de.md#old-phone) oder [einem anderen Handy](share-from-phone.de.md) nutzen |
| HarmonyOS NEXT / HarmonyOS 5+ | Nein | Führt keine Android-`.apk`-Dateien aus; nutzen Sie einen Proxy von einem [Computer](tv-console-router.de.md) oder [einem anderen Handy](share-from-phone.de.md) – oder einen [Router](home-router.de.md) |

## Auf EMUI 8+ oder HarmonyOS 2 bis 4 (Android) installieren

1. Öffnen Sie die [Download-Seite](https://proxyworkbench.com/download.de.html#android) und laden Sie die `ARM64`-`.apk`-Datei herunter.
2. Öffnen Sie Einstellungen → Sicherheit (oder Sicherheit & Datenschutz) → Weitere Einstellungen → Apps aus externen Quellen installieren und erlauben Sie Ihrem Browser die Installation.
3. Öffnen Sie die heruntergeladene `.apk`-Datei. Wenn HarmonyOS App Guard warnt, dass die App nicht aus der AppGallery stammt, fahren Sie nur fort, wenn Sie sie von unserer offiziellen Seite geladen und SHA-256 geprüft haben.
4. Öffnen Sie Workbench VPN, tippen Sie auf **Los geht’s**, dann auf **Verbinden** und stimmen Sie der VPN-Abfrage zu.
5. Schalten Sie die Erlaubnis aus Schritt 2 wieder aus. Optional öffnen Sie Einstellungen → Akku → App-Start, suchen Workbench VPN, schalten Automatisch verwalten aus und lassen Im Hintergrund ausführen an, damit das Handy das VPN nicht beendet.

Kostenlose Server gehören Fremden, die sehen können, welche Seiten Sie besuchen. Nutzen Sie darüber kein Online-Banking und geben Sie keine Passwörter ein ([Wie sicher ist das?](is-it-safe.de.md)).

## Wenn es nicht geklappt hat

- Die Datei öffnet sich nicht oder es erscheint die Meldung, sie sei nicht kompatibel. Ihr Gerät läuft womöglich mit HarmonyOS NEXT (5+) oder EMUI 5 oder älter. Nutzen Sie einen WLAN-Proxy von einem [Computer](tv-console-router.de.md) oder [Android-Handy](share-from-phone.de.md) oder einen [Router mit eigenem Server](home-router.de.md).
- Das System meldet Schadsoftware oder einen Virus. Brechen Sie sofort ab und umgehen Sie die Warnung nicht; prüfen Sie die SHA-256-Prüfsumme der Datei auf der Download-Seite.
- Das VPN trennt sich, wenn der Bildschirm ausgeht. Prüfen Sie die Akku-Einstellung App-Start aus Schritt 5.

Funktioniert etwas nicht? Fragen Sie eine KI oder schreiben Sie dem Projekt auf [Telegram](https://t.me/david1799) oder [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
