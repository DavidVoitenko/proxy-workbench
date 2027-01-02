---
layout: guide
lang: de
title: "Nintendo Switch und Switch 2 über ein VPN"
description: "Geben Sie die Adresse und den Port eines Android-Handys oder Computers in den Netzwerkeinstellungen der Switch ein."
entrance: open
order: 18
---

# Nintendo Switch und Switch 2 über ein VPN

[English](nintendo-switch.md)

Auf der Nintendo Switch und Switch 2 lässt sich keine VPN-App installieren, aber in den Netzwerkeinstellungen können Sie einen Proxy einrichten. Ein Proxy ist eine Adresse Ihres Handys oder Computers, über die der Webdatenverkehr der Konsole durch das VPN läuft.

**Das brauchen Sie:** eine Nintendo Switch oder Switch 2 und ein Android-Handy oder einen Computer im selben heimischen WLAN oder im Hotspot des Handys (oder per Kabel mit demselben Router verbunden). In einem Gast-WLAN sind die Geräte voneinander getrennt, daher funktioniert es dort nicht.

**Die benötigte Schaltfläche: VPN teilen** (Android)

## Mit einem Android-Handy

1. Verbinden Sie **Workbench VPN** auf dem Handy über einen Server. Im Modus ohne Server lässt sich die Verbindung nicht teilen. So installieren Sie die App: [Android](phone-android.de.md).
2. Tippen Sie auf der Startseite auf **VPN mit dem Fernseher teilen** (oder öffnen Sie **Mehr → VPN teilen**) und tippen Sie auf **Teilen einschalten**. Lassen Sie diese Seite geöffnet: **Adresse** und **Port** stehen direkt unter den Schritten (der Port ist meistens `8899`).
3. Verbinden Sie die Switch oder Switch 2 mit demselben WLAN, mit dem Hotspot des Handys oder per LAN-Kabel mit demselben Router.
4. Öffnen Sie die Proxy-Einstellungen ([Nintendo-Anleitung](https://en-americas-support.nintendo.com/app/answers/detail/a_id/22411)): HOME-Menü → Systemeinstellungen → Internet → Interneteinstellungen. Wählen Sie bei WLAN Ihr Netzwerk unter Registrierte Netzwerke; auf der Switch 2 mit LAN über das Dock wählen Sie Kabelverbindung unter Gespeicherte Netzwerke. Wählen Sie Einstellungen ändern → Proxy-Einstellungen → Ein.
5. Geben Sie die Adresse des Handys unter **Server** und den Port unter **Port** ein. Lassen Sie **Automatische Authentifizierung** auf **Aus** (Benutzername und Passwort bleiben leer). Wählen Sie **Speichern** und dann **OK**.
6. Verbinden Sie die Konsole mit dem Netzwerk oder starten Sie **Verbindung testen**. Das Handy fragt, ob das Gerät Ihnen gehört: Tippen Sie auf **Ja, zulassen**. Starten Sie **Verbindung testen** auf der Konsole erneut.

**So sehen Sie, dass es funktioniert:** **Verbindung testen** ist erfolgreich, die Adresse der Konsole erscheint auf dem Handy unter **Zugelassene Geräte**, und Nintendo eShop oder Videos werden über einen Server im gewählten VPN-Land geöffnet.

## Mit einem Computer

1. Öffnen Sie Proxy Workbench auf dem Computer und wählen Sie links **Internet**. Sie haben die App noch nicht? [Laden Sie sie herunter](https://proxyworkbench.com/download.de.html) und [öffnen Sie sie sicher](../program/download-warnings.md#if-your-system-warns-about-a-download). Klicken Sie auf **Verbinden**.
2. Klicken Sie auf **Alle Wege und Einstellungen → Telefon, Fernseher, Konsole oder Router verbinden**, dann auf **Fernseher und Konsole**, **Konsole oder Fernseher mit Proxy-Einstellung** und **Adresse und Port anzeigen**. **Adresse** und **Port** erscheinen auf dieser Seite (der Port ist meistens `8888`, `8080` oder `3128`). In einem öffentlichen WLAN ohne Passwort fragt die App zuerst nach, weil auch Fremde dieses Netzwerk nutzen.
3. Geben Sie diese Adresse und den Port auf der Switch oder Switch 2 unter **Proxy-Einstellungen** ein, lassen Sie **Automatische Authentifizierung** auf **Aus** und wählen Sie **Speichern**, dann **OK**.
4. Starten Sie **Verbindung testen** auf der Konsole. Klicken Sie am Computer auf **Ja, erlauben** und wiederholen Sie dann **Verbindung testen**.

**So sehen Sie, dass es funktioniert:** Der Computer zeigt neben der Konsolenadresse **Funktioniert über diesen Computer.** an, und **Verbindung testen** ist erfolgreich.

Unter Windows 11 24H2 oder neuer können Sie das VPN auch direkt über ein temporäres WLAN teilen, ohne Proxy-Einstellungen einzugeben: Starten Sie Proxy Workbench als Administrator, verbinden Sie sich über einen Server mit **Ganzer Computer** und **Meine Adresse immer verbergen**, klicken Sie unter **Fernseher und Konsole** auf **VPN über WLAN teilen**, verbinden Sie die Switch oder Switch 2 mit diesem WLAN und stellen Sie DNS manuell auf `1.1.1.1` und `1.0.0.1`. So laufen auch UDP-Verbindungen (Online-Spiele und Sprachchat) über das VPN, und bei einem Verbindungsabbruch wird direktes Internet gesperrt. Zum Beenden klicken Sie auf **WLAN-Freigabe beenden und Einstellungen wiederherstellen**.

## Was über die Verbindung läuft und wie Sie zurückwechseln

- Nintendo eShop, Updates, Downloads und Videos laufen über das VPN (nur TCP).
- Online-Spiele nutzen meist UDP und laufen am Proxy vorbei. Dafür brauchen Sie einen Router mit [eigenem Server](i-have-a-key.de.md) oder das oben beschriebene temporäre WLAN unter Windows 11 24H2+. Mehr dazu: [Fernseher, Konsole oder Router](tv-console-router.de.md).
- Die Freigabe auf dem Android-Handy gilt nur für diese Sitzung. Wenn das VPN oder WLAN ausfällt, wird die Freigabe automatisch beendet. Tippen Sie neben dem Gerät auf **Trennen** oder auf **Teilen ausschalten**, um sie zu beenden.
- Auf dem Computer bleibt der Zugriff nach einem Neustart im selben Heimnetzwerk gespeichert (bis zu 8 Geräte gleichzeitig). Wählen Sie neben dem Gerät **Entfernen** oder **Für alle ausschalten**, um den Zugriff zu beenden.
- Wenn die Freigabe endet oder der Computer ausgeschaltet ist, hat die Konsole kein Internet. Stellen Sie **Proxy-Einstellungen** auf **Aus** und wählen Sie **Speichern**.

## Wenn es nicht geklappt hat

- **Das Handy oder der Computer fragt nicht nach.** Die Konsole muss im selben Heimnetzwerk sein, nicht in einem Gast-WLAN. Erlauben Sie eingehende Verbindungen, wenn die Firewall des Computers danach fragt.
- **Es ging erst und dann nicht mehr.** Der Router hat dem Handy oder Computer möglicherweise eine neue Adresse zugewiesen, oder die Freigabe auf dem Handy wurde beendet. Prüfen Sie den Bildschirm erneut und geben Sie die aktuelle Adresse und den Port ein.
- **eShop öffnet sich, aber das Online-Spiel nicht.** Spieledaten über UDP laufen am Proxy vorbei. Für Online-Spiele brauchen Sie einen Router mit eigenem Server.
- **Kein Internet nach dem Ausschalten der Freigabe.** Stellen Sie **Proxy-Einstellungen** auf der Switch oder Switch 2 auf **Aus** und speichern Sie.

Funktioniert etwas nicht? Fragen Sie eine KI oder schreiben Sie dem Projekt auf [Telegram](https://t.me/david1799) oder [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
