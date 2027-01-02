---
layout: guide
lang: de
title: "Safari auf einem Mac über Proxy Workbench nutzen"
description: "Leiten Sie Safari über die macOS-Systemproxy-Einstellungen durch Proxy Workbench, ohne Browser-Erweiterung."
entrance: open
order: 41
---

# Safari auf einem Mac über Proxy Workbench nutzen

[English](safari-mac.md)

Sie nutzen Safari auf einem Mac und möchten den Browser über Proxy Workbench leiten, weil unsere Browser-Erweiterung in Chrome und Firefox funktioniert, aber nicht in Safari.

Brauchen Sie die App noch? [Installieren Sie sie auf Ihrem Mac](mac.md).

1. Öffnen Sie Proxy Workbench auf Ihrem Mac, wählen Sie links **Internet** und klicken Sie auf **Verbinden**.
2. Warten Sie auf **Sie sind verbunden** oder **Eingeschaltet, ohne Server**. Im Standardmodus **Browser und die meisten Programme** richtet Proxy Workbench den HTTP- und HTTPS-Proxy von macOS für Ihren aktiven Netzwerkdienst ein, und Safari nutzt ihn automatisch ([Apple-Proxy-Einstellungen](https://support.apple.com/guide/mac-help/mchlp2591/mac)).
3. Wenn macOS nach Ihrem Administratorpasswort fragt, um die Netzwerkproxy-Einstellungen zu ändern, bestätigen Sie dies im Systemfenster.
4. Öffnen Sie Safari und prüfen Sie, welche Adresse Websites sehen ([Geschwindigkeit und Adresse prüfen](check-connection.de.md)). Zeigt die App **Eingeschaltet, ohne Server**, sehen Websites weiterhin Ihre eigene Adresse.
5. Wenn Sie fertig sind, klicken Sie in der App oder in der Mac-Menüleiste neben der Uhr auf **Trennen**. Proxy Workbench stellt die vorherigen macOS-Proxy-Einstellungen wieder her.

Geben Sie keine Passwörter ein und öffnen Sie kein Online-Banking über kostenlose Server von Fremden ([Wie sicher ist das?](is-it-safe.de.md)).

## Wenn es nicht geklappt hat

- **Safari ignoriert den Proxy oder zeigt Ihr altes Land.** Prüfen Sie [iCloud Privat-Relay](https://support.apple.com/en-us/102602) unter **Systemeinstellungen → Apple-Account → iCloud → Privat-Relay** und pausieren Sie es, solange Sie Proxy Workbench nutzen, oder schalten Sie [**Ganzer Computer**](whole-computer.de.md) ein.
- **Sie möchten prüfen, was macOS übernommen hat.** Öffnen Sie in Safari **Safari → Einstellungen → Erweitert → Proxys → Einstellungen ändern** ([Apple](https://support.apple.com/guide/mac-help/mchlp2591/mac)).
- **Ein anderes VPN ist bereits eingeschaltet.** Trennen Sie es oder folgen Sie der Anleitung [Ein anderes VPN beim Surfen eingeschaltet lassen](../vpn/connection-control.md#keep-another-vpn-on-while-browsing).
- **Kein Internet nach einem Absturz.** Öffnen Sie Proxy Workbench erneut, damit die Einstellungen wiederhergestellt werden, oder lesen Sie [Internet nach einem VPN reparieren](fix-internet.de.md).

Funktioniert etwas nicht? Fragen Sie eine KI oder schreiben Sie dem Projekt auf [Telegram](https://t.me/david1799) oder [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
