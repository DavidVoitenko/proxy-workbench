---
layout: guide
lang: de
title: "Xbox mit VPN: Hotspot, Kabel oder Router"
description: "Eine Xbox hat keine Proxy-Einstellung. Es gibt drei Möglichkeiten: einen Windows-Hotspot, ein Kabel vom Computer oder einen Router."
entrance: open
order: 18.3
---

# Xbox mit VPN: Hotspot, Kabel oder Router

[English](xbox.md)

Xbox Series X|S und Xbox One haben in ihren Netzwerkeinstellungen keine Proxy-Einstellung. Unter **Einstellungen → Allgemein → Netzwerkeinstellungen → Erweiterte Einstellungen** gibt es nur IP, DNS, alternative MAC-Adresse, alternativen Port und QoS-Tags. Sie können dort keine Adresse und keinen Port von einem Handy oder Computer eingeben. Nutzen Sie einen Windows-Computer, auf dem das VPN für den ganzen Computer läuft, oder einen Router.

**Das brauchen Sie:** eine Xbox Series X|S oder Xbox One und entweder einen Windows-Computer mit Proxy Workbench oder einen Router mit eigenem Server.

**Die benötigte Schaltfläche: Ganzer Computer**

## Mobiler Hotspot auf einem Windows-Computer

1. Öffnen Sie Proxy Workbench unter Windows und wählen Sie links **Internet**. Sie haben die App noch nicht? [Laden Sie sie herunter](https://davidvoitenko.github.io/proxy-workbench/download.de.html) und [öffnen Sie sie sicher](../program/download-warnings.md#if-your-system-warns-about-a-download). Klicken Sie auf **Verbinden**.
2. Öffnen Sie **Alle Wege und Einstellungen** und schalten Sie **Ganzer Computer** ein. Klicken Sie auf **Ja**, wenn Windows um Erlaubnis fragt, und warten Sie auf **Alle Browser und Apps**. Siehe [Wählen Sie, was über das VPN läuft](whole-computer.de.md).
3. Öffnen Sie unter Windows **Einstellungen → Netzwerk und Internet → Mobiler Hotspot**. Wählen Sie die Internetverbindung, die Sie teilen möchten, dann WLAN. Notieren Sie den Netzwerknamen und das Passwort und schalten Sie den mobilen Hotspot ein.
4. Drücken Sie auf der Xbox die Xbox-Taste, öffnen Sie **Profil und System → Einstellungen → Allgemein → Netzwerkeinstellungen** und verbinden Sie die Xbox mit diesem Windows-WLAN.

Bei manchen Windows-Versionen teilt der mobile Hotspot direkt den physischen WLAN- oder Ethernet-Adapter statt des VPN-Tunnels. Prüfen Sie, ob der Xbox Store oder die Apps das VPN-Land anzeigen. Wenn die Xbox weiterhin Ihre normale Adresse oder Region anzeigt, nutzen Sie die Ethernet-Kabelmethode oder einen Router weiter unten.

## Ethernet-Kabel von einem Windows-Computer

1. Verbinden Sie die Xbox über ein Ethernet-Kabel mit dem Windows-Computer. Lassen Sie **Ganzer Computer** in Proxy Workbench eingeschaltet.
2. Drücken Sie unter Windows Win+R, geben Sie `ncpa.cpl` ein und drücken Sie die Eingabetaste. Öffnen Sie die Eigenschaften des aktiven VPN-Netzwerkadapters, wechseln Sie zur Registerkarte Freigabe, erlauben Sie anderen Netzwerkbenutzern, die Internetverbindung dieses Computers zu verwenden, und wählen Sie den Ethernet-Adapter aus, an den die Xbox angeschlossen ist.
3. Öffnen Sie auf der Xbox **Profil und System → Einstellungen → Allgemein → Netzwerkeinstellungen → Erweiterte Einstellungen**. Lassen Sie IP-Einstellungen und DNS-Einstellungen auf Automatisch.

## Ein Router

Das ist die zuverlässigste Lösung für die Xbox, und der Computer kann ausgeschaltet bleiben. Sie brauchen [einen eigenen Server](i-have-a-key.de.md). Öffnen Sie in Proxy Workbench **Alle Wege und Einstellungen → Telefon, Fernseher, Konsole oder Router verbinden** → **Router** und speichern Sie eine Datei für WireGuard oder OpenClash. Siehe [Fernseher, Konsole oder Router](tv-console-router.de.md) und [Router einrichten](../phone/other-devices.md#router).

## So prüfen Sie, ob es funktioniert

Führen Sie in den Xbox-Netzwerkeinstellungen **Netzwerkverbindung testen** aus und öffnen Sie dann den Store oder eine Video-App. Wenn der Store oder der Dienst das VPN-Land statt Ihrer normalen Adresse erkennt, läuft der Datenverkehr über das VPN.

## Was über die Verbindung läuft und wie Sie zurückwechseln

- Wenn der Windows-Tunnel oder der Router den Xbox-Datenverkehr überträgt, laufen Store, Video-Apps und Downloads über das VPN.
- Online-Spiele und Gruppenchat nutzen UDP. Auf kostenlosen Servern kann UDP langsam sein oder einen strengen NAT-Typ verursachen. Für Online-Spiele über UDP ist ein Router mit eigenem Server die zuverlässigste Lösung.
- Auf der Xbox gibt es keine Proxy-Einstellung zum Ausschalten. Wenn Sie fertig sind, schalten Sie den mobilen Hotspot oder die Internetfreigabe unter Windows aus und verbinden die Xbox wieder mit Ihrem normalen WLAN oder Router.

## Wenn es nicht geklappt hat

- **Die Xbox zeigt weiterhin Ihre normale Adresse.** Der mobile Hotspot von Windows hat möglicherweise den VPN-Adapter umgangen. Teilen Sie die Verbindung über den VPN-Adapter per Ethernet-Kabel oder nutzen Sie einen Router.
- **Online-Spiel oder Sprachchat funktionieren nicht.** Das liegt oft an UDP oder NAT auf einem kostenlosen Server. Versuchen Sie einen anderen Server oder Ihren eigenen Server auf einem Router.
- **Nach dem Abziehen des Kabels gibt es kein Internet.** Verbinden Sie die Xbox wieder mit Ihrem Heim-WLAN und prüfen Sie, ob IP-Einstellungen und DNS-Einstellungen auf Automatisch stehen.

Funktioniert etwas nicht? Fragen Sie eine KI oder [schreiben Sie an das Projekt](https://github.com/DavidVoitenko/proxy-workbench/discussions).
