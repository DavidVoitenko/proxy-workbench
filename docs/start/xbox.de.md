---
layout: guide
lang: de
title: "Xbox mit VPN: Hotspot, Kabel oder Router"
description: "Eine Xbox hat keine Proxy-Einstellung. Es gibt drei Möglichkeiten: einen Windows-Hotspot, ein Kabel vom Computer oder einen Router."
entrance: open
order: 19
---

# Xbox mit VPN: Hotspot, Kabel oder Router

[English](xbox.md)

Xbox Series X|S und Xbox One haben in ihren Netzwerkeinstellungen keine Proxy-Einstellung. Unter **Einstellungen → Allgemein → Netzwerkeinstellungen → Erweiterte Einstellungen** gibt es nur IP, DNS, alternative MAC-Adresse, alternativen Port und QoS-Tags. Sie können dort keine Adresse und keinen Port von einem Handy oder Computer eingeben. Nutzen Sie einen Windows-Computer, auf dem das VPN für den ganzen Computer läuft, oder einen Router.

**Das brauchen Sie:** eine Xbox Series X|S oder Xbox One und entweder einen Windows-Computer mit Proxy Workbench oder einen Router mit eigenem Server.

**Die benötigte Schaltfläche: Ganzer Computer**

## Mobiler Hotspot auf einem Windows-Computer

Ab Windows 11 24H2 kann Proxy Workbench mit einem Klick ein vorübergehendes WLAN mit dem VPN starten:

1. Schließen Sie Proxy Workbench und starten Sie das Programm als Administrator.
2. Verbinden Sie sich über einen Server, schalten Sie **Ganzer Computer** und **Meine Adresse immer verbergen** ein und entfernen Sie alle App-Ausnahmen.
3. Öffnen Sie **Alle Wege und Einstellungen → Telefon, Fernseher, Konsole oder Router verbinden → Fernseher und Konsole** und klicken Sie auf **VPN über WLAN teilen**.
4. Verbinden Sie die Xbox mit dem angezeigten WLAN und dem neuen Passwort und stellen Sie DNS in den Netzwerkeinstellungen der Konsole manuell auf `1.1.1.1` und `1.0.0.1`.
5. Wenn Sie fertig sind, klicken Sie auf **WLAN-Freigabe beenden und Einstellungen wiederherstellen**. Stellen Sie auf der Xbox Ihre vorherigen DNS-Einstellungen wieder her. Solange das Teilen aktiv ist, stoppt ein Ausfall des VPNs den Datenverkehr der Konsole.

Auf älteren Windows-Versionen können Sie den eingebauten mobilen Hotspot von Hand ausprobieren:

1. Öffnen Sie Proxy Workbench unter Windows und wählen Sie links **Internet**. Sie haben die App noch nicht? [Laden Sie sie herunter](https://proxyworkbench.com/download.de.html) und [öffnen Sie sie sicher](../program/download-warnings.md#if-your-system-warns-about-a-download). Klicken Sie auf **Verbinden**.
2. Öffnen Sie **Alle Wege und Einstellungen** und schalten Sie **Ganzer Computer** ein. Klicken Sie auf **Ja**, wenn Windows um Erlaubnis fragt, und warten Sie auf **Alle Browser und Apps**. Siehe [Festlegen, was durch das VPN läuft](whole-computer.de.md).
3. Öffnen Sie unter Windows **Einstellungen → Netzwerk und Internet → Mobiler Hotspot**. Wählen Sie die Internetverbindung, die Sie teilen möchten, dann WLAN. Notieren Sie den Netzwerknamen und das Passwort und schalten Sie den mobilen Hotspot ein.
4. Drücken Sie auf der Xbox die Xbox-Taste, öffnen Sie **Profil und System → Einstellungen → Allgemein → Netzwerkeinstellungen** und verbinden Sie die Xbox mit diesem Windows-WLAN.

Bei manchen Windows-Versionen teilt der mobile Hotspot direkt den physischen WLAN- oder Ethernet-Adapter statt des VPN-Tunnels. Prüfen Sie, ob der Xbox Store oder Apps das VPN-Land erkennen. Wenn die Xbox weiterhin Ihre normale Adresse oder Region anzeigt, nutzen Sie ab Windows 11 24H2 die Schaltfläche oben, die Verbindung per Ethernet-Kabel oder einen Router weiter unten.

## Ethernet-Kabel von einem Windows-Computer

1. Verbinden Sie die Xbox über ein Ethernet-Kabel mit dem Windows-Computer. Lassen Sie **Ganzer Computer** in Proxy Workbench eingeschaltet.
2. Drücken Sie unter Windows Win+R, geben Sie `ncpa.cpl` ein und drücken Sie die Eingabetaste. Öffnen Sie die Eigenschaften des aktiven VPN-Netzwerkadapters, wechseln Sie zur Registerkarte Freigabe, erlauben Sie anderen Netzwerkbenutzern, die Internetverbindung dieses Computers zu verwenden, und wählen Sie den Ethernet-Adapter aus, an den die Xbox angeschlossen ist.
3. Öffnen Sie auf der Xbox **Profil und System → Einstellungen → Allgemein → Netzwerkeinstellungen → Erweiterte Einstellungen**. Lassen Sie IP-Einstellungen und DNS-Einstellungen auf Automatisch.

## Ein Router

Das ist die zuverlässigste Lösung für die Xbox, und der Computer kann ausgeschaltet bleiben. Sie brauchen [einen eigenen Server](i-have-a-key.de.md). Öffnen Sie in Proxy Workbench **Alle Wege und Einstellungen → Telefon, Fernseher, Konsole oder Router verbinden** → **Router** und speichern Sie eine Datei für WireGuard oder OpenClash. Siehe [Fernseher, Konsole oder Router](tv-console-router.de.md) und [Router einrichten](../phone/other-devices.md#router).

Wenn Sie einen dauerhaft eingeschalteten Linux-Computer mit Docker haben, der per Ethernet-Kabel mit dem Router verbunden ist, können Sie auch ein [VPN für das ganze Zuhause](home-gateway.de.md) nutzen: Tragen Sie auf der Xbox die IP, das Gateway und den DNS-Server dieses Containers ein, ohne den Router zu ändern. Für Online-Spiele und Sprachchat über UDP ist Ihr eigener Server dennoch besser als ein kostenloser Server.

## Xbox Cloud Gaming

Laut den [Anforderungen von Microsoft](https://support.xbox.com/en-US/help/games-apps/cloud-gaming/getting-started-cloud-gaming) braucht Cloud Gaming mindestens 20 Mbit/s Download-Geschwindigkeit (bis zu 18 Mbit/s für 1080p und bis zu 30 Mbit/s für 1440p), geringe Latenz und wenig Paketverlust über Ethernet oder 5-GHz-WLAN. Prüfen Sie am Computer [Geschwindigkeit und Adresse](check-connection.de.md). Auf Android öffnen Sie **Mehr → Spiele und Anrufe** und **Mehr → Geschwindigkeit und Adresse** ([Android](phone-android.de.md)). Mit kostenlosen Servern läuft der Stream selten stabil; nutzen Sie [Ihren eigenen Server](i-have-a-key.de.md).

## So prüfen Sie, ob es funktioniert

Führen Sie in den Xbox-Netzwerkeinstellungen **Netzwerkverbindung testen** aus und öffnen Sie dann den Store oder eine Video-App. Wenn der Store oder der Dienst das VPN-Land statt Ihrer normalen Adresse erkennt, läuft der Datenverkehr über das VPN.

## Was über die Verbindung läuft und wie Sie zurückwechseln

- Über einen Windows-Tunnel oder Router laufen Store, Video-Apps und Downloads über das VPN. Online-Spiele und Sprachchat über UDP funktionieren am besten mit Ihrem eigenen Server auf einem Router.
- Wenn Sie fertig sind, schalten Sie den mobilen Hotspot oder die Internetfreigabe unter Windows aus und verbinden die Xbox wieder mit Ihrem Heim-WLAN.

## Wenn es nicht geklappt hat

- **Die Xbox zeigt weiterhin Ihre normale Adresse an.** Der mobile Hotspot von Windows hat das VPN umgangen. Teilen Sie die Verbindung per Ethernet-Kabel oder nutzen Sie einen Router.
- **Online-Spiele oder Sprachchat funktionieren nicht.** Das liegt oft an UDP oder NAT auf einem kostenlosen Server. Versuchen Sie einen anderen Server oder Ihren eigenen Server auf einem Router.
- **Nach dem Abziehen des Kabels gibt es kein Internet.** Verbinden Sie die Xbox wieder mit Ihrem Heim-WLAN und prüfen Sie, ob IP-Einstellungen und DNS-Einstellungen auf Automatisch stehen.

Funktioniert etwas nicht? Fragen Sie eine KI oder schreiben Sie dem Projekt auf [Telegram](https://t.me/david1799) oder [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
