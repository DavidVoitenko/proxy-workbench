---
layout: guide
lang: de
title: "Xbox mit VPN: Hotspot, Kabel oder Router"
description: "Eine Xbox hat keine Proxy-Einstellung. Nutzen Sie einen Windows-Hotspot, ein Kabel vom Computer oder einen Router."
entrance: open
order: 18.3
---

# Xbox mit VPN: Hotspot, Kabel oder Router

[English](xbox.md)

Xbox Series X|S und Xbox One haben in den Netzwerkeinstellungen keine Proxy-Einstellung. Sie können keine Adresse und keinen Port von einem Handy oder Computer eingeben. Nutzen Sie einen Windows-Computer mit VPN für den ganzen Computer oder einen Router.

**Die benötigte Schaltfläche: Ganzer Computer**

## Mobiler Hotspot auf einem Windows-Computer

1. Öffnen Sie Proxy Workbench unter Windows und wählen Sie links **Internet**. Sie haben die App noch nicht? [Laden Sie sie herunter](https://davidvoitenko.github.io/proxy-workbench/download.de.html) und [öffnen Sie sie sicher](../program/download-warnings.md#if-your-system-warns-about-a-download). Klicken Sie auf **Verbinden**.
2. Öffnen Sie **Alle Wege und Einstellungen** und schalten Sie **Ganzer Computer** ein. Wenn Windows um Erlaubnis fragt, klicken Sie auf **Ja** und warten Sie, bis **Alle Browser und Apps** angezeigt wird. Mehr dazu: [Wählen Sie, was über das VPN läuft](whole-computer.de.md).
3. Öffnen Sie unter Windows **Einstellungen → Netzwerk und Internet → Mobiler Hotspot**. Wählen Sie die zu teilende Internetverbindung und WLAN. Notieren Sie den Netzwerknamen und das Passwort und schalten Sie den mobilen Hotspot ein.
4. Drücken Sie auf der Xbox die Xbox-Taste und öffnen Sie **Profil und System → Einstellungen → Allgemein → Netzwerkeinstellungen**. Verbinden Sie die Xbox mit diesem WLAN-Netzwerk von Windows.

Bei einigen Windows-Versionen teilt der mobile Hotspot direkt die WLAN- oder Ethernet-Verbindung statt des VPN-Tunnels. Wenn die Xbox weiterhin Ihre normale Adresse oder Region anzeigt, nutzen Sie die Ethernet-Kabelmethode oder einen Router weiter unten.

## Ethernet-Kabel von einem Windows-Computer

1. Verbinden Sie die Xbox und den Windows-Computer mit einem Ethernet-Kabel. Lassen Sie **Ganzer Computer** in Proxy Workbench eingeschaltet.
2. Drücken Sie unter Windows Win+R, geben Sie `ncpa.cpl` ein und drücken Sie die Eingabetaste. Öffnen Sie die Eigenschaften des aktiven VPN-Netzwerkadapters, wechseln Sie zur Registerkarte **Freigabe**, erlauben Sie anderen Netzwerkbenutzern die Verbindung über die Internetverbindung dieses Computers und wählen Sie den Ethernet-Adapter zur Xbox.
3. Öffnen Sie auf der Xbox **Profil und System → Einstellungen → Allgemein → Netzwerkeinstellungen → Erweiterte Einstellungen**. Lassen Sie IP-Einstellungen und DNS-Einstellungen auf **Automatisch**.

## Ein Router

Das ist die zuverlässigste Lösung für die Xbox. Der Computer kann ausgeschaltet bleiben. Sie brauchen [einen eigenen Server](i-have-a-key.de.md). Öffnen Sie in Proxy Workbench **Telefon und andere Geräte → Router** und speichern Sie eine Datei für WireGuard oder OpenClash. Mehr dazu: [Fernseher, Konsole oder Router](tv-console-router.de.md) und [Router einrichten](../phone/other-devices.md#router).

## Was über die Verbindung läuft und wie Sie zurückwechseln

- Wenn der Windows-Tunnel oder Router den Xbox-Datenverkehr überträgt, laufen Store, Video-Apps und Downloads über das VPN.
- Online-Spiele und Gruppenchat nutzen UDP. Auf kostenlosen Servern kann UDP langsam sein oder einen strengen NAT-Typ verursachen. Für Online-Spiele über UDP ist ein Router mit eigenem Server meist die zuverlässigste Lösung.
- Auf der Xbox gibt es keine Proxy-Einstellung zum Ausschalten. Wenn Sie fertig sind, schalten Sie den mobilen Hotspot oder die Internetfreigabe unter Windows aus und verbinden die Xbox wieder mit Ihrem normalen WLAN oder Router.

## Wenn es nicht geklappt hat

- **Die Xbox zeigt weiterhin Ihre normale Adresse.** Der mobile Hotspot von Windows hat den VPN-Adapter möglicherweise umgangen. Teilen Sie die Verbindung per Ethernet-Kabel vom VPN-Adapter oder nutzen Sie einen Router.
- **Online-Spiel oder Sprachchat funktionieren nicht.** Das liegt oft an UDP oder NAT auf einem kostenlosen Server. Versuchen Sie einen anderen Server oder Ihren eigenen Server auf einem Router.
- **Nach dem Abziehen des Kabels gibt es kein Internet.** Verbinden Sie die Xbox wieder mit Ihrem Heim-WLAN und prüfen Sie, ob IP- und DNS-Einstellungen auf **Automatisch** stehen.

Funktioniert etwas nicht? Fragen Sie eine KI oder [schreiben Sie an das Projekt](https://github.com/DavidVoitenko/proxy-workbench/discussions).
