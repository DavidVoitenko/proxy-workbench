---
layout: guide
lang: de
title: "App und Schlüssel ohne Internet weitergeben"
description: "Bringen Sie die App und Ihre Schlüssel auf einem USB-Stick zu einem anderen Computer."
entrance: open
order: 11
---

# App und Schlüssel ohne Internet weitergeben

[English](without-internet.md)

<!-- {% comment %} The site shows its own note about the version here. -->
> **Sie brauchen eine neuere Version als 3.3.3.** Die Nummer steht ganz unten auf der Seite der App. Gibt es in der [Liste der Versionen](https://github.com/DavidVoitenko/proxy-workbench/releases) nichts Neueres, sind diese Knöpfe noch nicht in der App.
<!-- {% endcomment %} -->

Die andere Person kann die Download-Seite oder eine Nachricht mit einem Schlüssel nicht öffnen. Bringen Sie ihr beides auf einem USB-Stick. Die Schlüssel stecken in einer Datei mit Passwort.

> **Jemand bringt Ihnen einen Stick?** Nehmen Sie ihn nur von einer Person, die Sie kennen. Ein Programm von einem fremden Stick kann auf Ihrem Computer alles Mögliche anrichten. Wer den Stick bringt, prüft die App vorher, siehe Schritt 1.

**Diesen Knopf brauchen Sie: Datei erstellen**

## An Ihrem Computer

1. Laden Sie die App für den anderen Computer von der [Download-Seite](https://davidvoitenko.github.io/proxy-workbench/download.de.html) herunter, für Windows oder Mac. [Vergleichen Sie die Prüfsumme](../download-warnings.md#step-2-compare-the-checksum) (auf Englisch) und kopieren Sie die Datei auf den Stick.
2. Wählen Sie in Proxy Workbench **Offenes Internet**, dann **Handy und andere Menschen** und **App und Schlüssel ohne Internet weitergeben**.
3. Wählen Sie bei **Welche Schlüssel weitergeben** einen Schlüssel oder alle, die funktionieren.
4. Klicken Sie auf **Datei erstellen**. Sie sehen, wo die Datei liegt (ihr Name endet auf `.pwopen`), und ein Passwort.
5. Kopieren Sie diese Datei auf den Stick. Schreiben Sie das Passwort auf Papier und bewahren Sie es getrennt vom Stick auf.

<!-- screenshot: ../assets/screenshots/open/handoff-saved.png | alt: Die Datei mit den Schlüsseln ist gespeichert, und die App zeigt das Passwort dazu -->

## Am anderen Computer

1. Kopieren Sie die App vom Stick und [öffnen Sie sie sicher](../download-warnings.md#step-3-open-the-file) (auf Englisch). Kopieren Sie auch die `.pwopen`-Datei.
2. Gehen Sie in der App an dieselbe Stelle und klicken Sie auf **Ich habe eine Datei bekommen**.
3. Klicken Sie auf das Feld **Die Datei, die Sie bekommen haben (.pwopen)** und wählen Sie die Datei aus.
4. Geben Sie das Passwort ein. Klicken Sie auf **Datei prüfen** und dann auf **Schlüssel hinzufügen und Dateien speichern**.
5. Klicken Sie auf **Verbinden**.

Bei der ersten Verbindung holt die App trotzdem noch etwa 20 MB von GitHub. Dieser Computer braucht also einmal ein offenes Netz.

## Wenn es nicht geklappt hat

- **Sie finden die gespeicherte Datei nicht.** Vielleicht ist ihr Ordner versteckt. Klicken Sie neben dem Pfad auf **Kopieren**. Auf dem Mac drücken Sie im Finder Cmd+Shift+G und fügen den Pfad ein. Unter Windows fügen Sie ihn in die Adressleiste eines Ordners ein, löschen am Ende den Namen der Datei und drücken Enter.
- **„Die Komponente für die Verbindung wurde nicht geladen.“** GitHub ist dort gesperrt. Verbinden Sie diesen Computer einmal mit einem anderen Netz, zum Beispiel bei Freunden zu Hause.
- **Das Passwort passt nicht.** Vergleichen Sie es mit dem Zettel, Gruppe für Gruppe. Die Buchstaben I, L, O und U kommen darin nie vor.
- **Beide Geräte sind im selben Raum.** **Über WLAN teilen** macht dasselbe ohne Stick.
- **Die andere Person hat ein Handy.** Kopieren Sie die Android-Datei per Kabel auf das Handy. Die App [funktioniert ohne Schlüssel](phone-android.de.md). Ein Schlüssel für ein iPhone passt in [einen Code auf Ihrem Bildschirm](phone-iphone.de.md).

Hat es nicht geklappt? Fragen Sie eine KI oder schreiben Sie an die [Hilfe des Projekts](https://github.com/DavidVoitenko/proxy-workbench/discussions).
