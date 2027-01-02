---
layout: guide
lang: de
title: "Fire TV Stick: unsere VPN-App installieren"
description: "Installieren Sie Workbench VPN auf einem Fire TV mit Fire OS 7 oder neuer, bedienen Sie es mit der Fernbedienung und entfernen Sie es."
entrance: open
order: 20.6
---

# Fire TV Stick: unsere VPN-App installieren

[English](fire-tv.md)

**Diesen Knopf brauchen Sie: Verbinden**

## Passt es zu meinem Fire TV

Öffnen Sie Einstellungen → Mein Fire TV (oder Gerät & Software) → Info und suchen Sie die Systemversion.

- **Fire OS 7 oder neuer:** Die App lässt sich installieren. Laut [Amazons Liste](https://developer.amazon.com/docs/device-specs/device-specifications-fire-tv-streaming-media-player.html) zählen dazu Fire TV Stick 4K (2023), 4K Max (2023) und 4K Plus (2025). Auch der Stick der 3. Generation, Stick Lite und der erste 4K Max passen.
- **Fire OS 6 oder älter:** Sie lässt sich nicht installieren, weil unsere App Android 8 braucht und [Fire OS 6 Android 7.1 ist](https://developer.amazon.com/docs/fire-tv/fire-os-overview.html).
- **Vega OS:** Unsere Android-Datei lässt sich dort nicht installieren. Solche Sticks sind zum Beispiel 4K Select und die Sticks von 2026, siehe [die Liste](https://developer.amazon.com/docs/device-specs/device-specifications-fire-tv-streaming-media-player.html).

Wenn Ihr Gerät nicht passt, nutzen Sie ein HDMI-Kabel vom Computer oder einen [Router mit Ihrem eigenen Server](tv-console-router.de.md#für-erfahrene-ein-router).

## Unsere Android-App installieren

1. Öffnen Sie Einstellungen → Mein Fire TV → Info, wählen Sie den Gerätenamen aus und drücken Sie 7-mal die mittlere Taste. Die Entwickleroptionen erscheinen.
2. Installieren Sie im Amazon Appstore eine App, die Dateien per Adresse herunterlädt, zum Beispiel Downloader.
3. Erlauben Sie in den Entwickleroptionen [Apps unbekannter Herkunft](https://developer.amazon.com/docs/fire-tv/connecting-adb-to-device.html) (oder Unbekannte Apps installieren) für diese App.
4. Öffnen Sie darin die [Downloadseite](https://proxyworkbench.com/download.de.html) und nehmen Sie die Datei `android-armv7.apk` ([welche Datei](../phone/personal-vpn-android.md#which-file-to-take)). Wenn der Fire TV sie ablehnt, nehmen Sie `android-arm64.apk`.
5. Installieren Sie sie, öffnen Sie **Workbench VPN** und schalten Sie die Berechtigung aus Schritt 3 wieder aus.
6. Drücken Sie **Verbinden**, wählen Sie **Verstanden, verbinden** (auch Server von Fremden) oder **Ohne Server anderer**, und stimmen Sie der VPN-Anfrage zu.

Geben Sie über Server von Fremden keine Passwörter ein und öffnen Sie kein Online-Banking.

## Die Fernbedienung in unserer Android-App

- Die Pfeiltasten bewegen die helle Umrandung, die mittlere Taste bestätigt, Zurück bringt Sie zur vorherigen Seite.
- Drücken Sie unterhalb der letzten Zeile nach unten, um **Start**, **Länder** und **Mehr** zu erreichen.
- Ein Fernseher hat keine Kamera: Ein QR-Code Ihres eigenen Servers lässt sich dort nicht scannen.
- Wenn die App meldet, dass Android kein Berechtigungsfenster gezeigt hat, kann das VPN nicht starten. Schalten Sie ein anderes dauerhaft aktiviertes VPN aus; hilft das nicht, nutzen Sie das Kabel oder den Router.

## Die App entfernen

Drücken Sie **Trennen** und öffnen Sie dann auf dem Fire TV Einstellungen → Anwendungen → Installierte Anwendungen verwalten → Workbench VPN → [Deinstallieren](https://www.amazon.com/gp/help/customer/display.html?nodeId=G45H7PUWXUSTAY48).

Funktioniert etwas nicht? Fragen Sie eine KI oder schreiben Sie dem Projekt auf [Telegram](https://t.me/david1799) oder [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
