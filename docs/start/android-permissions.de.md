---
layout: guide
lang: de
title: "Welche Berechtigungen braucht Workbench VPN auf Android?"
description: "Prüfen Sie, warum Android nach VPN-Zugriff, Kamera, Benachrichtigungen und Updates fragt."
entrance: open
order: 2.1
---

# Welche Berechtigungen braucht Workbench VPN auf Android?

[English](android-permissions.md)

Ihr Handy meldet, dass die App den Datenverkehr überwachen kann, und Sie müssen entscheiden, ob Sie das erlauben.

1. Prüfen Sie, ob die Abfrage direkt nach dem Tippen auf **Verbinden** in [Workbench VPN](phone-android.de.md) erschien. Brechen Sie ab, wenn Sie keine Verbindung gestartet haben.
2. Entscheiden Sie, wem Sie die Verbindung anvertrauen. Der VPN-Zugriff erlaubt der App, Datenverkehr umzuleiten. Wer einen Server betreibt, kann sehen, welche Websites Sie besuchen. [Wer sieht was?](is-it-safe.de.md)
3. Vergleichen Sie weitere Anfragen mit der Liste unten. Sie können Berechtigungen in den Handy-Einstellungen nach der [Anleitung von Android](https://support.google.com/android/answer/9431959) prüfen.

## Wofür die Berechtigungen sind

| Berechtigung | Zweck |
| --- | --- |
| Internet und Netzwerkstatus | Mit Servern verbinden und Netzwerkwechsel erkennen. |
| Vordergrunddienst und spezieller Typ für VPNs | Die Verbindung aufrechterhalten, wenn Sie die App verlassen. |
| Benachrichtigungen | Verbindungsstatus und VPN-Schaltflächen anzeigen. |
| Nach einem Neustart starten | Den letzten VPN-Status prüfen und wieder verbinden oder melden, dass das VPN aus ist. |
| Kamera | Auf Ihren Wunsch einen QR-Code scannen. Sie können stattdessen auch einen Link einfügen. |
| Biometrie | Sie durch das System bestätigen lassen, wenn Sie die App-Sperre eingerichtet haben. |
| Pakete installieren und ohne weitere Rückfrage aktualisieren | Android ein geprüftes Update von Workbench VPN selbst übergeben. Wenn erlaubt, kann Android es automatisch installieren. |

Damit Sie Apps auswählen können, fragt das VPN bei Android nach, welche Apps installiert sind. Die Namen dieser Apps bleiben auf Ihrem Handy. Die Berechtigungsliste in [AndroidManifest.xml](https://github.com/DavidVoitenko/proxy-workbench/blob/main/native/android-vpn/AndroidManifest.xml) enthält weder Mikrofon noch Kontakte, Nachrichten, Standort oder Zugriff auf alle Dateien. Wenn Sie eine Datei selbst öffnen, erhält die App Zugriff auf diese Datei. Was die App speichert und womit sie sich verbindet, steht unter [Datenschutz](../privacy.md).

## Wenn eine Anfrage ungewohnt aussieht

Brechen Sie ab und [prüfen Sie, woher die App stammt](phone-android.de.md). Erteilen Sie keine zusätzlichen Berechtigungen, weil jemand in einem Chat darum bittet. Wenn Sie Hilfe suchen, teilen Sie nur den Text der Abfrage ohne Codes oder persönliche Daten.

Funktioniert etwas nicht? Fragen Sie eine KI oder schreiben Sie dem Projekt auf [Telegram](https://t.me/david1799) oder [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
