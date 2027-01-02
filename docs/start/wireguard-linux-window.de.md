---
layout: guide
lang: de
title: "WireGuard unter Linux mit Fenster"
description: "Verbinden Sie Ihre WireGuard- oder AmneziaWG-.conf-Datei im Proxy-Workbench-Fenster unter Linux."
entrance: expert
order: 37
---

# WireGuard unter Linux mit Fenster

[English](wireguard-linux-window.md)

Sie haben eine WireGuard-`.conf`-Datei unter Linux und möchten sich über das Proxy-Workbench-Fenster verbinden, statt `wg-quick` von Hand auszuführen.

Proxy Workbench kann eine `.conf`-Datei direkt im Fenster öffnen – über den Knopf **Ich habe eine .conf-Datei** im Bereich **Internet** (unterstützt sowohl WireGuard als auch AmneziaWG), durch Einfügen von Text oder durch Registrieren eines temporären Profils in NetworkManager.

1. Öffnen Sie Proxy Workbench und wählen Sie links **Internet**. Sie haben die App noch nicht? [Laden Sie sie herunter](https://proxyworkbench.com/download.de.html) und [öffnen Sie sie sicher](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Klicken Sie auf **Ich habe eine .conf-Datei** und wählen Sie dann Ihre `.conf`-Datei aus oder ziehen Sie sie in das Feld.
3. Prüfen Sie das Land (sofern offline oder aus dem Dateinamen erkannt) und die Serveradresse. Der Betreiber dieses Servers sieht, welche Websites Sie öffnen. Schlüssel bleiben verborgen und werden nie ins Protokoll geschrieben. Wenn die Datei einen Fehler enthält, erklärt die App ihn in einfachen Worten.
4. Klicken Sie auf **Verbinden**, um den Server zu speichern und wie gewohnt zu verbinden, oder auf **Nur hinzufügen**, um ihn für später in Ihrer Liste zu behalten.
5. Warten Sie auf **Sie sind verbunden**. Damit auch Apps außerhalb des Browsers über WireGuard laufen, öffnen Sie **Alle Wege und Einstellungen** und schalten Sie **Ganzer Computer** ein (siehe [Festlegen, was durch das VPN läuft](whole-computer.de.md)).
6. Klicken Sie auf **Trennen**, wenn Sie wieder Ihr normales Internet möchten.

Wenn Sie den Text lieber von Hand einfügen, öffnen Sie **Ich habe einen eigenen Proxy**, fügen Sie den Inhalt der Datei ein (sowohl `[Interface]` als auch `[Peer]`) und klicken Sie auf **Prüfen und verbinden**. Im Terminal können Sie die Datei auch einmalig mit `proxy-workbench unblock add --file tunnel.conf` einlesen.

## Nativer NetworkManager-Modus (ohne Einfügen von Schlüsseln)

Wenn Linux NetworkManager den Tunnel verwalten soll, ohne dass Sie Schlüssel in ein Textfeld einfügen, starten Sie die Desktop-App mit `PROXY_WORKBENCH_HOST_VPN=1` (benötigt NetworkManager, `nmcli`, `busctl` mit JSON und PyGObject). Schalten Sie den LAN-Zugriff auf das Gateway aus, öffnen Sie **Gateway → Temporäres WireGuard**, geben Sie den vollständigen Pfad zu Ihrer `.conf`-Datei ein (Dateirechte `0400` oder `0600`) und klicken Sie dann auf **Registrierung überprüfen → Profil registrieren** sowie **Verbindung prüfen → VPN verbinden**. Alle Anforderungen: [Anleitung für WireGuard-Profile](../vpn/wireguard-profile.md) (auf Russisch).

## Wenn es nicht geklappt hat

- **Der Text wird nicht erkannt.** Prüfen Sie, ob sowohl `[Interface]` (`PrivateKey`, `Address`) als auch `[Peer]` (`PublicKey`, `Endpoint`) vollständig kopiert wurden.
- **Ganzer Computer ist unter Linux ausgeblendet.** Installieren Sie `polkit` (`pkexec`) und starten Sie Proxy Workbench neu.
- **Temporäres WireGuard lehnt die Datei ab.** Führen Sie `chmod 600 file.conf` aus, schalten Sie den LAN-Zugriff auf das Gateway aus und entfernen Sie `PreUp`/`PostUp`-Befehle oder AmneziaWG-Felder. Für AmneziaWG nutzen Sie die Schritte im Bereich **Internet** oben.
- **Schlüssel sollen geheim bleiben.** Senden Sie eine `.conf`-Datei oder ihre Schlüssel niemals in Chats oder öffentlichen Berichten.

Funktioniert etwas nicht? Fragen Sie eine KI oder schreiben Sie dem Projekt auf [Telegram](https://t.me/david1799) oder [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
