---
layout: guide
lang: de
title: "Die App ohne Internet weitergeben"
description: "Geben Sie jemandem in Ihrer Nähe die App und Ihre Server weiter: über WLAN, mit Codes oder per USB-Stick."
entrance: open
order: 11
---

# Die App ohne Internet weitergeben

[English](without-internet.md)

Die andere Person kann die Download-Seite nicht öffnen. Geben Sie ihr die App und funktionierende Server selbst.

> **Jemand gibt Ihnen die App weiter?** Nehmen Sie sie nur von einer Person, die Sie kennen. Eine App von Fremden kann alles auf Ihrem Gerät tun.

**Diesen Knopf brauchen Sie: App teilen**

## Sie sind im selben Raum: über WLAN

1. Öffnen Sie Proxy Workbench und wählen Sie links **Internet**. Sie haben die App noch nicht? [Laden Sie sie herunter](https://davidvoitenko.github.io/proxy-workbench/download.de.html) und [öffnen Sie sie sicher](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Klicken Sie auf **Alle Wege und Einstellungen**, dann auf **App teilen**. Öffnen Sie **GitHub nicht erreichbar?** und klicken Sie auf **Ohne Internet weitergeben**.
3. Wählen Sie unter **App hinzufügen für** das System des anderen Geräts aus.
4. Klicken Sie auf **Über WLAN teilen**. Sie sehen einen QR-Code und eine Zahl.
5. Die andere Person verbindet sich mit demselben WLAN, richtet die Kamera auf den QR-Code und öffnet die Seite. Der Browser warnt möglicherweise vor dem Zertifikat: Das ist normal, denn die Seite befindet sich auf Ihrem Computer. Danach gibt sie die Zahl ein.
6. Sie lädt die App von dieser Seite herunter und öffnet sie.

<img src="../assets/screenshots/open/handoff-page.webp" alt="Code und Zahl für das andere Gerät" width="440">

Mit einem Android-Handy geht es kürzer: Tippen Sie auf **Mehr**, dann auf **App teilen**, **GitHub öffnet sich nicht?** und **Über WLAN teilen**. Das WLAN braucht keinen Internetzugang. Der Hotspot eines Handys genügt.

## Sie nehmen alles auf einem USB-Stick mit

1. Laden Sie die App für den anderen Computer von der [Download-Seite](https://davidvoitenko.github.io/proxy-workbench/download.de.html) herunter. [Prüfen Sie die Prüfsumme](../program/download-warnings.md#step-2-compare-the-checksum) und kopieren Sie die Datei auf den Stick.
2. Öffnen Sie Proxy Workbench, wählen Sie **Internet**, dann **Alle Wege und Einstellungen** und **App teilen**. Öffnen Sie **GitHub nicht erreichbar?**, klicken Sie auf **Ohne Internet weitergeben** und wählen Sie die Server unter **Welche Server mitgeben** aus.
3. Klicken Sie auf **Datei erstellen**. Es erscheint eine Datei mit der Endung `.pwopen` und ein Passwort.
4. Kopieren Sie die Datei auf den Stick. Schreiben Sie das Passwort auf Papier und bewahren Sie es getrennt davon auf.
5. Kopieren Sie am anderen Computer beide Dateien vom Stick und [öffnen Sie die App sicher](../program/download-warnings.md#step-3-open-the-file).
6. Öffnen Sie dort in der App wieder denselben Bereich: **App teilen → GitHub nicht erreichbar? → Ohne Internet weitergeben**. Klicken Sie auf **Ich habe eine Datei bekommen**, wählen Sie die Datei aus, deren Name mit `.pwopen` endet, und geben Sie das Passwort ein.
7. Klicken Sie auf **Datei prüfen**, dann auf **Server hinzufügen und Dateien speichern**. Klicken Sie anschließend auf **Verbinden**.

<!-- screenshot: ../assets/screenshots/open/handoff-saved.png | alt: Die Datei ist gespeichert und die App zeigt das dazugehörige Passwort -->

**Gut zu wissen.** Wer Ihre Server bekommt, kann sie genauso nutzen wie Sie. Geben Sie sie nur an Menschen weiter, denen Sie vertrauen.

## Wenn es nicht geklappt hat

- **Sie finden die gespeicherte Datei nicht.** Klicken Sie neben dem Pfad auf **Kopieren**. Öffnen Sie auf einem Mac den Finder, drücken Sie Cmd+Shift+G und fügen Sie den Pfad ein. Unter Windows fügen Sie ihn in die Adresszeile eines Ordners ein, löschen den Dateinamen am Ende und drücken Enter.
- **Auf dem anderen Computer fehlt ein Teil der App.** Wahrscheinlich hat ein Virenschutzprogramm ihn entfernt: [das können Sie tun](../program/download-warnings.md#the-antivirus-removes-only-the-network-component). Oder klicken Sie auf **Aus einer Datei nehmen** und wählen Sie die `.pwopen`-Datei, wenn Sie die App für dieses System dort abgelegt haben.
- **Das Passwort stimmt nicht.** Vergleichen Sie es Zeichen für Zeichen mit dem Zettel. Die Buchstaben I, L, O und U kommen darin nie vor.
- **Der Browser warnt vor dem Zertifikat der Seite.** Das ist zu erwarten: Die Seite liegt auf Ihrem Computer. Vergleichen Sie die Zahl.
- **Die andere Person hat ein iPhone.** Siehe [Ein iPhone verbinden](phone-iphone.de.md).

Hat es nicht geklappt? Fragen Sie eine KI oder schreiben Sie an die [Hilfe des Projekts](https://github.com/DavidVoitenko/proxy-workbench/discussions).
