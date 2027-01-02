---
layout: guide
lang: de
title: "Auf einen neuen Computer umziehen"
description: "Eine passwortgeschützte Datei nimmt Ihre Server, Proxys und Einstellungen mit."
entrance: both
order: 4
---

# Auf einen neuen Computer umziehen

[English](new-computer.md)

Eine passwortgeschützte Datei nimmt Ihre Server, Proxys, Einstellungen und Website-Listen mit. Der neue Computer wird wie der alte eingerichtet.

**Der Knopf, den Sie brauchen: Auf einen anderen Computer übertragen**

## So geht es

1. Öffnen Sie Proxy Workbench auf dem alten Computer und wählen Sie links **Internet**. Klicken Sie auf **Alle Wege und Einstellungen**, dann auf **Auf einen anderen Computer übertragen**.
2. Klicken Sie auf **Datei erstellen** und notieren Sie das Passwort. Der Browser speichert die Datei im Download-Ordner.
3. Übertragen Sie die Datei auf den neuen Computer, zum Beispiel mit einem USB-Stick.
4. Öffnen Sie dort dieselbe Seite und klicken Sie auf **Datei vom alten Computer öffnen**. Wählen Sie die Datei und geben Sie das Passwort ein. Sie haben die App noch nicht? [Laden Sie sie herunter](https://proxyworkbench.com/download.de.html) und [öffnen Sie sie sicher](../program/download-warnings.md#if-your-system-warns-about-a-download).
5. Klicken Sie auf **Ja, alles übertragen** und dann auf **Verbinden**. Löschen Sie die Datei vom USB-Stick.

**Was nicht mitkommt.** Prüfergebnisse, Zugangsschlüssel zu Hosting-Anbietern, Einladungen für Personen in Ihrem Umfeld, Tor und Ihre SSH-Schlüsseldatei. Auf der Seite sehen Sie, was davon vorhanden ist.

**Gut zu wissen.** Die Datei gibt Zugang zu Ihren Servern. Schicken Sie sie niemals zusammen mit dem Passwort.

## Wenn es nicht geklappt hat

- **Der Knopf ist nicht da.** Die App auf dem alten Computer ist veraltet. [Aktualisieren Sie sie](../program/auto-update.md) und sehen Sie noch einmal nach.
- **Das Passwort ist verloren gegangen.** Erstellen Sie auf dem alten Computer eine neue Datei. Sie bekommt ein neues Passwort.
- **Der alte Computer startet nicht mehr.** Sie kommen noch an seine Festplatte? Dann kopieren Sie [den Datenordner](../program/storage.md#move-to-another-computer).
- **Sie möchten auch Prüfergebnisse mitnehmen.** Kopieren Sie den ganzen Ordner: [so geht es](../program/storage.md#move-to-another-computer).

Funktioniert etwas nicht? Fragen Sie eine KI oder schreiben Sie dem Projekt auf [Telegram](https://t.me/david1799) oder [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
