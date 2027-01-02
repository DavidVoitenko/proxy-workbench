---
layout: guide
lang: de
title: "PlayStation: PS5 und PS4 über ein VPN"
description: "Geben Sie die Adresse und den Port eines Android-Handys oder Computers in den Netzwerkeinstellungen der PlayStation ein."
entrance: open
order: 17
---

# PlayStation: PS5 und PS4 über ein VPN

[English](playstation.md)

Auf einer PlayStation lässt sich keine VPN-App installieren, aber Sie können einen Proxy einrichten ([Sony-Anleitung](https://www.playstation.com/en-us/support/connectivity/internet-connect-playstation/)). Die PlayStation unterstützt keine reinen IPv6-Netzwerke.

**Was Sie brauchen:** eine PS5 oder PS4 und ein Android-Handy oder einen Computer, die mit demselben Heim-Wi-Fi oder Handy-Hotspot verbunden sind (oder per Kabel mit demselben Router). In einem Gast-Wi-Fi sind die Geräte voneinander getrennt, daher funktioniert es dort nicht.

**Die benötigte Schaltfläche: VPN teilen** (Android)

## Mit einem Android-Handy

1. Verbinden Sie **Workbench VPN** auf dem Handy über einen Server. Im direkten Umgehungsmodus lässt sich die Verbindung nicht teilen. So installieren Sie die App: [Android](phone-android.de.md).
2. Öffnen Sie **Mehr → VPN teilen** und tippen Sie auf **Teilen einschalten**. Lassen Sie diese Seite geöffnet: **Adresse** und **Port** stehen direkt unter den Schritten (der Port ist normalerweise `8899`).
3. Verbinden Sie die PlayStation mit demselben Wi-Fi, mit dem Hotspot des Handys oder per LAN-Kabel mit demselben Heimrouter.
4. Öffnen Sie die Proxy-Einstellungen auf der Konsole:
   - PS5: Einstellungen → Netzwerk → Einstellungen → Internetverbindung einrichten. Markieren Sie Ihr Netzwerk, drücken Sie Options am Controller, wählen Sie Erweiterte Einstellungen und dann Proxy-Server.
   - PS4: Einstellungen → Netzwerk → Internetverbindung einrichten → Benutzerdefiniert (lassen Sie IP, DHCP, DNS und MTU auf Automatisch, bis Proxy-Server erscheint).
5. Stellen Sie Proxy-Server auf Verwenden und füllen Sie genau diese Felder aus: Adresse (aus **Adresse** auf dem Handy oder Computer) und Portnummer (aus **Port**). Es gibt keine Felder für Benutzername oder Passwort. Wählen Sie Fertig.
6. Starten Sie auf der Konsole Internetverbindung testen. Das Handy fragt, ob das Gerät Ihnen gehört: Tippen Sie auf **Ja, zulassen**. Starten Sie Internetverbindung testen erneut.

**So erkennen Sie, dass es funktioniert:** Der Verbindungstest auf der PlayStation ist erfolgreich, die Konsolenadresse erscheint auf dem Handy unter **Zugelassene Geräte**, und der Store oder ein Video wird im VPN-Land geöffnet.

## Mit einem Computer

1. Öffnen Sie Proxy Workbench auf dem Computer und wählen Sie links **Internet**. Sie haben die App noch nicht? [Laden Sie sie herunter](https://proxyworkbench.com/download.de.html) und [öffnen Sie sie sicher](../program/download-warnings.md#if-your-system-warns-about-a-download). Klicken Sie auf **Verbinden**.
2. Klicken Sie auf **Alle Wege und Einstellungen → Telefon, Fernseher, Konsole oder Router verbinden**, dann auf **Fernseher und Konsole**, **Konsole oder Fernseher mit Proxy-Einstellung** und **Adresse und Port anzeigen**. Auf dieser Seite erscheinen **Adresse** und **Port** (meist ist der Port `8888`, `8080` oder `3128`). In einem öffentlichen Wi-Fi ohne Passwort fragt die App zuerst nach, weil auch Fremde dieses Netzwerk nutzen.
3. Geben Sie diese Adresse und den Port auf der PS5 oder PS4 im selben Proxy-Server-Menü ein und wählen Sie Verwenden.
4. Starten Sie auf der PlayStation Internetverbindung testen. Klicken Sie am Computer auf **Ja, erlauben** und wiederholen Sie Internetverbindung testen auf der Konsole.

**So erkennen Sie, dass es funktioniert:** Neben der Konsolenadresse zeigt der Computer **Funktioniert über diesen Computer.** an, und der PlayStation-Test ist erfolgreich.

Unter Windows 11 24H2 oder neuer können Sie das VPN selbst auch über ein temporäres WLAN ohne Proxy-Einstellung teilen: Starten Sie Proxy Workbench als Administrator, verbinden Sie sich über einen Server mit **Ganzer Computer** und **Meine Adresse immer verbergen**, klicken Sie unter **Fernseher und Konsole** auf **VPN über WLAN teilen**, verbinden Sie die PlayStation mit diesem Netzwerk und stellen Sie DNS manuell auf `1.1.1.1` und `1.0.0.1` ein. Damit wird auch UDP übertragen (Online-Spiele und Sprachchat), und bei einem Verbindungsabbruch des VPN wird der direkte Internetzugang blockiert. Zum Beenden klicken Sie auf **WLAN-Freigabe beenden und Einstellungen wiederherstellen**.

## Was über die Verbindung läuft und wie Sie zurückwechseln

- PlayStation Store, Video-Apps und Spieledownloads laufen über das VPN (nur TCP).
- Online-Spiele nutzen meist UDP und umgehen den Proxy. Dafür brauchen Sie [Ihren eigenen Server](i-have-a-key.de.md) auf einem Router, das oben beschriebene temporäre WLAN unter Windows 11 24H2+ oder ein [VPN für das ganze Zuhause](home-gateway.de.md) auf einem per Kabel verbundenen Linux-Computer mit eigenem Server (kostenlose Server eignen sich für Store, Video und Downloads, nicht für Online-Spiele mit Freunden). Siehe [Fernseher, Konsole oder Router](tv-console-router.de.md).
- Auf dem Android-Handy gilt die Freigabe nur für die aktuelle Sitzung. Wenn das VPN oder Wi-Fi ausfällt, wird das Teilen automatisch beendet. Tippen Sie neben dem Gerät auf **Trennen** oder auf **Teilen ausschalten**, um es zu beenden.
- Auf dem Computer bleibt der Zugriff nach einem Neustart im selben Heimnetzwerk gespeichert (bis zu 8 Geräte gleichzeitig). Klicken Sie neben dem Gerät auf **Entfernen** oder auf **Für alle ausschalten**, um ihn zu beenden.
- Wenn das Teilen endet oder der Computer ausgeschaltet ist, hat die PlayStation kein Internet. Öffnen Sie dasselbe Proxy-Server-Menü und stellen Sie es auf Nicht verwenden.

## Wenn es nicht geklappt hat

- **Das Handy oder der Computer fragt nicht nach.** Die Konsole muss im selben Heimnetzwerk sein, nicht in einem Gast-Wi-Fi. Erlauben Sie eingehende Verbindungen, wenn die Firewall des Computers danach fragt.
- **Es ging erst und dann nicht mehr.** Der Router hat dem Handy oder Computer möglicherweise eine neue Adresse zugewiesen, oder das Teilen auf dem Handy wurde beendet. Prüfen Sie den Bildschirm erneut und geben Sie die aktuelle Adresse und den Port auf der Konsole ein.
- **Der Store öffnet sich, aber das Online-Spiel nicht.** Spieledaten über UDP umgehen den Proxy. Für Online-Spiele brauchen Sie einen Router mit eigenem Server.
- **Kein Internet nach dem Beenden des Teilens.** Stellen Sie Proxy-Server auf der PlayStation wieder auf Nicht verwenden.

Funktioniert etwas nicht? Fragen Sie eine KI oder schreiben Sie dem Projekt auf [Telegram](https://t.me/david1799) oder [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
