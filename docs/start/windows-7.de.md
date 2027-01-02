---
layout: guide
lang: de
title: "Windows 7: VPN von einem neueren Computer teilen"
description: "Leiten Sie den Browser eines Windows-7-PCs über Proxy Workbench auf einem neueren Computer zu Hause."
entrance: open
order: 40
---

# Windows 7: VPN von einem neueren Computer teilen

[English](windows-7.md)

Proxy Workbench läuft nicht unter Windows 7. Ein älterer Windows-7-Computer kann stattdessen das VPN eines neueren Computers im selben Heimnetz mitbenutzen.

1. Öffnen Sie Proxy Workbench auf einem neueren Windows-, macOS- oder Linux-Computer im selben Heimnetz, gehen Sie zu **Internet** und klicken Sie auf **Verbinden**.
2. Öffnen Sie **Alle Wege und Einstellungen → Telefon, Fernseher, Konsole oder Router verbinden → Fernseher und Konsole → Konsole oder Fernseher mit Proxy-Einstellung** und klicken Sie dann auf **Adresse und Port anzeigen**. Notieren Sie **Adresse** und **Port** (meist `8888`, `8080` oder `3128`).
3. Verbinden Sie den Windows-7-PC mit demselben Heimrouter (WLAN oder Kabel, kein Gastnetzwerk).
4. Öffnen Sie unter Windows 7 **Systemsteuerung → Netzwerk und Internet → Internetoptionen → Verbindungen → LAN-Einstellungen**.
5. Aktivieren Sie **Proxyserver für LAN verwenden**, geben Sie **Adresse** und **Port** vom neueren Computer ein, aktivieren Sie **Proxyserver für lokale Adressen umgehen** und klicken Sie zweimal auf **OK**.
6. Öffnen Sie eine Website unter Windows 7 (beim ersten Mal klappt es vielleicht noch nicht), klicken Sie auf dem neueren Computer auf **Ja, erlauben** und laden Sie die Seite neu.

Im Januar 2020 [beendete Microsoft die Sicherheitsupdates für Windows 7](https://learn.microsoft.com/en-us/lifecycle/products/windows-7). Nutzen Sie Windows 7 nicht für Online-Banking, E-Mail-Passwörter oder sensible Konten und senden Sie keine Anmeldedaten über kostenlose Server von Fremden ([Wie sicher ist das?](is-it-safe.de.md)).

Manche Programme ignorieren die Windows-LAN-Proxy-Einstellungen. Wählen Sie in Firefox **Proxy-Einstellungen des Systems verwenden** oder tragen Sie dieselbe Adresse und denselben Port ein. Wenn der neuere Computer ausgeschaltet ist oder die Freigabe beendet wird, deaktivieren Sie unter Windows 7 **Proxyserver für LAN verwenden**, damit der PC wieder ins Internet kommt.

## Wenn es nicht geklappt hat

- **Der neuere Computer fragt nicht nach Erlaubnis.** Prüfen Sie, ob beide PCs im selben Netz sind und nicht im Gastnetzwerk. Wenn die Firewall des neueren PCs nach eingehenden Verbindungen fragt, erlauben Sie diese.
- **Zuerst hat es funktioniert, nach einem Neustart aber nicht mehr.** Ihr Router hat dem neueren Computer vielleicht eine neue Adresse gegeben. Prüfen Sie die Seite und aktualisieren Sie die Adresse unter Windows 7.
- **Kein Internet nach dem Beenden.** Deaktivieren Sie **Proxyserver für LAN verwenden** in den **LAN-Einstellungen** von Windows 7.

Funktioniert etwas nicht? Fragen Sie eine KI oder schreiben Sie dem Projekt auf [Telegram](https://t.me/david1799) oder [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
