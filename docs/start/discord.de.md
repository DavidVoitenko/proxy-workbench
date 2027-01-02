---
layout: guide
lang: de
title: "Discord: Sprachchat und Bildschirmfreigabe"
description: "Beheben Sie Discord-Sprachfehler über ein VPN mit UDP und leiten Sie nur Discord durch das VPN."
entrance: open
order: 33
---

# Discord: Sprachchat und Bildschirmfreigabe

[English](discord.md)

Der Discord-Chat öffnet sich nicht, der Sprachchat hängt bei „RTC Connecting“ oder „No Route“, oder die Bildschirmfreigabe schlägt fehl.

Laut den [Hinweisen zu Discord-Sprachverbindungsfehlern](https://support.discord.com/hc/articles/360028038312-Voice-Connection-Errors) braucht der Discord-Sprachchat UDP und funktioniert nur mit VPNs, die UDP unterstützen. Ein Proxy nur für den Browser überträgt den Sprachverkehr von Discord nicht.

## Nur Discord durch das VPN (Windows und Linux)

1. Öffnen Sie Proxy Workbench und wählen Sie **Internet**. Klicken Sie auf **Alle Wege und Einstellungen**, dann auf **Wählen, welche Seiten über die Verbindung gehen**.
2. Fahren Sie nur fort, wenn andere Programme Ihre echte Adresse nutzen dürfen. Wählen Sie unter **Programme** die Option **Nur diese Programme über das VPN**, klicken Sie auf **Programm auswählen** und wählen Sie Discord (wenn Updates es in einem Versionsordner ablegen, wählen Sie die Discord-Programmdatei darin).
3. Schalten Sie **Ganzer Computer, alle Programme (VPN)** ein, damit die App pro Programm leiten und UDP übertragen kann.
4. Klicken Sie auf **Speichern** und dann auf **Verbinden** ([Festlegen, was durch das VPN läuft](whole-computer.de.md)).

Wenn Ihr Mac keine Programmauswahl hat, schalten Sie für Sprachanrufe **Ganzer Computer** ein oder nutzen Sie **Nur Webseiten aus meiner Liste** für den Web-Chat.

## Auf einem Android-Handy

1. Öffnen Sie [Workbench VPN](phone-android.de.md), tippen Sie auf **Wofür: alles** und wählen Sie **Anrufe** (oder öffnen Sie **Mehr** → **Spiele und Anrufe**).
2. Tippen Sie auf **Verbinden**. Wenn Sie damit einverstanden sind, dass andere Apps direkt ins Internet gehen und Websites Ihre echte Adresse sehen, öffnen Sie **Mehr → Apps über VPN → Nur die ausgewählten Apps** und lassen Sie nur Discord ausgewählt.
3. Gehen Sie zurück und tippen Sie auf **Jetzt neu verbinden**, falls Sie dazu aufgefordert werden. Wenn Android Verbindungen ohne VPN blockiert, haben andere Apps keinen Internetzugang.

Manche kostenlosen Server blockieren UDP. Für lange Sprachchats und Bildschirmfreigaben ist [Ihr eigener Server](own-server.de.md) die bessere Wahl. Geben Sie Ihr Discord-Passwort nicht auf kostenlosen öffentlichen Servern ein ([Wie sicher ist das?](is-it-safe.de.md)).

## Wenn es nicht geklappt hat

- Der Sprachchat bleibt bei „RTC Connecting“ oder „No Route“. Prüfen Sie, ob **Ganzer Computer** eingeschaltet ist, und klicken Sie dann auf **Anderer Server**, um einen Server zu finden, der UDP durchlässt.
- Discord geht nach einem Update nicht mehr. Ein Update kann die Programmdatei verschieben. Entfernen Sie den alten Eintrag und wählen Sie die neue Discord-Datei erneut aus.
- Der Sprachchat funktioniert nur im Browser. Prüfen Sie die lokalen Firewall- oder Virenschutzregeln für Discord wie im [Discord-Support](https://support.discord.com/hc/articles/360028038312-Voice-Connection-Errors) beschrieben.

Funktioniert etwas nicht? Fragen Sie eine KI oder schreiben Sie dem Projekt auf [Telegram](https://t.me/david1799) oder [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
