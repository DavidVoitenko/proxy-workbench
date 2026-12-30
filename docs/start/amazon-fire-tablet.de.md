---
layout: guide
lang: de
title: "VPN auf einem Amazon Fire-Tablet"
description: "Prüfen Sie, ob Ihr Fire-Tablet Fire OS 7 oder älter nutzt, und installieren Sie dann Workbench VPN oder verwenden Sie einen WLAN-Proxy."
entrance: open
order: 3.7
---

# VPN auf einem Amazon Fire-Tablet

[English](amazon-fire-tablet.md)

Amazon Fire-Tablets haben kein Google Play, und ältere Fire-OS-Versionen sind zu alt für Workbench VPN (Android-App).

## Fire-OS-Version prüfen

Öffnen Sie **Einstellungen → Geräteoptionen → Systemupdates**, um Ihre Fire-OS-Version zu sehen (siehe [Amazons Liste der Tablet-Modelle](https://developer.amazon.com/docs/device-specs/ft-identify-tablet-devices)):

- [Fire OS 8](https://developer.amazon.com/docs/fire-tablets/fire-os-8) (basiert auf Android 11, API 30) erfüllt die Anforderungen an die Android-Version. Beispiele sind Fire 7 (12. Gen., 2022), Fire HD 8 (12. Gen., 2022 und 2024), Fire HD 10 (13. Gen., 2023) und Fire Max 11 (13. Gen., 2023).
- [Fire OS 7](https://developer.amazon.com/docs/fire-tablets/fire-os-7) (basiert auf Android 9) passt ebenfalls.
- Fire OS 6 (basiert auf Android 7.1) oder älter: Workbench VPN benötigt Android 8 oder neuer und lässt sich nicht installieren. Nutzen Sie stattdessen einen WLAN-Proxy über ein [Handy](share-from-phone.de.md) oder einen [Computer](tv-console-router.de.md) oder einen [Router](home-router.de.md).

## Android-App unter Fire OS 7+ installieren

1. Öffnen Sie den Silk Browser auf dem Tablet, gehen Sie auf die [Downloadseite](https://proxyworkbench.com/download.de.html#android) und laden Sie die `.apk`-Datei für `ARM64` herunter. Wenn sie sich nicht installieren lässt, probieren Sie `ARMv7`.
2. Öffnen Sie **Einstellungen → Sicherheit & Datenschutz → Apps unbekannter Herkunft** (oder Unbekannte Apps installieren).
3. Erlauben Sie dem Silk Browser (oder der Dateien-App, mit der Sie die `.apk`-Datei öffnen), Apps zu installieren.
4. Öffnen Sie die heruntergeladene `.apk`-Datei und tippen Sie auf **Installieren**.
5. Kehren Sie zur Einstellung aus Schritt 2 zurück und schalten Sie die Berechtigung wieder aus.
6. Öffnen Sie Workbench VPN, tippen Sie auf **Los geht’s**, dann auf **Verbinden**, und bestätigen Sie die VPN-Abfrage.

Kostenlose Server gehören Fremden, die sehen können, welche Websites Sie besuchen. Vermeiden Sie darüber Online-Banking und Passwörter ([Wie sicher ist das?](is-it-safe.de.md)).

## Wenn es nicht geklappt hat

- **„Beim Parsen des Pakets ist ein Problem aufgetreten.“** Meist läuft auf dem Tablet Fire OS 6 oder älter (Android 7.1 oder älter), oder der Download ist unvollständig. Löschen Sie die Datei und prüfen Sie zuerst Ihre Fire-OS-Version.
- Fehler zur falschen Architektur. Probieren Sie die `.apk`-Datei für `ARMv7` von derselben Downloadseite.
- Warnung vor einem unbekannten Entwickler. Außerhalb des Amazon Appstore ist das normal. Nennt eine Warnung Schadsoftware oder einen Virus, brechen Sie ab und schalten Sie keine Sicherheitsprüfungen aus.
- Sie brauchen eine andere Möglichkeit. Teilen Sie das VPN über einen WLAN-Proxy von einem [Computer](tv-console-router.de.md) oder einem [Android-Handy](share-from-phone.de.md).

Funktioniert etwas nicht? Fragen Sie eine KI oder schreiben Sie dem Projekt auf [Telegram](https://t.me/david1799) oder [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
