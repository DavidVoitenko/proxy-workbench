---
layout: guide
lang: de
title: "Festlegen, was durch das VPN läuft"
description: "Der ganze Computer oder nur der Browser, alle Websites oder nur einige."
entrance: open
order: 7
---

# Festlegen, was durch das VPN läuft

[English](whole-computer.md)

Zu Beginn läuft das VPN für den Browser und die meisten Programme. Manche Programme nutzen es nicht und gehen wie gewohnt ins Internet. Mit einem Schalter nehmen Sie alle Programme mit.

**Der Schalter, den Sie brauchen: Ganzer Computer**

## Ganzer Computer

1. Öffnen Sie Proxy Workbench und wählen Sie links **Internet**. Sie haben die App noch nicht? [Laden Sie sie herunter](https://davidvoitenko.github.io/proxy-workbench/download.de.html) und [öffnen Sie sie sicher](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Drücken Sie **Verbinden** und warten Sie, bis **Sie sind verbunden** angezeigt wird.
3. Klicken Sie auf **Alle Wege und Einstellungen** und schalten Sie **Ganzer Computer** ein. Sehen Sie **Eingeschaltet, ohne Server** und keinen solchen Schalter? Die App arbeitet gerade ohne Server. Klicken Sie auf **Über einen Server verbinden** und schalten Sie dann **Ganzer Computer** ein. Wenn Sie immer einen Server nutzen möchten, klicken Sie auf **Alle Wege und Einstellungen → Wählen, welche Seiten über die Verbindung gehen**, aktivieren Sie **Meine Adresse immer verbergen**, klicken Sie auf **Speichern** und verbinden Sie sich erneut.
4. Das System fragt nach Ihrer Zustimmung. Geben Sie auf einem Mac oder unter Linux Ihr Passwort ein. Unter Windows drücken Sie **Ja**. Das Fenster gehört zum System; die App sieht Ihr Passwort nicht.
5. Warten Sie, bis unter dem Schalter **Alle Browser und Apps** steht.

![Der Schalter Ganzer Computer ist eingeschaltet. Darunter steht Alle Browser und Apps.](../assets/screenshots/open/whole-computer.webp)

Solange der Schalter eingeschaltet ist, nutzt die App nur Wege über einen Server. Schalten Sie ihn aus, nutzt das VPN wieder nur den Browser und die meisten Programme. Es wird nichts im System installiert. Deshalb fragt es nach einem Neustart der App erneut nach Ihrer Zustimmung.

## Nur bestimmte Websites

1. Drücken Sie **Alle Wege und Einstellungen** und dann **Wählen, welche Seiten über die Verbindung gehen**.
2. Wählen Sie eine der drei Möglichkeiten:
   - **Alles.**
   - **Nur Webseiten aus meiner Liste.** Alle anderen werden direkt geöffnet, ohne VPN.
   - **Alle außer.** Das eignet sich für Ihre Bank und andere Websites, die ein VPN ablehnen.
3. Geben Sie die Websites ein, eine pro Zeile.
4. Drücken Sie **Speichern**.

Websites, die direkt geöffnet werden, sehen immer Ihre eigene Adresse.

## Wenn das VPN ausfällt

Damit Websites Ihre echte Adresse nicht sehen, wenn das VPN abbricht, öffnen Sie **Alle Wege und Einstellungen → Wählen, welche Seiten über die Verbindung gehen**, aktivieren Sie **Offline bleiben, wenn die Verbindung abbricht** und klicken Sie auf **Speichern**. Websites im Browser warten dann, bis das VPN wieder funktioniert. Programme, die das VPN ignorieren, gehen weiterhin daran vorbei: Schalten Sie für sie auch **Ganzer Computer** ein. Wenn Sie die App beenden oder auf **Trennen** klicken, endet dieser Schutz.

## Wenn es nicht funktioniert

- **Sie haben das Systemfenster geschlossen.** Schalten Sie den Schalter wieder ein und stimmen Sie zu.
- **Sie nutzen einen Computer Ihrer Firma oder Schule.** Möglicherweise ist das nicht erlaubt. Lassen Sie den Schalter aus; der Browser funktioniert auch ohne ihn.
- **Ein anderes VPN ist eingeschaltet.** Schalten Sie es zuerst aus.
- **Unter Linux wird der Schalter nicht angezeigt.** Die Desktopumgebung braucht `pkexec`. Installieren Sie das Paket `polkit` (auf manchen Systemen `pkexec`) und starten Sie die App erneut.
- **Eine Website lässt sich nicht öffnen.** Fügen Sie sie zu **Alle außer** hinzu.

Hat es nicht geklappt? Fragen Sie eine KI oder schreiben Sie an die [Hilfe des Projekts](https://github.com/DavidVoitenko/proxy-workbench/discussions).
