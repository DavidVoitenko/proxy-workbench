---
layout: guide
lang: de
title: "VPN auf dem iPhone automatisch starten: fremdes WLAN und gewählte Apps"
description: "So schalten Sie das VPN auf einem iPhone mit Kurzbefehlen und Bei Bedarf verbinden automatisch ein und was unser Konfigurationsprofil-Generator unterstützt."
entrance: open
order: 14.1
---

# VPN auf dem iPhone automatisch starten: fremdes WLAN und gewählte Apps

[English](iphone-auto-vpn.md)

Ohne Computer kann Ihr iPhone das VPN automatisch einschalten, wenn Sie eine ausgewählte App öffnen oder das Heim-WLAN verlassen. Dafür nutzen Sie Apples App **Kurzbefehle** ([Apple](https://support.apple.com/guide/shortcuts/apdfbdbd7123/ios)) und [Karing](https://apps.apple.com/app/id6472431552). Um das VPN dauerhaft aktiv zu halten, nutzen Sie in iOS **Bei Bedarf verbinden** ([Apple](https://support.apple.com/guide/platform-support/sup7e57396ba/web)).

## Bei einer gewählten App

Hiddify hat keine Kurzbefehle-Aktion, um den Tunnel von außerhalb der App zu starten. Nutzen Sie daher **Karing**. Verbinden Sie sich zuerst einmal manuell in Karing, damit iOS die VPN-Konfiguration speichert.

1. Öffnen Sie **Kurzbefehle** und wechseln Sie zum Tab **Automation**.
2. Tippen Sie auf **+** und wählen Sie **App**.
3. Wählen Sie die gewünschte App, lassen Sie **Wird geöffnet** ausgewählt, wählen Sie **Sofort ausführen** und tippen Sie auf **Weiter**.
4. Tippen Sie auf **Neue leere Automation**, suchen Sie nach **Karing**, fügen Sie die VPN-Schalter-Aktion hinzu und stellen Sie **ON** auf ein.
5. Tippen Sie auf **Fertig**. Um das VPN beim Schließen der App auszuschalten, erstellen Sie eine zweite Automation mit **Wird geschlossen** und schalten Sie den Schalter aus.

Auf manchen iOS-Versionen aktualisiert Karings Kurzbefehle-Schalter den Status nicht zuverlässig: Tippen Sie dann direkt in Karing auf den Schild.

## In einem fremden WLAN

Kurzbefehle reagiert auf benannte Netzwerke statt auf jedes unbekannte WLAN. Wählen Sie daher Ihr Heimnetzwerk:

1. Öffnen Sie in **Kurzbefehle** **Automation → + → WLAN** ([Apple](https://support.apple.com/guide/shortcuts/apdfbdbd7123/ios)).
2. Wählen Sie Ihr Heimnetzwerk, wählen Sie das Trennen von diesem Netz, wählen Sie **Sofort ausführen** und fügen Sie die Aktion von **Karing** zum Einschalten des VPNs hinzu.
3. Erstellen Sie eine zweite Automation, die **Karing** ausschaltet, wenn Sie sich mit Ihrem Heimnetzwerk verbinden.

Um das VPN dauerhaft verbunden zu halten, öffnen Sie **Einstellungen → VPN**, tippen Sie neben **Karing** auf das „i“ und schalten Sie **Bei Bedarf verbinden** ein (oder **Always keep connected** in Karing).

Wenn sich das VPN immer wieder selbst einschaltet und Sie das stoppen möchten, siehe [Beliebiges VPN ausschalten oder entfernen](turn-off-vpn.de.md).

Funktioniert etwas nicht? Fragen Sie eine KI oder schreiben Sie dem Projekt auf [Telegram](https://t.me/david1799) oder [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
