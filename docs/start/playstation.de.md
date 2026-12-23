---
layout: guide
lang: de
title: "PlayStation: PS5 und PS4 mit VPN"
description: "Geben Sie die Adresse und den Port eines Android-Handys oder Computers in den Netzwerkeinstellungen der PlayStation ein."
entrance: open
order: 18.1
---

# PlayStation: PS5 und PS4 mit VPN

[English](playstation.md)

Auf einer PlayStation lässt sich keine VPN-App installieren, aber in den Netzwerkeinstellungen können Sie einen Proxy einrichten. Dafür eignet sich ein Android-Handy oder Computer im selben Heimnetzwerk.

**Die benötigte Schaltfläche: VPN mit einem Fernseher teilen** (Android)

## Mit einem Android-Handy

1. Verbinden Sie **Workbench VPN** auf dem Handy über einen Server. Ohne Server lässt sich die Verbindung nicht teilen. So installieren Sie die App: [Android](phone-android.de.md).
2. Öffnen Sie **Mehr → VPN mit einem Fernseher teilen** und tippen Sie auf **Teilen einschalten**. Auf dem Bildschirm sehen Sie eine Adresse und einen Port. Lassen Sie diese Seite geöffnet.
3. Verbinden Sie die PlayStation mit demselben WLAN, mit dem Hotspot des Handys oder per LAN-Kabel mit demselben Heimrouter.
4. Öffnen Sie die Proxy-Einstellungen auf der Konsole:
   - Öffnen Sie auf der PS5 **Einstellungen → Netzwerk → Einstellungen → Internetverbindung einrichten**, wählen Sie Ihr Netzwerk, drücken Sie die Options-Taste am Controller, öffnen Sie **Erweiterte Einstellungen** und suchen Sie **Proxy-Server**.
   - Öffnen Sie auf der PS4 **Einstellungen → Netzwerk → Internetverbindung einrichten**, wählen Sie **WLAN** oder **LAN-Kabel** und dann **Benutzerdefiniert**. Lassen Sie IP-Adresse, DHCP, DNS und MTU auf automatisch oder wählen Sie „Nicht angeben“, bis **Proxy-Server** erscheint.
   - Wenn eine Bezeichnung nach einem Systemupdate anders lautet, öffnen Sie die Einstellungen des gespeicherten Netzwerks und suchen Sie nach **Proxy-Server**.
5. Wählen Sie **Verwenden** und geben Sie die Adresse und den Port vom Handy ein. Auf der PlayStation gibt es keine Felder für Benutzername oder Passwort.
6. Starten Sie **Internetverbindung testen**. Das Handy fragt, ob das Gerät Ihnen gehört. Tippen Sie auf **Ja, zulassen**. Starten Sie den Test auf der PlayStation erneut.

## Mit einem Computer

1. Öffnen Sie Proxy Workbench auf dem Computer und wählen Sie links **Internet**. Sie haben die App noch nicht? [Laden Sie sie herunter](https://davidvoitenko.github.io/proxy-workbench/download.de.html) und [öffnen Sie sie sicher](../program/download-warnings.md#if-your-system-warns-about-a-download). Klicken Sie auf **Verbinden**.
2. Klicken Sie auf **Telefon und andere Geräte**, dann auf **Fernseher und Konsole**, **Konsole oder Fernseher mit Proxy-Einstellung** und **Adresse und Port anzeigen**.
3. Geben Sie diese Adresse und den Port auf der PS5 oder PS4 im selben Menü unter **Proxy-Server** ein.
4. Starten Sie den Internettest auf der PlayStation. Klicken Sie am Computer auf **Erlauben** und wiederholen Sie dann den Test auf der Konsole.

## Was über die Verbindung läuft und wie Sie zurückwechseln

- PlayStation Store, Video-Apps und Spieledownloads laufen über das VPN.
- Online-Spiele nutzen meist UDP und umgehen den Proxy. Dafür brauchen Sie einen Router mit [eigenem Server](i-have-a-key.de.md). Mehr dazu: [Fernseher, Konsole oder Router](tv-console-router.de.md).
- Die Freigabe auf dem Handy gilt nur für die aktuelle Sitzung. Wenn das VPN oder WLAN ausfällt, wird die Freigabe automatisch beendet.
- Wenn die Freigabe endet oder der Computer ausgeschaltet ist, hat die PlayStation kein Internet. Stellen Sie **Proxy-Server** im selben Netzwerkmenü auf **Nicht verwenden**.

## Wenn es nicht geklappt hat

- **Das Handy oder der Computer fragt nicht nach.** Die Konsole muss im selben Heimnetzwerk sein. In einem Gastnetzwerk sind Geräte voneinander getrennt. Erlauben Sie eingehende Verbindungen, wenn der Computer danach fragt.
- **Es ging erst und dann nicht mehr.** Der Router hat dem Handy oder Computer möglicherweise eine neue Adresse zugewiesen, oder die Freigabe auf dem Handy wurde beendet. Prüfen Sie die Adresse und geben Sie sie erneut ein.
- **Der Store öffnet sich, aber das Online-Spiel nicht.** Spieledaten über UDP umgehen den Proxy. Für Online-Spiele brauchen Sie einen Router.

Funktioniert etwas nicht? Fragen Sie eine KI oder [schreiben Sie an das Projekt](https://github.com/DavidVoitenko/proxy-workbench/discussions).
