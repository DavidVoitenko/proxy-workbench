---
layout: guide
lang: de
title: "VPN für ein Tablet: Android und iPad"
description: "Installieren Sie Workbench VPN auf einem Android-Tablet (Android 8 oder neuer) oder nutzen Sie auf einem iPad eine kostenlose App aus dem App Store mit unserer offenen Liste."
entrance: open
order: 3.5
---

# VPN für ein Tablet: Android und iPad

[English](tablet.md)

Ja, das funktioniert auf Tablets. Auf einem Android-Tablet (Android 8 oder neuer) läuft unsere kostenlose App **Workbench VPN** direkt. Ein iPad (iPadOS 15 oder neuer) verbindet sich über eine kostenlose App aus dem App Store mit unserer offenen Serverliste oder über einen Computer oder ein Android-Handy.

**Diesen Knopf brauchen Sie: Verbinden**

## Auf einem Android-Tablet

Sie brauchen Android 8 oder neuer und kein Konto.

1. Öffnen Sie auf dem Tablet die [Downloadseite](https://proxyworkbench.com/download.de.html#android) und tippen Sie auf die Android-Datei (`.apk`). Nehmen Sie zuerst `ARM64`; wenn das Tablet sie ablehnt, nehmen Sie `ARMv7` (oder `x86-64` auf einem Chromebook oder Emulator).
2. Öffnen Sie die heruntergeladene Datei. Erlauben Sie Ihrem Browser bei Nachfrage das Installieren von Apps und tippen Sie dann auf **Installieren**.
3. Öffnen Sie **Workbench VPN**, tippen Sie auf **Los geht’s** und dann auf **Verbinden**.
4. Wählen Sie **Verstanden, verbinden**, um kostenlose Server von Fremden einzuschließen, oder **Ohne Server anderer**, um sie zu überspringen.
5. Bestätigen Sie die Android-Anfrage für die VPN-Berechtigung ([Google](https://support.google.com/android/answer/9089766)).
6. Warten Sie auf **Verbunden** und schalten Sie danach in den Android-Einstellungen die Berechtigung zum Installieren unbekannter Apps für Ihren Browser wieder aus.

Hinweise zu Fehlern bei der Android-Installation (einschließlich Samsungs **Automatische Blockierung**), zur USB-Installation und zu weiteren Optionen finden Sie unter [Gesperrte Websites auf einem Android-Handy öffnen](phone-android.de.md#does-not-install).

## Auf einem iPad

Unsere eigene App steht nicht im App Store. Installieren Sie stattdessen eine kostenlose Drittanbieter-App (außerhalb dieses Projekts entwickelt) und fügen Sie unsere offene Serverliste hinzu, die alle 3 Stunden geprüft wird:

1. Installieren Sie **Hiddify Proxy & VPN** aus dem [App Store](https://apps.apple.com/app/id6596777532) (Entwickler Holistic Resilience, iPadOS 15.5 oder neuer). Fehlt sie in Ihrer Region, installieren Sie **Karing** aus dem [App Store](https://apps.apple.com/app/id6472431552) (Entwickler Supernova Nebula LLC, iPadOS 15.0 oder neuer).
2. Öffnen Sie die [Serverseite](https://proxyworkbench.com/servers.de.html) auf dem iPad und scrollen Sie zu **Länder**.
3. Für Hiddify tippen Sie in einer beliebigen Länderzeile außer Ihrem eigenen Land auf **Hiddify**, bestätigen **Profil hinzufügen?** → **OK** und tippen auf **Zum Verbinden tippen**. In Karing tippen Sie auf **Link kopieren** und importieren den Link wie in der [Anleitung für iPhone und iPad](iphone-without-computer.de.md#wenn-hiddify-nicht-in-ihrem-app-store-ist) beschrieben.
4. Erlauben Sie die VPN-Konfiguration, wenn iPadOS fragt ([Apple](https://support.apple.com/en-gb/guide/platform-support/sup7e57396ba/web)), und warten Sie auf **Verbunden**.

Sie können ein iPad auch [über einen Computer](phone-iphone.de.md) oder [über ein Android-Handy](android-hotspot-vpn.de.md) verbinden.

## Gut zu wissen

- Kostenlose Server gehören Fremden, und ihre Betreiber sehen, welche Websites Sie öffnen. Sie eignen sich für Websites und Videos, nicht für Passwörter, Online-Banking oder Dokumente. Siehe [Wie sicher ist das?](is-it-safe.de.md).
- Um Ihre eigenen Server zwischen Android-Geräten zu übertragen, nutzen Sie **Mehr → Auf ein anderes Handy übertragen** (funktioniert auch auf Tablets).
- Kostenlose Server kommen und gehen. Für eine stabile Verbindung jeden Tag fügen Sie [Ihren eigenen Server](i-have-a-key.de.md) oder [Ihren eigenen Proxy](own-proxy.de.md) hinzu.

Funktioniert etwas nicht? Fragen Sie eine KI oder schreiben Sie dem Projekt auf [Telegram](https://t.me/david1799) oder [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
