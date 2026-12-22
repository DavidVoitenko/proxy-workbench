---
layout: guide
lang: de
title: "Festlegen, was durch das VPN läuft"
description: "Der ganze Computer oder nur der Browser, alle Webseiten oder nur einige."
entrance: open
order: 9
---

# Festlegen, was durch das VPN läuft

[English](whole-computer.md)

Zu Beginn schützt das VPN den Browser und die meisten Programme. Manche Programme nutzen es nicht und gehen wie gewohnt ins Internet. Mit einem Schalter nehmen Sie alle Programme mit.

**Der Schalter, den Sie brauchen: Ganzer Computer**

## Ganzer Computer

1. Öffnen Sie Proxy Workbench und wählen Sie links **Offenes Internet**. Sie haben die App noch nicht? [Laden Sie sie herunter](https://davidvoitenko.github.io/proxy-workbench/download.de.html) und [öffnen Sie sie sicher](../download-warnings.md#if-your-system-warns-about-a-download).
2. Drücken Sie **Verbinden** und warten Sie, bis **Verbunden** angezeigt wird.
3. Schalten Sie **Ganzer Computer** ein.
4. Das System fragt nach Ihrer Zustimmung. Geben Sie auf einem Mac oder unter Linux Ihr Passwort ein. Unter Windows drücken Sie **Ja**. Das Fenster gehört zum System; die App sieht Ihr Passwort nicht.
5. Warten Sie, bis unter dem Schalter **Alle Browser und Apps** steht.

<!-- screenshot: ../assets/screenshots/open/whole-computer.png | alt: Der Schalter Ganzer Computer ist eingeschaltet. Darunter steht Alle Browser und Apps. -->

Schalten Sie den Schalter aus, nutzt das VPN wieder nur den Browser und die meisten Programme. Es wird nichts im System installiert. Deshalb fragt es nach einem Neustart der App erneut nach Ihrer Zustimmung.

## Nur bestimmte Webseiten

1. Drücken Sie **Alle Wege und Einstellungen** und dann **Auswählen, welche Webseiten die Verbindung nutzen**.
2. Wählen Sie eine der drei Möglichkeiten:
   - **Alles.**
   - **Nur Webseiten aus meiner Liste.** Alle anderen werden direkt geöffnet, ohne VPN.
   - **Alles außer.** Das eignet sich für Ihre Bank und andere Webseiten, die ein VPN ablehnen.
3. Geben Sie die Webseiten ein, eine pro Zeile.
4. Drücken Sie **Speichern**.

Webseiten, die direkt geöffnet werden, sehen immer Ihre eigene Adresse.

## Keine Verbindung ohne VPN

Aktivieren Sie am selben Ort **Offline bleiben, wenn die Verbindung abbricht**. Wenn das VPN ausfällt, warten die Webseiten, bis es wieder funktioniert. Um ohne VPN ins Internet zu gehen, drücken Sie **Trennen**.

## Wenn es nicht funktioniert

- **Sie haben das Systemfenster geschlossen.** Schalten Sie den Schalter wieder ein und stimmen Sie zu.
- **Sie nutzen einen Computer Ihrer Firma oder Schule.** Möglicherweise ist das nicht erlaubt. Lassen Sie den Schalter aus; der Browser funktioniert auch ohne ihn.
- **Ein anderes VPN ist eingeschaltet.** Schalten Sie es zuerst aus.
- **Unter Linux erscheint kein Fenster für das Passwort.** Der Desktop braucht `pkexec`. Installieren Sie das Paket `polkit` und versuchen Sie es erneut.
- **Eine Webseite lässt sich nicht öffnen.** Fügen Sie sie zu **Alles außer** hinzu.
